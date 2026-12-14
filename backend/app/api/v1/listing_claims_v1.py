"""Read-only, task-scoped Listing evidence. No model, OCR, storage or approval actions."""
from hashlib import sha256
from typing import Literal

from fastapi import APIRouter, Header, Request, Response
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from ...domain.file_import import read_source
from ...domain.file_intake import FileIntakeError, MAX_UPLOAD
from ...domain.listing_claims import MAX_CLAIMS, extract_claims, locate_claims
from ._access import require_task
from .errors import ApiError

router = APIRouter()
ClaimKind = Literal["capacity", "steel", "weight", "thermal_hot", "thermal_cold"]


class SubmittedSource(BaseModel):
    field: Literal["params", "selling_points", "product"]
    value: str
    quote: str


class ListingClaim(BaseModel):
    kind: ClaimKind
    value: str
    label: str
    quote: str
    line_no: int
    status: Literal["self_reported", "missing", "ambiguous", "conflict"]
    sources: list[SubmittedSource]
    gap: str


class ClaimSnapshot(BaseModel):
    task_id: str
    listing_version: int
    content_sha256: str
    truncated: bool


class ListingClaims(ClaimSnapshot):
    claims: list[ListingClaim]


class FileMatch(BaseModel):
    kind: ClaimKind
    value: str
    location: str
    quote: str


class FileCandidates(ClaimSnapshot):
    matches: list[FileMatch]


def _snapshot(task_id: str, request: Request) -> dict:
    task = require_task(request, task_id)
    listing = (task.get("result") or {}).get("listing")
    if task["status"] != "done" or not isinstance(listing, str) or not listing.strip():
        raise ApiError("SECTION_UNAVAILABLE", "报告完成后可查看当前 Listing 主张。", 409)
    # Body and version come from one repository snapshot, not two separate requests.
    version = (task.get("current_versions") or {}).get("listing")
    if not version:
        history = (task.get("revisions") or {}).get("listing", [])
        version = max((entry["version"] for entry in history), default=0) + 1
    claims = extract_claims(task.get("info") or {}, listing)
    return {"task_id": task_id, "listing_version": version, "content_sha256": sha256(listing.encode()).hexdigest(),
            "claims": claims[:MAX_CLAIMS], "truncated": len(claims) > MAX_CLAIMS}


@router.get("/api/v1/tasks/{task_id}/listing-claims", response_model=ListingClaims)
def listing_claims(task_id: str, request: Request, response: Response):
    response.headers["Cache-Control"] = "private, no-store"
    return _snapshot(task_id, request)


def _locate(raw: bytes, suffix: str, claims: list[dict]):
    try:
        # Existing bounded extractors only. Never pass an OCR callback or an AI assist flag.
        source = read_source(raw, suffix)
        return locate_claims(source, claims), bool(source.get("truncated"))
    except FileIntakeError as error:
        if "OCR" in str(error):
            raise ApiError("VALIDATION_ERROR", "只支持含可提取文字的 PDF，无法定位扫描页。", 400) from error
        raise ApiError("VALIDATION_ERROR", str(error), 400) from error
    except Exception as error:
        raise ApiError("VALIDATION_ERROR", "文件损坏、格式不符或超出解析上限。", 400) from error


@router.post("/api/v1/tasks/{task_id}/listing-claims/locate", response_model=FileCandidates,
             openapi_extra={"requestBody": {"required": True, "content": {"application/octet-stream": {
                 "schema": {"type": "string", "format": "binary"}}}}})
async def locate_listing_claims(task_id: str, request: Request, response: Response,
                                format: Literal["csv", "tsv", "xlsx", "pdf"], listing_version: int,
                                if_match: str = Header()):
    response.headers["Cache-Control"] = "private, no-store"
    snapshot = await run_in_threadpool(_snapshot, task_id, request)
    if listing_version != snapshot["listing_version"] or if_match != '"' + snapshot["content_sha256"] + '"':
        raise ApiError("LISTING_CHANGED", "Listing 正文已变化，请刷新报告后重新定位。", 409)
    if request.headers.get("content-type", "").split(";")[0].strip().lower() != "application/octet-stream":
        raise ApiError("UNSUPPORTED_MEDIA_TYPE", "请上传文字版 PDF、CSV、TSV 或 XLSX 文件。", 415)
    # Do not use multipart spooled files: the file name and raw bytes are not persisted.
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_UPLOAD:
            raise ApiError("PAYLOAD_TOO_LARGE", "文件最大支持 8 MB。", 413)
        raw.extend(chunk)
    if not raw:
        raise ApiError("VALIDATION_ERROR", "文件为空。", 400)
    matches, truncated = await run_in_threadpool(_locate, bytes(raw), "." + format, snapshot.pop("claims"))
    return {**snapshot, "matches": matches, "truncated": truncated}
