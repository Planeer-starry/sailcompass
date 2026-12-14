"""Conservative matching of explicit numeric hot/cold claims, not a certification check."""
import re
import unicodedata
from decimal import Decimal

_AMOUNT = r"(?P<amount>\d{1,4}(?:\.\d{1,3})?)"
_UNIT = r"(?P<unit>小时|钟头|分钟|hours?\b|hrs?\b|h\b|minutes?\b|mins?\b)"
_DURATION = _AMOUNT + r"[ \t-]{0,12}" + _UNIT + r"(?![\d.,]\d)"
_LABEL = r"(?P<label>保温|保热|保冷|hot\b|cold\b|warm\b|chilled\b)"
_PATTERNS = (
    re.compile(_LABEL + r"[ \t:：]{0,12}(?:时长[ \t:：]{0,12}|长达[ \t]{0,12}|可达[ \t]{0,12}|for[ \t]{1,12}(?:up to[ \t]{1,12})?|up to[ \t]{1,12})?" + _DURATION, re.I),
    re.compile(r"(?<![\w.,])" + _DURATION + r"[ \t-]{0,12}(?:of[ \t]{1,12})?" + _LABEL, re.I),
)
_NEGATIVE = re.compile(
    r"^[\s>*#\-\[【]*(?:不可宣称|不应承诺|禁止宣称|不要宣称|未经验证|未证实|尚未证实|待核实|待确认|(?:不能|不会|不)(?:保温|保热|保冷)|(?:不保证|不能保证|无法保证)\s*|"
    r"unverified\b|do not claim\b|not guaranteed\b|(?:does not|cannot) keep\b)", re.I,
)


def thermal_claims(text: str):
    """Return (kind, minutes, quoted line) only for supported explicit syntax."""
    for line in re.split(r"[\r\n;；。！？]", text):
        # Normalize fullwidth digits and common dash variants without changing the quote.
        normalized = unicodedata.normalize("NFKC", line).translate(str.maketrans("‐‑–—*_", "----  "))
        if _NEGATIVE.search(normalized):
            continue
        seen = set()
        for pattern in _PATTERNS:
            for match in pattern.finditer(normalized):
                kind = "cold" if match["label"].lower() in {"保冷", "cold", "chilled"} else "hot"
                unit = match["unit"].lower()
                minutes = Decimal(match["amount"]) * (1 if unit.startswith("min") or unit == "分钟" else 60)
                key = (kind, minutes)
                if key not in seen:
                    seen.add(key)
                    if len(line.strip()) <= 220:
                        quote = line.strip()
                    else:
                        # Map positions after per-character normalization back to exact original text.
                        positions = [
                            offset for offset, char in enumerate(line)
                            for _ in unicodedata.normalize("NFKC", char)
                        ]
                        # Standard product-claim syntax consists of CJK/ASCII characters.
                        # Only use the offsets if normalization kept the same indexing.
                        if len(positions) != len(normalized):
                            continue
                        left, right = positions[match.start()], positions[match.end() - 1] + 1
                        quote = line[max(0, left - 40):right + 40].strip()
                    yield kind, minutes, quote
