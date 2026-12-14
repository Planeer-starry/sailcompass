#!/usr/bin/env python3
"""Assemble a local handoff without altering the source, PPT, video or proof directory."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
from dataclasses import dataclass
from pathlib import Path
from tempfile import NamedTemporaryFile
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile

PROJECT_FILES = {
    "README.md", "REFACTOR_SPEC.md", "交接必读.md", "二次开发指南.md",
    "skills-lock.json", ".env.example", ".dockerignore", ".gitignore",
    "Dockerfile", "docker-compose.yml", "run.sh", "pick_port.py",
    "start-windows.bat", "start-share-windows.bat", "start-mac.command",
}
PROJECT_DIRS = {"backend", "frontend", "deploy", "docs", "scripts", ".codeartsdoer"}
CACHE_DIRS = {
    ".git", ".venv", "venv", "node_modules", "dist", "test-results", "playwright-report",
    "__pycache__", ".pytest_cache", ".ruff_cache", ".mypy_cache", "coverage",
    "dist_submission", ".idea", ".vscode",
}
PRIVATE_SUFFIXES = {".pem", ".key", ".pfx", ".db", ".sqlite", ".sqlite3", ".wal", ".shm", ".log", ".pyc", ".pyo"}
NETWORK_SECRET = re.compile(
    rb"-----BEGIN (?:RSA |EC |OPENSSH |ENCRYPTED )?PRIVATE KEY-----"
    rb"|(?:sk-proj-|ghp_|github_pat_)[A-Za-z0-9_\-]{28,}|AKIA[0-9A-Z]{16}"
)
PROOF_TYPES = {".md", ".pdf", ".txt", ".png", ".jpg", ".jpeg", ".webp", ".json", ".csv"}
MAX_FILE_BYTES = 300 * 1024 * 1024
MAX_SCAN_BYTES = 5 * 1024 * 1024


@dataclass(frozen=True)
class Entry:
    path: Path
    name: str


def _private(path: Path) -> bool:
    name = path.name.lower()
    return (
        (name.startswith(".env") and name != ".env.example")
        or name in {"credentials.json", ".npmrc", ".pypirc", "id_rsa", "id_ed25519", ".ds_store"}
        or path.suffix.lower() in PRIVATE_SUFFIXES
        or ".timestamp-" in name
    )


def _check_file(path: Path) -> None:
    if not path.is_file() or path.is_symlink() or path.stat().st_size == 0:
        raise ValueError(f"不是有效文件：{path.name}")
    if path.stat().st_size > MAX_FILE_BYTES:
        raise ValueError(f"文件超过打包器单文件安全上限：{path.name}")
    if path.suffix.lower() in {".md", ".json", ".txt", ".ts", ".vue", ".py", ".yaml", ".yml", ".csv", ".toml"}:
        with path.open("rb") as reader:
            if NETWORK_SECRET.search(reader.read(MAX_SCAN_BYTES)):
                raise ValueError(f"疑似有真实凭据，先检查并脱敏：{path.name}")


def project_entries(root: Path, exclude_output: Path) -> list[Entry]:
    result: list[Entry] = []
    for name in sorted(PROJECT_FILES):
        p = root / name
        if p.is_file() and not p.is_symlink():
            _check_file(p)
            result.append(Entry(p, f"project/{name}"))
    for name in sorted(PROJECT_DIRS):
        top = root / name
        if not top.is_dir() or top.is_symlink():
            continue
        for area, dirs, files in os.walk(top, followlinks=False):
            current = Path(area)
            dirs[:] = [
                d for d in sorted(dirs)
                if d not in CACHE_DIRS
                and not (current / d).is_symlink()
                and (current / d).relative_to(root).as_posix()
                not in {"backend/data", "frontend/generated", "docs/screenshots", "docs/codearts-log"}
            ]
            for f in sorted(files):
                p = current / f
                if p == exclude_output or p.is_symlink() or _private(p):
                    continue
                if p.stat().st_size:
                    _check_file(p)
                result.append(Entry(p, "project/" + p.relative_to(root).as_posix()))
    required = {"project/frontend/src/data/reportWorkflow.ts", "project/backend/requirements.txt",
                "project/docs/finals/线下评分对照.md"}
    if required - {e.name for e in result}:
        raise ValueError("请在本次完整 SailCompass 源码解压目录运行；核心源文件缺失。")
    return result


def proof_entries(folder: Path) -> list[Entry]:
    if not folder.is_dir() or folder.is_symlink():
        raise ValueError("码道证据需指定团队已确认、已脱敏的本地目录。")
    result = []
    for p in sorted(folder.rglob("*")):
        rel = p.relative_to(folder)
        if not p.is_file() or p.is_symlink() or any(
            part.startswith(".") for part in rel.parts
        ) or _private(p):
            continue
        if rel.name.lower() in {"readme.md", "placeholder.md", "占位.md"} and len(rel.parts) == 1:
            continue
        if p.suffix.lower() in PROOF_TYPES:
            _check_file(p)
            result.append(Entry(p, "codearts_proof/" + rel.as_posix()))
    if not result:
        raise ValueError("没有找到可打包的实际码道证据文件；README 占位不算证据。")
    return result


def _external_file(path: Path, suffixes: set[str], area: str) -> Entry:
    if path.suffix.lower() not in suffixes:
        raise ValueError(f"{area} 文件类型不支持：{path.suffix}")
    _check_file(path)
    with path.open("rb") as reader:
        start = reader.read(12)
    if path.suffix.lower() == ".pptx":
        with ZipFile(path) as deck:
            if "ppt/presentation.xml" not in deck.namelist():
                raise ValueError("PPTX 容器不含 PowerPoint 演示结构。")
    elif path.suffix.lower() == ".pdf" and not start.startswith(b"%PDF-"):
        raise ValueError("PDF 文件头不匹配。")
    elif path.suffix.lower() == ".mp4" and start[4:8] != b"ftyp":
        raise ValueError("MP4 文件头不匹配。")
    return Entry(path, f"{area}/{path.name}")


def digest(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as r:
        for block in iter(lambda: r.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def main() -> int:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    p.add_argument("--out", type=Path, required=True)
    p.add_argument("--ppt", type=Path, help="正式主讲 PPTX 或 PDF")
    p.add_argument("--video", type=Path, help="团队审核通过的完整演示 MP4；不是短转场片")
    p.add_argument("--codearts-proof", type=Path, help="实际 CodeArts 过程证据目录（先脱敏）")
    p.add_argument("--draft", action="store_true", help="可缺材料，仅生成内部检查包，禁止当作正式包")
    args = p.parse_args()
    root = args.root.resolve()
    out = args.out.resolve()
    original = tuple(n for n, f in (("答辩 PPT", args.ppt), ("完整演示视频", args.video),
                                     ("真实码道证据", args.codearts_proof)) if not f)
    if out.suffix.lower() != ".zip":
        p.error("输出文件必须以 .zip 结尾。")
    if out.is_relative_to(root):
        p.error("输出请放在项目目录之外，例如 --out ../SailCompass-final.zip。")
    if out.exists():
        p.error("不覆盖旧包，请换新的输出文件名。")
    if original and not args.draft:
        p.error("缺少：" + "、".join(original) + "。仅做内部检查才可用 --draft。")
    temp_path = None
    try:
        entries = project_entries(root, out)
        if args.ppt:
            entries.append(_external_file(args.ppt, {".pptx", ".pdf"}, "ppt"))
        if args.video:
            entries.append(_external_file(args.video, {".mp4"}, "video"))
        if args.codearts_proof:
            entries.extend(proof_entries(args.codearts_proof))
        names = [entry.name.casefold() for entry in entries]
        if len(set(names)) != len(names):
            raise ValueError("发现大小写不一致的重名材料，请先整理文件名。")
        manifest = {
            "kind": "内部草稿，不能正式提交" if args.draft else "材料已组装，尚未按组委会规则审核",
            "missing_materials": list(original),
            "disclosure": "本工具不会生成、认证或代提交 CodeArts 过程证据，不验证 MP4 时长或参赛资格。",
            "entries": [{"path": e.name, "bytes": e.path.stat().st_size, "sha256": digest(e.path)} for e in entries],
        }
        out.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=out.parent, prefix=".sailbundle-", suffix=".tmp", delete=False) as temp:
            temp_path = Path(temp.name)
        with ZipFile(temp_path, "w", ZIP_DEFLATED, compresslevel=6) as z:
            for entry in entries:
                z.write(entry.path, entry.name)
            z.writestr("readme/材料清单.json", json.dumps(manifest, ensure_ascii=False, indent=2))
        with ZipFile(temp_path) as z:
            if z.testzip():
                raise ValueError("压缩包校验失败。")
        with temp_path.open("rb") as reader, out.open("xb") as writer:
            while block := reader.read(1024 * 1024):
                writer.write(block)
        print(f"{manifest['kind']}：{out}（共 {len(entries)} 件原始文件）")
        if original:
            print("仍缺：" + "、".join(original))
        return 0
    except (ValueError, OSError, BadZipFile) as error:
        p.exit(2, f"打包停止：{error}\n")
    finally:
        if temp_path is not None:
            temp_path.unlink(missing_ok=True)


if __name__ == "__main__":
    raise SystemExit(main())
