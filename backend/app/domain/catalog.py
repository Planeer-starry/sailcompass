"""唯一枚举来源：品类 / 平台 / 市场 / 语言 与市场默认语言映射。

枚举文本与现 backend/app/intent.py、frontend/catalog.js 及
prompts/intent.md、prompts/image.md 逐项对齐；提示词占位符经
render_placeholder 渲染为此处文本。
"""
from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Category:
    code: str
    group: str = ""


@dataclass(frozen=True)
class Platform:
    code: str
    group: str
    zh: str


@dataclass(frozen=True)
class Market:
    code: str
    group: str
    default_language: str


@dataclass(frozen=True)
class Language:
    code: str
    zh: str


CATEGORIES: list[Category] = [
    Category("3C电子"),
    Category("家居生活"),
    Category("家具家居"),
    Category("户外运动"),
    Category("户外用品"),
    Category("美妆个护"),
    Category("母婴玩具"),
    Category("医疗器械"),
    Category("宠物用品"),
    Category("服饰鞋包"),
    Category("服装鞋帽"),
    Category("皮具箱包"),
    Category("食品饮料"),
    Category("汽车用品"),
    Category("汽车配件"),
    Category("五金工具"),
    Category("办公文具"),
    Category("珠宝饰品"),
    Category("运动健身"),
    Category("园艺工具"),
    Category("其他"),
]

PLATFORMS: list[Platform] = [
    Platform("Amazon", "主流平台", "亚马逊"),
    Platform("TikTok Shop", "主流平台", "抖音"),
    Platform("Shopee", "主流平台", "虾皮"),
    Platform("Temu", "主流平台", "拼多多跨境"),
    Platform("AliExpress", "主流平台", "速卖通"),
    Platform("eBay", "主流平台", "易贝"),
    Platform("Walmart", "主流平台", "沃尔玛"),
    Platform("Lazada", "区域平台", "Lazada"),
    Platform("Mercado Libre", "区域平台", "美客多"),
    Platform("Rakuten", "区域平台", "乐天"),
    Platform("Coupang", "区域平台", "酷澎"),
    Platform("独立站", "自建渠道", "独立站"),
    Platform("其他", "其他", "其他"),
]

# 市场 → 默认语言（迁自 intent.py 的 _MARKET_DEFAULT_LANG，刻意逐项保持一致）
MARKET_DEFAULT_LANGUAGE: dict[str, str] = {
    "美国": "English", "加拿大": "English", "英国": "English", "澳大利亚": "English",
    "新西兰": "English", "新加坡": "English", "菲律宾": "English", "印度": "English",
    "德国": "Deutsch", "法国": "Français", "意大利": "Italiano",
    "西班牙": "Español", "墨西哥": "Español", "荷兰": "Nederlands", "波兰": "Polski",
    "日本": "日本語", "韩国": "한국어", "沙特阿拉伯": "العربية", "阿联酋": "العربية",
    "泰国": "ไทย", "越南": "Tiếng Việt", "印度尼西亚": "Bahasa Indonesia",
    "马来西亚": "Bahasa Melayu", "巴西": "Português", "土耳其": "Türkçe",
    "埃及": "العربية", "摩洛哥": "العربية", "秘鲁": "Español", "阿根廷": "Español",
    "巴基斯坦": "اردو", "孟加拉国": "বাংলা", "俄罗斯": "Русский", "乌克兰": "Українська",
    "瑞典": "Svenska", "以色列": "עברית",
}

# (市场, 分组)：顺序严格沿用 v5.1 intent.py MARKETS 的原始顺序，分组仅作标签
_MARKET_GROUPS: list[tuple[str, str]] = [
    ("美国", "北美"), ("加拿大", "北美"), ("墨西哥", "北美"),
    ("英国", "欧洲"), ("德国", "欧洲"), ("法国", "欧洲"), ("意大利", "欧洲"),
    ("西班牙", "欧洲"), ("荷兰", "欧洲"), ("波兰", "欧洲"), ("瑞典", "欧洲"),
    ("日本", "亚太"), ("韩国", "亚太"), ("新加坡", "亚太"), ("马来西亚", "亚太"),
    ("泰国", "亚太"), ("越南", "亚太"), ("菲律宾", "亚太"), ("印度尼西亚", "亚太"),
    ("澳大利亚", "亚太"), ("新西兰", "亚太"), ("印度", "亚太"),
    ("沙特阿拉伯", "中东"), ("阿联酋", "中东"), ("以色列", "中东"),
    ("巴西", "拉美"), ("智利", "拉美"), ("哥伦比亚", "拉美"),
    ("南非", "非洲"), ("尼日利亚", "非洲"),
    ("俄罗斯", "欧洲"), ("乌克兰", "欧洲"),
    ("土耳其", "中东"),
    ("巴基斯坦", "亚太"), ("孟加拉国", "亚太"),
    ("埃及", "非洲"), ("摩洛哥", "非洲"),
    ("秘鲁", "拉美"), ("阿根廷", "拉美"),
    ("全球市场", "其他"),
]

MARKETS: list[Market] = [
    Market(code, group, MARKET_DEFAULT_LANGUAGE.get(code, ""))
    for code, group in _MARKET_GROUPS
]

LANGUAGES: list[Language] = [
    Language("English", "英语"),
    Language("Español", "西班牙语"),
    Language("Deutsch", "德语"),
    Language("Français", "法语"),
    Language("Italiano", "意大利语"),
    Language("Português", "葡萄牙语"),
    Language("日本語", "日语"),
    Language("한국어", "韩语"),
    Language("العربية", "阿拉伯语"),
    Language("ไทย", "泰语"),
    Language("Tiếng Việt", "越南语"),
    Language("Bahasa Indonesia", "印尼语"),
    Language("Bahasa Melayu", "马来语"),
    Language("Türkçe", "土耳其语"),
    Language("Nederlands", "荷兰语"),
    Language("Polski", "波兰语"),
    Language("Русский", "俄语"),
    Language("Українська", "乌克兰语"),
    Language("Čeština", "捷克语"),
    Language("Română", "罗马尼亚语"),
    Language("Magyar", "匈牙利语"),
    Language("Ελληνικά", "希腊语"),
    Language("עברית", "希伯来语"),
    Language("हिन्दी", "印地语"),
    Language("বাংলা", "孟加拉语"),
    Language("اردو", "乌尔都语"),
    Language("فارسی", "波斯语"),
    Language("Kiswahili", "斯瓦希里语"),
    Language("Svenska", "瑞典语"),
    Language("Dansk", "丹麦语"),
    Language("Norsk", "挪威语"),
    Language("Suomi", "芬兰语"),
]


def render_placeholder(name: str) -> str:
    """渲染提示词枚举占位符，格式对齐 prompts/intent.md、prompts/image.md。"""
    if name == "categories":
        return "、".join(c.code for c in CATEGORIES)
    if name == "platforms":
        return "、".join(p.code for p in PLATFORMS)
    if name == "markets":
        return "、".join(m.code for m in MARKETS)
    if name == "languages":
        return "、".join(f"{lang.code}（{lang.zh}）" for lang in LANGUAGES)
    raise KeyError(name)