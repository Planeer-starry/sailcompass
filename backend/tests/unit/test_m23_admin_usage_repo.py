"""M23 仓储层：全局用量聚合在内存与 SQL 实现保持一致 + created_at 索引幂等。"""
import pytest

from app.storage.db import build_engine, init_db
from app.storage.models import LlmCall
from app.storage.repository import MemoryRepository, SqlRepository
from sqlmodel import Session


def _sql_repo(tmp_path, name: str = "m23.db") -> SqlRepository:
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/{name}")
    init_db(engine)
    return SqlRepository(engine=engine)



def test_aggregate_matches_between_memory_and_sql(tmp_path):
    """同一组数据（含缺值 / 定价 / 无主任务 / 未知 capability）双仓储聚合结果一致。"""
    from datetime import datetime, timedelta, timezone

    tz = timezone(timedelta(hours=8))
    today = datetime.now(tz=tz).date()
    yesterday = today - timedelta(days=1)
    ts_y = datetime(yesterday.year, yesterday.month, yesterday.day, 23, 30, tzinfo=tz).timestamp()
    ts_t = ts_y + 3600  # 北京今天 00:30（UTC 仍是昨天 16:30）

    rows = [
        dict(section="insight", capability="text", provider="p", model="m1", prompt_version="v",
             latency_ms=10, tokens_in=100, tokens_out=50,
             usage_details={"input_tokens": 100, "output_tokens": 50, "currency": "USD", "amount_micros": 300},
             status="success", error="", created_at=ts_y),
        dict(section="listing", capability="vision", provider="p", model="v1", prompt_version="v",
             latency_ms=10, tokens_in=0, tokens_out=20,
             usage_details={"input_tokens": None, "output_tokens": 20}, status="success", error="", created_at=ts_t),
        dict(section="insight", capability="weird", provider="x", model="m", prompt_version="v",
             latency_ms=5, tokens_in=7, tokens_out=0,
             usage_details={"input_tokens": 7, "output_tokens": None, "currency": "EUR", "amount_micros": 500},
             status="success", error="", created_at=ts_t),
        dict(section="quality", capability="image", provider="x", model="m", prompt_version="v",
             latency_ms=5, tokens_in=3, tokens_out=2, usage_details=None, status="failed", error="boom",
             created_at=ts_y),
    ]

    memory = MemoryRepository()
    # 两边注入同一固定 uid（create_user 的 id 随机生成，会影响 by_user bucket 的可比性）。
    fixed_uid = "user-fixed0000000000"
    memory._users[fixed_uid] = {
        "id": fixed_uid, "username": "alice", "password_hash": "h", "role": "user", "created_at": 0.0,
    }
    m1 = memory.create_task(owner_id=fixed_uid)
    m2 = memory.create_task(owner_id="")
    m3 = memory.create_task(owner_id="ghost")
    for row, tid in zip(rows, (m1, m1, m2, m3)):
        memory.llm_calls.append({**row, "task_id": tid})

    sql_repo = _sql_repo(tmp_path)
    s1 = sql_repo.create_task(owner_id=fixed_uid)
    s2 = sql_repo.create_task(owner_id="")
    s3 = sql_repo.create_task(owner_id="ghost")
    engine = sql_repo._engine
    try:
        with Session(engine) as session:
            from app.storage.models import User

            session.add(User(id=fixed_uid, username="alice", password_hash="h", role="user", created_at=0.0))
            for row, tid in zip(rows, (s1, s1, s2, s3)):
                session.add(LlmCall(**{**row, "task_id": tid}))
            session.commit()

        aggregate = sql_repo.admin_usage_aggregate(0, ts_t + 10)
        memory_aggregate = memory.admin_usage_aggregate(0, ts_t + 10)
        assert aggregate == memory_aggregate

        from app.domain import admin_usage

        sql_out = admin_usage.build_admin_usage(sql_repo)
        memory_out = admin_usage.build_admin_usage(memory)
        assert sql_out == memory_out
        # 缺值传播 / 归类 / unknown 在真实 SQL 路径上同样成立
        assert sql_out["totals"]["input_tokens"] is None
        assert [row["capability"] for row in sql_out["by_capability"]] == ["text", "vision", "image", "other"]
        assert any(row["user_id"] == "unknown" and row["username"] == "未归属" for row in sql_out["by_user"])
    finally:
        engine.dispose()


def test_created_at_index_created_and_idempotent(tmp_path):
    """init_db 幂等创建 llm_call.created_at 索引（范围聚合的加速保障）。"""
    engine = build_engine(f"sqlite:///{tmp_path.as_posix()}/index.db")
    try:
        init_db(engine)
        init_db(engine)  # 重复执行不报错、不重复建
        names = {
            row[0]
            for row in engine.connect().exec_driver_sql(
                "SELECT name FROM sqlite_master WHERE type = 'index'"
            )
        }
        assert "ix_llm_call_created_at" in names
    finally:
        engine.dispose()