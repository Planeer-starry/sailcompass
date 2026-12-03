"""M24 生图提示词验证脚本：只读验证 _build_prompt 的模板关键词、主体锚定与参考约束注入。

不调用任何模型、无网络请求、零副作用；全部命中打印 PASS 并 exit 0，
任一缺失打印 MISS 清单并以非零码退出。
"""
from __future__ import annotations

import os
import sys

# 合同要求：脚本开头把仓库 backend 目录加入 sys.path，保证在仓库根任意位置均可直接执行
_BACKEND_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "backend"))
if _BACKEND_DIR not in sys.path:
    sys.path.insert(0, _BACKEND_DIR)

from app.agents.image_gen import _build_prompt

# 固定测试商品（C-VERIFY-SCRIPT@1）：命中材质/容量/结构，保证主体锚定非空且注入最前
PRODUCT = "不锈钢保温杯 500ml 带盖"
DESCRIPTION = "双层真空隔热，户外便携"
SCENE = "outdoor"
REFERENCE_IMAGE = "data:image/png;base64,iVBORw0KGgo="


def main() -> int:
    prompts = {
        "main": _build_prompt(PRODUCT, SCENE, DESCRIPTION, "main"),
        "detail": _build_prompt(PRODUCT, SCENE, DESCRIPTION, "detail"),
        "scene": _build_prompt(PRODUCT, SCENE, DESCRIPTION, "scene"),
    }
    detail_ref = _build_prompt(PRODUCT, SCENE, DESCRIPTION, "detail", reference_image=REFERENCE_IMAGE)

    for kind in ("main", "detail", "scene"):
        print(f"===== {kind} 提示词 =====")
        print(prompts[kind])
        print()
    print("===== detail 提示词（带参考图，展示 Change / Preserve）=====")
    print(detail_ref)
    print()

    checks = [
        ("main 含 85%", "85%" in prompts["main"]),
        ("main 含 softbox", "softbox" in prompts["main"]),
        ("main 含 纯白色无缝背景", "纯白色无缝背景" in prompts["main"]),
        ("main 以 主体锚定 开头", prompts["main"].startswith("主体锚定")),
        ("detail 含 留白", "留白" in prompts["detail"]),
        ("detail 含 三分之一", "三分之一" in prompts["detail"]),
        ("scene 含 物理尺度", "物理尺度" in prompts["scene"]),
        ("scene 含 真实使用场景", "真实使用场景" in prompts["scene"]),
        ("detail 带参考图 含 Change", "Change" in detail_ref),
        ("detail 带参考图 含 Preserve", "Preserve" in detail_ref),
        ("detail 无参考图 不含 参考图约束", "参考图约束" not in prompts["detail"]),
    ]

    print("===== 关键词命中清单 =====")
    for name, ok in checks:
        print(f"[{'HIT' if ok else 'MISS'}] {name}")

    misses = [name for name, ok in checks if not ok]
    if misses:
        print(f"\nMISS 清单（{len(misses)}/{len(checks)} 项未命中）：{misses}")
        print("FAIL")
        return 1
    print(f"\n全部命中（{len(checks)}/{len(checks)}）")
    print("PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())