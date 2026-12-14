"""M47 合规扩展：批量处理 + AI 整改助手 + Agent 审查接口。

原则
- 批量操作不跳过单项证据要求与复核流程：batch-submit 只接受已满足
  remediation_action + attachment_ids 的条目，逐条调用同一 submit 逻辑。
- 批量返回每项成功/失败，支持部分成功。
- AI 整改建议只是"建议"，不等于已完成整改；AI 不伪造证书/检测报告。
"""
from __future__ import annotations

import csv
import io
import json

from ..storage.models import ComplianceRow, RiskRemediation
from . import compliance_workflow as wf


def session_scope():
    """复用 workflow 的会话上下文（跟随当前 repository 引擎）。"""
    return wf.session_scope()


# ---------------------------------------------------------------------------
# 批量处理
# ---------------------------------------------------------------------------
def batch_assign(*, task_id: str, risk_ids: list[str], handler_id: str,
                 owner_id: str, operator_id: str = "") -> dict:
    """批量分配处理人：逐项执行，返回每项结果（部分成功）。"""
    results = []
    ok = 0
    for risk_id in risk_ids:
        try:
            with session_scope() as session:
                row = wf._risk_row(session, task_id, risk_id)
                current = row.processing_status or wf.STATUS_PENDING
                if current == wf.STATUS_PENDING:
                    row.processing_status = wf.STATUS_PROCESSING
                    session.add(row)
                    wf._timeline(session, task_id, risk_id, operator_id or owner_id, "user",
                                 "status_change", current, wf.STATUS_PROCESSING,
                                 f"批量分配处理人：{handler_id}", owner_id=owner_id, project_id=task_id)
                else:
                    wf._timeline(session, task_id, risk_id, operator_id or owner_id, "user",
                                 "reassigned", "", handler_id, f"批量重新分配处理人：{handler_id}",
                                 owner_id=owner_id, project_id=task_id)
                session.commit()
                row = wf._risk_row(session, task_id, risk_id)
                results.append({"risk_id": risk_id, "ok": True,
                                "processing_status": row.processing_status,
                                "handler_id": handler_id})
                ok += 1
        except wf.WorkflowError as exc:
            results.append({"risk_id": risk_id, "ok": False, "error": {"code": exc.code, "message": exc.message}})
    return {"total": len(risk_ids), "success": ok, "failed": len(risk_ids) - ok, "results": results}


def batch_submit(*, task_id: str, items: list[dict], owner_id: str, operator_id: str = "") -> dict:
    """批量提交整改：逐条走同一 submit 校验（不跳过证据/附件要求）。"""
    results = []
    ok = 0
    for item in items:
        risk_id = str(item.get("risk_id") or "")
        try:
            if not risk_id:
                raise wf.WorkflowError("VALIDATION_ERROR", "缺少 risk_id", 400)
            with session_scope() as session:
                rem = None
                if item.get("remediation_id"):
                    rem = session.get(RiskRemediation, str(item["remediation_id"]))
                else:
                    rows = session.exec(
                        select_rem(session, task_id, risk_id)
                    ).all()
                    rem = rows[-1] if rows else None
                if rem is None:
                    raise wf.WorkflowError("REMEDIATION_NOT_FOUND", "该风险没有整改记录，请先创建整改任务", 404)
                remediation_id = rem.remediation_id
            data = wf.submit_remediation(
                remediation_id=remediation_id, owner_id=owner_id,
                remediation_action=str(item.get("remediation_action") or ""),
                remediation_notes=str(item.get("remediation_notes") or ""),
                attachment_ids=item.get("attachment_ids"),
                operator_id=operator_id or owner_id,
            )
            results.append({"risk_id": risk_id, "ok": True, "remediation": data})
            ok += 1
        except wf.WorkflowError as exc:
            results.append({"risk_id": risk_id, "ok": False, "error": {"code": exc.code, "message": exc.message}})
    return {"total": len(items), "success": ok, "failed": len(items) - ok, "results": results}


def select_rem(session, task_id: str, risk_id: str):
    """风险最近一条整改记录。"""
    from sqlmodel import select

    return (
        select(RiskRemediation)
        .where(RiskRemediation.task_id == task_id, RiskRemediation.risk_id == risk_id)
        .order_by(RiskRemediation.created_at)
    )


def batch_status(*, task_id: str, risk_ids: list[str], owner_id: str) -> dict:
    """批量查询处理状态（风险状态 + 最近整改状态 + 复核结果）。"""
    results = []
    for risk_id in risk_ids:
        try:
            with session_scope() as session:
                row = wf._risk_row(session, task_id, risk_id)
                rems = session.exec(select_rem(session, task_id, risk_id)).all()
                results.append({
                    "risk_id": risk_id,
                    "ok": True,
                    "processing_status": row.processing_status or wf.STATUS_PENDING,
                    "risk_level": row.risk_level,
                    "latest_remediation_status": rems[-1].remediation_status if rems else None,
                    "remediations_count": len(rems),
                })
        except wf.WorkflowError as exc:
            results.append({"risk_id": risk_id, "ok": False, "error": {"code": exc.code, "message": exc.message}})
    return {"total": len(risk_ids), "results": results}


def export_risks_csv(*, task_id: str, owner_id: str) -> bytes:
    """批量导出风险清单（CSV，UTF-8 BOM，Excel 可直接打开）。"""
    with session_scope() as session:
        rows = session.exec(
            select_risk(session, task_id)
        ).all()
        out = io.StringIO()
        writer = csv.writer(out)
        writer.writerow(["risk_id", "item", "risk_level", "processing_status", "basis", "action", "need_verify"])
        for r in rows:
            writer.writerow([
                r.row_key or r.risk_id or "",
                r.item or "",
                r.risk_level or "",
                r.processing_status or wf.STATUS_PENDING,
                r.basis or "",
                r.action or "",
                r.need_verify or "",
            ])
    return ("\ufeff" + out.getvalue()).encode("utf-8")


def select_risk(session, task_id: str):
    from sqlmodel import select

    return select(ComplianceRow).where(ComplianceRow.task_id == task_id).order_by(ComplianceRow.idx)
