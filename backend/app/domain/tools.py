"""工具调用：违禁词库校验 + 认证查询。

优先使用启用规则库（ruleset），规则库无适用规则时回退 compliance_words.json，
缺失时降级为空结果，不阻断生成。
"""
import json

from ..config import APP_DIR

WORDS_PATH = APP_DIR / "compliance_words.json"
_cache = None


def _load():
    global _cache
    if _cache is not None:
        return _cache
    try:
        _cache = json.loads(WORDS_PATH.read_text(encoding="utf-8"))
    except Exception:
        _cache = {"version": "unavailable", "platforms": {}, "certifications": {}, "category_risks": {}}
    return _cache


def _find_hits(text, terms):
    lower = (text or "").lower()
    return [t for t in terms if t.lower() in lower]


def _dedupe(values):
    seen = set()
    result = []
    for v in values:
        if v not in seen:
            seen.add(v)
            result.append(v)
    return result


def _resolve_ruleset(ruleset):
    if ruleset is None:
        from .rules import active_ruleset

        return active_ruleset()
    return ruleset


def check_text(text, platform="", ruleset=None):
    """返回违禁词检查结果；规则库无适用规则时回退 JSON，词库缺失时降级空结果。"""
    ruleset = _resolve_ruleset(ruleset)
    target_platform = platform or "其他"
    applicable = [
        r for r in ruleset.get("rules", [])
        if r.get("enabled") and r.get("kind") in ("banned_word", "risky_word")
        and r.get("platform") == target_platform
    ]
    if applicable:
        banned = [r.get("value", "") for r in applicable if r.get("kind") == "banned_word"]
        risky = [r.get("value", "") for r in applicable if r.get("kind") == "risky_word"]
        banned_hits = _find_hits(text, banned)
        risky_hits = _find_hits(text, risky)
        hits = [{"word": w, "level": "banned"} for w in banned_hits]
        hits += [{"word": w, "level": "risky"} for w in risky_hits]
        return {
            "version": str(ruleset.get("version", "")),
            "checked": len(banned) + len(risky),
            "platform": target_platform,
            "hits": hits,
            "banned_hits": banned_hits,
            "risky_hits": risky_hits,
        }

    data = _load()
    platforms = data.get("platforms", {})
    rule = platforms.get(platform) or platforms.get("其他") or {}
    banned = rule.get("banned", [])
    risky = rule.get("risky", [])
    banned_hits = _find_hits(text, banned)
    risky_hits = _find_hits(text, risky)
    hits = [{"word": w, "level": "banned"} for w in banned_hits]
    hits += [{"word": w, "level": "risky"} for w in risky_hits]
    return {
        "version": data.get("version", "unavailable"),
        "checked": len(banned) + len(risky),
        "platform": platform or "其他",
        "hits": hits,
        "banned_hits": banned_hits,
        "risky_hits": risky_hits,
    }


def certifications_for(market, category, ruleset=None):
    """按市场 + 品类取认证；规则库无适用认证时回退 JSON（含 default 兜底）。"""
    ruleset = _resolve_ruleset(ruleset)
    rules = [
        r for r in ruleset.get("rules", [])
        if r.get("enabled") and r.get("kind") == "certification"
    ]
    markets = []
    for r in rules:
        m = r.get("market")
        if m not in markets:
            markets.append(m)

    chosen_market = None
    if market in markets:
        chosen_market = market
    else:
        for m in markets:
            if m and m != "全球市场" and (m in market or market in m):
                chosen_market = m
                break
        if chosen_market is None and "全球市场" in markets:
            chosen_market = "全球市场"

    if chosen_market is not None:
        market_rules = [r for r in rules if r.get("market") == chosen_market]
        values = [
            r.get("value", "") for r in market_rules
            if category is not None and r.get("category") == category
        ]
        if not values:
            values = [r.get("value", "") for r in market_rules if r.get("category") is None]
        if values:
            return _dedupe(values)

    data = _load()
    table = data.get("certifications", {})
    market_rule = table.get(market)
    if not market_rule:
        for name, value in table.items():
            if name != "全球市场" and (name in market or market in name):
                market_rule = value
                break
    if not market_rule:
        market_rule = table.get("全球市场", {})
    certs = market_rule.get(category)
    if not certs:
        certs = market_rule.get("default") or ["按目标国确认"]
    return list(certs)


def category_risks(category, ruleset=None):
    """按类目取风险；规则库无适用类目风险时回退 JSON。"""
    ruleset = _resolve_ruleset(ruleset)
    values = [
        r.get("value", "") for r in ruleset.get("rules", [])
        if r.get("enabled") and r.get("kind") == "category_risk"
        and r.get("category") == category
    ]
    if values:
        return _dedupe(values)
    data = _load()
    return list(data.get("category_risks", {}).get(category) or [])


TRADEMARKS = ["apple", "samsung", "nike", "adidas", "disney", "hello kitty", "marvel", "dyson", "stanley", "yeti", "coca-cola", "lego", "sony", "xiaomi", "huawei", "iphone", "airpods"]


def check_trademarks(text):
    """商标/品牌词风险：命中知名品牌词时提示人工确认授权。"""
    lower = (text or "").lower()
    return [name for name in TRADEMARKS if name in lower]
