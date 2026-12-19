"""Explicit imports keep JSON configuration limited to known tool names."""
from pathlib import Path
import json
from . import chunks, fields, readers, search

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config/selected.json"
TOOLS = {
    "pdf": {"pymupdf": readers.mupdf, "pypdf": readers.pypdf},
    "chunking": {"lines": chunks.lines, "sections": chunks.sections},
    "retrieval": {"tfidf": search.tfidf, "bm25": search.bm25, "rrf": search.fuse},
    "fields": {"simple": fields.simple, "units": fields.units},
}


def load(path=CONFIG):
    if not path.exists():
        raise ValueError("Run python run_experiments.py to select tools first.")
    ids = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(ids, dict) or set(ids) != set(TOOLS):
        raise ValueError("Incomplete configuration. Run python run_experiments.py")
    for stage, name in ids.items():
        if not isinstance(name, str) or name not in TOOLS[stage]:
            raise ValueError(f"Unknown {stage} tool {name!r}")
    return ids, {stage: TOOLS[stage][name] for stage, name in ids.items()}
