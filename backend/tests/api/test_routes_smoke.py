"""路由 smoke：入口可用、路径未变、演示模式下的校验文案未变。"""
from __future__ import annotations

from app import main
from app.main import app


def test_app_entrypoint_is_importable() -> None:
    assert app.title == "出海罗盘 SailCompass"
    assert main.app is app


def test_health_route_kept(client) -> None:
    resp = client.get("/api/health")

    assert resp.status_code == 200
    assert resp.json()["ok"] is True


def test_generate_requires_product(client) -> None:
    resp = client.post("/api/generate", json={"product": "   "})

    assert resp.status_code == 400
    assert resp.json() == {"error": "请先填写产品名称"}


def test_generate_returns_task_id(client) -> None:
    resp = client.post("/api/generate", json={"product": "316 不锈钢保温杯", "market": "美国"})

    assert resp.status_code == 200
    assert resp.json()["task_id"]
    task_id = resp.json()["task_id"]
    assert client.get(f"/api/task/{task_id}").status_code == 200


def test_task_not_found(client) -> None:
    resp = client.get("/api/task/not-exist")

    assert resp.status_code == 404
    assert resp.json() == {"error": "任务不存在"}


def test_parse_intent_validation_and_demo(client) -> None:
    empty = client.post("/api/parse-intent", json={"text": "  "})
    assert empty.status_code == 400
    assert empty.json() == {"error": "请先输入需求描述"}

    too_long = client.post("/api/parse-intent", json={"text": "卖" * 201})
    assert too_long.status_code == 400
    assert too_long.json() == {"error": "描述太长了，请精简到 200 字以内"}

    demo = client.post("/api/parse-intent", json={"text": "帮我写保温杯的 Listing 卖到美国"})
    assert demo.status_code == 200
    assert demo.json()["demo"] is True
    assert demo.json()["market"] == "美国"


def test_chat_validation(client) -> None:
    unknown_tab = client.post("/api/chat", json={"task_id": "x", "tab": "other", "question": "问"})
    assert unknown_tab.status_code == 400
    assert unknown_tab.json() == {"error": "未知的页面：other"}

    blank = client.post("/api/chat", json={"task_id": "x", "tab": "listing", "question": "  "})
    assert blank.status_code == 400
    assert blank.json() == {"error": "问题不能为空"}

    missing = client.post("/api/chat", json={"task_id": "x", "tab": "listing", "question": "问"})
    assert missing.status_code == 404
    assert missing.json() == {"error": "任务不存在"}


def test_ask_validation(client) -> None:
    resp = client.post("/api/ask", json={"question": "  "})

    assert resp.status_code == 400
    assert resp.json() == {"error": "请先输入问题"}


def test_translate_validation(client) -> None:
    resp = client.post("/api/translate", json={"text": "  "})

    assert resp.status_code == 400
    assert resp.json() == {"error": "请先粘贴要翻译的原文"}


def test_revise_compliance_rejected(client) -> None:
    resp = client.post("/api/revise", json={"task_id": "x", "section": "compliance", "instruction": "改"})

    assert resp.status_code == 400
    assert resp.json()["ok"] is False
    assert resp.json()["error"] == "合规表是结构化结果，不支持整段改写；可修改上架文案后重新生成"


def test_revisions_and_exports_not_found(client) -> None:
    assert client.get("/api/revisions/not-exist/listing").status_code == 404
    assert client.post("/api/revisions/not-exist/listing/delete", json={"versions": [1]}).status_code == 404
    assert client.get("/api/export-docx/not-exist").status_code == 404
    assert client.get("/api/export-pdf/not-exist").status_code == 404


def test_recheck_quality_not_found(client) -> None:
    resp = client.post("/api/recheck-quality", json={"task_id": "not-exist"})

    assert resp.status_code == 404
    assert resp.json() == {"ok": False, "error": "任务不存在"}


def test_generate_image_rejects_bad_scene(client) -> None:
    resp = client.post("/api/generate-image", json={"product": "水杯", "scene": "moon"})

    assert resp.status_code == 400
    assert resp.json() == {"error": "非法场景：moon"}