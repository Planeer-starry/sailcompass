"""应用配置：从环境变量读取仓储后端与数据库连接串（标准库实现，不引 pydantic-settings）。"""
import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    """进程级配置快照。"""

    repository_backend: str
    database_url: str


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """读取环境变量并缓存：REPOSITORY_BACKEND 默认 sqlite，DATABASE_URL 默认本地 sqlite 文件。"""
    return Settings(
        repository_backend=os.getenv("REPOSITORY_BACKEND", "sqlite").strip().lower() or "sqlite",
        database_url=os.getenv("DATABASE_URL", "sqlite:///./data/sailcompass.db"),
    )