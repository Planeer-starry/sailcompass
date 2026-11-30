"""可观测性包：统一日志入口。"""
from __future__ import annotations

from .logging import get_logger, mask_secret

__all__ = ["get_logger", "mask_secret"]