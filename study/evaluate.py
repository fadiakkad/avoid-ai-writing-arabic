"""Score held-out texts with the pattern file and report how well the lists
separate AI text from human text.

Uses the same counting rules as the skill (references/varieties/msa/phrases.md):
  1A   every match counts (weight 3)
  1B   reported separately; NOT part of the score (clarity, not evidence)
  2    counts only in paragraphs with 2+ tier-2 matches (weight 1 per match)
  3    a word is flagged when it reaches max(3, floor(words * 0.03)) uses
  3P   a phrase is flagged at 2+ uses; 3+ distinct phrases flag once
Score = weighted flags per 1,000 words.

    python study/evaluate.py                 # test split
    python study/evaluate.py --split train   # sanity check on training data

Outputs (in --out): eval_docs_<split>.csv, eval_patterns_<split>.csv
"""
from __future__ import annotations

import argparse
import csv
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ROOT, auc, fmt, load_manifest, load_patterns, paragraphs,  # noqa: E402
                    phrase_table_labels, read_doc)

WEIGHTS = {"1A": 3.0, "2": 1.0, "3": 1.0, "3P": 1.0}


def score_doc(paras: list[str], pats) -> dict:
    words = sum(len(p.split()) for p in paras)
    per_pat = Counter()
    t1 = t1b = t2 = 0
    for para in paras:
        para_t2 = 0
        for p in pats:
            c = p.count(para)
            if not c:
                continue
            per_pat[p] += c
            if p.tier == "1A":
                t1 += c
            elif p.tier == "1B":
                t1b += c
            elif p.tier == "2":
                para_t2 += c
        if para_t2 >= 2:
            t2 += para_t2
    density_min = max(3, int(words * 0.03))
    t3 = sum(1 for p, c in per_pat.items() if p.tier == "3" and c >= density_min)
    t3p_hits = [c for p, c in per_pat.items() if p.tier == "3P"]
    t3p = sum(1 for c in t3p_hits if c >= 2)
    if t3p == 0 and len(t3p_hits) >= 3:
        t3p = 1
    raw = WEIGHTS["1A"] * t1 + WEIGHTS["2"] * t2 + WEIGHTS["3"] * t3 + WEIGHTS["3P"] * t3p
    return {
        "words": words, "t1A": t1, "t1B": t1b, "t2": t2, "t3": t3, "t3P": t3p,
        "score": 1000.0 * raw / words if words else 0.0,
        "clarity_1B_per1k": 1000.0 * t1b / words if words else 0.0,
        "_per_pat": per_pat,
    }


def percentile(vals: list[float], q: float) -> float:
    if not vals:
        return float("nan")
    s = sorted(vals)
    i = min(len(s) - 1, max(0, int(round(q * (len(s) - 1)))))
    return s[i]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", type=Path, default=ROOT / "corpus")
    ap.add_argument("--manifest", type=Path, default=None)
    ap.add_argument("--split", default="test")
    ap.add_argument("--patterns", type=Path, default=ROOT / "study" / "patterns" / "msa.tsv")
    ap.add_argument("--phrases-md", type=Path, default=ROOT / "references" / "varieties" / "msa" / "phrases.md",
                    help="checked for rows missing from --patterns")
    ap.add_argument("--out", type=Path, default=ROOT / "study" / "results")
    args = ap.parse_args()

    pats = load_patterns(args.patterns)
    if args.phrases_md and args.phrases_md.exists():
        have = {p.label for p in pats}
        missing = [l for l in phrase_table_labels(args.phrases_md) if l not in have]
        if missing:
            print(f"note: {len(missing)} rows in {args.phrases_md.name} have no pattern and are not measured:")
            for l in missing:
                print(f"   - {l}")
            print()

    rows = load_manifest(args.manifest or args.corpus / "manifest.csv", args.split)
    if not rows:
        sys.exit("No documents in this split. Run study/manifest.py first.")

    docs = []
    for r in rows:
        s = score_doc(paragraphs(read_doc(r, args.corpus)), pats)
        docs.append((r, s))

    ai = [s["score"] for r, s in docs if r["group"] == "ai"]
    hu = [s["score"] for r, s in docs if r["group"] == "human"]
    if not ai or not hu:
        sys.exit("Need both AI and human documents in this split.")

    print(f"split={args.split}  docs: ai={len(ai)} human={len(hu)}  patterns={len(pats)}")
    print(f"\n== Separation (score: tiers 1A, 2, 3, 3P) ==")
    print(f"  AUC                      {fmt(auc(ai, hu), 3)}   (0.5 = chance, 1.0 = perfect)")
    print(f"  median score  ai/human   {fmt(statistics.median(ai))} / {fmt(statistics.median(hu))}")
    print(f"  any flag      ai/human   {100*sum(v > 0 for v in ai)/len(ai):.0f}% / "
          f"{100*sum(v > 0 for v in hu)/len(hu):.0f}%")
    for fpr in (0.10, 0.05):
        thr = percentile(hu, 1 - fpr)
        rec = sum(v > thr for v in ai) / len(ai)
        print(f"  threshold at human p{int(100*(1-fpr))} = {fmt(thr)}: flags {100*rec:.0f}% of AI, "
              f"<= {int(100*fpr)}% of human")

    c_ai = [s["clarity_1B_per1k"] for r, s in docs if r["group"] == "ai"]
    c_hu = [s["clarity_1B_per1k"] for r, s in docs if r["group"] == "human"]
    print(f"\n== Tier 1B alone (expected weak; clarity, not evidence) ==")
    print(f"  AUC {fmt(auc(c_ai, c_hu), 3)}")

    by_model = defaultdict(list)
    by_genre = defaultdict(lambda: ([], []))
    for r, s in docs:
        if r["group"] == "ai":
            by_model[r["model"]].append(s["score"])
            by_genre[r["genre"]][0].append(s["score"])
        else:
            by_genre[r["genre"]][1].append(s["score"])
    print("\n== AUC by model (vs all human) ==")
    for m, v in sorted(by_model.items()):
        print(f"  {m:15} {fmt(auc(v, hu), 3)}  (n={len(v)})")
    print("\n== AUC by genre ==")
    for g, (a, h) in sorted(by_genre.items()):
        print(f"  {g:15} {fmt(auc(a, h), 3)}  (ai={len(a)}, human={len(h)})")

    # Per-pattern firing rates: which patterns fire on human text?
    fire = {p: Counter() for p in pats}
    for r, s in docs:
        for p, c in s["_per_pat"].items():
            fire[p][r["group"]] += 1
    pat_rows = []
    for p in pats:
        a, h = fire[p]["ai"] / len(ai), fire[p]["human"] / len(hu)
        pat_rows.append({"tier": p.tier, "label": p.label, "ai_docs_pct": 100 * a, "human_docs_pct": 100 * h})
    noisy = sorted((r for r in pat_rows if r["human_docs_pct"] > 0),
                   key=lambda r: -(r["human_docs_pct"] - r["ai_docs_pct"] / 3))[:15]
    print("\n== Patterns that fire on human text (review for false positives) ==")
    for r in noisy:
        print(f"  [{r['tier']:>2}] human {r['human_docs_pct']:4.0f}%  ai {r['ai_docs_pct']:4.0f}%  {r['label']}")

    args.out.mkdir(parents=True, exist_ok=True)
    with open(args.out / f"eval_docs_{args.split}.csv", "w", encoding="utf-8-sig", newline="") as f:
        cols = ["path", "group", "model", "genre", "topic", "words", "score", "t1A", "t1B", "t2", "t3", "t3P"]
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        for r, s in docs:
            w.writerow({**{c: r[c] for c in cols[:5]},
                        **{c: (fmt(s[c], 3) if isinstance(s[c], float) else s[c]) for c in cols[5:]}})
    with open(args.out / f"eval_patterns_{args.split}.csv", "w", encoding="utf-8-sig", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["tier", "label", "ai_docs_pct", "human_docs_pct"])
        w.writeheader()
        for r in pat_rows:
            w.writerow({k: (fmt(v, 1) if isinstance(v, float) else v) for k, v in r.items()})
    print(f"\nWrote CSVs to {args.out}")


if __name__ == "__main__":
    main()
