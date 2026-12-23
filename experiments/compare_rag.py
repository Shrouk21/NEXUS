"""Compare two chunkings and three search methods. Needs no key and no GPU.

    python -m experiments.compare_rag          30 questions about the 2026 notices
    python -m experiments.compare_rag --eu     also the external EU test (81 questions, 62 PDFs)

Notices: did search return a passage of the right notice that contains the evidence sentence?
EU: did search return the right document? A document counts by its best passage.
"""
import argparse
import json
from statistics import mean
from time import perf_counter

from nexus import rag
from nexus.readers import mupdf
from nexus.registry import ROOT
from nexus.reports import report

METHODS = ("bm25", "dense", "hybrid")


def test_notices():
    questions = json.loads((ROOT / "experiments/notice_questions.json").read_text(encoding="utf-8"))
    rows = []
    for chunking in rag.CHUNKING:
        index = rag.Index(rag.notices(chunking))
        index.rank("warm up")   # embed the passages first, so that the time below is search only
        for method in METHODS:
            start, details = perf_counter(), []
            for question, source, evidence in questions:
                right = [n for n, i in enumerate(index.rank(question, method), 1)
                         if index.passages[i].source == source and rag.flat(evidence) in rag.flat(index.passages[i].text)]
                # No passage at all means that the chunking cut the evidence sentence in two.
                details.append(dict(question=question, source=source, rank=right[0] if right else None))
            ranks = [d["rank"] or 10**6 for d in details]
            rows.append(dict(chunking=chunking, method=method, passages=len(index.passages),
                             hit1=mean(r <= 1 for r in ranks), hit6=mean(r <= 6 for r in ranks),
                             mrr=mean(1 / r for r in ranks), cut=sum(d["rank"] is None for d in details),
                             ms=1000 * (perf_counter() - start) / len(questions), questions=details))
    return rows


def test_eu():
    folder = ROOT / "eu"
    questions = json.loads(next(folder.glob("*.json")).read_text(encoding="utf-8"))
    questions = [q for q in questions if q["type_number"] != 5]   # 5 means unanswerable
    pdfs = sorted(folder.glob("data/*/*.pdf"))
    if len(pdfs) != 62 or len(questions) != 81:
        raise SystemExit("The EU collection is incomplete. Run python download.py first.")
    pages = {p: mupdf(p.read_bytes()) for p in pdfs}
    rows = []
    for chunking, cut in rag.CHUNKING.items():
        indexes = {}
        for family in sorted({p.parent.name for p in pdfs}):
            print(f"  preparing {chunking} {family}", flush=True)
            indexes[family] = rag.Index([x for p in pdfs if p.parent.name == family for x in cut(p.name, pages[p])])
        for method in METHODS:
            details = []
            for q in questions:
                index, gold = indexes[q["family"]], set(q["source_documents"])
                ranked = dict.fromkeys(index.passages[i].source for i in index.rank(q["question"], method))
                top = list(ranked)[:3]
                details.append(dict(id=q["id"], top=top, hit=top[0] in gold, recall=len(gold & set(top)) / len(gold),
                                    all=gold <= set(top)))
            rows.append(dict(chunking=chunking, method=method, passages=sum(len(i.passages) for i in indexes.values()),
                             hit1=sum(d["hit"] for d in details), recall3=mean(d["recall"] for d in details),
                             all3=sum(d["all"] for d in details), questions=details))
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--eu", action="store_true")
    args = parser.parse_args()
    rows = test_notices()
    lines = ["NEXUS | Search over 32 real 2026 notices | 30 development questions",
             "Hit@k: the evidence sentence is in the first k passages. MRR: 1 / its position, averaged.",
             f"{'Chunking':<12}{'Search':<9}{'Passages':>8}{'Hit@1':>8}{'Hit@6':>8}{'MRR':>7}{'Evidence cut':>14}{'ms':>6}"]
    lines += [f"{r['chunking']:<12}{r['method']:<9}{r['passages']:>8}{r['hit1']:>8.0%}{r['hit6']:>8.0%}{r['mrr']:>7.2f}"
              f"{r['cut']:>14}{r['ms']:>6.0f}" for r in rows]
    data = dict(notices=rows)
    if args.eu:
        data["eu"] = rows = test_eu()
        lines += ["", "EXTERNAL TEST | EU tenders | 62 PDFs | 81 questions | right document found",
                  "Never used to choose settings.",
                  f"{'Chunking':<12}{'Search':<9}{'Passages':>8}{'Hit@1':>8}{'Recall@3':>10}{'All sources@3':>15}"]
        lines += [f"{r['chunking']:<12}{r['method']:<9}{r['passages']:>8}{r['hit1']:>5}/81{r['recall3']:>10.1%}"
                  f"{r['all3']:>12}/81" for r in rows]
    report("rag", lines, data)


if __name__ == "__main__":
    main()
