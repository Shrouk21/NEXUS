"""Read fictional L01 offers, retrieve evidence and apply fixed purchasing rules."""
from hashlib import sha256
from .fields import FIELDS, QUERIES
from .readers import make_pdf
from .registry import ROOT
from pilot_rules import Offer, evaluate

TENDER_HASH = "95c8a7fa237cb64c4b2fc51f58a3e0d1b2f6763fff754d3a193a17989dfc2e3b"


def extract(pages, tools):
    passages = tools["chunking"](pages)
    parsed = [tools["fields"](c.text) for c in passages]
    rank = tools["retrieval"]([c.text for c in passages]) if passages else lambda _: []
    values, evidence = [], []
    for field, query in zip(FIELDS, QUERIES, strict=True):
        # Retrieve two candidates. Check every passage for contradicting values.
        candidates = rank(query)[:2]
        matches = [i for i in candidates if parsed[i][field]]
        seen = {v for row in parsed for v in row[field]}
        source = None
        value = None
        if len(seen) > 1:
            reason = "conflicting terms"
        elif not seen:
            reason = "no recognized evidence"
        elif not matches:
            reason = "no evidence in top two"
        elif next(iter(seen)) <= 0:
            reason = "invalid value"
        else:
            value = next(iter(seen))
            chunk = passages[matches[0]]
            source = chunk.section
            reason = f"page {chunk.page}, section {source}"
        values.append(value)
        evidence.append(dict(field=field, section=source, reason=reason,
                             quote=passages[matches[0]].text if value is not None else None,
                             retrieved=[passages[i].section for i in candidates]))
    return values, evidence


def run(tools, folder=ROOT / "pilot/inputs"):
    tender = (folder / "tender.txt").read_text(encoding="utf-8")
    if sha256(tender.encode()).hexdigest() != TENDER_HASH:
        raise ValueError("This pilot supports the original L01 tender only.")
    offers, evidence = [], {}
    paths = sorted(p for p in folder.glob("vendor_*") if p.suffix.lower() in {".txt", ".pdf"})
    if not paths:
        raise ValueError("No vendor files found")
    for path in paths:
        vendor = path.stem.removeprefix("vendor_").upper()
        data = make_pdf(path.read_text(encoding="utf-8")) if path.suffix.lower() == ".txt" else path.read_bytes()
        values, sources = extract(tools["pdf"](data), tools)
        ram, months, days, total = values
        offers.append(Offer(vendor, ram, months, days, total / 20 if total is not None else None))
        evidence[vendor] = dict(file=path.name, sources=sources)
    result = evaluate(offers)
    result["evidence"] = evidence
    return result
