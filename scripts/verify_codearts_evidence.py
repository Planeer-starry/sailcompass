"""Read-only inventory for the SailCompass competition handoff.

This checks a narrow set of local files, not CodeArts usage, Git authorship,
test outcomes or contest eligibility. No application imports, shell or network.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = "backend/app/skills_manifest.json"
SOURCE = ".codeartsdoer/skills"
SKILL_ID = re.compile(r"[a-z0-9][a-z0-9-]{0,79}")
LOG_LINK = re.compile(r"\((docs/codearts-log/M\d+[a-z]?-\d{4}-\d{2}-\d{2}\.md)\)")
# Fixed paths and patterns only. Never follow paths from a prompt, Pytest config or private log.
ANCHORS = (
    ("scripts/gen_skills_manifest.py", "def build_manifest("),
    ("backend/app/api/v1/skills.py", "def list_skills("),
    ("frontend/src/views/ImageStudio.vue", "reference_image:"),
    ("backend/app/api/v1/images_v1.py", "def _resolve_reference("),
    ("backend/app/api/v1/images_v1.py", "def generate_image_v1("),
    ("backend/app/agents/subject_lock.py", "def build_subject_anchor("),
    ("backend/app/domain/pipeline.py", "PIPELINE_STAGES_V2:"),
    ("backend/app/domain/pipeline.py", "STAGE_PREREQUISITES_V2:"),
    ("backend/app/api/v1/tasks_v1.py", "def _require_release("),
    ("backend/app/api/v1/tasks_v1.py", "def export_task_v1("),
)
# IDs relative to backend/. Printing this list does not run tests.
CASES = (
    "tests/api/test_v1_m17_skills.py::test_manifest_matches_contract",
    "tests/api/test_v1_m17_skills.py::test_skills_endpoint_returns_project_skills",
    "tests/api/test_v1_m22_image_consistency.py::test_generate_reference_image_has_top_priority",
    "tests/api/test_v1_m22_image_consistency.py::test_generate_source_asset_id_used",
    "tests/api/test_v1_m22_image_consistency.py::test_generate_first_image_used_as_reference_for_count3",
    "tests/api/test_v1_m22_image_consistency.py::test_generate_extract_failure_degrades_with_note",
    "tests/unit/test_m24a_pipeline.py::test_v2_stage_prerequisites_table_shape",
    "tests/api/test_v1_m24a_workflow_v2.py::test_v2_breakpoint_retry_from_listing_preserves_product_and_insight",
    "tests/api/test_sc500_offline.py::test_sc500_restart_export_and_reopen",
    "tests/api/test_sc500_offline.py::test_sc500_retry_after_sqlite_restart_reuses_completed_stages",
)


def local(relative: str) -> Path:
    path = ROOT
    for part in relative.split("/"):
        if not part or part in (".", "..") or "\\" in part or ":" in part:
            raise ValueError("拒绝非项目路径")
        path = path / part
        if path.is_symlink():
            raise ValueError(f"检测到符号链接，已停止读取：{relative}")
    if not path.resolve().is_relative_to(ROOT):
        raise ValueError("文件不在项目内")
    return path


def inventory() -> dict:
    fingerprints: dict[str, str] = {}
    texts: dict[str, str] = {}

    def read(relative: str) -> str:
        if relative not in texts:
            path = local(relative)
            if not path.is_file():
                raise ValueError(f"缺少项目文件：{relative}")
            raw = path.read_bytes()
            fingerprints[relative] = hashlib.sha256(raw).hexdigest()
            texts[relative] = raw.decode("utf-8-sig")
        return texts[relative]

    def anchor(relative: str, token: str) -> dict:
        for n, line in enumerate(read(relative).splitlines(), 1):
            if line.lstrip().startswith(token):
                return {"path": relative, "line": n, "symbol": token.rstrip("(:")}
        raise ValueError(f"未找到定位点：{relative} / {token}")

    manifest = json.loads(read(CATALOG))
    lock = json.loads(read("skills-lock.json"))["skills"]
    entries = manifest["skills"]
    if not isinstance(entries, list) or not entries or not isinstance(lock, dict):
        raise ValueError("技能清单或来源锁格式不符")
    ids = [entry["id"] for entry in entries]
    if any(not isinstance(name, str) or not SKILL_ID.fullmatch(name) for name in ids):
        raise ValueError("技能标识格式不符")
    folders = set()
    for path in local(SOURCE).iterdir():
        if path.is_symlink():
            raise ValueError("技能目录含符号链接")
        if SKILL_ID.fullmatch(path.name) and path.is_dir() and local(f"{SOURCE}/{path.name}/SKILL.md").is_file():
            folders.add(path.name)
    if len(ids) != len(set(ids)) or set(ids) != folders or not set(lock).issubset(folders):
        raise ValueError("技能目录、清单 ID 或来源锁键不一致，请复查，不要直接覆盖清单")

    skills = []
    for entry in sorted(entries, key=lambda item: item["id"]):
        name = entry["id"]
        path = f"{SOURCE}/{name}/SKILL.md"
        content = read(path).replace("\r\n", "\n")
        head = content.split("\n---\n", 1)[0]
        if not head.startswith("---\n") or f"name: {name}" not in head.splitlines() or entry["name"] != name:
            raise ValueError(f"技能名称与清单不符：{name}")
        if name in lock and lock[name]["source"] != entry["source"]:
            raise ValueError(f"技能来源与来源锁不符：{name}")
        source = entry["source"]
        if not isinstance(source, str) or not source.strip():
            raise ValueError(f"技能来源缺失：{name}")
        # This is the attribution in the supplied manifest, not an authorship determination.
        skills.append({"id": name, "project_label": source == "本项目自建", "lock_entry": name in lock, "path": path})

    locations = [anchor(path, token) for path, token in ANCHORS]
    for case in CASES:
        file, test = case.split("::")
        locations.append(anchor("backend/" + file, "def " + test + "("))

    links = sorted(set(LOG_LINK.findall(read("README.md"))))
    # Only check file existence. Never open the team's history, screenshots or Git internals.
    history = {
        "readme_log_links": links,
        "present_linked_logs": [path for path in links if local(path).is_file()],
        "git_metadata_present": (ROOT / ".git").exists(),
        "proof_folder_present": local("codearts_proof").is_dir(),
        "authenticity": "not_verified",
    }
    serialized = json.dumps(fingerprints, ensure_ascii=True, sort_keys=True, separators=(",", ":"))
    return {
        "scope": "local_source_only",
        "tests_executed_by_this_script": False,
        "catalog_generated_at": manifest["generated_at"],
        "skills": skills,
        "anchors": locations,
        "history": history,
        "sha256_by_file": dict(sorted(fingerprints.items())),
        "selected_files_sha256": hashlib.sha256(serialized.encode()).hexdigest(),
    }


def print_summary(data: dict) -> None:
    skills = data["skills"]
    history = data["history"]
    own = sum(item["project_label"] for item in skills)
    locked = sum(item["lock_entry"] for item in skills)
    print("出海罗盘｜本地源码核对（非码道使用证明）")
    print(f"技能目录与清单 ID 一致：{len(skills)} 项；标注自建 {own} 项；其他来源 {len(skills)-own} 项；来源锁有条目 {locked} 项")
    print(f"清单生成时间：{data['catalog_generated_at']}。这不是开发、调用或测试时间。")
    for label in (True, False):
        names = [s["id"] for s in skills if s["project_label"] == label]
        print(("自建标注：" if label else "其他来源：") + "、".join(names))
    print(f"已定位 {len(ANCHORS)} 个代码位置和 {len(CASES)} 个测试函数。未运行测试。")
    print(f"README 里程碑日志：{len(history['present_linked_logs'])}/{len(history['readme_log_links'])} 条链接在本包内有对应文件。")
    print(f"Git 元数据入口：{'存在' if history['git_metadata_present'] else '未见'}；"
          f"codearts_proof 目录：{'存在' if history['proof_folder_present'] else '未见'}。未读取或验证原始记录。")
    print(f"所选文件指纹：{data['selected_files_sha256']}")


def main() -> int:
    parser = argparse.ArgumentParser(description="只读检查技能文件与答辩代码定位点，不执行项目代码。")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--json", action="store_true", help="列出相对路径、行号和所选文件的 SHA-256")
    group.add_argument("--tests", action="store_true", help="只列出 backend/ 下的定向 pytest 节点，不运行")
    args = parser.parse_args()
    try:
        data = inventory()
    except (OSError, ValueError, TypeError, KeyError, AttributeError) as error:
        detail = str(error) if type(error) is ValueError else "文件不可读或清单格式有误"
        print(f"本地核对未完成：{detail}", file=sys.stderr)
        return 1
    if args.tests:
        print("\n".join(CASES))
    elif args.json:
        print(json.dumps(data, ensure_ascii=False, indent=2))
    else:
        print_summary(data)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

