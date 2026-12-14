import asyncio
from datetime import datetime
from decimal import Decimal
from urllib.parse import urlsplit
from urllib.robotparser import RobotFileParser

from ...domain.competitors import _jsonld_products, parse_structured_quote
from ...security_net import UnsafePageError, safe_fetch_page
from ..http import SourceError, budget
from ..schema import Product, label
from ..sources import approved_pages


def _approved_product_page(url):
    parts = urlsplit(url)
    host = parts.hostname
    robots = parts.scheme + '://' + parts.netloc + '/robots.txt'
    # Require a readable robots file and constrain every redirect to the approved host.
    _, policy = safe_fetch_page(robots, allowlist=[host], max_bytes=64_000, timeout=5, max_redirects=0)
    if '<html' in policy[:500].lower():
        raise SourceError('robots.txt 未返回可识别的规则')
    parser = RobotFileParser(robots)
    parser.parse(policy.splitlines())
    if not parser.can_fetch('SailCompass', url):
        raise SourceError('robots.txt 禁止采集该商品页')
    _, html = safe_fetch_page(url, allowlist=[host], max_bytes=950_000, timeout=5, max_redirects=0)
    return html


async def public_pages(client, scope, now):
    products, issues = [], []
    term = scope.query or scope.category
    for url in approved_pages():
        try:
            await budget.wait('page:' + urlsplit(url).hostname, 4.0)
            html = await asyncio.to_thread(_approved_product_page, url)
        except (UnsafePageError, SourceError) as exc:
            issues.append(f'{urlsplit(url).hostname} · {getattr(exc, "status", None) or "规则或网络限制"}')
            continue
        for node in _jsonld_products(html)[:1]:
            title = label(node.get('name'))
            if not title or term.casefold() not in title.casefold():
                continue
            parsed = parse_structured_quote(html) or {}
            brand = node.get('brand')
            amount = parsed.get('amount_minor')
            price = Decimal(amount) / (1 if parsed.get('currency') == 'JPY' else 100) if amount is not None else None
            products.append(Product(external_id='page:' + url, product_name=title,
                                    brand=label(brand.get('name') if isinstance(brand, dict) else brand),
                                    price=price, currency=parsed.get('currency'),
                                    product_url=url, source_name='获准的公开商品网页', source_url=url, collected_at=datetime.now(now.tzinfo)))
    if not products and issues:
        raise SourceError('；'.join(issues))
    return {'products': products, 'links': [], 'message': '；'.join(issues)}
