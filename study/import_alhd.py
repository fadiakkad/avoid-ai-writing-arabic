"""Import human-written news articles from the ALHD dataset into corpus/.

ALHD (Khairallah & Zubiaga, 2025), CC BY-NC 4.0:
  https://doi.org/10.5281/zenodo.17249602
Human news comes from SANAD and ANAD (datasets compiled before ChatGPT).

Only the HUMAN rows are used. ALHD's machine rows are GPT-3.5 paraphrases
of the human articles, so they keep the human structure and are not used
as our AI side; our AI texts are generated from scratch instead.

    python study/import_alhd.py --csv corpus/external/ALHD_balanced_10percent.csv --n 30

Writes corpus/human/news/aNNN.txt and appends rows to corpus/sources.csv.
Selection is deterministic (fixed seed) and spread across outlets and
sub-categories.
"""
from __future__ import annotations

import argparse
import csv
import random
import re
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

csv.field_size_limit(2**31 - 1)
NEWS_SOURCES = {"SANAD", "ANAD"}


def subject_of(text: str, max_words: int = 18) -> str:
    """First sentence, shortened: a working subject line to edit by hand."""
    first = re.split(r"[.!?؟\n]", text.strip(), maxsplit=1)[0]
    words = first.replace(",", " ").split()
    return " ".join(words[:max_words]) + (" ..." if len(words) > max_words else "")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--csv", type=Path, default=ROOT / "corpus" / "external" / "ALHD_balanced_10percent.csv")
    ap.add_argument("--corpus", type=Path, default=ROOT / "corpus")
    ap.add_argument("--n", type=int, default=30)
    ap.add_argument("--min-words", type=int, default=250)
    ap.add_argument("--max-words", type=int, default=1200)
    ap.add_argument("--seed", type=int, default=7)
    args = ap.parse_args()

    pool = defaultdict(list)
    with open(args.csv, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["label"] != "0" or r["source"] not in NEWS_SOURCES:
                continue
            nw = len(r["text"].split())
            if args.min_words <= nw <= args.max_words:
                pool[(r["category"], r["subcategory"])].append(r)

    rng = random.Random(args.seed)
    buckets = sorted(pool)
    for b in buckets:
        rng.shuffle(pool[b])
    rng.shuffle(buckets)
    picked = []
    while len(picked) < args.n and any(pool[b] for b in buckets):   # round-robin for diversity
        for b in buckets:
            if pool[b] and len(picked) < args.n:
                picked.append(pool[b].pop())

    out_dir = args.corpus / "human" / "news"
    out_dir.mkdir(parents=True, exist_ok=True)
    src = args.corpus / "sources.csv"
    existing = src.read_text(encoding="utf-8").splitlines() if src.exists() else ["topic,genre,date,url,subject,words"]
    have = {l.split(",")[0] for l in existing[1:]}

    added = 0
    for i, r in enumerate(picked, 1):
        topic = f"a{i:03d}"
        text = re.sub(r"\n{3,}", "\n\n", r["text"].replace("\r\n", "\n")).strip() + "\n"
        (out_dir / f"{topic}.txt").write_text(text, encoding="utf-8")
        if topic not in have:
            subj = subject_of(r["text"]).replace(",", "،")
            existing.append(f"{topic},news,pre-2022,ALHD:{r['source']}:{r['category']}:{r['document_id']},"
                            f"{subj},{len(text.split())}")
            added += 1
    src.write_text("\n".join(existing) + "\n", encoding="utf-8")

    print(f"Wrote {len(picked)} news articles to {out_dir} ({added} new rows in {src.name})")
    for i, r in enumerate(picked, 1):
        print(f"  a{i:03d}  {r['source']:5} {r['category']:22} {r['subcategory'][:20]:20} {len(r['text'].split()):5} words")


if __name__ == "__main__":
    main()
