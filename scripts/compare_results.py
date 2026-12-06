"""Compare saved analyses side by side: which model scored what, and what it cost.

Usage:
    python scripts/compare_results.py              # every photo in data/analyses/
    python scripts/compare_results.py front        # only results whose photo name contains "front"

Each column is one run (photo, model, time). Rows are the conditions; cells are scores 0-5.
Runs of the same model on the same photo show how consistent that model is.
"""

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dags"))
from skintrack.analysis import CONDITIONS  # noqa: E402

SHORT = {"claude-haiku-5-5": "haiku", "claude-sonnet-5-5": "sonnet", "claude-opus-5-5": "opus"}


def main() -> None:
    needle = sys.argv[1] if len(sys.argv) > 1 else ""
    files = sorted(f for f in (ROOT / "data" / "analyses").glob("*.json") if needle in f.name)
    runs = []
    for f in files:
        photo, model, stamp = f.stem.split("__")
        r = json.loads(f.read_text())
        runs.append((photo, SHORT.get(model, model), stamp[-6:], r))
    if not runs:
        print("No saved analyses found. Run scripts/analyze_photo.py first.")
        return

    headers = [f"{p[:8]}/{m}/{t[:4]}" for p, m, t, _ in runs]
    width = max(14, *(len(h) for h in headers))
    print(f"{'condition':<22}" + "".join(f"{h:>{width}}" for h in headers))
    print("-" * (22 + width * len(runs)))
    for key in CONDITIONS:
        cells = []
        for *_, r in runs:
            c = (r["response"] or {}).get("conditions", {}).get(key)
            cells.append("-" if c is None else str(c["score"]) + ("?" if c["confidence"] == "low" else ""))
        if any(cell[0] not in ("0", "-") for cell in cells):
            print(f"{key:<22}" + "".join(f"{c:>{width}}" for c in cells))
    print("-" * (22 + width * len(runs)))
    rows = {
        "valid": lambda r: "yes" if r["is_valid"] else "NO",
        "skin type": lambda r: (r["response"] or {}).get("skin_type_estimate", "-"),
        "tokens out": lambda r: str(r["output_tokens"]),
        "cost $": lambda r: f"{r['cost_usd']:.4f}",
    }
    for label, fn in rows.items():
        print(f"{label:<22}" + "".join(f"{fn(r):>{width}}" for *_, r in runs))
    print("\n? = low confidence. Conditions scored 0 by every run are hidden.")


if __name__ == "__main__":
    main()
