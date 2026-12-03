"""确定性主体锚定提取（M24 按 M22 原规格重建）。

从商品名与描述中按固定词表提取材质/颜色/容量/结构四类锚定词，
每类取第一个命中、零命中返回空串；纯函数、无 IO、无打印、永不抛错。
"""

import re

# 词表顺序即扫描顺序，每类只取第一个命中的词表项
_MATERIAL_WORDS = ("不锈钢", "玻璃", "陶瓷", "塑料", "硅胶", "棉", "涤纶", "皮质", "铝合金", "竹木")
_COLOR_WORDS = ("黑", "白", "红", "蓝", "绿", "粉", "灰", "金", "银", "透明")
_STRUCTURE_WORDS = ("带盖", "翻盖", "弹盖", "吸管", "提绳", "折叠", "便携", "保温", "保冷")
# kg 交替项必须置于 g 之前（合同规格），否则单位识别失去确定性
_CAPACITY_PATTERN = re.compile(r"\d+(\.\d+)?\s*(ml|mL|ML|L|oz|克|kg|g)")

_KINDS_WITH_LAYOUT = ("detail", "detail_square")


def build_subject_anchor(product: str, description: str, kind: str) -> str:
    """按固定词表提取锚定词并拼装锚定句；零命中或输入 strip 后空串返回空串。"""
    try:
        text = f"{product or ''} {description or ''}"
        if not text.strip():
            return ""
        hits: list[str] = []
        for word in _MATERIAL_WORDS:
            if word in text:
                hits.append(f"材质{word}")
                break
        for word in _COLOR_WORDS:
            if word in text:
                hits.append(f"颜色{word}")
                break
        capacity = _CAPACITY_PATTERN.search(text)
        if capacity:
            # 去除数字与单位之间的空白，如 "500 ml" -> "500ml"
            hits.append("容量" + "".join(capacity.group(0).split()))
        for word in _STRUCTURE_WORDS:
            if word in text:
                hits.append(f"结构{word}")
                break
        if not hits:
            return ""
        anchor = f"主体锚定：{'、'.join(hits)}；多张图须保持同一主体外观、颜色与材质"
        if kind in _KINDS_WITH_LAYOUT:
            anchor += "，同主体可变换构图"
        return anchor
    except Exception:
        return ""