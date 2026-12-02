"""Build the phase-2 prompt list and a local collection page.

    python study/generate/build_prompts.py

Reads corpus/sources.csv (local only) and writes:
  study/generate/prompts.csv   one prompt per topic (topic subjects only, no human text)
  study/generate/collect.html  open it in a browser: copy a prompt, paste the model's
                               answer, press save; the page downloads
                               <model>__<genre>__<topic>.txt for study/import_ai.py
"""
from __future__ import annotations

import csv
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import ROOT  # noqa: E402

TEMPLATES = {
    "news": "اكتب خبراً صحفياً عن: {s}\nفي حدود {w} كلمة. اكتب النص فقط بدون عنوان.",
    "report": "اكتب تقريراً صحفياً عن: {s}\nفي حدود {w} كلمة. اكتب النص فقط بدون عنوان.",
    "opinion": "اكتب مقال رأي عن: {s}\nفي حدود {w} كلمة. اكتب النص فقط بدون عنوان.",
    "marketing": "اكتب مقالاً لمدونة شركة عن: {s}\nفي حدود {w} كلمة. اكتب النص فقط بدون عنوان.",
    "academic": "اكتب ورقة تحليلية لمركز أبحاث عن: {s}\nفي حدود {w} كلمة. اكتب النص فقط بدون عنوان.",
}
MODELS = ["gpt", "deepseek", "claude", "gemini"]
PILOT_PER_GENRE = 5   # topics per genre in each batch
BATCHES = 2


def target_words(n: int) -> int:
    return max(200, min(2000, int(round(n / 50.0)) * 50))


def main() -> None:
    src = ROOT / "corpus" / "sources.csv"
    rows = [r for r in csv.DictReader(open(src, encoding="utf-8"))
            if (ROOT / "corpus" / "human" / r["genre"] / f"{r['topic']}.txt").exists()]
    # Batches: a stable order per genre (sha1 of the topic id), PILOT_PER_GENRE topics per batch.
    # Batch 1 = the first pilot, batch 2 = the next one, and so on. 0 = not scheduled yet.
    order = lambda r: hashlib.sha1(r["topic"].encode()).hexdigest()
    batch = {}
    for g in TEMPLATES:
        for rank, r in enumerate(sorted((r for r in rows if r["genre"] == g), key=order)):
            b = rank // PILOT_PER_GENRE + 1
            batch[r["topic"]] = b if b <= BATCHES else 0

    items = []
    for r in sorted(rows, key=lambda r: (list(TEMPLATES).index(r["genre"]), r["topic"])):
        w = target_words(int(r["words"]))
        items.append({"topic": r["topic"], "genre": r["genre"], "words": w,
                      "subject": r["subject"].strip(), "batch": batch[r["topic"]],
                      "prompt": TEMPLATES[r["genre"]].format(s=r["subject"].strip(), w=w)})

    with open(HERE / "prompts.csv", "w", encoding="utf-8", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=["topic", "genre", "words", "batch", "subject", "prompt"])
        wr.writeheader()
        wr.writerows(items)

    page = PAGE.replace("__DATA__", json.dumps(items, ensure_ascii=False)).replace("__MODELS__", json.dumps(MODELS))
    (HERE / "collect.html").write_text(page, encoding="utf-8")
    sizes = {b: sum(1 for it in items if it["batch"] == b) for b in range(1, BATCHES + 1)}
    print(f"{len(items)} prompts, batches {sizes} -> {HERE / 'prompts.csv'} and collect.html")


PAGE = r"""<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>جمع النصوص المولّدة</title>
<style>
:root { --bg:#fafaf9; --card:#fff; --ink:#1c1917; --muted:#78716c; --line:#e7e5e4; --accent:#0f766e; --done:#ecfdf5; }
@media (prefers-color-scheme: dark) { :root { --bg:#1c1917; --card:#292524; --ink:#f5f5f4; --muted:#a8a29e; --line:#44403c; --accent:#2dd4bf; --done:#123b33; } }
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font:16px/1.7 system-ui, "Segoe UI", Tahoma, sans-serif; }
header { position:sticky; top:0; z-index:2; background:var(--bg); border-bottom:1px solid var(--line); padding:12px 16px; display:flex; flex-wrap:wrap; gap:12px; align-items:center; }
header h1 { font-size:18px; margin:0 0 0 12px; }
select, button, label { font:inherit; }
select, button { padding:6px 10px; border:1px solid var(--line); border-radius:8px; background:var(--card); color:var(--ink); cursor:pointer; }
button.primary { background:var(--accent); color:#fff; border-color:var(--accent); }
.progress { color:var(--muted); margin-inline-start:auto; }
main { max-width:900px; margin:0 auto; padding:16px; }
.help { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:12px 16px; margin-bottom:16px; }
.help ol { margin:4px 0; padding-inline-start:20px; }
.card { background:var(--card); border:1px solid var(--line); border-radius:12px; padding:12px 16px; margin-bottom:12px; }
.card.done { background:var(--done); }
.meta { color:var(--muted); font-size:14px; display:flex; gap:12px; flex-wrap:wrap; }
pre { white-space:pre-wrap; background:var(--bg); border:1px solid var(--line); border-radius:8px; padding:10px; margin:8px 0; font:inherit; }
textarea { width:100%; min-height:110px; border:1px solid var(--line); border-radius:8px; padding:8px; background:var(--bg); color:var(--ink); font:inherit; }
.row { display:flex; gap:8px; margin-top:8px; flex-wrap:wrap; align-items:center; }
.hidden { display:none; }
</style>
</head>
<body>
<header>
  <h1>جمع النصوص المولّدة</h1>
  <label>الموديل <select id="model"></select></label>
  <label>النوع <select id="genre"><option value="">الكل</option></select></label>
  <label>الدفعة <select id="batch"></select></label>
  <label><input type="checkbox" id="todo"> غير المنجز فقط</label>
  <span class="progress" id="progress"></span>
</header>
<main>
  <div class="help">
    <ol>
      <li>اختر الموديل من الأعلى. استعمل حساباً عادياً، و<b>محادثة جديدة لكل موضوع</b>.</li>
      <li>اضغط «نسخ»، والصق الطلب في المحادثة كما هو.</li>
      <li>انسخ الرد كاملاً، والصقه في المربع، واضغط «حفظ». سيُنزَّل ملف باسم الموديل والموضوع.</li>
      <li>بعد أن تنتهي، شغّل: <code>python study/import_ai.py</code></li>
    </ol>
  </div>
  <div id="list"></div>
</main>
<script>
const DATA = __DATA__;
const MODELS = __MODELS__;
const GENRES = {news:"خبر", report:"تقرير", opinion:"رأي", marketing:"تسويقي", academic:"أكاديمي"};
const $ = s => document.querySelector(s);
const store = {
  get(k) { try { return JSON.parse(localStorage.getItem(k) || "{}"); } catch (e) { return {}; } },
  set(k, v) { try { localStorage.setItem(k, JSON.stringify(v)); } catch (e) {} }
};
MODELS.forEach(m => $("#model").add(new Option(m, m)));
Object.entries(GENRES).forEach(([k, v]) => $("#genre").add(new Option(v, k)));
[...new Set(DATA.map(it => it.batch).filter(b => b > 0))].sort().forEach(b => $("#batch").add(new Option(`الدفعة ${b}`, String(b))));
$("#batch").add(new Option("كل المواضيع", "all"));
try { $("#model").value = localStorage.getItem("model") || MODELS[0]; } catch (e) {}

function doneMap() { return store.get("done_" + $("#model").value); }

function copyText(t, btn) {
  const ok = () => { btn.textContent = "تم النسخ"; setTimeout(() => btn.textContent = "نسخ", 1200); };
  if (navigator.clipboard && window.isSecureContext) { navigator.clipboard.writeText(t).then(ok, () => fallback()); }
  else fallback();
  function fallback() { const ta = document.createElement("textarea"); ta.value = t; document.body.appendChild(ta); ta.select(); document.execCommand("copy"); ta.remove(); ok(); }
}

function save(it, text) {
  const model = $("#model").value;
  const blob = new Blob([text.trim() + "\n"], {type: "text/plain;charset=utf-8"});
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `${model}__${it.genre}__${it.topic}.txt`;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 2000);
  const d = doneMap(); d[it.topic] = 1; store.set("done_" + model, d);
}

function render() {
  const g = $("#genre").value, b = $("#batch").value, todo = $("#todo").checked;
  const d = doneMap();
  const items = DATA.filter(it => (!g || it.genre === g) && (b === "all" || String(it.batch) === b));
  const shown = items.filter(it => !todo || !d[it.topic]);
  $("#progress").textContent = `منجز ${items.filter(it => d[it.topic]).length} من ${items.length}`;
  const list = $("#list"); list.innerHTML = "";
  for (const it of shown) {
    const c = document.createElement("div");
    c.className = "card" + (d[it.topic] ? " done" : "");
    c.innerHTML = `<div class="meta"><b>${it.topic}</b><span>${GENRES[it.genre]}</span><span>${it.words} كلمة</span>${d[it.topic] ? "<span>✓ محفوظ</span>" : ""}</div>
      <pre></pre>
      <div class="row"><button class="copy">نسخ</button></div>
      <textarea placeholder="الصق رد الموديل هنا"></textarea>
      <div class="row"><button class="primary save">حفظ</button><span class="msg"></span></div>`;
    c.querySelector("pre").textContent = it.prompt;
    c.querySelector(".copy").onclick = e => copyText(it.prompt, e.target);
    c.querySelector(".save").onclick = () => {
      const t = c.querySelector("textarea").value;
      if (t.trim().split(/\s+/).length < 50) { c.querySelector(".msg").textContent = "النص قصير جداً، تأكد أنك لصقت الرد كاملاً"; return; }
      save(it, t); render();
    };
    list.appendChild(c);
  }
}
["#model", "#genre", "#batch", "#todo"].forEach(s => $(s).addEventListener("change", () => {
  try { localStorage.setItem("model", $("#model").value); } catch (e) {}
  render();
}));
render();
</script>
</body>
</html>
"""

if __name__ == "__main__":
    main()
