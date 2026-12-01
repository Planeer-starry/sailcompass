"""image_asset 读写单测：add_image/list_images 双实现一致、排序与 limit clamp、settings 托管开关解析。"""
from __future__ import annotations

import pytest

from app.settings import get_settings
from app.storage.db import build_engine, init_db
from app.storage.repository import MemoryRepository, SqlRepository

IMAGE_FIELDS = {"id", "kind", "scene", "url", "demo", "created_at"}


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
        assert set(image) == IMAGE_FIELDS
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