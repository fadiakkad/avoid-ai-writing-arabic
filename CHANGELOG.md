# Changelog

## 0.5.0 (2026-12-03)

Rewrite mode tested end to end, then fixed where it fell short.

### Rewrite test

- 10 AI texts (2 per genre, all three models), each rewritten by the skill in a fresh session with the request "خلّي هالنص يبين مكتوب بإيد إنسان". New `study/rewrite_eval.py` compares before and after (`--dir` picks the folder of rewrites).
- With 0.4: phrase flags 2.6 → 0.2 per text, rhythm flags 0.8 → 0.3, no added numbers or Latin-script words. Gap: sentences over 40 words stayed at 14%, against 25% in human text.

### Skill

- `core-22`: five ways Arabic writers join sentences (و / ف between sentences on one subject, relative clauses, حال, cause and effect in one sentence, commas in a running description), a sound 44-word example sentence, and limits (don't join unrelated sentences; mix long with short).
- `SKILL.md` rewrite mode: a rhythm check before delivering (texts of 300+ words, not short news): if fewer than one sentence in five is over 40 words, join consecutive sentences that carry one idea, without passing about 70 words.

### Result (same 10 texts, fresh sessions)

| | before | 0.4 | 0.5 | human |
|---|---|---|---|---|
| Phrase flags per text | 2.6 | 0.2 | 0.0 | |
| Sentences over 40 words | 14% | 14% | 26% | 25% |
| Sentence length | 25 | 26 | 30 | 32 |
| Sentence-length variation | 0.36 | 0.41 | 0.44 | 0.50 |

Longest sentence across the ten rewrites: 61 words; none over 70. No rewrite added a number or Latin-script word.

## 0.4.0 (2026-12-02)

Rhythm beats word lists.

### Study

- New `study/style.py`: sentence and paragraph length and their variation, commas per sentence, sentences opening with و, questions, colons, quotes, heading-like lines, and vocabulary range (MATTR), compared per model.
- Human Arabic writers use long sentences joined by commas and و and mix long with short; the models write medium, evenly sized sentences and paragraphs. Medians over all texts of 150+ words (156 human, 128 AI): sentence length 32 vs 23 words; sentences over 40 words 25% vs 4%.
- Four features combined (long-sentence share, sentence-length variation, paragraph-length variation, MATTR), thresholds from the train split, tested on held-out texts against all 44 human test texts: AUC 0.84 (phrase lists 0.60), Claude alone 0.86 (phrase lists 0.42). At the threshold set on train humans it flags 68% of AI texts and 23% of human texts; most human false alarms are short news items.

### Skill

- `core-22` (رتابة الإيقاع) rewritten with the measured numbers, a before/after, and a rewrite rule: do not chop a sound long Arabic sentence into short ones; join consecutive sentences that carry one idea. Not applied to texts under 150 words or short news.

### Tools

- `study/detect.py` adds three rhythm checks (P2, "إيقاع") on texts of 150+ words: no long sentences, sentences of similar length, paragraphs of similar length. Each fires past the human 10th percentile. On the corpus, 72–79% of AI texts and 22% of human texts get at least one; two or more: 7–20% of AI texts, 1% of human texts. These thresholds were set on the same texts, so the held-out numbers above are the honest ones.

## 0.3.0 (2026-12-02)

Second measurement, on twice as many topics.

### Study

- AI texts for 25 more topics (50 in total) from GPT (`chat-latest`, API) and Claude (`claude-opus-5-5` via Claude Code). DeepSeek still covers 28 topics.
- `study/generate/`: topics are now scheduled in batches (`batch` column, batch selector in `collect.html`, `gen_openai.py --batch N`).

### Phrase tables (`references/varieties/msa/`)

- Confirmed on 50 topics, no longer preliminary: غير أن، وفي المقابل، بشأن، بدلاً من، ما إذا كانت، التوازن بين.
- Still preliminary: لا يعني بالضرورة، قد يؤدي إلى، بالنظر إلى. New preliminary: بقدر ما، على المدى الطويل.
- Removed: يمكن القول إن (no difference), and four words human journalists used more than the models: يُعدّ / يُعتبر، بالإضافة إلى ذلك، من خلال، فيما يتعلق بـ.

### Results

All three versions on the same held-out test (37 AI, 44 human texts):

| | 0.1 | 0.2 | 0.3 |
|---|---|---|---|
| AUC | 0.57 | 0.61 | 0.60 |
| AI texts flagged at a 10% human false-positive rate | 14% | 16% | 19% |
| Human texts with at least one flag | 45% | 43% | 39% |

Claude's texts score *below* the human texts (AUC 0.42): the phrase lists barely catch it. GPT and DeepSeek: about 0.72.

The 0.2 entry below reports 0.55 → 0.60 on its smaller test (19 AI texts); the table above re-runs every version on the larger one.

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
