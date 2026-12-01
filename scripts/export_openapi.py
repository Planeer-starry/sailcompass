"""根目录转发入口：等价于 `python backend/scripts/export_openapi.py`。

真正实现位于 backend/scripts/export_openapi.py；此处只做路径转发，
方便在仓库根目录直接执行验收命令。
"""
from __future__ import annotations

import runpy
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / "backend" / "scripts" / "export_openapi.py"


if __name__ == "__main__":
    runpy.run_path(str(TARGET), run_name="__main__")