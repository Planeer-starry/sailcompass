"""M21 仓储层：软删除语义在内存与 SQL 实现保持一致 + llm_call 用量保留 + 重启后仍已删除。"""
import pytest

from app.storage.db import build_engine, init_db
from app.storage.repository import MemoryRepository, SqlRepository


def _sql_repo(tmp_path, name: str = "m21.db") -> SqlRepository:
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/{name}")
    init_db(engine)
    return SqlRepository(engine=engine)


def _seed(repo, owner: str = "u1", status: str = "done") -> str:
    tid = repo.create_task(owner_id=owner)
    repo.update_task(tid, info={"product": "保温杯"})
    repo.update_task(tid, status=status)
    repo.record_llm_call(task_id=tid, section="insight", capability="text", provider="p", model="m")
    return tid


@pytest.mark.parametrize("kind", ["memory", "sql"])
def test_delete_done_task_semantics(kind, tmp_path):
    repo = MemoryRepository() if kind == "memory" else _sql_repo(tmp_path)
    tid = _seed(repo, owner="u1", status="done")

    assert repo.delete_task(tid, owner_id="u1") == "deleted"
    assert repo.get_task(tid) is None
    assert all(item["id"] != tid for item in repo.list_tasks(limit=100, owner_id="u1"))
    # 用量总账保留
    assert repo.list_llm_calls(tid)


@pytest.mark.parametrize("kind", ["memory", "sql"])
def test_delete_failed_task_semantics(kind, tmp_path):
    repo = MemoryRepository() if kind == "memory" else _sql_repo(tmp_path)
    tid = _seed(repo, owner="u1", status="failed")
    assert repo.delete_task(tid, owner_id="u1") == "deleted"
    assert repo.get_task(tid) is None


@pytest.mark.parametrize("kind", ["memory", "sql"])
def test_delete_running_returns_busy(kind, tmp_path):
    repo = MemoryRepository() if kind == "memory" else _sql_repo(tmp_path)
    tid = _seed(repo, owner="u1", status="running")
    assert repo.delete_task(tid, owner_id="u1") == "busy"
    assert repo.get_task(tid) is not None


@pytest.mark.parametrize("kind", ["memory", "sql"])
def test_delete_repeat_returns_not_found(kind, tmp_path):
    repo = MemoryRepository() if kind == "memory" else _sql_repo(tmp_path)
    tid = _seed(repo, owner="u1", status="done")
    assert repo.delete_task(tid, owner_id="u1") == "deleted"
    assert repo.delete_task(tid, owner_id="u1") == "not_found"


@pytest.mark.parametrize("kind", ["memory", "sql"])
def test_delete_other_owner_returns_not_found(kind, tmp_path):
    repo = MemoryRepository() if kind == "memory" else _sql_repo(tmp_path)
    tid = _seed(repo, owner="alice", status="done")
    assert repo.delete_task(tid, owner_id="bob") == "not_found"
    # 他人不可见，但记录仍在（未被误删）
    assert repo.get_task(tid) is not None


@pytest.mark.parametrize("kind", ["memory", "sql"])
def test_delete_without_owner_scope_legacy(kind, tmp_path):
    """owner_id=None 表示不隔离（legacy/machine 旧语义），可删除任意 done/failed。"""
    repo = MemoryRepository() if kind == "memory" else _sql_repo(tmp_path)
    tid = _seed(repo, owner="", status="done")
    assert repo.delete_task(tid, owner_id=None) == "deleted"
    assert repo.get_task(tid) is None


def test_deleted_survives_restart(tmp_path):
    """同一 sqlite 文件：删除后释放引擎，全新引擎重读仍不可见，llm_call 用量仍在。"""
    db_url = f"sqlite:///{tmp_path.as_posix()}/restart.db"
    engine = build_engine(db_url)
    init_db(engine)
    repo = SqlRepository(engine=engine)
    tid = _seed(repo, owner="u1", status="done")
    assert repo.delete_task(tid, owner_id="u1") == "deleted"
    assert repo.list_llm_calls(tid)
    engine.dispose()

    engine2 = build_engine(db_url)
    init_db(engine2)
    repo2 = SqlRepository(engine=engine2)
    assert repo2.get_task(tid) is None
    assert all(item["id"] != tid for item in repo2.list_tasks(limit=100, owner_id="u1"))
    assert repo2.list_llm_calls(tid)
    # 重复删除在重启后仍视为不存在
    assert repo2.delete_task(tid, owner_id="u1") == "not_found"
    engine2.dispose()