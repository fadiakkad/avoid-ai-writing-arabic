"""Flag phrase-table patterns in an Arabic (MSA) text, with the suggested fix.

    python study/detect.py draft.txt
    type draft.txt | python study/detect.py          (Windows)
    cat draft.txt  | python study/detect.py          (macOS / Linux)
    python study/detect.py draft.txt --json

Severity follows SKILL.md: P0 critical (حرجة), P1 high (عالية), P2 medium (متوسطة).
P0 checks are the fixed-rule tool fingerprints and chatbot residue from
references/core.md (core-01, 02, 03, 06, 07). The rest uses study/patterns/msa.tsv
and the counting rules in references/varieties/msa/phrases.md:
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
TIER_NAME = {"1A": "علامة", "2": "تكدّس", "3": "إفراط", "3P": "تكرار", "1B": "وضوح"}
# Severity follows SKILL.md: P0 critical, P1 high, P2 medium. Clarity edits are listed apart.
TIER_SEVERITY = {"1A": "P1", "2": "P2", "3": "P2", "3P": "P2", "1B": "-"}
SEVERITY_NAME = {"P0": "حرجة", "P1": "عالية", "P2": "متوسطة", "-": "وضوح"}

# P0 tool fingerprints and chatbot residue from references/core.md that a fixed rule can catch.
# Run on the original paragraph text. (id, name, regex, suggestion)
CORE_P0 = [
    ("core-06", "افتتاحية محادثة",
     re.compile(r"^\s*(?:(?:بالتأكيد|بالطبع|بكل سرور|طبعاً|طبعا|أكيد|سؤال رائع|يسعدني)[^\n]{0,40}(?:!|إليك|إليكم)"
                r"[^\n]{0,60}|إليك(?:م)? (?:\S+ ){0,6}\S*:\s*$)"),
     "احذف السطر كله"),
    ("core-07", "خاتمة خدمية",
     re.compile(r"(?:آمل|أتمنى) أن يكون (?:هذا|ذلك) مفيد\S*|لا تتردد(?:ي)? في (?:التواصل|السؤال|طرح)[^.!؟\n]{0,30}"
                r"|هل (?:تريد|ترغب|تود|تودّ) (?:أن|مني أن) (?:أكتب|أضيف|أعدّل|أعدل|أقدّم|أقدم)[^؟\n]{0,40}؟?"),
     "احذف"),
    ("core-02", "إفصاح النموذج",
     re.compile(r"بصفتي (?:نموذج|مساعد|ذكاء)\S*(?: \S+){0,2}|كنموذج (?:لغوي|ذكاء)\S*|لا أملك (?:آراء|رأياً|رأيا|مشاعر)"
                r"|(?:حسب|وفق) آخر تحديث (?:لمعلوماتي|لبياناتي)|لا أستطيع تصفح الإنترنت"),
     "احذف العبارة"),
    ("core-01", "عبارة بديلة",
     re.compile(r"\[(?=[^\]\n]*[؀-ۿ])[^\]\n]{2,40}\]|\bX{3,}\b"),
     "لا تخترع قيمة؛ اطلب المعلومة من الكاتب"),
    ("core-03", "بقايا استشهاد",
     re.compile(r"【[^】\n]{0,40}】|oaicite\S*|contentReference\S*|utm_source=(?:chatgpt|openai|copilot|gemini|perplexity)\S*"),
     "احذف العلامة أو ضع مرجعاً حقيقياً"),
]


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
    core_flags = []
    for n, para in enumerate(paras, 1):
        for cid, name, rx, fix in CORE_P0:
            for m in rx.finditer(para):
                core_flags.append({"severity": "P0", "level": SEVERITY_NAME["P0"], "tier": cid, "kind": name,
                                   "paragraph": n, "text": m.group(0).strip(" ،,.؛"), "pattern": cid, "suggestion": fix})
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
    def row(f):
        sev = TIER_SEVERITY[f[0].tier]
        return {"severity": sev, "level": SEVERITY_NAME[sev], "tier": f[0].tier, "kind": TIER_NAME[f[0].tier],
                "paragraph": f[1], "text": f[2], "pattern": f[0].label, "suggestion": sugg.get(f[0].label, "")}
    return {"words": words,
            "flags": core_flags + [row(f) for f in sorted(flags, key=lambda f: (order[f[0].tier], f[1]))],
            "clarity": [row(f) for f in sorted(clarity, key=lambda f: f[1])]}


def summary(res: dict) -> str:
    n = len(res["flags"])
    parts = [f"{sum(1 for f in res['flags'] if f['severity'] == s)} {SEVERITY_NAME[s]}" for s in ("P0", "P1", "P2")]
    parts = [p for p in parts if not p.startswith("0 ")]
    return f"{n} إشارات في {res['words']} كلمة" + (": " + " · ".join(parts) if parts else "")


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
    print(summary(res) + "\n")
    for f in res["flags"]:
        print(f"  [{f['level']} · {f['kind']}] {f['text']}  ←  {f['suggestion']}")
    if res["clarity"]:
        print(f"\nوضوح (ليس دليلاً): {len(res['clarity'])}")
        for f in res["clarity"]:
            print(f"  [{f['level']}] {f['text']}  ←  {f['suggestion']}")
    print("\nإشارات لا أدلة. لا نسبة احتمال.")


if __name__ == "__main__":
    main()
