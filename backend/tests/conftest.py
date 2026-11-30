"""测试公共夹具：默认强制演示模式的 TestClient"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.main import app

DEMO_HEADERS = {"X-Force-Mode": "demo"}


@pytest.fixture
def auth_headers() -> dict[str, str]:
    return dict(DEMO_HEADERS)


@pytest.fixture
def client() -> TestClient:
    """带 X-Force-Mode: demo 的客户端，保证测试不依赖真实模型配置"""
    with TestClient(app, headers=DEMO_HEADERS) as test_client:
        yield test_client