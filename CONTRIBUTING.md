# Contributing

Thanks for helping. The most useful thing you can do is read the skill's output as an Arabic reader and tell us where it is wrong.

## Ways to help

1. **Report a false positive.** The detector or the skill flagged a phrase in text a person wrote. Open an issue with the "False positive" template.
2. **Report a missed pattern.** An AI text has a habit we don't catch. Use the "Missed pattern" template.
3. **Report a bad rewrite.** The rewrite changed the meaning, added a fact, or reads worse than the original. Use the "Bad rewrite" template.
4. **Add a dialect.** Follow `references/varieties/README.md`. Open an issue first so we can agree on the source texts.

## Rules for changes to the phrase tables

- A phrase goes into `references/varieties/msa/phrases.md` only with numbers: how often AI texts use it against pre-2022 human texts on the same topics (`study/compare.py`). Editorial judgement alone is fine for an issue, not for a merge.
- If human writers use a phrase as much as the models, it does not belong in the tables, however "AI-sounding" it feels.
- Keep `study/patterns/msa.tsv` in step with `phrases.md`.

## Texts and copyright

- Do not commit human texts. `corpus/` is ignored on purpose: the texts belong to their publishers.
- In issues, quote only the sentence that matters, and link the source.
- Human texts for the study must be published before 2022, with a URL (an archived copy is fine).

## Pull requests

- One change per pull request.
- Say what you measured, or why no measurement is needed.
- Add a line to `CHANGELOG.md` under an "Unreleased" heading.

---

<div dir="rtl">

## المساهمة

أنفع ما تقدّمه أن تقرأ مخرجات المهارة كقارئ عربي وتخبرنا أين تخطئ.

- **إنذار خاطئ:** علّمت الأداة عبارة في نص كتبه إنسان.
- **نمط فائت:** في نص آلي عادة لا نلتقطها.
- **إعادة كتابة سيئة:** غيّرت المعنى، أو أضافت معلومة، أو صار النص أسوأ.
- **لهجة جديدة:** اتبع `references/varieties/README.md`، وافتح نقاشاً قبل البدء.

لا تُضاف عبارة إلى الجداول إلا بأرقام من المقارنة بنصوص بشرية من قبل 2022. ولا ترفع نصوصاً بشرية كاملة إلى المستودع: اقتبس الجملة المعنية وضع الرابط.

</div>
