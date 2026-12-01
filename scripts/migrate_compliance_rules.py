"""将 compliance_words.json 迁移到合规规则库，并写入可追溯依据。

用法（在仓库根执行）：`python scripts/migrate_compliance_rules.py`
可重复执行：已存在 duplicate_key 的规则会被跳过，不覆盖人工修改。
"""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = REPO_ROOT / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.domain import rules as rules_domain  # noqa: E402
from app.storage.db import init_db  # noqa: E402
from app.storage.repository import get_repository  # noqa: E402

WORDS_PATH = BACKEND_DIR / "app" / "compliance_words.json"
SOURCES_PATH = BACKEND_DIR / "app" / "compliance_rule_sources.json"


def _load_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def _source_for(spec: dict, sources: dict) -> dict:
    """按 C-MIGRATION@1 规定的查找顺序返回依据 dict。"""
    kind = spec["kind"]
    value = spec["value"]
    if kind == "category_risk":
        key = f'{spec["category"]}::{value}'
        return sources["by_category_risk"].get(key) or sources["defaults"]["category_risk"]
    if kind in ("banned_word", "risky_word"):
        by_value = sources.get("by_value", {}).get(f"{kind}::{value}")
        if by_value:
            return by_value
        by_platform = sources.get("by_platform", {}).get(spec.get("platform") or "")
        if by_platform:
            return by_platform
        return sources["defaults"][kind]
    by_cert = sources.get("by_certification", {}).get(value)
    if by_cert:
        return by_cert
    return sources["defaults"]["certification"]


def _iter_specs(words: dict):
    for platform, groups in words.get("platforms", {}).items():
        for word in groups.get("banned", []):
            yield {"kind": "banned_word", "value": word, "platform": platform}
        for word in groups.get("risky", []):
            yield {"kind": "risky_word", "value": word, "platform": platform}
    for market, categories in words.get("certifications", {}).items():
        for category, certs in categories.items():
            normalized_category = None if category == "default" else category
            for cert in certs:
                yield {
                    "kind": "certification",
                    "value": cert,
                    "market": market,
                    "category": normalized_category,
                }
    for category, risks in words.get("category_risks", {}).items():
        for risk in risks:
            yield {"kind": "category_risk", "value": risk, "category": category}


def main() -> int:
    try:
        words = _load_json(WORDS_PATH)
        sources = _load_json(SOURCES_PATH)
    except FileNotFoundError as exc:
        print(f"迁移失败：未找到数据文件 {exc.filename}")
        return 1
    except json.JSONDecodeError as exc:
        print(f"迁移失败：JSON 解析错误 {exc}")
        return 1

    init_db()
    get_repository()

    existing_keys = {
        rules_domain.duplicate_key(
            rule["kind"],
            rule["value"],
            rule.get("platform"),
            rule.get("market"),
            rule.get("category"),
        )
        for rule in rules_domain.list_rules()
    }

    created = 0
    skipped = 0
    verified = 0
    unverified_specs: list[tuple[str, str]] = []

    for raw_spec in _iter_specs(words):
        spec = {**raw_spec, "value": str(raw_spec.get("value") or "").strip()}
        kind = spec["kind"]
        value = spec["value"]
        platform = spec.get("platform")
        market = spec.get("market")
        category = spec.get("category")
        evidence = _source_for(spec, sources)
        is_verified = bool(evidence.get("verified"))
        if is_verified:
            verified += 1
        else:
            unverified_specs.append((kind, value))

        dup = rules_domain.duplicate_key(kind, value, platform, market, category)
        if dup in existing_keys:
            skipped += 1
            continue

        payload = {
            "kind": kind,
            "value": value,
            "platform": platform,
            "market": market,
            "category": category,
            "enabled": True,
            "source": evidence.get("source", ""),
            "source_url": evidence.get("source_url", ""),
            "verified": is_verified,
            "verified_at": time.time() if is_verified else 0.0,
            "note": evidence.get("note", ""),
        }
        try:
            rules_domain.create_rule(payload)
        except rules_domain.DuplicateRuleError:
            skipped += 1
            continue
        existing_keys.add(dup)
        created += 1

    unverified = len(unverified_specs)
    print(
        f"迁移完成：新增 {created} 条，已存在跳过 {skipped} 条；"
        f"verified {verified} 条 / unverified {unverified} 条"
    )
    for kind, value in unverified_specs:
        print(f"unverified 清单：{kind}::{value}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:  # 顶层兜底：中文原因 + 非 0 退出
        print(f"迁移失败：{exc}")
        sys.exit(1)