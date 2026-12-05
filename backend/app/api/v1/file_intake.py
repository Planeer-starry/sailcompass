"""Read attachments without saving them or starting an analysis."""
from pathlib import PurePath

from fastapi import APIRouter, File, UploadFile
from pydantic import BaseModel

from ...domain.file_intake import FORMATS, MAX_UPLOAD, FileIntakeError, extract_file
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
