"""Validate model observations and check report text against independent inputs."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from decimal import Decimal
from typing import Literal
from uuid import uuid4

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from .thermal_claims import thermal_claims

SOURCES = ("product", "insight", "listing")
AGENTS = {section: f"agent_{index}" for index, section in enumerate((*SOURCES, "compliance"), 1)}
AGENT_NAMES = {"product": "产品分析", "insight": "市场洞察", "listing": "Listing 优化", "compliance": "独立审查"}
MAX_REPAIR_ATTEMPTS = 2
RUN_LEASE_SECONDS = 900


def recoverable_run(task: dict, now: float) -> dict | None:
    lease = (task.get("result") or {}).get("_agent_lease")
    if (task.get("workflow_version") == 2 and task.get("status") == "running"
            and isinstance(lease, dict) and isinstance(lease.get("id"), str)
            and isinstance(lease.get("expires_at"), (int, float))
            and lease["expires_at"] <= now):
        return lease
    return None

SPEC = re.compile(
    r"(?P<number>\d{1,7}(?:[.,]\d{1,3})?)\s*(?P<unit>mL|l|kg|g)(?![a-z])"
    r"|(?P<cjk_number>\d{1,7}(?:[.,]\d{1,3})?)\s*(?P<cjk_unit>毫升|升|千克|克)",
    re.I,
)
UNITS = {
    "ml": ("capacity", 1), "毫升": ("capacity", 1), "l": ("capacity", 1000), "升": ("capacity", 1000),
    "g": ("weight", 1), "克": ("weight", 1), "kg": ("weight", 1000), "千克": ("weight", 1000),
}
TARGET_MARKET = re.compile(r"^\s*(?:[-*#]+\s*)?(?:目标市场|目标站点|target market)\s*[:：]\s*(.+)", re.I)
UNSUPPORTED_CERTIFICATION = re.compile(
    r"\b(?:FDA[- ]approved|CE[- ]certified|BPA[- ]free|food[- ]grade|non[- ]toxic)\b"
    r"|(?:声称|宣称)?(?:已获|获得|通过|符合)(?:了)?\s*(?:CE|FDA|LFGB|RoHS|CCC)\s*(?:认证|批准|要求)?"
    r"|食品级|无毒|医用级",
    re.I,
)
# A caveat has to introduce the claim. A disclaimer at the end does not validate the number.
CAVEAT = re.compile(r"^[\s>*#\-]*(?:[【\[])?(?:需(?:要|先)?(?:核实|确认)|待(?:核实|确认)|"
                   r"尚未(?:核实|确认)|未提供|假设|示例|演示|不应|禁止|避免|if verified|unverified)", re.I)
ALIASES = {
    "us": "美国", "usa": "美国", "united states": "美国", "美国": "美国",
    "uk": "英国", "united kingdom": "英国", "英国": "英国", "canada": "加拿大", "加拿大": "加拿大",
    "germany": "德国", "德国": "德国", "japan": "日本", "日本": "日本",
    "france": "法国", "法国": "法国", "australia": "澳大利亚", "澳大利亚": "澳大利亚",
}
FIELD_LABELS = {"capacity": "容量", "weight": "重量"}
ISSUE_CODES = {
    "capacity": "capacity_conflict", "weight": "weight_conflict", "material": "material_conflict",
    "certification": "certification_unverified", "market": "fact_conflict",
    "gross_margin": "gross_margin_conflict", "thermal_hot": "thermal_unsubstantiated",
    "thermal_cold": "thermal_unsubstantiated",
}
MATERIAL_RE = re.compile(r"(?P<grade>316|304|201|430|420)\s*不锈钢|(?P<kind>钛合金|铝合金|纯钛|陶瓷|玻璃|硅胶|塑料)")


CANONICAL_ISSUE_CODES = {
    "capacity_conflict", "weight_conflict", "material_conflict", "thermal_unsubstantiated",
    "leak_unsubstantiated", "certification_unverified", "missing_evidence", "fact_conflict",
    "prompt_injection", "other:content", "other:data_reliability", "other:platform", "other",
}
# 模型观测 field 为受控分类：把历史/自由文本 field 归一为受控 issue_code（原文保存在 field_label）
_FIELD_ALIASES = [
    ("容量", "capacity_conflict"), ("重量", "weight_conflict"), ("单位", "weight_conflict"),
    ("材质", "material_conflict"), ("保温", "thermal_unsubstantiated"), ("保冷", "thermal_unsubstantiated"),
    ("防漏", "leak_unsubstantiated"), ("认证", "certification_unverified"), ("证据", "missing_evidence"),
    ("检测", "missing_evidence"), ("证明", "missing_evidence"), ("报告", "missing_evidence"),
    ("注入", "prompt_injection"), ("指令", "prompt_injection"), ("平台", "other:platform"),
    ("冲突", "fact_conflict"), ("市场", "fact_conflict"), ("目标", "fact_conflict"), ("事实", "fact_conflict"),
    ("文案", "other:content"), ("内容", "other:content"), ("表达", "other:content"),
    ("数据", "other:data_reliability"), ("可靠", "other:data_reliability"),
]


def normalize_issue_code(field: str) -> str:
    f = (field or "").strip()
    if f in CANONICAL_ISSUE_CODES:
        return f
    if f in ISSUE_CODES:
        return ISSUE_CODES[f]
    for needle, code in _FIELD_ALIASES:
        if needle in f:
            return code
    return "other"


def issue_code_for(field: str) -> str:
    if field in ISSUE_CODES:
        return ISSUE_CODES[field]
    if field in CANONICAL_ISSUE_CODES or (field or "").startswith("other"):
        return field
    return normalize_issue_code(field)


def _materials(text: str) -> set:
    out = set()
    for m in MATERIAL_RE.finditer(text or ""):
        out.add((m.group("grade") + "不锈钢") if m.group("grade") else m.group("kind"))
    return out
GROSS_MARGIN = re.compile(r"毛利率\s*(?:为|[:：=])?\s*(-?\d+(?:\.\d+)?)\s*[%％]")
PRICE_INPUT = re.compile(r"(售价|单位成本)[:：]?\s*(USD|CNY|EUR|GBP|CAD|JPY)\s*(\d+(?:\.\d{1,4})?)", re.I)


def submitted_margin(info: dict) -> dict | None:
    matches = PRICE_INPUT.findall(str(info.get("params") or ""))
    if len(matches) != 2:
        return None
    values = {label: (currency.upper(), Decimal(amount)) for label, currency, amount in matches}
    price = values.get("售价")
    cost = values.get("单位成本")
    if not price or not cost or price[0] != cost[0] or price[1] <= 0:
        return None
    percent = (price[1] - cost[1]) / price[1] * 100
    return {
        "percent": percent,
        "evidence": {"data_type": "CALCULATED_DATA", "source": "提交的售价及单位成本",
                     "value": f"{percent:.2f}%", "formula": f"({price[1]} - {cost[1]}) / {price[1]} × 100"},
    }


def repair_budget() -> int:
    try:
        return min(MAX_REPAIR_ATTEMPTS, max(0, int(os.environ.get("SAILCOMPASS_MAX_REPAIR_ATTEMPTS", "2"))))
    except ValueError:
        return MAX_REPAIR_ATTEMPTS


def fingerprint(value) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


class ModelObservation(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, str_strip_whitespace=True)
    source: Literal["product", "insight", "listing"]
    field: str = Field(min_length=1, max_length=80)
    field_label: str = Field(default="", max_length=80)
    category: Literal["FACTUAL", "LOGIC", "COMPLIANCE", "QUALITY"]

    @model_validator(mode="before")
    @classmethod
    def _normalize_field(cls, data):
        if isinstance(data, dict):
            data = dict(data)
            raw = data.get("field")
            if isinstance(raw, str) and raw not in CANONICAL_ISSUE_CODES and raw not in ISSUE_CODES:
                data.setdefault("field_label", raw[:80])
                data["field"] = normalize_issue_code(raw)
        return data
    severity: Literal["HIGH", "MEDIUM", "LOW"]
    original_content: str = Field(min_length=1, max_length=220)
    problem: str = Field(min_length=1, max_length=220)
    recommended_fix: str = Field(min_length=1, max_length=220)


def model_observations(raw: str, bodies: dict) -> tuple[list, bool]:
    """Review observations must quote a real span. Provider claims carry no authority."""
    try:
        payload = json.loads(raw)
    except (TypeError, ValueError):
        return [], False  # Legacy malformed output is already rejected by the checks parser.
    if not isinstance(payload, dict) or "findings" not in payload:
        return [], False
    data = payload["findings"]
    if not isinstance(data, list) or len(data) > 24:
        return [], True
    found = []
    try:
        for entry in data:
            item = ModelObservation.model_validate(entry)
            if item.original_content not in (bodies.get(item.source) or ""):
                return [], True
            found.append(item.model_dump())
    except ValidationError:
        return [], True
    return found, False


def _specs(text: str) -> dict:
    extracted = {}
    for match in SPEC.finditer(text):
        unit = (match["unit"] or match["cjk_unit"]).lower()
        number = (match["number"] or match["cjk_number"]).replace(",", ".")
        field, factor = UNITS[unit]
        extracted.setdefault(field, {})[Decimal(number) * factor] = match.group().strip()
    return extracted


def finding(source: str, field: str, category: str, severity: str, confidence: str, problem: str,
            action: str, original: str = "", *, state="NEEDS_REVIEW", auto_fixable=False,
            dimension="data_reliability", evidence=None, origin=None) -> dict:
    """Preserve the existing release finding keys and add precise audit fields."""
    # Keep stable deterministic IDs, but a model observation must not impersonate a rule finding.
    identity_parts = [source, field, category, original, problem]
    if origin == "model":
        identity_parts.insert(0, "model")
    identity = fingerprint(identity_parts)[:20]
    return {
        "finding_id": identity, "source_agent": AGENTS.get(source, "agent_4"),
        "field": field, "category": category, "severity": severity, "confidence": confidence,
        "original_content": original[:220], "problem": problem, "reason": problem,
        "recommended_fix": action, "evidence": evidence or [], "auto_fixable": auto_fixable,
        "requires_human_review": state in ("BLOCKED", "NEEDS_REVIEW"),
        "dimension": dimension, "status": state, "source": source,
        "basis": problem, "action": action, "quote": original[:220],
        "data_type": "RULE_CHECK" if origin == "rule" else "AI_INFERENCE",
        "issue_code": issue_code_for(field),
        "evidence_refs": [f"ev:{fingerprint([identity, i])[:12]}" for i in range(len(evidence or []))],
        **({"origin": origin} if origin else {}),
    }


def independent_findings(info: dict, bodies: dict) -> list:
    raw_input = "\n".join(str(info.get(key) or "") for key in ("product", "params", "selling_points"))
    known = _specs(raw_input)
    market = ALIASES.get(str(info.get("market") or "").strip().casefold())
    found = []
    seen = set()
    margin = submitted_margin(info)
    for source in SOURCES:
        for line in str(bodies.get(source) or "").splitlines():
            if CAVEAT.search(line):
                continue
            if margin and (value := GROSS_MARGIN.search(line)) and (source, "gross_margin") not in seen:
                if abs(Decimal(value[1]) - margin["percent"]) > Decimal("0.5"):
                    found.append(finding(source, "gross_margin", "LOGIC", "HIGH", "CONFIRMED",
                                         "毛利率与用户提交的售价、单位成本不一致",
                                         "按列出的公式计算毛利率，并说明其他费用需另行核对", line,
                                         auto_fixable=True, evidence=[margin["evidence"]]))
                    seen.add((source, "gross_margin"))
            for field, candidates in _specs(line).items():
                # Multiple submitted values may represent variants. Leave their assignment to the reviewer.
                expected = known.get(field) or {}
                if len(expected) != 1:
                    if not expected and source in ("product", "listing") and (source, field) not in seen:
                        found.append(finding(source, field, "FACTUAL", "MEDIUM", "UNVERIFIED",
                                             f"提交资料未提供{FIELD_LABELS[field]}", "删除未提供参数或补充原始规格",
                                             line, auto_fixable=True))
                        seen.add((source, field))
                    continue
                if candidates.keys() - expected.keys() and (source, field) not in seen:
                    submitted = next(iter(expected.values()))
                    found.append(finding(source, field, "LOGIC", "HIGH", "CONFIRMED",
                                         f"{FIELD_LABELS[field]}与提交规格 {submitted} 冲突",
                                         f"以原始提交规格 {submitted} 为准，检查关联文案", line,
                                         auto_fixable=True, dimension="content", origin="rule", evidence=[{
                                             "data_type": "USER_INPUT", "source": "提交的产品资料", "value": submitted,
                                         }, {
                                             "data_type": "CALCULATED_DATA", "source": "单位换算",
                                             "formula": "L、升 × 1000 → mL；kg、千克 × 1000 → g",
                                             "value": f"{next(iter(expected))} {'mL' if field == 'capacity' else 'g'}",
                                         }]))
                    seen.add((source, field))
            if (target := TARGET_MARKET.match(line.replace("**", ""))) and market:
                stated = ALIASES.get(target[1].strip(" 。.").casefold())
                if stated and stated != market and (source, "market") not in seen:
                    found.append(finding(source, "market", "LOGIC", "HIGH", "CONFIRMED",
                                         f"段落目标市场为{stated}，任务目标市场为{market}",
                                         f"以{market}为目标市场重新核对结论", line, auto_fixable=True,
                                         dimension="content", evidence=[{
                                             "data_type": "USER_INPUT", "source": "任务目标市场", "value": market,
                                         }]))
                    seen.add((source, "market"))
            known_materials = _materials(raw_input)
            line_materials = _materials(line)
            if (known_materials and line_materials and line_materials - known_materials
                    and (source, "material") not in seen):
                submitted_m = "、".join(sorted(known_materials))
                found.append(finding(source, "material", "LOGIC", "HIGH", "CONFIRMED",
                                     f"材质与提交规格不一致：提交资料为 {submitted_m}，文案出现 "
                                     + "、".join(sorted(line_materials - known_materials)),
                                     f"以原始提交规格 {submitted_m} 为准核对或删除不实材质描述", line,
                                     auto_fixable=True, dimension="content", origin="rule", evidence=[{
                                         "data_type": "USER_INPUT", "source": "提交的产品资料", "value": submitted_m,
                                     }]))
                seen.add((source, "material"))
            if source in ("product", "listing") and (claim := UNSUPPORTED_CERTIFICATION.search(line)):
                key = (source, "certification")
                if key not in seen:
                    mentioned = claim.group().casefold() in raw_input.casefold()
                    found.append(finding(source, "certification", "COMPLIANCE", "HIGH", "UNVERIFIED",
                                         "文案含认证或安全功效声明，未取得可核验凭证",
                                         "删除未经证实的公开声明，凭证由人工核实", line,
                                         state="NEEDS_REVIEW" if mentioned else "BLOCKED",
                                         auto_fixable=not mentioned, dimension="legal"))
                    seen.add(key)
    # A generated paragraph cannot supply independent proof for another generated paragraph.
    # Matching submitted statements establish consistency only, not a validated lab result.
    submitted_facts = "\n".join(str(info.get(key) or "") for key in ("params", "selling_points"))
    submitted = {(kind, minutes) for kind, minutes, _ in thermal_claims(submitted_facts)}
    emitted = set()
    for kind, minutes, line in thermal_claims(str(bodies.get("listing") or "")):
        key = (kind, minutes)
        if key in submitted or key in emitted:
            continue
        emitted.add(key)
        label = "保冷" if kind == "cold" else "保温"
        found.append(finding(
            "listing", f"thermal_{kind}", "FACTUAL", "HIGH", "UNVERIFIED",
            f"Listing 声称{label} {format(minutes.normalize(), 'f')} 分钟，提交资料中未找到同类同值依据",
            "删除数字承诺，或核对对应规格及检测条件后再重新提交核验",
            line, origin="rule", evidence=[{
                "data_type": "RULE_CHECK", "source": "提交资料中的同类时长",
                "value": "没有匹配值；不是检测或法律结论",
            }],
        ))
    for item in found:
        item["origin"] = "rule"
        item["data_type"] = "RULE_CHECK"
    return found


def repair_excerpt(section: str, old: str, new: str, before: int, after: int) -> dict:
    """Capture the first differing span with context, bounded even for a large replacement."""
    shared = min(len(old), len(new))
    index = 0
    while index < shared and old[index] == new[index]:
        index += 1
    start = max(0, index - 45)

    def extract(value: str) -> str:
        return ("…" if start else "") + value[start:start + 180] + ("…" if len(value) > start + 180 else "")

    return {"section": section, "from_version": before, "to_version": after,
            "before": extract(old), "after": extract(new)}


def source_lineage(task: dict, bodies: dict, versions: dict) -> list:
    """Reference the original submission and exact saved versions without inventing sources."""
    runs = task["result"].get("agent_runs", [])
    entries = []
    for source in SOURCES:
        version = versions[source]
        run = next((row for row in reversed(runs) if row.get("section") == source
                    and row.get("state") == "completed" and row.get("output_version") == version), None)
        revision = next((row for row in task.get("revisions", {}).get(source, [])
                         if row["version"] == version), {})
        excerpt = next((line.strip() for line in bodies[source].splitlines()
                        if line.strip() and not line.lstrip().startswith(("#", "|"))), "")
        entries.append({
            "section": source, "version": version, "submitted_at": task.get("created"),
            "recorded_at": revision.get("time"), "excerpt": excerpt[:140],
            "data_type": "AI_INFERENCE" if run and not run.get("demo") else "REPORT_REVISION",
            "execution_id": run.get("execution_id") if run else None,
            "input_versions": run.get("input_versions") if run else None,
        })
    return entries


def observation_findings(raw: str, bodies: dict) -> list:
    observations, invalid = model_observations(raw, bodies)
    if invalid:
        return [finding("compliance", "audit_protocol", "QUALITY", "HIGH", "UNVERIFIED",
                        "结构化审查字段非法或原文引证不匹配", "重新审查并核对原文", dimension="ai_safety")]
    findings = []
    for item in observations:
        risk = "WARNING" if item["category"] == "QUALITY" and item["severity"] != "HIGH" else "NEEDS_REVIEW"
        findings.append(finding(
            item["source"], item["field"], item["category"], item["severity"], "SUSPECTED",
            item["problem"], item["recommended_fix"], item["original_content"],
            state=risk, origin="model", dimension="content" if item["category"] in ("QUALITY", "LOGIC") else "data_reliability",
        ))
    unique = list({entry["finding_id"]: entry for entry in findings}.values())
    for entry in unique:
        if entry.get("origin") == "model" and entry.get("category") == "QUALITY" and entry.get("severity") != "HIGH":
            entry["advisory"] = True          # 后端判定：一般文案/表达建议，非阻断
            entry["status"] = "WARNING"
    return unique


def audit_record(task_id: str, history: list, gate: dict, rules_version: int, checks: dict, *, phase: str) -> dict:
    from .release_review import RANK

    deduped, seen_keys, duplicates = [], set(), 0
    for item in gate["findings"]:
        key = (item.get("issue_code") or item.get("field"), item.get("source"),
               (item.get("original_content") or "")[:80])
        if key in seen_keys:
            duplicates += 1
            continue
        seen_keys.add(key)
        deduped.append(item)
    findings = deduped
    agent_results = {
        AGENTS[source]: max((item["status"] for item in findings if item["source"] == source),
                            default="PASS", key=RANK.get)
        for source in SOURCES
    }
    overall = gate["overall_status"]
    return {
        "audit_id": uuid4().hex, "audit_version": len(history) + 1, "task_id": task_id,
        "source_versions": gate["versions"], "rules_version": rules_version, "checks_hash": fingerprint(checks),
        "overall_status": overall, "final_status": overall, "agent_results": agent_results,
        "findings": findings, "duplicate_findings_removed": duplicates,
        "required_fixes": [item["finding_id"] for item in findings if item["auto_fixable"]],
        "summary": f"本次核验记录 {len(findings)} 项发现",
        "human_review_required": gate["human_review_required"], "reviewed_at": time.time(), "phase": phase,
        "blocking_status": gate.get("blocking_status"), "delivery_blocking": gate.get("delivery_blocking"),
        "final_recommendation": {
            "PASS": "可进入报告导出流程；平台审批和法律认证另行核实",
            "WARNING": "核对已记录的提示并随报告披露限制",
            "BLOCKED": "修正阻断项后重新核验",
            "NEEDS_REVIEW": "补充证据并提交人工核实",
        }[overall],
    }
