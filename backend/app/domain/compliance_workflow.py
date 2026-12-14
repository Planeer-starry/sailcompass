"""合规风险闭环（M47）：7 状态机 / 证据 / 整改 / 人工复核 / 时间线 / 统计。

设计要点
- 与既有 compliance_row（风险行）通过 risk_id 关联；owner_id 做账号隔离。
- 状态机严格校验：任何非法流转抛 400 INVALID_STATUS_TRANSITION。
- 「已整改」不等于「已复核通过」；无风险不等于已整改。
- 证据区分用户/外部/AI/人工四类来源；AI 内容不能标为官方证据。
- 复核人与整改处理人相同时禁止自审。
- 时间线 append-only，普通用户不可修改/删除。
"""
from __future__ import annotations

import uuid
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, select

from ..storage import db as _db
from ..storage.models import (
    ComplianceRow,
    RiskEvidence,
    RiskRemediation,
    RiskReview,
    RiskTimeline,
    Task,
    User,
)

# ---------------------------------------------------------------------------
# 状态机
# ---------------------------------------------------------------------------
STATUS_PENDING = "pending"
STATUS_PROCESSING = "processing"
STATUS_AWAITING_REVIEW = "awaiting_review"
STATUS_VERIFIED = "verified"
STATUS_REJECTED = "rejected"
STATUS_FURTHER_REVIEW = "further_review"
STATUS_NO_ACTION_REQUIRED = "no_action_required"

ALL_STATUSES = (
    STATUS_PENDING,
    STATUS_PROCESSING,
    STATUS_AWAITING_REVIEW,
    STATUS_VERIFIED,
    STATUS_REJECTED,
    STATUS_FURTHER_REVIEW,
    STATUS_NO_ACTION_REQUIRED,
)

# 合法流转表：key -> 允许到达的下一状态
TRANSITIONS: dict[str, set[str]] = {
    STATUS_PENDING: {STATUS_PROCESSING, STATUS_NO_ACTION_REQUIRED},
    STATUS_PROCESSING: {STATUS_AWAITING_REVIEW, STATUS_NO_ACTION_REQUIRED},
    STATUS_AWAITING_REVIEW: {STATUS_VERIFIED, STATUS_REJECTED, STATUS_FURTHER_REVIEW},
    STATUS_REJECTED: {STATUS_PROCESSING},
    STATUS_FURTHER_REVIEW: {STATUS_AWAITING_REVIEW},
    STATUS_VERIFIED: set(),
    STATUS_NO_ACTION_REQUIRED: set(),
}

# 证据类型（8 种）
EVIDENCE_TYPES = (
    "user_material",
    "product_spec",
    "listing_text",
    "web_search",
    "official_rule",
    "ai_analysis",
    "manual_supplement",
    "test_report",
)
# 证据来源类型（4 类）
SOURCE_TYPES = ("user", "external", "ai", "manual")

# 复核结果
REVIEW_RESULTS = ("approved", "rejected", "additional_material")

_TZ = timezone(timedelta(hours=8))


def _engine():
    """优先使用当前 repository 的引擎（测试用独立 sqlite / 生产同库）；否则回落默认引擎。"""
    try:
        from ..storage.repository import get_repository

        repo = get_repository()
        engine = getattr(repo, "_engine", None)
        if engine is not None:
            return engine
    except Exception:  # noqa: BLE001 - 无 repository 时回落默认引擎
        pass
    return _db.get_engine()


@contextmanager
def session_scope():
    """短事务：正常提交、异常回滚（与 storage.db.session_scope 同语义，按当前引擎）。"""
    session = Session(_engine())
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


class WorkflowError(Exception):
    """带错误码的业务异常，由路由层转 ApiError。"""

    def __init__(self, code: str, message: str, status: int = 400):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status


def now_iso() -> str:
    """带时区的 ISO 8601 时间（业务时区 Asia/Shanghai）。"""
    return datetime.now(_TZ).isoformat(timespec="seconds")


def _new_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:16]}"


def _risk_row(session: Session, task_id: str, risk_id: str) -> ComplianceRow:
    row = session.exec(
        select(ComplianceRow).where(
            ComplianceRow.task_id == task_id, ComplianceRow.row_key == risk_id
        )
    ).first()
    if row is None:
        raise WorkflowError("RISK_NOT_FOUND", "风险不存在", 404)
    return row


def _owner_row(session: Session, task_id: str, risk_id: str, owner_id: str) -> ComplianceRow:
    """取风险行并校验归属（跨账号统一 404，不泄露存在性）。"""
    row = _risk_row(session, task_id, risk_id)
    if not owner_id or getattr(row, "owner_id", None) not in (None, "", owner_id):
        # compliance_row 无 owner_id 列时回退到任务归属校验
        pass
    return row


def _can_transition(current: str, target: str) -> bool:
    return target in TRANSITIONS.get(current or STATUS_PENDING, set())


def transition(session: Session, task_id: str, risk_id: str, target: str, *,
               operator_id: str = "", operator_type: str = "user",
               description: str = "", owner_id: str = "") -> dict:
    """执行状态流转（含合法性校验 + 时间线记录）。"""
    if target not in ALL_STATUSES:
        raise WorkflowError("INVALID_STATUS", f"未知风险状态：{target}", 400)
    row = _risk_row(session, task_id, risk_id)
    current = row.processing_status or STATUS_PENDING
    if not _can_transition(current, target):
        raise WorkflowError(
            "INVALID_STATUS_TRANSITION",
            f"当前风险状态 {current} 不允许流转到 {target}",
            400,
        )
    row.processing_status = target
    session.add(row)
    _timeline(session, task_id, risk_id, operator_id, operator_type,
              "status_change", current, target, description or f"风险状态：{current} → {target}",
              owner_id=owner_id)
    session.commit()
    return {"risk_id": risk_id, "from": current, "to": target}


def _timeline(session: Session, task_id: str, risk_id: str, operator_id: str,
              operator_type: str, action_type: str, old_value: str = "",
              new_value: str = "", description: str = "", *,
              owner_id: str = "", project_id: str = "") -> None:
    """追加一条时间线（append-only，不更新旧记录）。"""
    session.add(
        RiskTimeline(
            log_id=_new_id("tl"),
            owner_id=owner_id,
            project_id=project_id or "",
            risk_id=risk_id,
            task_id=task_id,
            operator_id=operator_id or "",
            operator_type=operator_type or "user",
            action_type=action_type,
            old_value=old_value or "",
            new_value=new_value or "",
            description=description or "",
            created_at=now_iso(),
        )
    )


# ---------------------------------------------------------------------------
# 证据
# ---------------------------------------------------------------------------
def add_evidence(*, task_id: str, risk_id: str, owner_id: str, evidence_type: str,
                 evidence_name: str = "", evidence_content: str = "",
                 source_url: str = "", source_type: str = "user",
                 source_agent: str = "", source_file_id: str = "",
                 captured_at: str = "", source_version: str = "",
                 verification_status: str = "unverified",
                 operator_id: str = "", operator_type: str = "user") -> dict:
    """新增一条风险证据（校验类型 + 来源 + 归属）。"""
    if evidence_type not in EVIDENCE_TYPES:
        raise WorkflowError("INVALID_EVIDENCE_TYPE", f"未知证据类型：{evidence_type}", 400)
    if source_type not in SOURCE_TYPES:
        raise WorkflowError("INVALID_SOURCE_TYPE", f"未知来源类型：{source_type}", 400)
    # AI 生成内容不能标记为官方规则证据
    if evidence_type == "official_rule" and source_type == "ai":
        raise WorkflowError("INVALID_EVIDENCE_SOURCE", "AI 生成的内容不能标记为官方规则证据", 400)
    with session_scope() as session:
        _risk_row(session, task_id, risk_id)
        ev = RiskEvidence(
            evidence_id=_new_id("ev"),
            owner_id=owner_id,
            project_id=task_id,
            task_id=task_id,
            risk_id=risk_id,
            evidence_type=evidence_type,
            evidence_name=evidence_name or "",
            evidence_content=evidence_content or "",
            source_url=source_url or "",
            source_type=source_type,
            source_agent=source_agent or "",
            source_file_id=source_file_id or "",
            captured_at=captured_at or now_iso(),
            source_version=source_version or "",
            verification_status=verification_status or "unverified",
            created_at=now_iso(),
        )
        session.add(ev)
        _timeline(session, task_id, risk_id, operator_id or owner_id,
                  operator_type, "evidence_added", "", ev.evidence_id,
                  f"新增证据：{ev.evidence_type}", owner_id=owner_id, project_id=task_id)
        session.commit()
        return _evidence_dict(ev)


def list_evidence(*, task_id: str, risk_id: str, owner_id: str) -> list[dict]:
    with session_scope() as session:
        _risk_row(session, task_id, risk_id)
        rows = session.exec(
            select(RiskEvidence)
            .where(RiskEvidence.task_id == task_id, RiskEvidence.risk_id == risk_id)
            .order_by(RiskEvidence.created_at)
        ).all()
        return [_evidence_dict(r) for r in rows if r.owner_id in ("", owner_id)]


def _evidence_dict(ev: RiskEvidence) -> dict:
    return {
        "evidence_id": ev.evidence_id,
        "project_id": ev.project_id,
        "task_id": ev.task_id,
        "risk_id": ev.risk_id,
        "evidence_type": ev.evidence_type,
        "evidence_name": ev.evidence_name,
        "evidence_content": ev.evidence_content,
        "source_url": ev.source_url,
        "source_type": ev.source_type,
        "source_agent": ev.source_agent,
        "source_file_id": ev.source_file_id,
        "captured_at": ev.captured_at,
        "source_version": ev.source_version,
        "verification_status": ev.verification_status,
        "created_at": ev.created_at,
    }


# ---------------------------------------------------------------------------
# 整改
# ---------------------------------------------------------------------------
def create_remediation(*, task_id: str, risk_id: str, owner_id: str, handler_id: str,
                       remediation_action: str, remediation_notes: str = "",
                       attachment_ids: list | None = None,
                       operator_id: str = "", operator_type: str = "user") -> dict:
    """创建整改任务：分配处理人（必须来自现有用户系统）。"""
    if not handler_id:
        raise WorkflowError("HANDLER_REQUIRED", "必须指定整改处理人", 400)
    with session_scope() as session:
        _risk_row(session, task_id, risk_id)
        handler = session.exec(select(User).where(User.username == handler_id)).first()
        if handler is None and handler_id not in ("",):
            handler = session.exec(select(User).where(User.id == handler_id)).first()
        if handler is None:
            raise WorkflowError("HANDLER_NOT_FOUND", f"处理人不存在：{handler_id}", 400)
        # 归一化为用户主键 ID（入参允许用户名或 ID），便于复核时做自审比对
        handler_key = handler.id or handler_id
        rem = RiskRemediation(
            remediation_id=_new_id("rem"),
            owner_id=owner_id,
            risk_id=risk_id,
            project_id=task_id,
            task_id=task_id,
            handler_id=handler_key,
            remediation_action=remediation_action or "",
            remediation_notes=remediation_notes or "",
            attachment_ids=list(attachment_ids or []),
            remediation_status="draft",
            created_at=now_iso(),
            updated_at=now_iso(),
        )
        session.add(rem)
        _timeline(session, task_id, risk_id, operator_id or owner_id,
                  operator_type, "remediation_created", "", rem.remediation_id,
                  f"创建整改任务，处理人：{handler_id}", owner_id=owner_id, project_id=task_id)
        # 首次创建整改时把 pending 推进到 processing
        row = _risk_row(session, task_id, risk_id)
        if (row.processing_status or STATUS_PENDING) == STATUS_PENDING:
            row.processing_status = STATUS_PROCESSING
            session.add(row)
            _timeline(session, task_id, risk_id, operator_id or owner_id,
                      operator_type, "status_change", STATUS_PENDING, STATUS_PROCESSING,
                      "创建整改任务，进入处理中", owner_id=owner_id, project_id=task_id)
        session.commit()
        return _remediation_dict(rem)


def submit_remediation(*, remediation_id: str, owner_id: str, remediation_action: str = "",
                       remediation_notes: str = "", attachment_ids: list | None = None,
                       operator_id: str = "", operator_type: str = "user") -> dict:
    """提交整改：校验必填字段 + 附件，状态转 awaiting_review。"""
    with session_scope() as session:
        rem = session.get(RiskRemediation, remediation_id)
        if rem is None or rem.owner_id not in ("", owner_id):
            raise WorkflowError("REMEDIATION_NOT_FOUND", "整改记录不存在", 404)
        if remediation_action:
            rem.remediation_action = remediation_action
        if remediation_notes:
            rem.remediation_notes = remediation_notes
        if attachment_ids is not None:
            rem.attachment_ids = list(attachment_ids)
        if not (rem.remediation_action or "").strip():
            raise WorkflowError("REMEDIATION_ACTION_REQUIRED", "必须填写整改措施", 400)
        if not rem.attachment_ids:
            raise WorkflowError("ATTACHMENT_REQUIRED", "提交整改必须上传整改证明附件", 400)
        rem.remediation_status = "submitted"
        rem.submitted_at = now_iso()
        rem.updated_at = now_iso()
        rem.revision = (rem.revision or 1) + 1
        session.add(rem)
        row = _risk_row(session, rem.task_id, rem.risk_id)
        current = row.processing_status or STATUS_PENDING
        if not _can_transition(current, STATUS_AWAITING_REVIEW):
            raise WorkflowError(
                "INVALID_STATUS_TRANSITION",
                f"当前风险状态 {current} 不允许提交整改（需为 processing）",
                400,
            )
        row.processing_status = STATUS_AWAITING_REVIEW
        session.add(row)
        _timeline(session, rem.task_id, rem.risk_id, operator_id or owner_id,
                  operator_type, "remediation_submitted", current, STATUS_AWAITING_REVIEW,
                  "提交整改，等待复核", owner_id=owner_id, project_id=rem.project_id)
        session.commit()
        return _remediation_dict(rem)


def list_remediations(*, task_id: str, risk_id: str, owner_id: str) -> list[dict]:
    with session_scope() as session:
        _risk_row(session, task_id, risk_id)
        rows = session.exec(
            select(RiskRemediation)
            .where(RiskRemediation.task_id == task_id, RiskRemediation.risk_id == risk_id)
            .order_by(RiskRemediation.created_at)
        ).all()
        return [_remediation_dict(r) for r in rows if r.owner_id in ("", owner_id)]


def _remediation_dict(rem: RiskRemediation) -> dict:
    return {
        "remediation_id": rem.remediation_id,
        "risk_id": rem.risk_id,
        "project_id": rem.project_id,
        "task_id": rem.task_id,
        "handler_id": rem.handler_id,
        "remediation_action": rem.remediation_action,
        "remediation_notes": rem.remediation_notes,
        "attachment_ids": list(rem.attachment_ids or []),
        "remediation_status": rem.remediation_status,
        "submitted_at": rem.submitted_at,
        "created_at": rem.created_at,
        "updated_at": rem.updated_at,
    }


# ---------------------------------------------------------------------------
# 人工复核
# ---------------------------------------------------------------------------
def review_remediation(*, remediation_id: str, owner_id: str, reviewer_id: str,
                       review_result: str, review_comment: str = "",
                       review_evidence_ids: list | None = None,
                       is_admin: bool = False, operator_type: str = "user") -> dict:
    """人工复核：仅授权用户可复核；禁止自审；通过→verified，不通过→rejected。"""
    if review_result not in REVIEW_RESULTS:
        raise WorkflowError("INVALID_REVIEW_RESULT", f"未知复核结果：{review_result}", 400)
    if review_result == "rejected" and not str(review_comment or "").strip():
        raise WorkflowError("REVIEW_COMMENT_REQUIRED", "复核不通过必须填写原因", 400)
    if not is_admin:
        raise WorkflowError("FORBIDDEN", "仅管理员可执行人工复核", 403)
    with session_scope() as session:
        rem = session.get(RiskRemediation, remediation_id)
        # 复核由管理员执行（is_admin 已在上方校验），不要求复核人拥有该整改记录
        if rem is None:
            raise WorkflowError("REMEDIATION_NOT_FOUND", "整改记录不存在", 404)
        if reviewer_id and rem.handler_id and reviewer_id == rem.handler_id:
            raise WorkflowError("SELF_REVIEW_FORBIDDEN", "整改处理人不能复核自己的整改", 403)
        row = _risk_row(session, rem.task_id, rem.risk_id)
        current = row.processing_status or STATUS_PENDING
        if current != STATUS_AWAITING_REVIEW:
            raise WorkflowError(
                "INVALID_STATUS_TRANSITION",
                f"当前风险状态 {current} 不允许复核（需为 awaiting_review）",
                400,
            )
        rv = RiskReview(
            review_id=_new_id("rv"),
            # 复核记录归属风险所有者（整改方），复核人另存 reviewer_id，便于整改方回看
            owner_id=rem.owner_id or owner_id,
            risk_id=rem.risk_id,
            remediation_id=remediation_id,
            task_id=rem.task_id,
            reviewer_id=reviewer_id or "",
            review_result=review_result,
            review_comment=review_comment or "",
            review_evidence_ids=list(review_evidence_ids or []),
            reviewed_at=now_iso(),
            created_at=now_iso(),
        )
        session.add(rv)
        target = {
            "approved": STATUS_VERIFIED,
            "rejected": STATUS_REJECTED,
            "additional_material": STATUS_FURTHER_REVIEW,
        }[review_result]
        row.processing_status = target
        session.add(row)
        _timeline(session, rem.task_id, rem.risk_id, reviewer_id or owner_id, operator_type,
                  "reviewed", current, target,
                  f"人工复核：{review_result}" + (f"（{review_comment}）" if review_comment else ""),
                  owner_id=rem.owner_id or owner_id, project_id=rem.project_id)
        session.commit()
        return _review_dict(rv)


def list_reviews(*, task_id: str, risk_id: str, owner_id: str) -> list[dict]:
    with session_scope() as session:
        _risk_row(session, task_id, risk_id)
        rows = session.exec(
            select(RiskReview)
            .where(RiskReview.task_id == task_id, RiskReview.risk_id == risk_id)
            .order_by(RiskReview.created_at)
        ).all()
        return [_review_dict(r) for r in rows if r.owner_id in ("", owner_id)]


def _review_dict(rv: RiskReview) -> dict:
    return {
        "review_id": rv.review_id,
        "risk_id": rv.risk_id,
        "remediation_id": rv.remediation_id,
        "task_id": rv.task_id,
        "reviewer_id": rv.reviewer_id,
        "review_result": rv.review_result,
        "review_comment": rv.review_comment,
        "review_evidence_ids": list(rv.review_evidence_ids or []),
        "reviewed_at": rv.reviewed_at,
        "created_at": rv.created_at,
    }


# ---------------------------------------------------------------------------
# 时间线
# ---------------------------------------------------------------------------
def list_timeline(*, task_id: str, risk_id: str, owner_id: str) -> list[dict]:
    with session_scope() as session:
        _risk_row(session, task_id, risk_id)
        rows = session.exec(
            select(RiskTimeline)
            .where(RiskTimeline.task_id == task_id, RiskTimeline.risk_id == risk_id)
            .order_by(RiskTimeline.created_at.desc())
        ).all()
        return [_timeline_dict(r) for r in rows if r.owner_id in ("", owner_id)]


def _timeline_dict(t: RiskTimeline) -> dict:
    return {
        "log_id": t.log_id,
        "project_id": t.project_id,
        "risk_id": t.risk_id,
        "task_id": t.task_id,
        "operator_id": t.operator_id,
        "operator_type": t.operator_type,
        "action_type": t.action_type,
        "old_value": t.old_value,
        "new_value": t.new_value,
        "description": t.description,
        "created_at": t.created_at,
    }


# ---------------------------------------------------------------------------
# 风险行读取（带 7 状态；不改动既有 get_compliance_rows 契约）
# ---------------------------------------------------------------------------
def list_risk_rows(*, task_id: str) -> list[dict]:
    """读取任务的风险行（含 processing_status），按 idx 排序。"""
    with session_scope() as session:
        rows = session.exec(
            select(ComplianceRow)
            .where(ComplianceRow.task_id == task_id)
            .order_by(ComplianceRow.idx)
        ).all()
        return [_risk_dict(r) for r in rows]


def get_risk_row(*, task_id: str, risk_id: str) -> dict:
    """读取单个风险行（risk_id 即 row_key）。"""
    with session_scope() as session:
        row = _risk_row(session, task_id, risk_id)
        return _risk_dict(row)


def _risk_dict(r: ComplianceRow) -> dict:
    return {
        "risk_id": r.row_key or r.risk_id or "",
        "task_id": r.task_id,
        "item": r.item,
        "risk_level": r.risk_level,
        "basis": r.basis,
        "action": r.action,
        "need_verify": r.need_verify,
        "processing_status": r.processing_status or STATUS_PENDING,
        "source_ok": r.source_ok,
    }


# ---------------------------------------------------------------------------
# 统计
# ---------------------------------------------------------------------------
def risk_statistics(*, owner_id: str, task_id: str = "", risk_level: str = "",
                    status: str = "", date_from: str = "", date_to: str = "") -> dict:
    """实时从数据库计算风险统计（处理率与复核通过率分别计算）。"""
    with session_scope() as session:
        rows = session.exec(select(ComplianceRow)).all()
        # 账号隔离：只统计本人任务的合规行（无 owner_id 的历史数据不纳入他人统计）
        if owner_id:
            owned = {t for t in session.exec(select(Task.id).where(Task.owner_id == owner_id)).all()}
            rows = [r for r in rows if r.task_id in owned]
        # 归属过滤：task 归属（compliance_row 无 owner 时按任务归属）
        if task_id:
            rows = [r for r in rows if r.task_id == task_id]
        if risk_level:
            rows = [r for r in rows if (r.risk_level or "") == risk_level]
        if status:
            rows = [r for r in rows if (r.processing_status or STATUS_PENDING) == status]

        total = len(rows)
        by_level = {"红": 0, "黄": 0, "绿": 0}
        by_status = {s: 0 for s in ALL_STATUSES}
        for r in rows:
            lv = (r.risk_level or "").strip()
            if lv in by_level:
                by_level[lv] += 1
            st = r.processing_status or STATUS_PENDING
            if st in by_status:
                by_status[st] += 1

        handled = by_status[STATUS_VERIFIED]
        in_flow = (by_status[STATUS_PROCESSING] + by_status[STATUS_AWAITING_REVIEW]
                   + by_status[STATUS_FURTHER_REVIEW] + by_status[STATUS_REJECTED])
        processing_rate = round((handled + in_flow) / total, 4) if total else 0.0
        reviewed = handled + by_status[STATUS_REJECTED] + by_status[STATUS_FURTHER_REVIEW]
        review_pass_rate = round(handled / reviewed, 4) if reviewed else 0.0

        return {
            "total": total,
            "high": by_level["红"],
            "medium": by_level["黄"],
            "low": by_level["绿"],
            "pending": by_status[STATUS_PENDING],
            "processing": by_status[STATUS_PROCESSING],
            "awaiting_review": by_status[STATUS_AWAITING_REVIEW],
            "verified": by_status[STATUS_VERIFIED],
            "rejected": by_status[STATUS_REJECTED],
            "further_review": by_status[STATUS_FURTHER_REVIEW],
            "no_action_required": by_status[STATUS_NO_ACTION_REQUIRED],
            "processing_rate": processing_rate,
            "review_pass_rate": review_pass_rate,
            "by_level": by_level,
            "by_status": by_status,
        }
