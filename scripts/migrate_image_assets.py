"""M33 受控迁移：旧图片记录补私有资产与同源内容地址。

背景：M33 之前生成图仅存 /static/generated/ 落盘文件或供应商临时 URL；
M33 起新资产统一存私有目录（ASSET_STORAGE_DIR，默认 backend/data/assets），
图集 url 返回应用自己的内容地址 /api/v1/images/{id}/content/original.<ext>。

迁移规则（图集惰性迁移的两类 + 受控下载）：
  ① /static/generated/ 本地文件仍在 → 读字节落私有资产，回填存储键；
  ② 库内 Base64（data: URL）→ 解码校验魔数后落私有资产；
  ③ 供应商 https 链接 → 仅在 --download-remote 时经安全下载（SSRF 白名单 +
     大小上限）尝试；失败或未启用保持现状，图集 url 将显示「图片暂不可用」。
  已软删记录不在图集范围自动跳过；已迁移记录跳过；超 20MB 或魔数非
  JPG/PNG 的记录计入 failed。

用法（项目根目录）：
  python scripts/migrate_image_assets.py [--download-remote] [--dry-run]

真实运行会写库（object_key/format 列）与私有资产文件；--dry-run 只统计不写入。
"""
from __future__ import annotations

import argparse
import base64
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
BACKEND_DIR = SCRIPT_DIR.parent / "backend"  # 根目录 scripts/ 的上一级 + backend
sys.path.insert(0, str(BACKEND_DIR))

from app.agents import image_gen  # noqa: E402
from app.security import sniff_image_kind  # noqa: E402
from app.security_net import safe_download_image  # noqa: E402
from app.storage import objects  # noqa: E402
from app.storage.db import get_engine, init_db  # noqa: E402
from app.storage.repository import SqlRepository, get_repository, reset_repository  # noqa: E402

MAX_IMAGE_BYTES = 20 * 1024 * 1024
CONTENT_URL = "/api/v1/images/{id}/content/original.{ext}"


def _sniff_ext(data: bytes) -> str:
    """字节魔数 → 资产格式扩展名（与路由层一致）。"""
    return "jpg" if sniff_image_kind(data[:16]) == "jpeg" else "png"


def _collect(repo, page_size: int = 60) -> list[dict]:
    """分页取全部未软删图集记录（source 原图本就随 data 列可读，不在迁移范围）。"""
    seen: set[int] = set()
    records: list[dict] = []
    while True:
        page = repo.list_images(page_size, owner_id=None)
        fresh = [row for row in page if row["id"] not in seen]
        if not fresh:
            break
        seen.update(row["id"] for row in fresh)
        records.extend(fresh)
        if len(page) < page_size:
            break
    return records


def _extract_bytes(record: dict, download_remote: bool) -> tuple[bytes, str]:
    """按来源提取原图字节；返回 (data, source_kind)，无法提取返回 (b"", kind)。"""
    url = record.get("url") or ""
    if record.get("object_key"):
        return b"", "already"
    if url.startswith("data:"):
        payload = url.split(",", 1)[1] if "," in url else ""
        try:
            return base64.b64decode(payload), "b64"
        except Exception:
            return b"", "b64"
    if url.startswith("/static/generated/"):
        fname = Path(url).name
        if not fname:
            return b"", "local"
        path = Path(image_gen.GEN_DIR) / fname
        try:
            with open(path, "rb") as f:
                return f.read(), "local"
        except OSError:
            return b"", "local"
    if download_remote and url.startswith("https://"):
        try:
            return safe_download_image(url), "remote"
        except Exception:
            return b"", "remote"
    return b"", "other"


def main() -> int:
    parser = argparse.ArgumentParser(description="旧图片记录迁移为私有资产（M33）")
    parser.add_argument("--download-remote", action="store_true", help="供应商 https 链接受控下载（默认关闭）")
    parser.add_argument("--dry-run", action="store_true", help="只统计不写库不落盘")
    args = parser.parse_args()

    repo = get_repository()
    if not isinstance(repo, SqlRepository):
        # memory 仓储无持久旧数据，迁移仅面向 sqlite/生产库
        reset_repository()
        init_db(get_engine())
        repo = get_repository()

    stats = {"migrated": 0, "kept": 0, "failed": 0, "already": 0, "skipped": 0}
    for record in _collect(repo):
        rid = record["id"]
        data, kind = _extract_bytes(record, args.download_remote)
        if kind == "already":
            stats["already"] += 1
            continue
        if kind == "other":
            stats["skipped"] += 1
            continue
        if not data or len(data) > MAX_IMAGE_BYTES or sniff_image_kind(data[:16]) is None:
            stats["kept"] += 1
            print(f"  #{rid}: 无原始字节（{kind}），图集 url 将显示「图片暂不可用」")
            continue
        ext = _sniff_ext(data)
        if args.dry_run:
            stats["migrated"] += 1
            print(f"  #{rid}: [dry-run] 将迁移 {kind} 来源 → assets/*.{ext}")
            continue
        try:
            key, backend = objects.save_asset(data, ext)
            repo.set_image_object(rid, key, ext)
            stats["migrated"] += 1
            print(f"  #{rid}: {kind} → {key}（{backend}）→ {CONTENT_URL.format(id=rid, ext=ext)}")
        except Exception as exc:
            stats["failed"] += 1
            print(f"  #{rid}: 迁移失败（{type(exc).__name__}）：{exc}")

    print(
        f"完成：migrated={stats['migrated']} already={stats['already']} "
        f"kept(无字节)={stats['kept']} failed={stats['failed']} skipped={stats['skipped']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())