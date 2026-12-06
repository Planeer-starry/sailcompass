"""生成项目级 Skill 静态清单 `backend/app/skills_manifest.json`。

扫描 `.codeartsdoer/skills/*/SKILL.md` 的 frontmatter（name/description），
结合脚本内写死的来源与功能映射，输出可随镜像发布的只读快照。仅用标准库。

M24c 起每条目输出稳定 `id`（= 技能目录名），供 lifecycle 域与 GET /skills 投影使用。
"""
from __future__ import annotations

import json
import re
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SKILLS_DIR = PROJECT_ROOT / ".codeartsdoer" / "skills"
MANIFEST_PATH = PROJECT_ROOT / "backend" / "app" / "skills_manifest.json"

IMAGES_PROMPT = "backend/app/agents/prompts/image_agent.md"
IMAGES_ENDPOINT = "POST /api/v1/images/generate"

# 固定白名单：Skill 名 -> 来源。生成器写死，输出按 name 升序。
SKILL_SOURCES: dict[str, str] = {
    "commercial": "fal-ai-community/skills",
    "fal-models-catalog": "fal-ai-community/skills",
    "fal-prompting": "fal-ai-community/skills",
    "model-routing": "fal-ai-community/skills",
    "market-localized-copy": "本项目自建",
    "market-localized-imagery": "本项目自建",
    "product-link-intake": "本项目自建",
    "translate-materials": "本项目自建",
    # M20 换成真实原文的 scanner（scout 官方原文已不可得，已移除）
    "market-opportunity-scanner": "codejunkie99/prompt-skills（真实原文 26 行）",
    "agency-trend-researcher": "sammysparks000/skillshare（官方 GitHub 取真实 SKILL.md）",
}

# 固定白名单：Skill 名 -> 功能落点映射。
SKILL_USAGE: dict[str, list[dict[str, str]]] = {
    "commercial": [
        {"feature": "商品主图生成", "prompt": IMAGES_PROMPT, "endpoint": IMAGES_ENDPOINT},
        {"feature": "商品详情图生成", "prompt": IMAGES_PROMPT, "endpoint": IMAGES_ENDPOINT},
        {"feature": "商品场景图生成", "prompt": IMAGES_PROMPT, "endpoint": IMAGES_ENDPOINT},
    ],
    "fal-models-catalog": [
        {"feature": "智能生图模型选型", "prompt": IMAGES_PROMPT, "endpoint": IMAGES_ENDPOINT},
        {"feature": "商品详情图生成", "prompt": IMAGES_PROMPT, "endpoint": IMAGES_ENDPOINT},
        {"feature": "商品场景图生成", "prompt": IMAGES_PROMPT, "endpoint": IMAGES_ENDPOINT},
    ],
    "fal-prompting": [
        {"feature": "商品主图生成", "prompt": IMAGES_PROMPT, "endpoint": IMAGES_ENDPOINT},
        {"feature": "智能生图提示词撰写", "prompt": IMAGES_PROMPT, "endpoint": IMAGES_ENDPOINT},
        {"feature": "商品场景图生成", "prompt": IMAGES_PROMPT, "endpoint": IMAGES_ENDPOINT},
    ],
    "model-routing": [
        {"feature": "智能生图模型选型", "prompt": IMAGES_PROMPT, "endpoint": IMAGES_ENDPOINT},
        {"feature": "商品主图生成", "prompt": IMAGES_PROMPT, "endpoint": IMAGES_ENDPOINT},
        {"feature": "商品场景图生成", "prompt": IMAGES_PROMPT, "endpoint": IMAGES_ENDPOINT},
    ],
    "market-localized-copy": [
        {
            "feature": "上架文案分市场差异化",
            "prompt": "backend/app/agents/prompts/listing.md",
            "endpoint": "POST /api/v1/tasks",
        },
        {
            "feature": "商品文案翻译按市场本地化",
            "prompt": "backend/app/agents/prompts/translate.md",
            "endpoint": "POST /api/v1/translate",
        },
    ],
    "market-localized-imagery": [
        {
            "feature": "分市场商品图风格接入规范",
            "prompt": ".codeartsdoer/skills/market-localized-imagery/SKILL.md",
            "endpoint": IMAGES_ENDPOINT,
        },
    ],
    "product-link-intake": [
        {
            "feature": "从公开商品链接提取填表资料",
            "prompt": ".codeartsdoer/skills/product-link-intake/SKILL.md",
            "endpoint": "POST /api/v1/competitors/import",
        },
    ],
    "translate-materials": [
        {
            "feature": "5 种材料类型的翻译规范",
            "prompt": "backend/app/agents/prompts/translate.md",
            "endpoint": "POST /api/v1/translate",
        },
    ],
    "market-opportunity-scanner": [
        {
            "feature": "市场机会五维评分（需求/竞争/时机/护城河/单位经济）",
            "prompt": "backend/app/agents/prompts/opportunity_score.md",
            "endpoint": "GET /api/v1/dashboard/overview",
        },
    ],
    "agency-trend-researcher": [
        {
            "feature": "市场趋势研究框架（趋势识别/市场规模/竞争威胁）",
            "prompt": "backend/app/agents/prompts/opportunity_score.md",
            "endpoint": "GET /api/v1/dashboard/overview",
        },
    ],
}

# frontmatter 里的 `key: value`，value 取冒号后剩余全文。
_FRONTMATTER_LINE = re.compile(r"^\s*(name|description)\s*:\s*(.*)$")


def _strip_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in {"'", '"'}:
        return value[1:-1].strip()
    return value


def _parse_frontmatter(text: str) -> dict[str, str] | None:
    """解析首个 `---` 与下一个 `---` 之间的 name/description。"""
    lines = text.splitlines()
    start = None
    for idx, line in enumerate(lines):
        if line.strip() == "---":
            start = idx
            break
    if start is None:
        return None
    end = None
    for idx in range(start + 1, len(lines)):
        if lines[idx].strip() == "---":
            end = idx
            break
    if end is None:
        return None

    fields: dict[str, str] = {}
    for line in lines[start + 1 : end]:
        match = _FRONTMATTER_LINE.match(line)
        if match:
            fields[match.group(1)] = _strip_quotes(match.group(2))
    return fields


def build_manifest(skills_dir: Path, generated_at: str) -> dict:
    """按 C-MANIFEST-SCHEMA@1 生成清单；目录缺失或单条 Skill 不可解析时跳过。"""
    skills: list[dict] = []

    if not skills_dir.is_dir():
        print(f"skills directory not found: {skills_dir}", file=sys.stderr)
    else:
        for name in sorted(SKILL_SOURCES):
            skill_md = skills_dir / name / "SKILL.md"
            if not skill_md.is_file():
                print(f"skill not found, skipped: {name}", file=sys.stderr)
                continue
            try:
                fields = _parse_frontmatter(skill_md.read_text(encoding="utf-8"))
            except OSError as exc:
                print(f"skill unreadable, skipped: {name} ({exc})", file=sys.stderr)
                continue
            if not fields or not fields.get("name") or not fields.get("description"):
                print(f"skill frontmatter invalid, skipped: {name}", file=sys.stderr)
                continue

            skills.append(
                {
                    "id": name,
                    "name": fields["name"],
                    "description": fields["description"],
                    "source": SKILL_SOURCES[name],
                    "used_in": [dict(item) for item in SKILL_USAGE.get(name, [])],
                }
            )

    return {"generated_at": generated_at, "skills": skills}


def _dump_skills(skills: object) -> str:
    return json.dumps(skills, ensure_ascii=False, sort_keys=True)


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv

    if "--check" in args:
        existing = build_manifest(SKILLS_DIR, "")["skills"]
        if not MANIFEST_PATH.is_file():
            print("skills manifest missing", file=sys.stderr)
            return 1
        try:
            stored = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))["skills"]
        except (OSError, ValueError, KeyError, TypeError) as exc:
            print(f"skills manifest stale ({exc})", file=sys.stderr)
            return 1
        if _dump_skills(stored) == _dump_skills(existing):
            print("skills manifest is up to date")
            return 0
        print("skills manifest is stale", file=sys.stderr)
        return 1

    generated_at = datetime.now(timezone(timedelta(hours=8))).isoformat(timespec="seconds")
    manifest = build_manifest(SKILLS_DIR, generated_at)
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    print(MANIFEST_PATH)
    return 0


if __name__ == "__main__":
    sys.exit(main())
