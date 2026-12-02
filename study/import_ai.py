"""Move saved model answers from Downloads into corpus/ai/.

    python study/import_ai.py [--from ~/Downloads] [--dry-run]

Looks for files named <model>__<genre>__<topic>.txt (as saved by
study/generate/collect.html; browser suffixes like " (1)" are fine).

For each file:
  corpus/ai_raw/<model>/<genre>/<topic>.txt   the answer exactly as pasted
  corpus/ai/<model>/<genre>/<topic>.txt       cleaned copy used by the study

Cleaning only removes what a person would not keep when using the text:
Markdown symbols (#, **, list bullets, ---), a leading title line, and a
chatbot wrapper line at the start ("بالتأكيد! إليك ...") or end ("هل تريد ...").
The wording itself is never changed. Every removed line is printed.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import ROOT  # noqa: E402

NAME = re.compile(r"^(?P<model>[a-z0-9\-]+)__(?P<genre>[a-z]+)__(?P<topic>[a-z]\d{3})(?:__\d+)?(?:\s*\(\d+\))?\.txt$")
OPENER = re.compile(r"^(بالتأكيد|بالطبع|حسناً|حسنا|إليك|اليك|يسعدني|هذا|هذه|فيما يلي|إليكم|طبعاً|طبعا)\b.*(:|：)?\s*$")
CLOSER = re.compile(r"(هل (تريد|ترغب|تودّ|تود|تحب)|إذا (أردت|كنت ترغب|رغبت)|يمكنني (أيضاً|أيضا|كذلك)?|أخبرني|لا تتردد|أتمنى أن (يكون|يفيد|ينال))")


def clean(text: str) -> tuple[str, list[str]]:
    removed: list[str] = []
    lines = [l.rstrip() for l in text.replace("\r\n", "\n").split("\n")]
    out = []
    for l in lines:
        s = l.strip()
        if re.fullmatch(r"[-*_—=]{3,}", s):
            removed.append(s); continue
        s = re.sub(r"^#{1,6}\s*", "", s)
        s = re.sub(r"^\s*[-*•]\s+", "", s)
        s = s.replace("**", "").replace("__", "")
        out.append(s)
    paras = [p.strip() for p in re.split(r"\n\s*\n", "\n".join(out)) if p.strip()]
    # leading chatbot wrapper
    if paras and len(paras[0].split()) <= 25 and OPENER.match(paras[0]):
        removed.append(paras.pop(0))
    # leading title: short single line with no sentence-final punctuation
    if paras and "\n" not in paras[0] and len(paras[0].split()) <= 14 and not re.search(r"[.!؟?،:]$", paras[0]):
        removed.append(paras.pop(0))
    # trailing chatbot offer(s)
    while paras and len(paras[-1].split()) <= 40 and CLOSER.search(paras[-1]):
        removed.append(paras.pop())
    return "\n\n".join(paras) + "\n", removed


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--from", dest="src", type=Path, default=Path.home() / "Downloads")
    ap.add_argument("--corpus", type=Path, default=ROOT / "corpus")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    files = sorted(p for p in args.src.glob("*.txt") if NAME.match(p.name))
    if not files:
        sys.exit(f"No <model>__<genre>__<topic>.txt files in {args.src}")
    n = 0
    for p in files:
        m = NAME.match(p.name)
        model, genre, topic = m["model"], m["genre"], m["topic"]
        if not (args.corpus / "human" / genre / f"{topic}.txt").exists():
            print(f"  skip {p.name}: no human text {genre}/{topic}")
            continue
        raw = p.read_text(encoding="utf-8")
        text, removed = clean(raw)
        words = len(text.split())
        print(f"  {model:7} {genre:9} {topic}  {words:5} words" + (f"  removed: {[r[:40] for r in removed]}" if removed else ""))
        if args.dry_run:
            continue
        for base, content in (("ai_raw", raw), ("ai", text)):
            dst = args.corpus / base / model / genre / f"{topic}.txt"
            dst.parent.mkdir(parents=True, exist_ok=True)
            dst.write_text(content, encoding="utf-8")
        p.unlink()
        n += 1
    print(f"Imported {n} files." + (" (dry run)" if args.dry_run else " Next: python study/manifest.py"))


if __name__ == "__main__":
    main()
