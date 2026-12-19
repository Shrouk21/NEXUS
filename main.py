"""Run the current selection. Reference answers are only used by the scorer."""
import argparse
from pathlib import Path
from nexus.registry import load, ROOT, CONFIG
from nexus.pipeline import run
from nexus.reports import report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--inputs", type=Path, default=ROOT / "pilot/inputs")
    parser.add_argument("--config", type=Path, default=CONFIG)
    args = parser.parse_args()
    ids, tools = load(args.config)
    result = run(tools, args.inputs)
    lines = ["NEXUS | L01 | fictional laptop purchase | human review required",
             "Tools | " + ", ".join(f"{k}={v}" for k, v in ids.items()),
             "Fixed assumptions | 20 identical laptops, USD, tax and delivery included"]
    for vendor, bid in result["bids"].items():
        evidence = result["evidence"][vendor]
        lines.append(f"\nVendor {vendor} | {bid['status']} | {evidence['file']}")
        for i, item in enumerate(evidence["sources"]):
            value = bid["values"][i]
            lines.append(f"  R{i+1} {item['field']:<18} {str(value) if value is not None else '?':>9}"
                         f"  {bid['labels'][i]:<6}  {item['reason']}")
            if item["quote"]:
                lines.append("    " + " ".join(item["quote"].split()))
    shortlist = ", ".join(result["shortlist"]) or "none"
    action = "Refer to buyer" if result["tie"] or not result["shortlist"] else "Verify before approval"
    lines.append(f"\nShortlist | {shortlist} | {action}. No award or message sent.")
    report("pilot", lines, dict(selected=ids, result=result))


if __name__ == "__main__":
    main()
