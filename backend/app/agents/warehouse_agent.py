"""Model-assisted explanation of the warehouse assessment."""
import json

from .client import call_llm, load_prompt


def explain(assessment: dict, cfg: dict) -> str:
    return call_llm(
        load_prompt("warehouse_risk"),
        json.dumps(assessment, ensure_ascii=False),
        temperature=0.2,
        cfg=cfg,
    ).strip()[:1200]
