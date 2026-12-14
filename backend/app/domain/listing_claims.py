"""Link explicit Listing claims to submitted fields, never to generated prose.

These are reading aids, not certificate verification or a publication decision.
"""
from __future__ import annotations

import re
import unicodedata
from decimal import Decimal

from .agent_audit import CAVEAT, SPEC, UNITS
from .thermal_claims import thermal_claims

MAX_CLAIMS = 16
_FIELDS = ("params", "product", "selling_points")
_LABELS = {"capacity": "容量", "steel": "材质", "weight": "重量", "thermal_hot": "保温", "thermal_cold": "保冷"}
_GAPS = {
    "capacity": "需核对同款规格书中的标称容量和可用容量。",
    "steel": "需核对同款用料清单或材质报告，确认牌号及其对应部件。",
    "weight": "需核对同款称重记录，区分净重与含包装重量。",
    "thermal_hot": "需补保温测试记录，核对型号、起始温度、环境和时长。",
    "thermal_cold": "需补保冷测试记录，核对型号、起始温度、环境和时长。",
}
# A bare number, stock code or the word "steel" does not establish a grade.
_GRADE = r"(?:304|316)L?"
_STEEL = r"(?:不锈钢|stainless[ -]*steel|inox\b)"
_MATERIAL = re.compile(
    rf"(?<![\da-z.])(?:SUS\s*|AISI\s*|SS\s*)?(?P<first>{_GRADE})[\s-]*{_STEEL}"
    rf"|{_STEEL}[\s:：-]*(?:SUS\s*|AISI\s*|SS\s*)?(?P<last>{_GRADE})(?![\da-z])"
    rf"|(?<![\da-z])(?:SUS|AISI|SS)\s*(?P<code>{_GRADE})(?![\da-z])", re.I,
)
_NON_PRODUCT = re.compile(
    r"包装箱|外箱|纸箱|箱规|装箱|包装(?:尺寸|容积|容量|体积|重量|重|后)|含包装|毛重|竞品|对手|其他型号|"
    r"\b(?:cartons?|packag(?:e|es|ing)|outer[ -]?box|gross[ -]?(?:weight|wt)|shipping[ -]?(?:weight|box)|"
    r"competitor\w*|competing|other[ -]?(?:sku|model))\b", re.I,
)
_UNCERTAIN = re.compile(
    r"(?:不保证|不可宣称|不应承诺|不能保证|无法保证|待核实|待确认|尚未证实|未证实|尚未核实|未经验证|"
    r"不含|并非|不是|不具备|不能保[冷热温]|不保[冷热温]|do not claim\b|unverified\b|\bnot\b|\bcannot\b)", re.I,
)


def _number(value: Decimal) -> str:
    return format(value.normalize(), "f")


def _excerpt(text: str, start: int, end: int) -> str:
    # Keep a contiguous, exact span, including original casing and full-width characters.
    return text[max(start - 36, 0):end + 36].strip()


def _mentions(text: str):
    for line_no, line in enumerate(text.splitlines(), 1):
        if _NON_PRODUCT.search(line):
            # Ignore ambiguous mixed rows rather than assign packaging or competitor values to the SKU.
            continue
        for raw in re.split(r"[；;。！？!?，]|,(?!\d)", line):
            if not raw.strip():
                continue
            clean = unicodedata.normalize("NFKC", raw).translate(str.maketrans("*_‐‑–—", "  ----"))
            if CAVEAT.search(clean) or _UNCERTAIN.search(clean):
                continue
            # Preserve exact positions where NFKC expands a character (e.g. ㎖).
            positions = None
            if len(clean) != len(raw):
                positions = [i for i, char in enumerate(raw) for _ in unicodedata.normalize("NFKC", char)]
                if len(positions) != len(clean):
                    continue

            def snippet(match):
                start, end = match.span()
                if positions:
                    start, end = positions[start], positions[end - 1] + 1
                return _excerpt(raw, start, end)

            materials = list(_MATERIAL.finditer(clean))
            for match in materials:
                grade = next(value for value in match.groups() if value)
                yield "steel", grade.upper() + " 不锈钢", line_no, snippet(match)
            # Do not misread 316L stainless steel as 316 litres.
            without_steel = _MATERIAL.sub(lambda m: " " * len(m[0]), clean)
            for match in SPEC.finditer(without_steel):
                if match.start() and re.match(r"[a-z0-9.]", without_steel[match.start() - 1], re.I):
                    continue
                if re.fullmatch(r"(?:304|316)L", match[0], re.I):
                    continue
                unit = (match["unit"] or match["cjk_unit"]).lower()
                amount = Decimal((match["number"] or match["cjk_number"]).replace(",", "."))
                kind, factor = UNITS[unit]
                yield kind, _number(amount * factor) + (" mL" if kind == "capacity" else " g"), line_no, snippet(match)
            for kind, minutes, quote in thermal_claims(raw):
                value = _number(minutes / 60) + " 小时" if minutes % 60 == 0 else _number(minutes) + " 分钟"
                yield "thermal_" + kind, value, line_no, quote


def extract_claims(info: dict, listing: str) -> list[dict]:
    """Keep differences visible; matching a supplied value is only self-report."""
    submitted = {}
    for field in _FIELDS:
        for kind, value, _, quote in _mentions(str(info.get(field) or "")):
            # Use the same thermal sources as independent_findings, not the product title.
            if field == "product" and kind.startswith("thermal_"):
                continue
            submitted.setdefault(kind, {}).setdefault(value, {}).setdefault(field, quote)

    claims = {}
    for kind, value, line, quote in _mentions(listing):
        key = kind, value
        if key in claims:
            continue
        references = submitted.get(kind, {})
        if not references:
            status = "missing"
        elif len(references) > 1:
            status = "ambiguous"
        elif value not in references:
            status = "conflict"
        else:
            status = "self_reported"
        sources = []
        for other in sorted(references, key=lambda item: item != value):
            for field, snippet in references[other].items():
                sources.append({"field": field, "value": other, "quote": snippet})
                if len(sources) == 3:
                    break
            if len(sources) >= 3:
                break
        if status == "missing":
            gap = "提交资料没有同类同值依据。"
        elif status == "ambiguous":
            gap = "资料中有多个值，需先确认对应的型号或部件。"
        elif status == "conflict":
            gap = "与提交值不一致，请先核对文案和规格。"
        else:
            gap = "仅与录入值一致。"
        claims[key] = {"kind": kind, "label": _LABELS[kind], "value": value,
                       "quote": quote, "line_no": line, "status": status, "sources": sources, "gap": gap + _GAPS[kind]}
        if len(claims) > MAX_CLAIMS:
            break
    priority = {"conflict": 0, "missing": 1, "ambiguous": 2, "self_reported": 3}
    return sorted(claims.values(), key=lambda item: (priority[item["status"]], list(_LABELS).index(item["kind"])))


def locate_claims(source: dict, claims: list[dict]) -> list[dict]:
    """Return at most two candidate snippets per claim, never a verification event."""
    keys = {(claim["kind"], claim["value"]) for claim in claims}
    matches, seen = [], set()
    counts = dict.fromkeys(keys, 0)

    def inspect(text, location):
        for kind, value, _, quote in _mentions(text):
            key = kind, value
            if key not in keys or counts[key] >= 2 or (key, location, quote) in seen:
                continue
            counts[key] += 1
            seen.add((key, location, quote))
            matches.append({"kind": kind, "value": value, "location": location, "quote": quote})

    for table in source.get("tables", []):
        if _NON_PRODUCT.search(table["name"]):
            continue
        headers = table["rows"][0] if table["rows"] else []
        excluded = {i for i, label in enumerate(headers, 1) if _NON_PRODUCT.search(label)}
        for position, row in zip(table["positions"], table["rows"]):
            if any(_NON_PRODUCT.search(cell) or _UNCERTAIN.search(cell) for cell in row):
                continue
            for column, text in enumerate(row, 1):
                if text and column not in excluded:
                    inspect(text, f"{table['name']} · 第 {position} 行 · 第 {column} 列")
    for chunk in source.get("chunks", []):
        # A PDF text layer can flatten table columns, detaching values from their headings.
        if not any(table["name"].startswith(chunk["label"] + " · ") for table in source.get("tables", [])):
            inspect(chunk["text"], chunk["label"])
    return matches
