"""v1 图片路由：识图（M3a）+ 生图 / 图片列表（M5a）+ 批量删除（M26）+ 原图持久资产（M33），错误走统一模型。"""
import base64
import os
from contextlib import nullcontext
from typing import Optional

from fastapi import APIRouter, File, Request, Response, UploadFile

from ...agents import analyze_product_image, image_gen, llm_config
from ...demo import image as demo_image
from ...domain import degrade, market_styles, plan_limits, request_queue
from ...observability import mask_secret
from ...security import sniff_image_kind
from ...storage import objects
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
DEGRADE_NOTE = "首图生成失败，后续图已降级为文生图，主体一致性不保证"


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
    if file.size is not None and file.size > MAX_IMAGE_BYTES:
        raise ApiError("VALIDATION_ERROR", "图片超过 20MB，请压缩后重试", 400)
    head = file.file.read(16)
    file.file.seek(0)
    if sniff_image_kind(head) is None:
        raise ApiError("VALIDATION_ERROR", "只支持 JPG / PNG 图片", 400)
    if demo:
        return {**load_demo_data()["image_result"], "demo": True}
    image_bytes = file.file.read(MAX_IMAGE_BYTES + 1)
    if len(image_bytes) > MAX_IMAGE_BYTES:
        raise ApiError("VALIDATION_ERROR", "图片超过 20MB，请压缩后重试", 400)
    try:
        result = analyze_product_image(image_bytes, file.content_type, cfg=agent_cfg(cfg))
    except RuntimeError as e:
        raise ApiError("VALIDATION_ERROR", "识图服务不可用，请检查模型配置", 400) from e
    except Exception as e:
        raise ApiError("IMAGE_ANALYZE_FAILED", "识图失败，请稍后重试", 400) from e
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



def _asset_content_url(asset_id: int, ext: str) -> str:
    """资产同源内容地址：filename 固定 original.<ext>，前端从 URL 末尾读下载扩展名。"""
    return f"/api/v1/images/{asset_id}/content/original.{ext}"


def _sniff_ext(data: bytes) -> str:
    """字节魔数 → 资产格式扩展名：JPEG 头 → jpg，其余（PNG）→ png。"""
    return "jpg" if sniff_image_kind(data[:16]) == "jpeg" else "png"


def _media_type(ext: str) -> str:
    """资产扩展名 → HTTP Content-Type。"""
    return "image/jpeg" if ext == "jpg" else "image/png"


def _save_asset_record(repo, data: bytes, kind: str, scene: str, demo: bool, owner: str, created_keys: list) -> dict:
    """字节 → 私有资产 → image_asset 记录 → 响应条目 {"id", "url"}。

    记录提交失败时清理该次独占文件后再抛（任务书：文件写入但记录提交失败 → 清理）。
    url 列传空串：展示地址由记录的 object_key + format 派生（同源内容接口），
    读取位置以存储键为准，不依赖 url 列。
    """
    ext = _sniff_ext(data)
    key, backend = objects.save_asset(data, ext)
    created_keys.append(key)
    try:
        asset = repo.add_image(
            kind, scene, "", demo,
            storage=backend, owner_id=owner, format=ext, object_key=key,
        )
    except Exception:
        objects.delete_asset(key)
        raise
    # This file now belongs to a committed row. Later failures must not remove it.
    created_keys.remove(key)
    return {"id": asset["id"], "url": _asset_content_url(asset["id"], ext)}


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
            raise ApiError("VALIDATION_ERROR", "source_asset_id 非法", 400) from None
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


_JSON = {"application/json": {}}


def _error_response(description: str) -> dict:
    """openapi 错误响应描述：统一错误信封形状（与先例一致的手工 schema，不参与运行时校验）。"""
    return {
        "description": description,
        "content": {"application/json": {"schema": {
            "type": "object",
            "properties": {"error": {
                "type": "object",
                "properties": {
                    "code": {"type": "string"},
                    "message": {"type": "string"},
                    "details": {"type": "object"},
                },
                "required": ["code", "message"],
            }},
            "required": ["error"],
        }}},
    }


def _asset_item_schema() -> dict:
    """生图/图集条目 schema：{id, url}，url 为同源内容地址。"""
    return {
        "type": "object",
        "properties": {
            "id": {"type": "integer", "description": "image_asset 主键"},
            "url": {"type": "string", "description": "同源内容地址 /api/v1/images/{id}/content/original.<ext>"},
        },
        "required": ["id", "url"],
    }


@router.post(
    "/api/v1/images/generate",
    responses={
        200: {
            "description": "每张成功图片返回 {id, url}；images 仅含确实可读的图片（部分成功）。"
                           "演示模式含 demo:true；真实模式含 consistency_degraded 与可选 note；"
                           "真实模式实际应用市场风格时附加 localization（同一请求所有图共享，演示省略）",
            "content": {"application/json": {"schema": {
                "type": "object",
                "properties": {
                    "images": {"type": "array", "items": _asset_item_schema()},
                    "demo": {"type": "boolean"},
                    "consistency_degraded": {"type": "boolean"},
                    "note": {"type": "string"},
                    "localization": {
                        "type": "object",
                        "description": "仅在实际使用对应风格指令时返回",
                        "properties": {
                            "market": {"type": "string"},
                            "market_style": {"type": "string", "enum": list(market_styles.IMAGE_STYLES)},
                        },
                        "required": ["market", "market_style"],
                    },
                },
                "required": ["images"],
            }}},
        },
        400: _error_response("VALIDATION_ERROR / IMAGE_GENERATE_FAILED（全部失败）"),
        422: _error_response("VALIDATION_ERROR：market_style / market 组合不合法（details.field 指向问题字段）"),
    },
)
def generate_image_v1(req: GenerateImageRequest, request: Request):
    """生图：演示模式本地合成，真实模式调生图模型；每张成功结果保存为持久资产并返回同源 url。

    M33：失败图片不写入历史图集；images 仅返回确实可读的图片（部分成功）；
    全部失败抛现有 IMAGE_GENERATE_FAILED。
    M38：可选 market / market_style（studio/detail/soft/context）分市场风格，
    校验失败 422 + details.field；同一请求内所有图共享同一风格；
    商品本体由参考图与商品资料决定，风格只调整构图/布光/背景/环境道具。
    """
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
    # M38：market_style 校验先于演示/真实分支（无效组合与模式无关）
    market = (req.market or "").strip()
    style = (req.market_style or "").strip()
    problem = market_styles.validate_market_style(market, style, market_styles.IMAGE_STYLES)
    if problem:
        field, message = problem
        raise ApiError("VALIDATION_ERROR", message, 422, {"field": field})
    count = max(1, min(6, req.count))
    identity = viewer(request)
    owner = owner_key(request)
    repo = get_repository()
    slots = repo.image_slots(owner, count) if identity == "user" and owner else nullcontext()
    try:
        with slots:
            return _generate_batch(req, request, repo, owner, forced, cfg, scene, kind, product, description, market, style, count)
    except plan_limits.QuotaExceeded as exc:
        raise ApiError("PLAN_LIMIT_REACHED", exc.message, 403, exc.details) from exc


def _generate_batch(req, request, repo, owner, forced, cfg, scene, kind, product, description, market, style, count):
    if forced or not llm_config.image_ready(cfg):
        # 演示结果同样保存为持久资产（demo: true 保留），字节不落公开静态目录
        images = []
        created_keys = []
        try:
            for _ in range(count):
                data = demo_image.generate_demo_image_bytes(product, scene, kind, description)
                images.append(_save_asset_record(repo, data, kind, scene, True, owner, created_keys))
        except Exception as e:
            objects.cleanup_assets(created_keys)
            raise ApiError("IMAGE_GENERATE_FAILED", f"生图失败：{e}", 400) from e
        return {"images": images, "demo": True}

    # 三级参考命中则每张都带同一参考；空串且 count>1 时首图作第 2..N 张参考
    reference_image = _resolve_reference(repo, req, request)
    degraded = False
    model_busy = False
    note = ""
    images = []
    created_keys = []
    try:
        first_ref = ""
        for index in range(count):
            item_ref = reference_image or (first_ref if index > 0 else "")
            try:
                item = image_gen.generate_scene_image(
                    product, scene, description, kind, item_ref,
                    cfg=agent_cfg(cfg), market_style=style,
                )
            except (request_queue.LLMQueueFull, request_queue.LLMQueueTimeout) as e:
                if not images:
                    raise ApiError(e.code, e.message, e.status) from e
                model_busy = True
                break
            except Exception:
                if not images:
                    raise
                return {"images": images, "consistency_degraded": degraded,
                        "note": "生成中断，已保存成功的图片。请核对图集后再补生成。"}
            if isinstance(item, dict) and degrade.is_degradable_status(item.get("status_code")):
                model_busy = True
                break
            # 首图参考：第 1 张提取字节作后续参考；error dict / 提取失败降级纯文生图
            if not reference_image and index == 0 and count > 1:
                data = image_gen.extract_reference_bytes(item) if isinstance(item, dict) else None
                if data:
                    first_ref = _source_data_url(data)
                else:
                    degraded = True
                    note = DEGRADE_NOTE
            saved = _persist_generated_item(item, kind, scene, owner, repo, created_keys)
            if saved:
                images.append(saved)
    except RuntimeError as e:
        objects.cleanup_assets(created_keys)
        raise ApiError("VALIDATION_ERROR", _safe_message(e, cfg.get("image_api_key") or ""), 400) from e
    except ApiError:
        raise
    except Exception as e:
        objects.cleanup_assets(created_keys)
        raise ApiError(
            "IMAGE_GENERATE_FAILED",
            f"生图失败：{_safe_message(e, cfg.get('image_api_key') or '')}", 400,
        ) from e

    if not images:
        if model_busy:
            raise ApiError("MODEL_BUSY", "生图模型繁忙，请稍后重试", 503)
        # 全部失败：不新增任何图集记录，沿用现有错误码
        raise ApiError("IMAGE_GENERATE_FAILED", "生图失败：未能生成任何可用图片，请稍后重试", 400)

    response = {"images": images, "consistency_degraded": degraded}
    if degraded:
        response["note"] = note
    if model_busy:
        response["note"] = "模型繁忙，已保留本次成功生成的图片。"
    if style:
        # 真实模式每张都带同一风格指令（含部分成功），实际使用即返回
        response["localization"] = {"market": market, "market_style": style}
    return response


def _persist_generated_item(item, kind: str, scene: str, owner: str, repo, created_keys: list) -> Optional[dict]:
    """单张生成结果落持久资产：提取字节 → 大小/魔数校验 → 保存 → 写记录。

    error dict / 无字节 / 超限 / 魔数非法 / 保存或记录提交失败 → None
    （不写历史图集，不进响应；记录提交失败时该次独占文件已同步清理）。
    image_path 形态的 /static/generated/ 中转文件在私有资产落定后立即删除，
    公开静态目录不再留存新资产副本。
    """
    data = image_gen.extract_reference_bytes(item) if isinstance(item, dict) else None
    if not data or len(data) > MAX_IMAGE_BYTES or sniff_image_kind(data[:16]) is None:
        return None
    try:
        saved = _save_asset_record(repo, data, kind, scene, False, owner, created_keys)
    except Exception:
        return None
    _remove_generated_file(item)
    return saved


def _remove_generated_file(item) -> None:
    """image_path 形态的公开静态中转文件：私有资产落定后删除（尽力而为）。"""
    if not isinstance(item, dict):
        return
    path = item.get("image_path") or ""
    if not path or not path.startswith("/static/generated/"):
        return
    full = os.path.join(image_gen.GEN_DIR, os.path.basename(path))
    try:
        if os.path.isfile(full):
            os.remove(full)
    except OSError:
        pass


@router.get(
    "/api/v1/images",
    responses={
        200: {
            "description": "图集条目 url 为同源内容地址；暂时无法恢复原图的旧记录 url 为空字符串",
            "content": {"application/json": {"schema": {
                "type": "object",
                "properties": {
                    "images": {"type": "array", "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "integer"},
                            "kind": {"type": "string"},
                            "scene": {"type": "string"},
                            "url": {"type": "string", "description": "同源内容地址；旧记录无法恢复时为空串"},
                            "demo": {"type": "boolean"},
                            "created_at": {"type": "number", "description": "Unix 秒"},
                        },
                        "required": ["id", "kind", "scene", "url", "demo", "created_at"],
                    }},
                },
                "required": ["images"],
            }}},
        },
    },
)
def list_images_v1(request: Request, limit: int = DEFAULT_IMAGE_LIMIT):
    """已生成的图片列表：按当前会话可见范围过滤，limit 夹到 1..60。

    M33：url 统一为应用同源内容地址（不随供应商签名过期）；
    暂时无法恢复原图的旧记录保留条目，url 返回空字符串（前端显示「图片暂不可用」）。
    """
    repo = get_repository()
    items = []
    for record in repo.list_images(limit, owner_id=owner_scope(request)):
        items.append({
            "id": record["id"],
            "kind": record["kind"],
            "scene": record["scene"],
            "url": _gallery_url(repo, record),
            "demo": bool(record["demo"]),
            "created_at": record["created_at"],
        })
    return {"images": items}


def _gallery_url(repo, record: dict) -> str:
    """图集条目同源 URL：已迁移/新建资产按存储键拼内容地址；旧记录惰性迁移或返回空串。"""
    if record.get("object_key") and record.get("format"):
        return _asset_content_url(record["id"], record["format"])
    if (record.get("url") or "").startswith("/api/v1/images/"):
        return record["url"]
    return _migrate_legacy_record(repo, record)


def _migrate_legacy_record(repo, record: dict) -> str:
    """旧记录惰性迁移（M33）：仅处理无需网络的两类——

    ① /static/generated/ 本地文件仍在；② 库内 Base64（data: URL）。
    成功后回填 object_key/format，后续直接走内容地址；供应商远程链接
    不在图集请求里下载（受控迁移走 scripts/migrate_image_assets.py），
    已失效且无原始字节 → 返回空字符串。
    """
    url = record.get("url") or ""
    data = b""
    if url.startswith("data:"):
        payload = url.split(",", 1)[1] if "," in url else ""
        try:
            data = base64.b64decode(payload)
        except Exception:
            return ""
    else:
        path = _local_generated_path(url)
        if not path or not os.path.isfile(path):
            return ""
        try:
            with open(path, "rb") as f:
                data = f.read()
        except OSError:
            return ""
    if not data or len(data) > MAX_IMAGE_BYTES or sniff_image_kind(data[:16]) is None:
        return ""
    ext = _sniff_ext(data)
    key = ""
    try:
        key, _backend = objects.save_asset(data, ext)
        repo.set_image_object(record["id"], key, ext)
    except Exception:
        objects.delete_asset(key)
        return ""
    return _asset_content_url(record["id"], ext)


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
    # M33：新资产的私有文件在提交后物理回收（每张图独占一个存储键，无共享引用）
    for record in records:
        key = record.get("object_key") or ""
        if key:
            objects.delete_asset(key)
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

_BINARY = {"type": "string", "format": "binary"}


@router.get(
    "/api/v1/images/{asset_id}/content/{filename}",
    responses={
        200: {
            "description": "原图二进制；Content-Type 按资产实际格式返回 image/png 或 image/jpeg，"
                           "Content-Disposition: inline，Cache-Control: private, no-store，nosniff",
            "content": {"image/png": {"schema": _BINARY}, "image/jpeg": {"schema": _BINARY}},
        },
        401: _error_response("SESSION_EXPIRED：登录已失效"),
        404: _error_response(
            "ID 不存在 / 不在当前会话范围 / 已删除 / 格式后缀不匹配 / 文件无法恢复"
        ),
        503: _error_response("SERVICE_UNAVAILABLE：存储暂时不可用"),
    },
)
def image_content_v1(request: Request, asset_id: int, filename: str):
    """生成图原图内容（M33）：先校验会话范围与软删除状态，再从存储读取文件。

    filename 只用于校验和展示（固定 original.png / original.jpg，与资产实际格式
    一致），读取位置由资产记录的存储键决定。GET 只读取已保存内容，不调模型/供应商。
    """
    viewer(request)
    scope = owner_scope(request)
    asset = get_repository().get_image(asset_id)
    if asset is None or (scope is not None and scope != asset.get("owner_id")):
        raise ApiError("NOT_FOUND", "图片不存在", 404)
    fmt = asset.get("format") or ""
    data = asset.get("data") or b""
    if not fmt and data:
        fmt = _sniff_ext(data)
    if filename != f"original.{fmt}":
        raise ApiError("NOT_FOUND", "图片不存在", 404)
    key = asset.get("object_key") or ""
    if key:
        # 存储键优先：文件不存在 = 永久缺失（404）；其他读写错误 = 暂时不可用（503）
        try:
            data = objects.load_asset(key)
        except FileNotFoundError as e:
            raise ApiError("NOT_FOUND", "图片不存在", 404) from e
        except OSError as e:
            raise ApiError("SERVICE_UNAVAILABLE", "存储暂时不可用，请稍后重试", 503) from e
    if not data:
        raise ApiError("NOT_FOUND", "图片不存在", 404)
    return Response(
        content=data,
        media_type=_media_type(fmt),
        headers={
            "Content-Disposition": "inline",
            "Cache-Control": "private, no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
