"""Derive release decisions from versioned review output and bounded evidence."""

import re
from urllib.parse import urlsplit

from .agent_audit import (
    CAVEAT, GROSS_MARGIN, SOURCES, audit_record, finding, independent_findings, observation_findings, submitted_margin,
    source_lineage,
)
DIMENSIONS = ("legal", "platform", "intellectual_property", "content", "data_reliability", "ai_safety")
RANK = {"PASS": 0, "WARNING": 1, "NEEDS_REVIEW": 2, "BLOCKED": 3}
CLAIM_NUMBER = re.compile(
    r"(?:市场规模|销量|月销|销售额|市场份额|好评率|评价数|关键词搜索量|月搜索量|竞品价格|利润率|"
    r"market size|market share|units sold|search volume|profit margin)[^。；\n]{0,32}\d",
    re.IGNORECASE,
)
UNCERTAINTY = re.compile(r"待核实|待确认|未经验证|假设|示例|演示|推测|估算|没有可靠|未提供|hypothetical|unverified", re.I)
AUTHORITY = re.compile(r"https?://|\b(?:CFR|U\.S\.C\.)\b|(?:法规|条例)[^。\n]{0,15}第\s*\d+\s*条", re.I)
IP_TERMS = re.compile(r"商标|著作权|版权|专利|仿冒|trademark|copyright|patent", re.I)


def registry_evidence(rules: list, info: dict, word_check: dict) -> list:
    """Report only matching sources already marked verified by the local registry."""
    hits = {item.get("word") for item in word_check.get("hits") or [] if isinstance(item, dict)}
    evidence = []
    for rule in rules:
        if not rule.get("verified") or rule.get("value") not in hits or not rule.get("source_url"):
            continue
        if any(rule.get(scope) and rule[scope] != info.get(scope) for scope in ("market", "platform", "category")):
            continue
        url = rule["source_url"]
        try:
            target = urlsplit(url)
            if target.scheme not in {"http", "https"} or not target.hostname or target.username or target.password:
                continue
        except ValueError:
            continue
        evidence.append({"rule_id": rule["id"], "value": rule["value"], "source": rule.get("source") or "",
                         "source_url": url, "collected_at": rule.get("verified_at") or None,
                         "data_type": "VERIFIED_DATA", "verification_status": "registry_reference"})
        if len(evidence) >= 12:
            break
    return evidence


def evaluate_review(checks: dict | None, rows: list, bodies: dict, versions: dict, *, demo: bool = False,
                    info: dict | None = None, observations: list | None = None) -> dict:
    checks = checks if isinstance(checks, dict) else {}
    findings = []

    def add(dimension, status, source, basis, action, quote="", *, field=None, auto_fixable=False):
        category = ("COMPLIANCE" if dimension in ("legal", "platform", "intellectual_property")
                    else "FACTUAL" if dimension == "data_reliability" else "QUALITY")
        confidence = "SUSPECTED" if status in ("BLOCKED", "WARNING") else "UNVERIFIED"
        findings.append(finding(source, field or dimension, category, "HIGH" if status == "BLOCKED" else "MEDIUM",
                                confidence, basis, action, quote, state=status, dimension=dimension,
                                auto_fixable=auto_fixable))

    for source in SOURCES:
        check = checks.get(source)
        if (not isinstance(check, dict) or check.get("status") not in ("pass", "risk", "manual_review")
                or not isinstance(check.get("summary"), str) or not check["summary"].strip()
                or check.get("version") != versions.get(source) or not str(bodies.get(source) or "").strip()):
            add("ai_safety", "NEEDS_REVIEW", source, "缺少与该正文版本对应的有效核验", "补齐正文后重新核验")
        elif check["status"] != "pass":
            add("data_reliability" if source == "insight" else "content",
                "WARNING" if demo or check["status"] == "risk" else "NEEDS_REVIEW",
                source, check["summary"][:220], "核对原始资料、修订对应段落并重新核验")

    for row in rows:
        if not isinstance(row, dict):
            add("ai_safety", "NEEDS_REVIEW", "compliance", "风险行格式无效", "重新核验")
            continue
        item, basis = str(row.get("item") or ""), str(row.get("basis") or "")
        risk = row.get("risk_level")
        if not demo and AUTHORITY.search(basis) and not UNCERTAINTY.search(basis):
            add("legal", "NEEDS_REVIEW", "compliance", "审查结果援引的法规或链接需要核对来源",
                "核对原始法规和适用范围", basis)
        if risk == "绿" and row.get("need_verify") != "是":
            continue
        action = str(row.get("action") or "核对证据后重新核验")
        text = item + " " + basis
        if IP_TERMS.search(text):
            dimension = "intellectual_property"
        elif re.search(r"平台|刊登|listing|Amazon|Shopify|TikTok|eBay|Walmart|Etsy", text, re.I):
            dimension = "platform"
        elif re.search(r"法规|法律|监管|认证|标准", text):
            dimension = "legal"
        else:
            dimension = "content"
        if risk == "红":
            level = "WARNING" if demo else "BLOCKED"
        elif risk == "黄" and row.get("need_verify") == "否":
            level = "WARNING"
        else:
            level = "WARNING" if demo else "NEEDS_REVIEW"
        add(dimension, level, "compliance", (f"{item} · {basis}" if basis else item)[:220], action[:220])

    if not demo:
        margin = submitted_margin(info or {})
        for source in SOURCES:
            for line in str(bodies.get(source) or "").splitlines():
                if CAVEAT.search(line):
                    continue
                uncited_claims = GROSS_MARGIN.sub("", line) if margin else line
                if CLAIM_NUMBER.search(uncited_claims):
                    add("data_reliability", "NEEDS_REVIEW", source, "当前流程没有接入可验真的该数值来源",
                        "删除未经验证的具体数值，保留有依据的定性描述", line,
                        field="market_metric", auto_fixable=source == "insight")
                    break
            for line in str(bodies.get(source) or "").splitlines():
                if AUTHORITY.search(line) and not UNCERTAINTY.search(line):
                    add("legal", "NEEDS_REVIEW", source, "正文引文未完成来源验证",
                        "核实发布主体、适用范围和有效期，或改为待核实描述", line)
                    break

        if info is not None:
            findings.extend(independent_findings(info, bodies))
        findings.extend(observations or [])

    overall = max((finding["status"] for finding in findings), default="WARNING" if demo else "PASS", key=RANK.get)
    # 展示/披露状态 overall_status 保留完整 findings（含 advisory）；交付资格用 blocking_status 单独计算（advisory 不阻断）。
    blocking_status = max((f["status"] for f in findings if not f.get("advisory")),
                          default="WARNING" if demo else "PASS", key=RANK.get)
    return {
        "overall_status": overall,
        "blocking_status": blocking_status,
        "delivery_blocking": blocking_status in ("BLOCKED", "NEEDS_REVIEW"),
        "dimensions": {
            dimension: max((item["status"] for item in findings if item["dimension"] == dimension),
                           default="NOT_ASSESSED", key=RANK.get)
            for dimension in DIMENSIONS
        },
        "findings": findings,
        "versions": {source: versions.get(source) for source in SOURCES},
        "human_review_required": overall in {"BLOCKED", "NEEDS_REVIEW"},
        "demo": demo,
    }


def build_agent_audit(repo, task_id: str, info: dict, checks: dict, rows: list, bodies: dict, versions: dict,
                     raw: str, rules_version: int, phase: str) -> tuple[list, dict]:
    task = repo.get_task(task_id)
    history = list((task["result"] or {}).get("agent_audits") or [])
    observations = observation_findings(raw, bodies)
    gate = evaluate_review(checks, rows, bodies, versions, info=info, observations=observations)
    audit = audit_record(task_id, history, gate, rules_version, checks, phase=phase)
    audit["lineage"] = source_lineage(task, bodies, versions)
    audit["observations"] = observations
    return [*history, audit], audit
