"""M38 市场风格枚举与校验：文案四风格（翻译）+ 图片四风格（生图）。

风格定义与前端 ``frontend/src/data/marketStyles.ts`` 的 8 个值逐项对齐，
指令文本取自项目 Skill（market-localized-copy / market-localized-imagery）。
本模块只做确定性数据与校验，不调用模型、不做 IO。

校验规则（market-localization-handoff.md）：
- ``market_style`` 提供时必须配有效 ``market``；
- ``market`` 必须是 GET /api/v1/catalog 返回的市场名（catalog.MARKETS）；
- ``market_style`` 必须落在当前端点的风格枚举内（跨端点错用视为无效值）；
- 两字段都省略 → 返回 None，走现有逻辑（旧请求兼容）。
"""
from __future__ import annotations

from . import catalog

# 文案风格（POST /api/v1/translate）：与 marketStyles.ts 的 copy 侧一致
COPY_STYLES: tuple[str, ...] = ("benefit", "evidence", "usage", "lifestyle")

# 图片风格（POST /api/v1/images/generate）：与 marketStyles.ts 的 image 侧一致
IMAGE_STYLES: tuple[str, ...] = ("studio", "detail", "soft", "context")

# 文案风格指令：用于卖点排序、场景侧重和表达语气（不改商品事实与合规底线）
COPY_STYLE_CLAUSES: dict[str, str] = {
    "benefit": "用有依据的核心用途与利益点开篇，再给出支持该卖点的规格与使用场景",
    "evidence": "优先列明确的尺寸、材质、兼容性及适用条件等可核实信息，然后说明用途，措辞克制",
    "usage": "按准备、使用和维护的实际顺序说明操作步骤，突出具体便利性",
    "lifestyle": "从可核对的具体使用情境切入组织卖点，说明使用对象与用途，保留功能限定",
}

# 图片风格指令：只调整构图、布光、背景与环境道具；商品本体由参考图与商品资料决定
IMAGE_STYLE_CLAUSES: dict[str, str] = {
    "studio": "明亮背景与利落构图，光线均匀，让商品主体和轮廓清晰可见",
    "detail": "细节镜头与侧光突出材料与工艺，保留真实参数；主图仍保持主体完整",
    "soft": "柔和扩散光，低对比，简化背景，留出呼吸空间",
    "context": "使用贴合商品用途的环境与自然光，保证真实尺度与接触阴影",
}

# 图片风格段尾缀：任何风格都不得改变商品本体（与参考图约束、主体锚定互补）
_IMAGE_STYLE_TAIL = "商品本体、颜色、材质与配件保持一致，不新增认证标志、促销字样或标签"


def known_markets() -> frozenset[str]:
    """目录市场名集合（GET /api/v1/catalog 返回的市场名）。"""
    return frozenset(m.code for m in catalog.MARKETS)


def clean_style(value) -> str:
    """风格值清洗：去首尾空白；None 视为空串。"""
    return str(value or "").strip()


def validate_market_style(market, market_style, allowed: tuple[str, ...]) -> tuple[str, str] | None:
    """校验 (market, market_style) 组合；有问题返回 (field, message)，合法返回 None。

    校验顺序：先验风格值本身（跨端点错用归为无效值），再验 market 配对与目录内。
    返回的 field 供路由层拼 ``details.field``，指向有问题的字段。
    """
    style = clean_style(market_style)
    mkt = str(market or "").strip()
    if not style:
        return None
    if style not in allowed:
        return ("market_style", f"无效的市场风格：{style}，可选值：{' / '.join(allowed)}")
    if not mkt:
        return ("market", "使用 market_style 时必须同时提供 market")
    if mkt not in known_markets():
        return ("market", f"未知市场：{mkt}，请使用目录中的市场名称")
    return None


def copy_style_instruction(style: str) -> str:
    """文案风格提示词段：风格行 + 执行边界（取代默认卖点排序，但不改合规底线）。"""
    text = COPY_STYLE_CLAUSES.get(style, "")
    if not text:
        return ""
    return (
        f"文案风格（market_style={style}）：{text}\n"
        "风格执行：开头切入点、卖点顺序与场景侧重按上述风格组织；"
        "市场用词、单位处理、事实底线与合规约束不变。"
    )


def image_style_instruction(style: str) -> str:
    """图片风格提示词段：构图/布光/背景/环境道具 + 商品本体保持声明。"""
    text = IMAGE_STYLE_CLAUSES.get(style, "")
    if not text:
        return ""
    return f"市场风格（{style}）：{text}；{_IMAGE_STYLE_TAIL}"