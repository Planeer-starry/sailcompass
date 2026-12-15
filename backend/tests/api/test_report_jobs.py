"""Report cancellation, restart recovery and worker fencing on both repository implementations."""
import time
from concurrent.futures import ThreadPoolExecutor
from threading import Event

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.domain import pipeline
from app.domain.agent_audit import RUN_LEASE_SECONDS
from app.domain.report_jobs import recover_reports, reserve_report, run_reserved
from app.main import app
from app.storage.db import build_engine, init_db
from app.storage.repository import MemoryRepository, SqlRepository, set_repository


@pytest.fixture(params=["memory", "sql"])
def repo(request, tmp_path):
    engine = None
    if request.param == "sql":
        engine = build_engine("sqlite:///" + (tmp_path / "report-jobs.db").as_posix())
        init_db(engine)
        repository = SqlRepository(engine=engine)
    else:
        repository = MemoryRepository()
    set_repository(repository)
    try:
        yield repository
    finally:
        if engine:
            engine.dispose()


def test_demo_flag_consistent_on_list_and_excluded_from_admin_totals(repo, client, monkeypatch):
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    result = client.post("/api/v1/tasks", json={"product": "旅行水杯"})
    assert result.status_code == 200
    assert client.get("/api/v1/tasks").json()["tasks"][0]["demo"] is True
    assert repo.admin_overview(time.time())["tasks_24h"] == 0
    assert repo.admin_task_activity(time.time() - 10, 1) == [0]


def test_startup_expires_abandoned_worker_and_resumes_from_checkpoint(repo, monkeypatch):
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    task_id = repo.create_task()
    lease = {**reserve_report("insight"), "expires_at": time.time() - 10}
    repo.update_task(task_id, info={"product": "旅行水杯"}, stage="insight")
    repo.append_result(task_id, demo=True, product="保留原文", _agent_lease=lease,
                       agent_runs=[{"section": "insight", "state": "running", "run_id": lease["id"]}])
    repo.add_revision(task_id, "product", "保留原文")
    repo.set_current_version(task_id, "product", 1)
    if isinstance(repo, SqlRepository):
        set_repository(SqlRepository(repo._engine))
    path = "/api/v1/tasks/" + task_id
    with TestClient(app) as client:
        task = client.get(path).json()["task"]
        assert task["status"] == "failed" and task["stage"] == "insight"
        execution = client.get(path + "/execution").json()
        assert execution["stops"][-1]["reason"] == "LEASE_EXPIRED"
        assert execution["runs"][-1]["state"] == "interrupted"
        assert recover_reports() == 0
        assert client.post(path + "/retry").json()["from_stage"] == "insight"
        result = client.get(path).json()["task"]
        assert result["status"] == "done" and result["sections"]["product"] == "保留原文"


def test_expiry_scan_does_not_revoke_a_renewed_lease(repo):
    task_id = repo.create_task()
    future = time.time() + RUN_LEASE_SECONDS + 10
    lease = reserve_report()
    repo.append_result(task_id, _agent_lease=lease)
    assert repo.expired_reports(future, future - RUN_LEASE_SECONDS) == [(task_id, lease)]
    repo.append_result(task_id, _agent_lease={**lease, "expires_at": future + 100})
    assert not repo.interrupt_report(task_id, lease, future, cancelled=False)
    assert repo.get_task(task_id)["status"] == "running"
    orphan = repo.create_task()
    assert recover_reports(future) == 1
    assert repo.get_task(orphan)["status"] == "failed"


def test_cancel_inflight_fences_late_writes_and_refuses_replayed_reservations(repo, client):
    task_id = repo.create_task()
    reservation = reserve_report()
    repo.append_result(task_id, _agent_lease=reservation)
    path = "/api/v1/tasks/" + task_id
    entered, release = Event(), Event()
    calls = []

    def provider(key):
        calls.append(key)
        entered.set()
        assert release.wait(10)
        repo.append_result(key, product="迟到的回复")
        repo.update_task(key, status="done")

    with ThreadPoolExecutor(max_workers=1) as pool:
        first = pool.submit(run_reserved, task_id, reservation, provider)
        try:
            assert entered.wait(10)
            run_id = client.get(path + "/execution").json()["cancellable_run"]
            assert run_id and run_id != reservation["id"]
            assert client.post(path + "/cancel", json={"run_id": reservation["id"]}).status_code == 409
            assert client.post(path + "/cancel", json={"run_id": run_id}).json() == {"stopped": True}
            assert client.post(path + "/cancel", json={"run_id": run_id}).status_code == 200
            task = repo.get_task(task_id)
            assert task["status"] == "failed" and "已停止" in task["error"]
            assert task["result"]["agent_stops"][-1]["reason"] == "CANCELLED"
            assert repo.claim_report_retry(task_id, None, reservation=reserve_report())
            assert client.post(path + "/cancel", json={"run_id": run_id}).status_code == 409
        finally:
            release.set()
        first.result()
    run_reserved(task_id, reservation, provider)
    assert calls == [task_id]
    task = repo.get_task(task_id)
    assert task["status"] == "running" and not task["result"].get("product")


def test_cancel_enforces_ownership_and_skips_editor_lease(repo, client, monkeypatch):
    task_id = repo.create_task(owner_id="owner")
    lease = reserve_report()
    repo.append_result(task_id, _agent_lease=lease)
    path = "/api/v1/tasks/" + task_id
    monkeypatch.setattr(auth, "principal", lambda _request: "user")
    monkeypatch.setattr(auth, "current_user_id", lambda _request: "other")
    assert client.post(path + "/cancel", json={"run_id": lease["id"]}).status_code == 404
    monkeypatch.setattr(auth, "current_user_id", lambda _request: "owner")
    repo.append_result(task_id, _agent_lease={"id": lease["id"], "expires_at": lease["expires_at"]})
    assert client.get(path + "/execution").json()["cancellable_run"] is None
    assert client.post(path + "/cancel", json={"run_id": lease["id"]}).status_code == 409
    assert repo.get_task(task_id)["status"] == "running"


def test_expired_worker_cannot_renew_before_monitor_scan(repo):
    from app.storage.report_jobs import ExecutionLeaseLost, worker
    task = repo.create_task()
    expired = dict(reserve_report(), expires_at=time.time() - 1)
    repo.append_result(task, _agent_lease=expired)
    token = worker.set((task, expired["id"]))
    try:
        with pytest.raises(ExecutionLeaseLost):
            repo.append_result(task, _agent_lease=reserve_report(), product="late")
    finally:
        worker.reset(token)
    assert recover_reports() == 1
    assert repo.get_task(task)["status"] == "failed"


@pytest.mark.parametrize("replay", [True, False])
def test_concurrent_last_slot(repo, monkeypatch, replay):
    from app.domain import plan_limits
    from threading import Barrier

    monkeypatch.setitem(plan_limits.PLAN_LIMITS["basic"], "projects", 1)
    barrier = Barrier(4)

    def admit(i):
        key = "same" if replay else str(i)
        barrier.wait(timeout=10)
        try:
            return repo.create_task_once(key, "owner", {"product": "cup"}, "hash",
                                         enforce_quota=True, initial={"_agent_lease": reserve_report()})
        except plan_limits.QuotaExceeded:
            return "rejected"

    with ThreadPoolExecutor(max_workers=4) as pool:
        outcomes = list(pool.map(admit, range(4)))
    assert outcomes.count(True) == 1
    assert outcomes.count(False if replay else "rejected") == 3
    assert len(repo.list_tasks(owner_id="owner")) == 1


def test_changed_product_requires_confirmation_before_reusing_market(repo, client, monkeypatch):
    monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
    task = repo.create_task()
    repo.update_task(task, status="failed", stage="listing", info={"product": "cup"})
    repo.append_result(task, demo=True, product="updated", insight="old analysis", agent_runs=[
        {"section": "insight", "state": "completed", "input_versions": {"product": 1}, "output_version": 1}
    ])
    repo.set_current_version(task, "product", 2)
    repo.set_current_version(task, "insight", 1)
    path = f"/api/v1/tasks/{task}/retry"
    denied = client.post(path)
    assert denied.status_code == 409 and denied.json()["error"]["details"]["stage"] == "insight"
    assert repo.get_task(task)["status"] == "failed"
    accepted = client.post(path, json={"from_stage": "insight"})
    assert accepted.json()["from_stage"] == "insight"
    assert repo.get_task(task)["status"] == "done"


def test_image_slots_shared_across_workers_and_released_on_error(repo, monkeypatch):
    from app.domain import plan_limits
    monkeypatch.setitem(plan_limits.PLAN_LIMITS["basic"], "images_per_month", 2)
    other = SqlRepository(repo._engine) if isinstance(repo, SqlRepository) else repo
    with pytest.raises(TimeoutError):
        with repo.image_slots("owner", 2):
            with pytest.raises(plan_limits.QuotaExceeded):
                with other.image_slots("owner", 1):
                    pytest.fail("overbooked")
            with other.image_slots("another", 1):
                other.add_image("main", "home", "", True, owner_id="another")
            repo.add_image("main", "home", "", True, owner_id="owner")
            raise TimeoutError()
    with other.image_slots("owner", 1):
        other.add_image("main", "home", "", True, owner_id="owner")
        with pytest.raises(RuntimeError):
            other.add_image("main", "home", "", True, owner_id="owner")
    assert plan_limits.usage("owner", repo)["images_this_month"] == 2
