"""测试公共夹具：默认强制演示模式的 TestClient + 每测试切换内存仓储隔离。

环境隔离（M15 起）：本机若存在项目根 `.env`，其真实模型 / 管理员口令等配置会改变
权限与演示分支，导致与用例假设冲突。这里在加载 `.env` 之后、导入应用之前统一清空这些
外部配置，并把仓储后端固定为内存，使测试在任何机器上可重复、且不触碰真实库与外部模型。
"""
from __future__ import annotations

import os

import pytest
from fastapi.testclient import TestClient

from app import config as _app_config  # noqa: F401  触发 load_dotenv(项目 .env)

_EXTERNAL_ENV_KEYS = (
    "SAILCOMPASS_ADMIN_PASSWORD",
    "SAILCOMPASS_ADMIN_USERNAME",
    "SAILCOMPASS_SESSION_TTL_SECONDS",
    "SAILCOMPASS_COOKIE_SECURE",
    "SAILCOMPASS_LOGIN_MAX_ATTEMPTS",
    "SECURITY_APP_KEY",
    "SECURITY_CORS_ORIGINS",
    "SECURITY_RATE_LIMIT",
    "SECURITY_ALLOW_BROWSER_LLM_CONFIG",
    "COMPLIANCE_RULES_READONLY",
    "API_BASE_URL",
    "API_KEY",
    "MODEL",
    "VISION_BASE_URL",
    "VISION_API_KEY",
    "VISION_MODEL",
    "IMAGE_BASE_URL",
    "IMAGE_API_KEY",
    "IMAGE_MODEL",
    "LLM_IMAGE_HOST_ALLOWLIST",
    "COMPETITOR_HOST_ALLOWLIST",
    "DATABASE_URL",
    "LLM_CACHE_ENABLED",
    "LLM_MAX_CONCURRENT",
    "LLM_QUEUE_MAX",
    "LLM_QUEUE_TIMEOUT",
    "SAILCOMPASS_PII_MASK",
)
for _key in _EXTERNAL_ENV_KEYS:
    os.environ.pop(_key, None)
os.environ["REPOSITORY_BACKEND"] = "memory"

from app.main import app  # noqa: E402
from app.storage.repository import MemoryRepository, reset_repository, set_repository  # noqa: E402

DEMO_HEADERS = {"X-Force-Mode": "demo"}


@pytest.fixture(autouse=True)
def _isolate_repository():
    """每个测试用独立 MemoryRepository，结束后清空单例，保证测试间互不影响且不落盘。"""
    set_repository(MemoryRepository())
    try:
        yield
    finally:
        reset_repository()


@pytest.fixture(autouse=True)
def _isolate_asset_dir(tmp_path, monkeypatch):
    """M33：私有图片资产目录指向用例临时目录，测试不污染 backend/data/assets。"""
    monkeypatch.setenv("ASSET_STORAGE_DIR", str(tmp_path / "assets"))


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return dict(DEMO_HEADERS)


@pytest.fixture
def client() -> TestClient:
    """带 X-Force-Mode: demo 的客户端，保证测试不依赖真实模型配置"""
    with TestClient(app, headers=DEMO_HEADERS) as test_client:
        yield test_client
