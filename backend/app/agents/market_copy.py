"""分市场上架文案规则：市场 / 平台 / 语言判定与提示词注入块。

本模块只做确定性规则组装，不调用模型、不做 IO。上架文案 Agent 在调用模型前，
把 ``build_listing_market_brief`` 的输出拼进 user 消息；翻译 Agent 只对
商品上架文案拼 ``build_translation_brief``，其他材料类型不受影响。
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from ..domain import catalog, market_styles


@dataclass(frozen=True)
class MarketProfile:
    """一个市场的文案规则；字段值统一使用中文说明，供提示词注入。"""

    code: str
    title_angle: str
    selling_point_order: tuple[str, ...]
    scenarios: tuple[str, ...]
    wording: tuple[str, ...]
    keywords: tuple[str, ...]
    units: str
    avoid: tuple[str, ...]


@dataclass(frozen=True)
class PlatformProfile:
    """平台写法；与市场规则分别判断。"""

    code: str
    title_rule: str
    bullet_rule: str
    detail_rule: str
    extra_rules: tuple[str, ...]


@dataclass(frozen=True)
class LanguageDecision:
    """目标语言决策：用户指定优先，其次站点默认语言，最后保守回退。"""

    language: str
    source: str
    note: str = ""


@dataclass(frozen=True)
class MarketDecision:
    """市场决策：区分已内置、站点已知但未内置、完全未知三种情况。"""

    market: str
    profile: MarketProfile
    recognized: bool
    note: str = ""


@dataclass(frozen=True)
class PlatformDecision:
    """平台决策：未填写或未识别时回退通用写法。"""

    platform: str
    profile: PlatformProfile
    recognized: bool


MARKET_PROFILES: dict[str, MarketProfile] = {
    "美国": MarketProfile(
        code="美国",
        title_angle="场景 + 可感知结果前置：通勤/健身时防漏、保温，别先铺参数",
        selling_point_order=("防漏", "保温表现", "材质", "便携", "清洁与日常维护"),
        scenarios=("通勤", "健身房", "公路旅行", "办公室"),
        wording=("简洁直接、动作动词优先", "美式拼写 color / lid / insulated / reusable", "少用修饰，先讲能解决什么问题"),
        keywords=("reusable water bottle", "insulated bottle", "leak proof", "commute"),
        units="保留 mL/g；补美制单位必须等值，500 mL = 16.9 US fl oz，280 g = 9.9 oz",
        avoid=("while / whilst 等英式表达", "best / No.1 / 100% / guaranteed", "未确认认证"),
    ),
    "英国": MarketProfile(
        code="英国",
        title_angle="日常与轻户外场景：通勤、散步、短途出行的保温与防漏，语气克制可信",
        selling_point_order=("保温时长", "防漏", "材质", "便携", "清洁与保养"),
        scenarios=("通勤", "短途散步", "短途徒步", "办公室热饮"),
        wording=("英式拼写 colour / whilst / flask", "克制、可信，不照搬美式强促销", "用日常口语而非健身口号"),
        keywords=("thermal flask", "insulated flask", "reusable bottle", "leak proof"),
        units="保留 mL/g；补英制单位必须等值，500 mL = 17.6 UK fl oz，280 g = 9.9 oz",
        avoid=("美式拼写混用", "夸大保温时长", "未确认 UKCA / CE 宣称"),
    ),
    "德国": MarketProfile(
        code="德国",
        title_angle="已确认规格与使用条件前置：容量、双层真空、密封、材质先说清楚",
        selling_point_order=("容量与尺寸", "材质与结构", "密封防漏", "保温表现", "清洁与耐用"),
        scenarios=("Büro", "Pendeln", "Wandern", "Reisen"),
        wording=("sachlich、präzise", "Isolierflasche / doppelwandig / dicht schließend / Edelstahl 316", "不把英语营销词直接塞进德语句子"),
        keywords=("Isolierflasche 500 ml", "Edelstahl 316", "auslaufsicher", "Pendeln"),
        units="只用 mL/g/cm；不做英制换算；温度保留原值并等值括注",
        avoid=("beste / 100 % / garantiert", "未确认 LFGB / CE 宣称", "空泛形容词堆砌"),
    ),
    "日本": MarketProfile(
        code="日本",
        title_angle="具体用途 + 细节安心感：通勤・通学、漏れにくい、持ちやすい",
        selling_point_order=("使用场景", "便携性", "防漏", "保温", "清洁与保养"),
        scenarios=("通勤・通学", "オフィス", "ピクニック", "短時間の外出"),
        wording=("自然简练、礼貌", "保温ボトル / 真空断熱 / 漏れにくい / 316ステンレス", "避免直译中文四字口号"),
        keywords=("保温ボトル 500ml", "通勤 水筒", "真空断熱", "漏れにくい"),
        units="只用 mL/g/cm；不写 oz、inch；容量不写「合」，除非输入明确要求",
        avoid=("最高 / 日本一 / 絶対", "断言式功效", "未确认 PSE 等认证"),
    ),
}

MARKET_ALIASES: dict[str, str] = {
    "美国": "美国",
    "美国站": "美国",
    "美国市场": "美国",
    "us": "美国",
    "usa": "美国",
    "u.s.": "美国",
    "u.s.a.": "美国",
    "united states": "美国",
    "america": "美国",
    "英国": "英国",
    "英国站": "英国",
    "英国市场": "英国",
    "uk": "英国",
    "u.k.": "英国",
    "united kingdom": "英国",
    "great britain": "英国",
    "britain": "英国",
    "england": "英国",
    "德国": "德国",
    "德国站": "德国",
    "德国市场": "德国",
    "de": "德国",
    "germany": "德国",
    "deutschland": "德国",
    "日本": "日本",
    "日本站": "日本",
    "日本市场": "日本",
    "jp": "日本",
    "japan": "日本",
}

PLATFORM_PROFILES: dict[str, PlatformProfile] = {
    "Amazon": PlatformProfile(
        code="Amazon",
        title_rule="可扫描：主关键词 + 已确认规格/用途前置；Amazon 商品名称控制在 75 字符内，后台更严时取更严值；不得全大写",
        bullet_rule="正好 5 条，每条一个利益点 + 一个已确认支撑，每条 ≤125 字符；首条放该市场最强卖点",
        detail_rule="分目标语言分段，补充使用场景与维护方式，不重复五点原句",
        extra_rules=("后台关键词覆盖同义词、场景词、规格词", "不重复品牌名、不堆砌竞品词", "不写未确认认证与促销承诺"),
    ),
    "TikTok Shop": PlatformProfile(
        code="TikTok Shop",
        title_rule="短、口语化，突出一个场景钩子，不堆参数",
        bullet_rule="3–5 个可拍摄短句，每条 3 秒内能讲清一个画面或动作",
        detail_rule="短段落 + 可拍镜头提示，不写无法演示的功效",
        extra_rules=("场景钩子来自输入或合理使用场景", "不虚构用户证言与前后对比", "不写诱导性促销"),
    ),
}

PLATFORM_ALIASES: dict[str, str] = {
    "amazon": "Amazon",
    "亚马逊": "Amazon",
    "amazon us": "Amazon",
    "amazon usa": "Amazon",
    "amazon uk": "Amazon",
    "amazon de": "Amazon",
    "amazon jp": "Amazon",
    "tiktok": "TikTok Shop",
    "tiktok shop": "TikTok Shop",
    "tik tok shop": "TikTok Shop",
    "抖音": "TikTok Shop",
    "抖音小店": "TikTok Shop",
}

CERT_TOKENS: tuple[str, ...] = ("CE", "FCC", "FDA", "LFGB", "RoHS", "UKCA", "PSE", "KC", "RCM", "3C", "UL")
CERT_EVIDENCE = re.compile(
    r"(证书编号|认证编号|检测报告|测试报告|报告号|certificate\s*(no|number)|cert\s*(no|number)|test\s*report|report\s*no)",
    re.IGNORECASE,
)
SALES_RANK = re.compile(r"(销量|best[- ]?selling|no\.?\s*1|排名第一|市场第一|销量第一)", re.IGNORECASE)
WARRANTY = re.compile(r"(终身保修|warranty|lifetime\s*guarantee)", re.IGNORECASE)
WARRANTY_TERM = re.compile(r"(保修期|质保期|warranty\s*period|\d+\s*(年|个月|years?|months?))", re.IGNORECASE)


def _clean(value) -> str:
    """把输入规范成可比较的文本：去首尾空白、合并内部空白。"""
    return " ".join(str(value or "").strip().split())


def _normalize_key(value) -> str:
    """别名匹配用小写键；保留点号（u.s.）与连字符。"""
    return _clean(value).casefold().replace("_", " ")


def normalize_market(market) -> str | None:
    """识别市场别名；能识别返回中文站点名，否则返回 None。"""
    key = _normalize_key(market)
    if not key:
        return None
    if key in MARKET_ALIASES:
        return MARKET_ALIASES[key]
    stripped = re.sub(r"(站|市场|站点)$", "", key)
    if stripped in MARKET_ALIASES:
        return MARKET_ALIASES[stripped]
    return None


def normalize_platform(platform) -> str | None:
    """识别平台别名；能识别返回规范名，否则返回 None。"""
    key = _normalize_key(platform)
    if not key:
        return None
    if key in PLATFORM_ALIASES:
        return PLATFORM_ALIASES[key]
    if key in PLATFORM_PROFILES:
        return key
    return None


def resolve_market(market) -> MarketDecision:
    """解析市场：四个专属市场之外，站点目录中已知的市场走通用规则。"""
    raw = _clean(market)
    normalized = normalize_market(raw)
    if normalized and normalized in MARKET_PROFILES:
        return MarketDecision(raw or normalized, MARKET_PROFILES[normalized], True)

    if raw and raw in catalog.MARKET_DEFAULT_LANGUAGE:
        language = catalog.MARKET_DEFAULT_LANGUAGE[raw]
        note = f"该市场未内置专属规则，按通用规则与站点默认语言 {language} 处理；购买动机待验证"
        return MarketDecision(raw, _generic_profile(language), True, note)

    if raw:
        note = "未识别市场：按通用规则处理，不编造当地购买动机；目标语言待确认"
        return MarketDecision(raw, _generic_profile(""), False, note)

    note = "未提供市场：按通用规则处理，购买动机与用词偏好待确认"
    return MarketDecision("", _generic_profile(""), False, note)


def _generic_profile(language: str) -> MarketProfile:
    """通用市场规则；语言仅用于审阅说明，不写死市场表达。"""
    language_note = language or "未指定语言"
    return MarketProfile(
        code="通用",
        title_angle="用目标语言写清「是什么 + 核心用途 + 已确认规格」，不逐字直译中文口号",
        selling_point_order=("核心功能", "参数与规格", "使用场景", "售后与维护"),
        scenarios=("从输入提取真实使用场景", "不编造当地生活方式"),
        wording=(f"使用{language_note}的自然表达", "短句优先，语气可信", "不套用其他市场的固定口号"),
        keywords=("核心功能词", "使用场景词", "已确认规格词"),
        units="保留输入单位；换算必须等值并保留原值",
        avoid=("绝对化用语", "未确认认证、销量、价格、保修、功效"),
    )


def resolve_platform(platform) -> PlatformDecision:
    """解析平台；未填写或未识别时回退通用写法。"""
    raw = _clean(platform)
    normalized = normalize_platform(raw)
    if normalized and normalized in PLATFORM_PROFILES:
        return PlatformDecision(raw or normalized, PLATFORM_PROFILES[normalized], True)
    generic = PlatformProfile(
        code="通用",
        title_rule="可扫描：核心关键词 + 已确认规格/用途，不堆砌",
        bullet_rule="五点一条一个卖点，每条一个已确认支撑",
        detail_rule="按目标语言分段，补充场景与维护方式",
        extra_rules=("交付前确认平台标题与五点字数限制", "不写未确认认证与促销承诺"),
    )
    return PlatformDecision(raw, generic, False)


def resolve_language(languages, market: str) -> LanguageDecision:
    """语言优先级：用户指定 > 站点默认语言 > 未知市场保守回退 English（标记待确认）。"""
    if isinstance(languages, str):
        items = [languages]
    else:
        items = list(languages or [])
    selected = [_clean(item) for item in items if _clean(item)]
    if selected:
        return LanguageDecision(selected[0], "用户指定", "")

    default = catalog.MARKET_DEFAULT_LANGUAGE.get(_clean(market), "")
    if default:
        return LanguageDecision(default, "站点默认语言", "")
    return LanguageDecision(
        "English",
        "未知市场回退",
        "未指定目标语言且站点无默认语言，暂按 English 生成；审阅备注需写「待确认：目标语言」",
    )


def unverified_claim_flags(info: dict) -> list[str]:
    """找出输入里缺少依据的认证/销量/保修，交给模型写进审阅备注而不是正文。"""
    info = info or {}
    text = " ".join(
        _clean(info.get(field))
        for field in ("selling_points", "params", "product")
        if _clean(info.get(field))
    )
    if not text:
        return []

    flags: list[str] = []
    upper = text.upper()
    has_cert_evidence = bool(CERT_EVIDENCE.search(text))
    for cert in CERT_TOKENS:
        pattern = rf"(?<![A-Z0-9]){re.escape(cert)}(?![A-Z0-9])"
        if re.search(pattern, upper) and not has_cert_evidence:
            flags.append(f"认证「{cert}」缺少证书编号或检测报告依据")
    if SALES_RANK.search(text):
        flags.append("销量或排名缺少可核验来源")
    if WARRANTY.search(text) and not WARRANTY_TERM.search(text):
        flags.append("保修承诺缺少期限或售后政策依据")
    return flags


def _market_label(decision: MarketDecision) -> str:
    """提示词里的市场状态：未填写、未识别、已识别三种说法要区分。"""
    if not decision.market:
        return "未提供（通用规则）"
    if not decision.recognized:
        return "未识别（通用规则）"
    return decision.profile.code


def _field_line(label: str, value) -> str:
    """统一的「标签：值/未提供」格式，避免空字段被模型猜补。"""
    text = _clean(value)
    return f"{label}：{text if text else '未提供'}"


def build_listing_market_brief(info: dict) -> str:
    """生成上架文案的市场/平台/语言约束块，由 localize_listing 注入 user 消息。"""
    info = info or {}
    decision = resolve_market(info.get("market"))
    language = resolve_language(info.get("languages"), decision.market)
    platform = resolve_platform(info.get("platform"))
    profile = decision.profile
    platform_profile = platform.profile

    lines = [
        "===== 分市场文案规则（运行时，务必执行）=====",
        f"市场判断：{decision.market or '未提供'}｜{_market_label(decision)}",
        f"平台判断：{platform.platform or '未提供'}｜{platform_profile.code}",
        f"目标语言：{language.language}（来源：{language.source}）",
        f"标题切入点：{profile.title_angle}",
        "五点顺序：" + " → ".join(profile.selling_point_order),
        "使用场景：" + "、".join(profile.scenarios),
        "市场用词：" + "；".join(profile.wording),
        "市场关键词：" + "、".join(profile.keywords),
        f"单位处理：{profile.units}",
        f"平台标题：{platform_profile.title_rule}",
        f"平台五点：{platform_profile.bullet_rule}",
        f"平台详情：{platform_profile.detail_rule}",
        "平台补充：" + "；".join(platform_profile.extra_rules),
        "事实底线：品牌、型号、SKU、规格、认证编号只照抄输入；单位换算必须等值并保留原值；"
        "销量、价格、保修、功效、认证无依据时不写正文，只放「### 审阅备注」的待确认项。",
        _field_line("已确认规格（原样沿用）", info.get("params")),

    ]

    if decision.note:
        lines.append(f"市场提示：{decision.note}")
    if language.note:
        lines.append(f"语言提示：{language.note}")
    if not platform.recognized:
        lines.append("平台提示：平台未填写或未识别，按通用写法，审阅备注写「待确认：平台标题与五点限制」")
    if not _clean(info.get("selling_points")):
        lines.append("卖点缺失：不得编造卖点；只用已确认参数与商品实际用途组织文案，审阅备注写「待确认：补充核心卖点」")

    flags = unverified_claim_flags(info)
    if flags:
        lines.append("运行时发现的待确认项：" + "；".join(flags) + "。正文不得据此写已通过/已承诺，只放审阅备注。")

    lines.append(
        "输出结构：## 上架文案（<目标语言>）；### 标题；### 五点描述（目标语言正好 5 条）；"
        "### 详情描述；### 后台关键词；### 中文对照（用 #### 标题/五点描述/详情描述/后台关键词）；### 审阅备注。"
    )
    return "\n".join(lines)


def is_listing_doc(doc_type) -> bool:
    """材料类型是否为商品上架文案：决定翻译是否注入本地化/风格指令。"""
    doc = _clean(doc_type)
    return "上架" in doc or "listing" in doc.casefold()


def build_translation_brief(doc_type: str, market, platform, languages, market_style: str = "") -> str:
    """商品上架文案的翻译约束；其他材料类型返回空串，保持原翻译规则。

    M38：``market_style``（benefit/evidence/usage/lifestyle）提供时追加风格段，
    确定开头、卖点顺序和场景侧重；只加段落，不改既有市场/平台/事实约束。
    """
    if not is_listing_doc(doc_type):
        return ""

    decision = resolve_market(market)
    language = resolve_language(languages, decision.market)
    platform_profile = resolve_platform(platform).profile
    profile = decision.profile

    lines = [
        "===== 商品上架文案本地化规则（运行时，务必执行）=====",
        f"市场判断：{decision.market or '未提供'}｜{_market_label(decision)}",
        f"目标语言（用户指定优先）：{language.language}（来源：{language.source}）",
        f"标题切入点：{profile.title_angle}",
        "卖点顺序：" + " → ".join(profile.selling_point_order),
        "使用场景：" + "、".join(profile.scenarios),
        "市场用词：" + "；".join(profile.wording),
        "市场关键词：" + "、".join(profile.keywords),
        f"单位处理：{profile.units}",
        f"平台写法：{platform_profile.title_rule}；{platform_profile.bullet_rule}",
        "本地化边界：这是按目标市场改写，不是逐字直译；型号、规格、认证编号、单位与数字原样保留，"
        "不新增原文没有的卖点、销量、价格、保修、功效或认证。",
        "输出结构：每种目标语言一节 `## <语言>`，节内保留原文段落，后附 `### 中文对照`；"
        "不要合并语言节，不要漏译段落。",
    ]
    if decision.note:
        lines.append(f"市场提示：{decision.note}")
    if language.note:
        lines.append(f"语言提示：{language.note}")
    style_clause = market_styles.copy_style_instruction(_clean(market_style))
    if style_clause:
        lines.append(style_clause)
    return "\n".join(lines)