"""Opt-in, task-scoped cache for completed non-streaming text calls."""
from collections import OrderedDict
from hashlib import sha256
import json
import os
from threading import Lock
import time

_TTL = 300
_MAX_ENTRIES = 256
_MAX_RESPONSE_BYTES = 64 * 1024
_cache = OrderedDict()
_stats = {"hits": 0, "misses": 0, "degraded_count": 0}
_lock = Lock()


def request_key(task_id, base_url, model, api_key, messages, temperature):
    if not task_id or os.getenv("LLM_CACHE_ENABLED", "").strip().lower() not in ("1", "true", "yes"):
        return None
    try:
        raw = json.dumps([task_id, base_url, model, api_key, messages, temperature], sort_keys=True)
    except TypeError:
        return None
    return sha256(raw.encode()).hexdigest()


def lookup(key):
    if key is None:
        return None
    with _lock:
        entry = _cache.pop(key, None)
        if entry is None or entry[0] <= time.monotonic():
            _stats["misses"] += 1
            return None
        _cache[key] = entry
        _stats["hits"] += 1
        return entry[1]


def store(key, value):
    if key is None or len(value.encode()) > _MAX_RESPONSE_BYTES:
        return
    with _lock:
        _cache[key] = (time.monotonic() + _TTL, value)
        _cache.move_to_end(key)
        if len(_cache) > _MAX_ENTRIES:
            _cache.popitem(last=False)


def record_degraded():
    with _lock:
        _stats["degraded_count"] += 1


def cache_stats():
    with _lock:
        entries = sum(expiry > time.monotonic() for expiry, _ in _cache.values())
        hits, misses = _stats["hits"], _stats["misses"]
        return {"entries": entries, **_stats, "hit_rate": round(hits / (hits + misses), 4) if hits + misses else 0.0}
