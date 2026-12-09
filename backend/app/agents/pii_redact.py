"""可选文本脱敏，在请求到达模型之前替换常见联系方式。"""
import os
import re

_CONTACTS = (
    (re.compile(r"[A-Z0-9._%+\-]+@[A-Z0-9.\-]+\.[A-Z]{2,}", re.IGNORECASE), "【邮箱已隐藏】"),
    (re.compile(r"(?<![\d.])(?:\+86[ -]?)?1[3-9]\d{9}(?![\d.])"), "【手机号已隐藏】"),
)


def mask_messages(messages: list) -> list:
    if os.getenv("SAILCOMPASS_PII_MASK", "").strip().lower() not in ("1", "yes", "true"):
        return messages
    result = []
    for message in messages:
        if not isinstance(message, dict) or not isinstance(message.get("content"), str):
            result.append(message)
            continue
        text = message["content"]
        for pattern, placeholder in _CONTACTS:
            text = pattern.sub(placeholder, text)
        result.append({**message, "content": text})
    return result
