"""M26 图集批量删除 + 产品分析段追问 API 验收测试。

任务 A：POST /api/v1/images/batch-delete——多选删除回执、刷新后排除、幂等重试相同回执、
ids 去重、整批权限拒绝（不存在/非本人 404 不泄露存在性，原列表保留）、ids 格式四类
400 VALIDATION_ERROR、source 拍照原图索引同步清理（列表排除 + content 端点 404）、
本服务控制的独占文件在 DB 提交后清理（外部托管链接随记录移除）。

任务 B：POST /api/v1/tasks/{task_id}/chat 的 section=product——产品分析正文作为回答
依据（context 只含 product 段）、空正文/旧任务缺段 400、演示模式 demo:true 且不要求
正文、跨账号 404、现有四段（insight/listing/compliance/quality）demo 与非 demo 均可问。

mock 边界：A 组全部走 demo 生图与真实仓储；B 组非 demo 用例只 patch
chat_v1.answer_question（捕获 context 实参），归属校验/演示分支/会话落库走真实实现。
仓储由全局 conftest 每用例换新内存实例。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.agents import image_gen
from app.api.v1 import chat_v1
from app.main import app
from app.storage import memory as task_manager
from app.storage.repository import get_repository

ORIGIN = "http://testserver"


# ---------------------------------------------------------------------------
# 夹具与帮助函数
# ---------------------------------------------------------------------------
@pytest.fixture
def env(monkeypatch):
    """账号系统启用 + 文本三件套：admin 会话的 chat 进非 demo 分支。"""
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.setenv("API_BASE_URL", "https://api.example.com")
    monkeypatch.setenv("API_KEY", "k-text")
    monkeypatch.setenv("MODEL", "text-model")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    return monkeypatch


@pytest.fixture
def visitor_client(env):
    """启用账号系统的匿名访客（无 Cookie、无 Force 头）：owner_scope=visitor，走隔离校验。"""
    with TestClient(app) as test_client:
        yield test_client


def _client() -> TestClient:
    return TestClient(app, base_url=ORIGIN)


def _login(client: TestClient, username: str, password: str) -> None:
    resp = client.post(
        "/api/v1/auth/session",
        json={"username": username, "password": password},
        headers={"Origin": ORIGIN},
    )
    assert resp.status_code == 200, resp.text


def _login_admin() -> TestClient:
    client = _client()
    _login(client, "admin", "secret")
    return client


def _login_user(name: str, password: str) -> TestClient:
    auth.create_user(name, password, role="user")
    client = _client()
    _login(client, name, password)
    return client


def _current_user_id(client: TestClient) -> str:
    return client.get("/api/v1/auth/session").json()["user"]["id"]


def _generate_ids(client: TestClient, count: int = 1) -> list:
    """demo 生图落图集；demo 响应不含 id，从图集列表 diff 取本次新记录 id。"""
    before = set(_gallery_ids(client))
    resp = client.post(
        "/api/v1/images/generate",
        json={"product": "316 不锈钢保温杯", "scene": "outdoor", "image_kind": "main", "count": count},
    )
    assert resp.status_code == 200, resp.text
    added = [item for item in _gallery_ids(client) if item not in before]
    assert len(added) >= count
    return added[:count]


def _gallery_ids(client: TestClient) -> list:
    return [item["id"] for item in client.get("/api/v1/images").json()["images"]]


def _delete(client: TestClient, ids: list):
    return client.post("/api/v1/images/batch-delete", json={"ids": ids})


def _seed_task(owner_id: str, result: dict, workflow_version: int = 2) -> str:
    """绕过流水线直接种子任务：owner + result + workflow_version 均显式写入。"""
    tid = task_manager.create_task(owner_id=owner_id)
    task_manager.update_task(tid, result=dict(result), workflow_version=workflow_version)
    return tid


def _install_answer_spy(monkeypatch, answer: str = "基于当前段正文的回答") -> dict:
    """替换 chat_v1.answer_question：记录实参并返回固定答案。"""
    calls = []

    def fake(task_id: str, section: str, context: str, question: str, cfg=None):
        calls.append({"task_id": task_id, "section": section, "context": context, "question": question})
        return answer

    monkeypatch.setattr(chat_v1, "answer_question", fake)
    return calls


# ---------------------------------------------------------------------------
# 任务 A：POST /api/v1/images/batch-delete
# ---------------------------------------------------------------------------
def test_batch_delete_returns_deleted_ids(client):
    added = _generate_ids(client, count=3)
    ids = added[:2]
    resp = _delete(client, ids)
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"deleted_ids": ids}


def test_batch_delete_removed_from_gallery_after_refresh(client):
    added = _generate_ids(client, count=3)
    target, kept = added[:2], added[2]
    assert _delete(client, target).status_code == 200
    after = _gallery_ids(client)
    assert set(target).isdisjoint(after)
    assert kept in after


def test_batch_delete_idempotent_retry_same_receipt(client):
    ids = _generate_ids(client, count=2)
    first = _delete(client, ids)
    assert first.status_code == 200, first.text
    retry = _delete(client, ids)
    assert retry.status_code == 200, retry.text
    assert retry.json() == first.json() == {"deleted_ids": ids}
    assert _gallery_ids(client) == []


def test_batch_delete_dedups_ids(client):
    a, b = _generate_ids(client, count=2)
    resp = _delete(client, [a, a, b])
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"deleted_ids": [a, b]}


def test_batch_delete_foreign_image_rejects_whole_batch(visitor_client):
    own = _generate_ids(visitor_client, count=2)
    foreign = get_repository().add_image("main", "outdoor", "u://x", True, owner_id="someone-else")
    resp = _delete(visitor_client, own + [foreign["id"]])
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "NOT_FOUND"
    assert _gallery_ids(visitor_client) == own


def test_batch_delete_missing_id_rejects_whole_batch(visitor_client):
    own = _generate_ids(visitor_client, count=2)
    resp = _delete(visitor_client, own + [999999])
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "NOT_FOUND"
    assert _gallery_ids(visitor_client) == own


def test_batch_delete_empty_ids_rejected(client):
    _generate_ids(client, count=1)
    resp = _delete(client, [])
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"
    assert len(_gallery_ids(client)) == 1


def test_batch_delete_over_sixty_ids_rejected(client):
    resp = _delete(client, list(range(1, 62)))
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize(
    "bad_ids",
    [[0], [-1], [1.5], ["2"], [True], [None], [1, 0]],
    ids=["zero", "negative", "float", "string", "bool", "null", "mixed-valid-zero"],
)
def test_batch_delete_invalid_id_types_rejected(client, bad_ids):
    _generate_ids(client, count=1)
    resp = _delete(client, bad_ids)
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"
    assert len(_gallery_ids(client)) == 1


def test_batch_delete_source_image_removed_from_sources_and_content(client):
    source = get_repository().add_image(
        "source", "", "", False, owner_id="visitor", data=b"\x89PNG\r\n\x1a\nphoto"
    )
    resp = _delete(client, [source["id"]])
    assert resp.status_code == 200, resp.text
    sources = client.get("/api/v1/images/sources").json()["sources"]
    assert source["id"] not in [item["id"] for item in sources]
    content = client.get(f"/api/v1/images/sources/{source['id']}/content")
    assert content.status_code == 404


def test_batch_delete_cleans_local_generated_file(client, monkeypatch, tmp_path):
    monkeypatch.setattr(image_gen, "GEN_DIR", str(tmp_path))
    local = tmp_path / "m26-local-file.png"
    local.write_bytes(b"png-bytes")
    local_record = get_repository().add_image(
        "main", "outdoor", "/static/generated/m26-local-file.png", True, owner_id="visitor"
    )
    remote_record = get_repository().add_image(
        "main", "outdoor", "https://upstream.example.com/gen/x.png", True, owner_id="visitor"
    )
    resp = _delete(client, [local_record["id"], remote_record["id"]])
    assert resp.status_code == 200, resp.text
    assert not local.exists()


# ---------------------------------------------------------------------------
# 任务 B：POST /api/v1/tasks/{task_id}/chat 的 section=product
# ---------------------------------------------------------------------------
def test_chat_product_demo_answers_and_persists(client):
    tid = _seed_task("visitor", {"product": "差异化卖点：316 内胆 + 12 小时保温", "insight": "洞察正文"})
    resp = client.post(
        f"/api/v1/tasks/{tid}/chat",
        json={"section": "product", "question": "这款商品最有差异化的卖点是什么？"},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is True
    assert body["answer"]
    history = get_repository().get_chat_history(tid, "product")
    assert [item["role"] for item in history] == ["user", "assistant"]
    assert history[0]["content"] == "这款商品最有差异化的卖点是什么？"
    assert history[1]["content"] == body["answer"]


def test_chat_product_demo_does_not_require_text(client):
    # 演示模式行为与现有四段一致：不因缺正文拒绝，固定答案后落库
    tid = _seed_task("visitor", {"insight": "旧任务正文"}, workflow_version=1)
    resp = client.post(f"/api/v1/tasks/{tid}/chat", json={"section": "product", "question": "问"})
    assert resp.status_code == 200, resp.text
    assert resp.json()["demo"] is True


def test_chat_product_demo_cross_account_404(visitor_client):
    admin = _login_admin()
    tid = _seed_task(_current_user_id(admin), {"product": "管理员的产品正文"})
    resp = visitor_client.post(
        f"/api/v1/tasks/{tid}/chat", json={"section": "product", "question": "问"}
    )
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_chat_existing_sections_still_work_demo(client):
    tid = _seed_task("visitor", {"product": "正文", "insight": "i", "listing": "l"})
    for section in ("insight", "listing", "compliance", "quality"):
        resp = client.post(f"/api/v1/tasks/{tid}/chat", json={"section": section, "question": "问"})
        assert resp.status_code == 200, f"{section}: {resp.text}"
        assert resp.json()["demo"] is True


def test_chat_product_answers_from_product_text(env, monkeypatch):
    admin = _login_admin()
    tid = _seed_task(
        _current_user_id(admin),
        {"product": "产品分析正文：主打 316 不锈钢与长效保温", "insight": "不该混入的市场洞察"},
    )
    calls = _install_answer_spy(monkeypatch)
    resp = admin.post(
        f"/api/v1/tasks/{tid}/chat",
        json={"section": "product", "question": "最有差异化的卖点是什么？"},
        headers={"Origin": ORIGIN},
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body == {"answer": "基于当前段正文的回答", "demo": False}
    assert len(calls) == 1
    assert calls[0]["task_id"] == tid
    assert calls[0]["section"] == "product"
    assert calls[0]["question"] == "最有差异化的卖点是什么？"
    assert "产品分析正文" in calls[0]["context"]
    assert "不该混入的市场洞察" not in calls[0]["context"]


def test_chat_product_empty_text_rejected(env):
    admin = _login_admin()
    tid = _seed_task(_current_user_id(admin), {"product": "", "insight": "有洞察正文"})
    resp = admin.post(
        f"/api/v1/tasks/{tid}/chat",
        json={"section": "product", "question": "问"},
        headers={"Origin": ORIGIN},
    )
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_chat_product_old_task_missing_section_rejected(env):
    admin = _login_admin()
    tid = _seed_task(_current_user_id(admin), {"insight": "旧任务只有洞察"}, workflow_version=1)
    resp = admin.post(
        f"/api/v1/tasks/{tid}/chat",
        json={"section": "product", "question": "问"},
        headers={"Origin": ORIGIN},
    )
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"


def test_chat_product_cross_account_404(env):
    admin = _login_admin()
    tid = _seed_task(_current_user_id(admin), {"product": "管理员的产品正文"})
    user = _login_user("m26-chat-user", "pw123")
    resp = user.post(
        f"/api/v1/tasks/{tid}/chat",
        json={"section": "product", "question": "问"},
        headers={"Origin": ORIGIN},
    )
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_chat_existing_sections_still_answer_non_demo(env, monkeypatch):
    admin = _login_admin()
    tid = _seed_task(
        _current_user_id(admin),
        {"insight": "洞察正文", "listing": "文案正文", "quality": "质检正文"},
    )
    calls = _install_answer_spy(monkeypatch)
    for section in ("insight", "listing", "compliance", "quality"):
        resp = admin.post(
            f"/api/v1/tasks/{tid}/chat",
            json={"section": section, "question": "问"},
            headers={"Origin": ORIGIN},
        )
        assert resp.status_code == 200, f"{section}: {resp.text}"
        assert resp.json()["demo"] is False
    assert [call["section"] for call in calls] == ["insight", "listing", "compliance", "quality"]