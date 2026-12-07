"""JobsMoat Index: occupation-level Moat Scores built from O*NET + AI-exposure research."""

from __future__ import annotations

import json
import re
from functools import lru_cache
from pathlib import Path
from typing import Optional

from ..models import Job
from ..moat.score import MAX_SCORE, MIN_SCORE, MODIFIERS, REMOTE_POINTS, REMOTE_REASON, band_for
from ..moat.score import score_job as score_job_rules
from .titles import TitleMatcher

INDEX_DIR = Path(__file__).resolve().parents[1] / "data" / "index"
_MODS = tuple((key, re.compile(pattern, re.I), points, reason) for key, pattern, points, reason in MODIFIERS)


class OccupationIndex:
    def __init__(self, index_dir: Path = INDEX_DIR):
        occ = json.loads((index_dir / "occupations.json").read_text())
        self.model_version: str = occ["model_version"]
        self.occupations: dict[str, dict] = {o["code"]: o for o in occ["occupations"]}
        self.matcher = TitleMatcher.load(index_dir / "titles.json")

    def lookup(self, title: str) -> Optional[dict]:
        m = self.matcher.match(title)
        if m is None:
            return None
        occ = self.occupations.get(m.code)
        return {**occ, "match_score": m.score} if occ else None


@lru_cache(maxsize=1)
def get_index() -> Optional[OccupationIndex]:
    try:
        return OccupationIndex()
    except FileNotFoundError:
        return None


def score_job(job: Job) -> Job:
    """Score a posting from its O*NET occupation, adjusted for seniority, licensing and remote work.
    Falls back to the v0 title rules when the title can't be matched to an occupation."""
    index = get_index()
    occ = index.lookup(job.title or "") if index else None
    if occ is None:
        job = score_job_rules(job)
        job.soc_code = None
        job.occupation_title = None
        return job

    title = job.title or ""
    score = occ["score"]
    reasons = list(occ["reasons"][:2])
    for key, rx, points, reason in _MODS:
        if rx.search(title):
            score += points
            reasons.append(reason)
    if job.workplace_type == "remote":
        score += REMOTE_POINTS
        reasons.append(REMOTE_REASON)
    score = max(MIN_SCORE, min(MAX_SCORE, score))

    job.soc_code = occ["code"]
    job.occupation_title = occ["display_title"]
    job.moat_score = score
    job.moat_band = band_for(score)
    job.moat_family = occ["code"]
    job.moat_confidence = occ["confidence"] if occ["match_score"] >= 0.8 else "medium"
    job.moat_reasons = reasons
    job.moat_model_version = index.model_version
    return job
