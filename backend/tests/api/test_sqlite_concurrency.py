"""最终验收：真实 SQLite（独立连接/线程）并发领取与额度。"""
import threading

import pytest

from app import auth
from app.domain import call_ledger, plan_limits
from app.storage.db import build_engine
from app.storage.repository import SqlRepository, set_repository


@pytest.fixture
def sql(tmp_path):
    repo = SqlRepository(build_engine(f"sqlite:///{tmp_path / 'conc.db'}"))
    set_repository(repo)
    return repo


def _owner():
    return auth.create_user("sqlite-cc", "sqlite-pass", role="user")["id"]


def test_sqlite_same_digest_only_one_claims(sql):
    owner = _owner()
    digest = "1" * 32
    results, barrier = [], threading.Barrier(6)

    def worker():
        barrier.wait()
        try:
            results.append(call_ledger.reserve(sql, owner, digest, "listing_generate"))
        except Exception as exc:
            results.append(type(exc).__name__)

    ts = [threading.Thread(target=worker) for _ in range(6)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    assert results.count("claimed") == 1 and results.count("in_progress") == 5, results


def test_sqlite_distinct_digests_do_not_over_reserve(sql, monkeypatch):
    monkeypatch.setitem(plan_limits.PLAN_LIMITS["basic"], "analyses_per_month", 2)
    for round_no in range(5):
        owner = auth.create_user(f"sqlite-cc-{round_no}", "sqlite-pass", role="user")["id"]
        results, barrier = [], threading.Barrier(8)

        def worker(i, owner=owner, barrier=barrier, results=results, round_no=round_no):
            barrier.wait()
            digest = str(i) * 32 + str(round_no) * 4
            try:
                results.append((i, call_ledger.reserve(sql, owner, digest, "listing_generate")))
            except plan_limits.QuotaExceeded:
                results.append((i, "quota"))
            except Exception as exc:
                results.append((i, type(exc).__name__))

        ts = [threading.Thread(target=worker, args=(i,)) for i in range(1, 9)]
        [t.start() for t in ts]
        [t.join() for t in ts]
        claimed = [r for r in results if r[1] == "claimed"]
        assert len(claimed) == 2, (round_no, results)
        assert call_ledger.live_reserved(sql, owner) == 2
