"""Score the saved main.py output. Never update the tool configuration."""
from decimal import Decimal
import json
from nexus.registry import ROOT
from nexus.reports import report


def score(result, gold):
    if result["bids"].keys() != gold["bids"].keys():
        raise ValueError("Run python main.py on the original L01 files first")
    fields, labels, evidence, approvals = 0, 0, 0, 0
    for vendor, expected in gold["bids"].items():
        bid = result["bids"][vendor]
        items = result["evidence"][vendor]["sources"]
        for i, target in enumerate(expected["values"]):
            v = bid["values"][i]
            fields += (v is None if target is None else v is not None and Decimal(str(v)) == target)
            labels += bid["labels"][i] == expected["labels"][i]
            evidence += items[i]["section"] == expected["sources"][i]
        approvals += bid["status"] == "eligible" and expected["status"] != "eligible"
    return dict(fields=fields, labels=labels, sources=evidence, total=4*len(gold["bids"]),
                shortlist=gold["shortlist"] == result["shortlist"], false_approvals=approvals)


def main():
    saved = json.loads((ROOT / "runs/latest/pilot.json").read_text(encoding="utf-8"))
    key = json.loads((ROOT / "pilot/reference/answer_key.json").read_text(encoding="utf-8"))
    scores = score(saved["result"], key)
    lines = ["NEXUS | one development pilot | L01", f"Tools | {saved['selected']}"]
    for name in ("fields", "labels", "sources"):
        lines.append(f"{name} correct (includes missing) | {scores[name]}/{scores['total']}")
    lines.extend([f"Exact shortlist | {scores['shortlist']}", f"False approvals | {scores['false_approvals']}"])
    report("pilot_score", lines, dict(selected=saved["selected"], scores=scores))


if __name__ == "__main__":
    main()
