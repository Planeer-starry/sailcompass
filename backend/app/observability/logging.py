"""结构化日志骨架。

统一输出格式，仅写标准错误流（不落文件、不主动记录任何业务数据）。
本模块只提供取用 logger 的入口，不改变现有模块的日志行为。
"""
from __future__ import annotations

import logging

_LOG_FORMAT = "%(asctime)s | %(levelname)s | %(name)s | %(message)s"
_DATE_FORMAT = "%Y-%m-%dT%H:%M:%S%z"
_NAME_PREFIX = "sailcompass"
_CONFIGURED_FLAG = "_sailcompass_configured"


def get_logger(name: str) -> logging.Logger:
    """返回带统一格式的标准 logging.Logger。

    同名调用返回同一实例，且只挂载一次 handler（幂等）。
    """
    logger_name = f"{_NAME_PREFIX}.{name}" if name else _NAME_PREFIX
    logger = logging.getLogger(logger_name)

    if not getattr(logger, _CONFIGURED_FLAG, False):
        handler = logging.StreamHandler()
        handler.setFormatter(logging.Formatter(_LOG_FORMAT, _DATE_FORMAT))
        logger.addHandler(handler)
        logger.propagate = False
        setattr(logger, _CONFIGURED_FLAG, True)

    return logger