"""证书核验领域层（M15 第2轮）：字段校验、识别结果归一与首版查询结论。

合规底线：
- 首版不接真实官方查询接口；未接入一律 ``unverified`` / ``unknown``，并在摘要说明。
- 未查到记录不得推断为伪造；本模块不会产出 ``mismatch``。
- 只保留可验证的证面字段，日期必须是真实日历日期。
"""
from __future__ import annotations

from datetime import datetime

SCHEMES = ("fcc", "ul", "ccc", "ce", "rohs", "management", "other")
MATCHES = ("matched", "mismatch", "not_found", "unverified")
VALIDITIES = ("active", "expired", "suspended", "revoked", "not_yet_valid", "unknown")
OUTCOMES = ("consistent", "inconsistent", "inconclusive")
CHECKED_FIELDS = ("number", "holder", "model_scope", "validity")
CERT_FIELDS = ("scheme", "number", "issuer", "holder", "model", "issued_on", "expires_on")

MAX_NUMBER = 120
MAX_ISSUER = 160
MAX_HOLDER = 160
MAX_MODEL = 240
MAX_SOURCE_URL = 2048
MAX_NOTE = 1000

SCHEME_LABELS = {
    "fcc": "FCC",
    "ul": "UL",
    "ccc": "CCC",
    "ce": "CE",
    "rohs": "RoHS",
    "management": "管理体系认证",
    "other": "其他认证",
}

# 各认证体系的官方人工查询入口。M19 实测：FCC / CCC 官方查询站点启用反爬
# （apps.fcc.gov 被 Akamai 直接 403，CNCA 返回 JS 挑战 521），脚本无法自动化访问，
# 因此 sources 只给官方人工核验入口，绝不接入或编造自动查询结果。
OFFICIAL_SOURCES: dict[str, tuple[dict, ...]] = {
    "fcc": (
        {"title": "FCC ID Search", "url": "https://www.fcc.gov/oet/ea/fccid"},
    ),
    "ul": (
        {"title": "UL Product iQ 证书数据库", "url": "https://www.ul.com/software/product-sourcing-and-certifications-database"},
    ),
    "ccc": (
        {"title": "国家认监委 CCC 证书查询", "url": "https://cx.cnca.cn/CertECloud/index/index/page"},
    ),
    "ce": (
        {
            "title": "欧盟 CE 标志指引",
            "url": "https://europa.eu/youreurope/business/product-rules-compliance/general-product-compliance/ce-marking/index_en.htm",
        },
        {
            "title": "欧盟公告机构目录",
            "url": "https://single-market-economy.ec.europa.eu/single-market/goods/building-blocks/notified-bodies_en",
        },
    ),
    "rohs": (
        {"title": "欧盟 RoHS 指令指引", "url": "https://environment.ec.europa.eu/topics/waste-and-recycling/rohs-directive_en"},
    ),
    "management": (
        {
            "title": "IAF CertSearch 证书核验",
            "url": "https://support.iafcertsearch.org/verifiers/getting-started/certificate-verification-guide",
        },
    ),
    "other": (),
}


class CertificateValidationError(ValueError):
    """字段校验失败，details 为字段路径 -> 中文原因。"""

    def __init__(self, details: dict[str, str]):
        self.details = details
        super().__init__("证书字段不合法")


def _clean(value, limit: int, field: str, details: dict[str, str]) -> str:
    text = str(value or "").strip()
    if len(text) > limit:
        details[field] = f"{field} 不能超过 {limit} 字符"
    return text


def _valid_date(text: str) -> bool:
    try:
        datetime.strptime(text, "%Y-%m-%d")
        return True
    except ValueError:
        return False


def normalize_certificate(payload: dict, require_number: bool = False) -> dict:
    """校验并归一化证书字段；保留编号前导零与有效连字符（仅去首尾空白）。"""
    details: dict[str, str] = {}
    scheme = str(payload.get("scheme") or "other").strip()
    if scheme not in SCHEMES:
        details["certificate.scheme"] = "scheme 取值不合法"
        scheme = "other"
    number = _clean(payload.get("number"), MAX_NUMBER, "certificate.number", details)
    issuer = _clean(payload.get("issuer"), MAX_ISSUER, "certificate.issuer", details)
    holder = _clean(payload.get("holder"), MAX_HOLDER, "certificate.holder", details)
    model = _clean(payload.get("model"), MAX_MODEL, "certificate.model", details)
    issued_on = str(payload.get("issued_on") or "").strip()
    expires_on = str(payload.get("expires_on") or "").strip()
    if issued_on and not _valid_date(issued_on):
        details["certificate.issued_on"] = "issued_on 需为 YYYY-MM-DD 真实日期"
    if expires_on and not _valid_date(expires_on):
        details["certificate.expires_on"] = "expires_on 需为 YYYY-MM-DD 真实日期"
    if require_number and not number:
        details["certificate.number"] = "请填写证书编号"
    if details:
        raise CertificateValidationError(details)
    return {
        "scheme": scheme,
        "number": number,
        "issuer": issuer,
        "holder": holder,
        "model": model,
        "issued_on": issued_on,
        "expires_on": expires_on,
    }


def normalize_outcome(value: str) -> str:
    outcome = str(value or "").strip()
    if outcome not in OUTCOMES:
        raise CertificateValidationError({"outcome": "outcome 取值不合法"})
    return outcome


def normalize_checked_fields(values) -> list:
    """checked_fields 只能是 number/holder/model_scope/validity，去重保序。"""
    if not isinstance(values, list):
        raise CertificateValidationError({"checked_fields": "checked_fields 必须是数组"})
    result: list = []
    for value in values:
        name = str(value or "").strip()
        if name not in CHECKED_FIELDS:
            raise CertificateValidationError({"checked_fields": f"不支持的核对字段：{name}"})
        if name not in result:
            result.append(name)
    return result


def validate_source_url(value: str) -> str:
    """允许空串；非空时必须是无凭据的 HTTPS 链接且 ≤2048。"""
    from urllib.parse import urlsplit

    text = str(value or "").strip()
    if not text:
        return ""
    if len(text) > MAX_SOURCE_URL:
        raise CertificateValidationError({"source_url": f"source_url 不能超过 {MAX_SOURCE_URL} 字符"})
    parts = urlsplit(text)
    if parts.scheme.lower() != "https":
        raise CertificateValidationError({"source_url": "source_url 必须使用 https"})
    if not parts.hostname:
        raise CertificateValidationError({"source_url": "source_url 缺少主机名"})
    if parts.username or parts.password:
        raise CertificateValidationError({"source_url": "source_url 不能包含用户凭据"})
    return text


def validate_note(value: str) -> str:
    text = str(value or "").strip()
    if len(text) > MAX_NOTE:
        raise CertificateValidationError({"note": f"note 不能超过 {MAX_NOTE} 字符"})
    return text


def normalize_recognition(raw: dict, demo: bool = False) -> dict:
    """把模型/演示输出归一为 {fields, uncertain, warnings, demo}。"""
    raw = raw or {}
    fields_raw = raw.get("fields") if isinstance(raw.get("fields"), dict) else {}
    fields: dict = {}
    uncertain: list = []

    scheme = str(fields_raw.get("scheme") or "").strip()
    if scheme in SCHEMES:
        fields["scheme"] = scheme
    elif scheme:
        fields["scheme"] = "other"
        uncertain.append("scheme")

    for key, limit in (("number", MAX_NUMBER), ("issuer", MAX_ISSUER), ("holder", MAX_HOLDER), ("model", MAX_MODEL)):
        text = str(fields_raw.get(key) or "").strip()
        if text:
            fields[key] = text[:limit]

    for key in ("issued_on", "expires_on"):
        text = str(fields_raw.get(key) or "").strip()
        if not text:
            continue
        if _valid_date(text):
            fields[key] = text
        else:
            uncertain.append(key)

    for name in raw.get("uncertain") or []:
        name = str(name or "").strip()
        if name in CERT_FIELDS and name not in uncertain:
            uncertain.append(name)

    warnings = [
        str(item).strip()
        for item in (raw.get("warnings") or [])
        if str(item).strip()
    ][:10]
    return {"fields": fields, "uncertain": uncertain, "warnings": warnings, "demo": bool(demo)}


def demo_recognition() -> dict:
    """演示识别：给出可展示的示例字段，并明确 uncertain 与 warnings。"""
    return {
        "fields": {
            "scheme": "other",
            "number": "DEMO-CERT-0001",
            "issuer": "演示签发机构",
            "holder": "演示持有人",
            "model": "演示型号",
        },
        "uncertain": ["number", "holder", "issued_on", "expires_on"],
        "warnings": ["演示模式：识别结果为示例，请以证面信息为准并人工核对"],
        "demo": True,
    }


def official_sources(scheme: str) -> list:
    """返回该认证体系的官方人工查询入口（每次新副本，避免调用方改动共享常量）。

    M19 实测：FCC / CCC 官方查询站点启用反爬，脚本无法自动化访问，故本版只提供
    官方人工核验入口，不接入自动查询，也不编造任何查询结果。
    """
    return [dict(item) for item in OFFICIAL_SOURCES.get(scheme, ())]


def unverified_summary(scheme: str) -> str:
    """统一结论摘要：明确未自动核实，引导到官方平台人工核验，避免误导为伪造。"""
    label = SCHEME_LABELS.get(scheme, "该认证体系")
    if scheme == "fcc":
        return f"{label}：暂未接入官方查询，请到 FCC 官网人工核验；未查到记录不代表伪造。"
    return f"{label}：该体系需人工核验，请到官方平台查询；未查到记录不代表伪造。"


def query_official(scheme: str, fields: dict):
    """官方查询适配点（首版未接入）。

    FCC/UL/CCC 等均需授权、验证码或登录，首版不发起真实查询，返回 None 表示不可核实。
    接入真实来源时应返回 ``{"match":..., "validity":..., "record":..., "sources":[...]}``。
    """
    return None