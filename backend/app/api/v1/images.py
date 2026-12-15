"""识图与生图路由。"""
from typing import Optional

from fastapi import APIRouter, File, Request, UploadFile
from fastapi.responses import JSONResponse

from ...agents import analyze_product_image, image_gen, llm_config
from ...demo import image as demo_image
from ._deps import agent_cfg, force_demo, load_demo_data
from .schemas import GenerateImageRequest
from ._access import viewer
from .errors import ApiError

router = APIRouter()

ALLOWED_IMAGE_TYPES = ("image/jpeg", "image/png")  # 只收 JPG / PNG
MAX_IMAGE_BYTES = 20 * 1024 * 1024                 # 大小上限 20MB
IMAGE_SCENES = ("outdoor", "home", "gift")
IMAGE_KINDS = ("main", "detail", "detail_square", "scene", "other")


@router.post("/api/analyze-image")
def analyze_image(request: Request, file: Optional[UploadFile] = File(None)):
    """识图：multipart 接收 file 字段，调 vision 模型识别并返回结构化产品信息

    同步路由（与 /api/chat 一致）：vision 调用最长 180 秒，放线程池执行，不阻塞事件循环。
    """
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    demo = forced or not llm_config.text_ready(cfg)
    if not demo and not llm_config.vision_ready(cfg):
        return JSONResponse(
            status_code=400,
            content={"error": "识图未配置，请在设置里填写视觉模型"},
        )
    if file is None:
        return JSONResponse(status_code=400, content={"error": "请选择要识别的图片"})
    if file.content_type not in ALLOWED_IMAGE_TYPES:
        return JSONResponse(status_code=400, content={"error": "只支持 JPG / PNG 图片"})
    if file.size is not None and file.size > MAX_IMAGE_BYTES:
        return JSONResponse(status_code=400, content={"error": "图片超过 20MB，请压缩后重试"})
    if demo:
        # 演示模式：不读图、不调 vision，直接返回内置识别结果
        return {**load_demo_data()["image_result"], "demo": True}
    image_bytes = file.file.read(MAX_IMAGE_BYTES + 1)
    if len(image_bytes) > MAX_IMAGE_BYTES:
        return JSONResponse(status_code=400, content={"error": "图片超过 20MB，请压缩后重试"})
    try:
        result = analyze_product_image(image_bytes, file.content_type, cfg=agent_cfg(cfg))
    except RuntimeError:
        # 「识图未配置」等运行时异常：按约定转 400 明文提示，不静默
        return JSONResponse(status_code=400, content={"error": "识图服务不可用，请检查模型配置"})
    except Exception:
        return JSONResponse(status_code=502, content={"error": "识图失败，请稍后重试"})
    return result


@router.post("/api/generate-image")
def generate_image(req: GenerateImageRequest, request: Request):
    """02 生图：同步路由（约 10–30 秒，放线程池执行，不阻塞事件循环）"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    try:
        if viewer(request) == "user":
            from .images_v1 import generate_image_v1
            return generate_image_v1(req, request)
    except ApiError as exc:
        return JSONResponse(status_code=exc.status, content={"error": exc.message})
    if req.scene not in IMAGE_SCENES:
        return JSONResponse(status_code=400, content={"error": "非法场景：" + req.scene})
    if req.image_kind not in IMAGE_KINDS:
        return JSONResponse(status_code=400, content={"error": "非法图片类型：" + req.image_kind})
    if not req.product.strip():
        return JSONResponse(status_code=400, content={"error": "请先填写产品名称"})
    count = max(1, min(6, req.count))
    if forced or not llm_config.image_ready(cfg):
        images = []
        for _ in range(count):
            images.append(demo_image.generate_demo_image(
                req.product.strip(), req.scene, req.image_kind, req.description.strip()
            ))
        return {"images": images, "demo": True}
    try:
        results = []
        for _ in range(count):
            item = image_gen.generate_scene_image(
                req.product.strip(),
                req.scene,
                req.description.strip(),
                req.image_kind,
                req.reference_image,
                cfg=agent_cfg(cfg),
            )
            if isinstance(item, dict):
                item.setdefault("url", item.get("image_path") or item.get("image_url") or item.get("image_b64") or "")
            results.append(item)
        return {"images": results}
    except RuntimeError:
        return JSONResponse(status_code=400, content={"error": "生图失败，请检查模型配置"})