"""Match any job title to an O*NET occupation.

The same algorithm runs on the website (web/lib/titles.ts); a test keeps them identical.

1. normalize(): lowercase, drop parentheses and filler words (senior, remote, ...),
   singularize, and keep the remaining words in order.
2. Exact match on the normalized title against ~60k O*NET occupation, alternate and
   reported job titles.
3. Otherwise, cosine similarity on IDF-weighted words against every known title;
   the best match wins if it clears MIN_SCORE.
"""

from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

MIN_SCORE = 0.55

STOPWORDS = {
    "a", "an", "and", "the", "of", "for", "in", "to", "with", "at", "on", "or", "by",
    "i", "ii", "iii", "iv", "v", "sr", "senior", "jr", "junior", "lead", "entry", "level", "trainee",
    "remote", "hybrid", "onsite", "site", "full", "part", "time", "fulltime", "parttime", "temporary",
    "needed", "wanted", "hiring", "urgently", "immediate", "immediately", "now", "new", "hour", "hourly",
    "shift", "night", "nights", "day", "days", "weekend", "weekends", "bonus", "sign", "per", "up",
    "position", "opening", "opportunity", "job", "role", "w", "us", "usa",
}
ABBREVIATIONS = {
    "rep": "representative", "reps": "representative", "tech": "technician", "techs": "technician",
    "mgr": "manager", "asst": "assistant", "admin": "administrative", "coord": "coordinator",
    "spec": "specialist", "eng": "engineer", "dev": "developer", "svc": "service", "cust": "customer",
    "maint": "maintenance", "mech": "mechanic", "elec": "electrician", "hvacr": "hvac",
}
_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_PARENS = re.compile(r"\(.*?\)|\[.*?\]")


def singularize(word: str) -> str:
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 4 and word.endswith("es") and word[-3] in "sxz":
        return word[:-2]
    if len(word) > 3 and word.endswith("s") and not word.endswith("ss") and not word.endswith("us"):
        return word[:-1]
    return word


def normalize(title: str) -> str:
    text = _PARENS.sub(" ", (title or "").lower().replace("&", " and "))
    words = [singularize(ABBREVIATIONS.get(w, w)) for w in _NON_ALNUM.split(text) if w and w not in STOPWORDS]
    return " ".join(w for w in words if w not in STOPWORDS)


@dataclass(frozen=True)
class TitleMatch:
    code: str
    score: float  # 1.0 = exact
    matched: str  # the normalized known title that matched


class TitleMatcher:
    def __init__(self, entries: list[list[str]]):
        """entries: [[normalized_title, onet_code], ...] (unique titles)."""
        self.exact: dict[str, str] = {}
        self.keys: list[tuple[str, str, tuple[str, ...]]] = []
        df: dict[str, int] = {}
        for key, code in entries:
            if key in self.exact:
                continue
            tokens = tuple(dict.fromkeys(key.split()))
            self.exact[key] = code
            self.keys.append((key, code, tokens))
            for tok in tokens:
                df[tok] = df.get(tok, 0) + 1
        n = len(self.keys)
        self.idf = {tok: math.log((n + 1) / (count + 0.5)) for tok, count in df.items()}
        self.max_idf = math.log((n + 1) / 0.5)
        self.inverted: dict[str, list[int]] = {}
        self.norms: list[float] = []
        for i, (_, _, tokens) in enumerate(self.keys):
            for tok in tokens:
                self.inverted.setdefault(tok, []).append(i)
            self.norms.append(math.sqrt(sum(self.idf[t] ** 2 for t in tokens)))

    @classmethod
    def load(cls, path: Path) -> "TitleMatcher":
        return cls(json.loads(Path(path).read_text())["titles"])

    def match(self, title: str) -> Optional[TitleMatch]:
        key = normalize(title)
        if not key:
            return None
        if key in self.exact:
            return TitleMatch(self.exact[key], 1.0, key)
        q_tokens = tuple(dict.fromkeys(key.split()))
        q_norm = math.sqrt(sum(self.idf.get(t, self.max_idf) ** 2 for t in q_tokens))
        scores: dict[int, float] = {}
        for tok in q_tokens:
            weight = self.idf.get(tok)
            if weight is None:
                continue
            for i in self.inverted[tok]:
                scores[i] = scores.get(i, 0.0) + weight * weight
        best: Optional[tuple[float, int, str, int]] = None
        for i, dot in scores.items():
            score = round(dot / (q_norm * self.norms[i]), 6)
            candidate = (score, -len(self.keys[i][2]), self.keys[i][0], i)
            # highest score, then fewest words, then alphabetical title
            if best is None or (candidate[0], candidate[1]) > (best[0], best[1]) or (
                (candidate[0], candidate[1]) == (best[0], best[1]) and candidate[2] < best[2]
            ):
                best = candidate
        if best is None or best[0] < MIN_SCORE:
            return None
        key_i = self.keys[best[3]]
        return TitleMatch(key_i[1], best[0], key_i[0])
