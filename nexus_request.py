"""NEXUS from a plain request to a result: intake agent, readers, verifier, Python rules.

    python nexus_request.py "Compare all bids for the Lenovo laptops tender"

Answers from the model are remembered in the folder named by NEXUS_CACHE (default: local/cache).
Running the same thing again costs no requests, so a long run can stop and continue later.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path
from typing import Literal

import ai_review as ai
from nexus import guard

ROOT = Path(__file__).resolve().parent
CACHE = Path(os.getenv("NEXUS_CACHE") or ROOT / "local/cache")
NEW_CALLS = [0]
original_send = ai.send


class Intake(ai.Strict):
    action: Literal["review", "clarify", "escalate", "refuse"]
    tender: str | None
    bids: list[str]
    reason: str


def remembered(question, call, model=None):
    """Return the saved answer to exactly this question, or make the call and save it."""
    key = json.dumps([model or ai.MODEL, *question], ensure_ascii=False)
    path = CACHE / (hashlib.sha256(key.encode()).hexdigest() + ".json")
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    result = call()
    NEW_CALLS[0] += 1
    if result.get("model", model or ai.MODEL) != (model or ai.MODEL):
        return result     # a stand-in model answered, so do not keep this as the main model's answer
    CACHE.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(result), encoding="utf-8")
    temporary.replace(path)
    return result


def remembered_send(messages, model_class, route="main"):
    return remembered([messages, model_class.model_json_schema()], lambda: original_send(messages, model_class, route),
                      ai.models.name_of(route))


ai.send = remembered_send


def load_library(folder):
    """Tenders and bids the system holds. Never reads a reference folder."""
    library = {}
    for path in sorted(p for p in (folder / "bids").glob("*") if p.is_dir()):
        text = (ROOT / f"week1_corpus/application/{path.name}.txt").read_text(encoding="utf-8")
        library[path.name] = dict(title=text.splitlines()[0], text=text, bids={
            p.stem: p.read_text(encoding="utf-8") for p in sorted(path.glob("*.txt"))})
    return library


def intake(request, library):
    catalogue = [dict(tender=t, title=x["title"], bids=list(x["bids"])) for t, x in library.items()]

    def check(answer):
        if answer.action != "review":
            return []
        if answer.tender not in library:
            return ["tender must be an id from the catalogue"]
        unknown = set(answer.bids) - set(library[answer.tender]["bids"])
        if unknown or not answer.bids:
            return ["bids must be names listed under that tender"]
        return []

    answer, problems = ai.ask("intake", "prompt_request.md",
                              f"<catalogue>\n{json.dumps(catalogue, ensure_ascii=False)}\n</catalogue>\n"
                              + guard.fenced("request", request), Intake, check)
    if answer is None or problems:
        return Intake(action="clarify", tender=None, bids=[], reason="The request could not be understood.")
    return answer


def handle(request, library):
    """Returns (intake decision, review result or None)."""
    decision = intake(request, library)
    if decision.action != "review":
        return decision, None
    tender = library[decision.tender]
    bids = {name: tender["bids"][name] for name in sorted(set(decision.bids))}
    return decision, ai.review(decision.tender, tender["text"], bids)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("request")
    parser.add_argument("--library", type=Path, default=ROOT / "bidbench")
    args = parser.parse_args()
    library = load_library(args.library)
    if not library:
        raise SystemExit("No bids found. Run python bidbench.py first.")
    decision, result = handle(args.request, library)
    print(f"\nDecision: {decision.action}. {decision.reason}")
    if result:
        for vendor, bid in result["bids"].items():
            total = bid["total_gbp_without_vat"]
            print(f"  {vendor}: {bid['status']}" + (f", £{total:,.2f} without VAT" if total else ", no usable price"))
            for c in bid["checks"]:
                if c["label"] != "PASS":
                    print(f"    {c['label']} {c['name']}: {c['reason']}")
        print("Shortlist: " + (", ".join(result["shortlist"]) or "none"))
    print("Draft for a human buyer. NEXUS never awards, sends or signs anything.")


if __name__ == "__main__":
    main()
