"""出海罗盘 · 主体锚定提示词模块（M22 R4：确定性主体要素提取）

纯函数模块：从产品名与描述中按固定词表提取材质 / 颜色 / 容量 / 结构要素，
拼装主体锚定短语供 _build_prompt 注入。无 LLM 调用、无网络、无 IO、无打印，
同输入同输出；零命中返回空串，保证提示词与现状逐字符一致（零破坏）。
不 import image_gen，避免循环依赖。
"""
import re

# 确定性词表：顺序即提取优先顺序，每类取第一个命中的词
_MATERIAL_WORDS = ("不锈钢", "玻璃", "陶瓷", "塑料", "硅胶", "棉", "涤纶", "皮质", "铝合金", "竹木")
_COLOR_WORDS = ("黑", "白", "红", "蓝", "绿", "粉", "灰", "金", "银", "透明")
_STRUCTURE_WORDS = ("带盖", "翻盖", "弹盖", "吸管", "提绳", "折叠", "便携", "保温", "保冷")

# 容量要素：数字 + 单位；kg 必须排在 g 之前，否则 "500kg" 会被 g 分支截走变成 500g
_CAPACITY_PATTERN = re.compile(r"\d+(?:\.\d+)?\s*(ml|ML|mL|L|oz|克|kg|g)")

# detail 类图强调「同主体不同构图」，仅改变锚定语尾部措辞，不影响提取
_ALT_COMPOSITION_KINDS = ("detail", "detail_square")


def _first_hit(text: str, words) -> str:
    """按词表固定顺序返回第一个命中的词，无命中返回空串"""
    for word in words:
        if word in text:
            return word
    return ""


def _find_capacity(text: str) -> str:
    """提取第一个容量片段并去掉数字与单位间的空白（"500 ml" → "500ml"）"""
    match = _CAPACITY_PATTERN.search(text)
    if not match:
        return ""
    return re.sub(r"\s+", "", match.group(0))


def build_subject_anchor(product: str, description: str, kind: str) -> str:
    """构建主体锚定短语：命中 ≥1 项返回单句中文短语，零命中返回空串。

    确定性词表规则，永不抛错（输入 strip 后空串直接返回空串）；
    kind 仅参与尾部措辞（detail 类强调同主体不同构图），不改变提取逻辑。
    """
    try:
        text = f"{product or ''} {description or ''}".strip()
        if not text:
            return ""
        hits = []
        material = _first_hit(text, _MATERIAL_WORDS)
        if material:
            hits.append(f"材质{material}")
        color = _first_hit(text, _COLOR_WORDS)
        if color:
            hits.append(f"颜色{color}")
        capacity = _find_capacity(text)
        if capacity:
            hits.append(f"容量{capacity}")
        structure = _first_hit(text, _STRUCTURE_WORDS)
        if structure:
            hits.append(f"结构{structure}")
        if not hits:
            return ""
        tail = "多张图须保持同一主体外观、颜色与材质"
        if kind in _ALT_COMPOSITION_KINDS:
            tail += "，同主体可变换构图"
        return "主体锚定：" + "、".join(hits) + "；" + tail
    except Exception:
        # 兜底保证永不抛错：任何异常输入都收敛为空串（提示词零破坏）
        return ""