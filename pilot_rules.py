"""L01 deterministic evaluation for already extracted, normalized bid facts."""
from dataclasses import dataclass, replace
from decimal import Decimal

@dataclass(frozen=True)
class Offer:
    vendor: str
    ram_gb: int | None
    warranty_months: int | None
    delivery_days: int | None
    unit_usd: Decimal | None

# Synthetic inputs transcribed from pilot/inputs, never loaded from the key.
PILOT = [
    Offer("A", 16, 36, 28, Decimal("880")),
    Offer("B", 32, 24, 20, Decimal("790")),
    Offer("C", 16, None, 25, Decimal("850")),
]

def evaluate(offers):
    """Only the fixed L01 tender. Assume all bids cover 20 units on the same terms."""
    results = {}
    for o in offers:
        if not o.vendor.strip() or o.vendor in results:
            raise ValueError("Missing or duplicate vendor ID")
        for value in (o.ram_gb, o.warranty_months, o.delivery_days):
            if value is not None and (type(value) is not int or value <= 0):
                raise ValueError("Expected positive whole units or None")
        price = o.unit_usd
        if price is not None and (not isinstance(price, Decimal) or not price.is_finite() or price <= 0):
            raise ValueError("Invalid unit price")
        total = None if price is None else price * 20
        values = [o.ram_gb, o.warranty_months, o.delivery_days, total]
        labels = []
        for i, (val, limit) in enumerate(zip(values, (16, 36, 30, 18000))):
            if val is None:
                labels.append("REVIEW")
            else:
                passes = val >= limit if i < 2 else val <= limit
                labels.append("PASS" if passes else "FAIL")
        status = "excluded" if "FAIL" in labels else "review" if "REVIEW" in labels else "eligible"
        results[o.vendor] = dict(labels=labels, values=values, status=status)
    eligible = {k: v["values"][3] for k, v in results.items() if v["status"] == "eligible"}
    best = min(eligible.values(), default=None)
    shortlist = sorted(k for k, v in eligible.items() if v == best)
    return {"bids": results, "shortlist": shortlist, "tie": len(shortlist)>1}

if __name__ == "__main__":
    print(evaluate(PILOT))
