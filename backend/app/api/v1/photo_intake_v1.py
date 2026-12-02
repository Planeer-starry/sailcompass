"""M11 拍照录入 v1 端点：文档 OCR 与商品资料表识别，错误统一走 ApiError。"""
from typing import Optional

from fastapi import APIRouter, File, Request, UploadFile

from ...agents import llm_config
from ...agents.vision import analyze_product_table, recognize_document_text
from ...demo.photo_intake import demo_document_result, demo_table_result
from ...domain.photo_intake import (
    PhotoIntakeError,
    normalize_ocr_result,
    normalize_table_result,
)
from ...imaging import MAX_UPLOAD_BYTES, ImageDecodeError, decode_image
from ...observability import mask_secret
from ...security import sniff_image_kind
from ._deps import agent_cfg, force_demo
from .errors import ApiError

router = APIRouter()


def _safe_message(error: Exception, api_key: str) -> str:
    """错误文本去掉密钥，避免密钥随异常信息返回前端。"""
    message = str(error)
    if api_key and api_key in message:
        message = message.replace(api_key, mask_secret(api_key))
    return message


def _decode_upload(file: Optional[UploadFile]) -> bytes:
    """按契约顺序校验上传（缺失/空 → 415 → 413 → 400）并解码为 JPEG 字节。"""
    if file is None:
        raise ApiError("VALIDATION_ERROR", "请选择要识别的图片", 400)
    head = file.file.read(16)
    file.file.seek(0)
    if not head:
        raise ApiError("VALIDATION_ERROR", "请选择要识别的图片", 400)
    if sniff_image_kind(head) is None:
        raise ApiError("UNSUPPORTED_MEDIA_TYPE", "只支持 JPG / PNG 图片", 415)
    raw = file.file.read(MAX_UPLOAD_BYTES + 1)
    if len(raw) > MAX_UPLOAD_BYTES:
        raise ApiError("PAYLOAD_TOO_LARGE", "图片超过 20MB，请压缩后重试", 413)
    try:
        return decode_image(raw)
    except ImageDecodeError:
        raise ApiError("VALIDATION_ERROR", "图片损坏或无法解码，请重新拍摄", 400)


@router.post("/api/v1/translate/ocr")
def translate_ocr_v1(request: Request, file: Optional[UploadFile] = File(None)):
    """拍摄文档 OCR：校验上传 → 演示分支 → 503 判定 → 视觉识别 → 归一化。"""
    image_bytes = _decode_upload(file)
    if force_demo(request):
        return demo_document_result()
    cfg = llm_config.resolve_llm_config(request)
    if not llm_config.vision_ready(cfg):
        raise ApiError("VISION_UNAVAILABLE", "识图未配置，请在设置里填写视觉模型", 503)
    try:
        raw = recognize_document_text(image_bytes, "image/jpeg", cfg=agent_cfg(cfg))
    except RuntimeError as error:
        raise ApiError("VISION_UNAVAILABLE", str(error), 503)
    except Exception as error:
        message = _safe_message(error, cfg.get("vision_api_key") or "")
        raise ApiError("DOCUMENT_OCR_FAILED", f"文档识别失败：{message}", 500)
    if raw.get("error"):
        raise ApiError("DOCUMENT_OCR_FAILED", str(raw["error"]), 500)
    try:
        return normalize_ocr_result(raw)
    except PhotoIntakeError as error:
        raise ApiError(error.code, error.message, error.status)


@router.post("/api/v1/images/analyze-table")
def analyze_table_v1(request: Request, file: Optional[UploadFile] = File(None)):
    """商品资料表识别：校验上传 → 演示分支 → 503 判定 → 视觉识别 → 归一化。"""
    image_bytes = _decode_upload(file)
    if force_demo(request):
        return demo_table_result()
    cfg = llm_config.resolve_llm_config(request)
    if not llm_config.vision_ready(cfg):
        raise ApiError("VISION_UNAVAILABLE", "识图未配置，请在设置里填写视觉模型", 503)
    try:
        raw = analyze_product_table(image_bytes, "image/jpeg", cfg=agent_cfg(cfg))
    except RuntimeError as error:
        raise ApiError("VISION_UNAVAILABLE", str(error), 503)
    except Exception as error:
        message = _safe_message(error, cfg.get("vision_api_key") or "")
        raise ApiError("PRODUCT_TABLE_ANALYZE_FAILED", f"商品资料表识别失败：{message}", 500)
    if raw.get("error"):
        raise ApiError("PRODUCT_TABLE_ANALYZE_FAILED", str(raw["error"]), 500)
    try:
        return normalize_table_result(raw)
    except PhotoIntakeError as error:
        raise ApiError(error.code, error.message, error.status)