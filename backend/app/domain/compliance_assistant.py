"""M47 AI 整改助手：给定风险与证据，生成结构化整改建议。

约束
- 只产出"建议"，不改变风险状态，不代表已完成整改。
- 不伪造检测报告 / 证书 / 官方认证资料；required_documents 只列"需要索取/准备的清单"。
- 模型不可用或输出无法解析时，回退到确定性规则建议（不编造）。
"""
from __future__ import annotations

import json
import re

from sqlmodel import select

from ..agents.client import call_llm
from ..agents.llm_config import env_config, text_ready
from ..storage.models import ComplianceRow, RiskEvidence, Task, TaskSection
from . import compliance_workflow as wf


def session_scope():
    """复用 workflow 的会话上下文（跟随当前 repository 引擎）。"""
    return wf.session_scope()

_SYSTEM_PROMPT = """你是跨境电商合规整改顾问。根据给定的商品资料、风险项、证据与目标市场，
给出结构化整改建议。要求：
1. 只输出 JSON 对象，不要任何解释文字。
2. JSON 字段：root_cause(字符串)、remediation_steps(字符串数组)、required_documents(字符串数组)、
   suggested_listing_changes(字符串数组)、verification_requirements(字符串数组)、limitations(字符串数组)。
3. 不得编造检测报告、证书编号或官方认证；需要用户向供应商/检测机构索取的资料列入 required_documents。
4. 不确定或缺少证据时，在 limitations 中明确说明。
"""

_RULE_DOC_HINTS = {
    "红": ["第三方检测报告（按目标市场要求）", "供应商资质与材质证明"],
    "黄": ["产品规格书 / 材质说明", "供应商确认函"],
    "绿": [],
}


def _load(task_id: str, risk_id: str) -> dict:
    with session_scope() as session:
        task = session.get(Task, task_id)
        if task is None:
            raise wf.WorkflowError("TASK_NOT_FOUND", "报告任务不存在", 404)
        row = session.exec(
            select(ComplianceRow).where(
                ComplianceRow.task_id == task_id, ComplianceRow.row_key == risk_id
            )
        ).first()
        if row is None:
            raise wf.WorkflowError("RISK_NOT_FOUND", "风险不存在", 404)
        evidence = session.exec(
            select(RiskEvidence).where(
                RiskEvidence.task_id == task_id, RiskEvidence.risk_id == risk_id
            )
        ).all()
        sections = session.exec(
            select(TaskSection).where(TaskSection.task_id == task_id)
        ).all()
        # 读成普通 dict，避免会话关闭后访问 ORM 属性触发 DetachedInstanceError
        return {
            "task": {
                "product": task.product, "category": task.category,
                "market": task.market, "platform": task.platform,
            },
            "risk": {
                "item": row.item, "risk_level": row.risk_level, "basis": row.basis,
                "action": row.action, "need_verify": row.need_verify,
            },
            "evidence": [
                {"evidence_type": ev.evidence_type, "evidence_name": ev.evidence_name,
                 "evidence_id": ev.evidence_id}
                for ev in evidence
            ],
            "sections": {s.section: s.content for s in sections},
        }


def _rule_suggestion(ctx: dict) -> dict:
    risk = ctx["risk"]
    level = (risk.get("risk_level") or "").strip()
    steps = []
    if risk.get("action"):
        steps.append(f"按合规建议执行：{risk['action']}")
    if risk.get("need_verify"):
        steps.append(f"补充核验：{risk['need_verify']}")
    steps.append("完成整改后上传整改证明附件并提交复核")
    docs = list(_RULE_DOC_HINTS.get(level, []))
    if risk.get("need_verify"):
        docs.append("支撑待核实项的证据材料")
    item = risk.get("item") or ""
    return {
        "root_cause": risk.get("basis") or item or "依据不足或存在合规风险",
        "remediation_steps": steps,
        "required_documents": docs,
        "suggested_listing_changes": [f"删除或改写涉及「{item}」的表述，并保留可核实依据"] if item else [],
        "verification_requirements": ["确认目标市场与平台的现行规则版本", "人工复核整改材料完整且与风险项对应"],
        "limitations": ["本次为规则建议（未调用模型或模型不可用），不构成法律意见"],
    }


def _extract_json(raw: str) -> dict | None:
    text = (raw or "").strip()
    candidates = [text]
    m = re.search(r"```(?:json)?\s*(.*?)```", text, re.S)
    if m:
        candidates.append(m.group(1).strip())
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start:end + 1])
    for cand in candidates:
        try:
            data = json.loads(cand)
            if isinstance(data, dict):
                return data
        except (json.JSONDecodeError, ValueError):
            continue
    return None


def _normalize(data: dict) -> dict:
    def _list(value):
        if isinstance(value, list):
            return [str(v).strip() for v in value if str(v).strip()]
        if isinstance(value, str) and value.strip():
            return [value.strip()]
        return []

    return {
        "root_cause": str(data.get("root_cause") or "").strip(),
        "remediation_steps": _list(data.get("remediation_steps")),
        "required_documents": _list(data.get("required_documents")),
        "suggested_listing_changes": _list(data.get("suggested_listing_changes")),
        "verification_requirements": _list(data.get("verification_requirements")),
        "limitations": _list(data.get("limitations")),
    }


def suggest_remediation(*, task_id: str, risk_id: str, owner_id: str,
                        use_ai: bool = True, cfg: dict | None = None) -> dict:
    """生成整改建议（AI 优先，失败回退规则）。返回结构含 source / demo / limitations。"""
    ctx = _load(task_id, risk_id)
    risk = ctx["risk"]
    task = ctx["task"]
    evidence_text = "; ".join(
        f"[{ev['evidence_type']}] {ev['evidence_name'] or ev['evidence_id']}" for ev in ctx["evidence"][:10]
    ) or "无登记证据"
    base = {
        "risk_id": risk_id,
        "task_id": task_id,
        "risk_item": risk.get("item"),
        "risk_level": risk.get("risk_level"),
        "risk_basis": risk.get("basis"),
        "risk_action": risk.get("action"),
        "risk_need_verify": risk.get("need_verify"),
    }

    model_cfg = cfg or env_config()
    ready = bool(use_ai and text_ready(model_cfg))
    if ready:
        user = (
            f"商品：{task.get('product')}（类目 {task.get('category')}）\n"
            f"目标市场：{task.get('market')}；平台：{task.get('platform')}\n"
            f"风险项：{risk.get('item')}\n风险等级：{risk.get('risk_level')}\n"
            f"风险依据：{risk.get('basis')}\n合规建议：{risk.get('action')}\n待核实：{risk.get('need_verify')}\n"
            f"已有证据：{evidence_text}\n"
            f"Listing 片段：{(ctx['sections'].get('listing') or '')[:600]}\n"
            "请给出结构化整改建议 JSON。"
        )
        try:
            raw = call_llm(_SYSTEM_PROMPT, user, temperature=0.3, cfg=model_cfg)
            data = _extract_json(raw)
            if data:
                normalized = _normalize(data)
                if normalized["root_cause"] or normalized["remediation_steps"]:
                    return {
                        **base,
                        **normalized,
                        "source": "ai",
                        "demo": False,
                        "limitations": normalized["limitations"] + ["AI 建议仅供参考，不构成法律意见；整改须经人工复核"],
                    }
        except Exception:  # noqa: BLE001 - 模型异常/超时：回退规则，不中断流程
            pass

    rule = _rule_suggestion(ctx)
    return {**base, **rule, "source": "rule", "demo": True}
