"""健康检查：存活、演示模式标记"""
from __future__ import annotations


def test_health_ok_with_demo_mode(client):
    resp = client.get("/api/health")

    assert resp.status_code == 200
    body = resp.json()
    assert body["ok"] is True
    assert "demo_mode" in body
    assert body["demo_mode"] is True