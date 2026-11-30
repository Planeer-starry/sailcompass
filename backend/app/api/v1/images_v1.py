"""M3a v1 识图路由：复用旧 /api/analyze-image 逻辑，错误走统一模型。"""
from typing import Optional

from fastapi import APIRouter, File, Request, UploadFile

from ...agents import analyze_product_image, llm_config
from ._deps import agent_cfg, force_demo, load_demo_data
from .errors import ApiError

router = APIRouter()

ALLOWED_IMAGE_TYPES = ("image/jpeg", "image/png")  # 只收 JPG / PNG
MAX_IMAGE_BYTES = 20 * 1024 * 1024                 # 大小上限 20MB


@router.post("/api/v1/images/analyze")
def analyze_image_v1(request: Request, file: Optional[UploadFile] = File(None)):
    """识图：multipart file 字段，demo 返回内置结果，非 demo 调 vision 模型。"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    demo = forced or not llm_config.text_ready(cfg)
    if not demo and not llm_config.vision_ready(cfg):
        raise ApiError("VALIDATION_ERROR", "识图未配置，请在设置里填写视觉模型", 400)
    if file is None:
        raise ApiError("VALIDATION_ERROR", "请选择要识别的图片", 400)
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        raise ApiError("VALIDATION_ERROR", "只支持 JPG / PNG 图片", 400)
    if demo:
        return {**load_demo_data()["image_result"], "demo": True}
    image_bytes = file.file.read()
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ApiError("VALIDATION_ERROR", "图片超过 20MB，请压缩后重试", 400)
    try:
        result = analyze_product_image(image_bytes, file.content_type, cfg=agent_cfg(cfg))
    except RuntimeError as e:
        raise ApiError("VALIDATION_ERROR", str(e), 400)
    except Exception as e:
        raise ApiError("IMAGE_ANALYZE_FAILED", f"识图失败：{e}", 400)
    return result