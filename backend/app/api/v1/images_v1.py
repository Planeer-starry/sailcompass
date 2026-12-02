"""v1 图片路由：识图（M3a）+ 生图 / 图片列表（M5a），错误走统一模型。"""
from typing import Optional

from fastapi import APIRouter, File, Request, UploadFile

from ...agents import analyze_product_image, image_gen, llm_config
from ...demo import image as demo_image
from ...observability import mask_secret
from ...security import sniff_image_kind
from ...storage.objects import storage_backend
from ...storage.repository import get_repository
from ._deps import agent_cfg, force_demo, load_demo_data
from ._access import owner_key, owner_scope, viewer
from .errors import ApiError
from .schemas import GenerateImageRequest

router = APIRouter()

ALLOWED_IMAGE_TYPES = ("image/jpeg", "image/png")  # 只收 JPG / PNG
MAX_IMAGE_BYTES = 20 * 1024 * 1024                 # 大小上限 20MB
IMAGE_SCENES = ("outdoor", "home", "gift")
IMAGE_KINDS = ("main", "detail", "detail_square", "scene", "other")
DEFAULT_IMAGE_LIMIT = 60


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
    # 魔数校验先于 demo 分支：演示模式也不接受伪造扩展名/Content-Type 的字节
    head = file.file.read(16)
    file.file.seek(0)
    if sniff_image_kind(head) is None:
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


def _safe_message(error: Exception, api_key: str) -> str:
    """错误文本去掉密钥，避免密钥随异常信息返回前端。"""
    message = str(error)
    if api_key and api_key in message:
        message = message.replace(api_key, mask_secret(api_key))
    return message


def _item_url(item) -> str:
    """生图结果统一取 url：兼容 url / image_path / image_url / image_b64 字段。"""
    if not isinstance(item, dict):
        return ""
    return item.get("url") or item.get("image_path") or item.get("image_url") or item.get("image_b64") or ""


@router.post("/api/v1/images/generate")
def generate_image_v1(req: GenerateImageRequest, request: Request):
    """生图：演示模式本地合成，真实模式调生图模型；每张结果落 image_asset。"""
    forced = force_demo(request)
    cfg = llm_config.resolve_llm_config(request)
    scene = (req.scene or "").strip()
    kind = (req.image_kind or "").strip()
    product = (req.product or "").strip()
    description = (req.description or "").strip()
    if scene not in IMAGE_SCENES:
        raise ApiError("VALIDATION_ERROR", f"非法场景：{scene}", 400)
    if kind not in IMAGE_KINDS:
        raise ApiError("VALIDATION_ERROR", f"非法图片类型：{kind}", 400)
    if not product:
        raise ApiError("VALIDATION_ERROR", "请先填写产品名称", 400)
    count = max(1, min(6, req.count))
    viewer(request)
    owner = owner_key(request)
    repo = get_repository()
    # 记录实际可用后端（obs 缺凭据时已回落 local，并打印 WARN）
    storage = storage_backend()

    if forced or not llm_config.image_ready(cfg):
        images = []
        for _ in range(count):
            item = demo_image.generate_demo_image(product, scene, kind, description)
            repo.add_image(kind, scene, _item_url(item), True, storage=storage, owner_id=owner)
            images.append(item)
        return {"images": images, "demo": True}

    try:
        images = []
        for _ in range(count):
            item = image_gen.generate_scene_image(
                product, scene, description, kind, req.reference_image, cfg=agent_cfg(cfg)
            )
            if isinstance(item, dict):
                item.setdefault("url", _item_url(item))
            images.append(item)
    except RuntimeError as e:
        raise ApiError("VALIDATION_ERROR", str(e), 400)
    except Exception as e:
        raise ApiError("IMAGE_GENERATE_FAILED", f"生图失败：{_safe_message(e, cfg.get('image_api_key') or '')}", 400)

    for item in images:
        repo.add_image(kind, scene, _item_url(item), False, storage=storage, owner_id=owner)
    return {"images": images}


@router.get("/api/v1/images")
def list_images_v1(request: Request, limit: int = DEFAULT_IMAGE_LIMIT):
    """已生成的图片列表：按当前会话可见范围过滤，limit 夹到 1..60。"""
    return {"images": get_repository().list_images(limit, owner_id=owner_scope(request))}