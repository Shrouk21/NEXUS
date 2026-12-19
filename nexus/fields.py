"""Small English L01 parsers. Emit all matches so disagreement stays visible."""
import re
from decimal import Decimal

FIELDS = ("ram_gb", "warranty_months", "delivery_days", "total_usd")
QUERIES = ("RAM GB memory", "warranty coverage months years",
           "delivery arrive days", "unit total price USD lot")
NUMBER = r"(?<![\w.,+-])([0-9]+)\b"
MONEY = r"\$\s*(\d{1,3}(?:,\d{3})+|\d+)(?:\.(\d{1,2}))?(?!\d|[.,]\d)"


def parse(text, extended):
    text = " ".join(text.lower().split())
    out = {k: set() for k in FIELDS}
    for v in re.findall(NUMBER + r"\s*gb\s+(?:of\s+)?(?:ram|memory)\b", text):
        out[FIELDS[0]].add(int(v))
    for v in re.findall(NUMBER + r"[- ]+months?\s+(?:of\s+)?warranty", text):
        out[FIELDS[1]].add(int(v))
    for v in re.findall(r"delivery\s+(?:within\s+)?" + NUMBER + r"\s+days?\b", text):
        out[FIELDS[2]].add(int(v))
    if extended:
        for sentence in re.split(r"[.!?]\s+|[;]", text):
            if "warranty" in sentence:
                for v in re.findall(NUMBER + r"[- ]+months?\b", sentence):
                    out[FIELDS[1]].add(int(v))
                for v in re.findall(r"\b(one|two|three|four|five|\d+)[- ]+years?\b", sentence):
                    words = "zero one two three four five".split()
                    out[FIELDS[1]].add(12 * (int(v) if v.isdigit() else words.index(v)))
            if re.search(r"\b(?:deliver\w*|arriv\w*|lead time)\b", sentence):
                for v in re.findall(NUMBER + r"\s+(?:calendar\s+)?days?\b", sentence):
                    out[FIELDS[2]].add(int(v))
    for match in re.finditer(MONEY, text):
        value = Decimal(match[1].replace(",", "") + "." + (match[2] or "00"))
        suffix = text[match.end():]
        prefix = text[:match.start()]
        if re.match(r"\s*(?:per unit|each|per laptop|/unit)\b", suffix):
            out[FIELDS[3]].add(value * 20)
        elif extended and re.search(r"\b(?:total|lot price)\b[^$!.?]{0,65}$", prefix):
            out[FIELDS[3]].add(value)
    return out


def simple(text):
    return parse(text, False)


def units(text):
    return parse(text, True)
