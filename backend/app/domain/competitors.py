"""竞品域纯业务：字段归一化、价差计算、演示示例、模型抽取与分析的清洗。

演示路径完全离线；真实路径复用 agents.client 的提示词与模型调用。本模块不写仓储、不写文件。
"""
from __future__ import annotations

import json
import re
from decimal import Decimal, InvalidOperation
from typing import Optional
from urllib.parse import urlsplit

from ..agents import call_llm_messages, load_prompt

CURRENCIES: tuple[str, ...] = ("USD", "EUR", "GBP", "JPY", "CAD", "AUD", "CNY", "HKD")
MAX_NAME = 100
MAX_TEXT = 240
MAX_URL = 2048
MIN_COMPETITORS = 1
MAX_COMPETITORS = 4

EXTRACT_HTML_LIMIT = 60000
MAX_CAVEATS = 8
EVIDENCE_FIELDS = ("quote", "specs", "selling_points")
# 报告上下文预算：把四段正文作为一个整体裁剪，避免一次性塞满模型上下文。
REPORT_CONTEXT_BUDGET = 6000
REPORT_SECTION_CAP = 2500
REPORT_SECTION_KEYS = ("insight", "listing", "compliance", "quality")
_SUMMARY_PREFIX = re.compile(r'\s*(?:```(?:json)?\s*)?\{\s*"summary"\s*:\s*"', re.IGNORECASE)
_JSON_STRING_PART = re.compile(r'(?:[^"\\\x00-\x1f]|\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4}))*')
_HIGH_SURROGATE = re.compile(r'(?:\\u[dD][89aAbB][0-9a-fA-F]{2})$')


class FieldValidationError(ValueError):
    """字段级校验失败；HTTP 层据此回 400 并回填 details.field。"""

    def __init__(self, field: str, message: str):
        super().__init__(message)
        self.field = field
        self.message = message


def _clean_text(value: object) -> Optional[str]:
    if not isinstance(value, str):
        return None
    text = value.strip()
    return text or None


def _truncate(text: Optional[str], limit: int) -> Optional[str]:
    return text[:limit] if text else None


def _normalize_url(value: object, prefix: str = "") -> Optional[str]:
    if value is None:
        return None
    if not isinstance(value, str):
        raise FieldValidationError(prefix + "source_url", "来源链接格式不正确")
    url = value.strip()
    if not url:
        return None
    if len(url) > MAX_URL:
        raise FieldValidationError(prefix + "source_url", f"来源链接不能超过 {MAX_URL} 字符")
    parsed = urlsplit(url)
    if parsed.scheme.lower() not in ("http", "https") or not parsed.hostname:
        raise FieldValidationError(prefix + "source_url", "来源链接必须是 HTTP 或 HTTPS 链接")
    return url


def normalize_quote(raw: object, prefix: str = "") -> Optional[dict]:
    """归一化报价：缺失返回 None，格式不符 raise FieldValidationError。"""
    if raw is None or (isinstance(raw, str) and not raw.strip()):
        return None
    if not isinstance(raw, dict):
        raise FieldValidationError(prefix + "quote", "报价格式不正确")
    amount = raw.get("amount_minor")
    if isinstance(amount, bool) or not isinstance(amount, int) or amount < 0:
        raise FieldValidationError(prefix + "quote", "报价金额必须是非负整数（最小货币单位）")
    currency = raw.get("currency")
    code = currency.strip().upper() if isinstance(currency, str) else ""
    if code not in CURRENCIES:
        raise FieldValidationError(prefix + "quote", "币种不在支持范围内")
    return {"amount_minor": amount, "currency": code}


def normalize_product(raw: dict, prefix: str = "") -> dict:
    """按录入路径归一化产品字段：超长文本报错（模型抽取路径走 normalize_extracted 截断）。"""
    data = raw if isinstance(raw, dict) else {}
    name = _clean_text(data.get("name")) or ""
    if not name:
        raise FieldValidationError(prefix + "name", "请填写产品名称")
    if len(name) > MAX_NAME:
        raise FieldValidationError(prefix + "name", f"产品名称不能超过 {MAX_NAME} 字")
    specs = _clean_text(data.get("specs"))
    if specs and len(specs) > MAX_TEXT:
        raise FieldValidationError(prefix + "specs", f"产品参数不能超过 {MAX_TEXT} 字")
    points = _clean_text(data.get("selling_points"))
    if points and len(points) > MAX_TEXT:
        raise FieldValidationError(prefix + "selling_points", f"核心卖点不能超过 {MAX_TEXT} 字")
    return {
        "name": name,
        "quote": normalize_quote(data.get("quote"), prefix),
        "specs": specs,
        "selling_points": points,
        "source_url": _normalize_url(data.get("source_url"), prefix),
    }


def compute_price_difference(own_quote: Optional[dict], competitor_quote: Optional[dict]) -> dict:
    """价差以最小货币单位计，正整数表示自家更便宜。"""
    own_amount = own_quote.get("amount_minor") if isinstance(own_quote, dict) else None
    comp_amount = competitor_quote.get("amount_minor") if isinstance(competitor_quote, dict) else None
    if not isinstance(own_amount, int) or not isinstance(comp_amount, int):
        return {"status": "missing_quote", "delta_minor": None}
    if own_quote.get("currency") != competitor_quote.get("currency"):
        return {"status": "currency_mismatch", "delta_minor": None}
    return {"status": "comparable", "delta_minor": comp_amount - own_amount}


def build_comparisons(own: dict, competitors: list[dict]) -> list[dict]:
    own_quote = own.get("quote") if isinstance(own, dict) else None
    comparisons = []
    for item in competitors or []:
        competitor = item if isinstance(item, dict) else {}
        comparisons.append(
            {
                "competitor": competitor,
                "price_difference": compute_price_difference(own_quote, competitor.get("quote")),
            }
        )
    return comparisons


def trim_report_sections(
    sections: dict,
    budget: int = REPORT_CONTEXT_BUDGET,
    cap: int = REPORT_SECTION_CAP,
) -> dict:
    """按总预算裁剪报告正文：仅对有内容的段均分预算，且每段不超过 cap。

    结果总长度不超过 budget，保证四段正文不会一起挤爆模型上下文；空段保持空串。
    """
    source = {key: str((sections or {}).get(key) or "") for key in REPORT_SECTION_KEYS}
    filled = [key for key in REPORT_SECTION_KEYS if source[key]]
    if not filled:
        return source
    per_section = min(max(1, budget // len(filled)), cap)
    return {key: (value[:per_section] if value else "") for key, value in source.items()}


_DEMO_PRODUCT = {
    "name": "示例竞品：304 不锈钢保温杯 500ml",
    "quote": {"amount_minor": 1599, "currency": "USD"},
    "specs": "容量 500ml；304 不锈钢内胆；保温 12 小时",
    "selling_points": "单手开盖，杯口防漏，适合通勤与户外",
}


def demo_product(url: str) -> dict:
    return {
        "name": _DEMO_PRODUCT["name"],
        "quote": dict(_DEMO_PRODUCT["quote"]),
        "specs": _DEMO_PRODUCT["specs"],
        "selling_points": _DEMO_PRODUCT["selling_points"],
        "source_url": url,
    }


def _product_evidence(product: dict, index: int) -> list[dict]:
    if not isinstance(product, dict):
        return []
    return [
        {"product_index": index, "field": field}
        for field in EVIDENCE_FIELDS
        if product.get(field) is not None
    ]


def demo_analysis(own: dict, competitors: list[dict]) -> dict:
    own_product = own if isinstance(own, dict) else {}
    competitor_list = [item for item in (competitors or []) if isinstance(item, dict)]
    own_name = own_product.get("name") or "自家产品"
    own_evidence = _product_evidence(own_product, 0)

    if competitor_list:
        first = competitor_list[0]
        competitor_name = first.get("name") or "竞品"
        opportunity_evidence = _product_evidence(first, 1) or own_evidence
        summary = (
            f"「{own_name}」已与「{competitor_name}」等 {len(competitor_list)} 个竞品对比："
            "两边在规格与卖点上都有可直接对标的点，建议先统一币种核算价差，再挑一处差异做页面主图与五点描述。"
        )
        opportunity_detail = f"对照「{competitor_name}」的规格与卖点，可把自身更突出的参数前置到标题与首图。"
    else:
        opportunity_evidence = own_evidence
        summary = (
            f"「{own_name}」暂无竞品数据，以下为基于自身信息的初步判断，补充竞品后可得到更有针对性的结论。"
        )
        opportunity_detail = "补充 1–4 个竞品的价格与规格，才能判断自身处在价格带的哪一端。"

    return {
        "summary": summary,
        "strengths": [
            {
                "title": "自身信息已可直接用于对标",
                "detail": f"「{own_name}」的报价、规格与卖点已录入，可据此与竞品逐项比对。",
                "evidence": own_evidence,
            }
        ],
        "opportunities": [
            {"title": "从差异点切入主图与描述", "detail": opportunity_detail, "evidence": opportunity_evidence}
        ],
        "caveats": ["演示模式：以上结论由示例规则生成，未调用模型；价格与参数请以商品页为准并人工核实。"],
    }


def _strip_json_fence(text: str) -> str:
    stripped = text.strip()
    if not stripped.startswith("```"):
        return stripped
    lines = stripped.split("\n")[1:]
    if lines and lines[-1].strip() == "```":
        lines = lines[:-1]
    return "\n".join(lines).strip()


def parse_model_json(text: str) -> dict:
    body = _strip_json_fence(str(text or ""))
    try:
        data = json.loads(body)
    except (json.JSONDecodeError, TypeError) as exc:
        raise ValueError("模型返回的不是合法 JSON") from exc
    if not isinstance(data, dict):
        raise ValueError("模型返回的 JSON 不是对象")
    return data


def _clean_evidence(items: object, products: list[dict]) -> list[dict]:
    result: list[dict] = []
    seen: set[tuple[int, str]] = set()
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        index = item.get("product_index")
        field = item.get("field")
        if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(products):
            continue
        if field not in EVIDENCE_FIELDS:
            continue
        product = products[index]
        if product.get(field) is None:
            continue
        key = (index, field)
        if key in seen:
            continue
        seen.add(key)
        result.append({"product_index": index, "field": field})
    return result


def _normalize_findings(items: object, products: list[dict]) -> list[dict]:
    result = []
    for item in items if isinstance(items, list) else []:
        if not isinstance(item, dict):
            continue
        title = _clean_text(item.get("title"))
        detail = _clean_text(item.get("detail"))
        if not title or not detail:
            continue
        evidence = _clean_evidence(item.get("evidence"), products)
        if not evidence:
            continue
        result.append({"title": title, "detail": detail, "evidence": evidence})
    return result


def _normalize_caveats(items: object) -> list[str]:
    result: list[str] = []
    for item in items if isinstance(items, list) else []:
        text = _clean_text(item)
        if not text:
            continue
        result.append(text)
        if len(result) >= MAX_CAVEATS:
            break
    return result


def normalize_analysis(raw: dict, products: list[dict]) -> dict:
    """清洗模型分析：products[0] 为自家、其后为竞品；证据越界或无值的项一律剔除。"""
    data = raw if isinstance(raw, dict) else {}
    summary = _clean_text(data.get("summary"))
    if not summary:
        raise ValueError("模型返回的分析缺少摘要")
    product_list = [item if isinstance(item, dict) else {} for item in (products or [])]
    return {
        "summary": summary,
        "strengths": _normalize_findings(data.get("strengths"), product_list),
        "opportunities": _normalize_findings(data.get("opportunities"), product_list),
        "caveats": _normalize_caveats(data.get("caveats")),
    }


def normalize_extracted(raw: dict, url: str) -> dict:
    """模型抽取产物容错：名称缺失报错，超长截断，报价不合法置 None。"""
    data = raw if isinstance(raw, dict) else {}
    name = _clean_text(data.get("name"))
    if not name:
        raise FieldValidationError("name", "页面没有可识别的商品名称")
    try:
        quote = normalize_quote(data.get("quote"))
    except FieldValidationError:
        quote = None
    return {
        "name": name[:MAX_NAME],
        "quote": quote,
        "specs": _truncate(_clean_text(data.get("specs")), MAX_TEXT),
        "selling_points": _truncate(_clean_text(data.get("selling_points")), MAX_TEXT),
        "source_url": str(url or ""),
    }


def extract_product(html: str, url: str, cfg=None) -> dict:
    text_html = str(html or "")
    structured = parse_structured_quote(text_html)
    messages = [
        {"role": "system", "content": load_prompt("competitor_extract")},
        {"role": "user", "content": text_html[:EXTRACT_HTML_LIMIT]},
    ]
    text = call_llm_messages(messages, temperature=0, cfg=cfg)
    product = normalize_extracted(parse_model_json(text), url)
    if structured and _structured_matches(product, structured):
        try:
            product["quote"] = normalize_quote(
                {"amount_minor": structured["amount_minor"], "currency": structured["currency"]}
            )
        except FieldValidationError:
            product["quote"] = None
    return product


# ---------- 结构化报价预解析（M30：模型输入截断前解析公开结构化价格） ----------

# JPY 无小数位；其余支持币种按两位小数定点换算
_ZERO_DECIMAL_CURRENCIES = frozenset({"JPY"})
_JSONLD_SCRIPT = re.compile(
    r"<script\b[^>]*type\s*=\s*[\"']application/ld\+json[\"'][^>]*>(.*?)</script>",
    re.IGNORECASE | re.DOTALL,
)
_META_TAG = re.compile(r"<meta\b[^>]*>", re.IGNORECASE)
_ATTR = re.compile(r"([a-zA-Z:_-]+)\s*=\s*(\"([^\"]*)\"|'([^']*)'|([^\s\"'>]+))")
_META_PRICE_KEYS = frozenset({"product:price:amount", "og:price:amount"})
_META_CURRENCY_KEYS = frozenset({"product:price:currency", "og:price:currency"})


def _type_names(value: object) -> set[str]:
    if isinstance(value, str):
        return {value}
    if isinstance(value, list):
        return {item for item in value if isinstance(item, str)}
    return set()


def _jsonld_products(html: str) -> list[dict]:
    """收集全部 JSON-LD 中 @type 含 Product 的节点（@graph 展开一层列表嵌套）。"""
    products: list[dict] = []
    for block in _JSONLD_SCRIPT.findall(html or ""):
        try:
            data = json.loads(block.strip())
        except (json.JSONDecodeError, ValueError):
            continue
        queue = list(data if isinstance(data, list) else [data])
        while queue:
            node = queue.pop(0)
            if not isinstance(node, dict):
                continue
            graph = node.get("@graph")
            if isinstance(graph, list):
                queue.extend(item for item in graph if isinstance(item, dict))
            if "Product" in _type_names(node.get("@type")):
                products.append(node)
    return products


def _parse_money(price_text: object, currency: str) -> Optional[tuple[int, str]]:
    """固定价文本 → (amount_minor, currency)；非固定数、负数、超精度返回 None。

    JPY 无小数位（出现小数视为不可靠），其余支持币种两位小数；合法零值返回 (0, currency)。
    """
    if isinstance(price_text, bool) or not isinstance(price_text, (str, int, float)):
        return None
    text = str(price_text).strip().replace(",", "")
    if not text:
        return None
    try:
        value = Decimal(text)
    except InvalidOperation:
        return None
    if not value.is_finite() or value < 0:
        return None
    minor = value.scaleb(0 if currency in _ZERO_DECIMAL_CURRENCIES else 2)
    if minor != minor.to_integral_value():
        return None
    return int(minor), currency


def _fixed_offer_price(offers: object) -> Optional[tuple[int, str]]:
    """从 offers 提取唯一固定售价；区间、划线占位、隐藏售价、坏币种或多变体不一致返回 None。

    Offer.price 是 schema.org 定义的当前实际售价（可验证），优先于其内部 priceSpecification 划线价。
    """
    offer_list = [offers] if isinstance(offers, dict) else (offers if isinstance(offers, list) else [])
    prices: set[tuple[int, str]] = set()
    for offer in offer_list:
        if not isinstance(offer, dict):
            return None
        type_names = _type_names(offer.get("@type"))
        if "AggregateOffer" in type_names or "lowPrice" in offer or "highPrice" in offer:
            return None
        currency_raw = offer.get("priceCurrency")
        currency = currency_raw.strip().upper() if isinstance(currency_raw, str) else ""
        if currency not in CURRENCIES:
            return None
        price = _parse_money(offer.get("price"), currency)
        if price is None:
            return None
        prices.add(price)
    if len(prices) != 1:
        return None
    return next(iter(prices))


def _meta_attrs(tag: str) -> dict[str, str]:
    attrs: dict[str, str] = {}
    for match in _ATTR.finditer(tag):
        key = match.group(1).lower()
        value = match.group(3) or match.group(4) or match.group(5) or ""
        attrs[key] = value
    return attrs


def _meta_price(html: str) -> Optional[tuple[int, str]]:
    """成对价格元标签（product:price:amount / og:price:amount + 对应 currency）。

    页面级成对出现才可用：缺币种、币种不支持或金额不可解析返回 None。
    """
    amount = currency = None
    for tag in _META_TAG.findall(html or ""):
        attrs = _meta_attrs(tag)
        key = attrs.get("property") or attrs.get("itemprop") or ""
        content = attrs.get("content")
        if key in _META_PRICE_KEYS and content is not None:
            amount = content
        elif key in _META_CURRENCY_KEYS and content is not None:
            currency = content.strip().upper()
    if amount is None or not currency or currency not in CURRENCIES:
        return None
    return _parse_money(amount, currency)


def parse_structured_quote(html: str) -> Optional[dict]:
    """模型输入截断前，从安全抓取器的完整响应解析公开结构化价格。

    JSON-LD Product.offers 优先，无有效 JSON-LD 报价时用成对价格元标签兜底。
    只在能唯一确定同一商品同一变体的固定实际售价时返回
    {"amount_minor", "currency", "name"}；区间价、划线价、券后条件价、变体未确定、
    隐藏售价或未支持币种一律返回 None（quote: null，不猜测）。
    """
    source = html or ""
    candidates: list[tuple[int, str]] = []
    name = ""
    for node in _jsonld_products(source):
        product_name = node.get("name")
        if isinstance(product_name, str) and product_name.strip():
            name = product_name.strip()
        price = _fixed_offer_price(node.get("offers"))
        if price is None:
            return None
        candidates.append(price)
    if candidates:
        if len(set(candidates)) != 1:
            return None
        amount_minor, currency = candidates[0]
        return {"amount_minor": amount_minor, "currency": currency, "name": name}
    meta_price = _meta_price(source)
    if meta_price is None:
        return None
    return {"amount_minor": meta_price[0], "currency": meta_price[1], "name": ""}


def _structured_matches(product: dict, structured: dict) -> bool:
    """结构化报价须指向同一商品：JSON-LD 带商品名时与模型抽取名归一化一致（任一方未知则兼容）。"""
    name = structured.get("name")
    if not name:
        return True
    extracted = str(product.get("name") or "").strip().casefold()
    return extracted == name.strip().casefold()


def analysis_messages(own: dict, competitors: list[dict], report_context: dict | None = None):
    products = [
        own if isinstance(own, dict) else {},
        *[item if isinstance(item, dict) else {} for item in (competitors or [])],
    ]
    data = products if report_context is None else {"products": products, "report_context": report_context}
    messages = [
        {"role": "system", "content": load_prompt("competitor_analysis")},
        {"role": "user", "content": json.dumps(data, ensure_ascii=False)},
    ]
    return messages, products


def summary_preview(text: str) -> str:
    """Decode complete JSON string units from the first field of a partial model response."""
    prefix = _SUMMARY_PREFIX.match(text)
    if prefix is None:
        return ""
    span = _JSON_STRING_PART.match(text, prefix.end())
    raw = _HIGH_SURROGATE.sub("", span.group())
    value = json.loads('"' + raw + '"')
    return value.encode("utf-8", errors="replace").decode("utf-8").lstrip()


def analyze_products(own: dict, competitors: list[dict], cfg=None, report_context: dict | None = None) -> dict:
    messages, products = analysis_messages(own, competitors, report_context)
    text = call_llm_messages(messages, temperature=0.3, cfg=cfg)
    return normalize_analysis(parse_model_json(text), products)
