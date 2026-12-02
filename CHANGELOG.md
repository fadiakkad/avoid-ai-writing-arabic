# Changelog

## 0.2.0 (2026-12-02)

First measured version of the MSA phrase tables.

### Study

- Corpus of 156 pre-2022 human MSA texts in five genres (news, reports, opinion, marketing, academic) from more than 20 outlets, including the human side of the ALHD dataset and Wayback Machine snapshots. The texts themselves are not published.
- AI texts from three models (GPT, DeepSeek, Claude) on 25 of the same topics.
- `study/compare.py` now compares paired topics only by default, so topic words do not pass for style (`--unpaired` restores the old behaviour).
- New: `study/generate/` (prompt list and a browser page to collect model answers without an API), `study/import_ai.py`, `study/generate/gen_openai.py`.

### Phrase tables (`references/varieties/msa/`)

- Removed from the AI-signal lists because human journalists used them more than the models: حيث، بشكل، العديد من، وبالتالي / ومن ثَمّ، بالنسبة لـ. "تجدر الإشارة / الجدير بالذكر" moved from tier 1A to 1B (clarity).
- Added, marked preliminary: hedged-balancing phrases that all three models used and human writers rarely did (غير أن، وفي المقابل، لا يعني بالضرورة، قد يؤدي إلى، ما إذا كانت، بالنظر إلى، التوازن بين، يمكن القول إن، بشأن، بدلاً من).
- New pattern `msa-13` (التوازن الحذر / hedged balancing).
- Held-out test: AUC 0.55 → 0.60; at a 10% false-positive rate on human text, 16% → 21% of AI texts flagged. Still a weak detector; the skill is for editing, not for judging authorship.

### Tools

- `study/detect.py`: command-line detector with severity (P0 critical, P1 high, P2 medium), five fixed-rule P0 checks from `core.md`, and an `--html` report for terminals that cannot render Arabic.
- `assets/demo.svg`: README demo rendered from a real detector run (`assets/make_demo_svg.py`).

### Docs

- README, LICENSE (MIT, keeping the upstream notice), this changelog.

## 0.1.0

Initial structure: `SKILL.md` with four modes (rewrite, detect, edit, structure), `references/core.md` (shared patterns core-01 to core-22, protected content, context tolerance, voice profiles), MSA variety files based on editorial judgement, the variety registry for future dialects, and the corpus-study scripts.
