"""Analyse one or more selfies from Terminal and print the result.

Usage (from the project folder, with the virtual environment active):
    python scripts/analyze_photo.py data/photos/my_selfie.jpg
    python scripts/analyze_photo.py data/photos/my_selfie.jpg --model claude-haiku-5-5
    python scripts/analyze_photo.py data/photos/*.jpg --compare      # Haiku vs Sonnet vs Opus

Results are also saved as JSON in data/analyses/ (ignored by git), so you can compare them later.
"""

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "dags"))  # so we can import the shared skintrack code

from skintrack.analysis import PRICES, analyze_photo  # noqa: E402
from skintrack.photo_checks import load_and_prepare  # noqa: E402

load_dotenv(ROOT / ".env")  # puts ANTHROPIC_API_KEY from .env into the environment
OUT_DIR = ROOT / "data" / "analyses"


def print_result(result) -> None:
    print(f"  model: {result.model}   tokens in/out: {result.input_tokens}/{result.output_tokens}"
          f"   cost: ${result.cost_usd:.4f}")
    if not result.response:
        print(f"  FAILED: {result.error}")
        return
    r = result.response
    q = r["photo_quality"]
    print(f"  photo usable: {q['usable']}  issues: {q['issues'] or 'none'}")
    print(f"  skin type estimate: {r['skin_type_estimate']}")
    visible = sorted(r["conditions"].items(), key=lambda kv: -kv[1]["score"])
    print("  visible conditions (score 0-5):")
    for key, c in visible:
        if c["score"] > 0:
            areas = ", ".join(c["areas"])
            print(f"    {c['score']}  {key:<22} [{c['confidence']}] {areas}  - {c['note']}")
    print(f"  summary: {r['summary']}")
    if not result.is_valid:
        print(f"  WARNING: {result.error}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Analyse selfies with Claude.")
    parser.add_argument("photos", nargs="+", help="photo file(s)")
    parser.add_argument("--model", default="claude-opus-5-5", choices=sorted(PRICES))
    parser.add_argument("--effort", default="medium", choices=["low", "medium", "high"])
    parser.add_argument("--compare", action="store_true", help="run every model on each photo")
    parser.add_argument("--force", action="store_true", help="analyse even if the photo checks fail")
    args = parser.parse_args()

    models = sorted(PRICES) if args.compare else [args.model]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    total = 0.0

    for photo in args.photos:
        print(f"\n=== {photo}")
        jpeg, check = load_and_prepare(photo)
        print(f"  photo check: {'OK' if check.ok else 'PROBLEMS'}  ({check.width}x{check.height}, "
              f"brightness {check.brightness}, sharpness {check.sharpness})")
        for p in check.problems:
            print(f"    - {p}")
        if not check.ok and not args.force:
            print("  skipped (no AI call, no cost). Use --force to analyse anyway.")
            continue

        for model in models:
            print(f"\n  --- {model}")
            result = analyze_photo(jpeg, model=model, effort=args.effort)
            total += result.cost_usd
            print_result(result)
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            out = OUT_DIR / f"{Path(photo).stem}__{model}__{stamp}.json"
            out.write_text(json.dumps(result.__dict__, indent=2))

    print(f"\nTotal estimated cost: ${total:.4f}")


if __name__ == "__main__":
    main()
