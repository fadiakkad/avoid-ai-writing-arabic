"""Shared helpers for the corpus study: Arabic normalization, light clitic
stripping, segmentation, manifest loading, pattern files, and scoring.

Standard library only (Python 3.9+).
"""
from __future__ import annotations

import csv
import math
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# --- normalization -----------------------------------------------------------

TASHKEEL = re.compile("[ؐ-ًؚ-ٰٟۖ-ۭ]")
TATWEEL = "ـ"
ALEF_FORMS = re.compile("[أإآٱ]")  # أ إ آ ٱ
NON_WORD = re.compile(r"[\W_]+")
# Sentence / clause boundaries. n-grams never cross these.
SEGMENT_SPLIT = re.compile(r"[.!?؟؛،,;:\n\r۔…()\[\]{}\"«»“”]+")
PARAGRAPH_SPLIT = re.compile(r"\n\s*\n|\r\n\s*\r\n|\n")


def norm_chars(s: str) -> str:
    """Character-level normalization only. Safe to apply to regex source."""
    s = TASHKEEL.sub("", s).replace(TATWEEL, "")
    s = ALEF_FORMS.sub("ا", s)          # -> ا
    s = s.replace("ى", "ي")        # ى -> ي
    s = s.replace("ة", "ه")        # ة -> ه
    return s


def normalize(text: str) -> str:
    """Full normalization: NFKC, chars, lowercase Latin, punctuation -> space."""
    text = unicodedata.normalize("NFKC", text)
    text = norm_chars(text).lower()
    return " ".join(NON_WORD.sub(" ", text).split())


# --- light clitic stripping (after Larkey et al. light10, prefixes only) -----

_ARTICLES = ("بال", "كال", "لل", "ال")  # بال كال لل ال
_KEEP = {norm_chars(w) for w in (
    "الله", "لله", "الذي", "التي", "الذين", "اللذان", "اللتان", "اللاتي", "اللواتي", "الآن",
)}


def light_key(tok: str) -> str:
    """Counting key for a normalized token: strips و / ف and the article.

    وبالتالي، بالتالي، فبالتالي -> تالي. Over-merging is consistent across
    both corpora, so it does not bias the comparison. Surface forms are kept
    separately for display.
    """
    t = tok
    if t in _KEEP:
        return t
    if len(t) > 3 and t[0] == "و":                       # و
        t = t[1:]
    elif len(t) > 3 and t[0] == "ف" and t[1:].startswith(_ARTICLES):  # ف + article
        t = t[1:]
    if t in _KEEP:
        return t
    for p in _ARTICLES:
        if t.startswith(p) and len(t) - len(p) >= 2:
            return t[len(p):]
    return t


def segments(text: str) -> list[list[tuple[str, str]]]:
    """Split raw text into clauses; return [(surface, key), ...] per clause."""
    out = []
    for seg in SEGMENT_SPLIT.split(text):
        toks = normalize(seg).split()
        if toks:
            out.append([(t, light_key(t)) for t in toks])
    return out


def paragraphs(text: str) -> list[str]:
    """Raw text -> list of normalized paragraphs (non-empty)."""
    return [p for p in (normalize(x) for x in PARAGRAPH_SPLIT.split(text)) if p]


# --- manifest ----------------------------------------------------------------

MANIFEST_FIELDS = ["path", "group", "model", "genre", "topic", "split"]


def load_manifest(path: Path, split: str | None = None) -> list[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    if split and split != "all":
        rows = [r for r in rows if r["split"] == split]
    return rows


def read_doc(row: dict, corpus_root: Path) -> str:
    return (corpus_root / row["path"]).read_text(encoding="utf-8")


# --- pattern files -----------------------------------------------------------

TIERS = ("1A", "1B", "2", "3", "3P")


class Pattern:
    __slots__ = ("tier", "label", "source", "rx")

    def __init__(self, tier: str, label: str, source: str):
        if tier not in TIERS:
            raise ValueError(f"unknown tier {tier!r} for {label!r}")
        self.tier, self.label, self.source = tier, label, source
        # Match whole tokens in normalized text; allow a leading و / ف.
        body = norm_chars(source)
        self.rx = re.compile(r"(?:^|(?<= ))[وف]?(?:" + body + r")(?= |$)")

    def count(self, normalized_text: str) -> int:
        return len(self.rx.findall(normalized_text))


def load_patterns(path: Path) -> list[Pattern]:
    pats = []
    for i, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip() or line.lstrip().startswith("#"):
            continue
        parts = line.split("\t")
        if len(parts) != 3:
            raise ValueError(f"{path}:{i}: expected 3 tab-separated columns, got {len(parts)}")
        try:
            pats.append(Pattern(*(p.strip() for p in parts)))
        except re.error as e:
            raise ValueError(f"{path}:{i}: bad regex: {e}") from e
    return pats


def phrase_table_labels(md_path: Path) -> list[str]:
    """First-column cells of every table in a phrases.md file (headers skipped)."""
    labels = []
    for line in md_path.read_text(encoding="utf-8").splitlines():
        if not line.startswith("|"):
            continue
        cell = line.strip("|").split("|")[0].strip()
        if not cell or set(cell) <= set("-: ") or cell in ("العبارة", "الكلمة"):
            continue
        labels.append(cell)
    return labels


# --- statistics --------------------------------------------------------------

def log_odds_z(ya: float, na: float, yb: float, nb: float, a0: float) -> tuple[float, float]:
    """Log-odds ratio with informative Dirichlet prior (Monroe et al. 2008).

    Returns (delta, z). Positive = more typical of group a.
    """
    prior = (ya + yb) / (na + nb) if (na + nb) else 0.0
    aw = max(a0 * prior, 1e-9)
    da = math.log((ya + aw) / (na + a0 - ya - aw))
    db = math.log((yb + aw) / (nb + a0 - yb - aw))
    delta = da - db
    return delta, delta / math.sqrt(1.0 / (ya + aw) + 1.0 / (yb + aw))


def per10k(y: float, n: float) -> float:
    return 10000.0 * y / n if n else 0.0


def rate_ratio(ya: float, na: float, yb: float, nb: float) -> float:
    """Smoothed ratio of rates (adds 0.5 to both counts)."""
    if not na or not nb:
        return float("nan")
    return ((ya + 0.5) / na) / ((yb + 0.5) / nb)


def auc(pos: list[float], neg: list[float]) -> float:
    """Mann-Whitney AUC: P(score(pos) > score(neg)), ties count half."""
    if not pos or not neg:
        return float("nan")
    allv = sorted([(v, 1) for v in pos] + [(v, 0) for v in neg])
    rank_sum, i = 0.0, 0
    while i < len(allv):
        j = i
        while j < len(allv) and allv[j][0] == allv[i][0]:
            j += 1
        avg_rank = (i + 1 + j) / 2.0
        rank_sum += avg_rank * sum(1 for k in range(i, j) if allv[k][1] == 1)
        i = j
    n1, n0 = len(pos), len(neg)
    return (rank_sum - n1 * (n1 + 1) / 2.0) / (n1 * n0)


def fmt(x: float, nd: int = 2) -> str:
    return "nan" if x != x else f"{x:.{nd}f}"
