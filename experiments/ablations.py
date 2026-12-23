"""What does each part of NEXUS add? Remove one part at a time and compare.

    python -m experiments.ablations --run            BidBench with and without the verifier
    python -m experiments.ablations --run --router   also with the fine-tuned model reading first
    python -m experiments.ablations                  one table from everything that was run

The variants share their first answers, so together they need far fewer requests than
two separate runs. A run that hits the free-tier limit continues later.
"""
import argparse
import json

import bidbench
import nexus_request   # remembers model answers
from nexus.registry import ROOT
from nexus.reports import dump, report

ai = nexus_request.ai
SAVED = ROOT / "results/ablations.json"
VARIANTS = {"full system": dict(verifier=True, router=False), "no verifier": dict(verifier=False, router=False),
            "with router": dict(verifier=True, router=True)}


def load(path):
    path = ROOT / path
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else None


def run(names):
    bidbench.main()
    library, saved = nexus_request.load_library(ROOT / "bidbench"), load("results/ablations.json") or {}
    for name in names:
        ai.OPTIONS.update(VARIANTS[name])
        ai.CALLS.clear()
        ai.TRACE.clear()
        try:
            results = {t: ai.review(t, x["text"], x["bids"]) for t, x in library.items()}
        except ai.Unavailable as reason:
            print(f"PAUSED during '{name}': {reason} Run the same command later to continue.")
            break
        # Remembered answers count too: this is what the variant would cost by itself.
        saved[name] = dict(prompts=ai.OPTIONS["prompts"], model=ai.MODEL, scores=ai.score(results), calls=len(ai.CALLS),
                           tokens=sum(c["tokens_in"] + c["tokens_out"] for c in ai.CALLS), usd=sum(c["usd"] for c in ai.CALLS),
                           seconds=sum(c["seconds"] for c in ai.CALLS), trace=list(ai.TRACE), results=results)
        dump(SAVED, saved)
    print(f"New Groq requests used now: {nexus_request.NEW_CALLS[0]}")


def table():
    lines = ["NEXUS | ABLATIONS"]
    saved = load("results/ablations.json")
    if saved:
        lines += ["", "1. Verifier and router | BidBench, development data: 27 requirements, 9 bids, 3 tenders",
                  f"   {'Variant':<14}{'Requirements':>13}{'Decisions':>11}{'Shortlists':>12}{'False approvals':>17}{'Calls':>7}{'USD':>9}{'Seconds':>9}"]
        for name, r in saved.items():
            s = r["scores"]
            lines.append(f"   {name:<14}{s['requirements_found']:>10}/{s['requirements_total']}{s['status_correct']:>9}/{s['bids']}"
                         f"{s['shortlists_correct']:>10}/{s['tenders']}{s['false_approvals']:>17}{r['calls']:>7}{r['usd']:>9.4f}{r['seconds']:>9.1f}")
            lines += [f"      {m}" for m in s["mistakes"]]
    answers = load("results/answers.json")
    if answers:
        lines += ["", f"2. Search | {len(answers['rows'])} questions, graded 0 to 2 by {answers['judge']}"]
        for system in ("search", "no search"):
            g = [r["grades"][system]["score"] for r in answers["rows"] if r["grades"]]
            if g:
                lines.append(f"   {system:<14}average {sum(g) / len(g):.2f}, fully right {g.count(2)}/{len(g)}")
    readers = load("lora/results/scores.json")
    if readers:
        lines += ["", "3. Fine-tuning | 40 held-out fictional bids",
                  f"   {'Reader':<14}{'Passes checks':>14}{'Facts right':>13}{'Decisions':>11}{'s/bid':>8}"]
        lines += [f"   {n:<14}{r['clean']:>11}/40{r['facts']:>13.1%}{r['status']:>8}/40{r['seconds']:>8.2f}" for n, r in readers.items()]
    for number, (title, path) in enumerate((("Search methods and chunking", "results/examples/rag.txt"),
                                            ("Red team", "results/red_team.txt")), 4):
        if (ROOT / path).exists():
            lines += ["", f"{number}. {title}", *("   " + x for x in (ROOT / path).read_text(encoding="utf-8").splitlines())]
    if len(lines) == 1:
        raise SystemExit("Nothing has been run yet.")
    report("ablations", lines, dict(sources=["results/ablations.json", "results/answers.json", "lora/results/scores.json"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--router", action="store_true")
    args = parser.parse_args()
    if args.run:
        run([n for n in VARIANTS if n != "with router" or args.router])
    table()


if __name__ == "__main__":
    main()
