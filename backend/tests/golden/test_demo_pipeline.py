"""演示模式 golden 测试：40 市场 + 「帮我推荐」全量跑通四段，并对美国/316 保温杯留快照"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pytest

from app.domain import intent

PRODUCT = "316 不锈钢保温杯"
ASK_MARKET = "帮我推荐"
SECTIONS = ("insight", "listing", "compliance", "quality")
POLL_INTERVAL_SECONDS = 0.2
POLL_LIMIT = 300
SNAPSHOT_DIR = Path(__file__).resolve().parent / "snapshots"


def _run_to_done(client, market: str) -> dict:
    """发起生成并轮询到终态，返回四段结果"""
    created = client.post("/api/generate", json={"product": PRODUCT, "market": market})
    assert created.status_code == 200, created.text
    task_id = created.json()["task_id"]

    payload = None
    for _ in range(POLL_LIMIT):
        poll = client.get(f"/api/task/{task_id}")
        assert poll.status_code == 200, poll.text
        payload = poll.json()
        if payload["status"] in ("done", "failed"):
            break
        time.sleep(POLL_INTERVAL_SECONDS)

    assert payload is not None, f"{market}：轮询未取得任务状态"
    assert payload["status"] == "done", f"{market}：状态为 {payload['status']}，错误 {payload.get('error')}"
    return payload["result"]


def test_market_catalog_is_40():
    assert len(intent.MARKETS) == 40


@pytest.mark.parametrize("market", [*intent.MARKETS, ASK_MARKET])
def test_demo_pipeline_all_markets(client, market):
    result = _run_to_done(client, market)

    for section in SECTIONS:
        assert result.get(section), f"{market} 的 {section} 段为空"


def test_us_316_snapshot(client):
    result = _run_to_done(client, "美国")
    actual = {section: result.get(section) for section in SECTIONS}

    snapshot_path = SNAPSHOT_DIR / "us_316.json"
    if not snapshot_path.exists():
        SNAPSHOT_DIR.mkdir(parents=True, exist_ok=True)
        snapshot_path.write_text(json.dumps(actual, ensure_ascii=False, indent=2), encoding="utf-8")
        pytest.skip(f"首跑已写入快照 {snapshot_path.name}，请提交后复跑比对")

    expected = json.loads(snapshot_path.read_text(encoding="utf-8"))
    assert actual == expected