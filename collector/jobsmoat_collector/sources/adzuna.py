"""Adzuna job search API (free tier; register at developer.adzuna.com).

Adzuna's terms require linking to listings through redirect_url and showing
"Jobs by Adzuna" attribution — the website footer does this.
"""

from __future__ import annotations

import logging
from typing import Iterable, Optional

import requests

from ..models import Job
from ..normalize import clean_text, find_city_state, html_to_snippet, normalize_employment, parse_datetime, to_number, US_STATES
from .base import Source, get_json, make_session

log = logging.getLogger(__name__)

API_URL = "https://api.adzuna.com/v1/api/jobs/{country}/search/{page}"


def parse_result(r: dict) -> Optional[Job]:
    title = r.get("title")
    url = r.get("redirect_url")
    if not title or not url:
        return None
    location = r.get("location") or {}
    area = location.get("area") or []  # e.g. ["US", "Texas", "Travis County", "Austin"]
    state = None
    if len(area) >= 2:
        state = US_STATES.get(str(area[1]).lower())
    city = area[-1] if len(area) >= 3 else None
    county = area[2] if len(area) >= 3 else None
    snippet = html_to_snippet(r.get("description"))
    location_text = location.get("display_name")
    if state is None:
        # Adzuna sometimes only knows "US"; many titles and descriptions name the city
        city, state = find_city_state(title, snippet)
        if state:
            location_text = f"{city}, {state}"

    return Job(
        source="adzuna",
        source_job_id=str(r.get("id")),
        title=title,
        url=url,
        company=(r.get("company") or {}).get("display_name"),
        location_text=location_text,
        county=county,
        city=clean_text(city),
        state=state,
        country="US",
        employment_type=normalize_employment(r.get("contract_time") or r.get("contract_type")),
        # Adzuna marks estimated salaries; only keep real ones
        salary_min=None if str(r.get("salary_is_predicted")) == "1" else to_number(r.get("salary_min")),
        salary_max=None if str(r.get("salary_is_predicted")) == "1" else to_number(r.get("salary_max")),
        salary_period="year" if r.get("salary_min") and str(r.get("salary_is_predicted")) != "1" else None,
        description_snippet=snippet,
        description_text=clean_text(r.get("description")) or None,
        posted_at=parse_datetime(r.get("created")),
    )


class AdzunaSource(Source):
    name = "adzuna"

    def __init__(self, app_id: str, app_key: str, keywords: list[str], country: str = "us",
                 results_per_page: int = 50, max_pages: int = 3, max_days_old: int = 14,
                 max_calls: Optional[int] = None, state_name: Optional[str] = None):
        # state_name (e.g. "New York") limits results to that state
        self.location = {"location0": "US", "location1": state_name} if state_name else {}
        # max_calls keeps the free tier (about 1,000 calls a month) from running out
        self.max_calls = max_calls
        self.app_id = app_id
        self.app_key = app_key
        self.keywords = keywords
        self.country = country
        self.results_per_page = results_per_page
        self.max_pages = max_pages
        self.max_days_old = max_days_old
        self.session = make_session()

    def fetch(self) -> Iterable[Job]:
        calls = 0
        for keyword in self.keywords:
            for page in range(1, self.max_pages + 1):
                if self.max_calls is not None and calls >= self.max_calls:
                    log.info("Adzuna: used this run's %d calls", self.max_calls)
                    return
                calls += 1
                try:
                    data = get_json(self.session, API_URL.format(country=self.country, page=page), params={
                        "app_id": self.app_id,
                        "app_key": self.app_key,
                        "results_per_page": self.results_per_page,
                        "what_phrase": keyword,
                        "max_days_old": self.max_days_old,
                        "sort_by": "date",
                        "content-type": "application/json",
                        **self.location,
                    }, pause=1.5)  # plan allows 50 calls a minute
                except requests.RequestException as exc:
                    # keep what we already have; Adzuna may be busy or over the plan's rate limit
                    log.warning("Adzuna: request failed (%s); stopping this run", exc.__class__.__name__)
                    return
                if data is None:
                    log.warning("Adzuna: request failed (out of calls or rate-limited); stopping this run")
                    return
                results = data.get("results") or []
                for r in results:
                    job = parse_result(r)
                    if job:
                        yield job
                if len(results) < self.results_per_page:
                    break
