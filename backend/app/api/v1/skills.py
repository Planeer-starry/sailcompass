"""M17：公开只读 Skill 展示接口，运行时只读随镜像发布的静态清单。"""
import json
import re
from pathlib import Path

from fastapi import APIRouter
from fastapi.responses import JSONResponse

router = APIRouter()

_MANIFEST_PATH = Path(__file__).resolve().parents[2] / "skills_manifest.json"
_WINDOWS_ABS = re.compile(r"^[A-Za-z]:[\\/]")
_SKILL_KEYS = ("name", "description", "source", "used_in")
_USED_IN_KEYS = ("feature", "prompt", "endpoint")


def _is_absolute_prompt(prompt: str) -> bool:
    return (
        prompt.startswith("/")
        or Path(prompt).is_absolute()
        or bool(_WINDOWS_ABS.match(prompt))
    )


def _project_used_in(items: list) -> list[dict]:
    projected: list[dict] = []
    for item in items:
        if not isinstance(item, dict):
            continue
        entry: dict[str, str] = {}
        valid = True
        for key in _USED_IN_KEYS:
            value = item.get(key)
            if not isinstance(value, str) or not value:
                valid = False
                break
            entry[key] = value
        if not valid or _is_absolute_prompt(entry["prompt"]):
            continue
        projected.append(entry)
    return projected


def _project_skill(item) -> dict | None:
    if not isinstance(item, dict):
        return None
    if any(key not in item for key in _SKILL_KEYS):
        return None
    if not isinstance(item["used_in"], list):
        return None
    for key in ("name", "description", "source"):
        if not isinstance(item[key], str):
            return None
    return {
        "name": item["name"],
        "description": item["description"],
        "source": item["source"],
        "used_in": _project_used_in(item["used_in"]),
    }


def _response(skills: list[dict], generated_at: str | None = None) -> JSONResponse:
    body: dict = {"skills": skills, "total": len(skills)}
    if generated_at is not None:
        body["generated_at"] = generated_at
    return JSONResponse(content=body, headers={"Cache-Control": "no-cache"})


@router.get("/api/v1/skills")
def list_skills():
    """返回静态 Skill 清单的字段白名单投影；顶层清单不可用时降级为空结果。"""
    try:
        with _MANIFEST_PATH.open("r", encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError):
        return _response([])
    if not isinstance(data, dict):
        return _response([])
    skills = data.get("skills")
    if not isinstance(skills, list):
        return _response([])
    projected = [item for item in (_project_skill(raw) for raw in skills) if item is not None]
    if not projected:
        return _response([])
    generated_at = data.get("generated_at")
    if not isinstance(generated_at, str):
        generated_at = ""
    return _response(projected, generated_at)