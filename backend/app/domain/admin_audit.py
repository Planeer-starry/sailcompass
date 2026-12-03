"""M25 管理操作审计助手：审计行构造与同事务写入。

- record_audit 按交接文档签名：与业务写入同一事务（调用方传 session）；
- Sql 路径 session.add(AuditEvent)（由调用方的短事务提交/回滚）；
- Memory 路径 repo.append_audit_event(dict)（仓储方法内部保证与业务变更原子落地）；
- 写入失败包装为 AuditWriteError 抛出，由调用方回滚整个事务（业务与审计一起失败）。
绝不记录：Cookie、密码哈希、密钥、模型输入输出、账单明细。
"""
import re
from datetime import datetime, timezone
from uuid import uuid4

AUDIT_ACTIONS = (
    "user.enable",
    "user.disable",
    "membership.grant",
    "membership.extend",
    "membership.revoke",
    "compliance_rule.create",
    "compliance_rule.update",
)
AUDIT_OUTCOMES = ("success", "rejected")
REQUEST_ID_RE = re.compile(r"[A-Za-z0-9._-]{1,128}")


class AuditWriteError(RuntimeError):
    """审计写入失败：调用方须回滚整个业务事务（文档 4 节）。"""


def utc_iso(ts: float | None = None) -> str:
    """UTC ISO 8601（秒级 Z 后缀，如 2026-12-03T02:00:00Z）。"""
    moment = datetime.fromtimestamp(ts, tz=timezone.utc) if ts is not None else datetime.now(tz=timezone.utc)
    return moment.strftime("%Y-%m-%dT%H:%M:%SZ")


def new_audit_event(
    actor: dict,
    action: str,
    target_type: str,
    target_id: str,
    outcome: str,
    request_id: str,
    old_value: dict | None = None,
    new_value: dict | None = None,
    reason: str = "",
    now: float | None = None,
) -> dict:
    """构造一条审计行；id 与 occurred_at 由服务端生成，非法动作/结果直接抛错。"""
    if action not in AUDIT_ACTIONS:
        raise ValueError(f"unknown audit action: {action}")
    if outcome not in AUDIT_OUTCOMES:
        raise ValueError(f"unknown audit outcome: {outcome}")
    return {
        "id": "audit-" + uuid4().hex[:16],
        "occurred_at": utc_iso(now),
        "actor_id": str((actor or {}).get("id", "")),
        "actor_username": str((actor or {}).get("username", "")),
        "action": action,
        "target_type": target_type,
        "target_id": str(target_id or ""),
        "outcome": outcome,
        "request_id": request_id,
        "reason": reason or "",
        "old_value": old_value,
        "new_value": new_value,
    }


def record_audit(
    actor: dict,
    action: str,
    target_type: str,
    target_id: str,
    outcome: str,
    request_id: str,
    old_value: dict | None = None,
    new_value: dict | None = None,
    reason: str = "",
    now: float | None = None,
    session=None,
    repo=None,
) -> dict:
    """写入一条审计记录（文档签名 + Memory 载体扩展参数 repo）。

    - session（sqlalchemy Session）：Sql 路径，add 进当前事务，由调用方统一提交/回滚；
    - repo（MemoryRepository）：Memory 路径，事务方法内部与业务变更原子落地；
    - 写入异常一律包装为 AuditWriteError 抛出：Sql 由 _session 上下文回滚，
      Memory 由事务方法在落地变更前调用本函数，失败则不落地任何变更。
    """
    event = new_audit_event(actor, action, target_type, target_id, outcome, request_id,
                            old_value=old_value, new_value=new_value, reason=reason, now=now)
    try:
        if session is not None:
            from ..storage.models import AuditEvent

            session.add(AuditEvent(**event))
        elif repo is not None:
            repo.append_audit_event(event)
        else:
            raise AuditWriteError("audit sink missing: pass session or repo")
    except AuditWriteError:
        raise
    except Exception as exc:  # 任何写入失败都不允许业务静默成功
        raise AuditWriteError(f"audit write failed: {exc}") from exc
    return event