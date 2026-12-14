"""Normalize provider usage and aggregate task costs in integer currency micros."""
import json
import logging
import os
import re
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from functools import lru_cache
from typing import Literal, get_args

LOGGER = logging.getLogger(__name__)
MAX_SAFE_INTEGER = 2**53 - 1
UsageSection = Literal["product", "insight", "listing", "compliance", "quality", "opportunity_score"]
REPORT_SECTIONS = get_args(UsageSection)


def _get(data, field):
    return data.get(field) if isinstance(data, dict) else getattr(data, field, None)


def _nonnegative_int(value):
    return value if type(value) is int and 0 <= value <= MAX_SAFE_INTEGER else None


def _currency(value):
    return value if isinstance(value, str) and re.fullmatch(r"[A-Z]{3}", value) else None


@lru_cache(maxsize=4)
def _read_prices(raw: str) -> dict:
    try:
        prices = json.loads(raw)
        if isinstance(prices, dict):
            return prices
    except ValueError:
        pass
    LOGGER.warning("LLM_TEXT_PRICING_JSON must be a JSON object")
    return {}


def call_usage(usage, provider: str, model: str) -> dict:
    """Snapshot only reported usage, monetary totals and applicable price data."""
    inputs = _nonnegative_int(_get(usage, "prompt_tokens"))
    outputs = _nonnegative_int(_get(usage, "completion_tokens"))
    result = {"input_tokens": inputs, "output_tokens": outputs}
    billing = _get(usage, "billing")
    currency = _currency(_get(billing, "currency"))
    amount = _nonnegative_int(_get(billing, "amount_micros"))
    if currency and amount is not None:
        return {**result, "currency": currency, "amount_micros": amount, "source": "provider"}

    price = _read_prices(os.getenv("LLM_TEXT_PRICING_JSON", "{}")).get(f"{provider}/{model}")
    if not isinstance(price, dict) or inputs is None or outputs is None:
        return result
    currency = _currency(price.get("currency"))
    try:
        input_rate = Decimal(str(price["input_per_million"]))
        output_rate = Decimal(str(price["output_per_million"]))
        if not currency or not all(rate.is_finite() and 0 <= rate <= MAX_SAFE_INTEGER for rate in (input_rate, output_rate)):
            return result
        micros = (inputs * input_rate + outputs * output_rate).to_integral_value(rounding=ROUND_HALF_UP)
        if not 0 <= micros <= MAX_SAFE_INTEGER:
            return result
    except (KeyError, InvalidOperation, ValueError):
        return result
    return {
        **result, "currency": currency, "amount_micros": int(micros), "source": "rate",
        "input_per_million": str(input_rate), "output_per_million": str(output_rate),
    }


def _totals(rows: list[dict]) -> dict:
    inputs = outputs = 0
    unpriced = 0
    costs: dict[str, int] = {}
    for row in rows:
        usage = row.get("usage_details")
        if not isinstance(usage, dict):
            # Old rows used 0 for both unreported and actual zero.
            usage = {"input_tokens": row.get("tokens_in") or None, "output_tokens": row.get("tokens_out") or None}
        reported_in = _nonnegative_int(usage.get("input_tokens"))
        reported_out = _nonnegative_int(usage.get("output_tokens"))
        inputs = inputs + reported_in if inputs is not None and reported_in is not None else None
        outputs = outputs + reported_out if outputs is not None and reported_out is not None else None
        currency = _currency(usage.get("currency"))
        amount = _nonnegative_int(usage.get("amount_micros"))
        if currency and amount is not None:
            costs[currency] = costs.get(currency, 0) + amount
        else:
            unpriced += 1
    return {
        "calls": len(rows), "input_tokens": inputs, "output_tokens": outputs,
        "unpriced_calls": unpriced,
        "costs": [{"currency": currency, "amount_micros": costs[currency]} for currency in sorted(costs)],
    }


def summarize_usage(rows: list[dict], demo: bool) -> dict:
    if demo:
        rows = []
    groups: dict[str | None, list[dict]] = {}
    for row in rows:
        section = row.get("section")
        groups.setdefault(section if section in REPORT_SECTIONS else None, []).append(row)
    return {
        "demo": demo,
        "totals": _totals(rows),
        "breakdown": [
            {"section": section, **_totals(groups[section])}
            for section in (*REPORT_SECTIONS, None) if section in groups
        ],
    }
