"""M22 主体锚定单测：build_subject_anchor 词表确定性提取 + _build_prompt 锚定语注入。

合同 C-AGENT-ANCHOR@1：命中要素按 材质/颜色/容量/结构 固定顺序拼接为单句中文短语；
kind 仅影响尾部措辞（detail 类强调同主体不同构图），不改变提取逻辑；
零命中返回空串，_build_prompt 零命中时与既有提示词逐字符一致（零破坏）。
"""
import pytest

from app.agents.image_gen import _build_prompt
from app.agents.subject_lock import build_subject_anchor

TAIL = "多张图须保持同一主体外观、颜色与材质"


def test_anchor_full_hit_combines_all_elements() -> None:
    anchor = build_subject_anchor("不锈钢水杯 500ml 黑色", "双层带盖设计", "scene")
    assert anchor == f"主体锚定：材质不锈钢、颜色黑、容量500ml、结构带盖；{TAIL}"


def test_anchor_partial_hit_material_only() -> None:
    assert build_subject_anchor("玻璃罐", "", "scene") == f"主体锚定：材质玻璃；{TAIL}"


def test_anchor_partial_hit_color_only() -> None:
    assert build_subject_anchor("白色毛巾", "", "scene") == f"主体锚定：颜色白；{TAIL}"


def test_anchor_zero_hits_returns_empty() -> None:
    assert build_subject_anchor("魔法收纳盒", "神奇收纳神器", "scene") == ""


@pytest.mark.parametrize("product, description", [
    ("", ""),
    ("  ", "  "),
    (None, None),
])
def test_anchor_empty_inputs_return_empty(product, description) -> None:
    assert build_subject_anchor(product, description, "scene") == ""


@pytest.mark.parametrize("kind, tail", [
    ("scene", ""),
    ("main", ""),
    ("other", ""),
    ("detail", "，同主体可变换构图"),
    ("detail_square", "，同主体可变换构图"),
])
def test_anchor_kind_only_changes_tail(kind, tail) -> None:
    assert build_subject_anchor("玻璃罐", "", kind) == f"主体锚定：材质玻璃；{TAIL}{tail}"


@pytest.mark.parametrize("fragment, expected", [
    ("500ml", "500ml"),
    ("1.5L", "1.5L"),
    ("12 oz", "12oz"),
    ("500克", "500克"),
    ("3kg", "3kg"),
    ("800g", "800g"),
    ("500kg", "500kg"),
])
def test_anchor_capacity_variants(fragment, expected) -> None:
    assert build_subject_anchor(f"水杯{fragment}", "", "scene") == f"主体锚定：容量{expected}；{TAIL}"


def test_anchor_deterministic_same_input_same_output() -> None:
    first = build_subject_anchor("陶瓷马克杯 350ml", "白色磨砂", "scene")
    second = build_subject_anchor("陶瓷马克杯 350ml", "白色磨砂", "scene")
    assert first == second == f"主体锚定：材质陶瓷、颜色白、容量350ml；{TAIL}"


def test_build_prompt_injects_anchor_at_front() -> None:
    prompt = _build_prompt("不锈钢水杯 500ml 黑色", "home", "双层带盖设计", "scene")
    anchor = f"主体锚定：材质不锈钢、颜色黑、容量500ml、结构带盖；{TAIL}"
    # M24 六段结构用 "，" 连接各段（旧版是 anchor + "。" + prompt），
    # 锚定仍在最前面且只出现一次，商品句紧随其后。
    assert prompt.startswith(anchor + "，")
    assert prompt.count("主体锚定") == 1
    assert "一张电商产品场景图：不锈钢水杯 500ml 黑色" in prompt


def test_build_prompt_zero_hit_omits_anchor() -> None:
    """零命中时锚定语不注入。

    M24 重写 _build_prompt 为六段结构（模板/禁区/参考约束），
    不再与旧版逐字符一致；此处保留 M22 的核心意图：
    零命中时不出现「主体锚定」字样，且提示词非空可用。
    """
    prompt = _build_prompt("魔法收纳盒", "home", "神奇内胆", "scene")
    assert "主体锚定" not in prompt
    assert prompt.strip()