"""导出 FastAPI OpenAPI schema 到 docs/api/openapi.json。"""
from __future__ import annotations

import json
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent
REPO_ROOT = BACKEND_DIR.parent
OUTPUT_PATH = REPO_ROOT / "docs" / "api" / "openapi.json"


def main() -> Path:
    # 脚本直接运行时 backend 目录不在 sys.path 中，需要显式注入
    sys.path.insert(0, str(BACKEND_DIR))
    from app.main import app

    schema = app.openapi()
    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT_PATH.write_text(
        json.dumps(schema, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return OUTPUT_PATH


if __name__ == "__main__":
    path = main()
    print(f"OpenAPI schema exported to {path}")