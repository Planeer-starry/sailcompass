"""应用配置：从环境变量读取仓储后端、数据库连接串与服务元信息（标准库实现，不引 pydantic-settings）。"""
import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    """进程级配置快照。"""

    repository_backend: str
    database_url: str
    app_version: str
    git_sha: str
    security_app_key: str
    security_cors_origins: str
    security_allow_browser_llm_config: bool
    compliance_rules_read_only: bool


def _env_flag(name: str, default: str = "1") -> bool:
    """布尔开关：仅 "0"/"false"/"no"（忽略大小写与空白）视为关闭。"""
    return os.getenv(name, default).strip().lower() not in ("0", "false", "no")


def _env_read_only(name: str) -> bool:
    """只读开关：仅 "1"/"true"/"yes"（忽略大小写与空白）视为只读，默认关闭。"""
    return os.getenv(name, "").strip().lower() in ("1", "true", "yes")


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    """读取环境变量并缓存：仓储/数据库默认本地 sqlite，其余为服务元信息。"""
    return Settings(
        repository_backend=os.getenv("REPOSITORY_BACKEND", "sqlite").strip().lower() or "sqlite",
        database_url=os.getenv("DATABASE_URL", "sqlite:///./data/sailcompass.db"),
        app_version=os.getenv("APP_VERSION", "6.0-dev"),
        git_sha=os.getenv("GIT_SHA", ""),
        security_app_key=os.getenv("SECURITY_APP_KEY", ""),
        # 默认空 = 仅同源（与 security.resolve_cors_origins 的判定保持一致，绝不放行 *）
        security_cors_origins=os.getenv("SECURITY_CORS_ORIGINS", ""),
        security_allow_browser_llm_config=_env_flag("SECURITY_ALLOW_BROWSER_LLM_CONFIG"),
        compliance_rules_read_only=_env_read_only("COMPLIANCE_RULES_READONLY"),
    )