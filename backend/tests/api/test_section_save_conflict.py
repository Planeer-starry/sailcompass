import pytest

from app.domain import pipeline
from app.storage.db import build_engine, init_db
from app.storage.repository import SqlRepository, get_repository, set_repository


@pytest.mark.parametrize("storage", ["memory", "sqlite"])
def test_direct_save_compares_against_original_under_edit_lock(client, monkeypatch, tmp_path, storage):
    engine = None
    if storage == "sqlite":
        engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/edit-conflict.db")
        init_db(engine)
        set_repository(SqlRepository(engine))
    try:
        monkeypatch.setattr(pipeline, "DEMO_STEP_SECONDS", 0)
        response = client.post("/api/v1/tasks", json={"product": "SC-500 保温杯", "params": "容量 500 mL"})
        task_id = response.json()["task"]["id"]
        path = "/api/v1/tasks/" + task_id
        original = client.get(path).json()["task"]["sections"]["listing"]
        repo = get_repository()
        newer = original + "\n操作员 A 已提交。"
        second = original + "\n操作员 B 的草稿。"
        claim = repo.claim_report_retry
        original_version = repo.get_current_version(task_id, "listing")
        actual_version = original_version + 1

        def concurrent_write(*args, **kwargs):
            # A save was completed between reading the task for authorizing B and claiming its lock.
            repo.add_revision(task_id, "listing", newer, "A", version=actual_version)
            repo.set_current_version(task_id, "listing", actual_version)
            repo.append_result(task_id, listing=newer)
            stored = repo.get_task(task_id)
            repo.update_task(task_id, compliance_review={**stored["compliance_review"], "state": "stale"},
                             needs_review=["compliance"])
            return claim(*args, **kwargs)

        section_path = path + "/sections/listing"
        with monkeypatch.context() as m:
            m.setattr(repo, "claim_report_retry", concurrent_write)
            stale = client.patch(section_path, json={"content": second, "original": original})
        assert stale.status_code == 409 and stale.json()["error"]["code"] == "REVISION_VERSION_CONFLICT"
        after = client.get(path).json()["task"]
        assert after["status"] == "done" and after["sections"]["listing"] == newer
        assert after["compliance_review"]["state"] == "stale"
        assert after["needs_review"] == ["compliance"]
        assert repo.get_current_version(task_id, "listing") == actual_version

        assert client.patch(section_path, json={"content": second, "original": newer}).status_code == 200
        updated = client.get(path).json()["task"]
        assert updated["sections"]["listing"] == second
        assert updated["compliance_review"]["state"] == "stale"
        assert repo.get_current_version(task_id, "listing") == actual_version + 1
        assert client.post(path + "/export", json={"format": "md"}).json()["error"]["code"] == "COMPLIANCE_REVIEW_STALE"
    finally:
        if engine is not None:
            engine.dispose()
