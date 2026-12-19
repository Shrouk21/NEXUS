"""Use the same scoring and tie-breaking policy in every experiment."""
import json
from statistics import mean
from time import perf_counter
from nexus.registry import TOOLS, CONFIG
from nexus.reports import report, dump
from .dev import METRICS


def compare(stage):
    measure, metric = METRICS[stage]
    lines = [f"NEXUS | {stage} | synthetic development only", metric,
             "Choose the highest score. Equal scores use registry order. Time is descriptive."]
    results = []
    for name, tool in TOOLS[stage].items():
        start = perf_counter()
        try:
            items = list(measure(tool))
            score = mean(x[1] for x in items)
            misses = [label for label, value in items if value < 1]
            ms = (perf_counter() - start) * 1000
            results.append(dict(tool=name, score=score, ms=ms, items=items))
            lines.append(f"{name:<14}{score:8.2%}   n={len(items)}   {ms:.2f} ms")
            if misses:
                lines.append("  Below full credit | " + ", ".join(misses))
        except Exception as exc:
            results.append(dict(tool=name, error=str(exc)))
            lines.append(f"{name} failed | {exc}")
    valid = [r for r in results if "score" in r]
    winner = max(valid, key=lambda r: r["score"])["tool"] if valid else None
    lines.append(f"Selected | {winner}")
    report(stage, lines, dict(stage=stage, metric=metric, results=results, selected=winner))
    if winner is None:
        raise RuntimeError(f"No working candidates for {stage}")
    return winner


def select(stage=None):
    if stage is None:
        ids = {key: compare(key) for key in TOOLS}
    else:
        ids = json.loads(CONFIG.read_text()) if CONFIG.exists() else {}
        ids[stage] = compare(stage)
    dump(CONFIG, ids)
    return ids
