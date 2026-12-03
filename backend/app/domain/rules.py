"""合规规则领域层：字段校验、稳定 ID、重复判定、CRUD 编排与启用规则集。

存储职责全部下沉到仓储层（C-RULE-STORE@1），本模块只做纯校验与编排，
把存储层返回的 ``None`` / ``ValueError`` 转成领域异常，供接口层映射。
"""
import hashlib
from typing import Optional

from ..storage.repository import get_repository

RULE_KINDS: tuple[str, ...] = ("banned_word", "risky_word", "certification", "category_risk")

_PLATFORM_KINDS = ("banned_word", "risky_word")
_RANGE_FIELDS = ("platform", "market", "category")


class RuleValidationError(ValueError):
    """字段校验失败，details 为字段路径 -> 中文原因。"""

    def __init__(self, details: dict[str, str]):
        self.details = details
        super().__init__("规则字段不合法")


class DuplicateRuleError(Exception):
    """同 kind、同范围、同 value 的规则已存在。"""


class RevisionConflictError(Exception):
    """expected_revision 与当前版本不一致，或并发写冲突。"""


class RuleNotFoundError(Exception):
    """目标规则不存在。"""


def _normalize_range(payload: dict, field: str, details: dict[str, str]) -> str | None:
    raw = payload.get(field)
    if raw is None:
        return None
    text = str(raw).strip()
    if not text:
        return None
    if not (1 <= len(text) <= 100):
        details[field] = f"{field} 去空白后需为 1-100 字符"
        return None
    return text


def normalize_rule_fields(payload: dict) -> dict:
    """校验并归一化规则字段，返回 {"kind","value","platform","market","category","enabled"}。

    校验顺序固定为 kind -> value -> 范围长度 -> 范围适用范围，失败汇总后抛
    ``RuleValidationError``；返回中不适用的范围字段一律置 None。
    """
    details: dict[str, str] = {}

    kind = payload.get("kind")
    if kind not in RULE_KINDS:
        details["kind"] = "kind 必须是 banned_word/risky_word/certification/category_risk"

    value = str(payload.get("value") or "").strip()
    if not (1 <= len(value) <= 120):
        details["value"] = "value 去空白后需为 1-120 字符"

    platform = _normalize_range(payload, "platform", details)
    market = _normalize_range(payload, "market", details)
    category = _normalize_range(payload, "category", details)

    if kind in _PLATFORM_KINDS:
        if not platform:
            details["platform"] = "该 kind 需要 platform 字段"
        if market is not None:
            details["market"] = "该 kind 不适用 market 字段"
        if category is not None:
            details["category"] = "该 kind 不适用 category 字段"
        market = None
        category = None
    elif kind == "certification":
        if not market:
            details["market"] = "该 kind 需要 market 字段"
        if platform is not None:
            details["platform"] = "该 kind 不适用 platform 字段"
        platform = None
    elif kind == "category_risk":
        if not category:
            details["category"] = "该 kind 需要 category 字段"
        if platform is not None:
            details["platform"] = "该 kind 不适用 platform 字段"
        if market is not None:
            details["market"] = "该 kind 不适用 market 字段"
        platform = None
        market = None

    if details:
        raise RuleValidationError(details)

    enabled_raw = payload.get("enabled", True)
    enabled = True if enabled_raw is None else bool(enabled_raw)

    return {
        "kind": kind,
        "value": value,
        "platform": platform,
        "market": market,
        "category": category,
        "enabled": enabled,
    }


def rule_id_for(
    kind: str,
    value: str,
    platform: str | None,
    market: str | None,
    category: str | None,
) -> str:
    """基于范围与值生成稳定 ID，形如 rule-<sha1[:16]>。"""
    material = f"{kind}|{platform or ''}|{market or ''}|{category or ''}|{value}"
    return "rule-" + hashlib.sha1(material.encode("utf-8")).hexdigest()[:16]


def duplicate_key(
    kind: str,
    value: str,
    platform: str | None,
    market: str | None,
    category: str | None,
) -> str:
    """重复判定键（调用前值/范围应已归一）。"""
    return f"{kind}|{platform or ''}|{market or ''}|{category or ''}|{value}"


def _existing_duplicate_keys() -> set[str]:
    return {
        duplicate_key(
            r.get("kind", ""),
            r.get("value", ""),
            r.get("platform"),
            r.get("market"),
            r.get("category"),
        )
        for r in list_rules()
    }


def list_rules() -> list[dict]:
    """返回全部规则（含停用）。"""
    return get_repository().list_compliance_rules()


def create_rule(payload: dict, audit_event: Optional[dict] = None) -> dict:
    """校验 -> 查重 -> 生成稳定 ID -> 落库，返回写入后的完整规则。"""
    fields = normalize_rule_fields(payload)
    key = duplicate_key(
        fields["kind"], fields["value"], fields["platform"], fields["market"], fields["category"]
    )
    if key in _existing_duplicate_keys():
        raise DuplicateRuleError()

    rule = {
        "id": rule_id_for(
            fields["kind"], fields["value"], fields["platform"], fields["market"], fields["category"]
        ),
        **fields,
        "source": str(payload.get("source") or ""),
        "source_url": str(payload.get("source_url") or ""),
        "verified": bool(payload.get("verified") or False),
        "verified_at": float(payload.get("verified_at") or 0.0),
        "note": str(payload.get("note") or ""),
    }
    if audit_event is not None:
        audit_event["target_id"] = rule["id"]  # 规则 ID 在本函数生成，路由层构造的审计事件由此补齐目标
    return get_repository().create_compliance_rule(rule, audit_event=audit_event)


def update_rule(rule_id: str, payload: dict, audit_event: Optional[dict] = None) -> dict:
    """乐观锁更新：校验版本 -> 查重（排除自身） -> 落库，依据字段保持原值。"""
    repo = get_repository()
    current = repo.get_compliance_rule(rule_id)
    if current is None:
        raise RuleNotFoundError()

    expected = payload.get("expected_revision")
    if not isinstance(expected, int) or isinstance(expected, bool) or expected != current.get("revision"):
        raise RevisionConflictError()

    fields = normalize_rule_fields(payload)
    key = duplicate_key(
        fields["kind"], fields["value"], fields["platform"], fields["market"], fields["category"]
    )
    for rule in list_rules():
        if rule.get("id") == rule_id:
            continue
        other_key = duplicate_key(
            rule.get("kind", ""),
            rule.get("value", ""),
            rule.get("platform"),
            rule.get("market"),
            rule.get("category"),
        )
        if other_key == key:
            raise DuplicateRuleError()

    updated = repo.update_compliance_rule(rule_id, fields, expected, audit_event=audit_event)
    if updated is None:
        raise RevisionConflictError()
    return updated


def active_ruleset() -> dict:
    """返回当前启用规则集：{"version": int, "rules": [已启用规则]}。"""
    repo = get_repository()
    version = repo.get_rules_version()
    rules = [r for r in repo.list_compliance_rules() if r.get("enabled")]
    return {"version": version, "rules": rules}