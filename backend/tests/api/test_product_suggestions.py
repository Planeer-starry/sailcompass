from uuid import uuid4

from sqlmodel import Session, select

from app.storage.db import build_engine
from app.storage.models import ProductSuggestion
from app.storage.repository import SqlRepository, set_repository


def test_suggestion_is_stored_without_a_report_and_retry_reuses_it(client, tmp_path):
    engine = build_engine(f"sqlite:///{(tmp_path / 'suggestions.db').as_posix()}")
    set_repository(SqlRepository(engine))
    try:
        body = {
            "submission_id": str(uuid4()),
            "category": "experience",
            "content": "  希望保留上次选择的市场。  ",
        }
        url = "/api/v1/suggestions"
        first = client.post(url, json=body)
        assert first.status_code == 200
        assert client.post(url, json=body).json() == first.json()
        assert client.post(url, json={**body, "content": "另一个建议"}).status_code == 409
        with Session(engine) as session:
            suggestion = session.exec(select(ProductSuggestion)).one()
            assert suggestion.category == "experience"
            assert suggestion.content == "希望保留上次选择的市场。"
    finally:
        engine.dispose()


def test_suggestion_requires_valid_category_and_nonblank_content(client):
    url = "/api/v1/suggestions"
    body = {"submission_id": str(uuid4()), "category": "feature", "content": "   "}
    assert client.post(url, json=body).status_code == 422
    assert client.post(url, json={**body, "category": "unknown", "content": "建议"}).status_code == 422
    assert client.post(url, json={**body, "content": "字" * 801}).status_code == 422
