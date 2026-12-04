"""M18 专业版 Skill 导入接口测试（/api/v1/skills/imports）。"""
import time

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.domain import entitlements
from app.main import app
from app.storage.repository import get_repository

ORIGIN = "http://testserver"
IMPORTS = "/api/v1/skills/imports"

VALID_MD = b"---\nname: demo-skill\ndescription: a demo skill\n---\n\n# Demo\nbody\n"


@pytest.fixture
def env(monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    return monkeypatch


def _client() -> TestClient:
    return TestClient(app, base_url=ORIGIN)


def _login(client: TestClient, username: str, password: str):
    return client.post(
        "/api/v1/auth/session",
        json={"username": username, "password": password},
        headers={"Origin": ORIGIN},
    )


def _uid(client: TestClient) -> str:
    return client.get("/api/v1/auth/session").json()["user"]["id"]


def _pro_client(username: str = "alice", password: str = "pw123") -> TestClient:
    auth.create_user(username, password, role="user")
    client = _client()
    assert _login(client, username, password).status_code == 200
    entitlements.activate_pro(_uid(client), days=30)
    return client


def _plain_client(username: str = "bob", password: str = "pw456") -> TestClient:
    auth.create_user(username, password, role="user")
    client = _client()
    assert _login(client, username, password).status_code == 200
    return client


def _upload(client: TestClient, data: bytes = VALID_MD, filename: str = "skill.md"):
    return client.post(
        IMPORTS,
        files={"file": (filename, data, "text/markdown")},
        headers={"Origin": ORIGIN},
    )


def test_get_requires_login(env):
    with _client() as client:
        resp = client.get(IMPORTS)
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "UNAUTHORIZED"


def test_post_requires_login(env):
    with _client() as client:
        resp = _upload(client)
    assert resp.status_code == 401


def test_get_without_entitlement_can_import_false(env):
    with _plain_client() as client:
        resp = client.get(IMPORTS)
    assert resp.status_code == 200
    body = resp.json()
    assert body == {"can_import": False, "can_manage": True, "items": []}
    assert resp.headers.get("cache-control") == "private, no-store"


def test_post_without_entitlement_403(env):
    with _plain_client() as client:
        resp = _upload(client)
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_upload_valid_returns_201_item(env):
    with _pro_client() as client:
        resp = _upload(client)
        assert resp.status_code == 201, resp.text
        item = resp.json()["item"]
        assert item["name"] == "demo-skill"
        assert item["description"] == "a demo skill"
        assert item["original_filename"] == "skill.md"
        assert isinstance(item["id"], str) and item["id"]
        # 不泄露正文 / 摘要；M24c 新增 lifecycle 投影（新建即启用、修订 1）
        assert set(item) == {"id", "name", "description", "original_filename", "lifecycle"}
        assert item["lifecycle"] == {"id": item["id"], "enabled": True, "revision": 1}
        assert resp.headers.get("cache-control") == "private, no-store"
        listing = client.get(IMPORTS).json()
        assert listing["can_import"] is True
        assert len(listing["items"]) == 1


def test_duplicate_content_409(env):
    with _pro_client() as client:
        assert _upload(client).status_code == 201
        resp = _upload(client)
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "DUPLICATE_SKILL"


def test_oversize_413(env):
    big = VALID_MD + b"a" * (131072)
    with _pro_client() as client:
        resp = _upload(client, big)
    assert resp.status_code == 413
    assert resp.json()["error"]["code"] == "FILE_TOO_LARGE"


def test_bad_extension_422(env):
    with _pro_client() as client:
        resp = _upload(client, filename="skill.txt")
    assert resp.status_code == 422


def test_non_utf8_422(env):
    with _pro_client() as client:
        resp = _upload(client, b"---\nname: x\ndescription: y\n---\n\xff\xfe")
    assert resp.status_code == 422


def test_empty_file_422(env):
    with _pro_client() as client:
        resp = _upload(client, b"")
    assert resp.status_code == 422


def test_missing_metadata_422(env):
    with _pro_client() as client:
        resp = _upload(client, b"# no frontmatter\nbody\n")
    assert resp.status_code == 422


def test_invalid_yaml_422(env):
    with _pro_client() as client:
        resp = _upload(client, b"---\nname: [unclosed\n---\nbody\n")
    assert resp.status_code == 422


def test_missing_description_422(env):
    with _pro_client() as client:
        resp = _upload(client, b"---\nname: only-name\n---\nbody\n")
    assert resp.status_code == 422


def test_cross_account_isolation(env):
    with _pro_client("alice", "pw123") as ca:
        assert _upload(ca).status_code == 201
    with _pro_client("carol", "pw789") as cb:
        resp = cb.get(IMPORTS)
    assert resp.json()["items"] == []
    assert resp.json()["can_import"] is True


def test_read_after_membership_expired(env):
    with _pro_client() as client:
        assert _upload(client).status_code == 201
        user_id = _uid(client)
        now = time.time()
        get_repository().upsert_plan_membership(user_id, "pro", "active", now - 100, now - 10)
        resp = client.get(IMPORTS)
    body = resp.json()
    assert body["can_import"] is False
    assert len(body["items"]) == 1