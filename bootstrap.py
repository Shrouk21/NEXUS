"""Create the local working directories. Keep existing inputs and reports."""
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def setup(root=ROOT):
    for folder in ("config", "runs/latest", "runs/history", "eu", "local/inputs",
                   "local/reference", "local/models", "local/predictions"):
        (root / folder).mkdir(exist_ok=True, parents=True)


if __name__ == "__main__":
    setup()
    print("Working folders ready. Run python run_experiments.py")
