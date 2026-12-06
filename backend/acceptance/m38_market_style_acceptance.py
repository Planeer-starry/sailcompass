"""M38 市场风格真实验收脚本（真实模型 + 真实 HTTP 栈）。

验收项（任务书第六节）：
1. 翻译：同一文案，美国 benefit vs 日本 usage → 对比卖点顺序与语气；响应含 localization
2. 生图：同一商品，studio vs soft → 对比提示词（构图/布光）；响应含 localization
3. 旧请求（不传新字段）→ 行为不变（无 localization、响应形状不变）
4. 无效组合（翻译传 studio / 生图传 benefit / 未知市场 / 缺 market）→ 422 + details.field
5. 链接填表 → product.name / specs / selling_points 三字段
6. 生图部分失败重试用原市场/风格（spy 层验证）

运行：python backend/acceptance/m38_market_style_acceptance.py
（使用 .env 真实模型配置；生图各 1 张控制成本；仓储走内存）
"""
from __future__ import annotations

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from app import config  # noqa: F401  触发 load_dotenv（真实模型配置）
os.environ["REPOSITORY_BACKEND"] = "memory"

from fastapi.testclient import TestClient  # noqa: E402

from app.main import app  # noqa: E402
from app.agents import image_gen  # noqa: E402
from app.agents.image_gen import _build_prompt  # noqa: E402

ORIGIN = "http://testserver"
results: list[dict] = []


def record(name: str, require: str, actual: str, ok: bool, suggest: str = "") -> None:
    results.append({"name": name, "require": require, "actual": actual, "pass": ok, "suggest": suggest})
    print(f"[{'PASS' if ok else 'FAIL'}] {name}: {actual}"[:400])


def main() -> int:
    client = TestClient(app, base_url=ORIGIN)
    username = os.getenv("SAILCOMPASS_ADMIN_USERNAME", "")
    password = os.getenv("SAILCOMPASS_ADMIN_PASSWORD", "")
    if not (username and password):
        record("admin-env", "管理员环境变量存在", "SAILCOMPASS_ADMIN_* 未配置", False)
        return 1
    resp = client.post(
        "/api/v1/auth/session",
        json={"username": username, "password": password},
        headers={"Origin": ORIGIN},
    )
    record("admin-login", "真实登录 200", f"status={resp.status_code}", resp.status_code == 200)
    headers = {"Origin": ORIGIN}

    text = "500 mL 不锈钢保温杯，旋拧杯盖，双层真空，保温 12 小时。"

    # ── 1. 翻译：美国 benefit vs 日本 usage（真实文本模型）─────────────
    us = client.post("/api/v1/translate", json={
        "text": text, "doc_type": "商品上架文案", "languages": ["English"],
        "market": "美国", "platform": "Amazon", "market_style": "benefit",
    }, headers=headers)
    jp = client.post("/api/v1/translate", json={
        "text": text, "doc_type": "商品上架文案", "languages": ["English"],
        "market": "日本", "platform": "Amazon", "market_style": "usage",
    }, headers=headers)
    record(
        "translate-us-benefit", "美国 benefit 真实翻译 200 + localization",
        f"status={us.status_code} localization={us.json().get('localization')!r}"[:200],
        us.status_code == 200 and us.json().get("localization") == {"market": "美国", "market_style": "benefit"},
    )
    record(
        "translate-jp-usage", "日本 usage 真实翻译 200 + localization",
        f"status={jp.status_code} localization={jp.json().get('localization')!r}"[:200],
        jp.status_code == 200 and jp.json().get("localization") == {"market": "日本", "market_style": "usage"},
    )
    if us.status_code == 200 and jp.status_code == 200:
        us_text = us.json()["translation"]
        jp_text = jp.json()["translation"]
        record(
            "translate-outputs-differ",
            "同一文案两市场输出不同（卖点顺序/语气差异落在正文）",
            f"us_len={len(us_text)} jp_len={len(jp_text)} 相同={us_text == jp_text}",
            us_text != jp_text,
        )
        print("--- 美国 benefit 译文（前 400 字）---")
        print(us_text[:400])
        print("--- 日本 usage 译文（前 400 字）---")
        print(jp_text[:400])

    # ── 2. 生图：studio vs soft（提示词对比 + 真实生图各 1 张）─────────
    studio_prompt = _build_prompt("316 不锈钢保温杯 500ml 带盖", "home", "双层真空隔热", "scene", market_style="studio")
    soft_prompt = _build_prompt("316 不锈钢保温杯 500ml 带盖", "home", "双层真空隔热", "scene", market_style="soft")
    record(
        "image-prompt-studio-vs-soft",
        "同一商品 studio vs soft 提示词不同（构图/布光）",
        f"不同={studio_prompt != soft_prompt}",
        studio_prompt != soft_prompt and "明亮背景与利落构图" in studio_prompt and "柔和扩散光" in soft_prompt,
    )
    print("--- studio 提示词 ---")
    print(studio_prompt)
    print("--- soft 提示词 ---")
    print(soft_prompt)

    img_studio = client.post("/api/v1/images/generate", json={
        "product": "316 不锈钢保温杯", "scene": "home", "image_kind": "main",
        "count": 1, "market": "美国", "market_style": "studio",
    }, headers=headers)
    record(
        "image-real-studio", "真实生图 studio 1 张 + localization",
        f"status={img_studio.status_code} localization={img_studio.json().get('localization')!r} images={len(img_studio.json().get('images', []))}"[:220],
        img_studio.status_code == 200
        and img_studio.json().get("localization") == {"market": "美国", "market_style": "studio"}
        and len(img_studio.json().get("images", [])) == 1,
    )
    img_soft = client.post("/api/v1/images/generate", json={
        "product": "316 不锈钢保温杯", "scene": "home", "image_kind": "main",
        "count": 1, "market": "日本", "market_style": "soft",
    }, headers=headers)
    record(
        "image-real-soft", "真实生图 soft 1 张 + localization",
        f"status={img_soft.status_code} localization={img_soft.json().get('localization')!r} images={len(img_soft.json().get('images', []))}"[:220],
        img_soft.status_code == 200
        and img_soft.json().get("localization") == {"market": "日本", "market_style": "soft"}
        and len(img_soft.json().get("images", [])) == 1,
    )

    # ── 3. 旧请求行为不变 ────────────────────────────────────────────
    old_tr = client.post("/api/v1/translate", json={
        "text": text, "doc_type": "商品上架文案", "languages": ["English"], "market": "英国",
    }, headers=headers)
    record(
        "old-translate-unchanged", "旧翻译请求（无新字段）行为不变",
        f"status={old_tr.status_code} keys={sorted(old_tr.json().keys())}"[:200],
        old_tr.status_code == 200 and "localization" not in old_tr.json() and "translation" in old_tr.json(),
    )
    old_img = client.post("/api/v1/images/generate", json={
        "product": "316 不锈钢保温杯", "scene": "outdoor", "image_kind": "scene", "count": 1,
    }, headers=headers)
    record(
        "old-image-unchanged", "旧生图请求（无新字段）行为不变",
        f"status={old_img.status_code} keys={sorted(old_img.json().keys())}"[:200],
        old_img.status_code == 200 and "localization" not in old_img.json() and "images" in old_img.json(),
    )

    # ── 4. 无效组合 → 422 + details.field ────────────────────────────
    cases = [
        ("xlate-cross-endpoint", {"text": text, "doc_type": "商品上架文案", "languages": ["English"], "market": "日本", "market_style": "studio"}, "market_style"),
        ("xlate-no-market", {"text": text, "doc_type": "商品上架文案", "languages": ["English"], "market_style": "usage"}, "market"),
        ("xlate-unknown-market", {"text": text, "doc_type": "商品上架文案", "languages": ["English"], "market": "火星", "market_style": "usage"}, "market"),
        ("image-cross-endpoint", {"product": "保温杯", "scene": "home", "market": "美国", "market_style": "benefit"}, "market_style"),
        ("image-no-market", {"product": "保温杯", "scene": "home", "market_style": "soft"}, "market"),
        ("image-unknown-market", {"product": "保温杯", "scene": "home", "market": "亚特兰蒂斯", "market_style": "soft"}, "market"),
    ]
    for name, payload, expect_field in cases:
        path = "/api/v1/translate" if name.startswith("xlate") else "/api/v1/images/generate"
        resp = client.post(path, json=payload, headers=headers)
        error = resp.json().get("error", {})
        ok = resp.status_code == 422 and error.get("code") == "VALIDATION_ERROR" and error.get("details", {}).get("field") == expect_field
        record(name, f"422 VALIDATION_ERROR details.field={expect_field}", f"status={resp.status_code} field={error.get('details', {}).get('field')!r}", ok)

    # ── 5. 链接填表三字段（演示链路：未登录访客 + X-Force-Mode 才强制演示）──
    visitor = TestClient(app, base_url=ORIGIN)
    link = visitor.post("/api/v1/competitors/import", json={
        "url": "https://example.com/products/bottle",
    }, headers={"X-Force-Mode": "demo"})
    product = link.json().get("product", {}) if link.status_code == 200 else {}
    record(
        "link-import-fields", "链接填表返回 product.name/specs/selling_points（演示链路）",
        f"status={link.status_code} keys={sorted(product.keys())}"[:220],
        link.status_code == 200 and all(f in product and product[f] for f in ("name", "specs", "selling_points")),
    )
    # 真实抓取可选：目标站反爬（如 Amazon 404）属于外部限制，不影响字段映射本身
    real_link = client.post("/api/v1/competitors/import", json={
        "url": "https://www.amazon.com/dp/B08N5WRWNW",
    }, headers=headers)
    print(f"[INFO] 真实抓取 Amazon status={real_link.status_code} body={str(real_link.json())[:160]}")

    # ── 6. 部分失败重试用原市场/风格（spy 层）────────────────────────
    calls = []
    real_gen = image_gen.generate_scene_image

    def spy(product, scene, description, kind, reference_image, cfg=None, market_style=""):
        calls.append({"market_style": market_style})
        if len(calls) == 1:
            return {"error": "注入的首次失败"}
        return real_gen(product, scene, description, kind, reference_image, cfg=cfg, market_style=market_style)

    image_gen.generate_scene_image = spy
    try:
        resp = client.post("/api/v1/images/generate", json={
            "product": "316 不锈钢保温杯", "scene": "home", "image_kind": "main",
            "count": 2, "market": "日本", "market_style": "soft",
        }, headers=headers)
        body = resp.json()
        record(
            "partial-failure-same-style",
            "首图失败后续重试用原市场/风格 + localization",
            f"calls={calls} localization={body.get('localization')!r}"[:220],
            len(calls) == 2 and all(c["market_style"] == "soft" for c in calls)
            and body.get("localization") == {"market": "日本", "market_style": "soft"},
        )
    finally:
        image_gen.generate_scene_image = real_gen

    failed = [r for r in results if not r["pass"]]
    print(f"\n=== 汇总：{len(results) - len(failed)}/{len(results)} PASS ===")
    for r in failed:
        print("FAIL:", r["name"], "→", r["suggest"] or r["actual"])
    return 0 if not failed else 1



if __name__ == "__main__":
    sys.exit(main())