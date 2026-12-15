"""Phase 5a-2b：受限 AI 调用（listing_generate）的会员额度预留 / 结算 / 释放 / 幂等账本。

存储沿用账号级 JSON 存储（selection），命名空间 `ai-call/v1`（无新表）：
- identifier = 幂等键（`call:<digest>`）；`created_at` / `expires_at` / `status` = reserved|settled|released。
- `quota_usage` 的 `analyses_this_month` 会计入本月 **settled** 的账本条目（一次 Listing 生成 = 一次 AI 分析额度）。
- 预留：先检查 当前用量 + 未过期预留 < 当月上限；失败释放（released），超时预留（>10 分钟）视为作废。
- 幂等：同 digest 已 settled → 不重复预留/扣费（返回既有记录供重放）。
- 确认凭据绑定：`confirm:<owner|project|token>` 记录首次使用的 digest（工具+参数+版本）；
  同凭据换参数/换版本 → CONFIRMATION_BINDING_MISMATCH（防重放挪用）。
"""
from __future__ import annotations

import threading
import time

from . import plan_limits
from .agent_audit import fingerprint

SPACE = "ai-call/v1"
RESERVE_TTL = 600.0
# 同进程内串行化「额度检查 + 领取」（跨进程的同 digest 由 selection.create 唯一约束保证）。
_RESERVE_LOCK = threading.Lock()


def _now(now):
    return time.time() if now is None else now


def _records(repo, owner: str) -> list[dict]:
    return [r for r in repo.selection.list(owner, SPACE) if isinstance(r, dict)]


def _key(digest: str) -> str:
    return "call:" + digest


def live_reserved(repo, owner: str, now: float | None = None) -> int:
    t = _now(now)
    start = plan_limits.month_start_ts(now)
    return sum(1 for r in _records(repo, owner)
               if r.get("status") == "reserved" and float(r.get("expires_at") or 0) > t
               and float(r.get("created_at") or 0) >= start)


def get_call(repo, owner: str, digest: str):
    rec = repo.selection.get(owner, SPACE, _key(digest))
    return rec if isinstance(rec, dict) else None


def reserve(repo, owner: str, digest: str, tool: str, *, now: float | None = None) -> str:
    """原子领取一个 AI 分析名额。返回 claimed（本次领取）/ replay（已结算，历史结果）/ in_progress（他人执行中）。"""
    with _RESERVE_LOCK:
        return _reserve_locked(repo, owner, digest, tool, now=now)


def _reserve_locked(repo, owner: str, digest: str, tool: str, *, now: float | None = None) -> str:
    t = _now(now)
    rec = get_call(repo, owner, digest)
    if rec and rec.get("status") == "settled":
        return "replay"
    if rec and rec.get("status") == "reserved" and float(rec.get("expires_at") or 0) > t:
        return "in_progress"
    tier = plan_limits.current_tier(owner, repo=repo, now=t)
    limits = plan_limits.limits_for_tier(tier)
    used = plan_limits.usage(owner, repo=repo, now=t)["analyses_this_month"] + live_reserved(repo, owner, t)
    if used >= limits["analyses_per_month"]:
        raise plan_limits.QuotaExceeded(
            "PLAN_ANALYSIS_LIMIT",
            f"{plan_limits.PLAN_NAMES.get(tier, tier)}本月 AI 分析额度已用完"
            f"（{limits['analyses_per_month']} 次/月），请升级会员或下月再试。",
            {"tier": tier, "metric": "analyses_per_month", "used": used, "limit": limits["analyses_per_month"]})
    record = {"tool": tool, "owner": owner, "status": "reserved", "created_at": t,
              "expires_at": t + RESERVE_TTL, "digest": digest}
    if rec is None:
        # 原子领取：create 仅当记录不存在时插入（SQL 靠主键唯一约束；内存靠同一把锁）
        if repo.selection.create(owner, SPACE, _key(digest), record):
            return "claimed"
        fresh = get_call(repo, owner, digest)
        if fresh and fresh.get("status") == "settled":
            return "replay"
        return "in_progress"
    # 已 released 或 已过期 reserved（异常退出恢复）：接管
    repo.selection.put(owner, SPACE, _key(digest), record)
    return "claimed"


def touch(repo, owner: str, digest: str, *, now: float | None = None) -> bool:
    """执行中心跳：为 reserved 记录续期（仅在未结算时）；返回是否仍持有。"""
    t = _now(now)
    rec = get_call(repo, owner, digest)
    if not rec or rec.get("status") != "reserved":
        return rec is not None and rec.get("status") == "settled"
    rec["expires_at"] = t + RESERVE_TTL
    rec["heartbeat_at"] = t
    repo.selection.put(owner, SPACE, _key(digest), rec)
    return True


def settle(repo, owner: str, digest: str, result: dict | None = None) -> None:
    rec = get_call(repo, owner, digest) or {}
    rec.update(status="settled", settled_at=_now(None), result=result or {})
    repo.selection.put(owner, SPACE, _key(digest), rec)


def release(repo, owner: str, digest: str) -> None:
    rec = get_call(repo, owner, digest)
    if rec and rec.get("status") == "reserved":
        rec.update(status="released", released_at=_now(None))
        repo.selection.put(owner, SPACE, _key(digest), rec)


def confirm_key(owner: str, project_id: str, token: str) -> str:
    return "confirm:" + fingerprint([owner, project_id, token])[:32]


def claim_confirmation(repo, owner: str, project_id: str, token: str, tool: str, digest: str) -> None:
    """确认凭据绑定：一个凭据对同一工具只绑定一个 (args+输入版本) digest；
    同凭据换参数/版本再用同一工具 → CONFIRMATION_BINDING_MISMATCH；
    不同工具（如 listing_generate 后 compliance_review）可在同一确认下依次执行。"""
    key = confirm_key(owner, project_id, token)
    rec = repo.selection.get(owner, SPACE, key)
    tools = dict(rec.get("tools") or {}) if isinstance(rec, dict) else {}
    if tool in tools and tools[tool] != digest:
        raise PermissionError("CONFIRMATION_BINDING_MISMATCH")
    if tools.get(tool) == digest:
        return
    tools[tool] = digest
    repo.selection.put(owner, SPACE, key, {"tools": tools, "owner": owner, "project_id": project_id})
