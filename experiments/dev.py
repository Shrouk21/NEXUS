"""Fictional development cases only. Keep gold labels out of main.py."""
from nexus.readers import make_pdf
from nexus.fields import FIELDS

DOCS = [
    "Vendor D\nPricing D1\nTotal price $12,500.00\nTax included.",
    "Service E1\nWarranty coverage\n36 months from purchase.\fLogistics E2\nDelivery within 20 days.",
    "Specs F1\n32 GB RAM\n512 GB SSD\nPrice F2\n$810.50 per unit",
    "Terms G1\nOne-year warranty.\nSupport available.\nArrival G2\n15 calendar days after purchase.",
]
SPANS = [
    ("D1", "Total price $12,500.00 Tax included."),
    ("E1", "Warranty coverage 36 months from purchase."),
    ("F1", "32 GB RAM 512 GB SSD"),
    ("G1", "One-year warranty. Support available."),
    ("D1", "Total price $12,500.00"),
    ("E2", "Delivery within 20 days."),
    ("F2", "$810.50 per unit"),
    ("G2", "15 calendar days after purchase."),
]
# Each source occupies one position. Keep the ranking pool fixed across methods.
PASSAGES = [
    "Thirty days of phone support are included in the price.",
    "The memory card reader is optional. No price for upgrades is given.",
    "Delivery costs are included in each unit price.",
    "The warranty extension is optional and requires a separate quote.",
    "Battery warranty coverage lasts 12 months.",
    "Laptop warranty coverage lasts 36 months from purchase.",
    "Installed memory is 32 GB RAM per laptop.",
    "All laptops arrive within 15 calendar days. Delivery starts after ordering.",
    "Total price for the lot is USD 16,200.",
    "The unit price is USD 810 per laptop.",
    "A replacement charger ships within 7 days.",
    "The quote remains valid for 45 calendar days.",
]
QUERIES = [
    ("How long is laptop warranty coverage in months?", 5),
    ("Battery warranty in months", 4),
    ("What is the total price for the lot?", 8),
    ("Unit price per laptop USD", 9),
    ("How many GB of RAM are installed?", 6),
    ("How many calendar days until the laptops arrive?", 7),
    ("When does a replacement charger ship?", 10),
    ("Is delivery included in unit price?", 2),
    ("Phone support period", 0),
    ("Is a warranty extension optional?", 3),
    ("How long does the quote remain valid?", 11),
    ("Is a memory card reader optional?", 1),
    ("What is the price of all laptops combined?", 8),
    ("What is the warranty period for the computer itself?", 5),
    ("Price of a single computer in USD", 9),
    ("How many days after ordering is delivery expected?", 7),
    ("How much memory is supplied with the laptop?", 6),
    ("How long can the buyer accept this price quote?", 11),
    ("Does the price cover delivery?", 2),
    ("For how many days do I get support?", 0),
]
FACTS = [
    ("32 GB RAM. 48 months warranty. Delivery within 7 days. $700 per unit.", (32,48,7,14000)),
    ("8 GB memory. Two-year warranty. Delivery in 45 calendar days. Total $14,020.", (8,24,45,14020)),
    ("64 GB RAM. Warranty covers 18 months. Items arrive in 5 days. $810.50 each.", (64,18,5,16210)),
    ("Total price is $9,000. Warranty pending.", (None,None,None,9000)),
    ("Warranty 24 months. Warranty 48 months. 32 GB RAM.", (32,None,None,None)),
    ("Support for 90 days. Accessories cost $10. 512 GB SSD.", (None,None,None,None)),
    ("One-year warranty. Lead time 11 days. $900 per laptop.", (None,12,11,18000)),
    ("Delivery within 5 days. Delivery within 9 days. 8 GB RAM. 16 GB RAM.", (None,None,None,None)),
]


def normalize(s):
    return " ".join(s.split())


def pdf(tool):
    for i, text in enumerate(DOCS, 1):
        pages = tool(make_pdf(text))
        yield f"PDF {i}", int(list(map(normalize, pages)) == list(map(normalize, text.split("\f"))))


def chunking(tool):
    for doc, (section, span) in zip(DOCS * 2, SPANS, strict=True):
        chunks = tool(doc.split("\f"))
        yield section, int(any(c.section == section and span in normalize(c.text) for c in chunks))


def retrieval(tool):
    rank = tool(PASSAGES)
    for q, target in QUERIES:
        yield q, 1 / (1 + rank(q).index(target))


def fields(tool):
    for i, (text, gold) in enumerate(FACTS, 1):
        pred = tool(text)
        for key, target in zip(FIELDS, gold, strict=True):
            values = pred[key]
            value = next(iter(values)) if len(values) == 1 else None
            yield f"example {i} {key}", int(value == target)


METRICS = {
    "pdf": (pdf, "Exact text and page order after whitespace normalization"),
    "chunking": (chunking, "Evidence span intact in one correctly labeled section"),
    "retrieval": (retrieval, "Mean reciprocal rank of the target passage"),
    "fields": (fields, "Exact field accuracy including unknowns and conflicts"),
}
