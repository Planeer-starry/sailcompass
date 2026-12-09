"""出海罗盘 · 场景图生成模块（阶段 5：智谱 CogView 的 OpenAI 兼容层文生图）

与 agents.py 解耦：agents 保持「四 Agent + 识图」职责，生图独立成模块。
调用链：SDK images.generate 优先 → 失败降级底层 post 直打 /images/generations。
"""
import base64
import logging
import os
from typing import Optional
import uuid

from openai import OpenAI

from ..config import FRONTEND_DIR
from ..domain import degrade, market_styles, request_queue
from ..security_net import safe_download_image
from .personal_transport import personal_http_options
from .prompts.image_templates import IMAGE_TEMPLATES
from .subject_lock import build_subject_anchor

# 独立 logger：自带 handler 直接打 stderr，不依赖 uvicorn 日志配置，实测排查方便
logger = logging.getLogger("image_gen")
if not logger.handlers:
    _handler = logging.StreamHandler()
    _handler.setFormatter(logging.Formatter("[image_gen] %(levelname)s %(message)s"))
    logger.addHandler(_handler)
    logger.setLevel(logging.INFO)

# 场景词映射：键即路由层白名单（outdoor / home / gift），值进生图 prompt
SCENE_WORDS = {
    "outdoor": "户外自然场景，如草地、山野，自然光线明亮",
    "home": "温馨家居场景，如木桌、客厅一角，光线柔和",
    "gift": "礼品场景，精美礼盒与丝带点缀，节日氛围",
}

# 生成图落盘目录：远程 URL 带 Expires（实测 7 天过期）且浏览器下载会被 CORS 拦，必须本地留存
GEN_DIR = str(FRONTEND_DIR / "generated")

# 生图客户端惰性单例：与文本 / vision 客户端分开（IMAGE_* 三项独立配置）
_image_client = None


def image_configured() -> bool:
    """生图是否可用：IMAGE_* 三项任一缺失即视为未配置"""
    return bool(os.getenv("IMAGE_BASE_URL") and os.getenv("IMAGE_API_KEY") and os.getenv("IMAGE_MODEL"))


def _get_image_client(cfg=None) -> OpenAI:
    """获取生图客户端：cfg 有专用地址/密钥时用临时 client；否则沿用原单例"""
    global _image_client
    if cfg and cfg.get("image_base_url") and cfg.get("image_api_key"):
        return OpenAI(
            base_url=cfg["image_base_url"],
            api_key=cfg["image_api_key"],
            timeout=120,
            max_retries=1,
            **personal_http_options(cfg, "image"),
        )
    if _image_client is None:
        if not image_configured():
            raise RuntimeError("生图未配置")
        _image_client = OpenAI(
            base_url=os.getenv("IMAGE_BASE_URL"),
            api_key=os.getenv("IMAGE_API_KEY"),
            timeout=120,
            max_retries=1,
        )
    return _image_client


def _build_prompt(product: str, scene: str, description: str = "", image_kind: str = "scene", reference_image: str = "", market_style: str = "") -> str:
    """02 生图提示词：主体锚定 → 商品句与描述 → 模板构图/背景/光效 → 场景词 → 质量句与禁区 → 参考图约束（六段顺序拼接）

    M38：``market_style``（studio/detail/soft/context）非空时在场景词之后追加
    风格段（构图/布光/背景/环境道具 + 商品本体保持声明）；空串与既有提示词逐字符一致。
    """
    # None 视为空串：外部输入不抛错；未知 kind 交由 IMAGE_TEMPLATES.get 回退 scene
    product = product or ""
    scene = scene or ""
    description = description or ""
    image_kind = image_kind or ""
    reference_image = reference_image or ""
    market_style = market_style or ""
    template = IMAGE_TEMPLATES.get(image_kind, IMAGE_TEMPLATES["scene"])
    parts = []
    anchor = build_subject_anchor(product, description, image_kind)
    if anchor:
        parts.append(anchor)
    parts.append(f"一张{template['role']}：{product}")
    if description:
        parts.append(description)
    parts.append(template["composition"])
    parts.append(template["background"])
    parts.append(template["lighting"])
    scene_text = SCENE_WORDS.get(scene, "")
    if scene_text:
        parts.append(scene_text)
    style_text = market_styles.image_style_instruction(market_style)
    if style_text:
        parts.append(style_text)
    parts.append("画面干净、主体清晰、真实质感，突出产品本身")
    parts.append(template["forbidden"])
    if reference_image:
        parts.append(
            "参考图约束：Change 只改背景、场景、光线与构图裁切；"
            "Preserve 保留商品外形、颜色、材质、纹理、logo 位置与朝向；"
            "不改变商品设计、不新增配件、不新增文字、不变形"
        )
    return "，".join(parts) + "。"


def _decode_reference(data_url: str):
    """把前端上传的 data URL 参考图解码为 bytes；失败返回 None，不影响文生图"""
    if not data_url:
        return None
    try:
        payload = data_url.split(",", 1)[1] if "," in data_url else data_url
        raw = base64.b64decode(payload)
        return raw or None
    except Exception:
        return None


def extract_reference_bytes(item: Optional[dict]) -> Optional[bytes]:
    """从归一化生图结果提取首图字节作后续张参考：三形态按序尝试。

    image_b64（data URL）直接解码；image_path（/static/generated/<fname>）
    读 GEN_DIR 落盘文件（basename 防路径穿越）；image_url 走
    safe_download_image（https + 白名单 + 20MB 上限）。任一形态失败——
    缺键、解码失败、文件缺失、下载违规——收敛为 None 不抛错，
    供路由层把后续张降级为纯文生图并标注 consistency_degraded。
    """
    try:
        if not isinstance(item, dict):
            return None
        b64 = item.get("image_b64")
        if b64:
            return _decode_reference(str(b64))
        path = item.get("image_path")
        if path:
            fname = os.path.basename(str(path))
            full = os.path.join(GEN_DIR, fname)
            if not fname or not os.path.isfile(full):
                return None
            with open(full, "rb") as f:
                return f.read() or None
        url = item.get("image_url")
        if url:
            return safe_download_image(str(url)) or None
        return None
    except Exception:
        return None


def _sniff_image_ext(head: bytes) -> str:
    """按文件头嗅探真实格式：JPEG 头 → .jpg，PNG 头与其余 → .png（实测 URL 叫 .png 内容却是 JPEG）"""
    if head.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    return ".png"


def _download_generated_image(url: str) -> str:
    """下载远程生成图到 static/generated/，文件名按真实内容嗅探；异常由调用方降级处理"""
    os.makedirs(GEN_DIR, exist_ok=True)
    # 远程生成图一律经 SSRF 安全下载：https + 主机白名单 + 20MB/30s 上限
    content = safe_download_image(url)
    fname = uuid.uuid4().hex + _sniff_image_ext(content[:8])
    with open(os.path.join(GEN_DIR, fname), "wb") as f:
        f.write(content)
    return fname


def _normalize_image_response(data: dict) -> dict:
    """响应归一：url 通道落盘返 image_path；b64_json 拼 data URL；异常降级透远程 url"""
    items = data.get("data") if isinstance(data, dict) else None
    if not items or not isinstance(items[0], dict):
        return {"error": "生图接口返回里没有图片数据"}
    first = items[0]
    if first.get("url"):
        url = str(first["url"])
        try:
            fname = _download_generated_image(url)
            return {"image_path": "/static/generated/" + fname}
        except Exception as dl_err:
            # 落盘失败降级：img.src 仍能显示远程图，但会过期且下载可能被 CORS 拦
            logger.warning("生成图落盘失败，降级返回远程 URL（Expires 过后为裂图）：%s", dl_err)
            return {"image_url": url}
    b64 = first.get("b64_json")
    if b64:
        prefix = os.getenv("IMAGE_URL_PREFIX", "data:image/png;base64,")
        return {"image_b64": prefix + str(b64)}
    return {"error": "生图接口返回里既没有 url 也没有 b64_json"}


def _call_images_api(body: dict, cfg=None, reference_bytes=None) -> dict:
    """有参考图直打 Ark 原生图生图（/images/generations 带 image 数组）；失败或无参考图降级纯文生图链"""
    client = _get_image_client(cfg)
    if reference_bytes:
        try:
            # Ark（火山方舟）无 /images/edits 端点（SDK images.edit 实测 404，参考图会被静默丢弃），
            # Seedream 图生图走 /images/generations 原生 image 字段（data URL 数组）直打底层 post。
            # mime 按文件头嗅探（复用 _sniff_image_ext）：JPEG 头 → image/jpeg，其余 → image/png。
            # 浅拷贝避免 image 键污染外层 body——降级纯文生图路径复用 body 时不得再带参考图。
            ref_mime = "image/jpeg" if _sniff_image_ext(reference_bytes[:8]) == ".jpg" else "image/png"
            ref_data_url = "data:" + ref_mime + ";base64," + base64.b64encode(reference_bytes).decode("ascii")
            body_with_ref = dict(body)
            body_with_ref["image"] = [ref_data_url]
            data = client.post("/images/generations", cast_to=object, body=body_with_ref)
            return data if isinstance(data, dict) else {"data": []}
        except Exception as ref_err:
            logger.warning("带参考图生图失败（%s），降级为纯文生图", ref_err)
    try:
        resp = client.images.generate(
            model=body["model"], prompt=body["prompt"], size=body["size"],
        )
        return resp.model_dump()
    except Exception as sdk_err:
        logger.warning("SDK images.generate 不可用（%s），降级为底层 post 直连", sdk_err)
        data = client.post("/images/generations", cast_to=object, body=body)
        return data if isinstance(data, dict) else {"data": []}

def generate_scene_image(product: str, scene: str, description: str = "", image_kind: str = "scene", reference_image: str = "", cfg=None, market_style: str = "") -> dict:
    """生图主入口：支持商品主图 / 详情长图 / 场景图；失败返回 error，不抛 500

    M38：``market_style`` 透传给 _build_prompt（studio/detail/soft/context），
    空串走原有提示词。
    """
    if cfg:
        ready = bool(cfg.get("image_base_url") and cfg.get("image_api_key") and cfg.get("image_model"))
    else:
        ready = image_configured()
    if not ready:
        raise RuntimeError("生图未配置")
    size = IMAGE_TEMPLATES.get(image_kind, IMAGE_TEMPLATES["scene"])["size"]
    body = {
        "model": (cfg or {}).get("image_model") or os.getenv("IMAGE_MODEL"),
        "prompt": _build_prompt(
            product, scene, description, image_kind,
            reference_image=reference_image, market_style=market_style,
        ),
        "size": size,
    }
    reference_bytes = _decode_reference(reference_image)
    # M44：生图也是模型调用，纳入并发保护（超过 LLM_MAX_CONCURRENT 时 FIFO 排队）
    with request_queue.llm_slot(source="image"):
        try:
            data = _call_images_api(body, cfg=cfg, reference_bytes=reference_bytes)
        except Exception as raw_err:
            if size != "1024x1024":
                logger.warning("长图尺寸失败（%s），降级 1024x1024 重试", raw_err)
                body["size"] = "1024x1024"
                try:
                    data = _call_images_api(body, cfg=cfg, reference_bytes=reference_bytes)
                except Exception as second_err:
                    return _error_result(second_err)
            else:
                return _error_result(raw_err)
    logger.info("生图接口原始响应（截断）：%s", str(data)[:800])
    return _normalize_image_response(data)


def _error_result(err: Exception) -> dict:
    """生图失败返回 error dict（不抛 500）；M44 附带 status_code 供路由层降级判定。"""
    result = {"error": f"生图失败：{err}"}
    status = degrade.error_status(err)
    if status is not None:
        result["status_code"] = status
    return result
