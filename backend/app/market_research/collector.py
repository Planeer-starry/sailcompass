import asyncio
import logging
import time
from copy import deepcopy

import httpx

from .http import SourceError
from .providers.brave_search import brave
from .providers.ebay_browse import ebay
from .providers.food_catalog import open_food_facts
from .providers.public_pages import public_pages
from .sources import approved_pages, state


LOGGER = logging.getLogger(__name__)
_cache = {}
CACHE_SECONDS = 900
CACHE_LIMIT = 96
ADAPTERS = {'open_food_facts': open_food_facts, 'brave': brave, 'ebay': ebay, 'public_pages': public_pages}


async def gather(scope, now, status):
    definitions = state(scope)
    result = {key: {'id': key, 'name': name, 'status': code, 'message': message, 'count': 0}
              for key, (name, code, message) in definitions.items()}
    active = [key for key, (_, code, _) in definitions.items() if code == 'ready']
    if not active:
        return [], [], list(result.values())

    async with httpx.AsyncClient(timeout=httpx.Timeout(12, connect=6), follow_redirects=False, trust_env=False) as client:
        async def collect(key):
            identity = (key, scope.market, scope.platform, scope.category, scope.query, scope.days,
                        now.date(), tuple(approved_pages()) if key == 'public_pages' else ())
            cached = _cache.get(identity)
            if cached and cached[0] > time.monotonic():
                return key, deepcopy(cached[1]), 'cached', None
            try:
                async with asyncio.timeout(46):
                    data = await ADAPTERS[key](client, scope, now)
                if len(_cache) >= CACHE_LIMIT:
                    _cache.pop(next(iter(_cache)))
                _cache[identity] = (time.monotonic() + CACHE_SECONDS, deepcopy(data))
                return key, data, 'ok', None
            except (SourceError, TimeoutError) as exc:
                return key, None, 'failed', str(exc) or '数据源超时'
            except Exception:
                LOGGER.warning('market research source response rejected id=%s', key)
                return key, None, 'failed', '数据源返回了不受支持的内容'

        tasks = [asyncio.create_task(collect(key)) for key in active]
        products, links = [], []
        try:
            for completed in asyncio.as_completed(tasks):
                key, records, code, error = await completed
                entry = result[key]
                entry.update(status=code, message=error or '')
                if records:
                    entry.update(count=len(records['products']) + len(records['links']), message=records.get('message') or '')
                    products.extend(records['products'])
                    links.extend(records['links'])
                status(list(result.values()))
        finally:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
    unique_products = {}
    for product in sorted(products, key=lambda item: (item.source_name, item.external_id)):
        unique_products.setdefault(product.product_url, product)
    unique_links = {row['url']: row for row in links}
    return list(unique_products.values()), list(unique_links.values()), list(result.values())
