"""v1 图片路由：识图（M3a）+ 生图 / 图片列表（M5a）+ 批量删除（M26），错误走统一模型。"""
import base64
import os
from typing import Optional

from fastapi import APIRouter, File, Request, Response, UploadFile

from ...agents import analyze_product_image, image_gen, llm_config
from ...demo import image as demo_image
from ...observability import mask_secret
from ...security import sniff_image_kind
from ...storage.objects import storage_backend
from ...storage.repository import get_repository
from ._deps import agent_cfg, force_demo, load_demo_data
from ._access import owner_key, owner_scope, viewer
from .errors import ApiError
from .schemas import BatchDeleteImagesRequest, GenerateImageRequest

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
    # 非 demo 识别成功：原图随记录保存（kind="source"）；DB 异常直接冒泡为 500，不吞识别结果
    asset = get_repository().add_image(
        kind="source", scene="", url="", demo=False, task_id="",
        storage=storage_backend(), owner_id=owner_key(request), data=image_bytes,
    )
    return {**result, "source_asset_id": asset["id"]}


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


def _source_data_url(data: bytes) -> str:
    """source 原图字节转 base64 data URL：mime 按魔数嗅探，未识别视为 png。"""
    return f"data:image/{sniff_image_kind(data[:16]) or 'png'};base64," + base64.b64encode(data).decode("ascii")


def _resolve_reference(repo, req: GenerateImageRequest, request) -> str:
    """生图参考图三级解析：① 手动参考 ② 指定 source ③ 最近 source，未命中返回空串。

    校验错误在任何生图调用之前抛出（无半次生成）；③ 未命中静默回落首图参考。
    """
    if req.reference_image:
        return req.reference_image
    scope = owner_scope(request)
    if req.source_asset_id:
        try:
            asset_id = int(req.source_asset_id)
        except ValueError:
            raise ApiError("VALIDATION_ERROR", "source_asset_id 非法", 400)
        asset = repo.get_image(asset_id)
        if (
            asset is None
            or asset.get("kind") != "source"
            or (scope is not None and scope != asset.get("owner_id"))
        ):
            raise ApiError("NOT_FOUND", "拍照原图不存在", 404)
        if not asset.get("data"):
            raise ApiError("VALIDATION_ERROR", "拍照原图数据缺失", 400)
        return _source_data_url(asset["data"])
    if req.auto_source:
        items = repo.list_source_images(limit=1, owner_id=scope)
        if items:
            asset = repo.get_image(items[0]["id"])
            if asset and asset.get("data"):
                return _source_data_url(asset["data"])
    return ""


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

    # 三级参考命中则每张都带同一参考；空串且 count>1 时首图作第 2..N 张参考
    reference_image = _resolve_reference(repo, req, request)
    degraded = False
    note = ""
    try:
        images = []
        first_ref = ""
        for index in range(count):
            item_ref = reference_image or (first_ref if index > 0 else "")
            item = image_gen.generate_scene_image(
                product, scene, description, kind, item_ref, cfg=agent_cfg(cfg)
            )
            if isinstance(item, dict):
                item.setdefault("url", _item_url(item))
            # 首图参考：第 1 张生成成功后提取字节作后续参考；error dict / 提取失败降级纯文生图
            if not reference_image and index == 0 and count > 1:
                data = image_gen.extract_reference_bytes(item) if isinstance(item, dict) else None
                if data:
                    first_ref = _source_data_url(data)
                else:
                    degraded = True
                    note = "首图生成失败，后续图已降级为文生图，主体一致性不保证"
            images.append(item)
    except RuntimeError as e:
        raise ApiError("VALIDATION_ERROR", str(e), 400)
    except Exception as e:
        raise ApiError("IMAGE_GENERATE_FAILED", f"生图失败：{_safe_message(e, cfg.get('image_api_key') or '')}", 400)

    for item in images:
        repo.add_image(kind, scene, _item_url(item), False, storage=storage, owner_id=owner)
    response = {"images": images, "consistency_degraded": degraded}
    if degraded:
        response["note"] = note
    return response


@router.get("/api/v1/images")
def list_images_v1(request: Request, limit: int = DEFAULT_IMAGE_LIMIT):
    """已生成的图片列表：按当前会话可见范围过滤，limit 夹到 1..60。"""
    return {"images": get_repository().list_images(limit, owner_id=owner_scope(request))}


def _local_generated_path(url: str) -> Optional[str]:
    """url 形如 /static/generated/<fname> 时返回落盘绝对路径（basename 防路径穿越），否则 None。"""
    if not isinstance(url, str) or not url.startswith("/static/generated/"):
        return None
    fname = os.path.basename(url)
    if not fname:
        return None
    return os.path.join(image_gen.GEN_DIR, fname)


def _cleanup_local_files(records: list) -> None:
    """DB 提交后清理本服务控制的独占文件（/static/generated/ 落盘文件）；尽力而为不抛错。

    外部模型服务托管链接（image_url）与 data URL 记录无本地文件，天然跳过。
    """
    for record in records:
        path = _local_generated_path(record.get("url") or "")
        if not path:
            continue
        try:
            if os.path.isfile(path):
                os.remove(path)
        except OSError:
            pass


@router.post("/api/v1/images/batch-delete")
def batch_delete_images_v1(req: BatchDeleteImagesRequest, request: Request):
    """图集批量删除（M26）：软删除保留归属信息，同一用户重试已成功请求返回相同回执。

    整批校验通过才删：ids 格式非法 400 VALIDATION_ERROR；任一 ID 不存在或非本人
    按既有权限错误策略（不泄露存在性）整批 404，原列表保留。
    """
    ids = req.ids
    if not isinstance(ids, list) or not (1 <= len(ids) <= 60):
        raise ApiError("VALIDATION_ERROR", "ids 必须是 1-60 个图片 ID 组成的数组", 400)
    for item in ids:
        if isinstance(item, bool) or not isinstance(item, int) or item < 1:
            raise ApiError("VALIDATION_ERROR", "ids 必须是正整数", 400)
    unique_ids = list(dict.fromkeys(ids))
    scope = owner_scope(request)
    repo = get_repository()
    records = []
    for asset_id in unique_ids:
        # 含已软删记录（幂等重试）：归属信息保留在校验投影里
        record = repo.get_image_any(asset_id)
        if record is None or (scope is not None and scope != record.get("owner_id", "")):
            raise ApiError("NOT_FOUND", "图片不存在", 404)
        records.append(record)
    repo.soft_delete_images(unique_ids)
    _cleanup_local_files(records)
    return {"deleted_ids": unique_ids}

@router.get("/api/v1/images/sources")
def list_source_images_v1(request: Request, limit: int = 10):
    """拍照原图（source）列表：当前会话可见范围过滤，limit 夹到 1..60，url 指向 content 端点。"""
    limit = max(1, min(60, limit))
    items = get_repository().list_source_images(limit=limit, owner_id=owner_scope(request))
    return {
        "sources": [
            {
                "id": it["id"],
                "url": f"/api/v1/images/sources/{it['id']}/content",
                "created_at": it["created_at"],
            }
            for it in items
        ]
    }


@router.get("/api/v1/images/sources/{asset_id}/content")
def source_image_content_v1(request: Request, asset_id: int):
    """拍照原图内容：归属校验后返回原图字节；不存在 / 非本人一律 404 不泄露存在性。"""
    asset = get_repository().get_image(asset_id)
    scope = owner_scope(request)
    if (
        asset is None
        or asset.get("kind") != "source"
        or (scope is not None and scope != asset.get("owner_id"))
    ):
        raise ApiError("NOT_FOUND", "图片不存在", 404)
    data = asset.get("data") or b""
    return Response(content=data, media_type=f"image/{sniff_image_kind(data[:16]) or 'png'}")