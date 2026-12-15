"""Shared atomic admission for both generations of the report API."""
from uuid import UUID, uuid4

from ...domain.agent_audit import fingerprint
from ...domain.plan_limits import QuotaExceeded
from ...domain.report_jobs import reserve_report
from ...storage.repository import get_repository
from ._access import owner_key, require_task, viewer
from .errors import ApiError


def admit_report(request, info: dict, forced: bool, demo: bool):
    identity = viewer(request)
    owner = owner_key(request)
    supplied = request.headers.get("Idempotency-Key")
    try:
        key = str(UUID(supplied)) if supplied is not None else str(uuid4())
    except ValueError as exc:
        raise ApiError("VALIDATION_ERROR", "Idempotency-Key 必须为 UUID", 400) from exc
    task_id = fingerprint(["report-create", owner or identity, key])[:32]
    digest = fingerprint([info, forced])
    lease = reserve_report()
    try:
        created = get_repository().create_task_once(
            task_id, owner, info, digest, enforce_quota=identity == "user",
            initial={"_agent_lease": lease, "demo": demo},
        )
    except QuotaExceeded as exc:
        raise ApiError("PLAN_LIMIT_REACHED", exc.message, 403, exc.details) from exc
    if created:
        return task_id, lease
    existing = require_task(request, task_id)
    if (existing.get("result") or {}).get("_request_hash") != digest:
        raise ApiError("IDEMPOTENCY_CONFLICT", "提交标识已用于另一份报告", 409)
    return task_id, None
