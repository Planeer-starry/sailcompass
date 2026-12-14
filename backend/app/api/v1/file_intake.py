"""Read attachments without saving them or starting an analysis."""
from pathlib import PurePath
from typing import Annotated, Literal

from fastapi import APIRouter, File, Form, Request, Response, UploadFile
from pydantic import BaseModel, Field, ValidationError, model_validator
from starlette.concurrency import run_in_threadpool

from ...agents import file_import_agent, llm_config, vision
from ...domain.file_import import inspect_import, read_source
from ...domain.file_intake import FORMATS, MAX_COLUMNS, MAX_ROWS, MAX_SHEETS, MAX_TEXT, MAX_UPLOAD, FileIntakeError, extract_file
from ...imaging import ImageDecodeError, decode_image
from ...security import sniff_image_kind
from ._access import viewer
from ._deps import demo_for
from .errors import ApiError

router = APIRouter()


class ExtractedTable(BaseModel):
    name: str
    rows: list[list[str]]


class ExtractedAttachment(BaseModel):
    text: str
    tables: list[ExtractedTable]
    truncated: bool


@router.post("/api/v1/files/extract", response_model=ExtractedAttachment)
def read_attachment(file: UploadFile = File(...)):
    suffix = PurePath(file.filename or "").suffix.lower()
    if suffix not in FORMATS:
        raise ApiError("UNSUPPORTED_MEDIA_TYPE", "支持 XLSX、CSV、TSV、DOCX、文字版 PDF、TXT 和 Markdown。", 415)
    data = file.file.read(MAX_UPLOAD + 1)
    if not data:
        raise ApiError("VALIDATION_ERROR", "文件内容为空。", 400)
    if len(data) > MAX_UPLOAD:
        raise ApiError("PAYLOAD_TOO_LARGE", "附件最大支持 8 MB。", 413)
    try:
        return extract_file(data, suffix)
    except FileIntakeError as error:
        raise ApiError("VALIDATION_ERROR", str(error), 400) from error
    except Exception as error:
        raise ApiError("VALIDATION_ERROR", "文件损坏或格式不正确，请重新保存后再试。", 400) from error


Profile = Literal["product", "warehouse"]
Cell = Annotated[str, Field(max_length=MAX_TEXT)]
SourceRow = Annotated[list[Cell], Field(min_length=1, max_length=MAX_COLUMNS)]
Position = Annotated[int, Field(ge=1, le=1_000_000)]


class ImportTable(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=160)]
    rows: Annotated[list[SourceRow], Field(min_length=1, max_length=MAX_ROWS)]
    positions: Annotated[list[Position], Field(max_length=MAX_ROWS)]
    ocr: bool = False

    @model_validator(mode="after")
    def valid_positions(self):
        if len(self.positions) != len(self.rows) or any(a >= b for a, b in zip(self.positions, self.positions[1:])):
            raise ValueError("表格行位置无效")
        return self


class ImportChunk(BaseModel):
    label: Annotated[str, Field(min_length=1, max_length=160)]
    text: Cell
    ocr: bool = False


class ImportSource(BaseModel):
    tables: Annotated[list[ImportTable], Field(max_length=MAX_SHEETS)]
    chunks: Annotated[list[ImportChunk], Field(max_length=40)]
    truncated: bool = False


class ColumnOverride(BaseModel):
    column: Annotated[int, Field(ge=0, lt=MAX_COLUMNS)]
    field: Annotated[str, Field(max_length=40)] | None


class TableOverride(BaseModel):
    table: Annotated[int, Field(ge=0, lt=40)]
    kind: Literal["product", "stock", "sales"] | None = None
    header: Annotated[int, Field(ge=0, lt=MAX_ROWS)] | None = None
    columns: Annotated[list[ColumnOverride], Field(max_length=MAX_COLUMNS)] = Field(default_factory=list)


class ResolveImport(BaseModel):
    profile: Profile
    source: ImportSource
    overrides: Annotated[list[TableOverride], Field(max_length=40)] = Field(default_factory=list)
    ai_assist: bool = False


def _ocr_reader(request: Request):
    cfg = llm_config.resolve_capability_config(request)

    def read(raw: bytes):
        if demo_for(request, cfg, "vision"):
            raise ApiError("VISION_UNAVAILABLE", "附件 OCR 需要可用的视觉模型，也可改传原表或文字版 PDF。", 503)
        try:
            if sniff_image_kind(raw[:16]) is None:
                raise ImageDecodeError("unsupported format")
            result = vision.transcribe_import(decode_image(raw), cfg=cfg)
            if not result or result.get("error"):
                raise ValueError("no transcription")
            tables = []
            for index, entry in enumerate(result.get("tables", []), 1):
                rows = entry["rows"]
                if not rows:
                    continue
                tables.append(ImportTable(name=f"识别表格 {index}", rows=rows, positions=list(range(1, len(rows) + 1))).model_dump())
            text = result.get("text", "")
            if not isinstance(text, str):
                raise ValueError("invalid text")
            if not tables and not text.strip():
                raise ValueError("blank OCR")
            return tables, text
        except ImageDecodeError as error:
            raise ApiError("VALIDATION_ERROR", "图片内容与格式不符或无法解码。", 400) from error
        except Exception as error:
            raise ApiError("DOCUMENT_OCR_FAILED", "未能识别附件，请上传清晰图片或原始表格。", 422) from error

    return read


def _preview(payload: ResolveImport, request: Request) -> dict:
    source = payload.source.model_dump()
    if sum(len(chunk["text"]) for chunk in source["chunks"]) > MAX_TEXT:
        raise ApiError("VALIDATION_ERROR", "正文快照超出导入上限。", 400)
    try:
        preview = inspect_import(source, payload.profile, [item.model_dump() for item in payload.overrides])
    except FileIntakeError as error:
        raise ApiError("VALIDATION_ERROR", str(error), 400) from error
    if payload.ai_assist:
        cfg = llm_config.resolve_capability_config(request)
        if demo_for(request, cfg, "text"):
            preview["ai_status"] = "unconfigured"
        else:
            try:
                file_import_agent.assist(preview, payload.profile, cfg)
            except Exception:
                preview["ai_status"] = "unavailable"
    return preview


@router.post("/api/v1/files/import-preview")
def import_preview(
    request: Request, response: Response, file: UploadFile = File(...),
    profile: Profile = Form(...), allow_ocr: bool = Form(False), ai_assist: bool = Form(False),
):
    viewer(request)
    response.headers["Cache-Control"] = "private, no-store"
    suffix = PurePath(file.filename or "").suffix.lower()
    if suffix not in FORMATS | {".jpg", ".jpeg", ".png"}:
        raise ApiError("UNSUPPORTED_MEDIA_TYPE", "请选择表格、文档或 JPG / PNG 图片。", 415)
    raw = file.file.read(MAX_UPLOAD + 1)
    if not raw:
        raise ApiError("VALIDATION_ERROR", "附件为空。", 400)
    if len(raw) > MAX_UPLOAD:
        raise ApiError("PAYLOAD_TOO_LARGE", "附件最大支持 8 MB。", 413)
    try:
        source = ImportSource.model_validate(read_source(raw, suffix, _ocr_reader(request) if allow_ocr else None))
    except ApiError:
        raise
    except FileIntakeError as error:
        code = "OCR_REQUIRED" if "勾选允许 OCR" in str(error) else "VALIDATION_ERROR"
        raise ApiError(code, str(error), 400) from error
    except Exception as error:
        raise ApiError("VALIDATION_ERROR", "文件损坏、不受支持或超出导入上限，请核对后重试。", 400) from error
    return _preview(ResolveImport(profile=profile, source=source, ai_assist=ai_assist), request)


@router.post("/api/v1/files/import-resolve")
async def import_resolve(request: Request, response: Response):
    viewer(request)
    response.headers["Cache-Control"] = "private, no-store"
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > MAX_UPLOAD:
            raise ApiError("PAYLOAD_TOO_LARGE", "导入快照最大支持 8 MB。", 413)
        raw.extend(chunk)
    try:
        payload = ResolveImport.model_validate_json(raw)
    except ValidationError as error:
        raise ApiError("VALIDATION_ERROR", "导入快照或字段映射格式不正确。", 400) from error
    return await run_in_threadpool(_preview, payload, request)
