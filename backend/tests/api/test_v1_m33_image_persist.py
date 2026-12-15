"""M33 图片持久资产 API 验收测试。

覆盖合同：generate 每张成功图片先保存私有资产再返回同源 url（{"id","url"} 条目）、
失败图片不写入历史、部分成功、全部失败 IMAGE_GENERATE_FAILED、文件写入但记录
提交失败清理独占文件；GET /api/v1/images/{asset_id}/content/{filename} 的字节 /
Content-Type / Content-Disposition / 缓存头 / 404 / 401 / 503；跨账号与访客隔离、
删除后旧 URL 404 + 物理回收；图集旧记录三类惰性迁移（本地文件 / 库内 Base64 /
供应商链接不可恢复）；JPG / PNG 扩展名与字节类型匹配；sqlite 持久化模拟服务重启。

mock 边界：非 demo 生图只 patch image_gen.generate_scene_image 与
image_gen.safe_download_image（捕获/控制字节来源）；仓储、归属、存储读写全部走
真实实现。仓储由全局 conftest 每用例换新内存实例；ASSET_STORAGE_DIR 已由
conftest autouse 指向用例临时目录，测试不污染 backend/data/assets。
"""
from __future__ import annotations

import base64
import os
import time

import pytest
from fastapi.testclient import TestClient

from app import auth
from app.agents import image_gen
from app.api.v1 import images_v1
from app.main import app
from app.storage import objects
from app.storage.db import build_engine, init_db
from app.storage.repository import SqlRepository, get_repository, reset_repository, set_repository

ORIGIN = "http://testserver"

PNG_BYTES = b"\x89PNG\r\n\x1a\n" + b"m33-png-payload" * 8
JPEG_BYTES = b"\xff\xd8\xff" + b"m33-jpeg-payload" * 8


def _data_url(data: bytes, mime: str = "image/png") -> str:
    return f"data:{mime};base64," + base64.b64encode(data).decode("ascii")


def _asset_dir() -> str:
    """conftest autouse 已把 ASSET_STORAGE_DIR 指向用例临时目录。"""
    return os.environ["ASSET_STORAGE_DIR"]


def _asset_files() -> list:
    root = objects.asset_root() / "assets"
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if p.is_file())


def _asset_key_paths(keys: list) -> list:
    return [str(objects.asset_root() / key) for key in keys]


def _object_keys() -> list:
    """当前仓储全部图集记录的存储键（内存 / SQL 双仓储通用）。"""
    repo = get_repository()
    if hasattr(repo, "_images"):
        return [img["object_key"] for img in repo._images if img.get("object_key")]
    return [
        row["object_key"]
        for row in repo.list_images(60, owner_id=None)
        if row.get("object_key")
    ]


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
    """生图三件套走 env：admin 的 generate 进非 demo 分支。"""
    env.setenv("IMAGE_BASE_URL", "https://image.example.com")
    env.setenv("IMAGE_API_KEY", "k-image")
    env.setenv("IMAGE_MODEL", "seedream-pro")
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


def _generate(client: TestClient, count: int = 1, **overrides):
    body = {"product": "316 不锈钢保温杯", "scene": "outdoor", "image_kind": "main", "count": count}
    body.update(overrides)
    # 带会话 Cookie 的 POST 必须带 Origin（OriginGuard）；demo 客户端带 Origin 同样放行
    return client.post("/api/v1/images/generate", json=body, headers={"Origin": ORIGIN})


def _gallery(client: TestClient) -> list:
    return client.get("/api/v1/images").json()["images"]


def _install_generate_spy(monkeypatch, results: list) -> list:
    """替换 image_gen.generate_scene_image：按序吐 results（末项复用），记录每次实参。"""
    calls = []
    queue = list(results)

    def fake(product, scene, description, kind, reference_image, cfg=None, market_style=""):
        calls.append({"kind": kind, "reference_image": reference_image, "market_style": market_style})
        if len(queue) > 1:
            return queue.pop(0)
        return queue[0]

    monkeypatch.setattr(image_gen, "generate_scene_image", fake)
    return calls


def _install_downloader(monkeypatch, payload: bytes) -> list:
    """替换 image_gen.safe_download_image：返回固定字节并记录 URL。"""
    urls = []

    def fake(url, allowlist=None, max_bytes=0, timeout=0):
        urls.append(url)
        return payload

    monkeypatch.setattr(image_gen, "safe_download_image", fake)
    return urls


def _assert_content(resp, expected: bytes, media_type: str) -> None:
    """内容端点 200 响应统一断言：字节 / Content-Type / inline / 缓存头。"""
    assert resp.status_code == 200, resp.text
    assert resp.content == expected
    assert resp.headers["content-type"] == media_type
    assert resp.headers["content-disposition"] == "inline"
    assert resp.headers["cache-control"] == "private, no-store"
    assert resp.headers["x-content-type-options"] == "nosniff"


# ---------------------------------------------------------------------------
# A1：演示模式同一保存流程
# ---------------------------------------------------------------------------
def test_demo_generate_returns_content_urls(client):
    resp = _generate(client, count=2)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["demo"] is True
    assert len(body["images"]) == 2
    for item in body["images"]:
        assert set(item) == {"id", "url"}
        assert item["id"] > 0
        assert item["url"] == f"/api/v1/images/{item['id']}/content/original.png"
    listed = _gallery(client)
    assert [it["url"] for it in listed] == [it["url"] for it in reversed(body["images"])]


def test_demo_assets_saved_to_private_dir_not_static(client):
    gen_dir = image_gen.GEN_DIR
    before = set(os.listdir(gen_dir)) if os.path.isdir(gen_dir) else set()
    resp = _generate(client, count=2)
    assert resp.status_code == 200, resp.text
    after = set(os.listdir(gen_dir)) if os.path.isdir(gen_dir) else set()
    assert before == after  # 公开静态目录不新增任何演示资产
    assert len(_asset_files()) == 2
    assert all(name.endswith(".png") for name in _asset_files())


def test_content_serves_original_bytes_with_headers(client):
    item = _generate(client, count=1).json()["images"][0]
    resp = client.get(item["url"])
    _assert_content(resp, resp.content, "image/png")  # 字节为演示合成 PNG，形状断言即可
    assert len(resp.content) > 0
    assert resp.content[:8] == b"\x89PNG\r\n\x1a\n"


def test_demo_url_readable_after_gallery_refresh(client):
    body = _generate(client, count=1).json()
    url = body["images"][0]["url"]
    # 模拟刷新：重新拉图集并再次访问内容
    listed = _gallery(client)
    assert listed[0]["url"] == url
    again = client.get(url)
    assert again.status_code == 200
    assert again.content[:8] == b"\x89PNG\r\n\x1a\n"


# ---------------------------------------------------------------------------
# A2：真实模式三形态字节来源（Base64 / 供应商 URL 下载 / 落盘中转文件）
# ---------------------------------------------------------------------------
def test_real_b64_result_persisted_and_served(image_env, monkeypatch):
    admin = _login_admin()
    _install_generate_spy(monkeypatch, [{"image_b64": _data_url(PNG_BYTES)}])
    resp = _generate(admin)

    body = resp.json()
    assert resp.status_code == 200, resp.text
    assert body["consistency_degraded"] is False
    assert "note" not in body
    assert len(body["images"]) == 1
    item = body["images"][0]
    assert item["url"] == f"/api/v1/images/{item['id']}/content/original.png"
    _assert_content(admin.get(item["url"]), PNG_BYTES, "image/png")
    assert _gallery(admin)[0]["url"] == item["url"]
    assert len(_asset_files()) == 1


def test_real_url_result_downloaded_and_persisted(image_env, monkeypatch):
    admin = _login_admin()
    _install_generate_spy(monkeypatch, [{"image_url": "https://upstream.example.com/gen/a.png"}])
    urls = _install_downloader(monkeypatch, JPEG_BYTES)
    resp = _generate(admin)

    body = resp.json()
    assert resp.status_code == 200, resp.text
    assert urls == ["https://upstream.example.com/gen/a.png"]
    item = body["images"][0]
    assert item["url"].endswith("/content/original.jpg")
    _assert_content(admin.get(item["url"]), JPEG_BYTES, "image/jpeg")


def test_real_path_result_persisted_and_static_file_removed(image_env, monkeypatch, tmp_path):
    monkeypatch.setattr(image_gen, "GEN_DIR", str(tmp_path))
    staged = tmp_path / "m33-staged.png"
    staged.write_bytes(PNG_BYTES)
    admin = _login_admin()
    _install_generate_spy(monkeypatch, [{"image_path": "/static/generated/m33-staged.png"}])
    resp = _generate(admin)

    body = resp.json()
    assert resp.status_code == 200, resp.text
    item = body["images"][0]
    assert item["url"].endswith("/content/original.png")
    _assert_content(admin.get(item["url"]), PNG_BYTES, "image/png")
    assert not staged.exists()  # 公开静态中转文件已删除，不留未鉴权副本


def test_jpg_extension_matches_bytes(image_env, monkeypatch):
    admin = _login_admin()
    _install_generate_spy(monkeypatch, [{"image_b64": _data_url(JPEG_BYTES, "image/jpeg")}])
    item = _generate(admin).json()["images"][0]
    assert item["url"].endswith("original.jpg")
    _assert_content(admin.get(item["url"]), JPEG_BYTES, "image/jpeg")


def test_png_extension_matches_bytes(image_env, monkeypatch):
    admin = _login_admin()
    _install_generate_spy(monkeypatch, [{"image_b64": _data_url(PNG_BYTES)}])
    item = _generate(admin).json()["images"][0]
    assert item["url"].endswith("original.png")
    _assert_content(admin.get(item["url"]), PNG_BYTES, "image/png")


def test_multi_generate_preserves_order(image_env, monkeypatch):
    admin = _login_admin()
    _install_generate_spy(
        monkeypatch,
        [
            {"image_b64": _data_url(PNG_BYTES)},
            {"image_b64": _data_url(JPEG_BYTES, "image/jpeg")},
            {"image_b64": _data_url(PNG_BYTES.replace(b"m33-png", b"m33-3rd"))},
        ],
    )
    body = _generate(admin, count=3).json()
    assert len(body["images"]) == 3
    ids = [item["id"] for item in body["images"]]
    assert ids == sorted(ids)  # 保持生成顺序（id 递增）
    first = admin.get(body["images"][0]["url"])
    second = admin.get(body["images"][1]["url"])
    assert first.content == PNG_BYTES
    assert second.content == JPEG_BYTES
    assert body["images"][0]["url"].endswith("original.png")
    assert body["images"][1]["url"].endswith("original.jpg")


# ---------------------------------------------------------------------------
# A3：部分成功 / 全部失败 / 失败不写历史 / 提交失败清理文件
# ---------------------------------------------------------------------------
def test_partial_success_three_requested_two_saved(image_env, monkeypatch):
    admin = _login_admin()
    _install_generate_spy(
        monkeypatch,
        [{"error": "生图失败：boom"}, {"image_b64": _data_url(PNG_BYTES)}, {"image_b64": _data_url(JPEG_BYTES, "image/jpeg")}],
    )
    resp = _generate(admin, count=3)
    body = resp.json()
    assert resp.status_code == 200, resp.text
    assert len(body["images"]) == 2
    assert len(_gallery(admin)) == 2  # 失败图片不写入历史图集


def test_all_failed_returns_image_generate_failed_and_no_records(image_env, monkeypatch):
    admin = _login_admin()
    _install_generate_spy(monkeypatch, [{"error": "生图失败：boom"}])
    resp = _generate(admin, count=2)
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "IMAGE_GENERATE_FAILED"
    assert _gallery(admin) == []


def test_invalid_magic_bytes_rejected_not_persisted(image_env, monkeypatch):
    admin = _login_admin()
    bogus = b"m33-not-an-image"  # 非法魔数：data URL 形态也要过格式校验
    _install_generate_spy(monkeypatch, [{"image_b64": _data_url(bogus)}])
    resp = _generate(admin)
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "IMAGE_GENERATE_FAILED"
    assert _gallery(admin) == []
    assert _asset_files() == []


def test_oversized_b64_rejected(image_env, monkeypatch):
    admin = _login_admin()
    monkeypatch.setattr(images_v1, "MAX_IMAGE_BYTES", 16)  # 用例内收紧上限，避免真造 20MB
    _install_generate_spy(monkeypatch, [{"image_b64": _data_url(PNG_BYTES)}])
    resp = _generate(admin)
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "IMAGE_GENERATE_FAILED"
    assert _asset_files() == []


def test_db_commit_failure_cleans_asset_file(image_env, monkeypatch):
    admin = _login_admin()
    _install_generate_spy(monkeypatch, [{"image_b64": _data_url(PNG_BYTES)}])
    real_add = get_repository().add_image

    def broken_add(*args, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr(get_repository(), "add_image", broken_add)
    resp = _generate(admin)
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "IMAGE_GENERATE_FAILED"
    assert _asset_files() == []  # 文件已写入但记录提交失败 → 清理该次独占文件
    monkeypatch.setattr(get_repository(), "add_image", real_add)


def test_demo_commit_failure_also_cleans(client, monkeypatch):
    def broken_add(*args, **kwargs):
        raise RuntimeError("db down")

    monkeypatch.setattr(get_repository(), "add_image", broken_add)
    resp = _generate(client, count=2)
    assert resp.status_code == 400, resp.text
    assert resp.json()["error"]["code"] == "IMAGE_GENERATE_FAILED"
    assert _asset_files() == []


# ---------------------------------------------------------------------------
# B：sqlite 持久化模拟服务重启
# ---------------------------------------------------------------------------
def test_assets_readable_after_service_restart_sql(env, image_env, monkeypatch, tmp_path):
    """同一 sqlite 文件 + 同一资产目录：释放 engine 后全新 repository 重读，内容仍可访问。"""
    db_path = tmp_path / "m33-restart.db"
    engine = build_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine)
    set_repository(SqlRepository(engine=engine))
    try:
        admin = _login_admin()
        _install_generate_spy(monkeypatch, [{"image_b64": _data_url(PNG_BYTES)}])
        item = _generate(admin).json()["images"][0]
        url = item["url"]
        keys = _object_keys()
        assert len(keys) == 1
        engine.dispose()
    finally:
        reset_repository()

    # 模拟重启：全新引擎与仓储重新打开同一文件
    engine2 = build_engine(f"sqlite:///{db_path.as_posix()}")
    init_db(engine2)
    set_repository(SqlRepository(engine=engine2))
    try:
        admin2 = _login_admin()
        listed = _gallery(admin2)
        assert [it["url"] for it in listed] == [url]
        _assert_content(admin2.get(url), PNG_BYTES, "image/png")
    finally:
        engine2.dispose()
        reset_repository()


# ---------------------------------------------------------------------------
# C：归属与删除
# ---------------------------------------------------------------------------
def test_content_cross_account_404(image_env, monkeypatch):
    with _login_admin() as admin:
        _install_generate_spy(monkeypatch, [{"image_b64": _data_url(PNG_BYTES)}])
        foreign_url = _generate(admin).json()["images"][0]["url"]
    alice = _login_user("m33-alice", "pw123")
    blocked = alice.get(foreign_url)
    assert blocked.status_code == 404
    assert blocked.json()["error"]["code"] == "NOT_FOUND"


def test_content_visitor_cannot_read_login_user_image(image_env, monkeypatch):
    with _login_admin() as admin:
        _install_generate_spy(monkeypatch, [{"image_b64": _data_url(PNG_BYTES)}])
        foreign_url = _generate(admin).json()["images"][0]["url"]
    with _client() as visitor:
        blocked = visitor.get(foreign_url)
    assert blocked.status_code == 404
    assert blocked.json()["error"]["code"] == "NOT_FOUND"


def test_content_machine_key_reads_without_isolation(env, image_env, monkeypatch):
    env.setenv("SECURITY_APP_KEY", "machine-key")
    alice = auth.create_user("m33-machine-user", "pw123", role="user")
    record = get_repository().add_image(
        "main", "outdoor", "", False, storage="local", owner_id=alice["id"],
        format="png", object_key=_stage_asset(PNG_BYTES, "png"),
    )
    machine_headers = {"X-App-Key": "machine-key"}
    with _client() as machine:
        resp = machine.get(
            f"/api/v1/images/{record['id']}/content/original.png", headers=machine_headers
        )
    _assert_content(resp, PNG_BYTES, "image/png")


def _stage_asset(data: bytes, ext: str) -> str:
    """测试辅助：直接落一份私有资产并返回存储键。"""
    key, _backend = objects.save_asset(data, ext)
    return key


def test_content_missing_or_nonpositive_id_404(client):
    for asset_id in (0, -1, 999999):
        resp = client.get(f"/api/v1/images/{asset_id}/content/original.png")
        assert resp.status_code == 404, f"asset_id={asset_id}: {resp.text}"
        assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_content_wrong_filename_404(client):
    item = _generate(client, count=1).json()["images"][0]
    asset_id = item["id"]
    for filename in ("original.jpg", "other.png", "original", "original.png.txt"):
        resp = client.get(f"/api/v1/images/{asset_id}/content/{filename}")
        assert resp.status_code == 404, f"filename={filename}: {resp.text}"
        assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_delete_then_content_404_and_gallery_excluded(client):
    item = _generate(client, count=1).json()["images"][0]
    url = item["url"]
    resp = client.post("/api/v1/images/batch-delete", json={"ids": [item["id"]]})
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"deleted_ids": [item["id"]]}
    assert _gallery(client) == []
    gone = client.get(url)
    assert gone.status_code == 404
    assert gone.json()["error"]["code"] == "NOT_FOUND"


def test_delete_purges_asset_file(client):
    item = _generate(client, count=1).json()["images"][0]
    keys = _object_keys()
    assert len(keys) == 1
    paths = _asset_key_paths(keys)
    assert all(os.path.isfile(path) for path in paths)
    resp = client.post("/api/v1/images/batch-delete", json={"ids": [item["id"]]})
    assert resp.status_code == 200, resp.text
    assert not any(os.path.isfile(path) for path in paths)  # 提交后物理回收


# ---------------------------------------------------------------------------
# D：图集旧记录三类惰性迁移
# ---------------------------------------------------------------------------
def test_legacy_local_file_migrated_to_content_url(client, monkeypatch, tmp_path):
    monkeypatch.setattr(image_gen, "GEN_DIR", str(tmp_path))
    legacy = tmp_path / "m33-legacy.png"
    legacy.write_bytes(PNG_BYTES)
    record = get_repository().add_image(
        "main", "outdoor", "/static/generated/m33-legacy.png", True, owner_id="visitor"
    )
    listed = _gallery(client)
    assert listed[0]["url"] == f"/api/v1/images/{record['id']}/content/original.png"
    _assert_content(client.get(listed[0]["url"]), PNG_BYTES, "image/png")
    # 迁移已回填记录：再次列表不再重复落盘
    count_before = len(_asset_files())
    assert _gallery(client)[0]["url"] == listed[0]["url"]
    assert len(_asset_files()) == count_before


def test_legacy_local_file_missing_returns_empty_url(client, tmp_path):
    get_repository().add_image(
        "main", "outdoor", "/static/generated/m33-gone.png", True, owner_id="visitor"
    )
    listed = _gallery(client)
    assert listed[0]["url"] == ""  # 前端显示「图片暂不可用」


def test_legacy_data_url_migrated(client):
    record = get_repository().add_image(
        "main", "outdoor", _data_url(PNG_BYTES), False, owner_id="visitor"
    )
    listed = _gallery(client)
    assert listed[0]["url"] == f"/api/v1/images/{record['id']}/content/original.png"
    _assert_content(client.get(listed[0]["url"]), PNG_BYTES, "image/png")


def test_legacy_data_url_invalid_returns_empty_url(client):
    get_repository().add_image(
        "main", "outdoor", "data:image/png;base64,!!not-base64!!", False, owner_id="visitor"
    )
    assert _gallery(client)[0]["url"] == ""


def test_legacy_remote_url_returns_empty_url_without_download(client, monkeypatch):
    # 列表请求不发起任何下载；供应商旧链接未迁移前 url 返回空串
    def forbidden_download(*args, **kwargs):
        raise AssertionError("图集列表不得发起远程下载")

    monkeypatch.setattr(image_gen, "safe_download_image", forbidden_download)
    get_repository().add_image(
        "main", "outdoor", "https://upstream.example.com/old/x.png", False, owner_id="visitor"
    )
    assert _gallery(client)[0]["url"] == ""


def test_legacy_unmigrated_content_endpoint_404(client):
    record = get_repository().add_image(
        "main", "outdoor", "https://upstream.example.com/old/x.png", False, owner_id="visitor"
    )
    resp = client.get(f"/api/v1/images/{record['id']}/content/original.png")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "NOT_FOUND"


# ---------------------------------------------------------------------------
# E：存储异常与失效会话
# ---------------------------------------------------------------------------
def test_content_storage_unavailable_503(client, monkeypatch):
    item = _generate(client, count=1).json()["images"][0]

    def broken_load(key):
        raise PermissionError("locked")

    monkeypatch.setattr(objects, "load_asset", broken_load)
    resp = client.get(item["url"])
    assert resp.status_code == 503, resp.text
    assert resp.json()["error"]["code"] == "SERVICE_UNAVAILABLE"


def test_content_missing_file_404(client):
    item = _generate(client, count=1).json()["images"][0]
    for key in _object_keys():
        os.remove(objects.asset_root() / key)
    resp = client.get(item["url"])
    assert resp.status_code == 404, resp.text
    assert resp.json()["error"]["code"] == "NOT_FOUND"


def test_content_stale_session_401(client, env):
    item = _generate(client, count=1).json()["images"][0]
    admin = auth.ensure_admin_seeded()
    token = "m33-stale-token"
    get_repository().create_session(
        token_hash=auth.hash_token(token),
        user_id=admin["id"],
        created_at=time.time() - 100,
        expires_at=time.time() - 1,
    )
    # 失效会话访客身份（owner=visitor）读不到 admin/visitor 边界之外的内容：
    # 该图 owner=visitor，响应应为 401 SESSION_EXPIRED 而非泄露内容
    stale = {"Cookie": f"{auth.SESSION_COOKIE_NAME}={token}"}
    resp = client.get(item["url"], headers=stale)
    assert resp.status_code == 401, resp.text
    assert resp.json()["error"]["code"] == "SESSION_EXPIRED"


# ---------------------------------------------------------------------------
# F：响应形状锁定
# ---------------------------------------------------------------------------
def test_gallery_item_shape_unchanged(client):
    _generate(client, count=1)
    for item in _gallery(client):
        assert set(item) == {"id", "kind", "scene", "url", "demo", "created_at"}
        assert item["demo"] is True
        assert isinstance(item["created_at"], float)


def test_generate_request_params_unchanged(image_env, monkeypatch):
    """既有请求参数（含 M22 的 source_asset_id / auto_source）不因持久化改造而变化。"""
    admin = _login_admin()
    source = get_repository().add_image(
        "source", "", "", False, storage="local", owner_id=_current_user_id(admin),
        data=PNG_BYTES,
    )
    calls = _install_generate_spy(monkeypatch, [{"image_b64": _data_url(PNG_BYTES)}])
    resp = _generate(admin, source_asset_id=str(source["id"]), auto_source=False)
    assert resp.status_code == 200, resp.text
    assert calls[0]["reference_image"] == _data_url(PNG_BYTES)

def test_second_provider_exception_keeps_committed_asset(image_env, monkeypatch):
    admin = _login_admin()
    items = iter([{"image_b64": _data_url(PNG_BYTES)}])

    def generate(*args, **kwargs):
        try:
            return next(items)
        except StopIteration:
            raise RuntimeError("provider rejected k-image")

    monkeypatch.setattr(image_gen, "generate_scene_image", generate)
    response = _generate(admin, count=2)
    assert response.status_code == 200 and len(response.json()["images"]) == 1
    assert "k-image" not in response.text
    gallery = _gallery(admin)
    assert len(gallery) == 1
    assert admin.get(gallery[0]["url"]).content == PNG_BYTES
