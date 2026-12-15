"""3.0 商品级长期记忆：快照、用户确认、来源追溯与失效标记（内存 + SQLite 双后端）。"""
import pytest

from app import auth
from app.domain import project_memory
from app.storage.db import build_engine
from app.storage.repository import SqlRepository, get_repository, set_repository

ORIGIN = "http://testserver"
PASSWORD = "mem-pass-123"
ADMIN_PASSWORD = "test-admin-password"
INFO = {"product": "旅行杯", "market": "美国", "platform": "Amazon",
        "selling_points": "轻便、防漏", "params": "容量 500 mL"}
REPAIR = {"attempt": 1, "audit_id": "a1", "state": "reviewed", "followup_audit_id": "a2",
          "finished_at": 111.0,
          "changes": [{"section": "listing", "from_version": 1, "to_version": 2,
                       "before": "x", "after": "y"}]}


@pytest.fixture(params=["memory", "sql"])
def project(client, request, tmp_path, monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", ADMIN_PASSWORD)
    if request.param == "sql":
        set_repository(SqlRepository(build_engine(f"sqlite:///{tmp_path / 'memory.db'}")))
    client.headers["Origin"] = ORIGIN
    owner = auth.create_user("mem-owner", PASSWORD, role="user")["id"]
    other = auth.create_user("mem-other", PASSWORD, role="user")["id"]
    assert client.post("/api/v1/auth/session", json={"username": "mem-owner", "password": PASSWORD}).status_code == 200
    repo = get_repository()
    task = repo.create_task(owner_id=owner)
    repo.update_task(task, info=INFO, status="done")
    return f"/api/v1/projects/{task}/memory", task, repo, owner, other


def _login(client, username, password=PASSWORD):
    assert client.post("/api/v1/auth/session", json={"username": username, "password": password}).status_code == 200


def _apply_reviewed_repair(repo, task):
    repo.append_result(task, agent_audits=[{"audit_id": "a1"},
                                            {"audit_id": "a2", "source_versions": {"listing": 2}}],
                       agent_repairs=[REPAIR])
    repo.set_current_version(task, "listing", 2)
    repo.update_task(task, compliance_review={"state": "current", "checks": {}})


def test_live_input_facts_are_read_without_storage(client, project):
    url, _, _, _, _ = project
    body = client.get(url).json()
    assert body["project_id"] == url.split("/")[-2]
    assert body["confirmed_count"] == 0 and body["updated_at"] is None
    facts = {e["key"]: e for e in body["entries"] if e["source"] == "user_input"}
    assert facts["product"]["text"] == "旅行杯"
    assert facts["market"]["text"] == "美国"
    assert facts["platform"]["text"] == "Amazon"
    assert facts["selling_points"]["text"] == "轻便、防漏"
    assert facts["params"]["text"] == "容量 500 mL"
    # 未填写的字段不会产生记忆（未知保持未知，不编造）
    assert "category" not in facts and "languages" not in facts
    assert all(e["status"] == "active" and not e["editable"] for e in facts.values())
    assert body["counts"]["user_confirmed"] == 0
    assert body["limits"]["max_stored"] == project_memory.MAX_STORED


def test_confirmed_memory_upsert_idempotent_and_can_be_forgotten(client, project):
    url, _, _, _, _ = project
    body = {"kind": "constraint", "key": "market_scope", "text": "只在美国站销售，不做欧洲站", "label": "市场范围"}
    first = client.post(url, json=body)
    assert first.status_code == 200, first.text
    entry = first.json()["entry"]
    assert first.json()["created"] is True
    assert entry["memory_id"].startswith("mem-") and entry["source"] == "user_confirmed"
    assert entry["status"] == "active" and entry["editable"] is True and entry["stale"] is False
    snapshot = first.json()["snapshot"]
    assert snapshot["confirmed_count"] == 1 and snapshot["updated_at"]
    saved = [e for e in snapshot["entries"] if e["source"] == "user_confirmed"]
    assert len(saved) == 1 and saved[0]["text"] == body["text"]

    # 重新读取仍在（持久化）；同内容重复提交幂等
    again = client.get(url).json()
    assert any(e["memory_id"] == entry["memory_id"] for e in again["entries"])
    replay = client.post(url, json=body)
    assert replay.json()["created"] is False
    assert replay.json()["entry"]["memory_id"] == entry["memory_id"]
    assert replay.json()["snapshot"]["confirmed_count"] == 1

    # 同 (kind,key) 新文本覆盖旧值：仍只有一条 active，不出现自相矛盾的记忆
    changed = client.post(url, json={**body, "text": "只在美国站销售"})
    assert changed.json()["created"] is True
    assert changed.json()["entry"]["memory_id"] == entry["memory_id"]
    assert changed.json()["entry"]["text"] == "只在美国站销售"
    current = client.get(url).json()
    saved = [e for e in current["entries"] if e["source"] == "user_confirmed"]
    assert len(saved) == 1 and saved[0]["text"] == "只在美国站销售"

    # 删除（遗忘）后不再出现；再次删除 404
    deleted = client.delete(url + "/" + entry["memory_id"])
    assert deleted.status_code == 200
    assert deleted.json()["snapshot"]["confirmed_count"] == 0
    assert all(e["memory_id"] != entry["memory_id"] for e in deleted.json()["snapshot"]["entries"])
    assert client.delete(url + "/" + entry["memory_id"]).status_code == 404


def test_memory_is_owner_scoped_and_blocks_admin_and_anonymous(client, project):
    url, _, repo, owner, other = project
    client.post(url, json={"kind": "preference", "key": "tone", "text": "专业、简洁"})
    _login(client, "mem-other")
    assert client.get(url).status_code == 404
    assert client.post(url, json={"kind": "preference", "key": "tone", "text": "别人的"}).status_code == 404
    assert client.delete(url + "/mem-whatever").status_code == 404
    # 其他账号自己的项目照常可读，且看不到 owner 的记忆
    other_task = repo.create_task(owner_id=other)
    repo.update_task(other_task, info={"product": "别人的商品"})
    other_body = client.get(f"/api/v1/projects/{other_task}/memory").json()
    assert [e["text"] for e in other_body["entries"]] == ["别人的商品"]
    # 管理员也不能读别人的商品记忆（项目归属仍是 owner）
    auth.ensure_admin_seeded()
    _login(client, "admin", ADMIN_PASSWORD)
    assert client.get(url).status_code == 404
    client.cookies.clear()
    assert client.get(url).status_code == 401


def test_audit_repair_memory_is_traceable_and_only_active_while_current(client, project):
    url, task, repo, _, _ = project
    _apply_reviewed_repair(repo, task)
    body = client.get(url).json()
    repair = next(e for e in body["entries"] if e["source"] == "audit_repair")
    assert repair["key"] == "repair:listing" and repair["kind"] == "decision"
    assert repair["status"] == "active" and repair["stale"] is False and repair["editable"] is False
    assert repair["source_ref"]["audit_id"] == "a1" and repair["source_ref"]["from_version"] == 1
    assert repair["source_ref"]["to_version"] == 2 and repair["source_ref"]["followup_audit_id"] == "a2"
    assert repair["recorded_at"] == 111.0
    assert "第 1 轮定向修订" in repair["text"] and "v1" in repair["text"] and "v2" in repair["text"]

    # 正文又被改到新版本 → 旧修订不再是当前事实
    repo.set_current_version(task, "listing", 3)
    stale = next(e for e in client.get(url).json()["entries"] if e["source"] == "audit_repair")
    assert stale["status"] == "stale" and stale["stale"] is True and "需复核" in stale["text"]

    # 回到被复审的版本但审查标记 stale → 同样不算当前
    repo.set_current_version(task, "listing", 2)
    repo.update_task(task, compliance_review={"state": "stale", "checks": {}})
    stale2 = next(e for e in client.get(url).json()["entries"] if e["source"] == "audit_repair")
    assert stale2["stale"] is True

    # 只有 reviewed 且复审仍对应 to_version 才是 active；failed 的修复记录永远 stale
    repo.update_task(task, compliance_review={"state": "current", "checks": {}})
    repo.append_result(task, agent_repairs=[{**REPAIR, "state": "failed"}])
    failed = [e for e in client.get(url).json()["entries"] if e["source"] == "audit_repair"]
    assert failed and all(e["stale"] is True for e in failed)


def test_memory_validation_and_stored_limit(client, project, monkeypatch):
    url, _, _, _, _ = project
    assert client.post(url, json={"kind": "nope", "key": "k", "text": "t"}).status_code == 400
    assert client.post(url, json={"kind": "preference", "key": "bad key!", "text": "t"}).status_code == 400
    assert client.post(url, json={"kind": "preference", "key": "k", "text": "   "}).status_code == 422
    assert client.post(url, json={"kind": "preference", "key": "k", "text": "x" * 501}).status_code == 422
    assert client.post(url, json={"kind": "preference", "key": "k", "text": "t", "extra": 1}).status_code == 422
    assert client.post(url, json={"kind": "preference", "key": "k"}).status_code == 422

    monkeypatch.setattr(project_memory, "MAX_STORED", 2)
    assert client.post(url, json={"kind": "preference", "key": "k1", "text": "a"}).status_code == 200
    assert client.post(url, json={"kind": "preference", "key": "k2", "text": "b"}).status_code == 200
    over = client.post(url, json={"kind": "preference", "key": "k3", "text": "c"})
    assert over.status_code == 400 and "最多" in over.json()["error"]["message"]
    # 已存在的 key 更新不受上限影响
    assert client.post(url, json={"kind": "preference", "key": "k1", "text": "a2"}).status_code == 200
