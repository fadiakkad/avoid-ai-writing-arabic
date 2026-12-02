"""Shape and rhythm features: do AI texts differ from human texts beyond word choice?

    python study/style.py                  # train split, paired topics only
    python study/style.py --split test
    python study/style.py --unpaired       # every human text, not only paired topics

For each document it measures sentence and paragraph length (and how much they
vary), punctuation, sentences opening with و, vocabulary range and the share of
heading-like lines. It prints, per feature, the AUC of AI against human texts
(0.5 = no difference; above 0.5 = higher in AI text, below = higher in human
text), overall and per model, and writes study/results/style_<split>.csv.
"""
from __future__ import annotations

import argparse
import csv
import re
import statistics
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT, auc, load_manifest, normalize, read_doc  # noqa: E402

SENT_END = re.compile(r"(?<=[.!?؟…])\s+|\n+")
PARA_SPLIT = re.compile(r"\n\s*\n|\n")


def cv(xs):
    return statistics.pstdev(xs) / statistics.mean(xs) if len(xs) > 1 and statistics.mean(xs) else 0.0


def mattr(tokens, w=100):
    """Moving-average type-token ratio: vocabulary range independent of length."""
    if len(tokens) <= w:
        return len(set(tokens)) / max(1, len(tokens))
    return statistics.mean(len(set(tokens[i:i + w])) / w for i in range(0, len(tokens) - w + 1, 10))


def features(text: str) -> dict:
    paras = [p.strip() for p in PARA_SPLIT.split(text) if p.strip()]
    heading = [p for p in paras if len(p.split()) < 8 and not re.search(r"[.!?؟:،,]$", p)]
    body = [p for p in paras if p not in heading]
    sents = [s.strip() for p in body for s in SENT_END.split(p) if len(s.split()) >= 3]
    slen = [len(s.split()) for s in sents] or [0]
    plen = [len(p.split()) for p in body] or [0]
    words = sum(len(p.split()) for p in paras) or 1
    toks = normalize(text).split()
    commas = sum(s.count("،") + s.count(",") for s in sents)
    return {
        "words": words,
        "sent_len_mean": statistics.mean(slen),
        "sent_len_cv": cv(slen),
        "short_sent_share": sum(1 for x in slen if x <= 8) / len(slen),
        "long_sent_share": sum(1 for x in slen if x >= 40) / len(slen),
        "para_len_mean": statistics.mean(plen),
        "para_len_cv": cv(plen),
        "sents_per_para": len(sents) / max(1, len(body)),
        "comma_per_sent": commas / max(1, len(sents)),
        "wa_start_share": sum(1 for s in sents if s.startswith("و")) / max(1, len(sents)),
        "question_per_1k": 1000 * text.count("؟") / words,
        "colon_per_1k": 1000 * text.count(":") / words,
        "quote_per_1k": 1000 * sum(text.count(c) for c in '"«»“”') / words,
        "heading_share": len(heading) / max(1, len(paras)),
        "mattr": mattr(toks),
    }


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--corpus", type=Path, default=ROOT / "corpus")
    ap.add_argument("--split", default="train")
    ap.add_argument("--unpaired", action="store_true")
    ap.add_argument("--out", type=Path, default=ROOT / "study" / "results")
    args = ap.parse_args()

    rows = load_manifest(args.corpus / "manifest.csv", args.split)
    if not args.unpaired:
        ai_topics = {(r["genre"], r["topic"]) for r in rows if r["group"] == "ai"}
        rows = [r for r in rows if (r["genre"], r["topic"]) in ai_topics]
    docs = []
    for r in rows:
        f = features(read_doc(r, args.corpus))
        docs.append({**{k: r[k] for k in ("path", "group", "model", "genre", "topic")}, **f})
    names = [k for k in docs[0] if k not in ("path", "group", "model", "genre", "topic", "words")]
    human = [d for d in docs if d["group"] == "human"]
    models = sorted({d["model"] for d in docs if d["group"] == "ai"})
    print(f"split={args.split}  human={len(human)}  " + "  ".join(
        f"{m}={sum(1 for d in docs if d['model'] == m)}" for m in models))
    print("AUC > 0.5: higher in AI text.  < 0.5: higher in human text.  |AUC-0.5| >= 0.15 marked *\n")
    head = f"{'feature':18} {'human med':>9} {'AI med':>8} {'AUC all':>8} " + " ".join(f"{m:>9}" for m in models)
    print(head)
    print("-" * len(head))
    ranked = []
    for n in names:
        hv = [d[n] for d in human]
        av = [d[n] for d in docs if d["group"] == "ai"]
        a = auc(av, hv)
        per = [auc([d[n] for d in docs if d["model"] == m], hv) for m in models]
        ranked.append((abs(a - 0.5), n, statistics.median(hv), statistics.median(av), a, per))
    for _, n, hm, am, a, per in sorted(ranked, reverse=True):
        mark = "*" if abs(a - 0.5) >= 0.15 else " "
        print(f"{n:18} {hm:9.2f} {am:8.2f} {a:7.2f}{mark} " + " ".join(f"{p:9.2f}" for p in per))

    args.out.mkdir(parents=True, exist_ok=True)
    out = args.out / f"style_{args.split}.csv"
    with open(out, "w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=list(docs[0]))
        w.writeheader()
        w.writerows(docs)
    print(f"\nWrote {out}")


if __name__ == "__main__":
    main()
