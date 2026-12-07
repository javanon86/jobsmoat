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
    "prn", "diem", "ft", "pt", "w2", "benefit", "benefited", "week", "weekly", "relocate", "relocation",
}
ABBREVIATIONS = {
    "rep": "representative", "reps": "representative", "tech": "technician", "techs": "technician",
    "mgr": "manager", "asst": "assistant", "admin": "administrative", "coord": "coordinator",
    "spec": "specialist", "eng": "engineer", "dev": "developer", "svc": "service", "cust": "customer",
    "maint": "maintenance", "mech": "mechanic", "elec": "electrician", "hvacr": "hvac", "surg": "surgical",
}
_NON_ALNUM = re.compile(r"[^a-z0-9]+")
_DIGIT = re.compile(r"[0-9]")
# pieces of a long posting title: "Travel Nurse - RN - ER | Joplin, MO" -> "Travel Nurse", "RN", ...
_SEGMENT_SPLIT = re.compile(r"\s+[-\u2013\u2014]+\s*|\s*[-\u2013\u2014]+\s+|[|\u2022\u00b7,/:;()\[\]]")
SEGMENT_SKIP = 0.85  # a whole-title match this good is kept as is
SEGMENT_MIN = 0.75  # a single piece must match at least this well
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
        """Match the whole title; if that's weak, try each piece of a long posting title."""
        best = self._match_key(normalize(title))
        if best is not None and best.score >= SEGMENT_SKIP:
            return best
        pieces = [p for p in _SEGMENT_SPLIT.split(title or "") if p.strip()]
        if len(pieces) > 1:
            for piece in pieces:
                key = normalize(piece)
                if len(key) < 2:  # skip "m", "w", "d" from "(m/w/d)"
                    continue
                found = self._match_key(key)
                if found is not None and found.score >= SEGMENT_MIN and (best is None or found.score > best.score):
                    best = found
        if best is None or best.score < SEGMENT_MIN:
            # ignore words no job title uses ("Chrysler Certified Automotive Technician")
            words = normalize(title).split()
            known = [w for w in words if w in self.idf]
            if len(known) >= 3 and len(known) < len(words):
                found = self._match_key(" ".join(known))
                if found is not None and found.score >= SEGMENT_MIN and (best is None or found.score > best.score):
                    best = found
        return best

    def _match_key(self, key: str) -> Optional[TitleMatch]:
        # drop requisition numbers and pay figures ("45681", "1694") unless they're a known title word
        key = " ".join(t for t in key.split() if t in self.idf or not _DIGIT.search(t))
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
