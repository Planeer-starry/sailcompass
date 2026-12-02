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
    return Path(prompt).is_absolute() or bool(_WINDOWS_ABS.match(prompt))


def _project_used_in(items) -> list[dict]:
    if not isinstance(items, list):
        raise ValueError("used_in is not a list")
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
        if not valid:
            continue
        if _is_absolute_prompt(entry["prompt"]):
            continue
        projected.append(entry)
    return projected


def _project_skill(item) -> dict:
    if not isinstance(item, dict):
        raise ValueError("skill is not an object")
    projected: dict = {}
    for key in _SKILL_KEYS:
        if key not in item:
            continue
        value = item[key]
        if key == "used_in":
            projected[key] = _project_used_in(value)
        elif isinstance(value, str):
            projected[key] = value
    return projected



def _response(skills: list[dict], generated_at: str | None = None) -> JSONResponse:
    body: dict = {"skills": skills, "total": len(skills)}
    if generated_at is not None:
        body["generated_at"] = generated_at
    return JSONResponse(content=body, headers={"Cache-Control": "no-cache"})


@router.get("/api/v1/skills")
def list_skills():
    """返回静态 Skill 清单的字段白名单投影；任何清单问题均降级为空结果。"""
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
    try:
        projected = [_project_skill(item) for item in skills]
    except ValueError:
        return _response([])
    generated_at = data.get("generated_at")
    if not isinstance(generated_at, str):
        generated_at = ""
    return _response(projected, generated_at)