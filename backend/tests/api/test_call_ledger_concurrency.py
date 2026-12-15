"""Phase 6a：call_ledger 原子领取 / in_progress / 过期接管（真实多线程并发）。"""
import threading
import time

from app import auth
from app.agents import pipeline_agents
from app.domain import call_ledger, plan_limits, tool_registry
from app.storage.repository import get_repository


def _owner():
    return auth.create_user("cc-owner", "cc-pass", role="user")["id"]


def test_concurrent_reserve_single_claim():
    repo = get_repository()
    owner = _owner()
    results, barrier = [], threading.Barrier(8)

    def worker():
        barrier.wait()
        try:
            results.append(call_ledger.reserve(repo, owner, "d" * 32, "listing_generate"))
        except Exception as exc:  # pragma: no cover
            results.append(type(exc).__name__)

    threads = [threading.Thread(target=worker) for _ in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert results.count("claimed") == 1
    assert results.count("in_progress") == 7
    assert call_ledger.live_reserved(repo, owner) == 1


def test_tool_concurrency_calls_model_once(client, monkeypatch):
    monkeypatch.setenv("SAILCOMPASS_ADMIN_PASSWORD", "test-admin-password")
    owner = _owner()
    repo = get_repository()
    task = repo.create_task(owner_id=owner)
    repo.update_task(task, info={"product": "316 不锈钢保温杯", "market": "美国", "platform": "Amazon"})
    repo.append_result(task, insight="市场洞察", listing="旧 Listing")
    repo.add_revision(task, "listing", "旧 Listing", "首次直出")
    repo.set_current_version(task, "listing", 1)
    calls = []
    lock = threading.Lock()

    def slow_localize(info, insight, cfg=None):
        with lock:
            calls.append(1)
        time.sleep(0.05)
        return "新 Listing 文案"

    monkeypatch.setattr(pipeline_agents, "localize_listing", slow_localize)
    before_usage = plan_limits.usage(owner, repo=repo)["analyses_this_month"]
    ctx = {"owner": owner, "repo": repo, "task": repo.get_task(task), "project_id": task, "cfg": {},
           "confirmation_ok": True, "confirmation": "cc-token"}
    results, barrier = [], threading.Barrier(2)

    def worker():
        barrier.wait()
        try:
            out = tool_registry.execute_tool("listing_generate", {}, dict(ctx))
            results.append(("ok", out.get("status"), out.get("idempotent_replay")))
        except tool_registry.ToolCallError as exc:
            results.append(("err", exc.code))

    threads = [threading.Thread(target=worker) for _ in range(2)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    ok = [r for r in results if r[0] == "ok"]
    errs = [r for r in results if r[0] == "err"]
    assert len(ok) == 1 and ok[0][1] == "completed"
    assert errs == [("err", "TOOL_CALL_IN_PROGRESS")]
    assert len(calls) == 1                      # 模型只被调用一次
    assert repo.get_current_version(task, "listing") == 2  # 只生成一个新版本
    after_usage = plan_limits.usage(owner, repo=repo)["analyses_this_month"]
    assert after_usage - before_usage == 1  # 只扣一次（账本 +1）


def test_expired_reservation_can_be_reclaimed_and_settle_once():
    repo = get_repository()
    owner = _owner()
    digest = "e" * 32
    base = time.time()
    assert call_ledger.reserve(repo, owner, digest, "listing_generate", now=base) == "claimed"
    assert call_ledger.reserve(repo, owner, digest, "listing_generate", now=base + 10) == "in_progress"
    # 心跳续期
    call_ledger.touch(repo, owner, digest, now=base + 10)
    assert call_ledger.reserve(repo, owner, digest, "listing_generate", now=base + 20) == "in_progress"
    # 过期后（模拟异常退出）可被再次领取
    late = base + 10 + call_ledger.RESERVE_TTL + 1
    assert call_ledger.reserve(repo, owner, digest, "listing_generate", now=late) == "claimed"
    # 结算幂等：重复 settle 只计一次额度
    call_ledger.settle(repo, owner, digest, {"status": "completed"})
    call_ledger.settle(repo, owner, digest, {"status": "completed"})
    assert call_ledger.reserve(repo, owner, digest, "listing_generate", now=late + 1) == "replay"
    assert plan_limits.usage(owner, repo=repo)["analyses_this_month"] == 1


def test_released_reservation_allows_safe_retry():
    repo = get_repository()
    owner = _owner()
    digest = "f" * 32
    assert call_ledger.reserve(repo, owner, digest, "compliance_review") == "claimed"
    call_ledger.release(repo, owner, digest)
    assert call_ledger.reserve(repo, owner, digest, "compliance_review") == "claimed"
    assert call_ledger.live_reserved(repo, owner) == 1
