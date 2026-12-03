"""M24 生图提示词接入 Skill 方法论：模板关键词、主体锚定注入、参考约束、六段顺序、size 接线与 demo 形状。

契约：C-TEMPLATES@1、C-SUBJECT-LOCK@2、C-PROMPT-BUILD@1（design.md §2.2）。
全部用例只走纯函数与 mock 的 _call_images_api，不产生任何真实生图请求；
demo 分支用例走演示模式本地合成，不经 _build_prompt。
"""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.agents import image_gen
from app.agents.image_gen import _build_prompt
from app.agents.prompts.image_templates import IMAGE_TEMPLATES

ALL_KINDS = ("main", "detail", "detail_square", "scene", "other")
TEMPLATE_KEYS = {"role", "composition", "background", "lighting", "forbidden", "size"}
REFERENCE_DATA_URL = "data:image/png;base64,iVBORw0KGgo="
IMG_CFG = {
    "image_base_url": "https://img.example/v1",
    "image_api_key": "test-key",
    "image_model": "test-image-model",
}


# ---------- C-TEMPLATES@1：IMAGE_TEMPLATES 数据契约 ----------

def test_image_templates_shape_contract():
    assert set(IMAGE_TEMPLATES) == set(ALL_KINDS)
    for template in IMAGE_TEMPLATES.values():
        assert set(template) == TEMPLATE_KEYS
        assert all(isinstance(value, str) and value for value in template.values())


def test_template_size_values():
    assert IMAGE_TEMPLATES["detail"]["size"] == "768x1344"
    for kind in ("main", "detail_square", "scene", "other"):
        assert IMAGE_TEMPLATES[kind]["size"] == "1024x1024", kind


# ---------- 五 kind 模板关键词生效（经 _build_prompt 运行时断言）----------

@pytest.mark.parametrize(
    ("kind", "keywords"),
    [
        ("main", ("85%", "softbox", "纯白色无缝背景")),
        ("detail", ("留白", "三分之一")),
        ("detail_square", ("留白", "方形")),
        ("scene", ("物理尺度", "真实使用场景")),
        ("other", ("电商商品图，按描述生成", "商品为画面唯一主体")),
    ],
)
def test_template_keywords_per_kind(kind, keywords):
    prompt = _build_prompt("无线耳机", "home", "", image_kind=kind)
    for keyword in keywords:
        assert keyword in prompt, (kind, keyword)


# ---------- C-SUBJECT-LOCK@2 经 _build_prompt：锚定注入最前 / 零命中不注入 ----------

def test_anchor_injected_first_for_thermos():
    prompt = _build_prompt(
        "不锈钢保温杯 500ml 带盖", "outdoor", "双层真空隔热，户外便携", image_kind="scene"
    )
    # 锚定语带要素分类前缀（材质/颜色/容量/结构），便于模型区分类别
    assert prompt.startswith(
        "主体锚定：材质不锈钢、容量500ml、结构带盖；多张图须保持同一主体外观、颜色与材质，"
    )


@pytest.mark.parametrize("kind", ["detail", "detail_square"])
def test_anchor_layout_tail_for_detail_kinds(kind):
    prompt = _build_prompt("不锈钢保温杯 500ml 带盖", "home", "", image_kind=kind)
    assert "主体锚定：材质不锈钢、容量500ml、结构带盖；多张图须保持同一主体外观、颜色与材质，同主体可变换构图" in prompt


def test_anchor_absent_when_no_word_hit():
    prompt = _build_prompt("无线耳机", "home", "", image_kind="scene")
    assert "主体锚定" not in prompt
    assert prompt.startswith("一张电商产品场景图：无线耳机")


# ---------- C-PROMPT-BUILD@1：参考约束注入 / 不注入 ----------

def test_reference_constraints_injected_with_change_preserve():
    prompt = _build_prompt("无线耳机", "home", "", image_kind="main", reference_image=REFERENCE_DATA_URL)
    assert "参考图约束：Change 只改背景、场景、光线与构图裁切" in prompt
    assert "Preserve 保留商品外形、颜色、材质、纹理、logo 位置与朝向" in prompt
    # 参考约束为末段：位于 forbidden 之后，且整句以其收尾
    assert prompt.index("参考图约束") > prompt.index("无道具、无文字、无水印、无边框")
    assert prompt.endswith("不改变商品设计、不新增配件、不新增文字、不变形。")


def test_no_reference_constraint_without_reference():
    prompt = _build_prompt("无线耳机", "home", "", image_kind="main")
    assert "参考图约束" not in prompt
    assert "Change" not in prompt
    assert "Preserve" not in prompt


# ---------- C-PROMPT-BUILD@1：六段顺序 ----------

def test_six_segment_order():
    prompt = _build_prompt(
        "不锈钢保温杯 500ml 带盖",
        "outdoor",
        "双层真空隔热，户外便携",
        image_kind="scene",
        reference_image=REFERENCE_DATA_URL,
    )
    segments = (
        "主体锚定：",                      # ① 主体锚定（有锚定时最前）
        "一张电商产品场景图：",             # ② 商品句（kind role + 商品名）
        "双层真空隔热，户外便携",           # ② 描述紧跟商品句
        "商品在真实场景中",                # ③ 模板 composition
        "真实使用场景",                    # ③ 模板 background
        "窗边柔和侧光",                    # ③ 模板 lighting
        "户外自然场景",                    # ④ SCENE_WORDS 场景词
        "画面干净、主体清晰、真实质感",      # ⑤ 通用质量句
        "不把商品放大成巨物",               # ⑤ 模板 forbidden
        "参考图约束：",                    # ⑥ 参考图约束（有参考时末段）
    )
    indexes = [prompt.index(segment) for segment in segments]
    assert indexes == sorted(indexes)
    assert prompt.endswith("。")


def test_scene_words_mapping_kept():
    assert image_gen.SCENE_WORDS == {
        "outdoor": "户外自然场景，如草地、山野，自然光线明亮",
        "home": "温馨家居场景，如木桌、客厅一角，光线柔和",
        "gift": "礼品场景，精美礼盒与丝带点缀，节日氛围",
    }


# ---------- C-TEMPLATES@1 + C-PROMPT-BUILD@1：未知 kind 回退 scene ----------

def test_unknown_kind_falls_back_to_scene():
    prompt = _build_prompt("无线耳机", "home", "", image_kind="vector-magic")
    assert "一张电商产品场景图：" in prompt
    assert "物理尺度" in prompt
    assert IMAGE_TEMPLATES.get("vector-magic", IMAGE_TEMPLATES["scene"]) is IMAGE_TEMPLATES["scene"]


# ---------- C-PROMPT-BUILD@1：size 接线（mock _call_images_api，不触网）----------

@pytest.mark.parametrize(
    ("kind", "expected_size"),
    [("detail", "768x1344"), ("main", "1024x1024"), ("vector-magic", "1024x1024")],
)
def test_generate_scene_image_size_wiring(kind, expected_size, monkeypatch):
    calls: list[dict] = []

    def fake_call_images_api(body, cfg=None, reference_bytes=None):
        calls.append(body)
        return {"data": [{"b64_json": "Zm9v"}]}

    monkeypatch.setattr(image_gen, "_call_images_api", fake_call_images_api)
    result = image_gen.generate_scene_image(
        "不锈钢保温杯 500ml 带盖",
        "outdoor",
        image_kind=kind,
        cfg=dict(IMG_CFG),
    )
    assert calls[0]["size"] == expected_size
    assert "image_b64" in result


# ---------- demo 分支形状不变（不经 _build_prompt）----------

def test_demo_branch_response_shape_unchanged(client: TestClient):
    response = client.post(
        "/api/v1/images/generate",
        json={
            "product": "保温杯",
            "scene": "home",
            "description": "温馨家居场景演示",
            "image_kind": "scene",
            "reference_image": "",
            "count": 1,
        },
    )
    assert response.status_code == 200, response.text
    body = response.json()
    assert set(body) == {"images", "demo"}
    assert body["demo"] is True
    assert len(body["images"]) == 1
    item = body["images"][0]
    assert set(item) == {"url", "demo", "kind"}
    assert item["demo"] is True
    assert item["kind"] == "scene"
    assert item["url"].startswith("/static/generated/demo_")


# ---------- C-PROMPT-BUILD@1：None 外部输入不抛错 ----------

def test_none_inputs_do_not_raise():
    prompt = _build_prompt(None, None)
    assert isinstance(prompt, str)
    assert prompt.startswith("一张电商产品场景图：")