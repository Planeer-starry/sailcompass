"""合规报告生成（M47）：完整审查报告 / 整改报告 / 复核报告。

- 全部数据来自数据库真实记录（任务、四 Agent 段落、风险行、证据、整改、复核、时间线）。
- 审核门槛：存在未解决风险（pending / processing / awaiting_review / rejected /
  further_review）时，`review` 报告不得标记通过；`full` 报告可以生成，但必须
  明确标识未解决风险并返回 blocked_reasons。
- 报告落盘：backend/data/compliance_reports/<report_id>.pdf（可配置 COMPLIANCE_REPORT_DIR）。
- 三类报告共用一份渲染实现（PyMuPDF，复用 exporters/pdf._Writer）。
"""
from __future__ import annotations

import os
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

from sqlmodel import select

from ..storage.models import (
    ComplianceReport,
    ComplianceRow,
    RiskEvidence,
    RiskRemediation,
    RiskReview,
    RiskTimeline,
    Task,
    TaskSection,
)
from . import compliance_workflow as wf


def session_scope():
    """复用 workflow 的会话上下文（跟随当前 repository 引擎）。"""
    return wf.session_scope()

APP_DIR = Path(__file__).resolve().parent.parent
REPORT_DIR_ENV = "COMPLIANCE_REPORT_DIR"
DEFAULT_REPORT_DIR = APP_DIR / "data" / "compliance_reports"

REPORT_TYPES = ("full", "remediation", "review")
CLOSED_STATUSES = {wf.STATUS_VERIFIED, wf.STATUS_NO_ACTION_REQUIRED}

_TZ = timezone(timedelta(hours=8))


def _now_iso() -> str:
    return datetime.now(_TZ).isoformat(timespec="seconds")


def report_dir() -> Path:
    raw = os.getenv(REPORT_DIR_ENV, "").strip()
    base = Path(raw) if raw else DEFAULT_REPORT_DIR
    base.mkdir(parents=True, exist_ok=True)
    return base


def _new_id() -> str:
    return f"rpt-{uuid.uuid4().hex[:16]}"


def _safe(s: str, limit: int = 120) -> str:
    return str(s or "").replace("\n", " ").strip()[:limit]


# ---------------------------------------------------------------------------
# 数据装配
# ---------------------------------------------------------------------------
def _load_context(task_id: str, owner_id: str) -> dict:
    """一次性读出报告所需的所有数据（只读）。"""
    with session_scope() as session:
        task = session.get(Task, task_id)
        if task is None:
            raise wf.WorkflowError("TASK_NOT_FOUND", "报告任务不存在", 404)
        rows = session.exec(
            select(ComplianceRow)
            .where(ComplianceRow.task_id == task_id)
            .order_by(ComplianceRow.idx)
        ).all()
        risks = []
        for r in rows:
            risks.append({
                "risk_id": r.row_key or r.risk_id or "",
                "row_key": r.row_key or r.risk_id or "",
                "item": r.item,
                "risk_level": r.risk_level,
                "basis": r.basis,
                "action": r.action,
                "need_verify": r.need_verify,
                "processing_status": r.processing_status or wf.STATUS_PENDING,
                "source_ok": r.source_ok,
            })
        evidence = session.exec(
            select(RiskEvidence).where(RiskEvidence.task_id == task_id)
        ).all()
        remediations = session.exec(
            select(RiskRemediation).where(RiskRemediation.task_id == task_id)
        ).all()
        reviews = session.exec(
            select(RiskReview).where(RiskReview.task_id == task_id)
        ).all()
        timeline = session.exec(
            select(RiskTimeline).where(RiskTimeline.task_id == task_id)
        ).all()
        section_rows = session.exec(
            select(TaskSection).where(TaskSection.task_id == task_id)
        ).all()
        sections = {s.section: (s.content or s.raw or "") for s in section_rows if (s.content or s.raw)}
        return {
            "task": {
                "task_id": task.id,
                "product": task.product,
                "market": task.market,
                "platform": task.platform,
                "category": task.category,
                "status": task.status,
                "created_at": task.created_at,
                "demo": bool(task.demo),
                "workflow_version": getattr(task, "workflow_version", 1),
            },
            "sections": sections,
            "risks": risks,
            # 转成普通 dict（会话关闭后不再访问 ORM 属性）
            "evidence": [wf._evidence_dict(ev) for ev in evidence],
            "remediations": [wf._remediation_dict(rem) for rem in remediations],
            "reviews": [wf._review_dict(rv) for rv in reviews],
            "timeline": [wf._timeline_dict(t) for t in timeline],
        }


def _gate(risks: list[dict]) -> tuple[bool, list[str], dict]:
    """审核门槛：未解决风险 → 不允许标记通过，返回阻断原因和统计。"""
    reasons: list[str] = []
    by_status = {s: 0 for s in wf.ALL_STATUSES}
    for r in risks:
        st = r["processing_status"]
        by_status[st] = by_status.get(st, 0) + 1
    for st in (wf.STATUS_PENDING, wf.STATUS_PROCESSING, wf.STATUS_AWAITING_REVIEW,
               wf.STATUS_REJECTED, wf.STATUS_FURTHER_REVIEW):
        count = by_status.get(st, 0)
        if count:
            reasons.append(f"存在 {count} 项风险状态为 {st}，尚未完成整改与复核")
    if risks and all(by_status.get(s, 0) == 0 for s in wf.ALL_STATUSES):
        reasons.append("风险状态数据缺失")
    return (len(reasons) == 0), reasons, by_status


# ---------------------------------------------------------------------------
# 渲染
# ---------------------------------------------------------------------------
def _render_pdf(report_type: str, ctx: dict, gate_ok: bool, reasons: list[str],
                stats: dict, by_status: dict) -> bytes:
    from ..exporters.pdf import _Writer

    writer = _Writer()
    task = ctx["task"]
    product = _safe(task.get("product") or "未命名产品", 40)
    title_map = {
        "full": "合规审查报告",
        "remediation": "风险整改报告",
        "review": "合规复核报告",
    }
    writer.text(f"出海罗盘 · {title_map[report_type]}", size=18, color=(0.12, 0.23, 0.54), gap=4)
    writer.text(
        f"{product} · {task.get('market') or '-'} · {task.get('platform') or '-'} · {_now_iso()}",
        size=9.5, color=(0.39, 0.45, 0.55), gap=12,
    )

    # 结论
    writer.text("审查结论", size=14, color=(0.12, 0.23, 0.54), gap=6)
    if gate_ok:
        writer.text("审查通过：所有风险已完成整改并通过复核。", size=10.5, gap=3)
    else:
        writer.text("审查未通过：存在未解决风险，本报告不得作为“合规审查全部通过”的依据。", size=10.5, gap=3)
        for reason in reasons:
            writer.text("· " + reason, size=9.5, color=(0.71, 0.33, 0.04), gap=1, indent=8)
    writer.text(
        f"风险统计：共 {stats['total']} 项（红 {stats['high']} / 黄 {stats['medium']} / 绿 {stats['low']}）；"
        f"已复核通过 {stats['verified']}，待处理 {stats['pending']}，处理中 {stats['processing']}，"
        f"待复核 {stats['awaiting_review']}，复核不通过 {stats['rejected']}，需进一步复核 {stats['further_review']}，"
        f"无需整改 {stats['no_action_required']}。",
        size=9.5, gap=10,
    )

    # 商品与任务
    writer.text("一、商品与检测任务", size=14, color=(0.12, 0.23, 0.54), gap=6)
    writer.text(f"商品：{_safe(task.get('product'))}", size=10, gap=2)
    writer.text(f"目标市场：{task.get('market') or '-'}　平台：{task.get('platform') or '-'}　类目：{task.get('category') or '-'}", size=10, gap=2)
    writer.text(f"任务 ID：{task.get('task_id')}　状态：{task.get('status')}　模式：{'演示' if task.get('demo') else '真实'}", size=9.5, gap=2)
    writer.text(f"生成时间：{_now_iso()}", size=9.5, gap=10)

    # 四 Agent 执行摘要
    secs = ctx["sections"]
    writer.text("二、四 Agent 执行摘要", size=14, color=(0.12, 0.23, 0.54), gap=6)
    for key, label in (("product", "产品分析"), ("insight", "市场洞察"), ("listing", "Listing 优化"), ("compliance", "合规核验")):
        content = secs.get(key)
        writer.text(f"{label}：{'已生成（' + str(len(str(content))) + ' 字符）' if content else '缺失'}", size=10, gap=2)

    # 风险清单
    writer.text("三、风险详细清单", size=14, color=(0.12, 0.23, 0.54), gap=6)
    if not ctx["risks"]:
        writer.text("无风险记录。", size=10, gap=3)
    for i, r in enumerate(ctx["risks"], 1):
        writer.text(
            f"{i}. [{r['risk_level'] or '-'}] {_safe(r['item'], 60)}（状态：{r['processing_status']}）",
            size=10, gap=1,
        )
        if r["basis"]:
            writer.text("依据：" + _safe(r["basis"], 140), size=9, gap=1, indent=10)
        if r["action"]:
            writer.text("建议：" + _safe(r["action"], 140), size=9, gap=1, indent=10)
        if r["need_verify"]:
            writer.text("待核实：" + _safe(r["need_verify"], 120), size=9, gap=3, indent=10)

    # 证据来源
    writer.text("四、证据来源", size=14, color=(0.12, 0.23, 0.54), gap=6)
    if not ctx["evidence"]:
        writer.text("暂无登记证据。", size=10, gap=3)
    for ev in ctx["evidence"]:
        writer.text(
            f"· [{ev['evidence_type']}] {_safe(ev.get('evidence_name') or ev['evidence_id'], 60)}（来源：{ev['source_type']}"
            + (f"，{ev.get('source_agent')}" if ev.get("source_agent") else "") + "）",
            size=9.5, gap=1,
        )
        if ev.get("source_url"):
            writer.text("  URL：" + _safe(ev["source_url"], 120), size=9, gap=1, indent=10)
        if ev.get("captured_at"):
            writer.text("  采集时间：" + ev["captured_at"], size=9, gap=2, indent=10)

    # 整改与复核（full / revision）
    writer.text("五、整改与人工处理记录", size=14, color=(0.12, 0.23, 0.54), gap=6)
    if not ctx["remediations"]:
        writer.text("暂无整改记录。", size=10, gap=3)
    for rem in ctx["remediations"]:
        writer.text(
            f"· 整改 {rem['remediation_id']} · 处理人 {rem['handler_id']} · 状态 {rem['remediation_status']} · 提交 {rem.get('submitted_at') or '-'}",
            size=9.5, gap=1,
        )
        if rem.get("remediation_action"):
            writer.text("  措施：" + _safe(rem["remediation_action"], 140), size=9, gap=1, indent=10)
        if rem.get("remediation_notes"):
            writer.text("  说明：" + _safe(rem["remediation_notes"], 140), size=9, gap=1, indent=10)
        if rem.get("attachment_ids"):
            writer.text(f"  附件：{', '.join(map(str, rem['attachment_ids']))}", size=9, gap=2, indent=10)
    if ctx["reviews"]:
        writer.text("复核记录：", size=10.5, gap=3)
        for rv in ctx["reviews"]:
            writer.text(
                f"· 复核 {rv['review_id']} · 复核人 {rv.get('reviewer_id') or '-'} · 结果 {rv['review_result']} · {rv.get('reviewed_at') or '-'}",
                size=9.5, gap=1,
            )
            if rv.get("review_comment"):
                writer.text("  意见：" + _safe(rv["review_comment"], 140), size=9, gap=2, indent=10)

    # 未解决风险
    writer.text("六、未解决风险", size=14, color=(0.12, 0.23, 0.54), gap=6)
    open_risks = [r for r in ctx["risks"] if r["processing_status"] not in CLOSED_STATUSES]
    if not open_risks:
        writer.text("无未解决风险。", size=10, gap=3)
    for r in open_risks:
        writer.text(f"· [{r['risk_level']}] {_safe(r['item'], 60)}（{r['processing_status']}）", size=9.5, gap=1)

    return writer.save()


def _render_markdown(report_type: str, ctx: dict, gate_ok: bool, reasons: list[str],
                     stats: dict, by_status: dict) -> str:
    task = ctx["task"]
    title_map = {"full": "合规审查报告", "remediation": "风险整改报告", "review": "合规复核报告"}
    lines = [f"# 出海罗盘 · {title_map[report_type]}", ""]
    lines.append(f"- 商品：{task.get('product')}")
    lines.append(f"- 市场 / 平台：{task.get('market') or '-'} / {task.get('platform') or '-'}")
    lines.append(f"- 任务：{task.get('task_id')}（{task.get('status')}）")
    lines.append(f"- 生成时间：{_now_iso()}")
    lines.append("")
    lines.append("## 审查结论")
    if gate_ok:
        lines.append("**审查通过**：所有风险已完成整改并通过复核。")
    else:
        lines.append("**审查未通过**：存在未解决风险，本报告不得作为“合规审查全部通过”的依据。")
        for reason in reasons:
            lines.append(f"- {reason}")
    lines.append("")
    lines.append(f"风险统计：共 {stats['total']} 项（红 {stats['high']} / 黄 {stats['medium']} / 绿 {stats['low']}）；"
                 f"已复核通过 {stats['verified']}，待处理 {stats['pending']}，处理中 {stats['processing']}，"
                 f"待复核 {stats['awaiting_review']}，复核不通过 {stats['rejected']}，需进一步复核 {stats['further_review']}，"
                 f"无需整改 {stats['no_action_required']}。")
    lines.append("")
    lines.append("## 风险详细清单")
    for i, r in enumerate(ctx["risks"], 1):
        lines.append(f"{i}. [{r['risk_level'] or '-'}] {r['item']}（{r['processing_status']}）")
        if r["basis"]:
            lines.append(f"   - 依据：{r['basis']}")
        if r["action"]:
            lines.append(f"   - 建议：{r['action']}")
    lines.append("")
    lines.append("## 证据来源")
    if not ctx["evidence"]:
        lines.append("暂无登记证据。")
    for ev in ctx["evidence"]:
        lines.append(f"- [{ev['evidence_type']}] {ev.get('evidence_name') or ev['evidence_id']}（{ev['source_type']}）"
                     + (f" {ev['source_url']}" if ev.get("source_url") else ""))
    lines.append("")
    lines.append("## 整改与复核记录")
    for rem in ctx["remediations"]:
        lines.append(f"- 整改 {rem['remediation_id']} · 处理人 {rem['handler_id']} · {rem['remediation_status']} · {rem.get('submitted_at') or '-'}")
    for rv in ctx["reviews"]:
        lines.append(f"- 复核 {rv['review_id']} · {rv.get('reviewer_id') or '-'} · {rv['review_result']} · {rv.get('reviewed_at') or '-'}")
    lines.append("")
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# 对外：生成 / 查询 / 下载
# ---------------------------------------------------------------------------
def generate_report(*, task_id: str, report_type: str, owner_id: str,
                    generated_by: str = "", format: str = "pdf") -> dict:
    """生成合规报告并落盘（真实数据）。"""
    if report_type not in REPORT_TYPES:
        raise wf.WorkflowError("INVALID_REPORT_TYPE", f"未知报告类型：{report_type}", 400)
    if format not in ("pdf", "markdown"):
        raise wf.WorkflowError("INVALID_FORMAT", f"不支持的格式：{format}", 400)
    ctx = _load_context(task_id, owner_id)
    gate_ok, reasons, by_status = _gate(ctx["risks"])
    stats = wf.risk_statistics(owner_id=owner_id, task_id=task_id)

    if format == "pdf":
        payload = _render_pdf(report_type, ctx, gate_ok, reasons, stats, by_status)
        ext = "pdf"
    else:
        payload = _render_markdown(report_type, ctx, gate_ok, reasons, stats, by_status).encode("utf-8")
        ext = "md"

    report_id = _new_id()
    path = report_dir() / f"{report_id}.{ext}"
    path.write_bytes(payload)

    with session_scope() as session:
        existing = session.exec(
            select(ComplianceReport).where(
                ComplianceReport.task_id == task_id,
                ComplianceReport.report_type == report_type,
            )
        ).all()
        version = len(existing) + 1
        rec = ComplianceReport(
            report_id=report_id,
            report_type=report_type,
            project_id=task_id,
            task_id=task_id,
            owner_id=owner_id,
            generated_by=generated_by or owner_id,
            generated_at=_now_iso(),
            report_status="passed" if gate_ok else "blocked",
            blocked_reasons=reasons,
            file_path=str(path),
            report_version=version,
            summary={"stats": stats, "by_status": by_status},
        )
        session.add(rec)
        session.commit()
        return _report_dict(rec)


def _report_dict(rec: ComplianceReport) -> dict:
    return {
        "report_id": rec.report_id,
        "report_type": rec.report_type,
        "project_id": rec.project_id,
        "task_id": rec.task_id,
        "generated_by": rec.generated_by,
        "generated_at": rec.generated_at,
        "report_status": rec.report_status,
        "blocked_reasons": list(rec.blocked_reasons or []),
        "file_path": rec.file_path,
        "report_version": rec.report_version,
        "summary": rec.summary or {},
    }


def list_reports(*, task_id: str, owner_id: str, report_type: str = "") -> list[dict]:
    with session_scope() as session:
        stmt = select(ComplianceReport)
        rows = session.exec(stmt).all()
        items = [
            _report_dict(r) for r in rows
            if (not task_id or r.task_id == task_id)
            and (not report_type or r.report_type == report_type)
            and r.owner_id in ("", owner_id)
        ]
    items.sort(key=lambda x: x.get("generated_at") or "", reverse=True)
    return items


def get_report(*, report_id: str, owner_id: str) -> dict:
    with session_scope() as session:
        rec = session.get(ComplianceReport, report_id)
        if rec is None or rec.owner_id not in ("", owner_id):
            raise wf.WorkflowError("REPORT_NOT_FOUND", "报告不存在", 404)
        return _report_dict(rec)


def report_file(*, report_id: str, owner_id: str) -> tuple[Path, str, str]:
    """返回 (文件路径, media_type, 文件名)。"""
    rec = get_report(report_id=report_id, owner_id=owner_id)
    path = Path(rec["file_path"] or "")
    if not path.is_file():
        raise wf.WorkflowError("REPORT_FILE_MISSING", "报告文件不存在", 404)
    media = "application/pdf" if path.suffix.lower() == ".pdf" else "text/markdown; charset=utf-8"
    return path, media, path.name
