"""Generate the AI side with the OpenAI API (one fresh request per topic).

    set OPENAI_API_KEY in your environment first (never in a file), then:
    python study/generate/gen_openai.py [--model chat-latest] [--all] [--folder gpt]

Reads study/generate/prompts.csv (the topics of --batch N, default 1; --all for every topic), sends each
prompt as a single user message with default settings, and writes:
  corpus/ai_raw/<folder>/<genre>/<topic>.txt   the answer as returned
  corpus/ai/<folder>/<genre>/<topic>.txt       cleaned the same way as import_ai.py
  corpus/ai/<folder>/_runs.csv                 requested and resolved model, date, tokens
Topics that already have a file are skipped, so the script can be re-run.
"""
from __future__ import annotations

import argparse
import csv
import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
from common import ROOT  # noqa: E402
from import_ai import clean  # noqa: E402

API = "https://api.openai.com/v1/chat/completions"


def ask(model: str, prompt: str, key: str) -> dict:
    body = json.dumps({"model": model, "messages": [{"role": "user", "content": prompt}]}).encode()
    for attempt in range(4):
        req = urllib.request.Request(API, data=body, headers={"Authorization": f"Bearer {key}",
                                                              "Content-Type": "application/json"})
        try:
            return json.load(urllib.request.urlopen(req, timeout=300))
        except urllib.error.HTTPError as e:
            msg = e.read().decode("utf-8", "replace")[:300]
            if e.code in (429, 500, 502, 503) and attempt < 3:
                time.sleep(20 * (attempt + 1)); continue
            raise SystemExit(f"HTTP {e.code}: {msg}")
        except urllib.error.URLError:
            if attempt < 3:
                time.sleep(20); continue
            raise


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--model", default="chat-latest")
    ap.add_argument("--folder", default="gpt")
    ap.add_argument("--batch", default="1", help="batch number(s) from prompts.csv, e.g. 2 or 1,2")
    ap.add_argument("--all", action="store_true", help="all topics, ignoring --batch")
    args = ap.parse_args()
    key = os.environ.get("OPENAI_API_KEY")
    if not key:
        sys.exit("Set OPENAI_API_KEY in your environment first.")

    rows = list(csv.DictReader(open(HERE / "prompts.csv", encoding="utf-8")))
    if not args.all:
        wanted = set(args.batch.split(","))
        rows = [r for r in rows if r["batch"] in wanted]
    corpus = ROOT / "corpus"
    runs = corpus / "ai" / args.folder / "_runs.csv"
    runs.parent.mkdir(parents=True, exist_ok=True)
    new_log = not runs.exists()
    with open(runs, "a", encoding="utf-8", newline="") as logf:
        log = csv.writer(logf)
        if new_log:
            log.writerow(["topic", "genre", "requested_model", "resolved_model", "date", "prompt_tokens", "completion_tokens", "words"])
        done = 0
        for r in rows:
            out = corpus / "ai" / args.folder / r["genre"] / f"{r['topic']}.txt"
            if out.exists():
                continue
            res = ask(args.model, r["prompt"], key)
            raw = res["choices"][0]["message"]["content"]
            text, removed = clean(raw)
            for base, content in (("ai_raw", raw), ("ai", text)):
                p = corpus / base / args.folder / r["genre"] / f"{r['topic']}.txt"
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text(content, encoding="utf-8")
            u = res.get("usage", {})
            words = len(text.split())
            log.writerow([r["topic"], r["genre"], args.model, res.get("model", ""), dt.date.today().isoformat(),
                          u.get("prompt_tokens", ""), u.get("completion_tokens", ""), words])
            logf.flush()
            done += 1
            print(f"  {r['topic']} {r['genre']:9} {res.get('model', '')}  {words} words (asked {r['words']})"
                  + (f"  removed: {[x[:35] for x in removed]}" if removed else ""), flush=True)
    print(f"Done: {done} new files in corpus/ai/{args.folder}/")


if __name__ == "__main__":
    main()
