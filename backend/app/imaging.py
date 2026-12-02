"""上传图片字节级安全处理：读取上限、PIL 解码、EXIF 方向校正、像素上限保护、重编码 JPEG。

纯函数、无全局状态；解码失败统一抛 `ImageDecodeError`，由路由层映射为 400。
"""
import io

from PIL import Image, ImageOps

MAX_UPLOAD_BYTES: int = 20 * 1024 * 1024
MAX_DECODE_PIXELS: int = 40_000_000


class ImageDecodeError(Exception):
    """图片为空、无法解码或解码像素超过上限时抛出。"""


def decode_image(raw: bytes) -> bytes:
    """把上传字节解码为经 EXIF 校正、RGB、重编码的 JPEG 字节。"""
    if not raw:
        raise ImageDecodeError("图片为空")
    try:
        with Image.open(io.BytesIO(raw)) as source:
            width, height = source.size
            if width * height > MAX_DECODE_PIXELS:
                raise ImageDecodeError("图片像素过大")
            upright = ImageOps.exif_transpose(source)
            rgb = upright.convert("RGB")
    except ImageDecodeError:
        raise
    except Exception as error:
        raise ImageDecodeError("图片无法解码") from error
    output = io.BytesIO()
    rgb.save(output, format="JPEG", quality=90)
    return output.getvalue()