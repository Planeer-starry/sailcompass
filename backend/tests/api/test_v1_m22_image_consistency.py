"""M22 生图主体一致性 API 级测试。

覆盖合同 C-API-SOURCE@1 / C-API-GENERATE@1：analyze 保存 source 与 demo/失败不保存、
sources 列表形状/倒序/limit 夹取/跨账号隔离/machine 不隔离、content 端点字节与
Content-Type 与 404 不泄露存在性、generate 四级参考优先级与校验链、count=3 首图参考、
两条降级路径与 note 精确文案、count==1 恒不降级、demo 分支形状不变。

mock 边界：只 patch 真实模块属性——images_v1.analyze_product_image（识图模型）、
image_gen.generate_scene_image（生图模型，捕获实参）；仓储、owner 解析、data URL
拼装与 extract_reference_bytes 全部走真实实现。仓储由全局 conftest 每用例换新内存实例。
非 demo 分支以 admin 身份触发（user / visitor 被 force_demo 一律强制演示）。
"""
import base64

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.agents import image_gen
from app.api.v1 import images_v1
from app.main import app
from app.storage.objects import storage_backend
from app.storage.repository import get_repository

ORIGIN = "http://testserver"

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"m22-photo-payload" * 4
JPEG_BYTES = b"\xff\xd8\xff" + b"m22-jpeg-payload" * 4
PNG_DATA_URL = "data:image/png;base64," + base64.b64encode(PNG_BYTES).decode("ascii")
JPEG_DATA_URL = "data:image/jpeg;base64," + base64.b64encode(JPEG_BYTES).decode("ascii")
# M33：生成结果落持久资产前会做魔数校验，第二张的字节也须是合法 PNG
SECOND_BYTES = b"\x89PNG\r\n\x1a\n" + b"m22-second-image" * 4
SECOND_DATA_URL = "data:image/png;base64," + base64.b64encode(SECOND_BYTES).decode("ascii")

DEGRADE_NOTE = "首图生成失败，后续图已降级为文生图，主体一致性不保证"


# ---------------------------------------------------------------------------
# 夹具与帮助函数
# ---------------------------------------------------------------------------
@pytest.fixture
def env(monkeypatch):
    """账号系统启用：admin 可进非 demo 分支（user / visitor 一律强制演示）。"""
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "secret")
    monkeypatch.setenv("SAILCOMPASS_ADMIN_USERNAME", "admin")
    monkeypatch.delenv("SECURITY_APP_KEY", raising=False)
    monkeypatch.delenv("SECURITY_RATE_LIMIT", raising=False)
    return monkeypatch


@pytest.fixture
def image_env(env):
    """生图三件套走 .env：admin 的 generate 进非 demo 分支。"""
    env.setenv("IMAGE_BASE_URL", "https://image.example.com")
    env.setenv("IMAGE_API_KEY", "k-image")
    env.setenv("IMAGE_MODEL", "seedream-pro")
    return env


@pytest.fixture
def vision_env(env):
    """文本 + 识图配置走 .env：admin 的 analyze 进非 demo 分支。"""
    env.setenv("API_BASE_URL", "https://api.example.com")
    env.setenv("API_KEY", "k-text")
    env.setenv("MODEL", "text-model")
    env.setenv("VISION_BASE_URL", "https://vision.example.com")
    env.setenv("VISION_API_KEY", "k-vision")
    env.setenv("VISION_MODEL", "vision-model")
    return env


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


def _add_source(owner_id: str, data: bytes = PNG_BYTES) -> dict:
    return get_repository().add_image(
        kind="source", scene="", url="", demo=False,
        storage="local", owner_id=owner_id, data=data,
    )


def _install_generate_spy(monkeypatch, results: list) -> list:
    """替换 image_gen.generate_scene_image：按序吐 results（末项复用），记录每次实参。"""
    calls = []
    queue = list(results)

    def fake(product, scene, description, kind, reference_image, cfg=None, market_style=""):
        calls.append({
            "product": product,
            "scene": scene,
            "description": description,
            "kind": kind,
            "reference_image": reference_image,
            "market_style": market_style,
        })
        if len(queue) > 1:
            return queue.pop(0)
        return queue[0]

    monkeypatch.setattr(image_gen, "generate_scene_image", fake)
    return calls


def _generate(client: TestClient, **overrides):
    body = {"product": "不锈钢保温杯", "scene": "home", "image_kind": "scene", "count": 1}
    body.update(overrides)
    return client.post("/api/v1/images/generate", json=body, headers={"Origin": ORIGIN})


def _sources(client: TestClient, query: str = "") -> list:
    resp = client.get(f"/api/v1/images/sources{query}")
    assert resp.status_code == 200, resp.text
    return resp.json()["sources"]


# ---------------------------------------------------------------------------
# analyze：保存 source / demo 不保存 / 识别失败不保存（C-API-SOURCE@1）
# ---------------------------------------------------------------------------
def test_analyze_saves_source_and_returns_asset_id(vision_env, monkeypatch) -> None:
    def fake_analyze(image_bytes, content_type, cfg=None):
        assert image_bytes == PNG_BYTES
        assert content_type == "image/png"
        return {"product": "不锈钢保温杯", "category": "厨房"}

    monkeypatch.setattr(images_v1, "analyze_product_image", fake_analyze)
    with _login_admin() as admin:
        admin_id = _current_user_id(admin)
        resp = admin.post(
            "/api/v1/images/analyze",
            files={"file": ("photo.png", PNG_BYTES, "image/png")},
            headers={"Origin": ORIGIN},
        )

    body = resp.json()
    assert resp.status_code == 200, resp.text
    source_id = body.get("source_asset_id")
    assert isinstance(source_id, int)
    sources = get_repository().list_source_images()
    assert [it["id"] for it in sources] == [source_id]
    asset = get_repository().get_image(source_id)
    assert asset["kind"] == "source"
    assert asset["data"] == PNG_BYTES
    assert asset["owner_id"] == admin_id
    assert asset["storage"] == storage_backend()


def test_analyze_demo_does_not_save_source(env) -> None:
    with _login_admin() as admin:
        resp = admin.post(
            "/api/v1/images/analyze",
            files={"file": ("photo.png", PNG_BYTES, "image/png")},
            headers={"Origin": ORIGIN},
        )

    body = resp.json()
    assert resp.status_code == 200, resp.text
    assert body["demo"] is True
    assert "source_asset_id" not in body
    assert get_repository().list_source_images() == []


def test_analyze_failure_does_not_save_source(vision_env, monkeypatch) -> None:
    def broken_analyze(image_bytes, content_type, cfg=None):
        raise RuntimeError("视觉模型不可用")

    monkeypatch.setattr(images_v1, "analyze_product_image", broken_analyze)
    with _login_admin() as admin:
        resp = admin.post(
            "/api/v1/images/analyze",
            files={"file": ("photo.png", PNG_BYTES, "image/png")},
            headers={"Origin": ORIGIN},
        )

    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"
    assert get_repository().list_source_images() == []


# ---------------------------------------------------------------------------
# GET /sources：形状 / 倒序 / limit 夹取 / 跨账号隔离 / machine 不隔离
# ---------------------------------------------------------------------------
def test_sources_list_shape_and_newest_first(env) -> None:
    with _login_admin() as admin:
        admin_id = _current_user_id(admin)
        created = [_add_source(admin_id)["id"] for _ in range(3)]
        listed = _sources(admin)

    assert [it["id"] for it in listed] == list(reversed(created))
    for item in listed:
        assert set(item) == {"id", "url", "created_at"}
        assert item["url"] == f"/api/v1/images/sources/{item['id']}/content"
        assert isinstance(item["created_at"], float)


def test_sources_limit_clamped_in_route(env) -> None:
    with _login_admin() as admin:
        admin_id = _current_user_id(admin)
        for _ in range(5):
            _add_source(admin_id)

        assert len(_sources(admin, "?limit=0")) == 1
        assert len(_sources(admin, "?limit=2")) == 2
        assert len(_sources(admin, "?limit=999")) == 5
        assert len(_sources(admin)) == 5


def test_sources_isolated_between_accounts(env) -> None:
    with _login_admin() as admin:
        admin_id = _current_user_id(admin)
        admin_ids = {_add_source(admin_id)["id"] for _ in range(2)}
    with _login_user("alice", "pw123") as alice:
        alice_id = _current_user_id(alice)
        alice_ids = {_add_source(alice_id)["id"]}
        assert {it["id"] for it in _sources(alice)} == alice_ids
    with _client() as visitor:
        visitor_ids = {_add_source("visitor")["id"]}
        assert {it["id"] for it in _sources(visitor)} == visitor_ids
    with _login_admin() as admin_again:
        assert {it["id"] for it in _sources(admin_again)} == admin_ids


# ---------------------------------------------------------------------------
# GET /sources/{id}/content：字节 / Content-Type / 404 不泄露存在性 / machine
# ---------------------------------------------------------------------------
def test_sources_content_returns_bytes_and_content_type(env) -> None:
    with _login_admin() as admin:
        admin_id = _current_user_id(admin)
        png_id = _add_source(admin_id, PNG_BYTES)["id"]
        jpeg_id = _add_source(admin_id, JPEG_BYTES)["id"]

        png = admin.get(f"/api/v1/images/sources/{png_id}/content")
        jpeg = admin.get(f"/api/v1/images/sources/{jpeg_id}/content")

    assert png.status_code == 200
    assert png.content == PNG_BYTES
    assert png.headers["content-type"].startswith("image/png")
    assert jpeg.status_code == 200
    assert jpeg.content == JPEG_BYTES
    assert jpeg.headers["content-type"].startswith("image/jpeg")


def test_sources_content_empty_data_returns_200_empty_body(env) -> None:
    with _login_admin() as admin:
        admin_id = _current_user_id(admin)
        empty_id = _add_source(admin_id, data=b"")["id"]
        resp = admin.get(f"/api/v1/images/sources/{empty_id}/content")

    assert resp.status_code == 200
    assert resp.content == b""
    assert resp.headers["content-type"].startswith("image/png")


def test_sources_content_missing_or_wrong_kind_404(env) -> None:
    with _login_admin() as admin:
        main_id = get_repository().add_image(
            kind="main", scene="outdoor", url="demo://m.png", demo=False,
            storage="local", owner_id=_current_user_id(admin),
        )["id"]

        missing = admin.get("/api/v1/images/sources/999999/content")
        wrong_kind = admin.get(f"/api/v1/images/sources/{main_id}/content")

    for resp in (missing, wrong_kind):
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_sources_content_cross_account_404(env) -> None:
    with _login_admin() as admin:
        admin_id = _current_user_id(admin)
        admin_source = _add_source(admin_id)["id"]
    with _login_user("alice", "pw123") as alice:
        alice_id = _current_user_id(alice)
        alice_source = _add_source(alice_id)["id"]
        hidden = alice.get(f"/api/v1/images/sources/{admin_source}/content")
    with _login_admin() as admin:
        foreign = admin.get(f"/api/v1/images/sources/{alice_source}/content")
    with _client() as visitor:
        visitor_blocked = visitor.get(f"/api/v1/images/sources/{admin_source}/content")

    for resp in (hidden, foreign, visitor_blocked):
        assert resp.status_code == 404
        assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_sources_content_machine_key_no_isolation(env) -> None:
    env.setenv("SECURITY_APP_KEY", "machine-key")
    # App-Key 启用后登录请求也须带 key：这里不登录，直接建号并按 owner 造 source，
    # 以 machine 身份（owner_scope=None）验证列表与 content 均不隔离
    alice = auth.create_user("alice", "pw123", role="user")
    alice_source = _add_source(alice["id"])["id"]

    machine_headers = {"X-App-Key": "machine-key"}
    with _client() as machine:
        content = machine.get(
            f"/api/v1/images/sources/{alice_source}/content", headers=machine_headers
        )
        listed = machine.get("/api/v1/images/sources", headers=machine_headers).json()["sources"]

    assert content.status_code == 200
    assert content.content == PNG_BYTES
    assert [it["id"] for it in listed] == [alice_source]


# ---------------------------------------------------------------------------
# generate：四级参考优先级（C-API-GENERATE@1）
# ---------------------------------------------------------------------------
def test_generate_reference_image_has_top_priority(image_env, monkeypatch) -> None:
    with _login_admin() as admin:
        admin_id = _current_user_id(admin)
        source_id = _add_source(admin_id)["id"]
        calls = _install_generate_spy(
            monkeypatch, [{"image_b64": PNG_DATA_URL}]
        )
        resp = _generate(
            admin, reference_image=JPEG_DATA_URL, source_asset_id=str(source_id)
        )

    body = resp.json()
    assert resp.status_code == 200, resp.text
    assert len(calls) == 1
    assert calls[0]["reference_image"] == JPEG_DATA_URL
    assert body["consistency_degraded"] is False
    assert "note" not in body


def test_generate_source_asset_id_used(image_env, monkeypatch) -> None:
    with _login_admin() as admin:
        admin_id = _current_user_id(admin)
        source_id = _add_source(admin_id)["id"]
        calls = _install_generate_spy(
            monkeypatch, [{"image_b64": SECOND_DATA_URL}]
        )
        resp = _generate(admin, source_asset_id=str(source_id))

    body = resp.json()
    assert resp.status_code == 200, resp.text
    assert len(calls) == 1
    assert calls[0]["reference_image"] == PNG_DATA_URL
    assert body["consistency_degraded"] is False
    assert "note" not in body
    assert len(get_repository().list_images()) == 1


def test_generate_source_asset_id_invalid_returns_400(image_env, monkeypatch) -> None:
    with _login_admin() as admin:
        calls = _install_generate_spy(monkeypatch, [{"image_b64": PNG_DATA_URL}])
        resp = _generate(admin, source_asset_id="abc")

    assert resp.status_code == 400
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == "source_asset_id 非法"
    assert calls == []


def test_generate_source_asset_id_not_found_404(image_env, monkeypatch) -> None:
    with _login_admin() as admin:
        admin_id = _current_user_id(admin)
        main_id = get_repository().add_image(
            kind="main", scene="outdoor", url="demo://m.png", demo=False,
            storage="local", owner_id=admin_id,
        )["id"]
        calls = _install_generate_spy(monkeypatch, [{"image_b64": PNG_DATA_URL}])

        missing = _generate(admin, source_asset_id="999999")
        wrong_kind = _generate(admin, source_asset_id=str(main_id))
    with _login_user("alice", "pw123") as alice:
        alice_id = _current_user_id(alice)
        foreign_id = _add_source(alice_id)["id"]
    with _login_admin() as admin:
        foreign = _generate(admin, source_asset_id=str(foreign_id))

    for resp in (missing, wrong_kind, foreign):
        assert resp.status_code == 404
        error = resp.json()["error"]
        assert error["code"] == "NOT_FOUND"
        assert error["message"] == "拍照原图不存在"
    assert calls == []


def test_generate_source_asset_id_empty_data_400(image_env, monkeypatch) -> None:
    with _login_admin() as admin:
        admin_id = _current_user_id(admin)
        empty_id = _add_source(admin_id, data=b"")["id"]
        calls = _install_generate_spy(monkeypatch, [{"image_b64": PNG_DATA_URL}])
        resp = _generate(admin, source_asset_id=str(empty_id))

    assert resp.status_code == 400
    error = resp.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert error["message"] == "拍照原图数据缺失"
    assert calls == []


def test_generate_auto_source_uses_latest_own_source(image_env, monkeypatch) -> None:
    with _login_user("alice", "pw123") as alice:
        alice_id = _current_user_id(alice)
        _add_source(alice_id, JPEG_BYTES)
    with _login_admin() as admin:
        calls = _install_generate_spy(
            monkeypatch, [{"image_b64": SECOND_DATA_URL}, {"image_b64": SECOND_DATA_URL}]
        )
        # admin 名下暂无 source：auto_source 未命中，count=1 落纯文生图
        miss = _generate(admin, auto_source=True)
        admin_id = _current_user_id(admin)
        _add_source(admin_id, JPEG_BYTES)
        latest_id = _add_source(admin_id, PNG_BYTES)["id"]
        hit = _generate(admin, auto_source=True)

    miss_body = miss.json()
    assert miss.status_code == 200, miss.text
    assert calls[0]["reference_image"] == ""
    assert miss_body["consistency_degraded"] is False

    hit_body = hit.json()
    assert hit.status_code == 200, hit.text
    assert calls[1]["reference_image"] == PNG_DATA_URL
    assert hit_body["consistency_degraded"] is False
    assert get_repository().get_image(latest_id)["id"] == latest_id


# ---------------------------------------------------------------------------
# generate：首图参考与降级标注
# ---------------------------------------------------------------------------
def test_generate_first_image_used_as_reference_for_count3(image_env, monkeypatch) -> None:
    with _login_admin() as admin:
        calls = _install_generate_spy(
            monkeypatch,
            [{"image_b64": PNG_DATA_URL}, {"image_b64": SECOND_DATA_URL}],
        )
        resp = _generate(admin, count=3)

    body = resp.json()
    assert resp.status_code == 200, resp.text
    assert len(calls) == 3
    assert calls[0]["reference_image"] == ""
    assert calls[1]["reference_image"] == PNG_DATA_URL
    assert calls[2]["reference_image"] == PNG_DATA_URL
    assert body["consistency_degraded"] is False
    assert "note" not in body
    assert len(body["images"]) == 3
    assert len(get_repository().list_images()) == 3


def test_generate_first_image_error_degrades_with_note(image_env, monkeypatch) -> None:
    # M33：error dict 不写入历史与响应；首图失败仍降级标注，后续图纯文生图照常返回
    with _login_admin() as admin:
        calls = _install_generate_spy(monkeypatch, [{"error": "生图失败：boom"}, {"image_b64": SECOND_DATA_URL}])
        resp = _generate(admin, count=3)

    body = resp.json()
    assert resp.status_code == 200, resp.text
    assert len(calls) == 3
    assert all(call["reference_image"] == "" for call in calls)
    assert body["consistency_degraded"] is True
    assert body["note"] == DEGRADE_NOTE
    assert len(body["images"]) == 2
    assert len(get_repository().list_images()) == 2


def test_generate_extract_failure_degrades_with_note(image_env, monkeypatch) -> None:
    # 首图"成功"但结果不含 image_b64 / image_path / image_url 任一形态 → 提取收敛 None；
    # M33：该图不写入历史与响应，后续两张正常落持久资产
    with _login_admin() as admin:
        calls = _install_generate_spy(
            monkeypatch,
            [{"url": "https://image.example.com/first.png"}, {"image_b64": SECOND_DATA_URL}],
        )
        resp = _generate(admin, count=3)

    body = resp.json()
    assert resp.status_code == 200, resp.text
    assert len(calls) == 3
    assert all(call["reference_image"] == "" for call in calls)
    assert body["consistency_degraded"] is True
    assert body["note"] == DEGRADE_NOTE
    assert len(body["images"]) == 2
    for item in body["images"]:
        assert set(item) == {"id", "url"}
        assert item["url"] == f"/api/v1/images/{item['id']}/content/original.png"


def test_generate_single_count_no_degrade(image_env, monkeypatch) -> None:
    with _login_admin() as admin:
        calls = _install_generate_spy(
            monkeypatch, [{"image_b64": SECOND_DATA_URL}]
        )
        resp = _generate(admin, count=1)

    body = resp.json()
    assert resp.status_code == 200, resp.text
    assert len(calls) == 1
    assert calls[0]["reference_image"] == ""
    assert body["consistency_degraded"] is False
    assert "note" not in body


# ---------------------------------------------------------------------------
# generate：demo 分支形状不变
# ---------------------------------------------------------------------------
def test_generate_demo_shape_unchanged(client) -> None:
    resp = _generate(client, count=2)

    body = resp.json()
    assert resp.status_code == 200, resp.text
    assert set(body) == {"images", "demo"}
    assert body["demo"] is True
    assert len(body["images"]) == 2
    assert "consistency_degraded" not in body
    assert "note" not in body