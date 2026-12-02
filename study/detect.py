"""Flag phrase-table patterns in an Arabic (MSA) text, with the suggested fix.

    python study/detect.py draft.txt
    type draft.txt | python study/detect.py          (Windows)
    cat draft.txt  | python study/detect.py          (macOS / Linux)
    python study/detect.py draft.txt --json

Uses study/patterns/msa.tsv and the counting rules in
references/varieties/msa/phrases.md:
  1A  every match
  2   only when a paragraph has 2+ tier-2 matches
  3   a word at max(3, floor(words * 0.03)) uses or more
  3P  a phrase used 2+ times, or 3+ distinct phrases
  1B  listed separately as clarity edits (not evidence)

This covers the phrase tables only. The skill itself also checks openers,
closers, structure and context that a word list cannot see. It gives
signals, not proof, and deliberately prints no probability or score.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import unicodedata
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import NON_WORD, PARAGRAPH_SPLIT, ROOT, TASHKEEL, TATWEEL, load_patterns, norm_chars  # noqa: E402

PATTERNS = ROOT / "study" / "patterns" / "msa.tsv"
PHRASES = ROOT / "references" / "varieties" / "msa" / "phrases.md"
TIER_NAME = {"1A": "علامة", "2": "عنقود", "3": "كثافة", "3P": "تكرار", "1B": "وضوح"}


def suggestions(md: Path) -> dict[str, str]:
    out = {}
    for line in md.read_text(encoding="utf-8").splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) >= 2:
                out[cells[0]] = cells[1]
    return out


def tokens(paragraph: str) -> tuple[list[str], str, list[int]]:
    """Original tokens, the normalized text the patterns run on, and token start offsets."""
    base = TASHKEEL.sub("", unicodedata.normalize("NFKC", paragraph)).replace(TATWEEL, "")
    orig = [t for t in NON_WORD.split(base) if t]
    norm = [norm_chars(t).lower() for t in orig]
    starts, pos = [], 0
    for t in norm:
        starts.append(pos)
        pos += len(t) + 1
    return orig, " ".join(norm), starts


def surface(orig: list[str], starts: list[int], a: int, b: int) -> str:
    i = max(k for k, s in enumerate(starts) if s <= a)
    j = max(k for k, s in enumerate(starts) if s < b)
    return " ".join(orig[i:j + 1])


def detect(text: str) -> dict:
    pats = load_patterns(PATTERNS)
    sugg = suggestions(PHRASES)
    paras = [p for p in PARAGRAPH_SPLIT.split(text) if p.strip()]
    words = 0
    hits = defaultdict(list)            # pattern -> [(paragraph no., surface)]
    cluster = []                        # (pattern, para, surface) for tier 2 in qualifying paragraphs
    for n, para in enumerate(paras, 1):
        orig, normed, starts = tokens(para)
        words += len(orig)
        t2, spans_1a = [], []
        for p in sorted(pats, key=lambda p: p.tier != "1A"):        # 1A first
            for m in p.rx.finditer(normed):
                a = m.start() + (1 if normed[m.start():m.start() + 1] == " " else 0)
                s = surface(orig, starts, a, m.end())
                if p.tier == "1A":
                    spans_1a.append((a, m.end()))
                elif any(a < e and m.end() > b for b, e in spans_1a):
                    continue                                         # already reported as 1A
                hits[p].append((n, s))
                if p.tier == "2":
                    t2.append((p, n, s))
        if len(t2) >= 2:
            cluster += t2
    flags = []
    for p, hs in hits.items():
        if p.tier == "1A":
            flags += [(p, n, s) for n, s in hs]
    flags += cluster
    density_min = max(3, int(words * 0.03))
    for p, hs in hits.items():
        if p.tier == "3" and len(hs) >= density_min:
            flags.append((p, hs[0][0], f"{hs[0][1]} ×{len(hs)}"))
    t3p = {p: hs for p, hs in hits.items() if p.tier == "3P"}
    rep = [(p, hs) for p, hs in t3p.items() if len(hs) >= 2]
    if rep:
        flags += [(p, hs[0][0], f"{hs[0][1]} ×{len(hs)}") for p, hs in rep]
    elif len(t3p) >= 3:
        flags += [(p, hs[0][0], hs[0][1]) for p, hs in t3p.items()]
    clarity = [(p, n, s) for p, hs in hits.items() if p.tier == "1B" for n, s in hs]
    order = {"1A": 0, "2": 1, "3": 2, "3P": 3, "1B": 4}
    row = lambda f: {"tier": f[0].tier, "kind": TIER_NAME[f[0].tier], "paragraph": f[1], "text": f[2],
                     "pattern": f[0].label, "suggestion": sugg.get(f[0].label, "")}
    return {"words": words,
            "flags": [row(f) for f in sorted(flags, key=lambda f: (order[f[0].tier], f[1]))],
            "clarity": [row(f) for f in sorted(clarity, key=lambda f: f[1])]}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", type=Path)
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    text = args.file.read_text(encoding="utf-8") if args.file else sys.stdin.read()
    res = detect(text)
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return
    print(f"{len(res['flags'])} إشارات في {res['words']} كلمة\n")
    for f in res["flags"]:
        print(f"  [{f['kind']}] {f['text']}  ←  {f['suggestion']}")
    if res["clarity"]:
        print(f"\nوضوح (ليس دليلاً): {len(res['clarity'])}")
        for f in res["clarity"]:
            print(f"  [{f['kind']}] {f['text']}  ←  {f['suggestion']}")
    print("\nإشارات لا أدلة. لا نسبة احتمال.")


if __name__ == "__main__":
    main()
