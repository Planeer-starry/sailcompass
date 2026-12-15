"""Execution fencing for report writes. Network calls never hold a database lock."""
import time
from contextvars import ContextVar
from functools import wraps

from sqlalchemy import update

from .models import Task

worker: ContextVar[tuple[str, str] | None] = ContextVar("report_worker", default=None)


class ExecutionLeaseLost(RuntimeError):
    """A cancellation or another worker has superseded this execution."""


def worker_id(task_id: str) -> str | None:
    current = worker.get()
    return current[1] if current and current[0] == task_id else None


def valid_lease(lease: dict, identifier: str) -> bool:
    expiry = lease.get("expires_at")
    return lease.get("id") == identifier and isinstance(expiry, (float, int)) and expiry > time.time()


def guard_memory_write(method):
    @wraps(method)
    def locked(repo, task_id, *args, **kwargs):
        with repo._lock:
            identifier = worker_id(task_id)
            if identifier:
                task = repo._tasks.get(task_id) or {}
                lease = (task.get("result") or {}).get("_agent_lease") or {}
                if task.get("status") != "running" or task.get("deleted_at") or not valid_lease(lease, identifier):
                    raise ExecutionLeaseLost()
            return method(repo, task_id, *args, **kwargs)
    return locked


def lock_task(session, task_id: str, identifier: str | None) -> bool:
    # Conditional UPDATE takes the row lock in PostgreSQL and the write lock in SQLite.
    # A separate read-then-write lets late completions overwrite a cancelled or retried task.
    lease_id = Task.meta_result["_agent_lease"]["id"].as_string()
    return session.execute(
        update(Task).where(
            Task.id == task_id, Task.deleted_at == 0, Task.status == "running",
            lease_id == identifier if identifier else lease_id.is_(None),
        ).values(status="running")
    ).rowcount == 1


def guard_sql_write(session, task_id: str) -> None:
    identifier = worker_id(task_id)
    if not identifier:
        return
    if not lock_task(session, task_id, identifier):
        raise ExecutionLeaseLost()
    # Check after acquiring the lock: time spent waiting consumes the lease too.
    task = session.get(Task, task_id, populate_existing=True)
    if not valid_lease((task.meta_result or {}).get("_agent_lease") or {}, identifier):
        raise ExecutionLeaseLost()


def stop_metadata(meta: dict, stage: str, timestamp: float, cancelled: bool) -> tuple[str, str, dict]:
    """Keep the public failed/retry contract and persist a distinct stop reason."""
    lease = meta.get("_agent_lease") or {}
    checkpoint = meta.get("_audit_resume_stage") or lease.get("resume") or stage or "product"
    code = "CANCELLED" if cancelled else "LEASE_EXPIRED"
    reason = "已停止生成，已完成的段落保留，可重试。" if cancelled else "任务执行中断，已保留进度，可从中断阶段重试。"
    changes = {"failed_stage": checkpoint, "_agent_lease": None, "_report_preview": None}
    for key in ("agent_runs", "agent_repairs"):
        changes[key] = [
            {**row, "state": "interrupted", "error_code": code, "interrupted_at": timestamp}
            if row.get("state") == "running" else row for row in meta.get(key, [])
        ]
    changes["agent_stops"] = [*meta.get("agent_stops", []), {
        "run_id": lease.get("id"), "reason": code, "stage": checkpoint, "at": timestamp,
    }]
    return checkpoint, reason, {**meta, **changes}
