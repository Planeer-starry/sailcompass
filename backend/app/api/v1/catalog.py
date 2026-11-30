"""类目端点：全部枚举取自 domain.catalog，零字面量。"""
from fastapi import APIRouter

from ...domain import catalog as domain_catalog
from ...settings import get_settings

router = APIRouter()


def _group(items) -> list[dict]:
    """按 group 聚合 code，保持枚举首次出现顺序与组内原序。"""
    groups: dict[str, list[str]] = {}
    for item in items:
        groups.setdefault(item.group, []).append(item.code)
    return [{"group": group, "items": codes} for group, codes in groups.items()]


@router.get("/api/v1/catalog")
def catalog():
    """返回品类/平台/市场/语言与市场默认语言。"""
    settings = get_settings()
    return {
        "version": settings.app_version,
        "categories": [c.code for c in domain_catalog.CATEGORIES],
        "platforms": _group(domain_catalog.PLATFORMS),
        "markets": _group(domain_catalog.MARKETS),
        "languages": [{"value": lang.code, "zh": lang.zh} for lang in domain_catalog.LANGUAGES],
        "defaults": dict(domain_catalog.MARKET_DEFAULT_LANGUAGE),
    }