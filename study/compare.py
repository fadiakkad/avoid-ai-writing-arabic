"""Compare AI and human texts: find 1-3 word phrases that AI text overuses,
and test the hypotheses in a pattern file.

Reads only the TRAIN split by default. Keep the test split for evaluate.py.

    python study/compare.py
    python study/compare.py --max-n 3 --min-count 5 --min-models 2 --min-topics 3

Outputs (in --out, default study/results/):
    ngrams_ai.csv       phrases more typical of AI text, best first
    ngrams_human.csv    phrases more typical of human text (useful for
                        "must-not-fire" examples)
    hypotheses.csv      each pattern in --patterns, with its measured ratio
"""
from __future__ import annotations

import argparse
import csv
import sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import (ROOT, fmt, load_manifest, load_patterns, log_odds_z,  # noqa: E402
                    normalize, per10k, rate_ratio, read_doc, segments)

# Starting thresholds for a *suggested* tier. Review every row by hand.
TIER_RULES = [("1", 5.0), ("2", 2.5), ("3", 1.5)]  # (tier, min rate ratio)
MIN_Z_FOR_TIER = 2.0


def suggest_tier(z: float, ratio: float) -> str:
    if z < MIN_Z_FOR_TIER:
        return ""
    for tier, min_ratio in TIER_RULES:
        if ratio >= min_ratio:
            return tier
    return ""


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", type=Path, default=ROOT / "corpus")
    ap.add_argument("--manifest", type=Path, default=None, help="default: <corpus>/manifest.csv")
    ap.add_argument("--split", default="train", help="train | test | all")
    ap.add_argument("--patterns", type=Path, default=ROOT / "study" / "patterns" / "msa.tsv")
    ap.add_argument("--out", type=Path, default=ROOT / "study" / "results")
    ap.add_argument("--max-n", type=int, default=3)
    ap.add_argument("--min-count", type=int, default=5, help="min total AI occurrences")
    ap.add_argument("--min-docs", type=int, default=3, help="min AI documents containing it")
    ap.add_argument("--min-models", type=int, default=2, help="min AI models using it (capped at #models)")
    ap.add_argument("--min-topics", type=int, default=3, help="min AI topics containing it")
    ap.add_argument("--prior", type=float, default=0.1,
                    help="Dirichlet prior strength as a fraction of total n-grams (default 0.1)")
    ap.add_argument("--top", type=int, default=25, help="rows to print per n")
    ap.add_argument("--unpaired", action="store_true",
                    help="keep human texts whose topic has no AI text (default: paired topics only, "
                         "so topic words do not pass for style)")
    args = ap.parse_args()

    rows = load_manifest(args.manifest or args.corpus / "manifest.csv", args.split)
    if not rows:
        sys.exit("No documents in this split. Run study/manifest.py first.")
    if not args.unpaired:
        ai_topics = {(r["genre"], r["topic"]) for r in rows if r["group"] == "ai"}
        rows = [r for r in rows if (r["genre"], r["topic"]) in ai_topics]
    models = sorted({r["model"] for r in rows if r["group"] == "ai"})
    groups = ("ai", "human")
    ndocs = Counter(r["group"] for r in rows)
    if not ndocs["ai"] or not ndocs["human"]:
        sys.exit(f"Need both groups in the split; got {dict(ndocs)}")
    min_models = min(args.min_models, len(models))

    # Counts. Keys are tuples of light keys; surface strings kept for display.
    tf = {g: Counter() for g in groups}
    tf_model = {m: Counter() for m in models}
    df = {g: Counter() for g in groups}
    total = {g: Counter() for g in groups}          # by n
    total_model = {m: Counter() for m in models}
    used_by = defaultdict(set)                       # ngram -> AI models
    in_topics = defaultdict(set)                     # ngram -> AI (genre, topic)
    surface = defaultdict(Counter)
    norm_docs = []                                   # (row, normalized text) for hypotheses

    for r in rows:
        text = read_doc(r, args.corpus)
        g = r["group"]
        norm_docs.append((r, normalize(text)))
        seen = set()
        for seg in segments(text):
            keys = [k for _, k in seg]
            surf = [s for s, _ in seg]
            for n in range(1, args.max_n + 1):
                for i in range(len(keys) - n + 1):
                    k = tuple(keys[i:i + n])
                    tf[g][k] += 1
                    total[g][n] += 1
                    surface[k][" ".join(surf[i:i + n])] += 1
                    seen.add(k)
                    if g == "ai":
                        tf_model[r["model"]][k] += 1
                        total_model[r["model"]][n] += 1
        for k in seen:
            df[g][k] += 1
            if g == "ai":
                used_by[k].add(r["model"])
                in_topics[k].add((r["genre"], r["topic"]))

    args.out.mkdir(parents=True, exist_ok=True)
    header = (["n", "phrase", "z", "log_odds", "ratio", "ai_per10k", "human_per10k",
               "ai_count", "human_count", "ai_docs_pct", "human_docs_pct", "models", "topics",
               "suggested_tier"] + [f"{m}_per10k" for m in models])

    def row_for(k):
        n = len(k)
        ya, yh = tf["ai"][k], tf["human"][k]
        na, nh = total["ai"][n], total["human"][n]
        delta, z = log_odds_z(ya, na, yh, nh, args.prior * (na + nh))
        ratio = rate_ratio(ya, na, yh, nh)
        return {
            "n": n, "phrase": surface[k].most_common(1)[0][0], "z": z, "log_odds": delta,
            "ratio": ratio, "ai_per10k": per10k(ya, na), "human_per10k": per10k(yh, nh),
            "ai_count": ya, "human_count": yh,
            "ai_docs_pct": 100.0 * df["ai"][k] / ndocs["ai"],
            "human_docs_pct": 100.0 * df["human"][k] / ndocs["human"],
            "models": len(used_by[k]), "topics": len(in_topics[k]),
            "suggested_tier": suggest_tier(z, ratio),
            **{f"{m}_per10k": per10k(tf_model[m][k], total_model[m][n]) for m in models},
        }

    ai_rows, human_rows = [], []
    for k in set(tf["ai"]) | set(tf["human"]):
        ya, yh = tf["ai"][k], tf["human"][k]
        if ya >= args.min_count and df["ai"][k] >= args.min_docs \
                and len(used_by[k]) >= min_models and len(in_topics[k]) >= args.min_topics:
            r = row_for(k)
            if r["z"] > 0:
                ai_rows.append(r)
        if yh >= args.min_count and df["human"][k] >= args.min_docs:
            r = row_for(k)
            if r["z"] < 0:
                human_rows.append(r)
    ai_rows.sort(key=lambda r: -r["z"])
    human_rows.sort(key=lambda r: r["z"])

    def write(name, data, cols):
        with open(args.out / name, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=cols)
            w.writeheader()
            for r in data:
                w.writerow({c: (fmt(v, 3) if isinstance(v, float) else v) for c, v in r.items()})

    write("ngrams_ai.csv", ai_rows, header)
    write("ngrams_human.csv", human_rows, header)

    # Hypotheses from the pattern file.
    hyp_rows = []
    if args.patterns and args.patterns.exists():
        words = {g: 0 for g in groups}
        words_model = Counter()
        for r, t in norm_docs:
            nw = len(t.split())
            words[r["group"]] += nw
            if r["group"] == "ai":
                words_model[r["model"]] += nw
        for p in load_patterns(args.patterns):
            y = Counter()
            d = Counter()
            ym = Counter()
            for r, t in norm_docs:
                c = p.count(t)
                if c:
                    y[r["group"]] += c
                    d[r["group"]] += 1
                    if r["group"] == "ai":
                        ym[r["model"]] += c
            delta, z = log_odds_z(y["ai"], words["ai"], y["human"], words["human"],
                                  args.prior * (words["ai"] + words["human"]))
            ratio = rate_ratio(y["ai"], words["ai"], y["human"], words["human"])
            if y["ai"] + y["human"] < 3:
                verdict = "too-rare"
            elif z >= MIN_Z_FOR_TIER and ratio >= 1.5:
                verdict = "supported"
            elif z <= -MIN_Z_FOR_TIER:
                verdict = "reversed"
            else:
                verdict = "weak"
            hyp_rows.append({
                "tier": p.tier, "label": p.label, "verdict": verdict, "z": z, "ratio": ratio,
                "ai_per10k": per10k(y["ai"], words["ai"]), "human_per10k": per10k(y["human"], words["human"]),
                "ai_count": y["ai"], "human_count": y["human"],
                "ai_docs_pct": 100.0 * d["ai"] / ndocs["ai"], "human_docs_pct": 100.0 * d["human"] / ndocs["human"],
                **{f"{m}_per10k": per10k(ym[m], words_model[m]) for m in models},
            })
        hyp_rows.sort(key=lambda r: (r["tier"], -r["z"]))
        write("hypotheses.csv", hyp_rows,
              ["tier", "label", "verdict", "z", "ratio", "ai_per10k", "human_per10k", "ai_count",
               "human_count", "ai_docs_pct", "human_docs_pct"] + [f"{m}_per10k" for m in models])

    # Console summary.
    print(f"split={args.split}  docs: ai={ndocs['ai']} human={ndocs['human']}  models={models}")
    print(f"words: ai={total['ai'][1]} human={total['human'][1]}")
    for n in range(1, args.max_n + 1):
        top = [r for r in ai_rows if r["n"] == n][:args.top]
        print(f"\n== top {len(top)} AI-leaning {n}-grams ==")
        for r in top:
            print(f"  z={r['z']:6.2f}  x{fmt(r['ratio'], 1):>5}  tier={r['suggested_tier'] or '-'}  "
                  f"docs ai/hu={r['ai_docs_pct']:.0f}%/{r['human_docs_pct']:.0f}%  {r['phrase']}")
    if hyp_rows:
        verdicts = Counter(r["verdict"] for r in hyp_rows)
        print(f"\n== hypotheses ({len(hyp_rows)}): {dict(verdicts)} ==")
        for r in hyp_rows:
            print(f"  [{r['tier']:>2}] {r['verdict']:9} z={fmt(r['z'])} x{fmt(r['ratio'], 1)}  {r['label']}")
    print(f"\nWrote CSVs to {args.out}")


if __name__ == "__main__":
    main()
