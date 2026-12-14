from datetime import datetime
from urllib.parse import urlencode

from ..http import fetch
from ..schema import Product, label
from ..sources import OFF, country_for, env, food_tag


async def open_food_facts(client, scope, now):
    _, country, _ = country_for(scope)
    tag = food_tag(scope)
    params = {'categories_tags_en': tag, 'countries_tags_en': 'en:' + country, 'page_size': 15,
              'fields': 'code,product_name,brands,countries_tags,categories_tags,quantity'}
    result = await fetch(client, 'GET', OFF, key='off', interval=6.5, params=params,
                         headers={'User-Agent': env('USER_AGENT') or 'SailCompass/6.0 (Market Research)'})
    collected = datetime.now(now.tzinfo)
    products = []
    origin = OFF + '?' + urlencode(params)
    for row in result.get('products', [])[:15]:
        if not isinstance(row, dict) or ('en:' + country) not in (row.get('countries_tags') or []):
            continue
        code = label(row.get('code'), 32)
        title = label(row.get('product_name'))
        if not (code and code.isdigit() and title):
            continue
        products.append(Product(external_id='off:' + code, product_name=title, brand=label(row.get('brands')),
                                market=scope.market, category=tag, product_features=[size] if (size := label(row.get('quantity'))) else [],
                                product_url='https://world.openfoodfacts.org/product/' + code,
                                source_name='Open Food Facts', source_url=origin, collected_at=collected))
    return {'products': products, 'links': []}
