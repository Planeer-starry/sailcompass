"""测试公共夹具：默认强制演示模式的 TestClient + 每测试切换内存仓储隔离。"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.storage.repository import MemoryRepository, reset_repository, set_repository

DEMO_HEADERS = {"X-Force-Mode": "demo"}


@pytest.fixture(autouse=True)
def _isolate_repository():
    """每个测试用独立 MemoryRepository，结束后清空单例，保证测试间互不影响且不落盘。"""
    set_repository(MemoryRepository())
    try:
        yield
    finally:
        reset_repository()


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return dict(DEMO_HEADERS)


@pytest.fixture
def client() -> TestClient:
    """带 X-Force-Mode: demo 的客户端，保证测试不依赖真实模型配置"""
    with TestClient(app, headers=DEMO_HEADERS) as test_client:
        yield test_client