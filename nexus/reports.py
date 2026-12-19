"""Save both a readable report and machine-readable measurements for each run."""
from datetime import datetime, timezone
from importlib.metadata import version
from pathlib import Path
import json
import platform
from .registry import ROOT


def dump(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_suffix(".tmp")
    temp.write_text(json.dumps(data, indent=2, default=str, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(path)


def report(name, lines, data):
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    folder = ROOT / "runs"
    versions = {k: version(k) for k in ("pypdf", "pymupdf", "scikit-learn")}
    info = {"utc": stamp, "python": platform.python_version(), "packages": versions}
    body = "\n".join(lines) + "\n"
    for target in [folder / "history" / stamp, folder / "latest"]:
        dump(target / f"{name}.json", {"environment": info, **data})
        (target / f"{name}.txt").write_text(body, encoding="utf-8")
    print(body)
