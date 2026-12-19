"""Evaluation only. Compare frozen methods under the same known-family protocol."""
import hashlib
import json
from statistics import mean
from time import perf_counter
from nexus.registry import TOOLS, ROOT
from nexus.reports import report
from nexus.readers import mupdf


def run():
    archive = ROOT / "eu"
    manifest = json.loads((ROOT / "snapshot.json").read_text())
    catalog = {}
    questions = []
    for item in manifest["files"]:
        path = archive / item["path"]
        if not path.exists():
            raise SystemExit("Run python download.py before the EU evaluation.")
        data = path.read_bytes()
        if hashlib.sha256(data).hexdigest() != item["sha256"]:
            raise ValueError(f"Dataset checksum mismatch for {path.name}")
        if path.suffix == ".pdf":
            catalog.setdefault(path.parent.name, {})[path.name] = "\n".join(mupdf(data))
        if path.suffix == ".json":
            questions = json.loads(data)
    if len(questions) != 97 or len(catalog) != 7 or sum(map(len, catalog.values())) != 62:
        raise ValueError("Unexpected EU benchmark size")
    rows = []
    lines = ["NEXUS | EU Tenders | Whole-document retrieval only",
             "Known family | 62 PDFs | 81 answerable | 16 unanswerable excluded",
             "Evaluation only. This script never updates selected.json.",
             "Tool         Hit@1    Mean Recall@3    All sources@3   Fit + rank (s)"]
    for name, build in TOOLS["retrieval"].items():
        details = []
        start = perf_counter()
        for family, docs in sorted(catalog.items()):
            names = sorted(docs)
            rank = build([docs[n] for n in names])
            for q in questions:
                if q["family"] != family or q["type_number"] == 5:
                    continue
                top = [names[i] for i in rank(q["question"])[:3]]
                gold = set(q["source_documents"])
                if not gold or not gold.issubset(names):
                    raise ValueError("Invalid gold set")
                details.append(dict(id=q["id"], family=family, top=top, hit=top[0] in gold,
                                    recall=len(gold.intersection(top))/len(gold), all=gold.issubset(top)))
        if len(details) != 81:
            raise ValueError("Expected 81 scored questions")
        seconds = perf_counter() - start
        hit = sum(x["hit"] for x in details)
        recall = mean(x["recall"] for x in details)
        complete = sum(x["all"] for x in details)
        lines.append(f"{name:12} {hit}/81    {recall:10.2%}       {complete:3}/81          {seconds:.2f}")
        rows.append(dict(name=name, hits=hit, mean_recall=recall, complete=complete,
                         seconds=seconds, questions=details))
    report("eu", lines, dict(revision=manifest["revision"], results=rows))


if __name__ == "__main__":
    run()
