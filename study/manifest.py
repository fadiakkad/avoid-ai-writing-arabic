"""Build corpus/manifest.csv from the corpus folder layout.

Layout (file stem = topic id; an optional "__N" suffix allows several
samples per topic):

    corpus/human/<genre>/<topic>.txt
    corpus/ai/<model>/<genre>/<topic>[__N].txt

The train/test split is decided per (genre, topic), with a stable hash, so a
topic's human and AI texts always land in the same split. That keeps test
topics unseen during list building.

    python study/manifest.py [--corpus corpus] [--test-frac 0.25]
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import MANIFEST_FIELDS, ROOT  # noqa: E402


def split_for(genre: str, topic: str, test_frac: float) -> str:
    h = int(hashlib.sha1(f"{genre}/{topic}".encode("utf-8")).hexdigest(), 16)
    return "test" if (h % 10000) < test_frac * 10000 else "train"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", type=Path, default=ROOT / "corpus")
    ap.add_argument("--test-frac", type=float, default=0.25)
    args = ap.parse_args()

    root: Path = args.corpus
    rows = []
    for p in sorted(root.glob("human/*/*.txt")):
        genre, topic = p.parent.name, p.stem.split("__")[0]
        rows.append({"path": p.relative_to(root).as_posix(), "group": "human", "model": "human",
                     "genre": genre, "topic": topic})
    for p in sorted(root.glob("ai/*/*/*.txt")):
        model, genre, topic = p.parent.parent.name, p.parent.name, p.stem.split("__")[0]
        rows.append({"path": p.relative_to(root).as_posix(), "group": "ai", "model": model,
                     "genre": genre, "topic": topic})
    empty = [r for r in rows if not (root / r["path"]).read_text(encoding="utf-8").strip()]
    if empty:
        print(f"  skipping {len(empty)} empty files (not filled in yet)")
        rows = [r for r in rows if r not in empty]
    if not rows:
        sys.exit(f"No .txt files found under {root}. See study/README.md for the layout.")

    for r in rows:
        r["split"] = split_for(r["genre"], r["topic"], args.test_frac)

    out = root / "manifest.csv"
    with open(out, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=MANIFEST_FIELDS)
        w.writeheader()
        w.writerows(rows)

    # Summary and pairing warnings.
    by = defaultdict(lambda: defaultdict(int))
    topics = defaultdict(set)
    for r in rows:
        by[(r["group"], r["model"])][(r["genre"], r["split"])] += 1
        topics[r["group"]].add((r["genre"], r["topic"]))
    print(f"Wrote {out} ({len(rows)} docs)")
    for (group, model), cells in sorted(by.items()):
        parts = ", ".join(f"{g}/{s}={n}" for (g, s), n in sorted(cells.items()))
        print(f"  {group:5} {model:15} {parts}")
    only_ai = topics["ai"] - topics["human"]
    only_h = topics["human"] - topics["ai"]
    if only_ai:
        print(f"  warning: {len(only_ai)} AI topics have no human text, e.g. {sorted(only_ai)[:3]}")
    if only_h:
        print(f"  warning: {len(only_h)} human topics have no AI text, e.g. {sorted(only_h)[:3]}")


if __name__ == "__main__":
    main()
