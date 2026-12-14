"""Ask the model for candidate mappings and source excerpts, never business writes."""

import json

from .client import _strip_code_fence, call_llm, load_prompt
from ..domain.file_import import FIELDS


def assist(preview: dict, profile: str, cfg=None) -> None:
    probes = {}
    for section in preview["sections"]:
        if section["kind"] not in FIELDS:
            continue
        for column in section["columns"]:
            if not column["field"] and column["label"] and column["method"] == "unmapped" and len(probes) < 32:
                probes[f"c{section['index']}-{column['index']}"] = (section, column)
    excerpts = {}
    if profile == "product":
        for index, chunk in enumerate(preview["source"]["chunks"]):
            for number, line in enumerate(chunk["text"].splitlines(), 1):
                if line.strip() and len(excerpts) < 28:
                    excerpts[f"p{index}-{number}"] = (chunk["label"], number, line.strip()[:180])
    if not probes and not excerpts:
        return
    payload = {
        "columns": [{"id": key, "label": column["label"][:100], "allowed": list(FIELDS[section["kind"]])}
                    for key, (section, column) in probes.items()],
        "lines": [{"id": key, "text": entry[2]} for key, entry in excerpts.items()],
    }
    allow_prose = bool(excerpts) and not any(section["records"] for section in preview["sections"])
    if allow_prose:
        payload["extract_product_fields"] = list(FIELDS["product"])
    raw = call_llm(load_prompt("file_import_agent"), json.dumps(payload, ensure_ascii=False), temperature=0, cfg=cfg)
    result = json.loads(_strip_code_fence(raw))
    if not isinstance(result, dict):
        raise ValueError("Invalid import agent response")
    mappings = result.get("mappings")
    if isinstance(mappings, dict):
        for key, field in mappings.items():
            if key not in probes or not isinstance(field, str):
                continue
            section, column = probes[key]
            if field not in FIELDS[section["kind"]]:
                continue
            # The same precise business terms must still be confirmed manually.
            column["candidates"] = [field]
            column["method"] = "ai"
    highlights = result.get("highlights")
    if isinstance(highlights, list):
        for key in dict.fromkeys(item for item in highlights if isinstance(item, str) and item in excerpts):
            label, number, line = excerpts[key]
            preview["highlights"].append({"text": line, "source": f"{label} · 第 {number} 行"})
            if len(preview["highlights"]) >= 8:
                break
    proposals = result.get("product_fields")
    if allow_prose and isinstance(proposals, dict):
        for field, choice in proposals.items():
            if field not in FIELDS["product"] or not isinstance(choice, dict):
                continue
            key, value = choice.get("id"), choice.get("quote")
            if not isinstance(key, str) or key not in excerpts or not isinstance(value, str):
                continue
            label, number, line = excerpts[key]
            if 0 < len(value.strip()) <= 160 and value == value.strip() and value in line:
                preview["proposals"][field] = {"value": value, "line": number, "column": 1, "evidence": f"{label} · 第 {number} 行"}
    preview["ai_status"] = "assisted"
