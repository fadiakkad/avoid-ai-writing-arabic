"""Render the README terminal demo from a real detector run.

    python assets/make_demo_svg.py

Runs study/detect.py on assets/demo.txt (AI-written) and assets/rewrite.txt
(the skill's rewrite of it, also shown in the README) and writes assets/demo.svg.
Re-run it whenever the phrase tables change, so the picture stays truthful.
"""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "study"))
from detect import detect, summary  # noqa: E402

W, PAD, LH = 900, 28, 26
RIGHT = W - PAD
AR = "'Noto Sans Arabic','Segoe UI','Tahoma','Arial',sans-serif"
MONO = "'Cascadia Mono','Consolas','DejaVu Sans Mono',monospace"
COLORS = {"P0": "#f85149", "P1": "#f0883e", "P2": "#58a6ff", "-": "#8b949e"}


def main() -> None:
    rows = []  # (kind, payload)
    counts = []
    for name in ("demo.txt", "rewrite.txt"):
        text = (HERE / name).read_text(encoding="utf-8")
        res = detect(text)
        counts.append(len(res["flags"]))
        body = " ".join(p.strip() for p in text.split("\n") if p.strip())
        rows.append(("cmd", f"$ python study/detect.py {name}"))
        rows += [("sample", l) for l in textwrap.wrap(body, 104)]
        rows.append(("gap", ""))
        rows.append(("head" if res["flags"] else "clean", summary(res)))
        rows += [("flag", f) for f in res["flags"]]
        rows.append(("gap", ""))
    rows.append(("foot", "إشارات لا أدلة. لا نسبة احتمال."))
    rows.append(("prompt", "$ "))

    top = 56
    H = top + LH * len(rows) + PAD
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
           f'role="img" aria-label="تشغيل أداة الفحص على فقرة عربية مكتوبة بالذكاء الاصطناعي">',
           "<style>",
           ".r{animation:show .35s ease-out both}",
           "@keyframes show{from{opacity:0;transform:translateY(4px)}to{opacity:1;transform:none}}",
           "@keyframes blink{50%{opacity:0}}",
           ".cur{animation:blink 1s step-end infinite}",
           "@media (prefers-reduced-motion: reduce){.r,.cur{animation:none}}",
           "</style>",
           f'<rect width="{W}" height="{H}" rx="10" fill="#0d1117"/>',
           '<circle cx="22" cy="20" r="6" fill="#ff5f56"/><circle cx="42" cy="20" r="6" fill="#ffbd2e"/>'
           '<circle cx="62" cy="20" r="6" fill="#27c93f"/>']
    y = top
    for i, (kind, val) in enumerate(rows):
        d = f'style="animation-delay:{0.15 * i:.2f}s"'
        if kind == "cmd":
            out.append(f'<text class="r" {d} x="{PAD}" y="{y}" font-family="{MONO}" font-size="15" fill="#e6edf3">'
                       f'<tspan fill="#3fb950">$</tspan>{escape(val[1:])}</text>')
        elif kind == "sample":
            out.append(f'<text class="r" {d} x="{RIGHT}" y="{y}" direction="rtl" font-family="{AR}" '
                       f'font-size="15" fill="#8b949e">{escape(val)}</text>')
        elif kind == "head":
            out.append(f'<text class="r" {d} x="{RIGHT}" y="{y}" direction="rtl" font-family="{AR}" '
                       f'font-size="16" font-weight="700" fill="#e6edf3">{escape(val)}</text>')
        elif kind == "clean":
            out.append(f'<text class="r" {d} x="{RIGHT}" y="{y}" direction="rtl" font-family="{AR}" '
                       f'font-size="16" font-weight="700" fill="#3fb950">{escape(val)}</text>')
        elif kind == "flag":
            c = COLORS[val["severity"]]
            out.append(f'<g class="r" {d} font-family="{AR}" font-size="15" direction="rtl">'
                       f'<text x="{RIGHT}" y="{y}" fill="{c}" font-weight="700">{escape(val["level"])}</text>'
                       f'<text x="{RIGHT - 62}" y="{y}" fill="{c}">{escape(val["kind"])}</text>'
                       f'<text x="{RIGHT - 185}" y="{y}" fill="#e6edf3">{escape(val["text"])}</text>'
                       f'<text x="{RIGHT - 420}" y="{y}" fill="#8b949e">← {escape(val["suggestion"])}</text></g>')
        elif kind == "foot":
            out.append(f'<text class="r" {d} x="{RIGHT}" y="{y}" direction="rtl" font-family="{AR}" '
                       f'font-size="15" fill="#8b949e">{escape(val)}</text>')
        elif kind == "prompt":
            out.append(f'<text class="r" {d} x="{PAD}" y="{y}" font-family="{MONO}" font-size="15" fill="#3fb950">$'
                       f'<tspan class="cur" fill="#e6edf3"> ▌</tspan></text>')
        y += LH
    out.append("</svg>")
    (HERE / "demo.svg").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"wrote {HERE / 'demo.svg'} (flags: before {counts[0]}, after {counts[1]})")


if __name__ == "__main__":
    main()
