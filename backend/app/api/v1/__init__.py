"""API v1 路由汇总：各子路由路径字面以 /api/ 开头，这里不再加前缀。"""
from fastapi import APIRouter

from . import ask, catalog, chat, compat, exports, health, images, intent, revisions, settings, stream, tasks, translate

router = APIRouter()

router.include_router(health.router)
router.include_router(catalog.router)
router.include_router(compat.router)
router.include_router(tasks.router)
router.include_router(stream.router)
router.include_router(chat.router)
router.include_router(ask.router)
router.include_router(translate.router)
router.include_router(intent.router)
router.include_router(revisions.router)
router.include_router(images.router)
router.include_router(exports.router)
router.include_router(settings.router)

__all__ = ["router"]