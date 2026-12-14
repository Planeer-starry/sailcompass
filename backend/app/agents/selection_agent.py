"""Evidence-grounded selection advice using the existing configured text model."""
import json

from .client import call_llm, load_prompt


def advise(item: dict, config: dict) -> str:
    fields = ('product', 'category', 'keyword', 'market', 'platform', 'observed_at', 'demand',
              'trend', 'competition', 'competitors', 'price', 'margin', 'score', 'coverage')
    evidence = {key: item[key] for key in fields}
    evidence['series'] = [{'kind': series['kind'], 'from': series['from'], 'to': series['to'],
                           'observations': len(series['points'])} for series in item['series']]
    return call_llm(load_prompt('selection_strategy'), json.dumps(evidence, ensure_ascii=False),
                    temperature=0.2, cfg=config).strip()[:1600]
