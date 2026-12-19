"""Change one tool at a time on the development pilot, leaving config unchanged."""
import json
from nexus.registry import ROOT, TOOLS, load
from nexus.pipeline import run
from nexus.reports import report
from .score_pilot import score


def main():
    ids, tools = load()
    key = json.loads((ROOT / "pilot/reference/answer_key.json").read_text(encoding="utf-8"))
    variants = [("selected", tools)]
    for stage, candidates in TOOLS.items():
        for name, candidate in candidates.items():
            if name != ids[stage]:
                variants.append((f"{stage}={name}", {**tools, stage: candidate}))
    rows = []
    lines = ["NEXUS | L01 one-tool substitutions | one development case", f"Selected | {ids}",
             "Change                    Fields   Labels   Sources   Shortlist   False approvals"]
    for label, variant in variants:
        s = score(run(variant), key)
        lines.append(f"{label:<25} {s['fields']:2}/12    {s['labels']:2}/12    {s['sources']:2}/12"
                     f"     {str(s['shortlist']):<12}{s['false_approvals']}")
        rows.append(dict(change=label, **s))
    report("ablation", lines, dict(selected=ids, results=rows))


if __name__ == "__main__":
    main()
