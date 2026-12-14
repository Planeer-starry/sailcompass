import json

from ..domain.competitors import parse_model_json
from ..market_research.schema import label
from .client import call_llm, load_prompt


def analyze(report, config):
    facts = {}
    for row in report['ranking'][:18]:
        product = row['product']
        facts[row['id']] = {key: product[key] for key in ('product_name', 'brand', 'platform', 'market', 'category',
                                                          'price', 'currency', 'product_features', 'source_name')}
    for index, link in enumerate(report['links'][:10]):
        facts['web-' + str(index)] = {'title': link['title'], 'source_name': link['source_name'], 'kind': 'search_result'}
    for index, series in enumerate(report['series'][:10]):
        facts['series-' + str(index)] = {'product': series['product'], 'metric': series['kind'], 'source': series['source'],
                                        'point_count': len(series['points']), 'through': series['to']}
    response = call_llm(load_prompt('market_research'), json.dumps({'market': report['market'], 'platform': report['platform'],
                        'evidence': facts}, ensure_ascii=False), temperature=0.2, cfg=config)
    payload = parse_model_json(response)
    output = []
    for line in payload.get('findings', [])[:5]:
        if not isinstance(line, dict) or not isinstance(line.get('evidence'), list):
            continue
        ids = list(dict.fromkeys(key for key in line['evidence'] if isinstance(key, str) and key in facts))[:5]
        if line.get('kind') in ('hypothesis', 'action') and ids and (text := label(line.get('text'), 320)):
            output.append({'kind': line['kind'], 'text': text, 'evidence': ids})
    return output
