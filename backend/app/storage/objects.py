"""M6a 对象存储适配：STORAGE_BACKEND=local|obs，OBS 缺凭据或不可用时回落 local。

M6a 不依赖真实 OBS 凭据：写路径永远可用（local），后端标识写进 image_asset.storage。
"""
from __future__ import annotations

import os
from typing import Union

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