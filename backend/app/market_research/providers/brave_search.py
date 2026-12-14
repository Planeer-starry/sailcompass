from datetime import datetime, timedelta

from ..http import fetch
from ..schema import https_url, label
from ..sources import BRAVE, PLATFORM_DOMAINS, country_for, env


async def brave(client, scope, now):
    country, _, ebay_domain = country_for(scope)
    platform = scope.platform.casefold()
    domain = ebay_domain if platform == 'ebay' else PLATFORM_DOMAINS.get(scope.platform)
    if platform == 'amazon' and country in {'GB', 'DE', 'FR', 'IT', 'ES', 'CA', 'AU', 'JP'}:
        domain = {'GB': 'amazon.co.uk', 'AU': 'amazon.com.au', 'JP': 'amazon.co.jp'}.get(country, 'amazon.' + country.lower())
    query = ' '.join(filter(None, [scope.query, scope.category, f'site:{domain}' if domain else scope.platform]))
    start = now.date() - timedelta(days=scope.days - 1)
    params = {'q': query, 'count': 10, 'result_filter': 'web', 'freshness': f'{start}to{now.date()}'}
    if country:
        params['country'] = 'UK' if country == 'GB' else country
    data = await fetch(client, 'GET', BRAVE, key='brave', interval=1.2, params=params,
                       headers={'X-Subscription-Token': env('BRAVE_API_KEY')})
    collected = datetime.now(now.tzinfo).isoformat()
    links = [{'title': title, 'url': url, 'source_name': 'Brave Search', 'source_url': BRAVE, 'collected_at': collected}
             for row in (data.get('web') or {}).get('results', [])[:10] if isinstance(row, dict)
             and (url := https_url(row.get('url'))) and (title := label(row.get('title')))]
    return {'products': [], 'links': links}
