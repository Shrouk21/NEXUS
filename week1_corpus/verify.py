"""Validate NEXUS Week 1 locally. Install the new register only over an unchanged starter."""
import argparse
import csv
import hashlib
from datetime import datetime
from pathlib import Path
import shutil
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
ORIGINAL = "a94d151bc6a7c213f26b05f328a21b368cb379f0477788ededa7428e45117a55"


def load(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def require(ok, why):
    if not ok:
        raise SystemExit("Check failed | " + why)


def text_digest(p):
    return hashlib.sha256(p.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def validate(rows):
    evidence = {x["document_id"]: x for x in load(HERE / "notice_evidence.csv")}
    app = [r for r in rows if r["split"] == "application"]
    check = load(HERE / "application_manifest.csv")
    require(len(rows) == len(set(r["document_id"] for r in rows)), "duplicate document ID")
    require(len(app) == len(set(r["family"] for r in app)) == 32, "expected 32 unique procurements")
    require(len(set(r["sha256"] for r in app)) == 32, "repeated content")
    require(app == check, "application manifest disagrees with the master")
    require([r for r in rows if r["split"] == "external_qa"] == load(HERE / "external_audit.csv"), "external audit mismatch")
    fresh = 0
    for r in app:
        key = r["document_id"]
        ev = evidence[key]
        path = HERE / "application" / (key + ".txt")
        require(path == ROOT / r["path"] and path.is_file() and text_digest(path) == r["sha256"], key+" file or checksum")
        stamp = datetime.fromisoformat(ev["datePublished"].replace("Z","+00:00"))
        require(r["publication_or_update_date"] == stamp.date().isoformat() == ev["release_date"][:10], key+" date")
        require(ev["notice_type"] == "tenderNotice" and ev["ocid"] == r["family"], key+" reference")
        require(ev["notice_url"] == r["source"] and r["source"].endswith(ev["notice_id"]), key+" source")
        require(ev["licence"] == r["rights_evidence_url"] and ev["licence"] in path.read_text(encoding="utf8"), key+" attribution")
        fresh += stamp.year == 2026
    print(f"Application | {fresh}/{len(app)} verified 2026 notice extracts ({fresh/len(app):.2%})")
    print(f"Conservative check | {fresh}/{len(rows)} across every registered row ({fresh/len(rows):.2%})")
    print("EU benchmark | 62 retained in the audit only. No blanket reuse permission.")
    require(fresh*10 >= 3*len(rows), "below 30% on the conservative count")
    return app


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--install", action="store_true", help="Back up and update the original starter register.")
    parser.add_argument("--demo", action="store_true", help="Check the existing NEXUS TF-IDF retriever on the added text.")
    args = parser.parse_args()
    candidate = HERE / "corpus_manifest.csv"
    master = ROOT / "corpus_manifest.csv"
    app = validate(load(candidate))
    if args.demo:
        sys.path.insert(0, str(ROOT))
        from nexus.search import tfidf
        rank = tfidf([(ROOT / r["path"]).read_text(encoding="utf8") for r in app])
        for q in ("Lenovo X1 2in1 Ultra 7", "212 business grade laptops manufacturer warranty",
                  "50 laptops HP Firefly"):
            best = app[rank(q)[0]]
            print("Demo |",q,"->",best["document_id"],best["title"])
    if args.install:
        require((ROOT / "main.py").is_file() and master.is_file(), "extract the folder next to NEXUS main.py")
        if load(master) == load(candidate):
            print("Register is already installed.")
            return
        require(text_digest(master)==ORIGINAL,
                "existing register differs from the original. It was preserved. Use the separate application manifest and review your edits before merging.")
        backup = ROOT / "runs" / "backups" / "pre_corpus_manifest.csv"
        backup.parent.mkdir(exist_ok=True,parents=True)
        if not backup.exists():
            shutil.copyfile(master,backup)
        require(backup.read_bytes() == master.read_bytes(), "backup differs from original")
        tmp = master.with_suffix(".week1.tmp")
        with tmp.open("xb") as f:
            f.write(candidate.read_bytes())
        tmp.replace(master)
        print("Installed corpus_manifest.csv. Original preserved under runs/backups/.")


if __name__ == "__main__":
    main()
