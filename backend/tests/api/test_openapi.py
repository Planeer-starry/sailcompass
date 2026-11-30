"""校验 OpenAPI schema 包含 M1c 新增的 v1 端点。"""
from __future__ import annotations

from app.main import app


def test_openapi_contains_v1_paths():
    schema = app.openapi()
    paths = schema["paths"]
    assert "/api/v1/health" in paths
    assert "/api/v1/catalog" in paths