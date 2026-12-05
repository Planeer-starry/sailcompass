"""M6a 对象存储适配：STORAGE_BACKEND=local|obs，OBS 缺凭据或不可用时回落 local。

M6a 不依赖真实 OBS 凭据：写路径永远可用（local），后端标识写进 image_asset.storage。

M33：新增私有图片资产 API（save_asset / load_asset / delete_asset）——生成图原图
存服务端持久目录或 OBS 私有对象，由内容接口按记录的存储键读取，绝不进公开静态。
"""
from __future__ import annotations

import os
import re
import uuid
from pathlib import Path
from typing import Optional, Union

from ..config import BACKEND_DIR
from ..observability.logging import get_logger

STORAGE_ENV = "STORAGE_BACKEND"
OBS_ENV_KEYS = ("OBS_ENDPOINT", "OBS_BUCKET", "OBS_AK", "OBS_SK")
LOCAL_BACKEND = "local"
OBS_BACKEND = "obs"

logger = get_logger("storage.objects")

_obs_client = None


def _env(name: str) -> str:
    return str(os.getenv(name, "") or "").strip()


def _missing_obs_credentials() -> list[str]:
    return [name for name in OBS_ENV_KEYS if not _env(name)]


def storage_backend() -> str:
    """当前实际可用后端：STORAGE_BACKEND 非 obs 或 OBS 凭据不全时一律 local（并 WARN）。"""
    configured = _env(STORAGE_ENV).lower() or LOCAL_BACKEND
    if configured != OBS_BACKEND:
        return LOCAL_BACKEND
    missing = _missing_obs_credentials()
    if missing:
        logger.warning("STORAGE_BACKEND=obs 但缺少 %s，回落 local", "、".join(missing))
        return LOCAL_BACKEND
    return OBS_BACKEND


def _get_obs_client():
    """惰性创建 OBS 客户端；SDK 未安装时由调用方捕获 ImportError 并回落。"""
    global _obs_client
    if _obs_client is None:
        from obs import ObsClient  # type: ignore[import-not-found]  # 可选依赖

        _obs_client = ObsClient(
            access_key_id=_env("OBS_AK"),
            secret_access_key=_env("OBS_SK"),
            server=_env("OBS_ENDPOINT"),
        )
    return _obs_client


def _obs_url(name: str) -> str:
    endpoint = _env("OBS_ENDPOINT").rstrip("/")
    return f"{endpoint}/{_env('OBS_BUCKET')}/generated/{name}"


def _upload_to_obs(source: Union[bytes, str], name: str) -> str:
    """上传图片到 OBS 并返回访问 URL；失败抛异常由调用方回落。"""
    body = source if isinstance(source, (bytes, bytearray)) else str(source)
    client = _get_obs_client()
    key = f"generated/{name}"
    resp = client.putContent(_env("OBS_BUCKET"), key, body)
    status_code = getattr(resp, "status", 0)
    if isinstance(status_code, int) and status_code >= 300:
        raise RuntimeError(f"OBS 上传失败：status={status_code}")
    return _obs_url(name)


def store_image(image_bytes_or_url: Union[bytes, str], name: str) -> tuple[Union[bytes, str], str]:
    """保存一张图片，返回 (内容或 URL, 实际后端)。

    local：原样返回传入的字节/URL；obs：上传成功返回 OBS 访问地址，任何失败 WARN 后回落 local。
    """
    source = image_bytes_or_url
    backend = storage_backend()
    if backend != OBS_BACKEND:
        return source, LOCAL_BACKEND
    try:
        return _upload_to_obs(source, name), OBS_BACKEND
    except Exception as exc:
        logger.warning("OBS 上传失败（%s），回落 local：%s", type(exc).__name__, exc)
        return source, LOCAL_BACKEND

# ---------------------------------------------------------------------------
# M33：私有图片资产（生成图原图）
# ---------------------------------------------------------------------------
ASSET_DIR_ENV = "ASSET_STORAGE_DIR"      # 私有资产根目录（部署时指向持久挂载点）
LOCAL_ASSET_PREFIX = "assets/"           # local 后端 object_key 前缀
OBS_ASSET_PREFIX = "generated-assets/"   # obs 后端私有对象前缀（非公开 generated/）
ALLOWED_ASSET_EXTS = ("png", "jpg")      # 与魔数嗅探结果一一对应

# object_key 只允许本次生成的安全形态：assets/<32位hex>.<ext>，防读取时路径穿越
_ASSET_KEY_RE = re.compile(r"^assets/[0-9a-f]{32}\.(png|jpg)$")


def asset_root() -> Path:
    """私有资产根目录：ASSET_STORAGE_DIR 优先（持久挂载点），默认 backend/data/assets。"""
    env_dir = _env(ASSET_DIR_ENV)
    if env_dir:
        return Path(env_dir)
    return BACKEND_DIR / "data" / "assets"


def _asset_path(key: str) -> Optional[Path]:
    """object_key → 本地绝对路径；不匹配安全形态的键返回 None（一律拒读）。"""
    if not _ASSET_KEY_RE.match(key or ""):
        return None
    return asset_root() / key


def save_asset(data: bytes, ext: str, backend: str = "") -> tuple[str, str]:
    """保存私有资产字节，返回 (object_key, 实际后端)。

    obs 后端上传私有对象（generated-assets/ 前缀，非公开 generated/）；上传失败
    WARN 后回落本地持久目录。键即存储位置，读取由内容接口按记录解析，不拼 URL。
    """
    ext = (ext or "").lower()
    if ext not in ALLOWED_ASSET_EXTS:
        raise ValueError(f"非法资产扩展名：{ext}")
    backend = backend or storage_backend()
    name = uuid.uuid4().hex + "." + ext
    if backend == OBS_BACKEND:
        try:
            client = _get_obs_client()
            key = OBS_ASSET_PREFIX + name
            resp = client.putContent(_env("OBS_BUCKET"), key, data)
            status = getattr(resp, "status", 0)
            if isinstance(status, int) and status < 300:
                return key, OBS_BACKEND
            logger.warning("OBS 私有资产上传失败（status=%s），回落本地", status)
        except Exception as exc:
            logger.warning("OBS 私有资产上传失败（%s），回落本地", exc)
    local_key = LOCAL_ASSET_PREFIX + name
    path = asset_root() / local_key
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(data)
    return local_key, LOCAL_BACKEND


def load_asset(key: str) -> bytes:
    """读取私有资产字节。

    文件不存在 → FileNotFoundError（永久缺失，调用方转 404）；
    其他 OSError 冒泡（暂时不可用，调用方转 503）。
    """
    if (key or "").startswith(OBS_ASSET_PREFIX):
        client = _get_obs_client()
        resp = client.getObject(_env("OBS_BUCKET"), key)
        status = getattr(resp, "status", 0)
        if isinstance(status, int) and status == 404:
            raise FileNotFoundError(key)
        if isinstance(status, int) and status >= 300:
            raise OSError(f"OBS 读取失败：status={status}")
        body = getattr(resp, "body", None)
        if hasattr(body, "read"):
            return body.read() or b""
        return bytes(body or b"")
    path = _asset_path(key or "")
    if path is None:
        raise FileNotFoundError(key or "")
    with open(path, "rb") as f:
        return f.read()


def delete_asset(key: str) -> None:
    """物理删除私有资产；不存在静默跳过（幂等），删除失败 WARN 不抛。"""
    if (key or "").startswith(OBS_ASSET_PREFIX):
        try:
            client = _get_obs_client()
            client.deleteObject(_env("OBS_BUCKET"), key)
        except Exception as exc:
            logger.warning("OBS 私有资产删除失败（%s）：%s", key, exc)
        return
    path = _asset_path(key or "")
    if path is None:
        return
    try:
        if path.is_file():
            path.unlink()
    except OSError as exc:
        logger.warning("私有资产删除失败（%s）：%s", key, exc)


def cleanup_assets(keys) -> None:
    """批量清理本次产生的私有资产（DB 提交失败回滚用），尽力而为且幂等。"""
    for key in keys or []:
        delete_asset(key)