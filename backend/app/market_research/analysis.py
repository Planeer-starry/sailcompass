from collections import defaultdict
from datetime import timedelta
from statistics import median

from ..domain import product_selection as selection
from .schema import MarketObservation


def summarize_prices(products):
    distributions = defaultdict(list)
    for product in products:
        if product.price is not None and product.currency:
            distributions[(product.source_name, product.platform, product.market, product.currency)].append(product.price)
    return [{'source_name': key[0], 'platform': key[1], 'market': key[2], 'currency': key[3], 'sample_size': len(values),
             'low': str(min(values)), 'median': str(median(values)), 'high': str(max(values))}
            for key, values in distributions.items()]


def local_observations(repo, owner, scope, today):
    datasets = repo.selection.list(owner, 'dataset')
    window = selection.opportunities(scope, datasets, [], today)
    series = []
    for item in window['items'][:20]:
        for source in item['series']:
            if source['points'] and len(series) < 10:
                series.append({'product': item['product'], 'keyword': item['keyword'] or scope.query, 'market': item['market'],
                               'platform': item['platform'], **{key: value for key, value in source.items() if key != 'points'},
                               'points': [MarketObservation(keyword=item['keyword'] or scope.query, market=item['market'],
                                                            platform=item['platform'], trend_value=point['value'],
                                                            observation_period=point['day'], source_name=source['source'],
                                                            source_url=source['source_url'], kind=source['kind'], method=source['method'])
                                          .model_dump(mode='json') for point in source['points'][-90:]]})
    return window['items'], series


def rank_products(products, local, weights):
    by_name = {item['product'].casefold(): item for item in local}
    prices, counts = defaultdict(list), defaultdict(int)
    for product in products:
        if product.platform and product.market and product.category:
            scope = (product.source_name, product.platform, product.market, product.category)
            counts[scope] += 1
            if product.price is not None and product.currency:
                prices[scope + (product.currency,)].append(product.price)
    output = []
    for product in products:
        group = (product.source_name, product.platform, product.market, product.category)
        equivalents = prices[group + (product.currency,)]
        previous = by_name.get(product.product_name.casefold()) if product.platform else None
        if previous and (previous['market'], previous['platform'].casefold()) != (product.market, product.platform.casefold()):
            previous = None
        base = median(equivalents) if len(equivalents) >= 3 else None
        price_value = round(float(max(0, min(100, 100 - 50 * product.price / base))), 1) if base and product.price is not None else None
        competitors = counts[group] - 1 if counts[group] > 1 else None
        metrics = {
            'demand': previous['demand'] if previous else None,
            'trend': previous['scores']['trend'] if previous and previous['series'][0]['kind'] == 'market_signal' else None,
            'competition': max(0, 100 - competitors * 2) if competitors is not None else None,
            'profit': price_value,
        }
        observed = sum(weights[key] for key, score in metrics.items() if score is not None)
        possible = 100 - weights['coverage']
        coverage = round(100 * observed / possible) if possible else 0
        actual = sum(score is not None and weights[key] > 0 for key, score in metrics.items())
        metrics['coverage'] = coverage
        score = round(sum(weights[key] * measure for key, measure in metrics.items() if measure is not None) / 100, 1)
        output.append({'id': selection.fingerprint(product.external_id), 'product': product.model_dump(mode='json'),
                       'score': score if actual >= 2 and coverage >= 50 else None, 'scores': metrics,
                       'coverage': coverage, 'sample_competitors': competitors,
                       'trend_direction': previous['trend'] if previous and metrics['trend'] is not None else 'unknown',
                       'price_basis': {'median': str(base), 'sample_size': len(equivalents)} if base else None,
                       'demand_evidence': previous['series'][0] if previous and previous['demand'] is not None else None})
    return sorted(output, key=lambda item: (item['score'] is None, -(item['score'] or 0), item['product']['product_name'], item['id']))


def report(scope, now, sources, products, links, local, market_series):
    return {'market': scope.market, 'platform': scope.platform, 'category': scope.category, 'keyword': scope.query,
            'window_from': (now.date() - timedelta(days=scope.days - 1)).isoformat(), 'window_to': now.date().isoformat(),
            'collected_at': now.isoformat(), 'weights': scope.weights, 'sources': sources, 'links': links,
            'prices': summarize_prices(products), 'series': market_series, 'ranking': rank_products(products, local, scope.weights),
            'limitations': [
                '目录及在售接口提供采集时的样本。观测范围适用于带日期的序列与搜索筛选。',
                '样本竞品数限同来源、市场、渠道和类目，不能外推为市场总量。',
                '样本报价按币种分组。价格相对位置只说明样本内报价，利润需额外核算成本。',
                '搜索线索、相对热度、需求指数和实际销量具有各自的口径。暂无可验证的销量预测依据。',
            ]}
