"""Project files are scoped by authenticated owner and an existing, visible report.

Use the existing account-scoped JSON store with a dedicated namespace. No copy of
a generated image, model credentials, original upload, or private source URL.
"""
import hashlib
import time
from pathlib import PurePath
from typing import Literal
from urllib.parse import urlsplit

from fastapi import APIRouter, File, Request, Response, UploadFile
from pydantic import BaseModel, ConfigDict, Field, PositiveInt

from ... import auth
from ...domain import brand_operations as brand
from ...market_research import jobs
from ...storage.repository import get_repository
from ._access import require_task, viewer
from .errors import ApiError
from .file_intake import read_attachment
from .images_v1 import _gallery_url
from .schemas import BrandBriefModel

router = APIRouter(prefix="/api/v1/projects", tags=["projects"])


def _owner(request):
    if viewer(request) in ("admin", "user"):
        user_id = auth.current_user_id(request)
        if user_id:
            return user_id
    raise ApiError("AUTH_REQUIRED", "登录后才能访问商品项目。", 401)


def _project(request, task_id):
    owner = _owner(request)
    task = require_task(request, task_id)
    return owner, task, get_repository()


def _scope(task_id):
    return "project/" + task_id


def _same_product(task, product):
    def normalize(text):
        return "".join(text.split()).casefold()

    if not product or normalize(task["info"]["product"]) != normalize(product):
        raise ApiError("PRODUCT_MISMATCH", "商品名与项目不一致，请先核对资料。", 422)


def _save(repo, owner, task_id, kind, label, data, key="current"):
    repo.selection.put(owner, _scope(task_id), kind + "/" + key, {
        "task_id": task_id, "kind": kind, "label": label, "created": time.time(), "data": data,
    })


def _images(repo, owner, items, limit=60):
    result = []
    for item in items:
        if item["kind"] != "image":
            continue
        asset = repo.get_image(item["data"]["id"])
        if not asset or asset["owner_id"] != owner or asset["kind"] == "source":
            continue
        url = _gallery_url(repo, asset)
        if url.startswith("/api/v1/images/"):
            result.append({**{k: asset[k] for k in ("id", "kind", "scene", "demo", "created_at")}, "url": url})
        if len(result) >= limit:
            break
    return result


@router.get("/overview")
def overview(request: Request, response: Response):
    owner = _owner(request)
    response.headers["Cache-Control"] = "private, no-store"
    repo = get_repository()
    projects = []
    for report in repo.list_tasks(8, owner_id=owner):
        task_id = report["id"]
        task = repo.get_task(task_id)
        if not task:
            continue
        items = sorted(repo.selection.list(owner, _scope(task_id)), key=lambda row: row["created"], reverse=True)
        covers = _images(repo, owner, items, 1)
        projects.append({
            "id": task_id, "review": (task.get("compliance_review") or {}).get("state", "unknown"),
            "missing_market": not report["info"].get("market"),
            "pending": repo.pending_compliance_count(task_id),
            "cover": covers[0]["url"] if covers else "",
            "actions": sum(i["kind"] == "operation" and i["data"]["status"] == "pending" for i in items),
            "completed": sum(bool(task["result"].get(k)) for k in ("product", "insight", "listing", "compliance_raw")),
            "demo": report["demo"],
        })
    member = repo.get_plan_membership(owner) or {}
    expires = member.get("expires_at") or None
    state = member.get("status", "none")
    if state == "active" and (expires or 0) <= time.time():
        state = "expired"
    return {"projects": projects, "membership": {"expires_at": expires, "status": state},
            "archive": repo.archive_counts(owner)}


@router.get("/{task_id}")
def project_files(task_id: str, request: Request, response: Response):
    owner, _, repo = _project(request, task_id)
    response.headers["Cache-Control"] = "private, no-store"
    items = sorted(repo.selection.list(owner, _scope(task_id)), key=lambda row: row["created"], reverse=True)
    files = {"brand": None, "images": _images(repo, owner, items), "operations": [], "documents": [],
             "comparisons": [], "forecasts": [], "research": [], "reports": [], "activity": []}
    for item in items:
        kind, data = item["kind"], item["data"]
        if kind == "brand":
            files["brand"] = data
        elif kind == "report":
            task = repo.get_task(data["id"])
            if not task or task["owner_id"] != owner:
                continue
            files["reports"].append({"id": data["id"], "status": task["status"], "created": task["created"],
                                     "demo": bool(task["result"].get("demo"))})
        elif kind == "research":
            job = repo.selection.get(owner, jobs.KIND, data["id"])
            if not job or not job.get("report"):
                continue
            report = job["report"]
            files["research"].append({"id": data["id"], "keyword": report["keyword"], "market": report["market"],
                                      "collected_at": report["collected_at"], "count": len(report["ranking"])})
        elif kind in ("operation", "document", "comparison", "forecast"):
            files[kind + "s"].append({**data, "created": item["created"]})
        elif kind == "image" and not any(i["id"] == data["id"] for i in files["images"]):
            continue
        files["activity"].append({"created": item["created"], "label": item["label"]})
    files["operations"].sort(key=lambda op: op["day"])
    return files


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Images(Input):
    ids: list[PositiveInt] = Field(min_length=1, max_length=60)


@router.post("/{task_id}/images", status_code=204)
def link_images(task_id: str, body: Images, request: Request):
    owner, _, repo = _project(request, task_id)
    keys = list(dict.fromkeys(body.ids))
    for key in keys:
        asset = repo.get_image(key)
        if not asset or asset["owner_id"] != owner or asset["kind"] == "source":
            raise ApiError("NOT_FOUND", "图片不可用，请刷新图集后重试。", 404)
    for key in reversed(keys):
        _save(repo, owner, task_id, "image", "关联商品图片", {"id": key}, str(key))


class Plan(Input):
    plan_markdown: str = Field(min_length=1, max_length=16000)
    demo: bool


class Snapshot(Input):
    brief: BrandBriefModel
    plan: Plan
    edited: bool = False


@router.post("/{task_id}/brand", status_code=204)
def save_plan(task_id: str, body: Snapshot, request: Request):
    owner, task, repo = _project(request, task_id)
    _same_product(task, body.brief.product)
    try:
        brief = brand.normalize_brief(body.brief.model_dump())
        brand.normalize_export_payload(brief["product"], body.plan.plan_markdown)
    except brand.BrandValidationError as exc:
        raise ApiError("VALIDATION_ERROR", "请检查品牌方案。", 422, exc.details) from exc
    _save(repo, owner, task_id, "brand", "保存品牌方案", {**body.model_dump(), "brief": brief})


class Operation(Input):
    id: str = Field(min_length=1, max_length=120)
    title: str = Field(min_length=1, max_length=500)
    day: str = Field(min_length=1, max_length=60)
    channel: str = Field(max_length=150)
    status: Literal["pending", "done"]


@router.post("/{task_id}/operations", status_code=204)
def save_operation(task_id: str, body: Operation, request: Request):
    owner, _, repo = _project(request, task_id)
    _save(repo, owner, task_id, "operation", "完成运营任务" if body.status == "done" else "更新运营任务",
          body.model_dump(), body.id)


class Link(Input):
    id: str = Field(min_length=1, max_length=100)


@router.post("/{task_id}/reports", status_code=204)
def link_report(task_id: str, body: Link, request: Request):
    owner, task, repo = _project(request, task_id)
    other = require_task(request, body.id)
    if body.id == task_id:
        raise ApiError("VALIDATION_ERROR", "当前报告已在此项目中。", 422)
    _same_product(task, other["info"]["product"])
    _save(repo, owner, task_id, "report", "关联同款商品报告", body.model_dump(), body.id)


@router.post("/{task_id}/research", status_code=204)
def link_research(task_id: str, body: Link, request: Request):
    owner, _, repo = _project(request, task_id)
    research = repo.selection.get(owner, jobs.KIND, body.id)
    if not research or not research.get("report"):
        raise ApiError("NOT_FOUND", "调研结果不可用。", 404)
    _save(repo, owner, task_id, "research", "关联市场调研", body.model_dump(), body.id)


class Comparison(Input):
    product: str = Field(min_length=1, max_length=150)
    names: list[str] = Field(min_length=1, max_length=20)
    sources: list[str] = Field(max_length=20)
    summary: str = Field(min_length=1, max_length=8000)
    demo: bool


@router.post("/{task_id}/comparisons", status_code=204)
def save_comparison(task_id: str, body: Comparison, request: Request):
    owner, task, repo = _project(request, task_id)
    _same_product(task, body.product)
    if any(len(n) > 300 for n in body.names):
        raise ApiError("VALIDATION_ERROR", "竞品名称过长。", 422)
    for url in body.sources:
        try:
            parts = urlsplit(url)
            if len(url) > 2048 or parts.scheme not in ("https", "http") or not parts.hostname or parts.username:
                raise ValueError
        except ValueError as exc:
            raise ApiError("VALIDATION_ERROR", "竞品来源链接无效。", 422) from exc
    key = hashlib.sha256(body.model_dump_json().encode()).hexdigest()
    _save(repo, owner, task_id, "comparison", "保存竞品对比摘要", body.model_dump(), key)


@router.post("/{task_id}/documents", status_code=204)
def attach_document(task_id: str, request: Request, file: UploadFile = File(...)):
    owner, _, repo = _project(request, task_id)
    extracted = read_attachment(file)
    text = extracted["text"].strip()
    if not text:
        raise ApiError("VALIDATION_ERROR", "未读到可归档的文字。", 422)
    key = hashlib.sha256(text.encode()).hexdigest()
    data = {"name": PurePath(file.filename or "附件").name[:180], "id": key, "text": text,
            "truncated": extracted["truncated"]}
    _save(repo, owner, task_id, "document", "归档附件摘录", data, key)
