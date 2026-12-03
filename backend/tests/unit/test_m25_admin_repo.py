"""M25 仓储层单元：双实现聚合对齐 + 迁移幂等 + 审计同事务回滚（Sql 真实路径）。"""
import pytest

from app.storage.db import build_engine, init_db
from app.storage.models import AuditEvent, PlanMembership, User
from app.storage.repository import MemoryRepository, SqlRepository
from sqlmodel import Session


def _sql_repo(tmp_path, name="m25.db") -> SqlRepository:
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/{name}")
    init_db(engine)
    return SqlRepository(engine=engine)


def test_sql_and_memory_admin_lists_align(tmp_path):
    """同一组账号/权益在 Memory 与 Sql 实现下的列表/权益投影一致。"""
    sql_repo = _sql_repo(tmp_path)
    memory = MemoryRepository()
    for repo in (memory, sql_repo):
        repo.create_user("admin", "h", role="admin")
        uid = repo.create_user("alice", "h", role="user")["id"]
        repo.admin_membership_action(uid, "grant", 30, 0, {"id": "a", "username": "admin"}, "r1", "开通", 1700000000.0)
    users_sql = sql_repo.admin_list_users("", 50, None)["rows"]
    users_mem = memory.admin_list_users("", 50, None)["rows"]
    strip = lambda rows: [{k: v for k, v in row.items() if k != "created_at"} for row in rows]
    assert strip(users_sql) == strip(users_mem)
    mem_sql = sql_repo.admin_list_memberships("", 50, None)["rows"]
    mem_mem = memory.admin_list_memberships("", 50, None)["rows"]
    strip_m = lambda rows: [
        {"user": {k: v for k, v in row["user"].items() if k != "created_at"},
         "membership": row["membership"]}
        for row in rows
    ]
    assert strip_m(mem_sql) == strip_m(mem_mem)
    # 审计事件数量一致（时间戳与 id 随机，只比动作与结果）
    audit_sql = [(e["action"], e["outcome"]) for e in sql_repo.admin_list_audit("", None, 50, None)["rows"]]
    audit_mem = [(e["action"], e["outcome"]) for e in memory.admin_list_audit("", None, 50, None)["rows"]]
    assert audit_sql == audit_mem


def test_migration_backfills_status_and_version(tmp_path):
    """旧库（无 status/version 列）经 init_db 幂等补列并回填 active/1。"""
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/legacy.db")
    try:
        init_db(engine)
        with Session(engine) as session:
            session.add(User(id="legacy-1", username="old", password_hash="h", role="user", created_at=0.0))
            session.add(PlanMembership(user_id="legacy-1", plan_id="pro", status="active",
                                       starts_at=0.0, expires_at=1800000000.0, created_at=0.0))
            session.commit()
        # 模拟旧库：删列（sqlite 重建表）后重新 init_db
        with engine.begin() as connection:
            connection.exec_driver_sql("DROP TABLE user")
            connection.exec_driver_sql(
                "CREATE TABLE user (id VARCHAR PRIMARY KEY, username VARCHAR, password_hash VARCHAR, "
                "role VARCHAR, created_at FLOAT)"
            )
            connection.exec_driver_sql(
                "INSERT INTO user (id, username, password_hash, role, created_at) "
                "VALUES ('legacy-2', 'older', 'h', 'user', 0.0)"
            )
            connection.exec_driver_sql("DROP TABLE plan_membership")
            connection.exec_driver_sql(
                "CREATE TABLE plan_membership (id INTEGER PRIMARY KEY, user_id VARCHAR, plan_id VARCHAR, "
                "status VARCHAR, starts_at FLOAT, expires_at FLOAT, created_at FLOAT)"
            )
        init_db(engine)
        init_db(engine)  # 幂等：重复执行不报错
        with Session(engine) as session:
            legacy2 = session.get(User, "legacy-2")
            assert legacy2.status == "active" and legacy2.version == 1  # 回填
            membership = session.exec(
                Session.__mro__ and __import__("sqlmodel").select(PlanMembership).where(
                    PlanMembership.user_id == "legacy-1")
            ).first()
            assert membership.version == 1  # 回填
        # 审计表与索引存在
        names = {
            row[0]
            for row in engine.connect().exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type IN ('table', 'index')"
            )
        }
        assert "audit_event" in names
    finally:
        engine.dispose()


def test_sql_audit_write_and_transaction_rollback(tmp_path):
    """Sql 路径：审计与业务同事务（成功落库、失败回滚）。"""
    repo = _sql_repo(tmp_path, "m25tx.db")
    uid = repo.create_user("alice", "h", role="user")["id"]
    a = {"id": "a", "username": "admin"}
    assert repo.admin_update_user_status(uid, "disabled", 1, a, "r-ok", "正常停用", 1700000000.0)["user"]["version"] == 2
    assert len(repo.admin_list_audit("", None, 50, None)["rows"]) == 1

    import app.storage.repository as repo_mod

    def boom(*args, **kwargs):
        raise RuntimeError("audit down")

    saved = repo_mod.record_audit
    repo_mod.record_audit = boom
    try:
        with pytest.raises(RuntimeError):
            repo.admin_update_user_status(uid, "active", 2, a, "r-bad", "审计失败演练", 1700000000.0)
    finally:
        repo_mod.record_audit = saved
    assert repo.get_user_by_id(uid)["status"] == "disabled"  # 业务回滚
    assert len(repo.admin_list_audit("", None, 50, None)["rows"]) == 1  # 无多余审计