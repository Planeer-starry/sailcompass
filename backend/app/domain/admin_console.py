"""M25 管理后台 domain：参数校验、游标编解码、投影组装与领域异常。

分层：仓储负责事务（Sql 单 session 多步写入），本模块负责
- 请求参数校验（limit/q/reason/duration_days）与领域异常 AdminConsoleError；
- 不透明游标编码（绑定列表类型与筛选条件，不匹配即参数错误）；
- AdminUser / AdminMembership / AdminModel / AdminAuditEvent 的响应投影；
- 平台模型只读列表（仅读部署配置，绝不调用供应商探活）。
"""
import base64
import json
import logging
import time
from datetime import datetime
from typing import Optional

from .admin_audit import REQUEST_ID_RE, new_audit_event, utc_iso
from .admin_usage import RangeValidationError, resolve_range
from .plan_models import platform_model_options
from ..agents import llm_config

LOGGER = logging.getLogger(__name__)

ACCOUNT_STATUSES = ("active", "disabled")
MEMBERSHIP_ACTIONS = ("grant", "extend", "revoke")
GRANTABLE_MEMBERSHIP_STATUSES = ("none", "expired", "revoked")
DURATION_CHOICES = (30, 90)
CAPABILITY_ORDER = ("text", "vision", "image")
DEFAULT_LIMIT = 20
LIMIT_RANGE = (1, 50)
Q_MAX_LEN = 100
REASON_MIN = 5
REASON_MAX = 300
DAY_SECONDS = 86400

# 审计动作中文名（与前端 AdminPanel 的映射一致；audit q 搜索据此把中文命中映射回动作代码）
ACTION_LABELS = {
    "user.enable": "启用账号",
    "user.disable": "停用账号",
    "membership.grant": "开通权益",
    "membership.extend": "续期权益",
    "membership.revoke": "撤销权益",
    "compliance_rule.create": "新建合规规则",
    "compliance_rule.update": "修改合规规则",
}


class AdminConsoleError(Exception):
    """管理后台领域失败：路由层转换为既有错误结构（code/message/status/details）。"""

    def __init__(self, code: str, message: str, status: int, details: Optional[dict] = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status = status
        self.details = details


def clamp_limit(limit: Optional[int]) -> int:
    """limit 默认 20、范围 1–50；显式非法值返回 400（文档 3 节）。"""
    if limit is None:
        return DEFAULT_LIMIT
    if limit < LIMIT_RANGE[0] or limit > LIMIT_RANGE[1]:
        raise AdminConsoleError("VALIDATION_ERROR", "limit 只允许 1-50", 400, {"field": "limit"})
    return limit


def normalize_q(q: Optional[str]) -> str:
    """q 去首尾空白后最多 100 字符。"""
    text = (q or "").strip()
    if len(text) > Q_MAX_LEN:
        raise AdminConsoleError("VALIDATION_ERROR", "q 最多 100 个字符", 400, {"field": "q"})
    return text


def validate_reason(reason: str, *, minimum: int = REASON_MIN) -> str:
    """写操作 reason 必填，先去除首尾空白。"""
    text = (reason or "").strip()
    if not minimum <= len(text) <= REASON_MAX:
        raise AdminConsoleError(
            "VALIDATION_ERROR", f"操作原因需为 {minimum}–{REASON_MAX} 个字", 400, {"field": "reason"},
        )
    return text


def validate_request_id(raw: Optional[str]) -> str:
    """X-Request-ID 校验长度与允许字符；无效或缺省时生成新值（文档 2 节）。"""
    from uuid import uuid4

    value = (raw or "").strip()
    if REQUEST_ID_RE.fullmatch(value):
        return value
    return uuid4().hex


def encode_cursor(kind: str, q: str, last_key: tuple) -> str:
    """编码游标：绑定列表类型、筛选词与最后一条的稳定排序键。"""
    payload = {"k": kind, "q": q, "ts": last_key[0], "id": last_key[1]}
    raw = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def decode_cursor(cursor: Optional[str], kind: str, q: str) -> Optional[tuple]:
    """解码游标：非法或与列表/筛选条件不匹配一律返回参数错误（文档 3 节）。"""
    if not cursor:
        return None
    try:
        raw = base64.urlsafe_b64decode(cursor.encode("ascii"))
        payload = json.loads(raw.decode("utf-8"))
        if payload.get("k") != kind or payload.get("q") != q:
            raise ValueError("cursor bound to another list")
        ts = float(payload["ts"])
        last_id = str(payload["id"])
        if not last_id:
            raise ValueError("missing cursor id")
        return ts, last_id
    except AdminConsoleError:
        raise
    except Exception as exc:
        raise AdminConsoleError("VALIDATION_ERROR", "cursor 无效或不匹配当前列表", 400, {"field": "cursor"}) from exc


def admin_user_view(user: dict) -> dict:
    """AdminUser 投影：绝不回传 password_hash。"""
    return {
        "id": user["id"],
        "username": user["username"],
        "role": user["role"],
        "status": user.get("status") or "active",
        "created_at": utc_iso(user.get("created_at") or 0.0),
        "version": int(user.get("version") or 1),
    }


def membership_status_view(status: str, expires_at: float, now: float) -> str:
    """权益状态派生：active 且到期等于/早于当前时刻 → expired（读时派生，不写回）。"""
    status = status or "none"
    if status == "active" and expires_at <= now:
        return "expired"
    return status


def admin_membership_view(user: dict, membership: Optional[dict], now: float) -> dict:
    """AdminMembership 投影：以普通账号为主左连接，从未开通 → none/version=0。"""
    if membership is None:
        status, expires_at, version = "none", None, 0
    else:
        status = membership_status_view(
            membership.get("status") or "none", membership.get("expires_at") or 0.0, now,
        )
        expires_ts = membership.get("expires_at") or 0.0
        expires_at = utc_iso(expires_ts) if expires_ts > 0 else None
        version = int(membership.get("version") or 1)
    return {
        "user_id": user["id"],
        "username": user["username"],
        "account_status": user.get("status") or "active",
        "status": status,
        # M51：会员套餐（pro / team / 空=从未开通）
        "plan": (membership.get("plan_id") or "") if membership is not None else "",
        "expires_at": expires_at,
        "version": version,
    }


def admin_audit_view(event: dict) -> dict:
    """AdminAuditEvent 投影：不含 reason / old_value / new_value（受限内部字段）。"""
    return {
        "id": event["id"],
        "occurred_at": event["occurred_at"],
        "actor": event["actor_username"],
        "action": event["action"],
        "target_id": event["target_id"],
        "outcome": event["outcome"],
        "request_id": event["request_id"],
    }


def actions_matching_query(q: str) -> Optional[list[str]]:
    """audit q 的动作中文名命中映射回动作代码；无命中且非纯代码匹配时给出空集合信号。

    返回 None 表示该 q 与动作中文名无关（走 actor/action/target_id 的 LIKE）；
    返回列表表示 q 命中了若干动作中文名，SQL 侧用 IN 精确并入。
    """
    text = q.lower()
    matched = [code for code, label in ACTION_LABELS.items() if text in label.lower() or text in code]
    return matched or None


def admin_model_items() -> list[dict]:
    """平台模型只读列表：来自部署配置（每能力至多一项，配置就绪才产条目）。

    状态仅由配置就绪程度决定，刷新绝不调用供应商探活；不暴露 base_url / 密钥。
    """
    env = llm_config.env_config()
    options = platform_model_options()
    ready_map = {
        "text": llm_config.text_ready(env),
        "vision": llm_config.vision_ready(env),
        "image": llm_config.image_ready(env),
    }
    items = []
    for capability in CAPABILITY_ORDER:
        if not ready_map[capability]:
            continue  # 未配置能力不产条目（部署配置仍是唯一来源，空配置即无记录）
        entries = options.get(capability) or []
        for entry in entries:
            items.append({
                "id": f"platform:{capability}:{entry.get('id', 'default')}",
                "label": entry.get("label") or entry.get("id", ""),
                "provider_label": "已配置服务商",
                "capability": capability,
                "status": "available",
            })
    return items


def build_overview(repo) -> dict:
    """运营概览四指标；updated_at 为统计用的服务端时间（UTC ISO 8601）。

    统计异常由调用方转 5xx（绝不把失败显示为 0）。
    """
    now = time.time()
    counts = repo.admin_overview(now)
    return {
        "accounts": counts["accounts"],
        "active_pro": counts["active_pro"],
        "tasks_24h": counts["tasks_24h"],
        "failed_tasks_24h": counts["failed_tasks_24h"],
        "updated_at": utc_iso(now),
    }


def record_rejected_audit(repo, actor: dict, action: str, target_type: str, target_id: str,
                          request_id: str, reason: str, now: float | None = None) -> None:
    """业务拒绝事件独立写入（无业务事务可回滚；写入失败仅记日志，不影响拒绝响应）。"""
    event = new_audit_event(actor, action, target_type, target_id, "rejected", request_id,
                            reason=reason, now=now)
    try:
        repo.admin_write_audit_event(event)
    except Exception:
        LOGGER.warning("rejected audit write failed", exc_info=True)


def build_admin_lists(repo, kind: str, q: str, limit: int, cursor: str, now: float) -> dict:
    """统一列表组装：分页查询 + 投影 + next_cursor（末页 null）。"""
    normalized_q = normalize_q(q)
    limit = clamp_limit(limit)
    after_key = decode_cursor(cursor, kind, normalized_q)
    if kind == "users":
        result = repo.admin_list_users(normalized_q, limit, after_key)
        items = [admin_user_view(row) for row in result["rows"]]
    elif kind == "memberships":
        result = repo.admin_list_memberships(normalized_q, limit, after_key)
        items = [admin_membership_view(row["user"], row["membership"], now) for row in result["rows"]]
    elif kind == "audit":
        result = repo.admin_list_audit(normalized_q, actions_matching_query(normalized_q), limit, after_key)
        items = [admin_audit_view(row) for row in result["rows"]]
    else:
        raise AdminConsoleError("VALIDATION_ERROR", "未知列表类型", 400, {"field": "kind"})
    next_cursor = None
    if result["has_more"] and items:
        rows = result["rows"]
        last = rows[-1]
        if kind == "users":
            next_cursor = encode_cursor(kind, normalized_q, (last.get("created_at") or 0.0, last["id"]))
        elif kind == "memberships":
            next_cursor = encode_cursor(kind, normalized_q, (last["user"].get("created_at") or 0.0, last["user"]["id"]))
        else:
            next_cursor = encode_cursor(kind, normalized_q, (0.0, last["id"]))
    return {"items": items, "next_cursor": next_cursor}


def build_account_directory(repo, q: str, limit: int, cursor: str | None, now: float,
                            status: str, plan: str) -> dict:
    normalized_q = normalize_q(q)
    fingerprint = json.dumps([normalized_q, status, plan], ensure_ascii=False)
    kind = "account_directory"
    after_key = decode_cursor(cursor, kind, fingerprint)
    result = repo.admin_list_users(normalized_q, clamp_limit(limit), after_key, now=now, status=status, plan=plan)
    rows = result["rows"]
    next_cursor = None
    if result["has_more"] and rows:
        last = rows[-1]
        next_cursor = encode_cursor(kind, fingerprint, (last.get("created_at") or 0.0, last["id"]))
    return {"items": [dict(admin_user_view(row), plan=row["plan"]) for row in rows], "next_cursor": next_cursor}


def build_audit_records(repo, q: str, limit: int, cursor: str | None, actor: str, action: str,
                        from_date: str | None, to_date: str | None) -> dict:
    normalized_q = normalize_q(q)
    actor = actor.strip().lower()
    try:
        window = resolve_range(None, from_date, to_date)
    except (RangeValidationError, OverflowError) as exc:
        raise AdminConsoleError("VALIDATION_ERROR", "请选择有效的审计查询日期", 400) from exc
    since = utc_iso(window["from_ts"]) if from_date else ""
    before = utc_iso(window["to_ts"]) if to_date else ""
    kind = "audit_records"
    fingerprint = json.dumps([normalized_q, actor, action, since, before], ensure_ascii=False)
    position = decode_cursor(cursor, kind, fingerprint)
    after_key = (utc_iso(position[0]), position[1]) if position else None
    result = repo.admin_list_audit(
        normalized_q, actions_matching_query(normalized_q), clamp_limit(limit), after_key,
        actor=actor, action=action, since=since, before=before,
    )
    rows = result["rows"]
    next_cursor = None
    if result["has_more"] and rows:
        last = rows[-1]
        next_cursor = encode_cursor(kind, fingerprint, (datetime.fromisoformat(last["occurred_at"]).timestamp(), last["id"]))
    return {"items": [admin_audit_view(row) for row in rows], "next_cursor": next_cursor}
