import re
from datetime import datetime
from urllib.parse import urlencode

from pydantic import ValidationError

from ..http import SourceError, fetch
from ..schema import Product, https_url, label
from ..sources import EBAY, country_for, env


async def ebay(client, scope, now):
    country, _, ebay_domain = country_for(scope)
    token = await fetch(client, 'POST', 'https://api.ebay.com/identity/v1/oauth2/token', key='ebay-oauth', interval=1,
                        auth=(env('EBAY_CLIENT_ID'), env('EBAY_CLIENT_SECRET')),
                        data={'grant_type': 'client_credentials', 'scope': 'https://api.ebay.com/oauth/api_scope'})
    if not (access := token.get('access_token')):
        raise SourceError('eBay 未返回访问令牌')
    query = ' '.join(filter(None, [scope.query, scope.category]))[:100]
    result = await fetch(client, 'GET', EBAY, key='ebay', interval=1.2,
                         params={'q': query, 'limit': 20, 'filter': 'buyingOptions:{FIXED_PRICE}'},
                         headers={'Authorization': 'Bearer ' + access,
                                  'X-EBAY-C-MARKETPLACE-ID': 'EBAY_' + ('GB' if country == 'GB' else country)})
    collected = datetime.now(now.tzinfo)
    products = []
    origin = f'https://www.{ebay_domain}/sch/i.html?' + urlencode({'_nkw': query})
    for row in result.get('itemSummaries', [])[:20]:
        if not isinstance(row, dict):
            continue
        url, title, item_id = https_url(row.get('itemWebUrl')), label(row.get('title')), label(row.get('itemId'))
        if not (url and title and item_id):
            continue
        quote = row.get('price') or {}
        currency = quote.get('currency')
        price = quote.get('value') if isinstance(currency, str) and re.fullmatch('[A-Z]{3}', currency) else None
        categories = row.get('categories') or []
        category = label(categories[-1].get('categoryName')) if categories and isinstance(categories[-1], dict) else None
        try:
            products.append(Product(external_id='ebay:' + item_id, product_name=title, platform='eBay', market=scope.market,
                                    category=category, price=price, currency=currency if price is not None else None,
                                    product_url=url, source_name='eBay Browse', source_url=origin, collected_at=collected))
        except ValidationError:
            continue
    return {'products': products, 'links': []}
