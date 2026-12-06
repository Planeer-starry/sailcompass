from uuid import uuid4

from sqlmodel import Session, select

from app.api.v1 import _access
from app.storage.db import build_engine
from app.storage.models import ReportFeedback
from app.storage.repository import SqlRepository, get_repository, set_repository


def feedback_body(**overrides):
    return {
        "submission_id": str(uuid4()),
        "rating": "needs_improvement",
        "comment": "  请补充目标市场。  ",
        **overrides,
    }


def test_feedback_persists_and_retry_does_not_duplicate(client, tmp_path):
    engine = build_engine(f"sqlite:///{(tmp_path / 'feedback.db').as_posix()}")
    repo = SqlRepository(engine)
    set_repository(repo)
    try:
        task_id = repo.create_task()
        repo.append_result(task_id, listing="保温杯")
        repo.update_task(task_id, status="done")
        url = f"/api/v1/tasks/{task_id}/sections/listing/feedback"
        body = feedback_body()

        first = client.post(url, json=body)
        assert first.status_code == 200
        assert client.post(url, json=body).json() == first.json()
        conflict = client.post(url, json={**body, "rating": "helpful"})
        assert conflict.status_code == 409
        assert conflict.json()["error"]["code"] == "FEEDBACK_CONFLICT"
        with Session(engine) as session:
            feedback = session.exec(select(ReportFeedback)).one()
            assert (feedback.task_id, feedback.section, feedback.rating, feedback.comment) == (
                task_id, "listing", "needs_improvement", "请补充目标市场。",
            )
    finally:
        engine.dispose()


def test_feedback_rejects_unavailable_sections_and_private_reports(client, monkeypatch):
    repo = get_repository()
    public = repo.create_task(owner_id="visitor")
    private = repo.create_task(owner_id="private-owner")
    monkeypatch.setattr(_access.auth, "principal", lambda _: "visitor")
    for task_id in (public, private):
        repo.append_result(task_id, listing="保温杯")
        repo.update_task(task_id, status="done")

    pattern = "/api/v1/tasks/{}/sections/{}/feedback"
    assert client.post(pattern.format(private, "listing"), json=feedback_body()).status_code == 404
    empty = client.post(pattern.format(public, "insight"), json=feedback_body())
    assert empty.status_code == 409
    assert empty.json()["error"]["code"] == "SECTION_UNAVAILABLE"
    invalid = client.post(pattern.format(public, "listing"), json=feedback_body(comment="长" * 501))
    assert invalid.status_code == 422
