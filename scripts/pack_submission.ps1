# scripts/pack_submission.ps1 —— 生成作品包（Windows PowerShell）
# 幂等：每次先清理 dist_submission/ 与旧 zip，再组装五目录并压缩
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Py = $null
foreach ($candidate in @('python', 'py')) {
    if (Get-Command $candidate -ErrorAction SilentlyContinue) { $Py = $candidate; break }
}
if (-not $Py) { throw '[pack] 错误: 未找到 python，无法打包' }

# PowerShell 5.1 通过管道向原生程序写 stdin 时默认用 ANSI 编码，中文会变成 '?'，这里显式用 UTF-8
$OutputEncoding = New-Object System.Text.UTF8Encoding($false)
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'

$PackScript = @'
import shutil
import sys
import zipfile
from pathlib import Path

root = Path(sys.argv[1]).resolve()
dist = root / "dist_submission"
zip_name = "出海罗盘+信风队+v6.0+联系方式.zip"
zip_path = root / zip_name
DIRS = ("ppt", "project", "video", "codearts_proof", "readme")

EXCLUDE_DIRS = {
    "node_modules", ".git", "data", "dist_submission", "test-results",
    "__pycache__", ".pytest_cache", ".mypy_cache", ".venv", "venv", "htmlcov",
}
EXCLUDE_SUFFIXES = (".pyc", ".pyo")
EXCLUDE_FILES = {".DS_Store"}


def ignore(src, names):
    src_path = Path(src)
    skipped = set()
    for name in names:
        child = src_path / name
        if child.is_dir():
            if name in EXCLUDE_DIRS or (name == "dist" and src_path.name == "frontend"):
                skipped.add(name)
        elif name in EXCLUDE_FILES or name.endswith(EXCLUDE_SUFFIXES):
            skipped.add(name)
    return skipped


def copy_item(src, dst):
    if src.is_dir():
        shutil.copytree(src, dst, ignore=ignore)
    else:
        shutil.copy2(src, dst)


def reset_output():
    if dist.exists():
        shutil.rmtree(dist)
    if zip_path.exists():
        zip_path.unlink()
    for name in DIRS:
        (dist / name).mkdir(parents=True, exist_ok=True)


def build_project():
    project = dist / "project"
    for item in ("backend", "frontend", "deploy", "scripts", "Dockerfile",
                 "docker-compose.yml", ".dockerignore", "README.md"):
        src = root / item
        if src.exists():
            copy_item(src, project / item)


def build_proof():
    proof = dist / "codearts_proof"
    shots = proof / "screenshots"
    shots.mkdir(parents=True, exist_ok=True)
    log_dir = root / "docs" / "codearts-log"
    if log_dir.is_dir():
        for log_file in sorted(log_dir.glob("*.md")):
            shutil.copy2(log_file, proof / log_file.name)
    shot_src = root / "docs" / "screenshots"
    if shot_src.is_dir():
        for entry in sorted(shot_src.iterdir()):
            copy_item(entry, shots / entry.name)


def build_readme():
    readme = root / "README.md"
    if readme.is_file():
        shutil.copy2(readme, dist / "readme" / "README.md")


def build_placeholders():
    (dist / "ppt" / "README.md").write_text(
        "# 演示文稿（PPT）\n\n"
        "本目录用于放置提交用演示文稿，需人工放入。\n\n"
        "- 文件建议命名：`出海罗盘-信风队-v6.0-答辩.pptx`（或 .pdf 导出件）\n"
        "- PPT 六大纲见 `docs/demo-script.md`，架构与数据模型见 `docs/architecture.md`\n"
        "- 打包脚本不会生成 PPT，请放入后重新执行 `scripts/pack_submission`\n",
        encoding="utf-8",
    )
    (dist / "video" / "README.md").write_text(
        "# 演示视频\n\n"
        "本目录用于放置演示视频，需人工放入。\n\n"
        "- 文件建议命名：`出海罗盘-信风队-v6.0-演示.mp4`（建议 3 分钟内、1080p）\n"
        "- 3 分钟分镜脚本见 `docs/demo-script.md`\n"
        "- 打包脚本不会生成视频，请放入后重新执行 `scripts/pack_submission`\n",
        encoding="utf-8",
    )


def make_zip():
    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(dist.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(dist).as_posix())


def report():
    print("[pack] 输出目录: %s" % dist)
    print("[pack] 压缩包: %s" % zip_path)
    for name in DIRS:
        files = sum(1 for p in (dist / name).rglob("*") if p.is_file())
        print("[pack]   %-15s %d 个文件" % (name + "/", files))
    print("[pack] 完成（ppt/、video/ 需人工放入素材）")


reset_output()
build_project()
build_proof()
build_readme()
build_placeholders()
make_zip()
report()
'@

$PackScript | & $Py - $Root
if ($LASTEXITCODE -ne 0) { throw '[pack] 错误: 打包失败' }