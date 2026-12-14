"""数据库引擎 / 会话 / 建表：默认 SQLite + WAL，DATABASE_URL 可切其它 SQL 后端。"""
from contextlib import contextmanager
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine, event, inspect
from sqlalchemy.engine import Engine
from sqlmodel import Session, SQLModel

from ..settings import get_settings
from . import models as _models  # noqa: F401  确保建表前七张表已注册到 metadata

_SQLITE_PREFIX = "sqlite:///"
_engine: Optional[Engine] = None


def _ensure_sqlite_dir(database_url: str) -> None:
    """sqlite 文件路径：提前建好父目录，否则首次连接报 unable to open database file。"""
    if not database_url.startswith(_SQLITE_PREFIX):
        return
    raw = database_url[len(_SQLITE_PREFIX):]
    if not raw or raw.startswith(":memory:"):
        return
    parent = Path(raw).parent
    if str(parent) not in ("", "."):
        parent.mkdir(parents=True, exist_ok=True)


def _install_wal(engine: Engine) -> None:
    """每个 sqlite 连接打开后切 WAL：读写并发更友好。"""

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()


def build_engine(database_url: str) -> Engine:
    """按连接串创建引擎；sqlite 时建目录、关线程检查、开 WAL。"""
    connect_args: dict = {}
    if database_url.startswith("sqlite"):
        connect_args = {"check_same_thread": False}
        _ensure_sqlite_dir(database_url)
    engine = create_engine(database_url, connect_args=connect_args, future=True)
    if database_url.startswith("sqlite"):
        _install_wal(engine)
    return engine


def get_engine() -> Engine:
    """进程内单例引擎（按 settings.database_url 懒创建）。"""
    global _engine
    if _engine is None:
        _engine = build_engine(get_settings().database_url)
    return _engine


def reset_engine() -> None:
    """释放并清空单例引擎（测试切换数据库时使用）。"""
    global _engine
    if _engine is not None:
        engine, _engine = _engine, None
        engine.dispose()


def init_db(engine: Optional[Engine] = None) -> None:
    """建表（不用 Alembic）；memory backend 且未显式给引擎时跳过。"""
    if engine is None:
        if (get_settings().repository_backend or "").lower() == "memory":
            return
        engine = get_engine()
    SQLModel.metadata.create_all(engine)
    # create_all does not add columns to existing installations.
    with engine.begin() as connection:
        if engine.dialect.name == "sqlite":
            connection.exec_driver_sql("BEGIN IMMEDIATE")
        if "usage_details" not in {column["name"] for column in inspect(connection).get_columns("llm_call")}:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE llm_call ADD COLUMN {optional}usage_details JSON")
        # M15：既有安装补 task.owner_id 列（create_all 不会给旧表加列）
        if "owner_id" not in {column["name"] for column in inspect(connection).get_columns("task")}:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE task ADD COLUMN {optional}owner_id VARCHAR DEFAULT ''")
        # M15 第3轮：图片资产补 owner_id 列，用于图集按账号隔离
        if "owner_id" not in {column["name"] for column in inspect(connection).get_columns("image_asset")}:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE image_asset ADD COLUMN {optional}owner_id VARCHAR DEFAULT ''")
        # M22：图片资产补 data 列（拍照原图字节随记录保存），幂等
        if "data" not in {column["name"] for column in inspect(connection).get_columns("image_asset")}:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE image_asset ADD COLUMN {optional}data BLOB")
        # M16：任务表补机会评分两列（create_all 不会给旧表加列，幂等）
        task_columns = {column["name"] for column in inspect(connection).get_columns("task")}
        if "opportunity_score" not in task_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE task ADD COLUMN {optional}opportunity_score INTEGER")
        if "opportunity_reason" not in task_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE task ADD COLUMN {optional}opportunity_reason TEXT DEFAULT ''")
        # M20：任务表补机会结论建议列（go / cautious_go / no_go），幂等
        if "opportunity_recommendation" not in task_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE task ADD COLUMN {optional}opportunity_recommendation TEXT DEFAULT ''")
        # M21：任务表补软删除时间戳列（0=未删除），幂等
        if "deleted_at" not in task_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE task ADD COLUMN {optional}deleted_at FLOAT DEFAULT 0")
        # M24a：任务表补工作流版本列（1=旧四段流程，2=v2 五段流程；旧库旧行保持 1），幂等
        if "workflow_version" not in task_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE task ADD COLUMN {optional}workflow_version INTEGER DEFAULT 1")
        # M10：合规快照补 rules_version 列（记录体检所用规则集版本），幂等
        # 此前遗漏导致旧库在真实生成写快照时报 "no column named rules_version"
        snapshot_columns = {column["name"] for column in inspect(connection).get_columns("compliance_snapshot")}
        if "rules_version" not in snapshot_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE compliance_snapshot ADD COLUMN {optional}rules_version INTEGER DEFAULT 0")
        # M23：llm_call.created_at 索引，加速全局用量统计的范围聚合（新库/旧库均幂等）
        connection.exec_driver_sql(
            "CREATE INDEX IF NOT EXISTS ix_llm_call_created_at ON llm_call (created_at)"
        )
        # M25：user 补启停状态与乐观锁版本列（ALTER ADD COLUMN DEFAULT 对现有行即回填 active/1）
        user_columns = {column["name"] for column in inspect(connection).get_columns("user")}
        if "status" not in user_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE user ADD COLUMN {optional}status VARCHAR DEFAULT 'active'")
        if "version" not in user_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE user ADD COLUMN {optional}version INTEGER DEFAULT 1")
        # M25：plan_membership 补记录版本列（已有行回填 1；revoked 状态由业务层写入，无需迁移）
        membership_columns = {column["name"] for column in inspect(connection).get_columns("plan_membership")}
        if "version" not in membership_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE plan_membership ADD COLUMN {optional}version INTEGER DEFAULT 1")
        # M26：图片资产补软删除时间戳列（0=未删除；软删保留归属以支撑幂等重试），幂等
        image_columns = {column["name"] for column in inspect(connection).get_columns("image_asset")}
        if "deleted_at" not in image_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE image_asset ADD COLUMN {optional}deleted_at FLOAT DEFAULT 0")
        # M33：图片资产补原图格式与私有资产存储键两列（create_all 不会给旧表加列），幂等
        if "format" not in image_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE image_asset ADD COLUMN {optional}format VARCHAR DEFAULT ''")
        if "object_key" not in image_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE image_asset ADD COLUMN {optional}object_key VARCHAR DEFAULT ''")
        # M27：任务表补合规核验 review 列（任务级单值当前状态 {"state", "checks"}，JSON 序列化），幂等
        if "compliance_review_json" not in task_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE task ADD COLUMN {optional}compliance_review_json TEXT")
        # M27：合规快照补 checks_json 列（三检查结果对应快照 section_versions），幂等
        if "checks_json" not in snapshot_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(f"ALTER TABLE compliance_snapshot ADD COLUMN {optional}checks_json TEXT")
        # M47：合规风险闭环——compliance_row 补业务 risk_id 与 7 状态 processing_status（幂等）
        row_columns = {column["name"] for column in inspect(connection).get_columns("compliance_row")}
        if "risk_id" not in row_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(
                f"ALTER TABLE compliance_row ADD COLUMN {optional}risk_id VARCHAR DEFAULT ''"
            )
        if "processing_status" not in row_columns:
            optional = "IF NOT EXISTS " if engine.dialect.name == "postgresql" else ""
            connection.exec_driver_sql(
                f"ALTER TABLE compliance_row ADD COLUMN {optional}processing_status VARCHAR DEFAULT 'pending'"
            )


def get_session() -> Session:
    """基于默认引擎开一个新会话（调用方负责提交/关闭）。"""
    return Session(get_engine())


@contextmanager
def session_scope():
    """短事务上下文：正常退出提交，异常回滚。"""
    session = Session(get_engine())
    try:
        yield session
        session.commit()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()
