"""Does the skill's rewrite move AI text toward human writing, without inventing facts?

    python study/rewrite_eval.py

Expects rewrites in corpus/skill_test/<model>__<topic>.txt, each made by running the
skill (rewrite mode) on corpus/ai/<model>/<genre>/<topic>.txt in a fresh session.
For each pair it prints word count, phrase flags and rhythm flags from detect.py,
sentence length, share of sentences over 40 words, sentence-length variation, and
any number or Latin-script word that appears in the rewrite but not in the original
(a sign the rewrite added a fact).
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402
from detect import detect  # noqa: E402
from style import features  # noqa: E402

AR_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩", "0123456789")


def nums(t: str) -> set[str]:
    return set(re.findall(r"\d+(?:[.,]\d+)?", t.translate(AR_DIGITS)))


def latin(t: str) -> set[str]:
    return {w.lower() for w in re.findall(r"[A-Za-z]{3,}", t)}


def main() -> None:
    import argparse
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", default="skill_test", help="folder under corpus/ with the rewrites")
    args = ap.parse_args()
    corpus = ROOT / "corpus"
    rows = []
    for out in sorted((corpus / args.dir).glob("*__*.txt")):
        model, topic = out.stem.split("__")
        src = next((corpus / "ai" / model).glob(f"*/{topic}.txt"))
        b, a = src.read_text(encoding="utf-8"), out.read_text(encoding="utf-8")
        rb, ra = detect(b), detect(a)
        fb, fa = features(b), features(a)
        cnt = lambda r, rh: sum(1 for f in r["flags"] if (f["kind"] == "إيقاع") == rh)
        rows.append((f"{model}/{src.parent.name}/{topic}", len(b.split()), len(a.split()), cnt(rb, False), cnt(ra, False),
                     cnt(rb, True), cnt(ra, True), fb["sent_len_mean"], fa["sent_len_mean"],
                     fb["long_sent_share"], fa["long_sent_share"], fb["sent_len_cv"], fa["sent_len_cv"],
                     sorted(nums(a) - nums(b)), sorted(latin(a) - latin(b))))
    if not rows:
        sys.exit("No rewrites in corpus/skill_test/.")
    print(f"{'text':28} {'words':>11} {'phrase':>9} {'rhythm':>7} {'sent len':>11} {'long %':>9} {'len var':>10}  added")
    for r in rows:
        print(f"{r[0]:28} {r[1]:5}->{r[2]:<5} {r[3]:3}->{r[4]:<3} {r[5]:3}->{r[6]:<3} {r[7]:5.1f}->{r[8]:<5.1f} "
              f"{r[9]*100:3.0f}->{r[10]*100:<4.0f} {r[11]:4.2f}->{r[12]:<4.2f}  {r[13]} {r[14]}")
    n = len(rows)
    avg = lambda i: sum(r[i] for r in rows) / n
    print(f"\nmean of {n}: words {avg(1):.0f}->{avg(2):.0f}  phrase flags {avg(3):.1f}->{avg(4):.1f}  "
          f"rhythm flags {avg(5):.1f}->{avg(6):.1f}  sentence {avg(7):.1f}->{avg(8):.1f}  "
          f"long {avg(9)*100:.0f}%->{avg(10)*100:.0f}%  len var {avg(11):.2f}->{avg(12):.2f}  "
          f"texts with added numbers/Latin words: {sum(1 for r in rows if r[13] or r[14])}")
    print("human reference (median): sentence 32 words, long 25%, len var 0.50")


if __name__ == "__main__":
    main()
