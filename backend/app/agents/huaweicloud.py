"""出海罗盘 · 华为云 ModelArts Studio / MaaS 模型预设

华为云 ModelArts Studio 的 MaaS 服务对外提供 OpenAI 兼容端点（chat/completions、
images 等），因此这里只做「配置预设」：读取 HUAWEICLOUD_* 环境变量后，可直接复用
agents.client / llm_config 现有调用链，不需要新增适配层。

依据与状态：
- 环境变量：HUAWEICLOUD_BASE_URL / HUAWEICLOUD_API_KEY / HUAWEICLOUD_MODEL，
  可选 HUAWEICLOUD_VISION_MODEL / HUAWEICLOUD_IMAGE_MODEL。
- 端点地址与模型名以华为云官方文档为准（待人工核对）：
  https://support.huaweicloud.com/modelarts/index.html
  https://www.huaweicloud.com/product/modelarts.html

无凭据时 configured=False 且不抛错，保证不配置 .env 也能正常启动与探活。
"""
import os


def _env(name: str) -> str:
    """读取环境变量并去空白；缺失返回空串"""
    return (os.getenv(name, "") or "").strip()


def get_huaweicloud_config() -> dict:
    """返回华为云预设；base_url+api_key+model 三项齐全才算 configured"""
    base_url = _env("HUAWEICLOUD_BASE_URL")
    api_key = _env("HUAWEICLOUD_API_KEY")
    model = _env("HUAWEICLOUD_MODEL")
    return {
        "base_url": base_url,
        "api_key": api_key,
        "model": model,
        "vision_model": _env("HUAWEICLOUD_VISION_MODEL"),
        "image_model": _env("HUAWEICLOUD_IMAGE_MODEL"),
        "configured": bool(base_url and api_key and model),
    }