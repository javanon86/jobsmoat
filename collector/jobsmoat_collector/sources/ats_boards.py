"""Public employer job boards: Greenhouse, Lever and Ashby.

These are the official, documented, unauthenticated APIs that power companies'
own careers pages. Add companies to collector/boards.csv (or the employer_boards
table) using the slug from their careers URL:
  greenhouse -> boards.greenhouse.io/<token>  or job-boards.greenhouse.io/<token>
  lever      -> jobs.lever.co/<token>
  ashby      -> jobs.ashbyhq.com/<token>
"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from typing import Iterable, Optional

from ..models import Job
from ..normalize import (clean_text, html_to_snippet, normalize_employment, parse_datetime,
                         to_number)
from .base import Source, get_json, make_session

log = logging.getLogger(__name__)


@dataclass
class Board:
    ats: str
    token: str
    company_name: str


# ----------------------------------------------------------------------------- Greenhouse

def parse_greenhouse(j: dict, board: Board) -> Optional[Job]:
    if not j.get("title") or not j.get("absolute_url"):
        return None
    location = (j.get("location") or {}).get("name")
    return Job(
        source="greenhouse",
        source_job_id=f"{board.token}:{j.get('id')}",
        title=j["title"],
        url=j["absolute_url"],
        company=j.get("company_name") or board.company_name,
        location_text=location,
        description_snippet=html_to_snippet(j.get("content")),
        posted_at=parse_datetime(j.get("first_published") or j.get("updated_at")),
    )


# ----------------------------------------------------------------------------- Lever

_LEVER_INTERVALS = {"per-year-salary": "year", "per-hour-wage": "hour", "per-month-salary": "month",
                    "per-week-salary": "week", "per-day-wage": "day"}


def parse_lever(j: dict, board: Board) -> Optional[Job]:
    if not j.get("text") or not j.get("hostedUrl"):
        return None
    cats = j.get("categories") or {}
    salary = j.get("salaryRange") or {}
    workplace = (j.get("workplaceType") or "").lower()
    return Job(
        source="lever",
        source_job_id=f"{board.token}:{j.get('id')}",
        title=j["text"],
        url=j["hostedUrl"],
        company=board.company_name,
        location_text=cats.get("location"),
        workplace_type={"remote": "remote", "hybrid": "hybrid", "onsite": "onsite", "on-site": "onsite"}.get(workplace),
        employment_type=normalize_employment(cats.get("commitment")),
        salary_min=to_number(salary.get("min")),
        salary_max=to_number(salary.get("max")),
        salary_period=_LEVER_INTERVALS.get(salary.get("interval")),
        salary_currency=salary.get("currency") or "USD",
        description_snippet=html_to_snippet(j.get("descriptionPlain") or j.get("description")),
        posted_at=parse_datetime(j.get("createdAt")),
    )


# ----------------------------------------------------------------------------- Ashby

def _ashby_period(interval: Optional[str]) -> Optional[str]:
    if not interval:
        return None
    m = re.search(r"(hour|day|week|month|year)", interval.lower())
    return m.group(1) if m else None


def parse_ashby(j: dict, board: Board) -> Optional[Job]:
    if not j.get("title") or not j.get("jobUrl"):
        return None
    if j.get("isListed") is False:
        return None  # unlisted roles are meant to be reached by direct link only
    postal = ((j.get("address") or {}).get("postalAddress") or {})
    workplace = {"OnSite": "onsite", "Remote": "remote", "Hybrid": "hybrid"}.get(j.get("workplaceType") or "")

    salary_min = salary_max = None
    period = None
    currency = "USD"
    for comp in ((j.get("compensation") or {}).get("summaryComponents") or []):
        if (comp.get("compensationType") or "").lower() == "salary":
            salary_min = to_number(comp.get("minValue"))
            salary_max = to_number(comp.get("maxValue"))
            period = _ashby_period(comp.get("interval"))
            currency = comp.get("currencyCode") or "USD"
            break

    state = postal.get("addressRegion")
    return Job(
        source="ashby",
        source_job_id=f"{board.token}:{j.get('id')}",
        title=j["title"],
        url=j["jobUrl"],
        company=board.company_name,
        location_text=j.get("location"),
        city=clean_text(postal.get("addressLocality")),
        state=state if state and len(state) == 2 else None,
        workplace_type=workplace,
        employment_type=normalize_employment(j.get("employmentType")),
        salary_min=salary_min,
        salary_max=salary_max,
        salary_period=period,
        salary_currency=currency,
        description_snippet=html_to_snippet(j.get("descriptionPlain") or j.get("descriptionHtml")),
        posted_at=parse_datetime(j.get("publishedAt")),
    )


# ----------------------------------------------------------------------------- Source

URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{token}/jobs",
    "lever": "https://api.lever.co/v0/postings/{token}",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{token}",
}
PARAMS = {
    "greenhouse": {"content": "true"},
    "lever": {"mode": "json"},
    "ashby": {"includeCompensation": "true"},
}
PARSERS = {"greenhouse": parse_greenhouse, "lever": parse_lever, "ashby": parse_ashby}


def parse_board_payload(board: Board, payload) -> list[Job]:
    if payload is None:
        return []
    raw = payload if isinstance(payload, list) else payload.get("jobs", [])
    parser = PARSERS[board.ats]
    return [job for job in (parser(item, board) for item in raw) if job]


class ATSBoardsSource(Source):
    """Polls every enabled employer board. Each board is fetched in full, so
    jobs that disappear from a board can be deactivated right away."""

    name = "ats"

    def __init__(self, boards: list[Board]):
        self.boards = boards
        self.session = make_session()
        self.completed_boards: list[Board] = []

    def fetch(self) -> Iterable[Job]:
        for board in self.boards:
            url = URLS[board.ats].format(token=board.token)
            try:
                payload = get_json(self.session, url, params=PARAMS[board.ats], pause=0.5)
            except Exception as exc:  # one bad board must not stop the rest
                log.warning("Board %s/%s failed: %s", board.ats, board.token, exc)
                continue
            jobs = parse_board_payload(board, payload)
            log.info("%s/%s: %d jobs", board.ats, board.token, len(jobs))
            self.completed_boards.append(board)
            yield from jobs
