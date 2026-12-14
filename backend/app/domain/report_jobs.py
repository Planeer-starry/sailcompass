"""Persisted execution reservations and recovery for the four-stage report."""
import logging
import time
from uuid import uuid4

from ..storage.report_jobs import ExecutionLeaseLost, worker
from ..storage.repository import get_repository
from .agent_audit import RUN_LEASE_SECONDS

LOGGER = logging.getLogger(__name__)


def reserve_report(resume: str = "product") -> dict:
    return {"id": uuid4().hex, "kind": "pipeline", "resume": resume,
            "expires_at": time.time() + RUN_LEASE_SECONDS}


def run_reserved(task_id: str, reservation: dict, callback, *args, **kwargs) -> None:
    """Trade the one-use reservation for a worker lease before the first paid call."""
    repo = get_repository()
    if reservation["expires_at"] <= time.time():
        repo.interrupt_report(task_id, reservation, time.time(), cancelled=False)
        return
    active = reserve_report(reservation["resume"])
    if not repo.claim_report_retry(task_id, None, expired_lease=reservation, reservation=active):
        return
    token = worker.set((task_id, active["id"]))
    try:
        callback(task_id, *args, **kwargs)
    except ExecutionLeaseLost:
        # A late provider response must not replace a stopped task or a retry's result.
        LOGGER.info("Discarding superseded report execution task=%s", task_id)
    finally:
        worker.reset(token)


def recover_reports(now: float | None = None) -> int:
    """Fail abandoned work explicitly. Never resubmit a paid call without user confirmation."""
    repo = get_repository()
    timestamp = time.time() if now is None else now
    interrupted = 0
    for task_id, lease in repo.expired_reports(timestamp, timestamp - RUN_LEASE_SECONDS):
        if repo.interrupt_report(task_id, lease, timestamp, cancelled=False):
            LOGGER.warning("Expired report execution, manual retry available task=%s", task_id)
            interrupted += 1
    return interrupted
