import anyio
import pytest

from app.agents.cache import lookup, request_key, store
from app.agents.pii_redact import mask_messages
from app.domain import request_queue


def test_text_cache_is_opt_in_and_uses_full_task_and_provider_scope(monkeypatch):
    def key(task, url="https://model.example/v1", credential="test-key"):
        return request_key(task, url, "model", credential, [{"content": "test"}], 0.3)

    monkeypatch.delenv("LLM_CACHE_ENABLED", raising=False)
    assert key("model-cache-test-a") is None
    monkeypatch.setenv("LLM_CACHE_ENABLED", "1")
    assert key("") is None
    current = key("model-cache-test-a")
    store(current, "cached result")
    assert lookup(current) == "cached result"
    assert lookup(key("model-cache-test-b")) is None
    assert lookup(key("model-cache-test-a", url="https://model.example/other")) is None
    assert lookup(key("model-cache-test-a", credential="different-key")) is None


def test_text_mask_keeps_original_and_product_fields(monkeypatch):
    messages = [{"role": "user", "content": "用户 demo@example.com，手机号 +86 13800138000。产品 500 mL 型号 SC-316。"}]
    monkeypatch.setenv("SAILCOMPASS_PII_MASK", "1")
    result = mask_messages(messages)
    assert result[0]["content"] == "用户 【邮箱已隐藏】，手机号 【手机号已隐藏】。产品 500 mL 型号 SC-316。"
    assert "demo@example.com" in messages[0]["content"]


def test_stream_queue_cancellation_releases_waiter_and_sync_queue_is_bounded(monkeypatch):
    monkeypatch.setenv("LLM_MAX_CONCURRENT", "1")
    monkeypatch.setenv("LLM_QUEUE_MAX", "1")

    async def scenario():
        async def wait_for_slot():
            async with request_queue.async_llm_slot():
                pytest.fail("The sync holder has not released its slot")

        with request_queue.llm_slot():
            async with anyio.create_task_group() as group:
                group.start_soon(wait_for_slot)
                with anyio.fail_after(1):
                    while not request_queue.snapshot()["waiting"]:
                        await anyio.sleep(0)
                with pytest.raises(request_queue.LLMQueueFull):
                    with request_queue.llm_slot():
                        pytest.fail("A full queue must reject new calls")
                group.cancel_scope.cancel()
            assert request_queue.snapshot() == {"active": 1, "waiting": 0}
        assert request_queue.snapshot() == {"active": 0, "waiting": 0}

    anyio.run(scenario)
