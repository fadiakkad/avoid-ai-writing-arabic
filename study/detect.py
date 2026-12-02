"""Flag AI-writing patterns in an Arabic (MSA) text, with the suggested fix.

    python study/detect.py draft.txt              # print to the terminal
    python study/detect.py draft.txt --html       # open a report in the browser
    python study/detect.py draft.txt --json

Most terminals (including the VS Code terminal on Windows) cannot shape Arabic:
letters come out disconnected and reversed. Use --html to read the results.

Severity follows SKILL.md: P0 critical (حرجة), P1 high (عالية), P2 medium (متوسطة).
P0 checks are the fixed-rule tool fingerprints and chatbot residue from
references/core.md (core-01, 02, 03, 06, 07). The rest uses study/patterns/msa.tsv
and the counting rules in references/varieties/msa/phrases.md:
  1A  every match
  2   only when a paragraph has 2+ tier-2 matches
  3   a word at max(3, floor(words * 0.03)) uses or more
  3P  a phrase used 2+ times, or 3+ distinct phrases
  1B  listed separately as clarity edits (not evidence)

The skill itself also checks structure, rhythm and context that rules cannot
see. This gives signals, not proof, and deliberately prints no probability or score.
"""
from __future__ import annotations

import argparse
import html
import json
import re
import sys
import unicodedata
import webbrowser
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import PARAGRAPH_SPLIT, ROOT, load_patterns, norm_chars  # noqa: E402
from style import features as style_features  # noqa: E402

# Rhythm reference (core-22), from all corpus texts of 150+ words: 156 human, 128 AI (study/style.py).
# A check fires when the text is past the human 10th percentile toward the AI side.
RHYTHM_MIN_WORDS = 150
RHYTHM = [
    # feature, threshold (fires when value < threshold), name, human typical, AI typical, suggestion
    ("long_sent_share", 0.05, "لا جمل طويلة", "25% من الجمل فوق 40 كلمة", "4%",
     "إن كانت جمل متتالية فكرة واحدة، فصِلها بالفاصلة أو الواو أو الفاء"),
    ("sent_len_cv", 0.29, "جمل متقاربة الطول", "تنوّع 0.50", "0.37",
     "اخلط القصير بالطويل: جملة قصيرة للنقطة المهمة، وطويلة للشرح"),
    ("para_len_cv", 0.15, "فقرات متساوية الطول", "تنوّع 0.44", "0.24",
     "اجعل طول الفقرة تابعاً للفكرة: ادمج القصيرة أو قسّم الطويلة"),
]

PATTERNS = ROOT / "study" / "patterns" / "msa.tsv"
PHRASES = ROOT / "references" / "varieties" / "msa" / "phrases.md"
TIER_NAME = {"1A": "علامة", "2": "تكدّس", "3": "إفراط", "3P": "تكرار", "1B": "وضوح"}
TIER_SEVERITY = {"1A": "P1", "2": "P2", "3": "P2", "3P": "P2", "1B": "-"}
SEVERITY_NAME = {"P0": "حرجة", "P1": "عالية", "P2": "متوسطة", "-": "وضوح"}
SEV_ORDER = {"P0": 0, "P1": 1, "P2": 2, "-": 3}

# P0 tool fingerprints and chatbot residue from references/core.md that a fixed rule can catch.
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
     re.compile(r"\[(?=[^\]\n]*[؀-ۿ])[^\]\n]{2,40}\](?!\()|\bX{3,}\b"),   # not a Markdown link [text](url)
     "لا تخترع قيمة؛ اطلب المعلومة من الكاتب"),
    ("core-03", "بقايا استشهاد",
     re.compile(r"【[^】\n]{0,40}】|oaicite\S*|contentReference\S*|utm_source=(?:chatgpt|openai|copilot|gemini|perplexity)\S*"),
     "احذف العلامة أو ضع مرجعاً حقيقياً"),
]

# A token is letters/digits plus any diacritics or tatweel inside it.
TOKEN = re.compile(r"(?:[^\W_]|[ً-ٰٟـ])+")


def suggestions(md: Path) -> dict[str, str]:
    out = {}
    for line in md.read_text(encoding="utf-8").splitlines():
        if line.startswith("|"):
            cells = [c.strip() for c in line.strip("|").split("|")]
            if len(cells) >= 2:
                out[cells[0]] = cells[1]
    return out


def tokenize(para: str):
    """Tokens with their spans in `para`, and the normalized text the patterns run on."""
    toks = [(m.group(0), m.span()) for m in TOKEN.finditer(para)]
    toks = [(t, sp, norm_chars(t).lower()) for t, sp in toks]
    toks = [x for x in toks if x[2]]
    starts, pos = [], 0
    for _, _, n in toks:
        starts.append(pos)
        pos += len(n) + 1
    return toks, " ".join(n for _, _, n in toks), starts


def detect(text: str) -> dict:
    pats = load_patterns(PATTERNS)
    sugg = suggestions(PHRASES)
    text = unicodedata.normalize("NFKC", text)
    paras = [p for p in PARAGRAPH_SPLIT.split(text) if p.strip()]
    flags, clarity = [], []

    def add(dest, sev, tier, kind, n, para, span, pattern, fix):
        dest.append({"severity": sev, "level": SEVERITY_NAME[sev], "tier": tier, "kind": kind, "paragraph": n,
                     "text": para[span[0]:span[1]].strip(" ،,.؛"), "span": list(span), "pattern": pattern,
                     "suggestion": fix})

    words = 0
    hits = defaultdict(list)                 # pattern -> [(paragraph no., span)]
    for n, para in enumerate(paras, 1):
        for cid, name, rx, fix in CORE_P0:
            for m in rx.finditer(para):
                add(flags, "P0", cid, name, n, para, m.span(), cid, fix)
        toks, normed, starts = tokenize(para)
        words += len(toks)
        t2, taken = [], []
        for p in sorted(pats, key=lambda p: p.tier != "1A"):          # 1A first
            for m in p.rx.finditer(normed):
                a = m.start() + (1 if normed[m.start():m.start() + 1] == " " else 0)
                if p.tier != "1A" and any(a < e and m.end() > b for b, e in taken):
                    continue                                          # already reported as 1A
                if p.tier == "1A":
                    taken.append((a, m.end()))
                i = max(k for k, s in enumerate(starts) if s <= a)
                j = max(k for k, s in enumerate(starts) if s < m.end())
                span = (toks[i][1][0], toks[j][1][1])
                hits[p].append((n, span))
                if p.tier == "1A":
                    add(flags, "P1", p.tier, TIER_NAME[p.tier], n, para, span, p.label, sugg.get(p.label, ""))
                elif p.tier == "1B":
                    add(clarity, "-", p.tier, TIER_NAME[p.tier], n, para, span, p.label, sugg.get(p.label, ""))
                elif p.tier == "2":
                    t2.append((p, n, span))
        if len(t2) >= 2:
            for p, n2, span in t2:
                add(flags, "P2", p.tier, TIER_NAME[p.tier], n2, para, span, p.label, sugg.get(p.label, ""))

    def add_all(p, hs):
        for n, span in hs:
            add(flags, "P2", p.tier, TIER_NAME[p.tier], n, paras[n - 1], span, p.label, sugg.get(p.label, ""))

    density_min = max(3, int(words * 0.03))
    for p, hs in hits.items():
        if p.tier == "3" and len(hs) >= density_min:
            add_all(p, hs)
    t3p = {p: hs for p, hs in hits.items() if p.tier == "3P"}
    rep = {p: hs for p, hs in t3p.items() if len(hs) >= 2}
    for p, hs in (rep or (t3p if len(t3p) >= 3 else {})).items():
        add_all(p, hs)

    rhythm = {}
    if words >= RHYTHM_MIN_WORDS:
        st = style_features(text)
        n_body = sum(1 for p in paras if len(p.split()) >= 8)
        for feat, thr, name, human, ai, fix in RHYTHM:
            val = st[feat]
            fired = val < thr and not (feat == "para_len_cv" and n_body < 4)
            rhythm[feat] = {"name": name, "value": round(val, 2), "threshold": thr, "fired": fired,
                            "human": human, "ai": ai}
            if fired:
                flags.append({"severity": "P2", "level": SEVERITY_NAME["P2"], "tier": "core-22", "kind": "إيقاع",
                              "paragraph": 0, "text": name, "span": None, "pattern": "core-22",
                              "suggestion": fix})
        rhythm["_stats"] = {"sentence_mean_words": round(st["sent_len_mean"], 1),
                            "long_sentence_share": round(st["long_sent_share"], 2)}

    pos = lambda f: f["span"][0] if f["span"] else -1
    flags.sort(key=lambda f: (SEV_ORDER[f["severity"]], f["paragraph"], pos(f)))
    clarity.sort(key=lambda f: (f["paragraph"], pos(f)))
    return {"words": words, "paragraphs": paras, "flags": flags, "clarity": clarity, "rhythm": rhythm}


def summary(res: dict) -> str:
    n = len(res["flags"])
    parts = [f"{sum(1 for f in res['flags'] if f['severity'] == s)} {SEVERITY_NAME[s]}" for s in ("P0", "P1", "P2")]
    parts = [p for p in parts if not p.startswith("0 ")]
    return f"{n} إشارات في {res['words']} كلمة" + (": " + " · ".join(parts) if parts else "")


HTML_PAGE = """<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>تقرير الفحص</title>
<style>
:root {{ --bg:#fafaf9; --card:#fff; --ink:#1c1917; --muted:#78716c; --line:#e7e5e4;
  --p0:#dc2626; --p1:#ea580c; --p2:#2563eb; --cl:#78716c; --p0bg:#fee2e2; --p1bg:#ffedd5; --p2bg:#dbeafe; --clbg:#f5f5f4; }}
@media (prefers-color-scheme: dark) {{ :root {{ --bg:#1c1917; --card:#292524; --ink:#f5f5f4; --muted:#a8a29e; --line:#44403c;
  --p0:#f87171; --p1:#fb923c; --p2:#60a5fa; --cl:#a8a29e; --p0bg:#450a0a; --p1bg:#431407; --p2bg:#172554; --clbg:#292524; }} }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--ink); font:17px/1.9 "Segoe UI", Tahoma, "Noto Sans Arabic", sans-serif; }}
main {{ max-width:880px; margin:0 auto; padding:24px 16px; }}
h1 {{ font-size:22px; margin:0 0 4px; }} h2 {{ font-size:18px; margin:28px 0 8px; }}
.sum {{ color:var(--muted); margin-bottom:16px; }}
.card {{ background:var(--card); border:1px solid var(--line); border-radius:12px; padding:16px 20px; }}
.text p {{ margin:0 0 12px; }}
mark {{ border-radius:4px; padding:1px 2px; color:inherit; }}
mark.P0 {{ background:var(--p0bg); box-shadow:inset 0 -2px var(--p0); }}
mark.P1 {{ background:var(--p1bg); box-shadow:inset 0 -2px var(--p1); }}
mark.P2 {{ background:var(--p2bg); box-shadow:inset 0 -2px var(--p2); }}
mark.cl {{ background:var(--clbg); box-shadow:inset 0 -2px var(--cl); }}
table {{ width:100%; border-collapse:collapse; background:var(--card); border:1px solid var(--line); border-radius:12px; overflow:hidden; }}
th, td {{ text-align:right; padding:8px 12px; border-bottom:1px solid var(--line); vertical-align:top; }}
th {{ color:var(--muted); font-weight:600; font-size:14px; }}
.lv {{ font-weight:700; white-space:nowrap; }} .lv.P0 {{ color:var(--p0); }} .lv.P1 {{ color:var(--p1); }} .lv.P2 {{ color:var(--p2); }} .lv.cl {{ color:var(--cl); }}
.fix {{ color:var(--muted); }}
.note {{ color:var(--muted); font-size:14px; margin-top:24px; }}
</style></head><body><main>
<h1>تقرير الفحص</h1>
<div class="sum">{summary}</div>
<div class="card text">{text}</div>
{table}
{clarity}
<p class="note">إشارات لا أدلة. لا نسبة احتمال. الأداة تغطي جداول العبارات وبعض الأنماط الحرجة فقط؛ المهارة نفسها تفحص البنية والإيقاع والسياق.</p>
</main></body></html>
"""


def render_html(res: dict) -> str:
    marks = defaultdict(list)                       # paragraph -> [(start, end, css, title)]
    for f in res["flags"] + res["clarity"]:
        if not f["span"]:
            continue                                # whole-text checks (rhythm) have no span
        css = "cl" if f["severity"] == "-" else f["severity"]
        marks[f["paragraph"]].append((f["span"][0], f["span"][1], css, f"{f['level']} · {f['kind']}: {f['suggestion']}"))
    paras = []
    for n, para in enumerate(res["paragraphs"], 1):
        out, pos = [], 0
        ms = sorted(marks[n], key=lambda m: (m[0], -m[1]))
        for a, b, css, title in ms:
            if a < pos:
                continue                            # overlaps an earlier mark
            out.append(html.escape(para[pos:a]))
            out.append(f'<mark class="{css}" title="{html.escape(title)}">{html.escape(para[a:b])}</mark>')
            pos = b
        out.append(html.escape(para[pos:]))
        paras.append("<p>" + "".join(out) + "</p>")

    def rows(items):
        return "".join(
            f'<tr><td class="lv {"cl" if f["severity"] == "-" else f["severity"]}">{html.escape(f["level"])}</td>'
            f'<td>{html.escape(f["kind"])}</td><td>{html.escape(f["text"])}</td>'
            f'<td class="fix">{html.escape(f["suggestion"])}</td></tr>' for f in items)
    head = "<tr><th>الخطورة</th><th>النوع</th><th>العبارة</th><th>الاقتراح</th></tr>"
    table = f"<h2>الإشارات</h2><table>{head}{rows(res['flags'])}</table>" if res["flags"] else ""
    clarity = (f"<h2>وضوح (ليس دليلاً)</h2><table>{head}{rows(res['clarity'])}</table>" if res["clarity"] else "")
    rh = {k: v for k, v in res.get("rhythm", {}).items() if not k.startswith("_")}
    if rh:
        rrows = "".join(
            f'<tr><td>{html.escape(v["name"])}</td><td class="lv {"P2" if v["fired"] else ""}">'
            f'{"نعم" if v["fired"] else "لا"} ({v["value"]})</td><td class="fix">{html.escape(v["human"])}</td>'
            f'<td class="fix">{html.escape(v["ai"])}</td></tr>' for v in rh.values())
        st = res["rhythm"]["_stats"]
        clarity += (f"<h2>الإيقاع (core-22)</h2><p class='sum'>متوسط الجملة {st['sentence_mean_words']} كلمة. "
                    f"الجمل فوق 40 كلمة: {round(100 * st['long_sentence_share'])}%.</p><table>"
                    "<tr><th>الفحص</th><th>في هذا النص</th><th>عند البشر عادةً</th><th>عند النماذج عادةً</th></tr>"
                    f"{rrows}</table>")
    return HTML_PAGE.format(summary=html.escape(summary(res)), text="".join(paras), table=table, clarity=clarity)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("file", nargs="?", type=Path)
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--html", nargs="?", const="", metavar="OUT",
                    help="write an HTML report (default: <file>.report.html) and open it")
    ap.add_argument("--no-open", action="store_true", help="with --html, do not open the browser")
    args = ap.parse_args()
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    text = args.file.read_text(encoding="utf-8") if args.file else sys.stdin.read()
    res = detect(text)
    if args.json:
        res = {k: v for k, v in res.items() if k != "paragraphs"}
        res["rhythm"].pop("_stats", None) if res.get("rhythm") else None
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return
    if args.html is not None:
        out = Path(args.html) if args.html else (
            args.file.with_suffix(".report.html") if args.file else Path("detect-report.html"))
        out.write_text(render_html(res), encoding="utf-8")
        print(f"{summary(res)}\nReport: {out.resolve()}")
        if not args.no_open:
            webbrowser.open(out.resolve().as_uri())
        return
    print(summary(res) + "\n")
    for f in res["flags"]:
        print(f"  [{f['level']} · {f['kind']}] {f['text']}  ←  {f['suggestion']}")
    if res["clarity"]:
        print(f"\nوضوح (ليس دليلاً): {len(res['clarity'])}")
        for f in res["clarity"]:
            print(f"  [{f['level']}] {f['text']}  ←  {f['suggestion']}")
    st = res.get("rhythm", {}).get("_stats")
    if st:
        print(f"\nالإيقاع: متوسط الجملة {st['sentence_mean_words']} كلمة (البشر 32، النماذج 23)، "
              f"والجمل فوق 40 كلمة {round(100 * st['long_sentence_share'])}% (البشر 25%، النماذج 4%).")
    print("\nإشارات لا أدلة. لا نسبة احتمال.")
    if sys.stdout.isatty():
        print("\nTip: if the Arabic above looks broken, run again with --html to read it in the browser.")


if __name__ == "__main__":
    main()
