"""observability/logging.py 骨架单测：get_logger 可用与幂等。"""
from __future__ import annotations

import logging

from app.observability import get_logger
from app.observability.logging import get_logger as get_logger_from_module


def test_get_logger_returns_standard_logger() -> None:
    logger = get_logger("unit.test")
    assert isinstance(logger, logging.Logger)
    assert logger.handlers, "应挂载统一格式的 handler"
    assert all(isinstance(h, logging.StreamHandler) for h in logger.handlers)
    assert logger.propagate is False


def test_get_logger_reexported_from_package() -> None:
    assert get_logger is get_logger_from_module


def test_get_logger_is_idempotent() -> None:
    first = get_logger("unit.idempotent")
    handler_count = len(first.handlers)
    second = get_logger("unit.idempotent")
    assert first is second
    assert len(second.handlers) == handler_count


def test_get_logger_does_not_attach_file_handler() -> None:
    logger = get_logger("unit.no-file")
    assert not any(isinstance(h, logging.FileHandler) for h in logger.handlers)