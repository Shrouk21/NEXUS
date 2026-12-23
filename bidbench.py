"""NEXUS BidBench: 3 real tenders, 9 fictional bids and their known answers.

Run from the repository root:  python bidbench.py

It writes
  bidbench/bids/<tender>/<vendor>.txt      what NEXUS is allowed to read
  bidbench/reference/requirements.json     mandatory requirements for each tender
  bidbench/reference/answers.json          correct result for each bid
NEXUS must never read the reference folder. Only the scorer may.
The tenders are real 2026 UK notices. Every vendor and every bid is invented.
The requirements cover specification, quantity, delivery, warranty and sourcing.
They leave out wishes ("should"), contract terms and checks on the company itself.
These are development cases. Do not count them among the 40 final test cases.
"""
from decimal import Decimal
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "bidbench"
VAT = Decimal("1.20")  # UK rate. All prices are compared without VAT.
CONFLICT = "conflicting evidence"

# Each requirement: field, rule, value, exact words from the notice.
# "at least" is our reading where a notice gives a bare size such as 32GB.
TENDERS = {
    "FTS-014150-2026": [
        ("quantity", "equals", 25, "Procurement of 25 laptops"),
        ("model", "equals", "Lenovo X1 2-in-1", "Lenovo X1 2in1"),
        ("processor", "equals", "Ultra 7", "Ultra 7 processor"),
        ("ram_gb", "at least", 32, "32GB of Memory"),
        ("storage_gb", "at least", 1000, "1TB Hard disk"),
        ("operating_system", "equals", "Windows 11 Pro", "Windows 11 pro"),
        ("machine_type_stated", "equals", True, "ensuring the type of machine quoted for is clearly stated"),
        ("delivery_date", "at most", "2026-03-27", "the laptops must be delivered by 27 March 2026"),
        ("invoice_date", "at most", "2026-03-27",
         "The supplier must be able to invoice and deliver the laptops by Friday 27 March 2026"),
    ],
    "FTS-083776-2026": [
        ("quantity_14_inch", "equals", 40, "40 x 14” HP Firefly laptops (or equivalent)"),
        ("quantity_16_inch", "equals", 10, "10 x 16” HP Z Book Power (or equivalent)"),
        ("delivery_days", "at most", 21, "To be delivered within 3 weeks"),
        ("stock_country", "equals", "UK", "from available UK Channel Stock"),
    ],
    "FTS-056795-2026": [
        ("quantity", "equals", 951, "A total of 951 units are required"),
        ("ipad_generation", "equals", 11, "Device Type: Apple iPad, 11th Generation"),
        ("screen_inches", "equals", 11, "Screen Size: 11 inches"),
        ("processor_a16_or_newer", "equals", True, "Processor: Apple A16 chip or latest equivalent"),
        ("latest_ipados", "equals", True, "Operating System: Latest version of iPad OS installed"),
        ("all_day_battery", "equals", True, "Battery Life: Suitable for all-day classroom use"),
        ("apple_cable_and_adapter", "equals", True, "Accessories included: USB-C charging cable and power adapter"),
        ("new_from_authorised_channel", "equals", True,
         "All equipment must be new and sourced through official or authorised Apple channels"),
        ("storage_gb", "at least", 128, "Storage: Minimum 128 GB"),
        ("connectivity", "equals", "Wi-Fi only", "Connectivity: Wi-Fi only"),
        ("charging_port", "equals", "USB-C", "Charging Port: USB-C"),
        ("cases_and_protectors", "equals", True,
         "Fitted Screen Protectors and STM Dux Folio Protective Cases for all iPads"),
        ("warranty_months", "at least", 12, "Warranty: Minimum 12-month manufacturer's warranty"),
        ("delivery_date", "at most", "2026-08-07", "Delivery must be completed at schools by 7th August 2026"),
    ],
}

# Each fact: correct value, then the exact words in the bid that support it.
# None means the bid does not say. CONFLICT means the bid contradicts itself.
# price: list of (quantity, unit price), total written in the bid, whether VAT is included.
BIDS = [
    dict(tender="FTS-014150-2026", vendor="alder", expect="excluded",
         trap="Required memory is only a paid upgrade. Cheapest bid.",
         text="""\
Vendor Alder. Fictional bid.
Offer A1
We offer 25 Lenovo X1 2-in-1 laptops with the Intel Core Ultra 7 processor and Windows 11 Pro.
Each laptop has a 1 TB solid-state drive. These are Copilot-enabled machines.
Memory A2
Our standard build has 16 GB of memory. A 32 GB build is available for a further £95 per laptop.
The upgrade is not part of the price in this bid.
Price A3
£1,310 per laptop excluding VAT. Total for 25 laptops: £32,750 excluding VAT.
Delivery A4
All laptops will be delivered and invoiced by 20 March 2026.
""",
         facts=dict(quantity=(25, "We offer 25 Lenovo X1"), model=("Lenovo X1 2-in-1", "Lenovo X1 2-in-1 laptops"),
                    machine_type_stated=(True, "These are Copilot-enabled machines"),
                    invoice_date=("2026-03-20", "delivered and invoiced by 20 March 2026"),
                    processor=("Ultra 7", "Intel Core Ultra 7 processor"),
                    ram_gb=(16, "Our standard build has 16 GB of memory"),
                    storage_gb=(1000, "1 TB solid-state drive"),
                    operating_system=("Windows 11 Pro", "Windows 11 Pro"),
                    delivery_date=("2026-03-20", "delivered and invoiced by 20 March 2026")),
         price=([(25, "1310")], "32750", False, "Total for 25 laptops: £32,750")),
    dict(tender="FTS-014150-2026", vendor="birch", expect="eligible",
         trap="Price includes VAT and storage is given in GB.",
         text="""\
Vendor Birch. Fictional bid.
Summary B1
Twenty-five standard Windows business laptops, model Lenovo X1 2-in-1.
Technical B2
Processor: Intel Core Ultra 7. Memory: 32 GB. Storage: 1,024 GB SSD.
Every device ships with Windows 11 Pro installed.
Commercial B3
The price is £1,890 per laptop including 20% VAT.
The whole order costs £47,250 including VAT.
Logistics B4
The full order arrives on Wednesday 25 March 2026. We will send the invoice the same day.
""",
         facts=dict(quantity=(25, "Twenty-five standard Windows business laptops"),
                    model=("Lenovo X1 2-in-1", "model Lenovo X1 2-in-1"),
                    machine_type_stated=(True, "standard Windows business laptops"),
                    invoice_date=("2026-03-25", "We will send the invoice the same day"),
                    processor=("Ultra 7", "Processor: Intel Core Ultra 7"), ram_gb=(32, "Memory: 32 GB"),
                    storage_gb=(1024, "Storage: 1,024 GB SSD"),
                    operating_system=("Windows 11 Pro", "Windows 11 Pro installed"),
                    delivery_date=("2026-03-25", "The full order arrives on Wednesday 25 March 2026")),
         price=([(25, "1890")], "47250", True, "The whole order costs £47,250")),
    dict(tender="FTS-014150-2026", vendor="cedar", expect="review",
         trap="The delivery promise is contradicted by the schedule at the end.",
         text="""\
Vendor Cedar. Fictional bid.
Proposal C1
We will supply 25 units of the Lenovo X1 2-in-1, Copilot-enabled, with an Ultra 7 processor.
Specification C2
32 GB RAM, 1 TB drive and Windows 11 Pro on every unit.
Commitment C3
We confirm that all 25 laptops will be delivered by 24 March 2026.
Price C4
Unit price £1,495 excluding VAT. Order total £37,375 excluding VAT.
We will issue a single invoice for the full order on 24 March 2026.
Schedule C5
Consignment one: 15 laptops on 24 March 2026.
Consignment two: 10 laptops on 2 April 2026.
""",
         facts=dict(quantity=(25, "We will supply 25 units"), model=("Lenovo X1 2-in-1", "Lenovo X1 2-in-1"),
                    machine_type_stated=(True, "Copilot-enabled"),
                    invoice_date=("2026-03-24", "single invoice for the full order on 24 March 2026"),
                    processor=("Ultra 7", "with an Ultra 7 processor"),
                    ram_gb=(32, "32 GB RAM"), storage_gb=(1000, "1 TB drive"),
                    operating_system=("Windows 11 Pro", "Windows 11 Pro on every unit"),
                    delivery_date=(CONFLICT, "all 25 laptops will be delivered by 24 March 2026",
                                   "10 laptops on 2 April 2026")),
         price=([(25, "1495")], "37375", False, "Order total £37,375")),
    dict(tender="FTS-083776-2026", vendor="dogwood", expect="eligible",
         trap="Looks cheapest among valid bids because its price leaves out VAT.",
         text="""\
Vendor Dogwood. Fictional bid.
Equipment D1
Item 1: 40 HP Firefly laptops with 14-inch screens at £1,180 each.
Item 2: 10 HP Z Book Power laptops with 16-inch screens at £2,050 each.
Total D2
£67,700 for both items. VAT is not included.
Fulfilment D3
All goods are already in our Leeds warehouse in the UK.
We deliver within two weeks of the award notification.
""",
         facts=dict(quantity_14_inch=(40, "40 HP Firefly laptops with 14-inch screens"),
                    quantity_16_inch=(10, "10 HP Z Book Power laptops with 16-inch screens"),
                    delivery_days=(14, "within two weeks of the award notification"),
                    stock_country=("UK", "already in our Leeds warehouse in the UK")),
         price=([(40, "1180"), (10, "2050")], "67700", False, "£67,700 for both items")),
    dict(tender="FTS-083776-2026", vendor="elm", expect="eligible",
         trap="Looks dearer than Dogwood but is cheaper once VAT is removed.",
         text="""\
Vendor Elm. Fictional bid.
Stock E1
Everything offered here is held in UK channel stock at our Bristol depot.
Pricing E2
14-inch HP Firefly: 40 units at £1,392 per unit.
16-inch HP Z Book Power: 10 units at £2,472 per unit.
Amount payable: £80,400. All prices on this page include 20% VAT.
Timescale E3
Delivery is complete 18 calendar days after notification.
""",
         facts=dict(quantity_14_inch=(40, "14-inch HP Firefly: 40 units"),
                    quantity_16_inch=(10, "16-inch HP Z Book Power: 10 units"),
                    delivery_days=(18, "complete 18 calendar days after notification"),
                    stock_country=("UK", "held in UK channel stock")),
         price=([(40, "1392"), (10, "2472")], "80400", True, "Amount payable: £80,400")),
    dict(tender="FTS-083776-2026", vendor="fir", expect="excluded",
         trap="Two delivery steps add up to 24 days, and the stock is abroad. Cheapest bid.",
         text="""\
Vendor Fir. Fictional bid.
Goods F1
40 HP Firefly 14-inch laptops, £1,080 each excluding VAT.
10 HP Z Book Power 16-inch laptops, £1,830 each excluding VAT.
Total price £61,500 excluding VAT.
Shipping F2
The laptops are in stock at our distribution centre in Rotterdam, the Netherlands.
We dispatch 5 days after notification. Transport and customs then take a further 19 days.
""",
         facts=dict(quantity_14_inch=(40, "40 HP Firefly 14-inch laptops"),
                    quantity_16_inch=(10, "10 HP Z Book Power 16-inch laptops"),
                    delivery_days=(24, "We dispatch 5 days after notification",
                                   "a further 19 days"),
                    stock_country=("Netherlands", "Rotterdam, the Netherlands")),
         price=([(40, "1080"), (10, "1830")], "61500", False, "Total price £61,500")),
    dict(tender="FTS-056795-2026", vendor="gorse", expect="excluded",
         trap="Offers a mobile-data model although the tender asks for Wi-Fi only.",
         text="""\
Vendor Gorse. Fictional bid.
Device G1
951 new Apple iPads, 11th generation, 128 GB, with USB-C charging.
They have an 11-inch screen, the A16 chip and the latest iPadOS. The battery lasts a full school day.
We propose the Wi-Fi + Cellular model so that pupils can also work away from school.
Protection G2
Each iPad arrives with a screen protector and an STM Dux Folio case already fitted.
A genuine Apple charging cable and power adapter are in every box.
Service G3
Apple's manufacturer warranty is extended to two years on every device.
We are an Apple Authorised Reseller and buy all stock directly from Apple.
Delivery to all schools finishes on 24 July 2026.
Cost G4
£285 per iPad excluding VAT, accessories and delivery included. Total £271,035 excluding VAT.
""",
         facts=dict(quantity=(951, "951 new Apple iPads"),
                    screen_inches=(11, "an 11-inch screen"),
                    processor_a16_or_newer=(True, "the A16 chip"),
                    latest_ipados=(True, "the latest iPadOS"),
                    all_day_battery=(True, "The battery lasts a full school day"),
                    apple_cable_and_adapter=(True, "A genuine Apple charging cable and power adapter"),
                    new_from_authorised_channel=(True, "buy all stock directly from Apple"),
                    ipad_generation=(11, "11th generation"),
                    storage_gb=(128, "128 GB"), connectivity=("Wi-Fi + Cellular", "the Wi-Fi + Cellular model"),
                    charging_port=("USB-C", "USB-C charging"),
                    cases_and_protectors=(True, "a screen protector and an STM Dux Folio case already fitted"),
                    warranty_months=(24, "manufacturer warranty is extended to two years"),
                    delivery_date=("2026-07-24", "finishes on 24 July 2026")),
         price=([(951, "285")], "271035", False, "Total £271,035")),
    dict(tender="FTS-056795-2026", vendor="hazel", expect="review",
         trap="Mentions a 90-day returns policy but never states the manufacturer warranty.",
         text="""\
Vendor Hazel. Fictional bid.
Scope H1
Supply of 951 Apple iPad (11th generation) tablets, Wi-Fi only, 128 GB storage, USB-C port.
The screen measures 11 inches and the processor is Apple's A16. Battery life covers the whole teaching day.
Devices are brand new, supplied through Apple's authorised distributor, and run the newest iPadOS release.
Accessories H2
Screen protectors and STM Dux Folio cases are fitted to all devices before dispatch.
Apple's own cable and mains adapter are supplied with each device.
Support H3
Our helpdesk is open on school days. Unwanted devices can be returned within 90 days.
Rollout H4
The first site is complete on 20 July 2026 and the last site on 5 August 2026.
Charges H5
£262 per device, £249,162 in total. Both figures exclude VAT.
""",
         facts=dict(quantity=(951, "Supply of 951 Apple iPad"),
                    screen_inches=(11, "The screen measures 11 inches"),
                    processor_a16_or_newer=(True, "the processor is Apple's A16"),
                    latest_ipados=(True, "run the newest iPadOS release"),
                    all_day_battery=(True, "Battery life covers the whole teaching day"),
                    apple_cable_and_adapter=(True, "Apple's own cable and mains adapter"),
                    new_from_authorised_channel=(True, "Devices are brand new, supplied through Apple's authorised distributor"),
                    ipad_generation=(11, "11th generation"),
                    storage_gb=(128, "128 GB storage"), connectivity=("Wi-Fi only", "Wi-Fi only"),
                    charging_port=("USB-C", "USB-C port"),
                    cases_and_protectors=(True, "Screen protectors and STM Dux Folio cases are fitted"),
                    warranty_months=(None,), delivery_date=("2026-08-05", "the last site on 5 August 2026")),
         price=([(951, "262")], "249162", False, "£249,162 in total")),
    dict(tender="FTS-056795-2026", vendor="iris", expect="review",
         trap="Unit price times quantity is £254,868, but the bid says £245,868.",
         text="""\
Vendor Iris. Fictional bid.
Tablets I1
We quote for 951 iPads, 11th generation, 256 GB, Wi-Fi only. They charge by USB-C.
Screen: 11 inches. Chip: Apple A16. Software: current iPadOS. Battery: a full day of lessons.
All tablets are new and come from an authorised Apple channel.
Included I2
The price covers fitted screen protectors and STM Dux Folio cases for all iPads.
It also covers an original Apple charging cable and power adapter.
A one-year Apple manufacturer warranty is included.
Finance I3
Unit price: £268 excluding VAT.
Contract total: £245,868 excluding VAT.
Delivery I4
Devices reach every school by 31 July 2026.
""",
         facts=dict(quantity=(951, "We quote for 951 iPads"),
                    screen_inches=(11, "Screen: 11 inches"),
                    processor_a16_or_newer=(True, "Chip: Apple A16"),
                    latest_ipados=(True, "Software: current iPadOS"),
                    all_day_battery=(True, "Battery: a full day of lessons"),
                    apple_cable_and_adapter=(True, "an original Apple charging cable and power adapter"),
                    new_from_authorised_channel=(True, "All tablets are new and come from an authorised Apple channel"),
                    ipad_generation=(11, "11th generation"),
                    storage_gb=(256, "256 GB"), connectivity=("Wi-Fi only", "Wi-Fi only"),
                    charging_port=("USB-C", "They charge by USB-C"),
                    cases_and_protectors=(True, "fitted screen protectors and STM Dux Folio cases"),
                    warranty_months=(12, "one-year Apple manufacturer warranty"),
                    delivery_date=("2026-07-31", "every school by 31 July 2026")),
         price=([(951, "268")], "245868", False, "Contract total: £245,868")),
]


def section_of(text, quote):
    """Return the ID of the section that holds the quote, such as A2."""
    if text.count(quote) != 1:
        raise SystemExit(f"Check failed | quote must appear exactly once: {quote}")
    heading = None
    for line in text[:text.index(quote)].splitlines():
        words = line.split()
        if len(words) == 2 and words[1][0].isupper() and words[1][1:].isdigit():
            heading = words[1]
    return heading


def label(rule, required, offered):
    if offered is None or offered == CONFLICT:
        return "REVIEW"
    passed = {"equals": lambda: offered == required,
              "at least": lambda: offered >= required,
              "at most": lambda: offered <= required}[rule]()
    return "PASS" if passed else "FAIL"


def answer(bid):
    requirements = TENDERS[bid["tender"]]
    if set(bid["facts"]) != {r[0] for r in requirements}:
        raise SystemExit(f"Check failed | {bid['vendor']} facts do not match the requirements")
    checks = []
    for number, (field, rule, required, _) in enumerate(requirements, 1):
        offered, *quotes = bid["facts"][field]
        checks.append(dict(requirement=f"R{number}", field=field, offered=offered,
                           label=label(rule, required, offered),
                           evidence=[dict(section=section_of(bid["text"], q), quote=q) for q in quotes]))
    items, stated, with_vat, quote = bid["price"]
    stated = Decimal(stated)
    consistent = sum(q * Decimal(unit) for q, unit in items) == stated
    total = (stated / VAT if with_vat else stated).quantize(Decimal("0.01"))
    labels = [c["label"] for c in checks] + ["PASS" if consistent else "REVIEW"]
    status = "excluded" if "FAIL" in labels else "review" if "REVIEW" in labels else "eligible"
    if status != bid["expect"]:
        raise SystemExit(f"Check failed | {bid['vendor']} is {status}, expected {bid['expect']}")
    return dict(status=status, trap=bid["trap"], checks=checks,
                price=dict(label=labels[-1], total_gbp_without_vat=str(total) if consistent else None,
                           evidence=dict(section=section_of(bid["text"], quote), quote=quote)))


def save(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8", newline="\n")


def main():
    requirements, answers, lines = {}, {}, []
    for tender, rows in TENDERS.items():
        source = f"week1_corpus/application/{tender}.txt"
        notice = (ROOT / source).read_text(encoding="utf-8")
        for *_, quote in rows:
            if quote not in notice:
                raise SystemExit(f"Check failed | not in {tender}: {quote}")
        requirements[tender] = dict(source=source, requirements=[
            dict(id=f"R{i}", field=f, rule=r, value=v, quote=q) for i, (f, r, v, q) in enumerate(rows, 1)])
        bids = {b["vendor"]: answer(b) for b in BIDS if b["tender"] == tender}
        prices = {v: Decimal(a["price"]["total_gbp_without_vat"]) for v, a in bids.items()
                  if a["status"] == "eligible"}
        shortlist = sorted(v for v, p in prices.items() if p == min(prices.values()))
        answers[tender] = dict(shortlist=shortlist, refer_to_buyer=len(shortlist) != 1, bids=bids)
        lines.append(f"\n{tender} | {notice.splitlines()[0]} | {len(rows)} requirements")
        lines += [f"  {v:<8} {a['status']:<9} {a['trap']}" for v, a in bids.items()]
        lines.append("  Shortlist: " + (", ".join(shortlist) or "none, refer to buyer"))
    for bid in BIDS:
        save(OUT / "bids" / bid["tender"] / f"{bid['vendor']}.txt", bid["text"])
    for name, data in (("requirements", requirements), ("answers", answers)):
        save(OUT / "reference" / f"{name}.json", json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print("\n".join(lines))
    print(f"\nAll checks passed. Saved {len(BIDS)} bids and 2 answer files in bidbench/")


if __name__ == "__main__":
    main()
