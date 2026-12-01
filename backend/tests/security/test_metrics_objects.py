"""M6a 可观测 / OBS 适配 / SSRF 安全下载：指标文本、后端回落 + WARN、下载拒绝。"""
from __future__ import annotations

import pytest

from app.observability.metrics import observe_llm, render_prometheus
from app.security_net import UnsafeDownloadError, safe_download_image
from app.storage import objects
from app.storage.repository import get_repository


# ---------- /api/v1/metrics ----------

def test_metrics_endpoint_renders_prometheus_text(client):
    client.get("/api/v1/health")
    observe_llm("text", 0.42)

    resp = client.get("/api/v1/metrics")

    assert resp.status_code == 200
    content_type = resp.headers["content-type"]
    assert content_type.startswith("text/plain")
    assert "version=0.0.4" in content_type

    body = resp.text
    # 四类指标家族都要有 HELP/TYPE 头
    assert "# TYPE sailcompass_requests_total counter" in body
    assert "# TYPE sailcompass_llm_calls_total counter" in body
    assert "# TYPE sailcompass_llm_latency_seconds histogram" in body
    assert "# TYPE sailcompass_tasks gauge" in body
    # 请求数按 path+status 记录
    assert 'sailcompass_requests_total{path="/api/v1/health"' in body
    # LLM 调用数与直方图按 capability 记录
    assert 'sailcompass_llm_calls_total{capability="text"}' in body
    assert 'sailcompass_llm_latency_seconds_bucket{le="0.5",capability="text"}' in body
    assert 'sailcompass_llm_latency_seconds_count{capability="text"}' in body
    # 任务状态 gauge 三种状态都输出
    for status in ("running", "done", "failed"):
        assert f'sailcompass_tasks{{status="{status}"}}' in body


def test_tasks_gauge_counts_repository_tasks():
    get_repository().create_task()

    body = render_prometheus()

    assert 'sailcompass_tasks{status="running"} 1' in body
    assert 'sailcompass_tasks{status="done"} 0' in body
    assert 'sailcompass_tasks{status="failed"} 0' in body


def test_llm_latency_histogram_buckets_are_cumulative():
    observe_llm("vision", 0.3)

    body = render_prometheus()

    assert 'sailcompass_llm_latency_seconds_bucket{le="0.1",capability="vision"} 0' in body
    assert 'sailcompass_llm_latency_seconds_bucket{le="0.5",capability="vision"} 1' in body
    assert 'sailcompass_llm_latency_seconds_bucket{le="+Inf",capability="vision"} 1' in body
    assert 'sailcompass_llm_latency_seconds_count{capability="vision"} 1' in body


# ---------- storage/objects.py ----------

def test_obs_without_credentials_falls_back_to_local_with_warn(monkeypatch):
    monkeypatch.setenv("STORAGE_BACKEND", "obs")
    for key in objects.OBS_ENV_KEYS:
        monkeypatch.delenv(key, raising=False)
    warnings: list[str] = []
    monkeypatch.setattr(objects.logger, "warning", lambda msg, *args: warnings.append(msg % args if args else msg))

    assert objects.storage_backend() == "local"
    assert warnings and "OBS_ENDPOINT" in warnings[0]


def test_store_image_default_local_returns_source(monkeypatch):
    monkeypatch.delenv("STORAGE_BACKEND", raising=False)

    url, backend = objects.store_image("https://example.com/a.png", "a.png")

    assert url == "https://example.com/a.png"
    assert backend == "local"


# ---------- security_net.py（SSRF） ----------

def test_safe_download_rejects_non_https():
    with pytest.raises(UnsafeDownloadError):
        safe_download_image("http://cdn.example.com/a.png", allowlist=["cdn.example.com"])


def test_safe_download_rejects_host_outside_allowlist(monkeypatch):
    monkeypatch.delenv("LLM_IMAGE_HOST_ALLOWLIST", raising=False)

    with pytest.raises(UnsafeDownloadError):
        safe_download_image("https://evil.example.com/a.png", allowlist=["cdn.example.com"])

    # 未配置白名单时默认全部拒绝
    with pytest.raises(UnsafeDownloadError):
        safe_download_image("https://cdn.example.com/a.png")