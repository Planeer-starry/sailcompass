"""M24c Skill 生命周期接口测试（PATCH lifecycle 2 端点与清单/导入投影演进）。

覆盖 C-API-LIFECYCLE@1 与 C-LIFECYCLE-DOMAIN@1 的冻结语义：
- GET /skills 投影 can_manage + 条目 id + lifecycle（降级行为保持）；
- GET/POST /imports 的顶层 can_manage 与条目/新建项 lifecycle；
- PATCH project：admin 成功 / visitor 401 / 失效会话 401 / user 403 / 404 / 409 / 400；
- PATCH imports：所有者成功 / 他人与 admin 越权 404（跨账号隔离）/ 409 / 404 / 401；
- 停用仍在清单 enabled=false、重新启用恢复、project 与 import lifecycle 独立；
- runtime_skill_view 停用排除与恢复（运行时发现唯一权威入口）。
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.domain import entitlements
from app.domain import skills_lifecycle as lc
from app.main import app
from app.storage.repository import get_repository

ORIGIN = "http://testserver"
SKILLS = "/api/v1/skills"
IMPORTS = "/api/v1/skills/imports"
MANIFEST_PATH = Path(__file__).resolve().parents[2] / "app" / "skills_manifest.json"
VALID_MD = b"---\nname: demo-skill\ndescription: a demo skill\n---\n\n# Demo\nbody\n"


# ---------------------------------------------------------------------------
# 基座
# ---------------------------------------------------------------------------

@pytest.fixture
def env(monkeypatch):
    """启用账号系统并清空机器 App-Key / 限流，避免干扰。"""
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


def _login_client(username: str, password: str) -> TestClient:
    client = _client()
    assert _login(client, username, password).status_code == 200, "登录失败"
    return client


def _admin_client() -> TestClient:
    return _login_client("admin", "secret")


def _user_client(username: str = "alice", password: str = "pw123") -> TestClient:
    auth.create_user(username, password, role="user")
    return _login_client(username, password)


def _uid(client: TestClient) -> str:
    return client.get("/api/v1/auth/session").json()["user"]["id"]


def _patch_project(client: TestClient, skill_id: str, body: dict):
    return client.patch(
        f"/api/v1/skills/project/{skill_id}/lifecycle", json=body, headers={"Origin": ORIGIN}
    )


def _patch_import(client: TestClient, import_id: str, body: dict):
    return client.patch(
        f"/api/v1/skills/imports/{import_id}/lifecycle", json=body, headers={"Origin": ORIGIN}
    )


def _manifest_skills() -> list[dict]:
    return json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["skills"]


def _seed_import(repo, import_id: str, user_id: str, name: str = "imported-skill") -> None:
    repo.create_skill_import(import_id, user_id, name, "导入描述", "skill.md", "原始正文", "digest-" + import_id)


# ---------------------------------------------------------------------------
# GET /skills 与 GET/POST /imports 投影（R4）
# ---------------------------------------------------------------------------

def test_skills_admin_projection_can_manage_and_lifecycle(env):
    """admin 视角：顶层 can_manage=true，条目含 id 与 lifecycle（无行默认启用/修订 1）。"""
    with _admin_client() as client:
        resp = client.get(SKILLS)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert set(body) == {"skills", "total", "can_manage", "generated_at"}
    assert body["can_manage"] is True
    item = next(s for s in body["skills"] if s["id"] == "commercial")
    assert set(item) == {"id", "name", "description", "source", "used_in", "lifecycle"}
    assert item["lifecycle"] == {"id": "commercial", "enabled": True, "revision": 1}
    assert "no-cache" in resp.headers.get("cache-control", "").lower()


def test_skills_guest_can_manage_false(env):
    """访客视角：can_manage=false，清单数据不缩水。"""
    with TestClient(app) as guest:
        body = guest.get(SKILLS).json()
    assert body["can_manage"] is False
    assert body["total"] == len(body["skills"])
    assert {s["id"] for s in body["skills"]} == {s["id"] for s in _manifest_skills()}


def test_imports_listing_can_manage_and_lifecycle(env):
    """GET /imports：顶层 can_manage=true，条目带 scope=import 的 lifecycle 投影。"""
    repo = get_repository()
    with _user_client() as alice:
        _seed_import(repo, "skill-imp-a", _uid(alice))
        resp = alice.get(IMPORTS)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["can_manage"] is True
    assert len(body["items"]) == 1
    assert body["items"][0]["lifecycle"] == {"id": "skill-imp-a", "enabled": True, "revision": 1}
    assert resp.headers.get("cache-control") == "private, no-store"


def test_import_created_201_has_lifecycle(env):
    """POST /imports 201：新条目即启用（enabled=true、revision=1，无 DB 行）。"""
    auth.create_user("alice", "pw123", role="user")
    client = _client()
    assert _login(client, "alice", "pw123").status_code == 200
    entitlements.activate_pro(_uid(client), days=30)
    with client:
        resp = client.post(
            IMPORTS,
            files={"file": ("skill.md", VALID_MD, "text/markdown")},
            headers={"Origin": ORIGIN},
        )
        assert resp.status_code == 201, resp.text
        item = resp.json()["item"]
        assert item["lifecycle"] == {"id": item["id"], "enabled": True, "revision": 1}
        listing = client.get(IMPORTS).json()
    assert listing["items"][0]["lifecycle"] == item["lifecycle"]


# ---------------------------------------------------------------------------
# PATCH /skills/project/{id}/lifecycle（仅管理员）
# ---------------------------------------------------------------------------

def test_patch_project_admin_success(env):
    """admin 停用项目 Skill：200 + lifecycle(enabled=false, revision+1)。"""
    repo = get_repository()
    with _admin_client() as client:
        resp = _patch_project(client, "commercial", {"enabled": False, "expected_revision": 1})
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"lifecycle": {"id": "commercial", "enabled": False, "revision": 2}}
    row = repo.get_skill_lifecycle("commercial", "project")
    assert row["revision"] == 2 and row["enabled"] is False


def test_patch_project_visitor_401_auth_required(env):
    """未登录 PATCH project → 401 AUTH_REQUIRED。"""
    with _client() as client:
        resp = _patch_project(client, "commercial", {"enabled": False, "expected_revision": 1})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "AUTH_REQUIRED"


def test_patch_project_stale_cookie_401_session_expired(env):
    """携带失效 Cookie PATCH project → 401 SESSION_EXPIRED。"""
    with _client() as client:
        resp = client.patch(
            "/api/v1/skills/project/commercial/lifecycle",
            json={"enabled": False, "expected_revision": 1},
            headers={"Origin": ORIGIN, "Cookie": f"{auth.SESSION_COOKIE_NAME}={'deadbeef' * 8}"},
        )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "SESSION_EXPIRED"


def test_patch_project_user_403(env):
    """普通账号 PATCH project → 403 FORBIDDEN。"""
    with _user_client() as client:
        resp = _patch_project(client, "commercial", {"enabled": False, "expected_revision": 1})
    assert resp.status_code == 403
    assert resp.json()["error"]["code"] == "FORBIDDEN"


def test_patch_project_unknown_404(env):
    """id 不在 manifest 条目 id 中 → 404 NOT_FOUND（存在性先于 body 校验）。"""
    with _admin_client() as client:
        resp = _patch_project(client, "no-such-skill", {"enabled": False, "expected_revision": 1})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_patch_project_conflict_409(env):
    """expected_revision 与当前不符 → 409 LIFECYCLE_REVISION_CONFLICT（乐观锁）。"""
    repo = get_repository()
    repo.upsert_skill_lifecycle("commercial", "project", "", True, 3, time.time())
    with _admin_client() as client:
        resp = _patch_project(client, "commercial", {"enabled": False, "expected_revision": 1})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "LIFECYCLE_REVISION_CONFLICT"
    assert repo.get_skill_lifecycle("commercial", "project")["revision"] == 3


@pytest.mark.parametrize(
    "bad_body",
    [
        {},
        {"expected_revision": 1},
        {"enabled": "no", "expected_revision": 1},
        {"enabled": False},
        {"enabled": False, "expected_revision": True},
        {"enabled": False, "expected_revision": "1"},
    ],
    ids=[
        "empty-body",
        "missing-enabled",
        "enabled-not-bool",
        "missing-revision",
        "revision-bool",
        "revision-not-int",
    ],
)
def test_patch_project_body_validation_400(env, bad_body):
    """body 非法（缺键/类型错/bool 不计整数）→ 400 VALIDATION_ERROR。"""
    with _admin_client() as client:
        resp = _patch_project(client, "commercial", bad_body)
    assert resp.status_code == 400, resp.text
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert set(error) == {"code", "message", "details"}


# ---------------------------------------------------------------------------
# PATCH /skills/imports/{id}/lifecycle（仅所有者；跨账号隔离）
# ---------------------------------------------------------------------------

def test_patch_import_owner_success(env):
    """所有者停用自己的导入副本：200 + lifecycle(enabled=false, revision+1)。"""
    repo = get_repository()
    with _user_client() as alice:
        _seed_import(repo, "skill-imp-a", _uid(alice))
        resp = _patch_import(alice, "skill-imp-a", {"enabled": False, "expected_revision": 1})
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"lifecycle": {"id": "skill-imp-a", "enabled": False, "revision": 2}}
    row = repo.get_skill_lifecycle("skill-imp-a", "import")
    assert row["revision"] == 2 and row["enabled"] is False


def test_patch_import_other_user_404(env):
    """操作他人导入 → 404 NOT_FOUND（跨账号隔离，不泄露存在性）。"""
    repo = get_repository()
    with _user_client("alice", "pw123") as alice:
        _seed_import(repo, "skill-imp-b", _uid(alice))
    with _user_client("bob", "pw456") as bob:
        resp = _patch_import(bob, "skill-imp-b", {"enabled": False, "expected_revision": 1})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"
    assert repo.get_skill_lifecycle("skill-imp-b", "import") is None


def test_patch_import_admin_other_404(env):
    """admin 访问他人导入同样 404（imports 端点不存在管理员豁免）。"""
    repo = get_repository()
    with _user_client("alice", "pw123") as alice:
        _seed_import(repo, "skill-imp-c", _uid(alice))
    with _admin_client() as admin:
        resp = _patch_import(admin, "skill-imp-c", {"enabled": False, "expected_revision": 1})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_patch_import_unknown_404(env):
    """导入 id 不存在 → 404 NOT_FOUND。"""
    with _user_client() as alice:
        resp = _patch_import(alice, "skill-ghost", {"enabled": False, "expected_revision": 1})
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_patch_import_conflict_409(env):
    """expected_revision 与当前不符 → 409 LIFECYCLE_REVISION_CONFLICT。"""
    repo = get_repository()
    with _user_client() as alice:
        _seed_import(repo, "skill-imp-d", _uid(alice))
        repo.upsert_skill_lifecycle("skill-imp-d", "import", _uid(alice), True, 2, time.time())
        resp = _patch_import(alice, "skill-imp-d", {"enabled": False, "expected_revision": 1})
    assert resp.status_code == 409
    assert resp.json()["error"]["code"] == "LIFECYCLE_REVISION_CONFLICT"
    assert repo.get_skill_lifecycle("skill-imp-d", "import")["revision"] == 2


def test_patch_import_stale_cookie_401_session_expired(env):
    """携带失效 Cookie PATCH imports → 401 SESSION_EXPIRED。"""
    with _client() as client:
        resp = client.patch(
            "/api/v1/skills/imports/skill-x/lifecycle",
            json={"enabled": False, "expected_revision": 1},
            headers={"Origin": ORIGIN, "Cookie": f"{auth.SESSION_COOKIE_NAME}={'deadbeef' * 8}"},
        )
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "SESSION_EXPIRED"


# ---------------------------------------------------------------------------
# 生命周期语义（R4：停用仍在清单 / 恢复 / 隔离 / 运行时排除）
# ---------------------------------------------------------------------------

def test_disabled_skill_still_listed_enabled_false(env):
    """停用后仍在 GET /skills 清单中显示（enabled=false），条目总数不变。"""
    with _admin_client() as client:
        assert _patch_project(client, "commercial", {"enabled": False, "expected_revision": 1}).status_code == 200
        body = client.get(SKILLS).json()
    assert body["total"] == len(body["skills"]) == len(_manifest_skills())
    item = next(s for s in body["skills"] if s["id"] == "commercial")
    assert item["lifecycle"] == {"id": "commercial", "enabled": False, "revision": 2}


def test_reenable_restores(env):
    """重新启用：expected_revision 用停用后的新值 → enabled=true、revision 递增到 3。"""
    repo = get_repository()
    with _admin_client() as client:
        _patch_project(client, "commercial", {"enabled": False, "expected_revision": 1})
        resp = _patch_project(client, "commercial", {"enabled": True, "expected_revision": 2})
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"lifecycle": {"id": "commercial", "enabled": True, "revision": 3}}
    row = repo.get_skill_lifecycle("commercial", "project")
    assert row["enabled"] is True and row["revision"] == 3


def test_project_and_import_lifecycle_independent(env):
    """同 id 的项目 Skill 与导入副本 lifecycle 行互不影响（UniqueConstraint 区分 scope）。"""
    repo = get_repository()
    with _user_client("alice", "pw123") as alice:
        _seed_import(repo, "commercial", _uid(alice), "imported-gpsr")
        with _admin_client() as admin:
            assert _patch_project(admin, "commercial", {"enabled": False, "expected_revision": 1}).status_code == 200
        # project 停用不影响导入副本：仍可按默认修订 1 停用再启用
        assert _patch_import(alice, "commercial", {"enabled": False, "expected_revision": 1}).status_code == 200
        assert _patch_import(alice, "commercial", {"enabled": True, "expected_revision": 2}).status_code == 200
        listing = alice.get(IMPORTS).json()
    assert listing["items"][0]["lifecycle"] == {"id": "commercial", "enabled": True, "revision": 3}
    with _admin_client() as admin:
        skills_body = admin.get(SKILLS).json()
    project_item = next(s for s in skills_body["skills"] if s["id"] == "commercial")
    assert project_item["lifecycle"] == {"id": "commercial", "enabled": False, "revision": 2}


def test_runtime_view_excludes_disabled_and_restores(env):
    """runtime_skill_view：停用条目被运行时发现排除，重新启用后恢复（唯一权威入口）。"""
    repo = get_repository()
    manifest_skills = _manifest_skills()
    view = lc.runtime_skill_view(repo, manifest_skills, repo.list_all_skill_imports())
    entries = view["skills"]
    assert entries == sorted(entries, key=lambda entry: (entry["scope"], entry["id"]))
    ids = {entry["id"] for entry in entries}
    assert "commercial" in ids
    with _admin_client() as client:
        assert _patch_project(client, "commercial", {"enabled": False, "expected_revision": 1}).status_code == 200
        after_disable = lc.runtime_skill_view(repo, manifest_skills, repo.list_all_skill_imports())
        assert "commercial" not in {entry["id"] for entry in after_disable["skills"]}
        assert _patch_project(client, "commercial", {"enabled": True, "expected_revision": 2}).status_code == 200
        after_enable = lc.runtime_skill_view(repo, manifest_skills, repo.list_all_skill_imports())
    assert "commercial" in {entry["id"] for entry in after_enable["skills"]}

def test_runtime_view_includes_import_rows_and_excludes_disabled_import(env):
    """运行时发现聚合导入行（scope=import）：停用导入被排除，重新启用后恢复。"""
    repo = get_repository()
    with _user_client() as alice:
        _seed_import(repo, "skill-imp-v", _uid(alice))
        assert _patch_import(alice, "skill-imp-v", {"enabled": False, "expected_revision": 1}).status_code == 200
        view = lc.runtime_skill_view(repo, _manifest_skills(), repo.list_all_skill_imports())
        ids = {(entry["scope"], entry["id"]) for entry in view["skills"]}
        assert ("import", "skill-imp-v") not in ids
        assert ("project", "commercial") in ids  # project 条目不受 import 停用影响
        assert _patch_import(alice, "skill-imp-v", {"enabled": True, "expected_revision": 2}).status_code == 200
    restored = lc.runtime_skill_view(repo, _manifest_skills(), repo.list_all_skill_imports())
    assert ("import", "skill-imp-v") in {(entry["scope"], entry["id"]) for entry in restored["skills"]}


def test_runtime_view_skips_manifest_entries_without_id(env):
    """manifest 条目缺 id 时跳过（不进入运行时发现），不崩溃。"""
    repo = get_repository()
    view = lc.runtime_skill_view(repo, [{"name": "no-id-skill"}], [])
    assert view == {"skills": []}


def test_set_enabled_rejects_invalid_args(env):
    """域层参数校验：scope 非法 / enabled 非 bool / expected_revision 非 int → 400 语义。"""
    repo = get_repository()
    with pytest.raises(lc.LifecycleValidationError):
        lc.set_enabled(repo, "x", "bad-scope", True, 1, "op", None)
    with pytest.raises(lc.LifecycleValidationError):
        lc.set_enabled(repo, "x", "project", "yes", 1, "op", None)
    with pytest.raises(lc.LifecycleValidationError):
        lc.set_enabled(repo, "x", "project", True, "1", "op", None)


def test_set_enabled_import_ownership_and_existence(env):
    """域层归属与存在性：lifecycle 行 owner 与操作者不一致 → 归属拒绝；导入列表无 id → 不存在。"""
    repo = get_repository()
    with _user_client() as alice:
        _seed_import(repo, "skill-imp-o", _uid(alice))
        # lifecycle 行 owner 被篡改为他人 → 归属拒绝（API 层同样映射 404 隔离）
        repo.upsert_skill_lifecycle("skill-imp-o", "import", "someone-else", True, 1, time.time())
        with pytest.raises(lc.LifecycleOwnershipError):
            lc.set_enabled(repo, "skill-imp-o", "import", False, 1, "op", _uid(alice))
    with pytest.raises(lc.LifecycleNotFoundError):
        lc.set_enabled(repo, "skill-absent", "import", False, 1, "op", "no-such-user")