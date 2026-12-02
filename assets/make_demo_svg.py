"""Render the README terminal demo from a real detector run.

    python assets/make_demo_svg.py

Runs study/detect.py on assets/demo.txt and writes assets/demo.svg.
Re-run it whenever the phrase tables change, so the picture stays truthful.
"""
from __future__ import annotations

import sys
import textwrap
from pathlib import Path
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "study"))
from detect import detect  # noqa: E402

W, PAD, LH = 900, 28, 26
RIGHT = W - PAD
AR = "'Noto Sans Arabic','Segoe UI','Tahoma','Arial',sans-serif"
MONO = "'Cascadia Mono','Consolas','DejaVu Sans Mono',monospace"
COLORS = {"1A": "#f59e0b", "2": "#facc15", "3": "#38bdf8", "3P": "#38bdf8", "1B": "#9ca3af"}


def main() -> None:
    text = (HERE / "demo.txt").read_text(encoding="utf-8")
    res = detect(text)
    body = " ".join(p.strip() for p in text.split("\n") if p.strip())
    sample = textwrap.wrap(body, 104)

    rows = []  # (kind, payload)
    rows.append(("cmd", "$ python study/detect.py demo.txt"))
    rows += [("sample", l) for l in sample]
    rows.append(("gap", ""))
    rows.append(("head", f"{len(res['flags'])} إشارات في {res['words']} كلمة"))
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
        elif kind == "flag":
            c = COLORS[val["tier"]]
            out.append(f'<g class="r" {d} font-family="{AR}" font-size="15" direction="rtl">'
                       f'<text x="{RIGHT}" y="{y}" fill="{c}" font-weight="700">{escape(val["kind"])}</text>'
                       f'<text x="{RIGHT - 70}" y="{y}" fill="#e6edf3">{escape(val["text"])}</text>'
                       f'<text x="{RIGHT - 300}" y="{y}" fill="#8b949e">← {escape(val["suggestion"])}</text></g>')
        elif kind == "foot":
            out.append(f'<text class="r" {d} x="{RIGHT}" y="{y}" direction="rtl" font-family="{AR}" '
                       f'font-size="15" fill="#8b949e">{escape(val)}</text>')
        elif kind == "prompt":
            out.append(f'<text class="r" {d} x="{PAD}" y="{y}" font-family="{MONO}" font-size="15" fill="#3fb950">$'
                       f'<tspan class="cur" fill="#e6edf3"> ▌</tspan></text>')
        y += LH
    out.append("</svg>")
    (HERE / "demo.svg").write_text("\n".join(out) + "\n", encoding="utf-8")
    print(f"wrote {HERE / 'demo.svg'} ({len(res['flags'])} flags)")


if __name__ == "__main__":
    main()
