"""M17 验收：项目 Skill 静态清单与公开展示接口。

覆盖 C-MANIFEST-SCHEMA@1（Skill 字段与固定映射、相对路径、generated_at 格式）、
C-SKILLS-API@1（200/total、访客可访问、字段白名单投影、Cache-Control、清单缺失/损坏降级）、
C-GEN-CLI@1（--check 通过、重复生成稳定、目录缺失输出空清单）。
"""
from __future__ import annotations

import importlib
import importlib.util
import json
import re
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app

PROJECT_ROOT = Path(__file__).resolve().parents[3]
MANIFEST_PATH = PROJECT_ROOT / "backend" / "app" / "skills_manifest.json"
GENERATOR_PATH = PROJECT_ROOT / "scripts" / "gen_skills_manifest.py"
SKILLS_PATH = "/api/v1/skills"
SKILLS_MODULE = "app.api.v1.skills"

IMAGE_PROMPT = "backend/app/agents/prompts/image_agent.md"
IMAGE_ENDPOINT = "POST /api/v1/images/generate"

EXPECTED_USAGE = {
    "commercial": {
        "商品主图生成": (IMAGE_PROMPT, IMAGE_ENDPOINT),
        "商品详情图生成": (IMAGE_PROMPT, IMAGE_ENDPOINT),
        "商品场景图生成": (IMAGE_PROMPT, IMAGE_ENDPOINT),
    },
    "fal-models-catalog": {
        "智能生图模型选型": (IMAGE_PROMPT, IMAGE_ENDPOINT),
        "商品详情图生成": (IMAGE_PROMPT, IMAGE_ENDPOINT),
        "商品场景图生成": (IMAGE_PROMPT, IMAGE_ENDPOINT),
    },
    "fal-prompting": {
        "商品主图生成": (IMAGE_PROMPT, IMAGE_ENDPOINT),
        "智能生图提示词撰写": (IMAGE_PROMPT, IMAGE_ENDPOINT),
        "商品场景图生成": (IMAGE_PROMPT, IMAGE_ENDPOINT),
    },
    "model-routing": {
        "智能生图模型选型": (IMAGE_PROMPT, IMAGE_ENDPOINT),
        "商品主图生成": (IMAGE_PROMPT, IMAGE_ENDPOINT),
        "商品场景图生成": (IMAGE_PROMPT, IMAGE_ENDPOINT),
    },
    "market-localized-copy": {
        "上架文案分市场差异化": ("backend/app/agents/prompts/listing.md", "POST /api/v1/tasks"),
        "商品文案翻译按市场本地化": ("backend/app/agents/prompts/translate.md", "POST /api/v1/translate"),
    },
    "market-localized-imagery": {
        "分市场商品图风格接入规范": (".codeartsdoer/skills/market-localized-imagery/SKILL.md", IMAGE_ENDPOINT),
    },
    "product-link-intake": {
        "从公开商品链接提取填表资料": (
            ".codeartsdoer/skills/product-link-intake/SKILL.md", "POST /api/v1/competitors/import",
        ),
    },
    "translate-materials": {
        "5 种材料类型的翻译规范": ("backend/app/agents/prompts/translate.md", "POST /api/v1/translate"),
    },
    "market-opportunity-scanner": {
        "市场机会五维评分（需求/竞争/时机/护城河/单位经济）": (
            "backend/app/agents/prompts/opportunity_score.md",
            "GET /api/v1/dashboard/overview",
        ),
    },
    "agency-trend-researcher": {
        "市场趋势研究框架（趋势识别/市场规模/竞争威胁）": (
            "backend/app/agents/prompts/opportunity_score.md",
            "GET /api/v1/dashboard/overview",
        ),
    },
}

ALLOWED_SOURCES = {
    "fal-ai-community/skills",
    "本项目自建",
    "codejunkie99/prompt-skills（真实原文 26 行）",
    "sammysparks000/skillshare（官方 GitHub 取真实 SKILL.md）",
}
GENERATED_AT_RE = re.compile(r"^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}\+08:00$")
ENDPOINT_RE = re.compile(r"^[A-Z]+ /\S+$")
WINDOWS_ABS_RE = re.compile(r"^[A-Za-z]:[\\/]")


def _load_manifest() -> tuple[dict, str]:
    raw = MANIFEST_PATH.read_text(encoding="utf-8")
    return json.loads(raw), raw


def _point_manifest(monkeypatch, app_dir: Path) -> Path:
    """把接口运行时清单位置重定向到临时目录，避免改动仓库内真实清单。"""
    module = importlib.import_module(SKILLS_MODULE)
    fake_file = app_dir / "api" / "v1" / "skills.py"
    fake_file.parent.mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(module, "__file__", str(fake_file))
    manifest = app_dir / "skills_manifest.json"
    for name in ("MANIFEST_PATH", "_MANIFEST_PATH"):
        if hasattr(module, name):
            monkeypatch.setattr(module, name, manifest)
    return manifest


def _write_manifest(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if isinstance(payload, str):
        path.write_text(payload, encoding="utf-8")
    else:
        path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")


def test_manifest_matches_contract() -> None:
    """清单结构、固定白名单映射与路径约束符合 C-MANIFEST-SCHEMA@1。"""
    manifest, raw = _load_manifest()

    assert set(manifest) == {"generated_at", "skills"}
    assert GENERATED_AT_RE.match(manifest["generated_at"])
    assert datetime.fromisoformat(manifest["generated_at"]).utcoffset() == timedelta(hours=8)
    assert raw.endswith("\n") and not raw.endswith("\n\n")

    skills = manifest["skills"]
    assert isinstance(skills, list)
    assert [item["name"] for item in skills] == sorted(item["name"] for item in skills)
    assert {item["name"] for item in skills} == set(EXPECTED_USAGE)
    assert len(skills) == len(EXPECTED_USAGE)

    for skill in skills:
        assert set(skill) == {"id", "name", "description", "source", "used_in"}
        assert isinstance(skill["id"], str) and skill["id"]
        assert isinstance(skill["name"], str) and skill["name"]
        assert isinstance(skill["description"], str) and skill["description"]
        assert skill["source"] in ALLOWED_SOURCES

        expected = EXPECTED_USAGE[skill["name"]]
        assert isinstance(skill["used_in"], list)
        assert len(skill["used_in"]) == len(expected)
        actual = {}
        for entry in skill["used_in"]:
            assert set(entry) == {"feature", "prompt", "endpoint"}
            assert all(isinstance(value, str) and value for value in entry.values())
            assert ENDPOINT_RE.match(entry["endpoint"])
            prompt = entry["prompt"]
            assert not prompt.startswith(("/", "\\"))
            assert not WINDOWS_ABS_RE.match(prompt)
            assert "\\" not in prompt
            assert ".." not in Path(prompt).parts
            actual[entry["feature"]] = (prompt, entry["endpoint"])
        assert actual == expected


def test_generator_check_passes() -> None:
    """仓库清单与当前 Skill 源一致，--check 以 0 退出。"""
    result = subprocess.run(
        [sys.executable, str(GENERATOR_PATH), "--check"],
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr
    assert "skills manifest is up to date" in result.stdout


def test_generator_build_is_stable() -> None:
    """重复生成仅 generated_at 变化，skills 与仓库内清单一致。"""
    spec = importlib.util.spec_from_file_location("m17_gen_skills_manifest", GENERATOR_PATH)
    assert spec is not None and spec.loader is not None
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)

    first = generator.build_manifest(generator.SKILLS_DIR, "2026-12-02T10:00:00+08:00")
    second = generator.build_manifest(generator.SKILLS_DIR, "2026-12-03T11:30:00+08:00")

    assert first["skills"] == second["skills"]
    on_disk, _ = _load_manifest()
    assert first["skills"] == on_disk["skills"]
    assert first["generated_at"] == "2026-12-02T10:00:00+08:00"


def test_generator_missing_skills_dir_returns_empty(tmp_path) -> None:
    """Skill 目录不存在时输出空清单而不是崩溃。"""
    spec = importlib.util.spec_from_file_location("m17_gen_skills_manifest_empty", GENERATOR_PATH)
    assert spec is not None and spec.loader is not None
    generator = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(generator)

    manifest = generator.build_manifest(tmp_path / "absent", "2026-12-02T10:00:00+08:00")
    assert manifest == {"generated_at": "2026-12-02T10:00:00+08:00", "skills": []}


def test_skills_endpoint_returns_project_skills(client) -> None:
    """公开接口返回 200、项目 Skill 与字段白名单投影。"""
    response = client.get(SKILLS_PATH)
    assert response.status_code == 200, response.text

    body = response.json()
    assert set(body) == {"skills", "total", "can_manage", "generated_at"}
    assert body["total"] == len(body["skills"]) == len(EXPECTED_USAGE)
    assert body["generated_at"] == _load_manifest()[0]["generated_at"]
    assert {item["name"] for item in body["skills"]} == set(EXPECTED_USAGE)

    for item in body["skills"]:
        assert set(item) == {"id", "name", "description", "source", "used_in", "lifecycle"}
        # M24c：无 lifecycle 行时默认启用、修订 1（读不写库）
        assert item["lifecycle"] == {"id": item["id"], "enabled": True, "revision": 1}
        for entry in item["used_in"]:
            assert set(entry) == {"feature", "prompt", "endpoint"}


def test_skills_endpoint_is_public_to_guest() -> None:
    """未携带任何会话或 App-Key 的访客也可读到完整展示数据。"""
    with TestClient(app) as guest:
        response = guest.get(SKILLS_PATH)

    assert response.status_code == 200, response.text
    assert response.json()["total"] == len(EXPECTED_USAGE)


def test_skills_endpoint_sets_no_cache(client) -> None:
    """成功响应必须带 Cache-Control: no-cache。"""
    response = client.get(SKILLS_PATH)
    assert response.status_code == 200, response.text
    assert "no-cache" in response.headers.get("cache-control", "").lower()


def test_skills_endpoint_degrades_when_manifest_missing(client, monkeypatch, tmp_path) -> None:
    """清单文件缺失时降级为空结果，且不返回 5xx。"""
    _point_manifest(monkeypatch, tmp_path / "app")

    response = client.get(SKILLS_PATH)
    assert response.status_code == 200, response.text
    assert response.json() == {"skills": [], "total": 0, "can_manage": False}
    assert "no-cache" in response.headers.get("cache-control", "").lower()


@pytest.mark.parametrize(
    "bad_payload",
    [
        "",
        "{not json",
        "[]",
        '"text"',
        '{"skills": "oops"}',
        '{"skills": [1]}',
        '{"skills": [{"name": "commercial"}]}',
    ],
    ids=["empty", "broken", "list", "scalar", "skills-not-array", "entry-not-object", "entry-missing-keys"],
)
def test_skills_endpoint_degrades_on_corrupt_manifest(client, monkeypatch, tmp_path, bad_payload) -> None:
    """清单 JSON 损坏或结构非法时降级为空结果，且不返回 5xx。"""
    manifest = _point_manifest(monkeypatch, tmp_path / "app")
    _write_manifest(manifest, bad_payload)

    response = client.get(SKILLS_PATH)
    assert response.status_code == 200, response.text
    assert response.json() == {"skills": [], "total": 0, "can_manage": False}
    assert "no-cache" in response.headers.get("cache-control", "").lower()


def test_skills_endpoint_projects_only_whitelisted_fields(client, monkeypatch, tmp_path) -> None:
    """绝对路径的 used_in 条目被丢弃，额外字段不进入响应。"""
    manifest = _point_manifest(monkeypatch, tmp_path / "app")
    _write_manifest(
        manifest,
        {
            "generated_at": "2026-12-02T10:00:00+08:00",
            "skills": [
                {
                    "id": "commercial",
                    "name": "commercial",
                    "description": "商品图生成",
                    "source": "fal-ai-community/skills",
                    "extra": "must-be-dropped",
                    "used_in": [
                        {
                            "feature": "商品主图生成",
                            "prompt": "/srv/skills/image_agent.md",
                            "endpoint": "POST /api/v1/images/generate",
                        },
                        {
                            "feature": "商品详情图生成",
                            "prompt": "C:\\skills\\image_agent.md",
                            "endpoint": "POST /api/v1/images/generate",
                        },
                        {
                            "feature": "商品场景图生成",
                            "prompt": IMAGE_PROMPT,
                            "endpoint": IMAGE_ENDPOINT,
                            "note": "must-be-dropped",
                        },
                    ],
                }
            ],
        },
    )

    response = client.get(SKILLS_PATH)
    assert response.status_code == 200, response.text

    body = response.json()
    assert body["total"] == len(body["skills"]) == 1
    skill = body["skills"][0]
    assert set(skill) == {"id", "name", "description", "source", "used_in", "lifecycle"}
    assert skill["id"] == "commercial"
    assert skill["lifecycle"]["id"] == "commercial" and skill["lifecycle"]["enabled"] is True
    assert len(skill["used_in"]) == 1
    assert skill["used_in"][0] == {
        "feature": "商品场景图生成",
        "prompt": IMAGE_PROMPT,
        "endpoint": IMAGE_ENDPOINT,
    }
