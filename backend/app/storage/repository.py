"""任务仓储：Protocol 接口 + 内存实现 + SQLModel 实现 + 单例工厂 + llm_call 记录。"""
import copy
import hashlib
import json
import logging
import re
import threading
import time
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import Optional, Protocol
from uuid import uuid4

from sqlalchemy import delete, and_, case, func, or_, text, update
from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, select

from ..domain.admin_audit import record_audit
from ..settings import get_settings
from .image_slots import active_slot, slot_context, consume_memory_slot, consume_sql_slot, locked_plan
from .db import build_engine, get_engine, init_db
from .models import (
    AuditEvent,
    CertificateLookup,
    CertificateReview,
    ChatMessage,
    ComplianceChange,
    ComplianceRow,
    ComplianceRule,
    ComplianceRuleVersion,
    ComplianceScan,
    ComplianceSnapshot,
    ImageAsset,
    ImageReservation,
    LlmCall,
    NotificationRead,
    PersonalModelConfig,
    PlanMembership,
    PlanModelSelection,
    ProductSuggestion,
    ReportFeedback,
    SectionRevision,
    SkillImport,
    SkillLifecycle,
    SkillSourceSnapshot,
    SkillUpdateAudit,
    SkillUpdateCandidate,
    Task,
    TaskSection,
    UpgradeRequest,
    User,
    UserSession,
)
from .warehouse import MemoryWarehouse, SqlWarehouse
from .selection import MemorySelection, SqlSelection
from .manual_processing import MemoryManualProcessing, SqlManualProcessing
from .report_jobs import guard_memory_write, guard_sql_write, lock_task, stop_metadata
from .warehouse_planning import MemoryWarehousePlanning, SqlWarehousePlanning

MAX_TASKS = 100
MAX_REVISIONS = 20
MAX_CHAT_ROUNDS = 10
MAX_IMAGES = 60
DEFAULT_IMAGES = 60

INFO_FIELDS = ("product", "selling_points", "params", "category", "platform", "market", "languages")
SECTION_FIELDS = ("insight", "listing", "quality")
COMPLIANCE_FIELDS = ("item", "risk_level", "basis", "action", "need_verify", "action_status")
RISKY_LEVELS = ("红", "黄")
PENDING_STATUS = "待处理"
LOGGER = logging.getLogger(__name__)


# M24c：update_compliance_scan / update_skill_update_candidate 允许更新的字段白名单
# （Memory 与 Sql 两仓储共用同一集合，保证未知键过滤行为逐字段一致）
COMPLIANCE_SCAN_UPDATE_FIELDS = ("status", "checked_at", "warnings_json", "applied_keys_json")
SKILL_UPDATE_CANDIDATE_UPDATE_FIELDS = (
    "status",
    "revision",
    "summary",
    "change_ids_json",
    "proposed_patch",
    "applied_at",
    "applied_by",
)


class UsernameTakenError(Exception):
    """Username uniqueness conflict in either repository."""


class DuplicateSkillImportError(Exception):
    """同账号同内容重复导入（数据库唯一约束兜底）。"""

    def __init__(self, digest: str = ""):
        self.digest = digest
        super().__init__("duplicate skill import")


class AdminOpError(Exception):
    """M25 管理操作失败：code/message/status/details 由路由层转换为既有错误结构。

    成功路径的审计与业务写入同事务（record_audit → 同 session/append 提交）；
    本异常仅在业务拒绝路径抛出，rejected 审计由路由层独立写入。
    """

    def __init__(self, code: str, message: str, status: int, details: Optional[dict] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details or {}


DAY_SECONDS = 86400
GRANTABLE_MEMBERSHIP_STATUSES = ("none", "expired", "revoked")
VALID_DURATION_DAYS = (30, 90)


def _derive_membership_status(membership: Optional[dict], now: float) -> str:
    """权益状态读时派生：active 且到期等于/早于 now → expired（不写回）。"""
    if membership is None:
        return "none"
    status = membership.get("status") or "none"
    if status == "active" and (membership.get("expires_at") or 0.0) <= now:
        return "expired"
    return status


class DuplicateComplianceRecordError(Exception):
    """M24c 合规域记录重复主键 / 唯一约束冲突（Memory 与 Sql 同名同语义）。"""

    def __init__(self, record_id: str = ""):
        self.record_id = record_id
        super().__init__(f"duplicate compliance record: {record_id}")


class SkillImportNotFoundError(Exception):
    """M24c：按 id 更新导入正文时 Skill 导入记录不存在。"""

    def __init__(self, import_id: str = ""):
        self.import_id = import_id
        super().__init__(f"skill import not found: {import_id}")


class TaskRepository(Protocol):
    def archive_counts(self, owner_id: str) -> dict[str, int]: ...

    def quota_usage(self, owner_id: str, month_start: float) -> dict: ...

    def image_slots(self, owner_id: str, count: int): ...
    """任务 / 版本 / 追问读写的统一接口。"""

    warehouse: MemoryWarehouse | SqlWarehouse

    # M36：仓库补货规划（在途货件行 / 库存池 / 促销活动）
    planning: MemoryWarehousePlanning | SqlWarehousePlanning

    def create_task(self, owner_id: str = "") -> str: ...

    def create_task_once(self, task_id: str, owner_id: str, info: dict, request_hash: str, *,
                         enforce_quota: bool = False, initial: dict | None = None) -> bool: ...

    def get_task(self, task_id: str) -> Optional[dict]: ...

    def add_report_feedback(self, feedback_id: str, task_id: str, section: str, rating: str, comment: str) -> bool: ...

    def add_product_suggestion(self, suggestion_id: str, owner_id: str, category: str, content: str) -> bool: ...

    def delete_task(self, task_id: str, owner_id: Optional[str] = None) -> str: ...

    def update_task(self, task_id: str, **kwargs) -> None: ...

    def expired_reports(self, now: float, created_before: float) -> list[tuple[str, dict]]: ...

    def interrupt_report(self, task_id: str, expected: dict, now: float, *, cancelled: bool) -> bool: ...

    def claim_report_retry(self, task_id: str, review: dict | None, *, expired_lease: dict | None = None,
                           reservation: dict | None = None, expected_original: tuple[str, str] | None = None) -> bool: ...

    def append_result(self, task_id: str, **kwargs) -> None: ...

    def add_revision(
        self,
        task_id: str,
        section: str,
        content: str,
        instruction: str = "",
        time_value: Optional[float] = None,
        version: Optional[int] = None,
    ) -> Optional[int]: ...

    def set_current_version(self, task_id: str, section: str, version: int) -> None: ...

    def get_current_version(self, task_id: str, section: str) -> int: ...

    def set_section_time(self, task_id: str, section: str, time_value: Optional[float] = None) -> None: ...

    def get_section_time(self, task_id: str, section: str) -> Optional[float]: ...

    def get_revisions(self, task_id: str, section: str) -> list: ...

    def delete_revisions(self, task_id: str, section: str, versions: list) -> int: ...

    def get_chat_history(self, task_id: str, tab: str) -> list: ...

    def append_chat(self, task_id: str, tab: str, question: str, answer: str) -> None: ...

    def get_compliance_rows(self, task_id: str) -> list: ...

    def set_compliance_status(self, task_id: str, row_key: str, status: str) -> Optional[dict]: ...

    def pending_compliance_count(self, task_id: str) -> int: ...

    def add_compliance_snapshot(self, task_id: str, section_versions: dict, rows: list,
                                rules_version: int = 0, checks: dict | None = None) -> int: ...

    def list_compliance_snapshots(self, task_id: str) -> list[dict]: ...

    def get_compliance_snapshot(self, task_id: str, versions: dict) -> Optional[dict]: ...

    # M27：recheck 组合提交（合规行 + 段时间 + 快照 + review + 清标记，单锁/单 session 原子）；
    # M28：快照段集 section_versions 由调用方按任务版本组装（storage 不 import domain 既有约束保持）
    def commit_compliance_recheck(self, task_id: str, rows: list, raw: str, checks: dict | None,
                                  ruleset_version: int, review: dict, section_versions: dict,
                                  *, metadata: dict | None = None, lease_id: str | None = None,
                                  expected_rows: list | None = None) -> bool: ...

    def append_audit_action(self, task_id: str, audit_id: str, event: dict) -> dict | None: ...

    def list_compliance_rules(self) -> list[dict]: ...

    def get_compliance_rule(self, rule_id: str) -> Optional[dict]: ...

    def create_compliance_rule(self, rule: dict, audit_event: Optional[dict] = None) -> dict: ...

    def update_compliance_rule(self, rule_id: str, patch: dict, expected_revision: int,
                               audit_event: Optional[dict] = None) -> Optional[dict]: ...

    def get_rules_version(self) -> int: ...

    def bump_rules_version(self) -> int: ...

    def get_section_content_by_version(
        self, task_id: str, section: str, version: int
    ) -> Optional[str]: ...

    def list_tasks(self, limit: int = 10, owner_id: Optional[str] = None) -> list: ...

    def cleanup(self) -> None: ...

    def record_llm_call(self, **kwargs) -> None: ...

    def admin_usage_aggregate(self, from_ts: float, to_ts: float, *, breakdown: bool = False,
                              model: str | None = None, tool: str | None = None) -> dict: ...

    def list_llm_calls(self, task_id: str) -> list[dict]: ...

    # M25：管理后台（列表 / 事务写 / 审计）；after_key 为 (排序键, id) 游标位置
    def admin_list_users(self, q: str, limit: int, after_key, *, now: float = 0,
                         status: str = "", plan: str = "") -> dict: ...

    def admin_update_user_status(self, user_id: str, new_status: str, expected_version: int,
                                 actor: dict, request_id: str, reason: str, now: float) -> dict: ...

    def admin_list_memberships(self, q: str, limit: int, after_key) -> dict: ...

    def admin_membership_action(self, user_id: str, action: str, duration_days,
                                expected_version: int, actor: dict, request_id: str, reason: str, now: float,
                                plan_id: str = "pro") -> dict: ...

    def admin_list_audit(self, q: str, actions, limit: int, after_key, *,
                         actor: str = "", action: str = "", since: str = "", before: str = "") -> dict: ...

    def admin_overview(self, now: float) -> dict: ...
    def admin_task_activity(self, start: float, days: int) -> list[int]: ...

    def append_audit_event(self, event: dict) -> None: ...

    def admin_write_audit_event(self, event: dict) -> None: ...

    def add_image(
        self,
        kind: str,
        scene: str,
        url: str,
        demo: bool,
        task_id: str = "",
        storage: str = "local",
        owner_id: str = "",
        data: bytes = b"",
        format: str = "",
        object_key: str = "",
    ) -> dict: ...

    def get_image(self, asset_id: int) -> Optional[dict]: ...

    def list_source_images(self, limit: int = 10, owner_id: Optional[str] = None) -> list: ...

    def list_images(self, limit: int = DEFAULT_IMAGES, owner_id: Optional[str] = None) -> list: ...

    def get_image_any(self, asset_id: int) -> Optional[dict]: ...

    def soft_delete_images(self, asset_ids: list) -> int: ...

    def set_image_object(self, asset_id: int, object_key: str, image_format: str) -> None: ...

    def create_user(self, username: str, password_hash: str, role: str = "user") -> dict: ...

    def get_user_by_username(self, username: str) -> Optional[dict]: ...

    def get_user_by_id(self, user_id: str) -> Optional[dict]: ...

    def create_session(
        self, token_hash: str, user_id: str, created_at: float, expires_at: float
    ) -> None: ...

    def get_session_by_token_hash(self, token_hash: str) -> Optional[dict]: ...

    def delete_session(self, token_hash: str) -> None: ...

    # M15：个人模型配置（密钥加密后落库，只写不读）
    def save_personal_model(
        self, user_id: str, kind: str, base_url: str, model: str, api_key_enc: str
    ) -> dict: ...

    def get_personal_model(self, user_id: str, kind: str) -> Optional[dict]: ...

    def list_personal_models(self, user_id: str) -> list[dict]: ...

    def delete_personal_model(self, user_id: str, kind: str) -> bool: ...

    # M15：通知已读状态
    def mark_notification_read(self, user_id: str, notification_id: str) -> None: ...

    def list_read_notifications(self, user_id: str) -> set[str]: ...

    # M15：套餐升级申请（同账号同套餐幂等）
    def get_upgrade_request(self, user_id: str, plan_id: str) -> Optional[dict]: ...

    def create_upgrade_request(
        self, request_id: str, user_id: str, plan_id: str, status: str = "pending"
    ) -> dict: ...

    # M15：证书查询与人工复核（按账号隔离）
    def save_certificate_lookup(
        self,
        lookup_id: str,
        user_id: str,
        scheme: str,
        number: str,
        match: str,
        validity: str,
        checked_at: str,
        summary: str,
        record: Optional[dict],
        sources: list,
        demo: bool,
        context_task_id: str = "",
    ) -> dict: ...

    def get_certificate_lookup(self, user_id: str, lookup_id: str) -> Optional[dict]: ...

    def certificate_history(self, user_id: str, task_id: str = "", limit: int = 50) -> dict: ...

    def create_certificate_review(
        self,
        review_id: str,
        user_id: str,
        lookup_id: str,
        outcome: str,
        checked_fields: list,
        source_url: str,
        note: str,
        certificate: dict,
        context_task_id: str = "",
    ) -> dict: ...

    # M18：专业版会员权益
    def get_plan_membership(self, user_id: str) -> Optional[dict]: ...

    def upsert_plan_membership(
        self, user_id: str, plan_id: str, status: str, starts_at: float, expires_at: float
    ) -> dict: ...

    # M18：专业版 AI 模型选择
    def list_plan_model_selections(self, user_id: str) -> list[dict]: ...

    def save_plan_model_selection(
        self, user_id: str, capability: str, model_id: str
    ) -> dict: ...

    # M18：专业版 Skill 导入
    def list_skill_imports(self, user_id: str) -> list[dict]: ...

    def get_skill_import_by_digest(self, user_id: str, digest: str) -> Optional[dict]: ...

    def create_skill_import(
        self,
        import_id: str,
        user_id: str,
        name: str,
        description: str,
        original_filename: str,
        content: str,
        digest: str,
    ) -> dict: ...

    # M24c：合规扫描与 Skill 生命周期（C-STORAGE@1）
    def create_compliance_scan(self, scan_id: str, status: str, created_at: float) -> dict: ...

    def get_compliance_scan(self, scan_id: str) -> Optional[dict]: ...

    def list_compliance_scans(self) -> list[dict]: ...

    def update_compliance_scan(self, scan_id: str, **fields) -> dict: ...

    def create_compliance_change(
        self,
        change_id: str,
        scan_id: str,
        kind: str,
        title: str,
        summary: str,
        market: str,
        effective_date: Optional[str],
        sources_json: str,
        created_at: float,
    ) -> dict: ...

    def list_compliance_changes(self, scan_id: str) -> list[dict]: ...

    def create_skill_update_candidate(
        self,
        candidate_id: str,
        scan_id: str,
        skill_id: str,
        scope: str,
        revision: int,
        summary: str,
        change_ids_json: str,
        status: str,
        proposed_patch: str,
        created_at: float,
    ) -> dict: ...

    def get_skill_update_candidate(self, candidate_id: str) -> Optional[dict]: ...

    def list_skill_update_candidates(self, scan_id: str) -> list[dict]: ...

    def update_skill_update_candidate(self, candidate_id: str, **fields) -> dict: ...

    def get_skill_lifecycle(self, skill_id: str, scope: str) -> Optional[dict]: ...

    def upsert_skill_lifecycle(
        self,
        skill_id: str,
        scope: str,
        owner_id: str,
        enabled: bool,
        revision: int,
        updated_at: float,
    ) -> dict: ...

    def list_skill_lifecycles(self, scope: Optional[str] = None) -> list[dict]: ...

    def upsert_skill_source_snapshot(
        self, url: str, content_hash: str, body_hash: str, fetched_at: float
    ) -> dict: ...

    def get_skill_source_snapshot(self, url: str) -> Optional[dict]: ...

    def create_skill_update_audit(
        self,
        audit_id: str,
        scan_id: str,
        candidate_id: str,
        skill_id: str,
        scope: str,
        old_revision: int,
        new_revision: int,
        old_content: str,
        operator_id: str,
        sources_json: str,
        applied_at: float,
    ) -> dict: ...

    def list_skill_update_audits(self, scan_id: str) -> list[dict]: ...

    def get_skill_import(self, import_id: str) -> Optional[dict]: ...

    def list_all_skill_imports(self) -> list[dict]: ...

    def update_skill_import_content(self, import_id: str, content: str) -> dict: ...


def _audit_action(audits: list | None, actions: list, audit_id: str, event: dict) -> tuple[list | None, dict | None]:
    for stored in actions:
        if stored["submission_id"] == event["submission_id"]:
            same = all(stored.get(key) == value for key, value in event.items() if key != "created_at")
            return None, stored if same else None
    if not audits or audits[-1]["audit_id"] != audit_id:
        return None, None
    if not any(row["finding_id"] == event["finding_id"] for row in audits[-1]["findings"]):
        return None, None
    return [*actions, event], event


def _default_info() -> dict:
    """契约六字段 + languages 的默认 info。"""
    info = {field: "" for field in INFO_FIELDS}
    info["languages"] = []
    return info


def _normalize_compliance(rows: list) -> list:
    """把合规行统一成契约固定的 6 键 dict，缺省的 action_status 记为「待处理」。"""
    normalized = []
    for row in rows or []:
        item = row or {}
        normalized.append({
            "item": str(item.get("item", "") or ""),
            "risk_level": str(item.get("risk_level", "") or ""),
            "basis": str(item.get("basis", "") or ""),
            "action": str(item.get("action", "") or ""),
            "need_verify": str(item.get("need_verify", "") or ""),
            "action_status": str(item.get("action_status", "") or "待处理"),
        })
    return normalized


def _compliance_row_to_dict(row: ComplianceRow) -> dict:
    """合规表行 → 契约行 dict（status 列映射为 action_status；不含 row_key，保持 6 键形状）。"""
    return {
        "item": row.item,
        "risk_level": row.risk_level,
        "basis": row.basis,
        "action": row.action,
        "need_verify": row.need_verify,
        "action_status": row.status,
    }


def _row_key(item: str, basis: str) -> str:
    """合规行稳定标识：同 item|basis 在内存与 SQL 两类仓储中得到同一 key。"""
    return hashlib.sha1(f"{item}|{basis}".encode()).hexdigest()


def _user_row_to_dict(row: User) -> dict:
    """用户表行 → dict（含口令哈希，仅供服务端鉴权使用，禁止直接回给前端）。"""
    return {
        "id": row.id,
        "username": row.username,
        "password_hash": row.password_hash,
        "role": row.role,
        "status": getattr(row, "status", None) or "active",
        "version": int(getattr(row, "version", 0) or 1),
        "created_at": row.created_at,
    }


def _normalize_versions(versions: dict) -> dict:
    """快照版本组合统一成 {str 段名: int 版本}，便于跨仓储按字典相等匹配。"""
    return {str(key): int(value) for key, value in (versions or {}).items()}


def _personal_model_to_dict(row: PersonalModelConfig) -> dict:
    """个人模型配置表行 → dict（含加密密钥列，仅供内部拼摘要/解密，禁止回给前端）。"""
    return {
        "user_id": row.user_id,
        "kind": row.kind,
        "base_url": row.base_url,
        "model": row.model,
        "api_key_enc": row.api_key_enc,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _upgrade_request_to_dict(row: UpgradeRequest) -> dict:
    """升级申请表行 → dict。"""
    return {
        "request_id": row.request_id,
        "user_id": row.user_id,
        "plan_id": row.plan_id,
        "status": row.status,
        "created_at": row.created_at,
    }


def _certificate_lookup_to_dict(row: CertificateLookup) -> dict:
    """证书查询表行 → 契约 dict。"""
    return {
        "id": row.id,
        "user_id": row.user_id,
        "scheme": row.scheme,
        "number": row.number,
        "match": row.match,
        "validity": row.validity,
        "checked_at": row.checked_at,
        "summary": row.summary,
        "record": copy.deepcopy(row.record) if row.record is not None else None,
        "sources": copy.deepcopy(row.sources or []),
        "demo": bool(row.demo),
        "context_task_id": row.context_task_id,
        "created_at": row.created_at,
    }


def _certificate_review_to_dict(row: CertificateReview) -> dict:
    """证书复核表行 → 契约 dict。"""
    return {
        "id": row.id,
        "user_id": row.user_id,
        "lookup_id": row.lookup_id,
        "outcome": row.outcome,
        "checked_fields": list(row.checked_fields or []),
        "source_url": row.source_url,
        "note": row.note,
        "certificate": copy.deepcopy(row.certificate or {}),
        "context_task_id": row.context_task_id,
        "created_at": row.created_at,
    }


def _plan_membership_to_dict(row: PlanMembership) -> dict:
    """会员权益表行 → dict（含 M25 乐观锁版本）。"""
    return {
        "user_id": row.user_id,
        "plan_id": row.plan_id,
        "status": row.status,
        "starts_at": row.starts_at,
        "expires_at": row.expires_at,
        "version": int(getattr(row, "version", 0) or 1),
        "created_at": row.created_at,
    }


def _plan_model_selection_to_dict(row: PlanModelSelection) -> dict:
    """模型选择表行 → dict。"""
    return {
        "user_id": row.user_id,
        "capability": row.capability,
        "model_id": row.model_id,
        "created_at": row.created_at,
    }


def _skill_import_to_dict(row: SkillImport) -> dict:
    """Skill 导入表行 → dict（含正文，仅内部使用）。"""
    return {
        "id": row.id,
        "user_id": row.user_id,
        "name": row.name,
        "description": row.description,
        "original_filename": row.original_filename,
        "content": row.content,
        "digest": row.digest,
        "created_at": row.created_at,
    }


def _compliance_scan_to_dict(row: ComplianceScan) -> dict:
    """合规扫描表行 → 契约 dict（warnings/applied_keys 为 JSON 字符串原样返回）。"""
    return {
        "id": row.id,
        "status": row.status,
        "checked_at": row.checked_at,
        "warnings_json": row.warnings_json,
        "applied_keys_json": row.applied_keys_json,
        "created_at": row.created_at,
    }


def _compliance_change_to_dict(row: ComplianceChange) -> dict:
    """合规变化表行 → 契约 dict（sources 为 JSON 字符串原样返回）。"""
    return {
        "id": row.id,
        "scan_id": row.scan_id,
        "kind": row.kind,
        "title": row.title,
        "summary": row.summary,
        "market": row.market,
        "effective_date": row.effective_date,
        "sources_json": row.sources_json,
        "created_at": row.created_at,
    }


def _skill_update_candidate_to_dict(row: SkillUpdateCandidate) -> dict:
    """候选更新表行 → 契约 dict（change_ids 为 JSON 字符串原样返回）。"""
    return {
        "id": row.id,
        "scan_id": row.scan_id,
        "skill_id": row.skill_id,
        "scope": row.scope,
        "revision": row.revision,
        "summary": row.summary,
        "change_ids_json": row.change_ids_json,
        "status": row.status,
        "proposed_patch": row.proposed_patch,
        "applied_at": row.applied_at,
        "applied_by": row.applied_by,
        "created_at": row.created_at,
    }


def _skill_lifecycle_to_dict(row: SkillLifecycle) -> dict:
    """生命周期表行 → 契约 dict（不含自增主键 id，Memory/Sql 输出形状一致）。"""
    return {
        "skill_id": row.skill_id,
        "scope": row.scope,
        "owner_id": row.owner_id,
        "enabled": row.enabled,
        "revision": row.revision,
        "updated_at": row.updated_at,
    }


def _skill_source_snapshot_to_dict(row: SkillSourceSnapshot) -> dict:
    """来源快照表行 → 契约 dict。"""
    return {
        "url": row.url,
        "content_hash": row.content_hash,
        "body_hash": row.body_hash,
        "fetched_at": row.fetched_at,
    }


def _skill_update_audit_to_dict(row: SkillUpdateAudit) -> dict:
    """审计表行 → 契约 dict（sources 为 JSON 字符串原样返回）。"""
    return {
        "id": row.id,
        "scan_id": row.scan_id,
        "candidate_id": row.candidate_id,
        "skill_id": row.skill_id,
        "scope": row.scope,
        "old_revision": row.old_revision,
        "new_revision": row.new_revision,
        "old_content": row.old_content,
        "operator_id": row.operator_id,
        "sources_json": row.sources_json,
        "applied_at": row.applied_at,
    }


def audited_snapshot_checks(checks: dict, audit_id: str) -> dict:
    """将服务端生成的审查 ID 与三项检查同快照持久化，不改旧表和对外 checks 结构。"""
    return {**checks, "_audit_id": audit_id}


def _unpack_snapshot(snapshot: dict) -> dict:
    """只处理已复制/反序列化的快照，绝不修改持久化内容。旧快照没有 _audit_id。"""
    checks = snapshot.get("checks")
    if isinstance(checks, dict) and "_audit_id" in checks:
        snapshot["audit_id"] = checks.pop("_audit_id")
    return snapshot


def _snapshot_to_dict(snapshot: ComplianceSnapshot) -> dict:
    """快照表行 → 契约 dict（rows 原样返回，保留 row_key / action_status）。"""
    return {
        "id": int(snapshot.id or 0),
        "task_id": snapshot.task_id,
        "section_versions": _normalize_versions(snapshot.section_versions),
        "rows": copy.deepcopy(snapshot.rows or []),
        "rules_version": int(snapshot.rules_version or 0),
        "created_at": snapshot.created_at,
    }


def _parse_json_text(raw: Optional[str], default):
    """TEXT JSON 列安全解析：空值给 default；脏 JSON 记日志（保留原始串，不静默吞异常）后按 default 回退。"""
    if raw is None or raw == "":
        return default
    try:
        return json.loads(raw)
    except ValueError:
        LOGGER.warning("M27: JSON 列解析失败，按默认值回退，原始串: %r", raw)
        return default


def _parse_compliance_review(raw: Optional[str], workflow_version: int) -> Optional[dict]:
    """task.compliance_review_json → review 输出：v1 恒 None；v2 列空/脏 JSON 回退 pending 默认结构。"""
    if workflow_version != 2:
        return None
    if raw is None or raw == "":
        return {"state": "pending", "checks": {}}
    try:
        return json.loads(raw)
    except ValueError:
        LOGGER.warning("M27: compliance_review_json 脏数据，按 pending 回退，原始串: %r", raw)
        return {"state": "pending", "checks": {}}


def _review_from_stored(stored, workflow_version: int) -> Optional[dict]:
    """内存任务 review 输出形状（与 SQL 列解析同形状）：v1 None；v2 空/None 回退 pending 默认。"""
    if workflow_version != 2:
        return None
    if stored is None:
        return {"state": "pending", "checks": {}}
    return copy.deepcopy(stored)


def _build_snapshot(
    task_id: str, section_versions: dict, rows: list, rules_version: int, checks: dict | None
) -> ComplianceSnapshot:
    """构造快照行；M27：checks 为 dict 时序列化进 checks_json 列，否则 NULL。"""
    return ComplianceSnapshot(
        task_id=task_id,
        section_versions=_normalize_versions(section_versions),
        rows=copy.deepcopy(rows or []),
        rules_version=int(rules_version),
        checks_json=json.dumps(checks, ensure_ascii=False) if isinstance(checks, dict) else None,
        created_at=time.time(),
    )


def _compliance_rows_in_session(session: Session, task_id: str, *, lock: bool = False) -> list:
    """在同一事务回读合规行；提交核验时锁定比对，避免覆盖期间新增的人工处理。"""
    statement = select(ComplianceRow).where(ComplianceRow.task_id == task_id).order_by(ComplianceRow.idx)
    rows = session.exec(statement.with_for_update() if lock else statement).all()
    return [
        {
            "item": row.item,
            "risk_level": row.risk_level,
            "basis": row.basis,
            "action": row.action,
            "need_verify": row.need_verify,
            "action_status": row.status,
            "row_key": row.row_key or _row_key(row.item, row.basis),
        }
        for row in rows
    ]


def _rule_to_dict(row: ComplianceRule) -> dict:
    """规则表行 → 契约 dict（键名英文、值为原始值）。"""
    return {
        "id": row.id,
        "kind": row.kind,
        "value": row.value,
        "platform": row.platform,
        "market": row.market,
        "category": row.category,
        "enabled": row.enabled,
        "revision": row.revision,
        "source": row.source,
        "source_url": row.source_url,
        "verified": row.verified,
        "verified_at": row.verified_at,
        "note": row.note,
        "created_at": row.created_at,
        "updated_at": row.updated_at,
    }


def _clamp_limit(limit: Optional[int]) -> int:
    """任务列表条数夹到 1..MAX_TASKS，None 视为默认 10。"""
    value = 10 if limit is None else int(limit)
    return max(1, min(value, MAX_TASKS))


def _clamp_image_limit(limit: Optional[int]) -> int:
    """图片列表条数夹到 1..MAX_IMAGES，None 视为默认 60。"""
    value = DEFAULT_IMAGES if limit is None else int(limit)
    return max(1, min(value, MAX_IMAGES))


LLM_CALL_FIELDS = (
    "task_id",
    "section",
    "capability",
    "provider",
    "model",
    "prompt_version",
    "latency_ms",
    "tokens_in",
    "tokens_out",
    "usage_details",
    "status",
    "error",
    "created_at",
)


def _llm_call_snapshot(row: dict) -> dict:
    """投影调用记录，缺省键补 None。"""
    return {field: row.get(field) for field in LLM_CALL_FIELDS}


# ---------------------------------------------------------------------------
# M23 全局用量统计聚合（内存版；SqlRepository.admin_usage_aggregate 为等价 SQL 实现）
# ---------------------------------------------------------------------------
ADMIN_CAPABILITIES = ("text", "vision", "image")
_BUSINESS_TZ = timezone(timedelta(hours=8))  # 与 domain 各模块 BUSINESS_TZ 同值（独立定义既有惯例）
_CURRENCY_RE = re.compile(r"[A-Z]{3}")


def _admin_usage_price(row: dict) -> tuple[Optional[str], int]:
    """行 → (currency, amount_micros)：计费快照合法定价返回，否则 (None, 0) 视为未定价。"""
    usage = row.get("usage_details")
    currency = usage.get("currency") if isinstance(usage, dict) else None
    amount = usage.get("amount_micros") if isinstance(usage, dict) else None
    if (
        isinstance(currency, str)
        and _CURRENCY_RE.fullmatch(currency)
        and type(amount) is int
        and amount >= 0
    ):
        return currency, amount
    return None, 0


def _admin_usage_groups(rows: list[dict], owner_by_task: dict, breakdown: bool = False) -> dict:
    """内存聚合：(bucket, currency) 分组，输出与 SqlRepository.admin_usage_aggregate 同构。

    - tokens_in/out 为 0 视为未上报（缺值），合计与 null 传播由 domain 层完成；
    - 成本读落库计费快照 usage_details，无合法快照的调用 currency 为 None；
    - 按业务时区 +08:00 自然日分桶（created_at 为 unix 秒）。
    """

    def _new_group() -> dict:
        return {"calls": 0, "tokens_in": 0, "tokens_out": 0, "zero_in": 0, "zero_out": 0, "amount": 0}

    stores: dict[str, dict] = {"totals": {}, "by_day": {}, "by_user": {}, "by_capability": {}}
    if breakdown:
        stores.update(by_model={}, by_tool={})
    for row in rows:
        currency, amount = _admin_usage_price(row)
        tokens_in = row.get("tokens_in") or 0
        tokens_out = row.get("tokens_out") or 0
        day = datetime.fromtimestamp(row.get("created_at") or 0, tz=_BUSINESS_TZ).strftime("%Y-%m-%d")
        owner = owner_by_task.get(row.get("task_id") or "", "")
        capability = row.get("capability") or ""
        if capability not in ADMIN_CAPABILITIES:
            capability = "other"
        dimensions = [("totals", ""), ("by_day", day), ("by_user", owner), ("by_capability", capability)]
        if breakdown:
            dimensions.extend((("by_model", row.get("model") or ""), ("by_tool", row.get("section") or "")))
        for name, bucket in dimensions:
            group = stores[name].setdefault((bucket, currency), _new_group())
            group["calls"] += 1
            group["tokens_in"] += tokens_in
            group["tokens_out"] += tokens_out
            group["zero_in"] += 1 if tokens_in == 0 else 0
            group["zero_out"] += 1 if tokens_out == 0 else 0
            group["amount"] += amount
    return {
        name: [
            {"bucket": bucket, "currency": currency, **group}
            # 输出按 (bucket, currency) 稳定排序，与 SQL 聚合的组顺序保持一致（currency None 视为 ""）。
            for (bucket, currency), group in sorted(store.items(), key=lambda item: (item[0][0], item[0][1] or ""))
        ]
        for name, store in stores.items()
    }


def _admin_usage_sql_fragments(dialect: str) -> dict:
    """按方言返回计费快照 JSON 提取与业务日表达式（语义与内存版一致）。

    sqlite 用 json1（json_valid 防损坏行）；postgresql 用 ->>（仅理论支持，未实测）。
    """
    if dialect == "postgresql":
        currency = "CASE WHEN usage_details->>'currency' ~ '^[A-Z]{3}$' THEN usage_details->>'currency' END"
        amount = "CASE WHEN usage_details->>'amount_micros' ~ '^[0-9]+$' THEN (usage_details->>'amount_micros')::bigint END"
        day = "to_char(to_timestamp(created_at) AT TIME ZONE '+08:00', 'YYYY-MM-DD')"
    else:
        # typeof 而非 json_type：json_type 会把提取出的 SQL 值再当 JSON 文本解析，
        # 普通字符串（如 "USD"）会报 malformed JSON；typeof 对任意提取值安全。
        currency = (
            "CASE WHEN usage_details IS NOT NULL AND json_valid(usage_details) "
            "AND typeof(json_extract(usage_details, '$.currency')) = 'text' "
            "AND json_extract(usage_details, '$.currency') GLOB '[A-Z][A-Z][A-Z]' "
            "THEN json_extract(usage_details, '$.currency') END"
        )
        amount = (
            "CASE WHEN usage_details IS NOT NULL AND json_valid(usage_details) "
            "AND typeof(json_extract(usage_details, '$.amount_micros')) = 'integer' "
            "AND json_extract(usage_details, '$.amount_micros') >= 0 "
            "THEN json_extract(usage_details, '$.amount_micros') END"
        )
        day = "strftime('%Y-%m-%d', created_at, 'unixepoch', '+8 hours')"
    return {"currency": currency, "amount": amount, "day": day}


class MemoryRepository:
    @contextmanager
    def image_slots(self, owner_id: str, count: int):
        from ..domain import plan_limits
        with self._lock:
            now = time.time()
            held = sum(r.remaining for r in self._image_slots.values()
                       if r.owner_id == owner_id and r.expires_at > now)
            tier = plan_limits.current_tier(owner_id, self, now)
            used = self.quota_usage(owner_id, plan_limits.month_start_ts(now))
            plan_limits.check_image_count(tier, used["images_this_month"] + held, count)
            slot = ImageReservation(id=uuid4().hex, owner_id=owner_id, remaining=count, expires_at=now + 1800)
            self._image_slots[slot.id] = slot
        try:
            with slot_context(slot.id):
                yield
        finally:
            with self._lock:
                self._image_slots.pop(slot.id, None)

    def archive_counts(self, owner_id: str) -> dict[str, int]:
        def owned(item):
            # 新建任务未显式写 demo 键（默认缺省 = 非演示），这里不能要求 `is False`
            return item.get("owner_id") == owner_id and not item.get("deleted_at") and not item.get("demo")
        return {
            "reports": sum(1 for t in list(self._tasks.values()) if owned(t) and t["status"] == "done"),
            "images": sum(1 for i in list(self._images) if owned(i) and i["kind"] != "source"),
        }

    def quota_usage(self, owner_id: str, month_start: float) -> dict:
        """M51：当月用量统计（本人、未删除；项目/分析按 task 行，生图按 image 行，source 原图不计）。"""
        tasks = [
            t for t in list(self._tasks.values())
            if t.get("owner_id") == owner_id and not t.get("deleted_at")
        ]
        images = [
            i for i in list(self._images)
            if i.get("owner_id") == owner_id and not i.get("deleted_at") and i.get("kind") != "source"
        ]
        ledger = [r for r in self.selection.list(owner_id, "ai-call/v1")
                  if isinstance(r, dict) and r.get("status") == "settled"
                  and float(r.get("created_at") or 0) >= month_start]
        return {
            "projects": len(tasks),
            "analyses_this_month": sum(1 for t in tasks if float(t.get("created") or 0) >= month_start) + len(ledger),
            "images_this_month": sum(1 for i in images if float(i.get("created_at") or 0) >= month_start),
        }

    """纯内存实现：进程重启即清空。"""

    def __init__(self) -> None:
        self.warehouse = MemoryWarehouse()
        self.selection = MemorySelection()
        self.planning = MemoryWarehousePlanning()
        # M21：任务级互斥锁，保证「归属校验 + 状态校验 + 写 deleted_at」原子完成
        self._lock = threading.RLock()
        self.manual_processing = MemoryManualProcessing(self._lock, self.get_task, self.get_compliance_rows)
        self._tasks: dict[str, dict] = {}
        self._report_feedback: dict[str, tuple[str, str, str, str]] = {}
        self._product_suggestions: dict[str, tuple[str, str, str]] = {}
        self.llm_calls: list[dict] = []
        self._images: list[dict] = []
        self._next_image_id = 1
        self._image_slots: dict[str, ImageReservation] = {}
        self._snapshots: list[dict] = []
        self._snapshot_seq = 0
        self._rules: dict[str, dict] = {}
        self._rules_version = 0
        self._users: dict[str, dict] = {}
        self._auth_sessions: dict[str, dict] = {}
        self._personal_models: dict[tuple[str, str], dict] = {}
        self._notification_reads: set[tuple[str, str]] = set()
        self._upgrade_requests: dict[tuple[str, str], dict] = {}
        self._certificate_lookups: dict[str, dict] = {}
        self._certificate_reviews: dict[str, dict] = {}
        self._plan_memberships: dict[str, dict] = {}
        self._plan_model_selections: dict[tuple[str, str], dict] = {}
        self._skill_imports: dict[str, dict] = {}
        self.audit_events: list[dict] = []  # M25：管理操作审计（追加写入）
        # M24c：合规扫描 / 变化 / 候选 / 生命周期 / 来源快照 / 审计（键见各方法）
        self._compliance_scans: dict[str, dict] = {}
        self._compliance_changes: dict[str, dict] = {}
        self._skill_update_candidates: dict[str, dict] = {}
        self._skill_lifecycles: dict[tuple[str, str], dict] = {}
        self._skill_source_snapshots: dict[str, dict] = {}
        self._skill_update_audits: dict[str, dict] = {}

    def add_report_feedback(self, feedback_id: str, task_id: str, section: str, rating: str, comment: str) -> bool:
        entry = (task_id, section, rating, comment)
        with self._lock:
            return self._report_feedback.setdefault(feedback_id, entry) == entry

    def add_product_suggestion(self, suggestion_id: str, owner_id: str, category: str, content: str) -> bool:
        entry = (owner_id, category, content)
        with self._lock:
            return self._product_suggestions.setdefault(suggestion_id, entry) == entry

    def create_user(self, username: str, password_hash: str, role: str = "user") -> dict:
        user_id = "user-" + uuid4().hex[:16]
        record = {
            "id": user_id,
            "username": username,
            "password_hash": password_hash,
            "role": role,
            "status": "active",
            "version": 1,
            "created_at": time.time(),
        }
        with self._lock:
            if self.get_user_by_username(username) is not None:
                raise UsernameTakenError(username)
            self._users[user_id] = record
        return dict(record)

    def get_user_by_username(self, username: str) -> Optional[dict]:
        with self._lock:
            for record in self._users.values():
                if record["username"] == username:
                    return dict(record)
        return None

    def get_user_by_id(self, user_id: str) -> Optional[dict]:
        record = self._users.get(user_id)
        return dict(record) if record is not None else None

    def create_session(
        self, token_hash: str, user_id: str, created_at: float, expires_at: float
    ) -> None:
        self._auth_sessions[token_hash] = {
            "token_hash": token_hash,
            "user_id": user_id,
            "created_at": created_at,
            "expires_at": expires_at,
        }

    def get_session_by_token_hash(self, token_hash: str) -> Optional[dict]:
        record = self._auth_sessions.get(token_hash)
        return dict(record) if record is not None else None

    def delete_session(self, token_hash: str) -> None:
        self._auth_sessions.pop(token_hash, None)

    def save_personal_model(
        self, user_id: str, kind: str, base_url: str, model: str, api_key_enc: str
    ) -> dict:
        key = (user_id, kind)
        now = time.time()
        existing = self._personal_models.get(key)
        record = {
            "user_id": user_id,
            "kind": kind,
            "base_url": base_url,
            "model": model,
            "api_key_enc": api_key_enc,
            "created_at": existing["created_at"] if existing else now,
            "updated_at": now,
        }
        self._personal_models[key] = record
        return dict(record)

    def get_personal_model(self, user_id: str, kind: str) -> Optional[dict]:
        record = self._personal_models.get((user_id, kind))
        return dict(record) if record is not None else None

    def list_personal_models(self, user_id: str) -> list[dict]:
        items = [
            dict(record)
            for (uid, _kind), record in self._personal_models.items()
            if uid == user_id
        ]
        items.sort(key=lambda record: record["kind"])
        return items

    def delete_personal_model(self, user_id: str, kind: str) -> bool:
        return self._personal_models.pop((user_id, kind), None) is not None

    def mark_notification_read(self, user_id: str, notification_id: str) -> None:
        self._notification_reads.add((user_id, notification_id))

    def list_read_notifications(self, user_id: str) -> set[str]:
        return {nid for uid, nid in self._notification_reads if uid == user_id}

    def get_upgrade_request(self, user_id: str, plan_id: str) -> Optional[dict]:
        record = self._upgrade_requests.get((user_id, plan_id))
        return dict(record) if record is not None else None

    def create_upgrade_request(
        self, request_id: str, user_id: str, plan_id: str, status: str = "pending"
    ) -> dict:
        record = {
            "request_id": request_id,
            "user_id": user_id,
            "plan_id": plan_id,
            "status": status,
            "created_at": time.time(),
        }
        self._upgrade_requests[(user_id, plan_id)] = record
        return dict(record)

    def save_certificate_lookup(
        self,
        lookup_id: str,
        user_id: str,
        scheme: str,
        number: str,
        match: str,
        validity: str,
        checked_at: str,
        summary: str,
        record: Optional[dict],
        sources: list,
        demo: bool,
        context_task_id: str = "",
    ) -> dict:
        item = {
            "id": lookup_id,
            "user_id": user_id,
            "scheme": scheme,
            "number": number,
            "match": match,
            "validity": validity,
            "checked_at": checked_at,
            "summary": summary,
            "record": copy.deepcopy(record) if record is not None else None,
            "sources": copy.deepcopy(sources or []),
            "demo": bool(demo),
            "context_task_id": context_task_id,
            "created_at": time.time(),
        }
        self._certificate_lookups[lookup_id] = item
        return copy.deepcopy(item)

    def get_certificate_lookup(self, user_id: str, lookup_id: str) -> Optional[dict]:
        item = self._certificate_lookups.get(lookup_id)
        if item is None or item["user_id"] != user_id:
            return None
        return copy.deepcopy(item)

    def certificate_history(self, user_id: str, task_id: str = "", limit: int = 50) -> dict:
        def recent(records):
            matching = [
                item for item in list(records.values())
                if item["user_id"] == user_id and (not task_id or item["context_task_id"] == task_id)
            ]
            matching.sort(key=lambda item: (item["created_at"], item["id"]), reverse=True)
            return copy.deepcopy(matching[:limit])

        return {"lookups": recent(self._certificate_lookups), "reviews": recent(self._certificate_reviews)}

    def create_certificate_review(
        self,
        review_id: str,
        user_id: str,
        lookup_id: str,
        outcome: str,
        checked_fields: list,
        source_url: str,
        note: str,
        certificate: dict,
        context_task_id: str = "",
    ) -> dict:
        item = {
            "id": review_id,
            "user_id": user_id,
            "lookup_id": lookup_id,
            "outcome": outcome,
            "checked_fields": list(checked_fields or []),
            "source_url": source_url,
            "note": note,
            "certificate": copy.deepcopy(certificate or {}),
            "context_task_id": context_task_id,
            "created_at": time.time(),
        }
        self._certificate_reviews[review_id] = item
        return copy.deepcopy(item)

    def get_plan_membership(self, user_id: str) -> Optional[dict]:
        record = self._plan_memberships.get(user_id)
        return dict(record) if record is not None else None

    def upsert_plan_membership(
        self, user_id: str, plan_id: str, status: str, starts_at: float, expires_at: float
    ) -> dict:
        existing = self._plan_memberships.get(user_id)
        record = {
            "user_id": user_id,
            "plan_id": plan_id,
            "status": status,
            "starts_at": starts_at,
            "expires_at": expires_at,
            "created_at": existing["created_at"] if existing else time.time(),
        }
        self._plan_memberships[user_id] = record
        return dict(record)

    def list_plan_model_selections(self, user_id: str) -> list[dict]:
        return [
            dict(record)
            for (uid, _cap), record in self._plan_model_selections.items()
            if uid == user_id
        ]

    def save_plan_model_selection(
        self, user_id: str, capability: str, model_id: str
    ) -> dict:
        key = (user_id, capability)
        existing = self._plan_model_selections.get(key)
        record = {
            "user_id": user_id,
            "capability": capability,
            "model_id": model_id,
            "created_at": existing["created_at"] if existing else time.time(),
        }
        self._plan_model_selections[key] = record
        return dict(record)

    def list_skill_imports(self, user_id: str) -> list[dict]:
        items = [
            dict(record)
            for record in self._skill_imports.values()
            if record["user_id"] == user_id
        ]
        items.sort(key=lambda record: record["created_at"], reverse=True)
        return items

    def get_skill_import_by_digest(self, user_id: str, digest: str) -> Optional[dict]:
        for record in self._skill_imports.values():
            if record["user_id"] == user_id and record["digest"] == digest:
                return dict(record)
        return None

    def create_skill_import(
        self,
        import_id: str,
        user_id: str,
        name: str,
        description: str,
        original_filename: str,
        content: str,
        digest: str,
    ) -> dict:
        if self.get_skill_import_by_digest(user_id, digest) is not None:
            raise DuplicateSkillImportError(digest)
        record = {
            "id": import_id,
            "user_id": user_id,
            "name": name,
            "description": description,
            "original_filename": original_filename,
            "content": content,
            "digest": digest,
            "created_at": time.time(),
        }
        self._skill_imports[import_id] = record
        return dict(record)

    # M24c：合规扫描与 Skill 生命周期（C-STORAGE@1，Memory 与 Sql 行为一致）

    def create_compliance_scan(self, scan_id: str, status: str, created_at: float) -> dict:
        if scan_id in self._compliance_scans:
            raise DuplicateComplianceRecordError(scan_id)
        record = {
            "id": scan_id,
            "status": status,
            "checked_at": None,
            "warnings_json": "[]",
            "applied_keys_json": "[]",
            "created_at": created_at,
        }
        self._compliance_scans[scan_id] = record
        return dict(record)

    def get_compliance_scan(self, scan_id: str) -> Optional[dict]:
        record = self._compliance_scans.get(scan_id)
        return dict(record) if record is not None else None

    def list_compliance_scans(self) -> list[dict]:
        items = [dict(record) for record in self._compliance_scans.values()]
        items.sort(key=lambda record: (record["created_at"], record["id"]), reverse=True)
        return items

    def update_compliance_scan(self, scan_id: str, **fields) -> dict:
        record = self._compliance_scans.get(scan_id)
        if record is None:
            raise KeyError(scan_id)
        for key in COMPLIANCE_SCAN_UPDATE_FIELDS:
            if key in fields:
                record[key] = fields[key]
        return dict(record)

    def create_compliance_change(
        self,
        change_id: str,
        scan_id: str,
        kind: str,
        title: str,
        summary: str,
        market: str,
        effective_date: Optional[str],
        sources_json: str,
        created_at: float,
    ) -> dict:
        if change_id in self._compliance_changes:
            raise DuplicateComplianceRecordError(change_id)
        record = {
            "id": change_id,
            "scan_id": scan_id,
            "kind": kind,
            "title": title,
            "summary": summary,
            "market": market,
            "effective_date": effective_date,
            "sources_json": sources_json,
            "created_at": created_at,
        }
        self._compliance_changes[change_id] = record
        return dict(record)

    def list_compliance_changes(self, scan_id: str) -> list[dict]:
        items = [
            dict(record)
            for record in self._compliance_changes.values()
            if record["scan_id"] == scan_id
        ]
        items.sort(key=lambda record: (record["created_at"], record["id"]))
        return items

    def create_skill_update_candidate(
        self,
        candidate_id: str,
        scan_id: str,
        skill_id: str,
        scope: str,
        revision: int,
        summary: str,
        change_ids_json: str,
        status: str,
        proposed_patch: str,
        created_at: float,
    ) -> dict:
        if candidate_id in self._skill_update_candidates:
            raise DuplicateComplianceRecordError(candidate_id)
        record = {
            "id": candidate_id,
            "scan_id": scan_id,
            "skill_id": skill_id,
            "scope": scope,
            "revision": revision,
            "summary": summary,
            "change_ids_json": change_ids_json,
            "status": status,
            "proposed_patch": proposed_patch,
            "applied_at": None,
            "applied_by": None,
            "created_at": created_at,
        }
        self._skill_update_candidates[candidate_id] = record
        return dict(record)

    def get_skill_update_candidate(self, candidate_id: str) -> Optional[dict]:
        record = self._skill_update_candidates.get(candidate_id)
        return dict(record) if record is not None else None

    def list_skill_update_candidates(self, scan_id: str) -> list[dict]:
        items = [
            dict(record)
            for record in self._skill_update_candidates.values()
            if record["scan_id"] == scan_id
        ]
        items.sort(key=lambda record: (record["created_at"], record["id"]))
        return items

    def update_skill_update_candidate(self, candidate_id: str, **fields) -> dict:
        record = self._skill_update_candidates.get(candidate_id)
        if record is None:
            raise KeyError(candidate_id)
        for key in SKILL_UPDATE_CANDIDATE_UPDATE_FIELDS:
            if key in fields:
                record[key] = fields[key]
        return dict(record)

    def get_skill_lifecycle(self, skill_id: str, scope: str) -> Optional[dict]:
        record = self._skill_lifecycles.get((skill_id, scope))
        return dict(record) if record is not None else None

    def upsert_skill_lifecycle(
        self,
        skill_id: str,
        scope: str,
        owner_id: str,
        enabled: bool,
        revision: int,
        updated_at: float,
    ) -> dict:
        record = {
            "skill_id": skill_id,
            "scope": scope,
            "owner_id": owner_id,
            "enabled": bool(enabled),
            "revision": int(revision),
            "updated_at": updated_at,
        }
        self._skill_lifecycles[(skill_id, scope)] = record
        return dict(record)

    def list_skill_lifecycles(self, scope: Optional[str] = None) -> list[dict]:
        items = [
            dict(record)
            for record in self._skill_lifecycles.values()
            if scope is None or record["scope"] == scope
        ]
        items.sort(key=lambda record: (record["skill_id"], record["scope"]))
        return items

    def upsert_skill_source_snapshot(
        self, url: str, content_hash: str, body_hash: str, fetched_at: float
    ) -> dict:
        record = {
            "url": url,
            "content_hash": content_hash,
            "body_hash": body_hash,
            "fetched_at": fetched_at,
        }
        self._skill_source_snapshots[url] = record
        return dict(record)

    def get_skill_source_snapshot(self, url: str) -> Optional[dict]:
        record = self._skill_source_snapshots.get(url)
        return dict(record) if record is not None else None

    def create_skill_update_audit(
        self,
        audit_id: str,
        scan_id: str,
        candidate_id: str,
        skill_id: str,
        scope: str,
        old_revision: int,
        new_revision: int,
        old_content: str,
        operator_id: str,
        sources_json: str,
        applied_at: float,
    ) -> dict:
        if audit_id in self._skill_update_audits:
            raise DuplicateComplianceRecordError(audit_id)
        record = {
            "id": audit_id,
            "scan_id": scan_id,
            "candidate_id": candidate_id,
            "skill_id": skill_id,
            "scope": scope,
            "old_revision": old_revision,
            "new_revision": new_revision,
            "old_content": old_content,
            "operator_id": operator_id,
            "sources_json": sources_json,
            "applied_at": applied_at,
        }
        self._skill_update_audits[audit_id] = record
        return dict(record)

    def list_skill_update_audits(self, scan_id: str) -> list[dict]:
        items = [
            dict(record)
            for record in self._skill_update_audits.values()
            if record["scan_id"] == scan_id
        ]
        items.sort(key=lambda record: (record["applied_at"], record["id"]))
        return items

    def get_skill_import(self, import_id: str) -> Optional[dict]:
        record = self._skill_imports.get(import_id)
        return dict(record) if record is not None else None

    def list_all_skill_imports(self) -> list[dict]:
        items = [dict(record) for record in self._skill_imports.values()]
        items.sort(key=lambda record: record["id"])
        return items

    def update_skill_import_content(self, import_id: str, content: str) -> dict:
        record = self._skill_imports.get(import_id)
        if record is None:
            raise SkillImportNotFoundError(import_id)
        record["content"] = content
        return dict(record)

    def _new_task(self) -> dict:
        return {
            "status": "running",
            "stage": "",
            "progress": 0,
            "error": "",
            "created": time.time(),
            "owner_id": "",
            # M24a：新建任务默认 v2 五段流程
            "workflow_version": 2,
            "opportunity_score": None,
            "opportunity_reason": "",
            "opportunity_recommendation": "",
            "info": _default_info(),
            "result": {},
            "revisions": {},
            "current_versions": {},
            "section_times": {},
            "chat": {},
            "needs_review": [],
        }

    def create_task(self, owner_id: str = "") -> str:
        task_id = uuid4().hex
        self._tasks[task_id] = self._new_task()
        self._tasks[task_id]["owner_id"] = owner_id
        self.cleanup()
        return task_id

    def create_task_once(self, task_id: str, owner_id: str, info: dict, request_hash: str, *,
                         enforce_quota: bool = False, initial: dict | None = None) -> bool:
        with self._lock:
            if task_id in self._tasks:
                return False
            if enforce_quota:
                from ..domain.plan_limits import ensure_project_quota
                ensure_project_quota(owner_id, self)
            task = self._new_task()
            task["result"].update(copy.deepcopy(initial or {}))
            task["demo"] = bool(task["result"].get("demo"))
            task["owner_id"] = owner_id
            task["info"].update(copy.deepcopy(info))
            task["result"]["_request_hash"] = request_hash
            self._tasks[task_id] = task
            self.cleanup()
        return True

    def get_task(self, task_id: str) -> Optional[dict]:
        task = self._tasks.get(task_id)
        if task is None or task.get("deleted_at", 0):
            return None
        info = _default_info()
        info.update(task["info"])
        return {
            "status": task["status"],
            "stage": task["stage"],
            "progress": task["progress"],
            "error": task["error"],
            "created": task["created"],
            "owner_id": task.get("owner_id", ""),
            "workflow_version": int(task.get("workflow_version", 1)),
            "info": info,
            "result": copy.deepcopy(task["result"]),
            "revisions": {
                section: [dict(item) for item in items]
                for section, items in task["revisions"].items()
                if items
            },
            "current_versions": dict(task["current_versions"]),
            "section_times": dict(task["section_times"]),
            "needs_review": list(task.get("needs_review") or []),
            "opportunity_score": task.get("opportunity_score"),
            "opportunity_reason": task.get("opportunity_reason", ""),
            "opportunity_recommendation": task.get("opportunity_recommendation", ""),
            "compliance_review": _review_from_stored(
                task.get("compliance_review"), int(task.get("workflow_version", 1))
            ),
        }

    def delete_task(self, task_id: str, owner_id: Optional[str] = None) -> str:
        """软删除任务：归属 + 状态 + 写 deleted_at 在同一把锁内原子完成。

        返回 "deleted" / "not_found"（不存在、已删或非本人）/ "busy"（非 done/failed）。
        """
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None or task.get("deleted_at", 0):
                return "not_found"
            if owner_id is not None and task.get("owner_id", "") != owner_id:
                return "not_found"
            if task.get("status") not in ("done", "failed"):
                return "busy"
            task["deleted_at"] = time.time()
            return "deleted"

    def _append_one(self, task: dict, key: str, value) -> None:
        result = task["result"]
        if key == "demo":
            task["demo"] = bool(value)
        if key in SECTION_FIELDS:
            result[key] = value
        elif key == "compliance":
            result["compliance"] = _normalize_compliance(value)
        elif key == "compliance_raw":
            result["compliance_raw"] = value
            result.setdefault("compliance", [])
        elif key == "compliance_review":
            # M27：演示流水线初次核验经 append patch 传入——与 update_task 同语义写任务级列，不落 result
            task["compliance_review"] = copy.deepcopy(value) if value is not None else None
        else:
            result[key] = value

    def expired_reports(self, now: float, created_before: float) -> list[tuple[str, dict]]:
        with self._lock:
            return [
                (task_id, dict(lease))
                for task_id, task in self._tasks.items()
                if task.get("status") == "running" and not task.get("deleted_at") and task["workflow_version"] == 2
                for lease in [task["result"].get("_agent_lease") or {}]
                if (lease and lease.get("expires_at", now + 1) <= now) or (not lease and task["created"] <= created_before)
            ]

    def interrupt_report(self, task_id: str, expected: dict, now: float, *, cancelled: bool) -> bool:
        with self._lock:
            task = self._tasks.get(task_id)
            if not task or task.get("deleted_at") or task.get("status") != "running" or task["workflow_version"] != 2:
                return False
            if (task["result"].get("_agent_lease") or {}) != expected:
                return False
            stage, error, meta = stop_metadata(task["result"], task["stage"], now, cancelled)
            task.update(status="failed", error=error, stage=stage, result=meta)
            return True

    @guard_memory_write
    def update_task(self, task_id: str, **kwargs) -> None:
        task = self._tasks.get(task_id)
        if task is None:
            return
        for key, value in kwargs.items():
            if key == "info" and isinstance(value, dict):
                for field in INFO_FIELDS:
                    if field in value:
                        task["info"][field] = list(value[field]) if field == "languages" else value[field]
            elif key in ("status", "stage", "progress", "error", "demo", "mode_source"):
                task[key] = value
            elif key == "workflow_version":
                task["workflow_version"] = int(value)
            elif key == "needs_review":
                task["needs_review"] = list(value or [])
            elif key == "compliance_review":
                # M27：内存直存 dict（deepcopy 防外部可变引用）；None 置空（读侧 v2 回退 pending 默认）
                task["compliance_review"] = copy.deepcopy(value) if value is not None else None
            elif key in ("opportunity_score", "opportunity_reason", "opportunity_recommendation"):
                task[key] = value
            elif key == "result" and isinstance(value, dict):
                task["result"] = {}
                for result_key, result_value in value.items():
                    self._append_one(task, result_key, result_value)
            else:
                task["result"][key] = value

    def claim_report_retry(self, task_id: str, review: dict | None, *, expired_lease: dict | None = None,
                           reservation: dict | None = None, expected_original: tuple[str, str] | None = None) -> bool:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None or task.get("deleted_at"):
                return False
            if expired_lease:
                if task["status"] != "running" or task["result"].get("_agent_lease") != expired_lease:
                    return False
            elif task["status"] not in ("done", "failed"):
                return False
            if expected_original and task["result"].get(expected_original[0]) != expected_original[1]:
                return False
            changes = {} if review is None else {"compliance_review": review}
            self.update_task(task_id, status="running", error="", failed_stage="",
                             _report_preview=None, _agent_lease=reservation, **changes)
            return True

    @guard_memory_write
    def append_result(self, task_id: str, **kwargs) -> None:
        task = self._tasks.get(task_id)
        if task is None:
            return
        for key, value in kwargs.items():
            self._append_one(task, key, value)

    @guard_memory_write
    def add_revision(
        self,
        task_id: str,
        section: str,
        content: str,
        instruction: str = "",
        time_value: Optional[float] = None,
        version: Optional[int] = None,
    ) -> Optional[int]:
        task = self._tasks.get(task_id)
        if task is None or not content:
            return None
        history = task["revisions"].setdefault(section, [])
        if version is not None:
            for item in history:
                if item["version"] == version:
                    return version
        if version is None:
            version = max((item["version"] for item in history), default=0) + 1
        history.append({
            "version": int(version),
            "content": content,
            "instruction": instruction,
            "time": time_value or time.time(),
        })
        return int(version)

    @guard_memory_write
    def set_current_version(self, task_id: str, section: str, version: int) -> None:
        task = self._tasks.get(task_id)
        if task is None:
            return
        task["current_versions"][section] = max(int(version), 1)

    def get_current_version(self, task_id: str, section: str) -> int:
        task = self._tasks.get(task_id) or {}
        recorded = (task.get("current_versions") or {}).get(section)
        if recorded:
            return max(int(recorded), 1)
        history = self.get_revisions(task_id, section)
        return max((item["version"] for item in history), default=0) + 1

    @guard_memory_write
    def set_section_time(self, task_id: str, section: str, time_value: Optional[float] = None) -> None:
        task = self._tasks.get(task_id)
        if task is None:
            return
        task["section_times"][section] = time_value or time.time()

    def get_section_time(self, task_id: str, section: str) -> Optional[float]:
        task = self._tasks.get(task_id) or {}
        return (task.get("section_times") or {}).get(section)

    def get_revisions(self, task_id: str, section: str) -> list:
        task = self._tasks.get(task_id) or {}
        items = (task.get("revisions") or {}).get(section, [])
        return [dict(item) for item in sorted(items, key=lambda item: item["version"])]

    def delete_revisions(self, task_id: str, section: str, versions: list) -> int:
        task = self._tasks.get(task_id)
        if task is None:
            return 0
        history = (task.get("revisions") or {}).get(section, [])
        wanted = {int(version) for version in versions}
        kept = [item for item in history if item["version"] not in wanted]
        removed = len(history) - len(kept)
        task.setdefault("revisions", {})[section] = kept
        return removed

    def get_chat_history(self, task_id: str, tab: str) -> list:
        task = self._tasks.get(task_id) or {}
        return [{"role": msg["role"], "content": msg["content"]} for msg in task.get("chat", {}).get(tab, [])]

    def append_chat(self, task_id: str, tab: str, question: str, answer: str) -> None:
        task = self._tasks.get(task_id)
        if task is None:
            return
        messages = task["chat"].setdefault(tab, [])
        messages.append({"role": "user", "content": question})
        messages.append({"role": "assistant", "content": answer})
        overflow = len(messages) - MAX_CHAT_ROUNDS * 2
        if overflow > 0:
            del messages[:overflow]

    def get_compliance_rows(self, task_id: str) -> list:
        task = self._tasks.get(task_id)
        if task is None:
            return []
        rows = _normalize_compliance(task["result"].get("compliance"))
        return [{**row, "row_key": _row_key(row["item"], row["basis"])} for row in rows]

    def set_compliance_status(self, task_id: str, row_key: str, status: str) -> Optional[dict]:
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None:
                return None
            rows = _normalize_compliance(task["result"].get("compliance"))
            for row in rows:
                if _row_key(row["item"], row["basis"]) == row_key:
                    row["action_status"] = status
                    task["result"]["compliance"] = rows
                    return {**row, "row_key": row_key}
            return None

    def pending_compliance_count(self, task_id: str) -> int:
        task = self._tasks.get(task_id)
        if task is None:
            return 0
        rows = _normalize_compliance(task["result"].get("compliance"))
        return sum(
            1 for row in rows
            if row["risk_level"] in RISKY_LEVELS and row["action_status"] == PENDING_STATUS
        )

    def list_compliance_rules(self) -> list[dict]:
        items = [copy.deepcopy(rule) for rule in self._rules.values()]
        items.sort(key=lambda rule: (
            rule["kind"] or "",
            rule["platform"] or "",
            rule["market"] or "",
            rule["category"] or "",
            rule["value"] or "",
        ))
        return items

    def get_compliance_rule(self, rule_id: str) -> Optional[dict]:
        rule = self._rules.get(rule_id)
        return copy.deepcopy(rule) if rule is not None else None

    def create_compliance_rule(self, rule: dict, audit_event: Optional[dict] = None) -> dict:
        rule_id = rule["id"]
        if rule_id in self._rules:
            raise ValueError("RULE_DUPLICATE")
        now = time.time()
        record = {
            "id": rule_id,
            "kind": rule.get("kind", ""),
            "value": rule.get("value", ""),
            "platform": rule.get("platform"),
            "market": rule.get("market"),
            "category": rule.get("category"),
            "enabled": bool(rule.get("enabled", True)),
            "revision": 1,
            "source": rule.get("source", ""),
            "source_url": rule.get("source_url", ""),
            "verified": bool(rule.get("verified", False)),
            "verified_at": rule.get("verified_at", 0.0),
            "note": rule.get("note", ""),
            "created_at": now,
            "updated_at": now,
        }
        self._rules[rule_id] = record
        if audit_event:
            self.append_audit_event(audit_event)  # M25：与规则写入同事务（内存顺序原子）
        self.bump_rules_version()
        return copy.deepcopy(record)

    def update_compliance_rule(self, rule_id: str, patch: dict, expected_revision: int,
                               audit_event: Optional[dict] = None) -> Optional[dict]:
        record = self._rules.get(rule_id)
        if record is None or int(record["revision"]) != int(expected_revision):
            return None
        for field in ("kind", "value", "platform", "market", "category", "enabled"):
            if field in patch:
                record[field] = bool(patch[field]) if field == "enabled" else patch[field]
        record["revision"] = int(record["revision"]) + 1
        record["updated_at"] = time.time()
        if audit_event:
            self.append_audit_event(audit_event)  # M25：与规则写入同事务（内存顺序原子）
        self.bump_rules_version()
        return copy.deepcopy(record)

    def get_rules_version(self) -> int:
        return int(self._rules_version)

    def bump_rules_version(self) -> int:
        self._rules_version += 1
        return self._rules_version

    @guard_memory_write
    def add_compliance_snapshot(self, task_id: str, section_versions: dict, rows: list,
                                rules_version: int = 0, checks: dict | None = None) -> int:
        """追加一条快照（只增不改），返回自增 id。M27：checks 为 dict 时随快照保存。"""
        self._snapshot_seq += 1
        self._snapshots.append({
            "id": self._snapshot_seq,
            "task_id": task_id,
            "section_versions": _normalize_versions(section_versions),
            "rows": copy.deepcopy(rows or []),
            "rules_version": int(rules_version),
            "checks": copy.deepcopy(checks) if isinstance(checks, dict) else None,
            "created_at": time.time(),
        })
        return self._snapshot_seq

    def list_compliance_snapshots(self, task_id: str) -> list[dict]:
        items = [copy.deepcopy(snap) for snap in self._snapshots if snap["task_id"] == task_id]
        items.sort(key=lambda snap: (snap["created_at"], snap["id"]))
        for snap in items:
            snap.pop("checks", None)  # M27 checks 为内部字段，列表输出保持既有六键形状
        return items

    def get_compliance_snapshot(self, task_id: str, versions: dict) -> Optional[dict]:
        """M27：直接过滤内部快照（deepcopy 输出附带 checks 键，未核验为 None）。"""
        wanted = _normalize_versions(versions)
        candidates = [
            snap for snap in self._snapshots
            if snap["task_id"] == task_id and snap["section_versions"] == wanted
        ]
        if not candidates:
            return None
        return _unpack_snapshot(copy.deepcopy(max(candidates, key=lambda snap: (snap["created_at"], snap["id"]))))

    def commit_compliance_recheck(self, task_id: str, rows: list, raw: str, checks: dict | None,
                                  ruleset_version: int, review: dict, section_versions: dict,
                                  *, metadata: dict | None = None, lease_id: str | None = None,
                                  expected_rows: list | None = None) -> bool:
        """M27 recheck 组合提交：合规行 + 段时间 + 快照 + review + 清 compliance 待复核标记。

        整个序列在同一把任务锁内完成（内存顺序原子），任一步异常即中断，不产生部分提交；
        M28：快照段集 section_versions 由调用方按任务版本组装后传入。
        """
        with self._lock:
            task = self._tasks.get(task_id)
            if task is None or (lease_id and (task["result"].get("_agent_lease") or {}).get("id") != lease_id):
                return False
            if any(self.get_current_version(task_id, name) != value for name, value in section_versions.items()):
                return False
            if expected_rows is not None and self.get_compliance_rows(task_id) != expected_rows:
                return False
            self.append_result(task_id, compliance=rows, compliance_raw=raw, **(metadata or {}))
            self.set_section_time(task_id, "compliance")
            self.add_compliance_snapshot(
                task_id, section_versions, self.get_compliance_rows(task_id),
                rules_version=ruleset_version, checks=checks,
            )
            self.update_task(
                task_id,
                compliance_review=review,
                needs_review=[name for name in (task.get("needs_review") or []) if name != "compliance"],
            )
            return True

    def append_audit_action(self, task_id: str, audit_id: str, event: dict) -> dict | None:
        with self._lock:
            task = self._tasks.get(task_id)
            if not task or task.get("deleted_at") or task["status"] != "done":
                return None
            result = task["result"]
            actions = result.get("audit_actions") or []
            updated, stored = _audit_action(result.get("agent_audits"), actions, audit_id, event)
            if updated is not None:
                result["audit_actions"] = updated
            return copy.deepcopy(stored)

    def get_section_content_by_version(self, task_id: str, section: str, version: int) -> Optional[str]:
        for item in self.get_revisions(task_id, section):
            if int(item["version"]) == int(version):
                return item["content"]
        return None

    def list_tasks(self, limit: int = 10, owner_id: Optional[str] = None) -> list:
        count = _clamp_limit(limit)
        items = [
            (task_id, task)
            for task_id, task in self._tasks.items()
            if not task.get("deleted_at", 0)
            and (owner_id is None or task.get("owner_id", "") == owner_id)
        ]
        ordered = sorted(items, key=lambda item: item[1]["created"], reverse=True)[:count]
        tasks = []
        for task_id, task in ordered:
            info = _default_info()
            info.update(task["info"])
            tasks.append({
                "id": task_id,
                "status": task["status"],
                "stage": task["stage"],
                "progress": task["progress"],
                "created": task["created"],
                "info": info,
                "error": task["error"],
                "demo": bool(task.get("demo", False)),
                "workflow_version": int(task.get("workflow_version", 1)),
            })
        return tasks

    def cleanup(self) -> None:
        if len(self._tasks) <= MAX_TASKS:
            return
        # Anonymous history has a retention limit. A visitor must never evict a signed-in project.
        ephemeral = [(key, task) for key, task in self._tasks.items()
                     if task.get("owner_id", "") in ("", "visitor")]
        overflow = max(0, len(ephemeral) - MAX_TASKS)
        oldest = sorted(ephemeral, key=lambda item: item[1]["created"])[:overflow]
        for task_id, _ in oldest:
            del self._tasks[task_id]

    def record_llm_call(self, **kwargs) -> None:
        self.llm_calls.append({**kwargs, "created_at": time.time()})

    def admin_usage_aggregate(self, from_ts: float, to_ts: float, *, breakdown: bool = False,
                              model: str | None = None, tool: str | None = None) -> dict:
        """内存聚合（M23）：范围内行按 (bucket, currency) 分组，语义与 SQL 版一致。"""
        rows = [row for row in self.llm_calls if (
            from_ts <= (row.get("created_at") or 0) < to_ts
            and (model is None or (row.get("model") or "") == model)
            and (tool is None or (row.get("section") or "") == tool)
        )]
        owner_by_task = {}
        for row in rows:
            task_id = row.get("task_id") or ""
            if task_id not in owner_by_task:
                owner_by_task[task_id] = (self._tasks.get(task_id) or {}).get("owner_id") or ""
        return _admin_usage_groups(rows, owner_by_task, breakdown)

    def list_llm_calls(self, task_id: str) -> list[dict]:
        rows = [row for row in self.llm_calls if row.get("task_id") == task_id]
        rows.sort(key=lambda row: row.get("created_at") or 0.0)
        return [_llm_call_snapshot(row) for row in rows]

    # ------------------------------------------------------------------
    # M25 管理后台：内存实现。审计 append 与业务变更按「先审计后落地」顺序，
    # 审计写入失败时业务变更不落地（与 Sql 事务回滚同语义）。
    # ------------------------------------------------------------------
    def append_audit_event(self, event: dict) -> None:
        self.audit_events.append(dict(event))

    def admin_write_audit_event(self, event: dict) -> None:
        """独立写一条审计行（rejected 事件等无业务事务场景）。"""
        self.append_audit_event(event)

    @staticmethod
    def _admin_user_rows(q: str) -> list[dict]:
        return []

    def _admin_filter_page(self, rows: list[dict], q: str, limit: int, after_key) -> dict:
        """共享的 q 过滤 + (created_at, id) 降序分页（M25 账号/权益列表）。"""
        if q:
            lowered = q.lower()
            rows = [r for r in rows if lowered in (r.get("username") or "").lower() or r.get("id") == q]
        rows.sort(key=lambda r: (r.get("created_at") or 0.0, r.get("id") or ""), reverse=True)
        if after_key:
            ts, last_id = after_key
            rows = [r for r in rows if ((r.get("created_at") or 0.0), r.get("id") or "") < (ts, last_id)]
        return {"rows": rows[:limit], "has_more": len(rows) > limit}

    def admin_list_users(self, q: str, limit: int, after_key, *, now: float = 0,
                         status: str = "", plan: str = "") -> dict:
        rows = []
        for user in tuple(self._users.values()):
            if status and (user.get("status") or "active") != status:
                continue
            effective_plan = None
            if now and user.get("role") == "user":
                is_pro = _derive_membership_status(self._plan_memberships.get(user["id"]), now) == "active"
                effective_plan = "pro" if is_pro else "basic"
            if not plan or effective_plan == plan:
                row = dict(user)
                if now:
                    row["plan"] = effective_plan
                rows.append(row)
        return self._admin_filter_page(rows, q, limit, after_key)

    def admin_update_user_status(self, user_id: str, new_status: str, expected_version: int,
                                 actor: dict, request_id: str, reason: str, now: float) -> dict:
        user = self._users.get(user_id)
        if user is None:
            raise AdminOpError("NOT_FOUND", "账号不存在", 404)
        if user.get("role") == "admin":
            raise AdminOpError("FORBIDDEN", "管理员账号受保护，无法修改", 403)
        if int(user.get("version") or 1) != expected_version:
            raise AdminOpError("VERSION_CONFLICT", "记录已被更新，请刷新后重试", 409, {"field": "expected_version"})
        action = "user.disable" if new_status == "disabled" else "user.enable"
        old = {"status": user.get("status") or "active", "version": int(user.get("version") or 1)}
        new = {"status": new_status, "version": expected_version + 1}
        record_audit(actor, action, "user", user_id, "success", request_id,
                     old_value=old, new_value=new, reason=reason, now=now, repo=self)
        user["status"] = new_status
        user["version"] = expected_version + 1
        # 停用即撤销该账号全部现有会话（与状态更新同一「事务」语义）
        for token_hash in [h for h, s in self._auth_sessions.items() if s.get("user_id") == user_id]:
            del self._auth_sessions[token_hash]
        return {"user": dict(user)}

    def admin_list_memberships(self, q: str, limit: int, after_key) -> dict:
        users = [dict(user) for user in self._users.values() if user.get("role") == "user"]
        page = self._admin_filter_page(users, q, limit, after_key)
        rows = [
            {
                "user": user,
                "membership": dict(self._plan_memberships[user["id"]]) if user["id"] in self._plan_memberships else None,
            }
            for user in page.pop("rows")
        ]
        page["rows"] = rows
        return page

    def admin_membership_action(self, user_id: str, action: str, duration_days,
                                expected_version: int, actor: dict, request_id: str, reason: str, now: float,
                                plan_id: str = "pro") -> dict:
        user = self._users.get(user_id)
        if user is None:
            raise AdminOpError("NOT_FOUND", "账号不存在", 404)
        if user.get("role") == "admin":
            raise AdminOpError("FORBIDDEN", "管理员账号不在权益管理范围内", 403)
        membership = self._plan_memberships.get(user_id)
        derived = _derive_membership_status(membership, now)
        current_version = int(membership.get("version", 1)) if membership is not None else 0
        if current_version != expected_version:
            raise AdminOpError("VERSION_CONFLICT", "记录已被更新，请刷新后重试", 409, {"field": "expected_version"})
        if action == "grant":
            if (user.get("status") or "active") != "active":
                raise AdminOpError("STATE_CONFLICT", "账号已停用，无法开通权益", 409)
            if derived not in GRANTABLE_MEMBERSHIP_STATUSES:
                raise AdminOpError("STATE_CONFLICT", "当前权益状态不允许开通", 409)
            if duration_days not in VALID_DURATION_DAYS:
                raise AdminOpError("VALIDATION_ERROR", "duration_days 只允许 30 或 90", 400, {"field": "duration_days"})
        elif action == "extend":
            if (user.get("status") or "active") != "active":
                raise AdminOpError("STATE_CONFLICT", "账号已停用，无法续期权益", 409)
            if derived != "active":
                raise AdminOpError("STATE_CONFLICT", "当前权益状态不允许续期", 409)
            if duration_days not in VALID_DURATION_DAYS:
                raise AdminOpError("VALIDATION_ERROR", "duration_days 只允许 30 或 90", 400, {"field": "duration_days"})
        else:
            if derived != "active":
                raise AdminOpError("STATE_CONFLICT", "当前权益状态不允许撤销", 409)
            if duration_days is not None:
                raise AdminOpError("VALIDATION_ERROR", "撤销请求不应携带 duration_days", 400, {"field": "duration_days"})
        if membership is None:
            old = {"status": derived, "version": current_version, "expires_at": None}
        else:
            old = {"status": derived, "version": current_version, "expires_at": membership.get("expires_at")}
        if action == "grant":
            new = {"plan_id": plan_id, "status": "active", "version": current_version + 1,
                   "expires_at": now + duration_days * DAY_SECONDS}
        elif action == "extend":
            new = {"plan_id": membership["plan_id"], "status": "active", "version": current_version + 1,
                   "expires_at": membership["expires_at"] + duration_days * DAY_SECONDS}
        else:
            new = {"plan_id": membership["plan_id"], "status": "revoked", "version": current_version + 1,
                   "expires_at": membership.get("expires_at")}
        record_audit(actor, f"membership.{action}", "membership", user_id, "success", request_id,
                     old_value=old, new_value=new, reason=reason, now=now, repo=self)
        if membership is None:
            membership = {
                "user_id": user_id, "plan_id": plan_id, "status": "active", "starts_at": now,
                "expires_at": now + duration_days * DAY_SECONDS, "version": 1, "created_at": now,
            }
            self._plan_memberships[user_id] = membership
        elif action == "grant":
            membership.update({"plan_id": plan_id, "status": "active", "starts_at": now,
                               "expires_at": now + duration_days * DAY_SECONDS, "version": current_version + 1})
        elif action == "extend":
            membership["expires_at"] = membership["expires_at"] + duration_days * DAY_SECONDS
            membership["version"] = current_version + 1
        else:
            membership["status"] = "revoked"
            membership["version"] = current_version + 1
        return {"membership": dict(membership), "user": dict(user)}

    def admin_list_audit(self, q: str, actions, limit: int, after_key, *,
                         actor: str = "", action: str = "", since: str = "", before: str = "") -> dict:
        rows = [
            dict(event) for event in self.audit_events
            if (not actor or (event.get("actor_username") or "").lower() == actor)
            and (not action or event.get("action") == action)
            and (not since or (event.get("occurred_at") or "") >= since)
            and (not before or (event.get("occurred_at") or "") < before)
        ]
        if q:
            lowered = q.lower()
            rows = [
                r for r in rows
                if lowered in (r.get("actor_username") or "").lower()
                or lowered in (r.get("action") or "").lower()
                or r.get("target_id") == q
                or (bool(actions) and r.get("action") in actions)
            ]
        rows.sort(key=lambda r: (r.get("occurred_at") or "", r.get("id") or ""), reverse=True)
        if after_key:
            ts, last_id = after_key
            rows = [r for r in rows if ((r.get("occurred_at") or ""), r.get("id") or "") < (ts, last_id)]
        return {"rows": rows[:limit], "has_more": len(rows) > limit}

    def admin_overview(self, now: float) -> dict:
        start = now - DAY_SECONDS
        accounts = len(self._users)
        active_pro = sum(
            1 for uid, m in self._plan_memberships.items()
            if (self._users.get(uid) or {}).get("role") == "user"
            and (self._users.get(uid) or {}).get("status", "active") == "active"
            and m.get("status") == "active" and m.get("expires_at", 0) > now
        )
        tasks = [
            t for t in self._tasks.values()
            if not t.get("demo") and start < (t.get("created") or 0) <= now
        ]
        failed = sum(1 for t in tasks if t.get("status") == "failed")
        return {"accounts": accounts, "active_pro": active_pro,
                "tasks_24h": len(tasks), "failed_tasks_24h": failed}

    def admin_task_activity(self, start: float, days: int) -> list[int]:
        counts = [0] * days
        end = start + days * DAY_SECONDS
        for task in tuple(self._tasks.values()):
            created = task.get("created") or 0
            if not task.get("demo") and start <= created < end:
                counts[int((created - start) // DAY_SECONDS)] += 1
        return counts

    def add_image(
        self,
        kind: str,
        scene: str,
        url: str,
        demo: bool,
        task_id: str = "",
        storage: str = "local",
        owner_id: str = "",
        data: bytes = b"",
        format: str = "",
        object_key: str = "",
    ) -> dict:
        with self._lock:
            if active_slot.get():
                consume_memory_slot(self._image_slots, owner_id)
            image_id = self._next_image_id
            self._next_image_id += 1
            image = {
                "id": image_id,
                "kind": kind,
                "scene": scene,
                "url": url,
                "demo": bool(demo),
                "created_at": time.time(),
            }
            self._images.append({
                **image,
                "task_id": task_id,
                "storage": storage,
                "owner_id": owner_id,
                "data": data,
                "format": format,
                "object_key": object_key,
            })
        return image

    @staticmethod
    def _image_view(image: dict, include_deleted: bool = False) -> Optional[dict]:
        """图片记录统一投影；已软删记录默认视作不存在（M26）。

        include_deleted=False 时投影与既有形状完全一致（不含 deleted_at 键），
        仅幂等重试校验用的 get_image_any 才携带 deleted_at。
        M33：投影补充 format（原图格式）与 object_key（私有资产存储键），
        供内容端点按记录存储键读取与图集同源化使用。
        """
        if image.get("deleted_at") and not include_deleted:
            return None
        view = {
            "id": image["id"],
            "kind": image["kind"],
            "scene": image["scene"],
            "url": image["url"],
            "demo": bool(image["demo"]),
            "created_at": image["created_at"],
            "owner_id": image.get("owner_id", ""),
            "storage": image.get("storage", ""),
            "data": image.get("data", b""),
            "format": image.get("format", ""),
            "object_key": image.get("object_key", ""),
        }
        if include_deleted:
            view["deleted_at"] = float(image.get("deleted_at") or 0.0)
        return view

    def get_image(self, asset_id: int) -> Optional[dict]:
        """按主键取单条图片记录；source 记录携带原图字节（data 为 bytes，可为 b""）。"""
        for image in self._images:
            if image["id"] == asset_id:
                return self._image_view(image)
        return None

    def get_image_any(self, asset_id: int) -> Optional[dict]:
        """按主键取记录（含已软删），供批量删除幂等重试校验归属；投影带 deleted_at。"""
        for image in self._images:
            if image["id"] == asset_id:
                return self._image_view(image, include_deleted=True)
        return None

    def soft_delete_images(self, asset_ids: list) -> int:
        """软删指定图片（只删未删的），保留归属信息支撑幂等重试；返回本次新删行数。"""
        ids = {int(x) for x in asset_ids}
        deleted_at = time.time()
        count = 0
        for image in self._images:
            if image["id"] in ids and not image.get("deleted_at"):
                image["deleted_at"] = deleted_at
                count += 1
        return count

    def set_image_object(self, asset_id: int, object_key: str, image_format: str) -> None:
        """M33：回填私有资产存储键与原图格式（旧记录惰性迁移用）。"""
        for image in self._images:
            if image["id"] == asset_id:
                image["object_key"] = object_key
                image["format"] = image_format
                return
        raise LookupError(f"图片记录不存在：{asset_id}")

    def list_source_images(self, limit: int = 10, owner_id: Optional[str] = None) -> list:
        """只取 kind == "source" 的记录（不含 data 字节），按 created_at/id 倒序。"""
        count = _clamp_image_limit(limit)
        items = [
            image for image in self._images
            if image.get("kind") == "source"
            and not image.get("deleted_at")
            and (owner_id is None or image.get("owner_id", "") == owner_id)
        ]
        ordered = sorted(
            items, key=lambda item: (item["created_at"], item["id"]), reverse=True
        )[:count]
        return [
            {
                "id": image["id"],
                "kind": image["kind"],
                "scene": image["scene"],
                "url": image["url"],
                "demo": bool(image["demo"]),
                "created_at": image["created_at"],
                "owner_id": image.get("owner_id", ""),
                "storage": image.get("storage", ""),
            }
            for image in ordered
        ]

    def list_images(self, limit: int = DEFAULT_IMAGES, owner_id: Optional[str] = None) -> list:
        count = _clamp_image_limit(limit)
        items = [
            image for image in self._images
            if image.get("kind") != "source"
            and not image.get("deleted_at")
            and (owner_id is None or image.get("owner_id", "") == owner_id)
        ]
        ordered = sorted(
            items, key=lambda item: (item["created_at"], item["id"]), reverse=True
        )[:count]
        return [
            {
                "id": image["id"],
                "kind": image["kind"],
                "scene": image["scene"],
                "url": image["url"],
                "demo": bool(image["demo"]),
                "created_at": image["created_at"],
                "owner_id": image.get("owner_id", ""),
                "storage": image.get("storage", ""),
                "format": image.get("format", ""),
                "object_key": image.get("object_key", ""),
            }
            for image in ordered
        ]


class SqlRepository:
    @contextmanager
    def image_slots(self, owner_id: str, count: int):
        from ..domain import plan_limits
        key = uuid4().hex
        with self._session() as session:
            tier, now = locked_plan(session, owner_id)
            session.execute(delete(ImageReservation).where(
                ImageReservation.owner_id == owner_id, ImageReservation.expires_at <= now))
            used = session.exec(select(func.count()).select_from(ImageAsset).where(
                ImageAsset.owner_id == owner_id, ImageAsset.deleted_at == 0, ImageAsset.kind != "source",
                ImageAsset.created_at >= plan_limits.month_start_ts(now))).one()
            held = session.exec(select(func.sum(ImageReservation.remaining)).where(
                ImageReservation.owner_id == owner_id)).one() or 0
            plan_limits.check_image_count(tier, used + held, count)
            session.add(ImageReservation(id=key, owner_id=owner_id, remaining=count, expires_at=now + 1800))
        try:
            with slot_context(key):
                yield
        finally:
            with self._session() as session:
                session.execute(delete(ImageReservation).where(ImageReservation.id == key))

    def archive_counts(self, owner_id: str) -> dict[str, int]:
        with self._session() as session:
            def count(model, condition):
                return session.exec(select(func.count()).select_from(model).where(
                    model.owner_id == owner_id, model.deleted_at == 0, model.demo == False, condition
                )).one()
            return {"reports": count(Task, Task.status == "done"),
                    "images": count(ImageAsset, ImageAsset.kind != "source")}

    def quota_usage(self, owner_id: str, month_start: float) -> dict:
        """M51：当月用量统计（SQL 实现；与 MemoryRepository.quota_usage 口径一致）。"""
        with self._session() as session:
            projects = session.exec(select(func.count()).select_from(Task).where(
                Task.owner_id == owner_id, Task.deleted_at == 0,
            )).one()
            analyses = session.exec(select(func.count()).select_from(Task).where(
                Task.owner_id == owner_id, Task.deleted_at == 0, Task.created_at >= month_start,
            )).one()
            images = session.exec(select(func.count()).select_from(ImageAsset).where(
                ImageAsset.owner_id == owner_id, ImageAsset.deleted_at == 0,
                ImageAsset.kind != "source", ImageAsset.created_at >= month_start,
            )).one()
            ledger = [r for r in self.selection.list(owner_id, "ai-call/v1")
                      if isinstance(r, dict) and r.get("status") == "settled"
                      and float(r.get("created_at") or 0) >= month_start]
            return {"projects": int(projects), "analyses_this_month": int(analyses) + len(ledger),
                    "images_this_month": int(images)}

    """SQLModel 实现：每方法一个短事务会话。"""

    def __init__(self, engine=None) -> None:
        self._engine = engine or get_engine()
        init_db(self._engine)
        self.warehouse = SqlWarehouse(self._engine)
        self.selection = SqlSelection(self._engine)
        self.manual_processing = SqlManualProcessing(self._engine)
        self.planning = SqlWarehousePlanning(self._engine)

    @contextmanager
    def _session(self):
        session = Session(self._engine)
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    def add_report_feedback(self, feedback_id: str, task_id: str, section: str, rating: str, comment: str) -> bool:
        try:
            with self._session() as session:
                session.add(ReportFeedback(
                    id=feedback_id, task_id=task_id, section=section, rating=rating,
                    comment=comment, created_at=time.time(),
                ))
        except IntegrityError:
            with self._session() as session:
                existing = session.get(ReportFeedback, feedback_id)
                if existing is None:
                    raise
                return (existing.task_id, existing.section, existing.rating, existing.comment) == (
                    task_id, section, rating, comment,
                )
        return True

    def add_product_suggestion(self, suggestion_id: str, owner_id: str, category: str, content: str) -> bool:
        try:
            with self._session() as session:
                session.add(ProductSuggestion(
                    id=suggestion_id, owner_id=owner_id, category=category,
                    content=content, created_at=time.time(),
                ))
        except IntegrityError:
            with self._session() as session:
                existing = session.get(ProductSuggestion, suggestion_id)
                if existing is None:
                    raise
                return (existing.owner_id, existing.category, existing.content) == (owner_id, category, content)
        return True

    def create_user(self, username: str, password_hash: str, role: str = "user") -> dict:
        user_id = "user-" + uuid4().hex[:16]
        created_at = time.time()
        user = User(
            id=user_id,
            username=username,
            password_hash=password_hash,
            role=role,
            created_at=created_at,
        )
        try:
            with self._session() as session:
                session.add(user)
        except IntegrityError as exc:
            if self.get_user_by_username(username) is not None:
                raise UsernameTakenError(username) from exc
            raise
        return {
            "id": user_id,
            "username": username,
            "password_hash": password_hash,
            "role": role,
            "created_at": created_at,
        }

    def get_user_by_username(self, username: str) -> Optional[dict]:
        with self._session() as session:
            row = session.exec(select(User).where(User.username == username)).first()
            return _user_row_to_dict(row) if row is not None else None

    def get_user_by_id(self, user_id: str) -> Optional[dict]:
        with self._session() as session:
            row = session.get(User, user_id)
            return _user_row_to_dict(row) if row is not None else None

    def create_session(
        self, token_hash: str, user_id: str, created_at: float, expires_at: float
    ) -> None:
        with self._session() as session:
            session.add(UserSession(
                token_hash=token_hash,
                user_id=user_id,
                created_at=created_at,
                expires_at=expires_at,
            ))

    def get_session_by_token_hash(self, token_hash: str) -> Optional[dict]:
        with self._session() as session:
            row = session.get(UserSession, token_hash)
            if row is None:
                return None
            return {
                "token_hash": row.token_hash,
                "user_id": row.user_id,
                "created_at": row.created_at,
                "expires_at": row.expires_at,
            }

    def delete_session(self, token_hash: str) -> None:
        with self._session() as session:
            row = session.get(UserSession, token_hash)
            if row is not None:
                session.delete(row)

    def save_personal_model(
        self, user_id: str, kind: str, base_url: str, model: str, api_key_enc: str
    ) -> dict:
        now = time.time()
        with self._session() as session:
            row = session.exec(
                select(PersonalModelConfig)
                .where(PersonalModelConfig.user_id == user_id)
                .where(PersonalModelConfig.kind == kind)
            ).first()
            if row is None:
                row = PersonalModelConfig(
                    user_id=user_id,
                    kind=kind,
                    base_url=base_url,
                    model=model,
                    api_key_enc=api_key_enc,
                    created_at=now,
                    updated_at=now,
                )
                session.add(row)
            else:
                row.base_url = base_url
                row.model = model
                row.api_key_enc = api_key_enc
                row.updated_at = now
                session.add(row)
            result = _personal_model_to_dict(row)
        return result

    def get_personal_model(self, user_id: str, kind: str) -> Optional[dict]:
        with self._session() as session:
            row = session.exec(
                select(PersonalModelConfig)
                .where(PersonalModelConfig.user_id == user_id)
                .where(PersonalModelConfig.kind == kind)
            ).first()
            return _personal_model_to_dict(row) if row is not None else None

    def list_personal_models(self, user_id: str) -> list[dict]:
        with self._session() as session:
            rows = session.exec(
                select(PersonalModelConfig).where(PersonalModelConfig.user_id == user_id)
            ).all()
            items = [_personal_model_to_dict(row) for row in rows]
        items.sort(key=lambda record: record["kind"])
        return items

    def delete_personal_model(self, user_id: str, kind: str) -> bool:
        with self._session() as session:
            row = session.exec(
                select(PersonalModelConfig)
                .where(PersonalModelConfig.user_id == user_id)
                .where(PersonalModelConfig.kind == kind)
            ).first()
            if row is None:
                return False
            session.delete(row)
            return True

    def mark_notification_read(self, user_id: str, notification_id: str) -> None:
        with self._session() as session:
            existing = session.exec(
                select(NotificationRead)
                .where(NotificationRead.user_id == user_id)
                .where(NotificationRead.notification_id == notification_id)
            ).first()
            if existing is None:
                session.add(NotificationRead(
                    user_id=user_id,
                    notification_id=notification_id,
                    read_at=time.time(),
                ))

    def list_read_notifications(self, user_id: str) -> set[str]:
        with self._session() as session:
            rows = session.exec(
                select(NotificationRead).where(NotificationRead.user_id == user_id)
            ).all()
            return {row.notification_id for row in rows}

    def get_upgrade_request(self, user_id: str, plan_id: str) -> Optional[dict]:
        with self._session() as session:
            row = session.exec(
                select(UpgradeRequest)
                .where(UpgradeRequest.user_id == user_id)
                .where(UpgradeRequest.plan_id == plan_id)
            ).first()
            return _upgrade_request_to_dict(row) if row is not None else None

    def create_upgrade_request(
        self, request_id: str, user_id: str, plan_id: str, status: str = "pending"
    ) -> dict:
        with self._session() as session:
            existing = session.exec(
                select(UpgradeRequest)
                .where(UpgradeRequest.user_id == user_id)
                .where(UpgradeRequest.plan_id == plan_id)
            ).first()
            if existing is not None:
                return _upgrade_request_to_dict(existing)
            row = UpgradeRequest(
                request_id=request_id,
                user_id=user_id,
                plan_id=plan_id,
                status=status,
                created_at=time.time(),
            )
            session.add(row)
            result = _upgrade_request_to_dict(row)
        return result

    def save_certificate_lookup(
        self,
        lookup_id: str,
        user_id: str,
        scheme: str,
        number: str,
        match: str,
        validity: str,
        checked_at: str,
        summary: str,
        record: Optional[dict],
        sources: list,
        demo: bool,
        context_task_id: str = "",
    ) -> dict:
        row = CertificateLookup(
            id=lookup_id,
            user_id=user_id,
            scheme=scheme,
            number=number,
            match=match,
            validity=validity,
            checked_at=checked_at,
            summary=summary,
            record=copy.deepcopy(record) if record is not None else None,
            sources=copy.deepcopy(sources or []),
            demo=bool(demo),
            context_task_id=context_task_id,
            created_at=time.time(),
        )
        with self._session() as session:
            session.add(row)
            result = _certificate_lookup_to_dict(row)
        return result

    def get_certificate_lookup(self, user_id: str, lookup_id: str) -> Optional[dict]:
        with self._session() as session:
            row = session.get(CertificateLookup, lookup_id)
            if row is None or row.user_id != user_id:
                return None
            return _certificate_lookup_to_dict(row)

    def certificate_history(self, user_id: str, task_id: str = "", limit: int = 50) -> dict:
        def recent(model, serialize):
            query = select(model).where(model.user_id == user_id)
            if task_id:
                query = query.where(model.context_task_id == task_id)
            query = query.order_by(model.created_at.desc(), model.id.desc()).limit(limit)
            return [serialize(row) for row in session.exec(query)]

        with self._session() as session:
            return {
                "lookups": recent(CertificateLookup, _certificate_lookup_to_dict),
                "reviews": recent(CertificateReview, _certificate_review_to_dict),
            }

    def create_certificate_review(
        self,
        review_id: str,
        user_id: str,
        lookup_id: str,
        outcome: str,
        checked_fields: list,
        source_url: str,
        note: str,
        certificate: dict,
        context_task_id: str = "",
    ) -> dict:
        row = CertificateReview(
            id=review_id,
            user_id=user_id,
            lookup_id=lookup_id,
            outcome=outcome,
            checked_fields=list(checked_fields or []),
            source_url=source_url,
            note=note,
            certificate=copy.deepcopy(certificate or {}),
            context_task_id=context_task_id,
            created_at=time.time(),
        )
        with self._session() as session:
            session.add(row)
            result = _certificate_review_to_dict(row)
        return result

    def get_plan_membership(self, user_id: str) -> Optional[dict]:
        with self._session() as session:
            row = session.exec(
                select(PlanMembership).where(PlanMembership.user_id == user_id)
            ).first()
            return _plan_membership_to_dict(row) if row is not None else None

    def upsert_plan_membership(
        self, user_id: str, plan_id: str, status: str, starts_at: float, expires_at: float
    ) -> dict:
        with self._session() as session:
            row = session.exec(
                select(PlanMembership).where(PlanMembership.user_id == user_id)
            ).first()
            if row is None:
                row = PlanMembership(
                    user_id=user_id,
                    plan_id=plan_id,
                    status=status,
                    starts_at=starts_at,
                    expires_at=expires_at,
                    created_at=time.time(),
                )
            else:
                row.plan_id = plan_id
                row.status = status
                row.starts_at = starts_at
                row.expires_at = expires_at
            session.add(row)
            result = _plan_membership_to_dict(row)
        return result

    def list_plan_model_selections(self, user_id: str) -> list[dict]:
        with self._session() as session:
            rows = session.exec(
                select(PlanModelSelection).where(PlanModelSelection.user_id == user_id)
            ).all()
            return [_plan_model_selection_to_dict(row) for row in rows]

    def save_plan_model_selection(
        self, user_id: str, capability: str, model_id: str
    ) -> dict:
        with self._session() as session:
            row = session.exec(
                select(PlanModelSelection)
                .where(PlanModelSelection.user_id == user_id)
                .where(PlanModelSelection.capability == capability)
            ).first()
            if row is None:
                row = PlanModelSelection(
                    user_id=user_id,
                    capability=capability,
                    model_id=model_id,
                    created_at=time.time(),
                )
            else:
                row.model_id = model_id
            session.add(row)
            result = _plan_model_selection_to_dict(row)
        return result

    def list_skill_imports(self, user_id: str) -> list[dict]:
        with self._session() as session:
            rows = session.exec(
                select(SkillImport)
                .where(SkillImport.user_id == user_id)
                .order_by(SkillImport.created_at.desc(), SkillImport.id.desc())
            ).all()
            return [_skill_import_to_dict(row) for row in rows]

    def get_skill_import_by_digest(self, user_id: str, digest: str) -> Optional[dict]:
        with self._session() as session:
            row = session.exec(
                select(SkillImport)
                .where(SkillImport.user_id == user_id)
                .where(SkillImport.digest == digest)
            ).first()
            return _skill_import_to_dict(row) if row is not None else None

    def create_skill_import(
        self,
        import_id: str,
        user_id: str,
        name: str,
        description: str,
        original_filename: str,
        content: str,
        digest: str,
    ) -> dict:
        row = SkillImport(
            id=import_id,
            user_id=user_id,
            name=name,
            description=description,
            original_filename=original_filename,
            content=content,
            digest=digest,
            created_at=time.time(),
        )
        try:
            with self._session() as session:
                session.add(row)
                session.flush()
                result = _skill_import_to_dict(row)
        except IntegrityError as exc:
            raise DuplicateSkillImportError(digest) from exc
        return result

    # M24c：合规扫描与 Skill 生命周期（C-STORAGE@1，每方法一个短事务，Memory 与 Sql 行为一致）

    def create_compliance_scan(self, scan_id: str, status: str, created_at: float) -> dict:
        row = ComplianceScan(id=scan_id, status=status, created_at=created_at)
        try:
            with self._session() as session:
                session.add(row)
                session.flush()
        except IntegrityError as exc:
            raise DuplicateComplianceRecordError(scan_id) from exc
        return _compliance_scan_to_dict(row)

    def get_compliance_scan(self, scan_id: str) -> Optional[dict]:
        with self._session() as session:
            row = session.get(ComplianceScan, scan_id)
            return _compliance_scan_to_dict(row) if row is not None else None

    def list_compliance_scans(self) -> list[dict]:
        with self._session() as session:
            rows = session.exec(
                select(ComplianceScan).order_by(
                    ComplianceScan.created_at.desc(), ComplianceScan.id.desc()
                )
            ).all()
            return [_compliance_scan_to_dict(row) for row in rows]

    def update_compliance_scan(self, scan_id: str, **fields) -> dict:
        with self._session() as session:
            row = session.get(ComplianceScan, scan_id)
            if row is None:
                raise KeyError(scan_id)
            for key in COMPLIANCE_SCAN_UPDATE_FIELDS:
                if key in fields:
                    setattr(row, key, fields[key])
            session.add(row)
            return _compliance_scan_to_dict(row)

    def create_compliance_change(
        self,
        change_id: str,
        scan_id: str,
        kind: str,
        title: str,
        summary: str,
        market: str,
        effective_date: Optional[str],
        sources_json: str,
        created_at: float,
    ) -> dict:
        row = ComplianceChange(
            id=change_id,
            scan_id=scan_id,
            kind=kind,
            title=title,
            summary=summary,
            market=market,
            effective_date=effective_date,
            sources_json=sources_json,
            created_at=created_at,
        )
        try:
            with self._session() as session:
                session.add(row)
                session.flush()
        except IntegrityError as exc:
            raise DuplicateComplianceRecordError(change_id) from exc
        return _compliance_change_to_dict(row)

    def list_compliance_changes(self, scan_id: str) -> list[dict]:
        with self._session() as session:
            rows = session.exec(
                select(ComplianceChange)
                .where(ComplianceChange.scan_id == scan_id)
                .order_by(ComplianceChange.created_at.asc(), ComplianceChange.id.asc())
            ).all()
            return [_compliance_change_to_dict(row) for row in rows]

    def create_skill_update_candidate(
        self,
        candidate_id: str,
        scan_id: str,
        skill_id: str,
        scope: str,
        revision: int,
        summary: str,
        change_ids_json: str,
        status: str,
        proposed_patch: str,
        created_at: float,
    ) -> dict:
        row = SkillUpdateCandidate(
            id=candidate_id,
            scan_id=scan_id,
            skill_id=skill_id,
            scope=scope,
            revision=revision,
            summary=summary,
            change_ids_json=change_ids_json,
            status=status,
            proposed_patch=proposed_patch,
            created_at=created_at,
        )
        try:
            with self._session() as session:
                session.add(row)
                session.flush()
        except IntegrityError as exc:
            raise DuplicateComplianceRecordError(candidate_id) from exc
        return _skill_update_candidate_to_dict(row)

    def get_skill_update_candidate(self, candidate_id: str) -> Optional[dict]:
        with self._session() as session:
            row = session.get(SkillUpdateCandidate, candidate_id)
            return _skill_update_candidate_to_dict(row) if row is not None else None

    def list_skill_update_candidates(self, scan_id: str) -> list[dict]:
        with self._session() as session:
            rows = session.exec(
                select(SkillUpdateCandidate)
                .where(SkillUpdateCandidate.scan_id == scan_id)
                .order_by(SkillUpdateCandidate.created_at.asc(), SkillUpdateCandidate.id.asc())
            ).all()
            return [_skill_update_candidate_to_dict(row) for row in rows]

    def update_skill_update_candidate(self, candidate_id: str, **fields) -> dict:
        with self._session() as session:
            row = session.get(SkillUpdateCandidate, candidate_id)
            if row is None:
                raise KeyError(candidate_id)
            for key in SKILL_UPDATE_CANDIDATE_UPDATE_FIELDS:
                if key in fields:
                    setattr(row, key, fields[key])
            session.add(row)
            return _skill_update_candidate_to_dict(row)

    def get_skill_lifecycle(self, skill_id: str, scope: str) -> Optional[dict]:
        with self._session() as session:
            row = session.exec(
                select(SkillLifecycle)
                .where(SkillLifecycle.skill_id == skill_id)
                .where(SkillLifecycle.scope == scope)
            ).first()
            return _skill_lifecycle_to_dict(row) if row is not None else None

    def upsert_skill_lifecycle(
        self,
        skill_id: str,
        scope: str,
        owner_id: str,
        enabled: bool,
        revision: int,
        updated_at: float,
    ) -> dict:
        with self._session() as session:
            row = session.exec(
                select(SkillLifecycle)
                .where(SkillLifecycle.skill_id == skill_id)
                .where(SkillLifecycle.scope == scope)
            ).first()
            if row is None:
                row = SkillLifecycle(
                    skill_id=skill_id,
                    scope=scope,
                    owner_id=owner_id,
                    enabled=enabled,
                    revision=revision,
                    updated_at=updated_at,
                )
            else:
                row.owner_id = owner_id
                row.enabled = enabled
                row.revision = revision
                row.updated_at = updated_at
            session.add(row)
            return _skill_lifecycle_to_dict(row)

    def list_skill_lifecycles(self, scope: Optional[str] = None) -> list[dict]:
        with self._session() as session:
            query = select(SkillLifecycle)
            if scope is not None:
                query = query.where(SkillLifecycle.scope == scope)
            rows = session.exec(
                query.order_by(SkillLifecycle.skill_id.asc(), SkillLifecycle.scope.asc())
            ).all()
            return [_skill_lifecycle_to_dict(row) for row in rows]

    def upsert_skill_source_snapshot(
        self, url: str, content_hash: str, body_hash: str, fetched_at: float
    ) -> dict:
        with self._session() as session:
            row = session.get(SkillSourceSnapshot, url)
            if row is None:
                row = SkillSourceSnapshot(
                    url=url,
                    content_hash=content_hash,
                    body_hash=body_hash,
                    fetched_at=fetched_at,
                )
            else:
                row.content_hash = content_hash
                row.body_hash = body_hash
                row.fetched_at = fetched_at
            session.add(row)
            return _skill_source_snapshot_to_dict(row)

    def get_skill_source_snapshot(self, url: str) -> Optional[dict]:
        with self._session() as session:
            row = session.get(SkillSourceSnapshot, url)
            return _skill_source_snapshot_to_dict(row) if row is not None else None

    def create_skill_update_audit(
        self,
        audit_id: str,
        scan_id: str,
        candidate_id: str,
        skill_id: str,
        scope: str,
        old_revision: int,
        new_revision: int,
        old_content: str,
        operator_id: str,
        sources_json: str,
        applied_at: float,
    ) -> dict:
        row = SkillUpdateAudit(
            id=audit_id,
            scan_id=scan_id,
            candidate_id=candidate_id,
            skill_id=skill_id,
            scope=scope,
            old_revision=old_revision,
            new_revision=new_revision,
            old_content=old_content,
            operator_id=operator_id,
            sources_json=sources_json,
            applied_at=applied_at,
        )
        try:
            with self._session() as session:
                session.add(row)
                session.flush()
        except IntegrityError as exc:
            raise DuplicateComplianceRecordError(audit_id) from exc
        return _skill_update_audit_to_dict(row)

    def list_skill_update_audits(self, scan_id: str) -> list[dict]:
        with self._session() as session:
            rows = session.exec(
                select(SkillUpdateAudit)
                .where(SkillUpdateAudit.scan_id == scan_id)
                .order_by(SkillUpdateAudit.applied_at.asc(), SkillUpdateAudit.id.asc())
            ).all()
            return [_skill_update_audit_to_dict(row) for row in rows]

    def get_skill_import(self, import_id: str) -> Optional[dict]:
        with self._session() as session:
            row = session.get(SkillImport, import_id)
            return _skill_import_to_dict(row) if row is not None else None

    def list_all_skill_imports(self) -> list[dict]:
        with self._session() as session:
            rows = session.exec(
                select(SkillImport).order_by(SkillImport.id.asc())
            ).all()
            return [_skill_import_to_dict(row) for row in rows]

    def update_skill_import_content(self, import_id: str, content: str) -> dict:
        with self._session() as session:
            row = session.get(SkillImport, import_id)
            if row is None:
                raise SkillImportNotFoundError(import_id)
            row.content = content
            session.add(row)
            return _skill_import_to_dict(row)

    def _section_row(self, session: Session, task_id: str, section: str) -> Optional[TaskSection]:
        return session.exec(
            select(TaskSection).where(TaskSection.task_id == task_id).where(TaskSection.section == section)
        ).first()

    def _ensure_section_row(self, session: Session, task_id: str, section: str) -> TaskSection:
        row = self._section_row(session, task_id, section)
        if row is None:
            row = TaskSection(task_id=task_id, section=section)
            session.add(row)
        return row

    def _apply_append(self, session: Session, task: Task, key: str, value) -> None:
        if key == "demo":
            task.demo = bool(value)
        if key in SECTION_FIELDS:
            self._ensure_section_row(session, task.id, key).content = value
        elif key == "compliance":
            for row in session.exec(
                select(ComplianceRow).where(ComplianceRow.task_id == task.id)
            ).all():
                session.delete(row)
            for idx, row in enumerate(_normalize_compliance(value)):
                session.add(ComplianceRow(
                    task_id=task.id,
                    idx=idx,
                    row_key=_row_key(row["item"], row["basis"]),
                    item=row["item"],
                    risk_level=row["risk_level"],
                    basis=row["basis"],
                    action=row["action"],
                    need_verify=row["need_verify"],
                    status=row["action_status"],
                ))
            self._ensure_section_row(session, task.id, "compliance")
        elif key == "compliance_raw":
            self._ensure_section_row(session, task.id, "compliance").raw = value
        elif key == "compliance_review":
            # M27：append patch 的核验结论写任务级列（与 update_task 同语义），不落 meta_result
            task.compliance_review_json = (
                json.dumps(value, ensure_ascii=False) if value is not None else None
            )
            session.add(task)
        else:
            meta = dict(task.meta_result or {})
            meta[key] = value
            task.meta_result = meta
            session.add(task)

    def create_task(self, owner_id: str = "") -> str:
        task_id = uuid4().hex
        with self._session() as session:
            session.add(Task(id=task_id, status="running", owner_id=owner_id, created_at=time.time(),
                              workflow_version=2))
        self.cleanup()
        return task_id

    def create_task_once(self, task_id: str, owner_id: str, info: dict, request_hash: str, *,
                         enforce_quota: bool = False, initial: dict | None = None) -> bool:
        try:
            with self._session() as session:
                if enforce_quota:
                    from ..domain import plan_limits
                    # Serialize admissions before reading counts, across worker processes.
                    tier, now = locked_plan(session, owner_id)
                    if session.get(Task, task_id) is not None:
                        return False
                    total = select(func.count()).select_from(Task).where(Task.owner_id == owner_id, Task.deleted_at == 0)
                    plan_limits.check_report_counts(tier, {
                        "projects": session.exec(total).one(),
                        "analyses_this_month": session.exec(total.where(
                            Task.created_at >= plan_limits.month_start_ts(now))).one(),
                    })
                meta = {**(initial or {}), "_request_hash": request_hash}
                session.add(Task(id=task_id, status="running", owner_id=owner_id, created_at=time.time(),
                                 workflow_version=2, demo=bool(meta.get("demo")), meta_result=meta,
                                 **{field: info[field] for field in INFO_FIELDS if field in info}))
        except IntegrityError:
            with self._session() as session:
                if session.get(Task, task_id) is None:
                    raise
            return False
        self.cleanup()
        return True

    def get_task(self, task_id: str) -> Optional[dict]:
        with self._session() as session:
            task = session.get(Task, task_id)
            if task is None or (task.deleted_at or 0) > 0:
                return None
            section_rows = session.exec(
                select(TaskSection).where(TaskSection.task_id == task_id)
            ).all()
            section_map = {row.section: row for row in section_rows}

            result: dict = {}
            for name in SECTION_FIELDS:
                row = section_map.get(name)
                if row is not None:
                    result[name] = row.content

            compliance_section = section_map.get("compliance")
            compliance_rows = session.exec(
                select(ComplianceRow)
                .where(ComplianceRow.task_id == task_id)
                .order_by(ComplianceRow.idx)
            ).all()
            if compliance_rows or (compliance_section is not None and compliance_section.raw):
                result["compliance"] = [_compliance_row_to_dict(row) for row in compliance_rows]
            if compliance_section is not None and compliance_section.raw:
                result["compliance_raw"] = compliance_section.raw
            result.update(task.meta_result or {})

            revisions: dict = {}
            revision_rows = session.exec(
                select(SectionRevision)
                .where(SectionRevision.task_id == task_id)
                .order_by(SectionRevision.section, SectionRevision.version)
            ).all()
            for row in revision_rows:
                revisions.setdefault(row.section, []).append({
                    "version": row.version,
                    "content": row.content,
                    "instruction": row.instruction,
                    "time": row.content_time,
                })

            info = {
                "product": task.product,
                "selling_points": task.selling_points,
                "params": task.params,
                "category": task.category,
                "platform": task.platform,
                "market": task.market,
                "languages": list(task.languages or []),
            }
            return {
                "status": task.status,
                "stage": task.stage,
                "progress": task.progress,
                "error": task.error,
                "created": task.created_at,
                "owner_id": task.owner_id,
                "workflow_version": int(task.workflow_version or 1),
                "info": info,
                "result": result,
                "revisions": revisions,
                "current_versions": {
                    row.section: row.current_version for row in section_rows if row.current_version
                },
                "section_times": {
                    row.section: row.updated_at for row in section_rows if row.updated_at
                },
                "needs_review": list(task.needs_review or []),
                "opportunity_score": task.opportunity_score,
                "opportunity_reason": task.opportunity_reason or "",
                "opportunity_recommendation": task.opportunity_recommendation or "",
                "compliance_review": _parse_compliance_review(
                    task.compliance_review_json, int(task.workflow_version or 1)
                ),
            }

    def delete_task(self, task_id: str, owner_id: Optional[str] = None) -> str:
        """软删除任务：归属校验 + 状态校验 + 写 deleted_at 在同一事务内完成。"""
        with self._session() as session:
            task = session.get(Task, task_id)
            if task is None or (task.deleted_at or 0) > 0:
                return "not_found"
            if owner_id is not None and (task.owner_id or "") != owner_id:
                return "not_found"
            if task.status not in ("done", "failed"):
                return "busy"
            task.deleted_at = time.time()
            session.add(task)
        return "deleted"

    def _clear_result(self, session: Session, task: Task) -> None:
        for row in session.exec(
            select(TaskSection).where(TaskSection.task_id == task.id)
        ).all():
            session.delete(row)
        for row in session.exec(
            select(ComplianceRow).where(ComplianceRow.task_id == task.id)
        ).all():
            session.delete(row)
        task.meta_result = {}
        session.add(task)

    def expired_reports(self, now: float, created_before: float) -> list[tuple[str, dict]]:
        lease = Task.meta_result["_agent_lease"]
        with self._session() as session:
            return [(key, value or {}) for key, value in session.exec(
                select(Task.id, lease).where(
                    Task.status == "running", Task.workflow_version == 2, Task.deleted_at == 0,
                    or_(lease["expires_at"].as_float() <= now,
                        and_(lease["id"].as_string().is_(None), Task.created_at <= created_before)),
                )
            ).all()]

    def interrupt_report(self, task_id: str, expected: dict, now: float, *, cancelled: bool) -> bool:
        with self._session() as session:
            if not lock_task(session, task_id, expected.get("id")):
                return False
            task = session.get(Task, task_id)
            meta = task.meta_result or {}
            if task.workflow_version != 2 or (meta.get("_agent_lease") or {}) != expected:
                return False
            task.stage, task.error, task.meta_result = stop_metadata(meta, task.stage, now, cancelled)
            task.status = "failed"
            return True

    def update_task(self, task_id: str, **kwargs) -> None:
        with self._session() as session:
            guard_sql_write(session, task_id)
            task = session.get(Task, task_id)
            if task is None:
                return
            for key, value in kwargs.items():
                if key == "info" and isinstance(value, dict):
                    for field in INFO_FIELDS:
                        if field in value:
                            setattr(task, field, list(value[field]) if field == "languages" else value[field])
                    session.add(task)
                elif key in ("status", "stage", "progress", "error", "demo", "mode_source"):
                    setattr(task, key, value)
                    session.add(task)
                elif key == "workflow_version":
                    task.workflow_version = int(value)
                elif key == "needs_review":
                    task.needs_review = list(value or [])
                    session.add(task)
                elif key == "compliance_review":
                    # M27：dict 序列化存列（ensure_ascii=False 保留中文可读），None 置 NULL（读侧列空回退 pending）
                    task.compliance_review_json = (
                        json.dumps(value, ensure_ascii=False) if value is not None else None
                    )
                    session.add(task)
                elif key in ("opportunity_score", "opportunity_reason", "opportunity_recommendation"):
                    setattr(task, key, value)
                    session.add(task)
                elif key == "result" and isinstance(value, dict):
                    self._clear_result(session, task)
                    for result_key, result_value in value.items():
                        self._apply_append(session, task, result_key, result_value)
                else:
                    self._apply_append(session, task, key, value)

    def claim_report_retry(self, task_id: str, review: dict | None, *, expired_lease: dict | None = None,
                           reservation: dict | None = None, expected_original: tuple[str, str] | None = None) -> bool:
        predicate = Task.status.in_(("done", "failed"))
        if expired_lease:
            lease = Task.meta_result["_agent_lease"]
            predicate = and_(Task.status == "running", lease["id"].as_string() == expired_lease["id"],
                             lease["expires_at"].as_float() == expired_lease["expires_at"])
        with self._session() as session:
            # Bind the editable body and the execution lease in the same SQL update.
            if expected_original:
                section, content = expected_original
                section_unchanged = select(TaskSection.task_id).where(
                    TaskSection.task_id == task_id, TaskSection.section == section, TaskSection.content == content,
                ).exists()
                predicate = and_(predicate, section_unchanged)
            changes = {} if review is None else {"compliance_review_json": json.dumps(review, ensure_ascii=False)}
            result = session.execute(
                update(Task)
                .where(Task.id == task_id, Task.deleted_at == 0, predicate)
                .values(status="running", error="", **changes)
            )
            if result.rowcount != 1:
                return False
            task = session.get(Task, task_id)
            self._apply_append(session, task, "failed_stage", "")
            self._apply_append(session, task, "_report_preview", None)
            self._apply_append(session, task, "_agent_lease", reservation)
            return True

    def append_result(self, task_id: str, **kwargs) -> None:
        with self._session() as session:
            guard_sql_write(session, task_id)
            task = session.get(Task, task_id)
            if task is None:
                return
            for key, value in kwargs.items():
                self._apply_append(session, task, key, value)

    def add_revision(
        self,
        task_id: str,
        section: str,
        content: str,
        instruction: str = "",
        time_value: Optional[float] = None,
        version: Optional[int] = None,
    ) -> Optional[int]:
        if not content:
            return None
        with self._session() as session:
            guard_sql_write(session, task_id)
            if session.get(Task, task_id) is None:
                return None
            existing = session.exec(
                select(SectionRevision)
                .where(SectionRevision.task_id == task_id)
                .where(SectionRevision.section == section)
            ).all()
            if version is not None and any(row.version == version for row in existing):
                return version
            if version is None:
                version = max((row.version for row in existing), default=0) + 1
            session.add(SectionRevision(
                task_id=task_id,
                section=section,
                version=int(version),
                content=content,
                instruction=instruction,
                content_time=time_value or time.time(),
            ))
            return int(version)

    def set_current_version(self, task_id: str, section: str, version: int) -> None:
        with self._session() as session:
            guard_sql_write(session, task_id)
            if session.get(Task, task_id) is None:
                return
            self._ensure_section_row(session, task_id, section).current_version = max(int(version), 1)

    def _current_version(self, session: Session, task_id: str, section: str) -> int:
        """session 内当前版本读取（供 commit_compliance_recheck 单事务复用）。"""
        row = self._section_row(session, task_id, section)
        if row is not None and row.current_version:
            return max(int(row.current_version), 1)
        history = session.exec(
            select(SectionRevision)
            .where(SectionRevision.task_id == task_id)
            .where(SectionRevision.section == section)
        ).all()
        return max((item.version for item in history), default=0) + 1

    def get_current_version(self, task_id: str, section: str) -> int:
        with self._session() as session:
            return self._current_version(session, task_id, section)

    def set_section_time(self, task_id: str, section: str, time_value: Optional[float] = None) -> None:
        with self._session() as session:
            guard_sql_write(session, task_id)
            if session.get(Task, task_id) is None:
                return
            self._ensure_section_row(session, task_id, section).updated_at = time_value or time.time()

    def get_section_time(self, task_id: str, section: str) -> Optional[float]:
        with self._session() as session:
            row = self._section_row(session, task_id, section)
            return row.updated_at if row is not None and row.updated_at else None

    def get_revisions(self, task_id: str, section: str) -> list:
        with self._session() as session:
            rows = session.exec(
                select(SectionRevision)
                .where(SectionRevision.task_id == task_id)
                .where(SectionRevision.section == section)
                .order_by(SectionRevision.version)
            ).all()
            return [
                {
                    "version": row.version,
                    "content": row.content,
                    "instruction": row.instruction,
                    "time": row.content_time,
                }
                for row in rows
            ]

    def delete_revisions(self, task_id: str, section: str, versions: list) -> int:
        with self._session() as session:
            wanted = {int(version) for version in versions}
            removed = 0
            for row in session.exec(
                select(SectionRevision)
                .where(SectionRevision.task_id == task_id)
                .where(SectionRevision.section == section)
            ).all():
                if row.version in wanted:
                    session.delete(row)
                    removed += 1
            return removed

    def get_chat_history(self, task_id: str, tab: str) -> list:
        with self._session() as session:
            rows = session.exec(
                select(ChatMessage)
                .where(ChatMessage.task_id == task_id)
                .where(ChatMessage.section == tab)
                .order_by(ChatMessage.id)
            ).all()
            return [{"role": row.role, "content": row.content} for row in rows]

    def append_chat(self, task_id: str, tab: str, question: str, answer: str) -> None:
        with self._session() as session:
            now = time.time()
            session.add(ChatMessage(task_id=task_id, section=tab, role="user", content=question, created_at=now))
            session.add(ChatMessage(task_id=task_id, section=tab, role="assistant", content=answer, created_at=now))
            rows = session.exec(
                select(ChatMessage)
                .where(ChatMessage.task_id == task_id)
                .where(ChatMessage.section == tab)
                .order_by(ChatMessage.id)
            ).all()
            overflow = len(rows) - MAX_CHAT_ROUNDS * 2
            if overflow > 0:
                for row in rows[:overflow]:
                    session.delete(row)

    def get_compliance_rows(self, task_id: str) -> list:
        with self._session() as session:
            return _compliance_rows_in_session(session, task_id)

    def set_compliance_status(self, task_id: str, row_key: str, status: str) -> Optional[dict]:
        with self._session() as session:
            rows = session.exec(
                select(ComplianceRow)
                .where(ComplianceRow.task_id == task_id)
                .order_by(ComplianceRow.idx)
            ).all()
            for row in rows:
                if (row.row_key or _row_key(row.item, row.basis)) != row_key:
                    continue
                row.status = status
                row.row_key = row_key
                session.add(row)
                return {
                    "item": row.item,
                    "risk_level": row.risk_level,
                    "basis": row.basis,
                    "action": row.action,
                    "need_verify": row.need_verify,
                    "action_status": status,
                    "row_key": row_key,
                }
            return None

    def pending_compliance_count(self, task_id: str) -> int:
        with self._session() as session:
            rows = session.exec(
                select(ComplianceRow).where(ComplianceRow.task_id == task_id)
            ).all()
            return sum(
                1 for row in rows
                if row.risk_level in RISKY_LEVELS and row.status == PENDING_STATUS
            )

    def list_compliance_rules(self) -> list[dict]:
        with self._session() as session:
            rows = session.exec(select(ComplianceRule)).all()
            items = [_rule_to_dict(row) for row in rows]
        items.sort(key=lambda rule: (
            rule["kind"] or "",
            rule["platform"] or "",
            rule["market"] or "",
            rule["category"] or "",
            rule["value"] or "",
        ))
        return items

    def get_compliance_rule(self, rule_id: str) -> Optional[dict]:
        with self._session() as session:
            row = session.get(ComplianceRule, rule_id)
            return _rule_to_dict(row) if row is not None else None

    def create_compliance_rule(self, rule: dict, audit_event: Optional[dict] = None) -> dict:
        rule_id = rule["id"]
        now = time.time()
        with self._session() as session:
            if session.get(ComplianceRule, rule_id) is not None:
                raise ValueError("RULE_DUPLICATE")
            row = ComplianceRule(
                id=rule_id,
                kind=rule.get("kind", ""),
                value=rule.get("value", ""),
                platform=rule.get("platform"),
                market=rule.get("market"),
                category=rule.get("category"),
                enabled=bool(rule.get("enabled", True)),
                revision=1,
                source=rule.get("source", ""),
                source_url=rule.get("source_url", ""),
                verified=bool(rule.get("verified", False)),
                verified_at=rule.get("verified_at", 0.0),
                note=rule.get("note", ""),
                created_at=now,
                updated_at=now,
            )
            session.add(row)
            if audit_event:
                session.add(AuditEvent(**audit_event))  # M25：与规则写入同事务
            result = _rule_to_dict(row)
            self._bump_version(session)
        return result

    def update_compliance_rule(self, rule_id: str, patch: dict, expected_revision: int,
                               audit_event: Optional[dict] = None) -> Optional[dict]:
        with self._session() as session:
            row = session.get(ComplianceRule, rule_id)
            if row is None or int(row.revision) != int(expected_revision):
                return None
            for field in ("kind", "value", "platform", "market", "category", "enabled"):
                if field in patch:
                    setattr(row, field, bool(patch[field]) if field == "enabled" else patch[field])
            row.revision = int(row.revision) + 1
            row.updated_at = time.time()
            session.add(row)
            if audit_event:
                session.add(AuditEvent(**audit_event))  # M25：与规则写入同事务
            result = _rule_to_dict(row)
            self._bump_version(session)
        return result

    def get_rules_version(self) -> int:
        with self._session() as session:
            row = session.get(ComplianceRuleVersion, 1)
            return int(row.version) if row is not None else 0

    def bump_rules_version(self) -> int:
        with self._session() as session:
            return self._bump_version(session)

    def _bump_version(self, session: Session) -> int:
        row = session.get(ComplianceRuleVersion, 1)
        if row is None:
            row = ComplianceRuleVersion(id=1, version=1, updated_at=time.time())
            session.add(row)
            new_version = 1
        else:
            row.version = int(row.version) + 1
            row.updated_at = time.time()
            session.add(row)
            new_version = int(row.version)
        session.flush()
        return new_version

    def add_compliance_snapshot(self, task_id: str, section_versions: dict, rows: list,
                                rules_version: int = 0, checks: dict | None = None) -> int:
        """追加一条快照（只增不改），返回自增主键。M27：checks 为 dict 时随快照保存。"""
        snapshot = _build_snapshot(task_id, section_versions, rows, rules_version, checks)
        with self._session() as session:
            guard_sql_write(session, task_id)
            session.add(snapshot)
            session.flush()
            snapshot_id = int(snapshot.id or 0)
        return snapshot_id

    def list_compliance_snapshots(self, task_id: str) -> list[dict]:
        with self._session() as session:
            rows = session.exec(
                select(ComplianceSnapshot)
                .where(ComplianceSnapshot.task_id == task_id)
                .order_by(ComplianceSnapshot.created_at, ComplianceSnapshot.id)
            ).all()
            return [_snapshot_to_dict(row) for row in rows]

    def get_compliance_snapshot(self, task_id: str, versions: dict) -> Optional[dict]:
        """M27：直接查库匹配（输出附带 checks 键；checks_json 列空/脏串 → None）。"""
        wanted = _normalize_versions(versions)
        with self._session() as session:
            rows = session.exec(
                select(ComplianceSnapshot)
                .where(ComplianceSnapshot.task_id == task_id)
                .order_by(ComplianceSnapshot.created_at, ComplianceSnapshot.id)
            ).all()
            candidates = [row for row in rows if _normalize_versions(row.section_versions) == wanted]
            if not candidates:
                return None
            selected = max(candidates, key=lambda row: (row.created_at, row.id))
            snap = _snapshot_to_dict(selected)
            snap["checks"] = _parse_json_text(selected.checks_json, None)
            return _unpack_snapshot(snap)

    def commit_compliance_recheck(self, task_id: str, rows: list, raw: str, checks: dict | None,
                                  ruleset_version: int, review: dict, section_versions: dict,
                                  *, metadata: dict | None = None, lease_id: str | None = None,
                                  expected_rows: list | None = None) -> bool:
        """M27 recheck 组合提交：合规行 + 段时间 + 快照 + review + 清 compliance 待复核标记。

        全部写入在同一 session（单事务）内完成，任一步失败整体回滚，
        review/快照/合规行三者均不落库；M28：快照段集 section_versions 由调用方按任务版本组装后传入。
        """
        with self._session() as session:
            if lease_id:
                locked = session.execute(update(Task).where(
                    Task.id == task_id, Task.status == "running", Task.meta_result["_agent_lease"]["id"].as_string() == lease_id,
                ).values(status=Task.status))
                if locked.rowcount != 1:
                    return False
            task = session.get(Task, task_id)
            if task is None or any(self._current_version(session, task_id, name) != value
                                   for name, value in section_versions.items()):
                return False
            if expected_rows is not None and _compliance_rows_in_session(session, task_id, lock=True) != expected_rows:
                return False
            self._apply_append(session, task, "compliance", rows)
            self._apply_append(session, task, "compliance_raw", raw)
            for key, value in (metadata or {}).items():
                self._apply_append(session, task, key, value)
            session.flush()  # 重写的合规行在本事务内可见，供快照读取落库后合规行
            self._ensure_section_row(session, task_id, "compliance").updated_at = time.time()
            session.add(_build_snapshot(
                task_id, section_versions, _compliance_rows_in_session(session, task_id),
                ruleset_version, checks,
            ))
            # 与 update_task 同语义：review dict 序列化存列；needs_review 清除 compliance 标记
            task.compliance_review_json = (
                json.dumps(review, ensure_ascii=False) if review is not None else None
            )
            task.needs_review = [name for name in (task.needs_review or []) if name != "compliance"]
            session.add(task)
            return True

    def append_audit_action(self, task_id: str, audit_id: str, event: dict) -> dict | None:
        with self._session() as session:
            # Take the same database row lock as the workflow claim. SQLite serializes this UPDATE.
            locked = session.execute(update(Task).where(
                Task.id == task_id, Task.deleted_at == 0, Task.status == "done",
            ).values(status=Task.status))
            if locked.rowcount != 1:
                return None
            task = session.get(Task, task_id)
            result = task.meta_result or {}
            updated, stored = _audit_action(result.get("agent_audits"), result.get("audit_actions") or [], audit_id, event)
            if updated is not None:
                self._apply_append(session, task, "audit_actions", updated)
            return stored

    def get_section_content_by_version(self, task_id: str, section: str, version: int) -> Optional[str]:
        with self._session() as session:
            row = session.exec(
                select(SectionRevision)
                .where(SectionRevision.task_id == task_id)
                .where(SectionRevision.section == section)
                .where(SectionRevision.version == int(version))
            ).first()
            return row.content if row is not None else None

    def list_tasks(self, limit: int = 10, owner_id: Optional[str] = None) -> list:
        count = _clamp_limit(limit)
        with self._session() as session:
            stmt = select(Task).where(Task.deleted_at == 0)
            if owner_id is not None:
                stmt = stmt.where(Task.owner_id == owner_id)
            rows = session.exec(
                stmt.order_by(Task.created_at.desc()).limit(count)
            ).all()
            return [
                {
                    "id": task.id,
                    "status": task.status,
                    "stage": task.stage,
                    "progress": task.progress,
                    "created": task.created_at,
                    "info": {
                        "product": task.product,
                        "selling_points": task.selling_points,
                        "params": task.params,
                        "category": task.category,
                        "platform": task.platform,
                        "market": task.market,
                        "languages": list(task.languages or []),
                    },
                    "error": task.error,
                    "demo": bool(task.demo or (task.meta_result or {}).get("demo")),
                    "workflow_version": int(task.workflow_version or 1),
                }
                for task in rows
            ]

    def cleanup(self) -> None:
        with self._session() as session:
            tasks = session.exec(select(Task).where(Task.owner_id.in_(["", "visitor"])).order_by(Task.created_at)).all()
            if len(tasks) <= MAX_TASKS:
                return
            overflow = len(tasks) - MAX_TASKS
            for task in tasks[:overflow]:
                for model in (
                    TaskSection,
                    SectionRevision,
                    ComplianceRow,
                    ComplianceSnapshot,
                    ChatMessage,
                    ImageAsset,
                    LlmCall,
                ):
                    for row in session.exec(
                        select(model).where(model.task_id == task.id)
                    ).all():
                        session.delete(row)
                session.delete(task)

    def record_llm_call(self, **kwargs) -> None:
        with self._session() as session:
            session.add(LlmCall(**kwargs, created_at=time.time()))

    def list_llm_calls(self, task_id: str) -> list[dict]:
        with self._session() as session:
            rows = session.exec(
                select(LlmCall)
                .where(LlmCall.task_id == task_id)
                .order_by(LlmCall.created_at)
            ).all()
            return [
                {
                    "task_id": row.task_id,
                    "section": row.section,
                    "capability": row.capability,
                    "provider": row.provider,
                    "model": row.model,
                    "prompt_version": row.prompt_version,
                    "latency_ms": row.latency_ms,
                    "tokens_in": row.tokens_in,
                    "tokens_out": row.tokens_out,
                    "usage_details": row.usage_details,
                    "status": row.status,
                    "error": row.error,
                    "created_at": row.created_at,
                }
                for row in rows
            ]

    def admin_usage_aggregate(self, from_ts: float, to_ts: float, *, breakdown: bool = False,
                              model: str | None = None, tool: str | None = None) -> dict:
        """范围聚合（M23）：SQL GROUP BY 单次完成（不拉全表），输出与内存聚合同构。

        - tokens_in/out 为 0 视为未上报，缺值传播为 null 由 domain 层完成；
        - 成本读落库计费快照 usage_details（provider 计费或费率），不重新估算；
        - 按业务时区 +08:00 自然日分桶；范围扫描走 db.py 建的 created_at 索引。
        """
        frag = _admin_usage_sql_fragments(self._engine.dialect.name)
        bind = {"from_ts": from_ts, "to_ts": to_ts}
        filters = "llm_call.created_at >= :from_ts AND llm_call.created_at < :to_ts "
        if model is not None:
            filters += "AND COALESCE(llm_call.model, '') = :model "
            bind["model"] = model
        if tool is not None:
            filters += "AND COALESCE(llm_call.section, '') = :tool "
            bind["tool"] = tool
        select_cols = (
            "COUNT(*) AS calls, SUM(tokens_in) AS tokens_in, SUM(tokens_out) AS tokens_out, "
            "SUM(CASE WHEN tokens_in = 0 THEN 1 ELSE 0 END) AS zero_in, "
            "SUM(CASE WHEN tokens_out = 0 THEN 1 ELSE 0 END) AS zero_out, "
            # COALESCE 对齐内存聚合：无合法定价行时 SUM 为 NULL，统一输出 0（unpriced 由 currency 判定）。
            "COALESCE(SUM({amount}), 0) AS amount"
        ).format(amount=frag["amount"])

        def _run(sql: str) -> list[dict]:
            with self._session() as session:
                rows = [dict(row) for row in session.execute(text(sql), bind).mappings().all()]
            # 与内存聚合一致的确定性组序（GROUP BY 无 ORDER BY 时 sqlite 顺序不保证）。
            rows.sort(key=lambda row: (row["bucket"], row["currency"] or ""))
            return rows

        totals_sql = (
            "SELECT '' AS bucket, {currency} AS currency, " + select_cols +
            f" FROM llm_call WHERE {filters}"
            "GROUP BY {currency}"
        ).format(currency=frag["currency"])
        by_day_sql = (
            "SELECT {day} AS bucket, {currency} AS currency, " + select_cols +
            f" FROM llm_call WHERE {filters}"
            "GROUP BY {day}, {currency}"
        ).format(day=frag["day"], currency=frag["currency"])
        by_user_sql = (
            "SELECT COALESCE(t.owner_id, '') AS bucket, {currency} AS currency, " + select_cols +
            " FROM llm_call LEFT JOIN task t ON t.id = llm_call.task_id "
            f"WHERE {filters}"
            "GROUP BY COALESCE(t.owner_id, ''), {currency}"
        ).format(currency=frag["currency"])
        capability_case = (
            "CASE WHEN capability IN ('text', 'vision', 'image') "
            "THEN capability ELSE 'other' END"
        )
        by_cap_sql = (
            f"SELECT {capability_case} AS bucket, {{currency}} AS currency, " + select_cols +
            f" FROM llm_call WHERE {filters}"
            f"GROUP BY {capability_case}, {{currency}}"
        ).format(currency=frag["currency"])
        groups = {
            "totals": _run(totals_sql),
            "by_day": _run(by_day_sql),
            "by_user": _run(by_user_sql),
            "by_capability": _run(by_cap_sql),
        }
        if breakdown:
            for name, column in (("by_model", "model"), ("by_tool", "section")):
                bucket = f"COALESCE({column}, '')"
                currency = frag["currency"]
                groups[name] = _run(
                    f"SELECT {bucket} AS bucket, {currency} AS currency, {select_cols} "
                    f"FROM llm_call WHERE {filters} GROUP BY {bucket}, {currency}"
                )
        return groups

    # ------------------------------------------------------------------
    # M25 管理后台：SQL 实现。写操作在单 session 内完成「业务写入 + 版本递增 +
    # 会话撤销 + 审计」，任一失败由 _session 上下文统一回滚。
    # ------------------------------------------------------------------
    def admin_write_audit_event(self, event: dict) -> None:
        """独立短事务写一条审计行（rejected 事件等无业务事务场景）。"""
        with self._session() as session:
            session.add(AuditEvent(**event))

    def _admin_page_where(self, stmt, after_key, model, ts_column, id_column):
        """(排序键, id) keyset 分页条件：created_at < ts OR (== AND id < last_id)。"""
        if after_key:
            ts, last_id = after_key
            stmt = stmt.where(or_(ts_column < ts, and_(ts_column == ts, id_column < last_id)))
        return stmt

    def admin_list_users(self, q: str, limit: int, after_key, *, now: float = 0,
                         status: str = "", plan: str = "") -> dict:
        with self._session() as session:
            stmt = select(User)
            if now:
                effective_plan = case(
                    (User.role != "user", None),
                    (and_(PlanMembership.status == "active", PlanMembership.expires_at > now), "pro"),
                    else_="basic",
                )
                stmt = select(User, effective_plan).outerjoin(PlanMembership, PlanMembership.user_id == User.id)
                if plan:
                    stmt = stmt.where(effective_plan == plan)
            if status:
                stmt = stmt.where(User.status == status)
            if q:
                stmt = stmt.where(or_(func.lower(User.username).like(f"%{q.lower()}%"), User.id == q))
            stmt = self._admin_page_where(stmt, after_key, User, User.created_at, User.id)
            rows = session.exec(
                stmt.order_by(User.created_at.desc(), User.id.desc()).limit(limit + 1)
            ).all()
            return {
                "rows": [
                    dict(_user_row_to_dict(user), plan=effective) for user, effective in rows[:limit]
                ] if now else [_user_row_to_dict(row) for row in rows[:limit]],
                "has_more": len(rows) > limit,
            }

    def admin_update_user_status(self, user_id: str, new_status: str, expected_version: int,
                                 actor: dict, request_id: str, reason: str, now: float) -> dict:
        with self._session() as session:
            user = session.get(User, user_id)
            if user is None:
                raise AdminOpError("NOT_FOUND", "账号不存在", 404)
            if user.role == "admin":
                raise AdminOpError("FORBIDDEN", "管理员账号受保护，无法修改", 403)
            if user.version != expected_version:
                raise AdminOpError("VERSION_CONFLICT", "记录已被更新，请刷新后重试", 409, {"field": "expected_version"})
            action = "user.disable" if new_status == "disabled" else "user.enable"
            old = {"status": user.status or "active", "version": user.version}
            new = {"status": new_status, "version": expected_version + 1}
            result = session.execute(
                update(User)
                .where(User.id == user_id, User.version == expected_version)
                .values(status=new_status, version=expected_version + 1)
            )
            if result.rowcount != 1:
                raise AdminOpError("VERSION_CONFLICT", "记录已被更新，请刷新后重试", 409, {"field": "expected_version"})
            # 停用即撤销该账号全部现有会话（与状态更新同事务）
            session.execute(delete(UserSession).where(UserSession.user_id == user_id))
            # 同事务审计：写入失败抛 AuditWriteError → _session 回滚全部业务变更
            record_audit(actor, action, "user", user_id, "success", request_id,
                         old_value=old, new_value=new, reason=reason, now=now, session=session)
            return {
                "user": {
                    "id": user.id, "username": user.username, "role": user.role,
                    "status": new_status, "version": expected_version + 1, "created_at": user.created_at,
                }
            }

    def admin_list_memberships(self, q: str, limit: int, after_key) -> dict:
        with self._session() as session:
            stmt = (
                select(User, PlanMembership)
                .join(PlanMembership, PlanMembership.user_id == User.id, isouter=True)
                .where(User.role == "user")
            )
            if q:
                stmt = stmt.where(or_(func.lower(User.username).like(f"%{q.lower()}%"), User.id == q))
            stmt = self._admin_page_where(stmt, after_key, User, User.created_at, User.id)
            rows = session.exec(
                stmt.order_by(User.created_at.desc(), User.id.desc()).limit(limit + 1)
            ).all()
            page = [
                {
                    "user": _user_row_to_dict(user),
                    "membership": _plan_membership_to_dict(m) if m is not None else None,
                }
                for user, m in rows[:limit]
            ]
            return {"rows": page, "has_more": len(rows) > limit}

    def admin_membership_action(self, user_id: str, action: str, duration_days,
                                expected_version: int, actor: dict, request_id: str, reason: str, now: float,
                                plan_id: str = "pro") -> dict:
        with self._session() as session:
            user = session.get(User, user_id)
            if user is None:
                raise AdminOpError("NOT_FOUND", "账号不存在", 404)
            if user.role == "admin":
                raise AdminOpError("FORBIDDEN", "管理员账号不在权益管理范围内", 403)
            membership = session.exec(
                select(PlanMembership).where(PlanMembership.user_id == user_id)
            ).first()
            derived = _derive_membership_status(
                _plan_membership_to_dict(membership) if membership is not None else None, now,
            )
            current_version = membership.version if membership is not None else 0
            if current_version != expected_version:
                raise AdminOpError("VERSION_CONFLICT", "记录已被更新，请刷新后重试", 409, {"field": "expected_version"})
            if action == "grant":
                if (user.status or "active") != "active":
                    raise AdminOpError("STATE_CONFLICT", "账号已停用，无法开通权益", 409)
                if derived not in GRANTABLE_MEMBERSHIP_STATUSES:
                    raise AdminOpError("STATE_CONFLICT", "当前权益状态不允许开通", 409)
                if duration_days not in VALID_DURATION_DAYS:
                    raise AdminOpError("VALIDATION_ERROR", "duration_days 只允许 30 或 90", 400, {"field": "duration_days"})
            elif action == "extend":
                if (user.status or "active") != "active":
                    raise AdminOpError("STATE_CONFLICT", "账号已停用，无法续期权益", 409)
                if derived != "active":
                    raise AdminOpError("STATE_CONFLICT", "当前权益状态不允许续期", 409)
                if duration_days not in VALID_DURATION_DAYS:
                    raise AdminOpError("VALIDATION_ERROR", "duration_days 只允许 30 或 90", 400, {"field": "duration_days"})
            else:
                if derived != "active":
                    raise AdminOpError("STATE_CONFLICT", "当前权益状态不允许撤销", 409)
                if duration_days is not None:
                    raise AdminOpError("VALIDATION_ERROR", "撤销请求不应携带 duration_days", 400, {"field": "duration_days"})
            if membership is None:
                old = {"status": derived, "version": current_version, "expires_at": None}
            else:
                old = {"status": derived, "version": current_version, "expires_at": membership.expires_at}
            row = None
            if action == "grant" and membership is None:
                # 首次开通：账号唯一约束保证并发开通只有一次成功（冲突 → 409）
                row = PlanMembership(
                    user_id=user_id, plan_id=plan_id, status="active", starts_at=now,
                    expires_at=now + duration_days * DAY_SECONDS, version=1, created_at=now,
                )
                session.add(row)
                new = {"plan_id": plan_id, "status": "active", "version": 1,
                       "expires_at": now + duration_days * DAY_SECONDS}
            elif action == "grant":
                result = session.execute(
                    update(PlanMembership)
                    .where(PlanMembership.user_id == user_id, PlanMembership.version == expected_version)
                    .values(plan_id=plan_id, status="active", starts_at=now,
                            expires_at=now + duration_days * DAY_SECONDS, version=expected_version + 1)
                )
                new = {"plan_id": plan_id, "status": "active", "version": expected_version + 1,
                       "expires_at": now + duration_days * DAY_SECONDS}
            elif action == "extend":
                # 从原到期时刻追加（保留开始时间）；投影值在 bulk update 前计算——
                # session.execute(update) 的 synchronize_session 会同步 ORM 缓存，事后读取会双重叠加
                new_expires = membership.expires_at + duration_days * DAY_SECONDS
                result = session.execute(
                    update(PlanMembership)
                    .where(PlanMembership.user_id == user_id, PlanMembership.version == expected_version)
                    .values(expires_at=PlanMembership.expires_at + duration_days * DAY_SECONDS,
                            version=expected_version + 1)
                )
                new = {"plan_id": membership.plan_id, "status": "active", "version": expected_version + 1,
                       "expires_at": new_expires}
            else:
                old_expires = membership.expires_at
                result = session.execute(
                    update(PlanMembership)
                    .where(PlanMembership.user_id == user_id, PlanMembership.version == expected_version)
                    .values(status="revoked", version=expected_version + 1)
                )
                new = {"plan_id": membership.plan_id, "status": "revoked", "version": expected_version + 1,
                       "expires_at": old_expires}
            if row is None and result.rowcount != 1:
                raise AdminOpError("VERSION_CONFLICT", "记录已被更新，请刷新后重试", 409, {"field": "expected_version"})
            record_audit(actor, f"membership.{action}", "membership", user_id, "success", request_id,
                         old_value=old, new_value=new, reason=reason, now=now, session=session)
            if row is None:
                # 已有权益行：bulk 条件更新路径（flush 让约束冲突在事务内转为 409）
                try:
                    session.flush()
                except IntegrityError as exc:
                    raise AdminOpError("VERSION_CONFLICT", "记录已被更新，请刷新后重试", 409,
                                       {"field": "expected_version"}) from exc
                if action == "grant":
                    projection = {
                        "user_id": user_id, "plan_id": plan_id, "status": "active", "starts_at": now,
                        "expires_at": now + duration_days * DAY_SECONDS, "version": expected_version + 1,
                        "created_at": membership.created_at,
                    }
                elif action == "extend":
                    projection = {
                        "user_id": user_id, "plan_id": membership.plan_id, "status": "active",
                        "starts_at": membership.starts_at,
                        "expires_at": new_expires,
                        "version": expected_version + 1, "created_at": membership.created_at,
                    }
                else:
                    projection = {
                        "user_id": user_id, "plan_id": membership.plan_id, "status": "revoked",
                        "starts_at": membership.starts_at, "expires_at": old_expires,
                        "version": expected_version + 1, "created_at": membership.created_at,
                    }
            else:
                # 首次开通：全新权益行
                projection = {
                    "user_id": user_id, "plan_id": plan_id, "status": "active", "starts_at": now,
                    "expires_at": now + duration_days * DAY_SECONDS, "version": 1, "created_at": now,
                }
            return {
                "membership": dict(projection),
                "user": {
                    "id": user.id, "username": user.username, "role": user.role,
                    "status": user.status or "active", "version": user.version,
                    "created_at": user.created_at,
                },
            }

    def admin_list_audit(self, q: str, actions, limit: int, after_key, *,
                         actor: str = "", action: str = "", since: str = "", before: str = "") -> dict:
        with self._session() as session:
            stmt = select(AuditEvent)
            if q:
                conds = [
                    func.lower(AuditEvent.actor_username).like(f"%{q.lower()}%"),
                    func.lower(AuditEvent.action).like(f"%{q.lower()}%"),
                    AuditEvent.target_id == q,
                ]
                if actions:
                    conds.append(AuditEvent.action.in_(actions))
                stmt = stmt.where(or_(*conds))
            if actor:
                stmt = stmt.where(func.lower(AuditEvent.actor_username) == actor)
            if action:
                stmt = stmt.where(AuditEvent.action == action)
            if since:
                stmt = stmt.where(AuditEvent.occurred_at >= since)
            if before:
                stmt = stmt.where(AuditEvent.occurred_at < before)
            stmt = self._admin_page_where(stmt, after_key, AuditEvent, AuditEvent.occurred_at, AuditEvent.id)
            rows = session.exec(
                stmt.order_by(AuditEvent.occurred_at.desc(), AuditEvent.id.desc()).limit(limit + 1)
            ).all()
            page = [
                {
                    "id": row.id, "occurred_at": row.occurred_at,
                    "actor_id": row.actor_id, "actor_username": row.actor_username,
                    "action": row.action, "target_type": row.target_type,
                    "target_id": row.target_id, "outcome": row.outcome,
                    "request_id": row.request_id,
                }
                for row in rows[:limit]
            ]
            return {"rows": page, "has_more": len(rows) > limit}

    def admin_overview(self, now: float) -> dict:
        with self._session() as session:
            start = now - DAY_SECONDS
            accounts = session.exec(select(func.count()).select_from(User)).one()
            active_pro = session.exec(
                select(func.count()).select_from(User)
                .join(PlanMembership, PlanMembership.user_id == User.id)
                .where(User.role == "user", User.status == "active",
                       PlanMembership.status == "active", PlanMembership.expires_at > now)
            ).one()
            # Older reports persisted the demo flag only inside the result JSON.
            window = [Task.created_at > start, Task.created_at <= now, Task.demo.is_(False),
                      func.coalesce(Task.meta_result["demo"].as_boolean(), False).is_(False)]
            tasks_24h = session.exec(select(func.count()).select_from(Task).where(*window)).one()
            failed_24h = session.exec(
                select(func.count()).select_from(Task).where(*window, Task.status == "failed")
            ).one()
            return {
                "accounts": int(accounts), "active_pro": int(active_pro),
                "tasks_24h": int(tasks_24h), "failed_tasks_24h": int(failed_24h),
            }

    def admin_task_activity(self, start: float, days: int) -> list[int]:
        boundaries = [start + day * DAY_SECONDS for day in range(days + 1)]
        columns = [
            func.count(case((and_(Task.created_at >= day_start, Task.created_at < day_end), 1)))
            for day_start, day_end in zip(boundaries, boundaries[1:])
        ]
        with self._session() as session:
            statement = select(*columns).where(
                Task.created_at >= boundaries[0], Task.created_at < boundaries[-1], Task.demo.is_(False),
                func.coalesce(Task.meta_result["demo"].as_boolean(), False).is_(False),
            )
            row = session.exec(statement).one()
            # days=1 时单列 select 的 .one() 返回标量，days>1 返回 Row / 元组
            if isinstance(row, (int, float)):
                row = (row,)
            return [int(count) for count in row]

    def add_image(
        self,
        kind: str,
        scene: str,
        url: str,
        demo: bool,
        task_id: str = "",
        storage: str = "local",
        owner_id: str = "",
        data: bytes = b"",
        format: str = "",
        object_key: str = "",
    ) -> dict:
        created_at = time.time()
        with self._session() as session:
            if active_slot.get():
                consume_sql_slot(session, owner_id)
            row = ImageAsset(
                task_id=task_id,
                owner_id=owner_id,
                kind=kind,
                scene=scene,
                storage=storage,
                key=url,
                demo=bool(demo),
                created_at=created_at,
                data=data,
                format=format,
                object_key=object_key,
            )
            session.add(row)
            session.flush()
            image_id = row.id
        return {
            "id": image_id,
            "kind": kind,
            "scene": scene,
            "url": url,
            "demo": bool(demo),
            "created_at": created_at,
        }

    def get_image(self, asset_id: int) -> Optional[dict]:
        """按主键取单条图片记录；data 为 bytes，旧记录无字节时收敛 b""；已软删视为不存在。"""
        with self._session() as session:
            row = session.get(ImageAsset, asset_id)
            if row is None or (row.deleted_at or 0):
                return None
            return {
                "id": row.id,
                "kind": row.kind,
                "scene": row.scene,
                "url": row.key,
                "demo": bool(row.demo),
                "created_at": row.created_at,
                "owner_id": row.owner_id,
                "storage": row.storage,
                "data": row.data if row.data is not None else b"",
                "format": row.format or "",
                "object_key": row.object_key or "",
            }

    def get_image_any(self, asset_id: int) -> Optional[dict]:
        """按主键取记录（含已软删），供批量删除幂等重试校验归属；投影带 deleted_at。"""
        with self._session() as session:
            row = session.get(ImageAsset, asset_id)
            if row is None:
                return None
            return {
                "id": row.id,
                "kind": row.kind,
                "scene": row.scene,
                "url": row.key,
                "demo": bool(row.demo),
                "created_at": row.created_at,
                "owner_id": row.owner_id,
                "storage": row.storage,
                "data": row.data if row.data is not None else b"",
                "format": row.format or "",
                "object_key": row.object_key or "",
                "deleted_at": float(row.deleted_at or 0.0),
            }

    def soft_delete_images(self, asset_ids: list) -> int:
        """软删指定图片（只删未删的），保留归属信息支撑幂等重试；返回本次新删行数。"""
        ids = [int(x) for x in asset_ids]
        if not ids:
            return 0
        deleted_at = time.time()
        with self._session() as session:
            rows = session.exec(
                select(ImageAsset).where(
                    ImageAsset.id.in_(ids), ImageAsset.deleted_at == 0
                )
            ).all()
            for row in rows:
                row.deleted_at = deleted_at
            return len(rows)

    def set_image_object(self, asset_id: int, object_key: str, image_format: str) -> None:
        """M33：回填私有资产存储键与原图格式（旧记录惰性迁移用）。"""
        with self._session() as session:
            row = session.get(ImageAsset, asset_id)
            if row is None:
                raise LookupError(f"图片记录不存在：{asset_id}")
            row.object_key = object_key
            row.format = image_format

    def list_source_images(self, limit: int = 10, owner_id: Optional[str] = None) -> list:
        """只取 kind == "source" 的记录（不含 data 字节），按 created_at/id 倒序。"""
        count = _clamp_image_limit(limit)
        with self._session() as session:
            stmt = select(ImageAsset).where(
                ImageAsset.kind == "source", ImageAsset.deleted_at == 0
            )
            if owner_id is not None:
                stmt = stmt.where(ImageAsset.owner_id == owner_id)
            rows = session.exec(
                stmt
                .order_by(ImageAsset.created_at.desc(), ImageAsset.id.desc())
                .limit(count)
            ).all()
            return [
                {
                    "id": row.id,
                    "kind": row.kind,
                    "scene": row.scene,
                    "url": row.key,
                    "demo": bool(row.demo),
                    "created_at": row.created_at,
                    "owner_id": row.owner_id,
                    "storage": row.storage,
                }
                for row in rows
            ]

    def list_images(self, limit: int = DEFAULT_IMAGES, owner_id: Optional[str] = None) -> list:
        count = _clamp_image_limit(limit)
        with self._session() as session:
            stmt = select(ImageAsset).where(
                ImageAsset.kind != "source", ImageAsset.deleted_at == 0
            )
            if owner_id is not None:
                stmt = stmt.where(ImageAsset.owner_id == owner_id)
            rows = session.exec(
                stmt
                .order_by(ImageAsset.created_at.desc(), ImageAsset.id.desc())
                .limit(count)
            ).all()
            return [
                {
                    "id": row.id,
                    "kind": row.kind,
                    "scene": row.scene,
                    "url": row.key,
                    "demo": bool(row.demo),
                    "created_at": row.created_at,
                    "owner_id": row.owner_id,
                    "storage": row.storage,
                    "format": row.format or "",
                    "object_key": row.object_key or "",
                }
                for row in rows
            ]


_repository: Optional[TaskRepository] = None


def get_repository() -> TaskRepository:
    """按 settings.REPOSITORY_BACKEND 返回单例仓储；生产默认 sqlite。"""
    global _repository
    if _repository is None:
        if (get_settings().repository_backend or "").lower() == "memory":
            _repository = MemoryRepository()
        else:
            _repository = SqlRepository()
    return _repository


def set_repository(repository: TaskRepository) -> None:
    """替换单例（测试隔离用）。"""
    global _repository
    _repository = repository


def reset_repository() -> None:
    """清空单例，下次 get_repository 重新按配置创建。"""
    global _repository
    _repository = None


def record_llm_call(
    task_id: str,
    section: str,
    capability: str = "text",
    provider: str = "",
    model: str = "",
    prompt_version: str = "",
    latency_ms: int = 0,
    tokens_in: int = 0,
    tokens_out: int = 0,
    status: str = "success",
    error: str = "",
    usage_details: Optional[dict] = None,
) -> None:
    """写一行 llm_call（委托当前 repository；密钥不入库）。"""
    get_repository().record_llm_call(
        task_id=task_id,
        section=section,
        capability=capability,
        provider=provider,
        model=model,
        prompt_version=prompt_version,
        latency_ms=latency_ms,
        tokens_in=tokens_in,
        tokens_out=tokens_out,
        status=status,
        error=error,
        usage_details=usage_details,
    )
