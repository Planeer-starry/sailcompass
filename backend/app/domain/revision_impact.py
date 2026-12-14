"""Read-only comparison of saved report text and a proposed direct edit.

This is not a release decision. Only the existing revision and compliance paths
can write versions, apply risk decisions, or grant an export.
"""
import re
from decimal import Decimal

from .agent_audit import ALIASES, SOURCES, TARGET_MARKET, UNITS
from .thermal_claims import thermal_claims

_FIELDS = {
    "capacity": "容量", "weight": "重量", "material": "钢材牌号", "market": "目标市场",
    "hot": "保温时长", "cold": "保冷时长",
}
# Only literal spaces between a recognized number and its unit may be ignored
# for the formatting hint. Never remove punctuation, signs, word spaces or line breaks.
_QUANTITY = re.compile(
    r"(?<![a-zA-Z0-9.,/+\-−])(?P<number>[0-9]{1,7}(?:\.[0-9]{1,3})?) *"
    r"(?P<unit>mL|kg|g|毫升|千克|克|升|L(?! *(?:不锈钢|stainless)))(?![a-zA-Z0-9])", re.I,
)
_STEEL = re.compile(r"(?<![0-9])(?:SUS *)?(201|304L?|316L?) *(?:不锈钢|stainless +steel\b)", re.I)


def _typography(text: str) -> str:
    return _QUANTITY.sub(r"\g<number>\g<unit>", text.replace("\r\n", "\n"))


def _values(text: str) -> dict[str, set[str]]:
    values = {field: set() for field in _FIELDS}
    for m in _QUANTITY.finditer(text):
        field, factor = UNITS[m["unit"].lower()]
        value = (Decimal(m["number"]) * factor).normalize()
        unit = "mL" if field == "capacity" else "g"
        values[field].add(f"{value:f} {unit}")
    for grade in _STEEL.findall(text):
        values["material"].add(grade.upper())
    for line in text.splitlines():
        market = TARGET_MARKET.match(line.replace("**", ""))
        if market and (name := ALIASES.get(market[1].strip(" 。.").casefold())):
            values["market"].add(name)
    for kind, minutes, _ in thermal_claims(text):
        value = minutes / 60 if minutes % 60 == 0 else minutes
        unit = "小时" if minutes % 60 == 0 else "分钟"
        values[kind].add(f"{value.normalize():f} {unit}")
    return values


def _display(values: set[str]) -> str:
    return "、".join(sorted(values)[:3]) + ("等" if len(values) > 3 else "") if values else "未识别"


def _changes(original: str, draft: str, info: dict) -> list[dict]:
    old, new = _values(original), _values(draft)
    source = _values("\n".join(str(info.get(k) or "") for k in ("product", "selling_points", "params")))
    market = ALIASES.get(str(info.get("market") or "").strip().casefold())
    source["market"] = {market} if market else set()
    changes = []
    for field, label in _FIELDS.items():
        if old[field] == new[field]:
            continue
        expected = source[field]
        # Multiple input values may refer to separate variants. Never choose one as authoritative.
        conflict = len(expected) == 1 and bool(new[field] - expected)
        changes.append({
            "field": field, "label": label, "before": _display(old[field]), "after": _display(new[field]),
            "submitted": _display(expected) if expected else "", "conflict": conflict,
        })
    return changes


def revision_impact(task: dict, section: str, current_version: int, draft: str) -> dict:
    """Describe the existing direct-edit dependency rules without running any agent."""
    result = task["result"]
    original = result[section]
    changes = []
    if draft == original:
        kind, reason = "unchanged", "与当前正文逐字相同，不必另存。原有待处理项不会清除。"
    elif _typography(draft) == _typography(original):
        kind, reason = "formatting", "只识别到数字与单位间距或换行编码差异。保存仍会生成新版本。"
    else:
        changes = _changes(original, draft, task.get("info") or {})
        if changes:
            kind, reason = "facts_changed", "检测到以下表述有变化。保存只更新本段，不会同步修改其他正文。"
        else:
            kind, reason = "uncertain", "无法确定改动是否影响原意，请核对原文。未识别到规格变化不代表内容等价。"

    changed = kind != "unchanged"
    pending = set(task.get("needs_review") or [])
    if changed:
        pending.update(name for name in SOURCES[SOURCES.index(section) + 1:] if result.get(name))
    if changed or (task.get("compliance_review") or {}).get("state") != "current":
        pending.add("compliance")
    reused = [name for name in SOURCES if result.get(name) and name not in pending and not (changed and name == section)]
    if changed:
        check = "请先核对待复核正文，再" if pending.intersection(SOURCES) else "请"
        next_step = f"旧核验不覆盖新版。{check}到合规检测重新核验前三步，处理风险后再导出。"
    elif "compliance" in pending:
        next_step = "现有版本仍待核验，请到合规检测重新核验前三步。"
    else:
        next_step = "当前核验状态保持不变，能否导出以服务端检查为准。"
    return {
        "section": section, "current_version": current_version, "kind": kind, "changes": changes,
        "reused": reused, "needs_review": [s for s in (*SOURCES, "compliance") if s in pending],
        "requires_recheck": "compliance" in pending, "reason": reason, "next_step": next_step,
    }
