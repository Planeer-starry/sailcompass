"""Inspect imported documents and build source-backed drafts without storing files."""

import re
import unicodedata
from collections import Counter
from datetime import date, timedelta
from difflib import SequenceMatcher

from .file_intake import MAX_SHEETS, MAX_TEXT, FileIntakeError, _rows, extract_file, open_pdf

PRODUCT = {
    "product": "商品|产品|商品名|产品名|商品名称|产品名称|product name|name|title",
    "selling_points": "卖点|主要卖点|核心卖点|selling points|feature highlights",
    "params": "规格|产品参数|核心规格|商品规格|参数|specs|specifications",
    "category": "分类|类目|品类|产品种类",
    "market": "市场|国家|目标站点|目标市场|销售市场|country",
    "platform": "平台|渠道|目标平台|销售渠道|channel",
    "languages": "目标语言|语言|target languages",
}
STOCK = {
    "warehouse": "仓库|仓库名称|仓位|warehouse name",
    "sku": "货号|商品编码|产品编码|库存编码|seller sku",
    **{key: PRODUCT[key] for key in ("product", "market", "platform")},
    "stock_as_of": "盘点日期|库存日期|盘点日|盘点时间|as of",
    "on_hand": "账面库存|现有库存|当前库存|on hand|qty on hand",
    "reserved": "已预留|预留量|预留库存|锁定库存|reserved qty",
    "lead_days": "补货到仓周期|补货周期|到仓天数|交货周期|lead time",
    "safety_stock": "安全库存|最低库存",
    "status": "税费状态|缴纳状态|tax status",
    "due_on": "台账截止日|税费截止日|税费到期日|tax due",
    "amount": "税费金额|应缴税费|税额|tax amount",
    "currency": "币种|货币",
    "reference": "凭证编号|凭证编号或财务依据|财务依据|税费凭证",
}
SALES = {
    "day": "日期|销售日期|成交日期|统计日期|date",
    "units": "销量|日销量|成交量|销售数量|成交件数|units sold",
    "sku": STOCK["sku"], "warehouse": STOCK["warehouse"],
    "market": STOCK["market"], "platform": STOCK["platform"],
}
FIELDS = {"product": PRODUCT, "stock": STOCK, "sales": SALES}
AMBIGUOUS = {
    "备货量": ("on_hand", "safety_stock"), "库存": ("on_hand",), "数量": ("on_hand", "units"),
    "qty": ("on_hand", "units"), "stock": ("on_hand",), "quantity": ("on_hand", "units"),
    "日期": ("stock_as_of", "day"), "date": ("stock_as_of", "day"),
}
STOCK_MARKERS = set(STOCK) - {"sku", "warehouse", "product", "market", "platform"}
IN_TRANSIT = {"在途", "在途量", "在途库存", "intransit", "intransitqty"}
SELLABLE = {"可售", "可售量", "可售库存", "available", "availableqty", "sellable"}


def _key(value: str) -> str:
    text = unicodedata.normalize("NFKC", value).lower().strip()
    text = re.sub(r"\((件|个|天|pcs|units|days)\)$", "", text)
    return re.sub(r"[\s_/\-]+", "", text)


ALIASES = {
    kind: {_key(alias): field for field, labels in fields.items() for alias in [field, *labels.split("|")]}
    for kind, fields in FIELDS.items()
}


def read_source(data: bytes, suffix: str, read_ocr=None) -> dict:
    """Keep spreadsheet row numbers and PDF pages in the replayable snapshot."""
    if suffix in {".jpg", ".jpeg", ".png"}:
        if read_ocr is None:
            raise FileIntakeError("图片需要识图，请勾选允许 OCR 后重新导入。")
        tables, text = read_ocr(data)
        source = {"tables": [{**table, "ocr": True} for table in tables], "chunks": [{"label": "图片 OCR", "text": text}]}
    elif suffix == ".pdf":
        tables, chunks = [], []
        with open_pdf(data) as document:
            pages = [page.get_text().strip() for page in document]
            missing = [index for index, page in enumerate(pages) if not page]
            if missing and read_ocr is None:
                raise FileIntakeError("PDF 含扫描页，请勾选允许 OCR 或改传文字版文件。")
            if len(missing) > 5:
                raise FileIntakeError("最多一次识别 5 张扫描页，请拆分后重试。")
            for index, page_text in enumerate(pages):
                label = f"第 {index + 1} 页"
                if not page_text:
                    page = document[index]
                    scale = min(2, 1500 / max(page.rect.width, page.rect.height, 1))
                    pixmap = page.get_pixmap(dpi=max(1, int(72 * scale)), alpha=False)
                    found, page_text = read_ocr(pixmap.tobytes("png"))
                    tables.extend({**table, "name": f"{label} · {table['name']}", "ocr": True} for table in found)
                elif document[index].get_drawings():
                    for number, table in enumerate(document[index].find_tables().tables, 1):
                        positions = []
                        rows = _rows(table.extract(), positions)
                        if rows:
                            tables.append({"name": f"{label} · 表格 {number}", "rows": rows, "positions": positions})
                if len(tables) > MAX_SHEETS:
                    raise FileIntakeError("PDF 中的表格超过 8 张，请拆分后再导入。")
                chunks.append({"label": label, "text": page_text, "ocr": index in missing})
        source = {"tables": tables, "chunks": chunks}
    else:
        extracted = extract_file(data, suffix, locate=True)
        source = {"tables": extracted["tables"], "chunks": [], "truncated": extracted["truncated"]}
        if suffix not in {".xlsx", ".csv", ".tsv"}:
            source["chunks"].append({"label": "正文", "text": extracted["text"]})

    remaining = MAX_TEXT
    for chunk in source["chunks"]:
        original = chunk["text"]
        chunk["text"] = original[:remaining]
        remaining -= len(chunk["text"])
        source["truncated"] = bool(source.get("truncated") or chunk["text"] != original)
    source["chunks"] = [chunk for chunk in source["chunks"] if chunk["text"].strip()]
    if not source["tables"] and not source["chunks"]:
        raise FileIntakeError("未能从附件中读取内容，请检查原文件或使用清晰图片。")
    return source


def _kind(keys: list[str], name: str, profile: str) -> str:
    sales = {ALIASES["sales"].get(key) for key in keys}
    stock = {ALIASES["stock"].get(key) for key in keys}
    product = {ALIASES["product"].get(key) for key in keys}
    if {"day", "units"} <= sales or "units" in sales and ("sku" in sales or "销量" in name):
        return "sales"
    if ("price" in keys or "价格" in keys or "报价" in keys) and ("product" in product or "竞品" in name):
        if not stock & (STOCK_MARKERS - {"currency"}):
            return "competitor"
    if stock & STOCK_MARKERS or ("sku" in stock and ("warehouse" in stock or any(key in AMBIGUOUS for key in keys))):
        return "stock"
    if product - {None} and (profile == "product" or "product" in product):
        return "product"
    if profile == "warehouse" and ("仓" in name or "库存" in name) and stock - {None}:
        return "stock"
    return "unknown"


def _columns(headers: list[str], kind: str, ocr: bool, manual: dict) -> list[dict]:
    aliases = ALIASES[kind]
    columns = []
    for index, label in enumerate(headers):
        key = _key(label)
        exact = aliases.get(key)
        candidates = [field for field in AMBIGUOUS.get(key, ()) if field in FIELDS[kind] and field != exact]
        method = "exact" if exact else "unmapped"
        if exact is None and not candidates and len(key) >= 4 and key not in IN_TRANSIT:
            ranked = {}
            for synonym, field in aliases.items():
                ratio = SequenceMatcher(None, key, synonym).ratio()
                if ratio >= .72:
                    ranked[field] = max(ranked.get(field, 0), ratio)
            scores = sorted(ranked, key=lambda field: (-ranked[field], field))
            candidates = scores[:3]
            if kind == "product" and scores and ranked[scores[0]] >= .90 and (
                len(scores) == 1 or ranked[scores[0]] - ranked[scores[1]] >= .10
            ):
                exact, method = scores[0], "fuzzy"
        if index in manual:
            if kind == "stock" and manual[index] == "on_hand" and (
                key in IN_TRANSIT or key in SELLABLE or exact == "reserved"
            ):
                raise FileIntakeError("在途、可售或预留库存不能当作账面库存，请选择正确的原始列。")
            exact, method = manual[index], "manual"
        elif ocr and exact:
            candidates, exact, method = [exact, *candidates], None, "ocr"
        columns.append({"index": index, "label": label, "field": exact, "method": method, "candidates": candidates})
    duplicates = Counter(column["field"] for column in columns if column["field"])
    confirmed = Counter(column["field"] for column in columns if column["field"] and column["method"] == "manual")
    if any(count > 1 for count in confirmed.values()):
        raise FileIntakeError("两列手动绑定了同一个字段，请保留一列。")
    for column in columns:
        if column["field"] and duplicates[column["field"]] > 1 and column["method"] != "manual":
            column["candidates"] = [column["field"]]
            column["field"], column["method"] = None, "conflict"
    return columns


def _pairs(source: dict) -> list[dict]:
    rows = []
    for chunk in source["chunks"]:
        pairs = []
        for number, line in enumerate(chunk["text"].splitlines(), 1):
            match = re.match(r"^\s*(?:[-*]\s*)?([^:：\t]{1,64})[:：\t]\s*(\S.*)$", line)
            if match and _key(match[1]) in ALIASES["product"]:
                pairs.append((number, match[1].strip(), match[2].strip()))
        if pairs:
            rows.append({"name": chunk["label"], "rows": [[label for _, label, _ in pairs], [value for _, _, value in pairs]],
                         "positions": [1, 1], "pair_lines": [number for number, _, _ in pairs], "ocr": chunk.get("ocr", False)})
    return rows


def _vertical(table: dict, profile: str) -> dict:
    rows = table["rows"]
    if "pair_lines" in table or len(rows) < 2 or any(len(row) != 2 for row in rows):
        return table
    kind = _kind([_key(row[0]) for row in rows], table["name"], profile)
    aliases = ALIASES.get(kind, {})
    if kind not in {"product", "stock"} or not all(_key(row[0]) in aliases for row in rows):
        return table
    return {**table, "rows": [[row[0] for row in rows], [row[1] for row in rows]],
            "positions": [table["positions"][0]] * 2, "pair_lines": table["positions"], "vertical": True}


def _day(value: str) -> date | None:
    match = re.fullmatch(r"(\d{4})[-/.年](\d{1,2})[-/.月](\d{1,2})日?", value)
    if match:
        try:
            return date(*(int(part) for part in match.groups()))
        except ValueError:
            pass
    return None


def _sales_notes(name: str, records: list[dict], highlights: list[dict], issues: list[str]) -> None:
    groups = {}
    missing = False
    for record in records:
        fields = record["fields"]
        scope = tuple(fields.get(key, {}).get("value", "").lower() for key in ("warehouse", "sku", "platform", "market"))
        day = _day(fields.get("day", {}).get("value", ""))
        valid_units = re.fullmatch(r"\d+", re.sub(r"[,，]", "", fields.get("units", {}).get("value", "")))
        if day and valid_units and len(valid_units[0]) <= 8 and int(valid_units[0]) <= 10_000_000:
            groups.setdefault(scope, []).append(day)
        else:
            missing = True
    dates = [day for days in groups.values() for day in days]
    if dates:
        highlights.append({"text": f"销量日期范围 {min(dates)} 至 {max(dates)}", "source": name})
    if missing:
        issues.append(f"{name} 有日期或数量无效的销量行，填入时会跳过。")
    if any(len(set(days)) != len(days) for days in groups.values()):
        issues.append(f"{name} 有重复销量日期，需核对仓库和 SKU。")
    if any(any((right - left) > timedelta(days=1) for left, right in zip(ordered, ordered[1:]))
           for ordered in (sorted(set(days)) for days in groups.values())):
        issues.append(f"{name} 的销量日期不连续，生成预测前需补齐缺失日。")


def inspect_import(source: dict, profile: str, overrides: list[dict]) -> dict:
    if sum(len(cell) for table in source["tables"] for row in table["rows"] for cell in row) > 400_000:
        raise FileIntakeError("表格文字过多，请拆分后导入。")
    tables = source["tables"] or (_pairs(source) if profile == "product" else [])
    configured = {item["table"]: item for item in overrides}
    if len(configured) != len(overrides) or any(index >= len(tables) for index in configured):
        raise FileIntakeError("存在重复或无效的表格映射。")
    sections, highlights = [], []
    issues = ["正文片段已截断，请结合原文件核对。"] if source.get("truncated") else []
    for index, table in enumerate(tables):
        table = _vertical(table, profile)
        rows = table["rows"]
        options = configured.get(index, {})
        inferred = []
        for offset, row in enumerate(rows[:20]):
            keys = [_key(label) for label in row]
            detected_kind = _kind(keys, table["name"], profile)
            score = sum(key in ALIASES.get(detected_kind, {}) for key in keys)
            inferred.append((detected_kind, offset, score))
        known = [entry for entry in inferred if entry[0] != "unknown"]
        kind, header, _ = max(known, key=lambda candidate: (candidate[2], -candidate[1])) if known else ("unknown", 0, 0)
        kind = options.get("kind") or kind
        header = header if options.get("header") is None else options["header"]
        if header >= len(rows):
            raise FileIntakeError("表头位置超出表格范围。")
        headers = rows[header]
        manual = {item["column"]: item["field"] for item in (options.get("columns") or [])}
        if len(manual) != len(options.get("columns") or []) or any(
            column >= len(headers) or field is not None and field not in FIELDS.get(kind, {})
            for column, field in manual.items()
        ):
            raise FileIntakeError("列位置或目标字段无效。")
        columns = _columns(headers, kind, table.get("ocr", False), manual) if kind in FIELDS else [
            {"index": col, "label": label, "field": None, "method": "unmapped", "candidates": []}
            for col, label in enumerate(headers)
        ]
        records = []
        for row, position in zip(rows[header + 1:], table["positions"][header + 1:]):
            if [_key(cell) for cell in row[:len(headers)]] == [_key(label) for label in headers]:
                continue
            fields = {}
            for column in columns:
                col = column["index"]
                field = column["field"]
                if field and col < len(row) and row[col]:
                    line = table["pair_lines"][col] if "pair_lines" in table else position
                    fields[field] = {"value": row[col], "line": line, "column": 2 if table.get("vertical") else col + 1}
            if fields:
                records.append({"line": position, "fields": fields})
        sections.append({"index": index, "name": table["name"], "kind": kind, "header": header,
                         "positions": table["positions"], "columns": columns, "records": records, "ocr": table.get("ocr", False)})
        if any(column["candidates"] and not column["field"] for column in columns):
            issues.append(f"{table['name']} 有待确认的列，可在字段映射中选择。")
        transit = next((col for col, label in enumerate(headers) if _key(label) in IN_TRANSIT), None)
        if transit is not None and kind == "stock":
            issues.append(f"{table['name']} 含在途量，库存表单仅接受账面库存，未将两者合并。")
            first = next(((row[transit], line) for row, line in zip(rows[header + 1:], table["positions"][header + 1:])
                          if transit < len(row) and re.fullmatch(r"[\d,，]+", row[transit])), None)
            if first:
                value, line = first
                highlights.append({"text": f"在途量样例 {value}", "source": f"{table['name']} · 第 {line} 行"})
        if kind == "stock" and not any("on_hand" in row["fields"] for row in records):
            issues.append(f"{table['name']} 缺少可确认的账面库存。")
        if kind == "unknown":
            issues.append(f"{table['name']} 未能判断表格用途，可在字段映射中指定类型和表头。")
        if kind == "sales":
            _sales_notes(table["name"], records, highlights, issues)
        if records:
            highlights.append({"text": f"识别 {len(records)} 条{'商品' if kind == 'product' else '库存' if kind == 'stock' else '销量'}记录",
                               "source": table["name"]})
    if not sections:
        highlights = [
            {"text": line.strip()[:160], "source": f"{chunk['label']} · 第 {number} 行"}
            for chunk in source["chunks"][:4]
            for number, line in enumerate(chunk["text"].splitlines()[:3], 1) if line.strip()
        ][:5]
        issues.append("未找到可直接填入的结构化字段，可核对原文要点。")
    detected = list(dict.fromkeys(section["kind"] for section in sections if section["kind"] != "unknown"))
    return {"source": source, "kinds": detected or ["document"], "sections": sections, "highlights": highlights, "proposals": {},
            "issues": issues, "ai_status": "not_requested"}
