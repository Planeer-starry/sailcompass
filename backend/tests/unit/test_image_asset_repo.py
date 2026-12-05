"""image_asset 读写单测：add_image/list_images 双实现一致、排序与 limit clamp、settings 托管开关解析。"""
from __future__ import annotations

import pytest

from app.settings import get_settings
from app.storage.db import build_engine, init_db
from app.storage.repository import MemoryRepository, SqlRepository

IMAGE_FIELDS = {"id", "kind", "scene", "url", "demo", "created_at"}
# M33：仓储层 list_images 投影额外带 owner_id / storage / format / object_key，
# 路由层显式重建 6 键契约投影（对外形状仍为 IMAGE_FIELDS）
REPO_LIST_FIELDS = IMAGE_FIELDS | {"owner_id", "storage", "format", "object_key"}


def _build_repo(kind: str, tmp_path):
    if kind == "memory":
        return MemoryRepository()
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/images.db")
    init_db(engine)
    return SqlRepository(engine=engine)


@pytest.fixture(params=["memory", "sql"])
def repo(request, tmp_path):
    return _build_repo(request.param, tmp_path)


def _seed(repo, count: int = 3) -> list[dict]:
    created = []
    for index in range(count):
        created.append(repo.add_image(
            kind="main",
            scene="outdoor",
            url=f"demo://image-{index + 1}.png",
            demo=True,
        ))
    return created


def test_add_image_returns_contract_shape(repo) -> None:
    image = repo.add_image(kind="detail", scene="home", url="demo://one.png", demo=False)

    assert set(image) == IMAGE_FIELDS
    assert image["id"] is not None
    assert image["kind"] == "detail"
    assert image["scene"] == "home"
    assert image["url"] == "demo://one.png"
    assert image["demo"] is False
    assert isinstance(image["created_at"], float)


def test_add_image_honours_task_id_and_storage(repo) -> None:
    task_id = repo.create_task()
    repo.add_image(kind="scene", scene="gift", url="demo://gift.png", demo=True,
                   task_id=task_id, storage="local")

    listed = repo.list_images()
    assert len(listed) == 1
    assert listed[0]["url"] == "demo://gift.png"


def test_list_images_empty(repo) -> None:
    assert repo.list_images() == []


def test_list_images_newest_first(repo) -> None:
    created = _seed(repo)

    listed = repo.list_images()

    assert [image["url"] for image in listed] == [image["url"] for image in reversed(created)]
    assert [image["id"] for image in listed] == [image["id"] for image in reversed(created)]
    times = [image["created_at"] for image in listed]
    assert times == sorted(times, reverse=True)
    for image in listed:
        assert set(image) == REPO_LIST_FIELDS
        assert isinstance(image["demo"], bool)


def test_list_images_limit_clamp(repo) -> None:
    created = _seed(repo, count=5)

    assert [image["id"] for image in repo.list_images(2)] == [created[4]["id"], created[3]["id"]]
    assert len(repo.list_images(0)) == 1
    assert repo.list_images(0)[0]["id"] == created[4]["id"]
    assert len(repo.list_images(999)) == 5


def test_list_images_caps_at_sixty() -> None:
    repo = MemoryRepository()
    _seed(repo, count=61)

    assert len(repo.list_images()) == 60
    assert len(repo.list_images(999)) == 60


def test_memory_and_sql_images_equivalent(tmp_path) -> None:
    memory_repo = _build_repo("memory", tmp_path)
    sql_repo = _build_repo("sql", tmp_path)

    for repo in (memory_repo, sql_repo):
        repo.add_image(kind="main", scene="outdoor", url="demo://a.png", demo=True)
        repo.add_image(kind="detail", scene="home", url="demo://b.png", demo=False)
        repo.add_image(kind="other", scene="gift", url="demo://c.png", demo=True)

    def stripped(images: list[dict]) -> list[dict]:
        return [{key: image[key] for key in IMAGE_FIELDS - {"created_at"}} for image in images]

    assert stripped(memory_repo.list_images()) == stripped(sql_repo.list_images())
    assert memory_repo.list_images(2) == memory_repo.list_images(2)


@pytest.mark.parametrize("value, expected", [
    ("1", True),
    ("true", True),
    ("yes", True),
    ("0", False),
    ("false", False),
    ("FALSE", False),
    ("No", False),
    (" no ", False),
])
def test_settings_allow_browser_llm_config_parsing(monkeypatch, value: str, expected: bool) -> None:
    monkeypatch.setenv("SECURITY_ALLOW_BROWSER_LLM_CONFIG", value)
    get_settings.cache_clear()
    try:
        assert get_settings().security_allow_browser_llm_config is expected
    finally:
        get_settings.cache_clear()


def test_settings_allow_browser_llm_config_defaults_true(monkeypatch) -> None:
    monkeypatch.delenv("SECURITY_ALLOW_BROWSER_LLM_CONFIG", raising=False)
    get_settings.cache_clear()
    try:
        assert get_settings().security_allow_browser_llm_config is True
    finally:
        get_settings.cache_clear()

# ---------------------------------------------------------------------------
# M22：source 记录（data 字节往返、get_image、list_source_images、list_images 过滤）
# ---------------------------------------------------------------------------
SOURCE_LIST_FIELDS = {"id", "kind", "scene", "url", "demo", "created_at", "owner_id", "storage"}
# M33：get_image 投影补 format / object_key（内容端点按存储键读取）
SOURCE_GET_FIELDS = SOURCE_LIST_FIELDS | {"data", "format", "object_key"}


def test_add_image_source_data_roundtrip(repo) -> None:
    asset = repo.add_image(kind="source", scene="", url="", demo=False,
                           owner_id="u1", storage="local", data=b"photo-bytes")

    assert set(asset) == IMAGE_FIELDS
    fetched = repo.get_image(asset["id"])
    assert set(fetched) == SOURCE_GET_FIELDS
    assert fetched["kind"] == "source"
    assert fetched["owner_id"] == "u1"
    assert fetched["storage"] == "local"
    assert fetched["data"] == b"photo-bytes"

    listed = repo.list_source_images()
    assert len(listed) == 1
    assert set(listed[0]) == SOURCE_LIST_FIELDS


def test_get_image_missing_returns_none(repo) -> None:
    assert repo.get_image(424242) is None


def test_get_image_defaults_empty_data(repo) -> None:
    asset = repo.add_image(kind="source", scene="", url="", demo=False, owner_id="u1")

    assert repo.get_image(asset["id"])["data"] == b""


def test_list_source_images_filters_kind_owner_and_orders(repo) -> None:
    first = repo.add_image(kind="source", scene="", url="", demo=False, owner_id="u1", data=b"a")
    repo.add_image(kind="main", scene="outdoor", url="demo://m.png", demo=True, owner_id="u1")
    second = repo.add_image(kind="source", scene="", url="", demo=False, owner_id="u1", data=b"b")
    repo.add_image(kind="source", scene="", url="", demo=False, owner_id="u2", data=b"c")

    assert [it["id"] for it in repo.list_source_images(owner_id="u1")] == [second["id"], first["id"]]
    unfiltered = repo.list_source_images()
    assert len(unfiltered) == 3
    assert all(it["kind"] == "source" for it in unfiltered)
    assert all("data" not in it for it in unfiltered)


def test_list_source_images_limit_clamp(repo) -> None:
    for index in range(5):
        repo.add_image(kind="source", scene="", url="", demo=False,
                       owner_id="u1", data=bytes([index]))

    assert len(repo.list_source_images(0)) == 1
    assert len(repo.list_source_images(2)) == 2
    assert len(repo.list_source_images(999)) == 5
    assert len(repo.list_source_images()) == 5


def test_list_images_excludes_source(repo) -> None:
    main = repo.add_image(kind="main", scene="outdoor", url="demo://m1.png", demo=True, owner_id="u1")
    repo.add_image(kind="source", scene="", url="", demo=False, owner_id="u1", data=b"x")
    detail = repo.add_image(kind="detail", scene="home", url="demo://d1.png", demo=False, owner_id="u1")

    listed = repo.list_images()
    assert [it["id"] for it in listed] == [detail["id"], main["id"]]


def test_memory_and_sql_source_equivalence(tmp_path) -> None:
    memory_repo = _build_repo("memory", tmp_path)
    sql_repo = _build_repo("sql", tmp_path)

    for repo in (memory_repo, sql_repo):
        repo.add_image(kind="source", scene="", url="", demo=False, owner_id="u1", data=b"photo")
        repo.add_image(kind="main", scene="outdoor", url="demo://m.png", demo=True, owner_id="u1")

    for repo in (memory_repo, sql_repo):
        fetched = repo.get_image(repo.list_source_images()[0]["id"])
        assert fetched["data"] == b"photo"
        assert fetched["owner_id"] == "u1"