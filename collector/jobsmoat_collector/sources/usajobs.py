"""USAJOBS Search API (free; register at developer.usajobs.gov).

Requires headers: Host, User-Agent (the email you registered with), Authorization-Key.
"""

from __future__ import annotations

import logging
from typing import Iterable, Optional

from ..models import Job
from ..normalize import US_STATES, clean_text, normalize_employment, parse_datetime, to_number
from .base import Source, get_json, make_session

log = logging.getLogger(__name__)

API_URL = "https://data.usajobs.gov/api/search"

# USAJOBS RateIntervalCode -> our salary_period
RATE_INTERVALS = {"PA": "year", "PH": "hour", "PD": "day", "PW": "week", "PM": "month", "BW": "week"}


def parse_item(item: dict) -> Optional[Job]:
    d = item.get("MatchedObjectDescriptor") or {}
    title = d.get("PositionTitle")
    url = d.get("PositionURI") or (d.get("ApplyURI") or [None])[0]
    if not title or not url:
        return None

    locations = d.get("PositionLocation") or []
    first = locations[0] if locations else {}
    pay = (d.get("PositionRemuneration") or [{}])[0]
    schedule = (d.get("PositionSchedule") or [{}])[0].get("Name")
    details = (d.get("UserArea") or {}).get("Details") or {}

    remote = details.get("RemoteIndicator")
    workplace = "remote" if remote in (True, "true", "True") else None

    location_text = d.get("PositionLocationDisplay")
    if len(locations) > 1:
        location_text = f"{location_text} (+{len(locations) - 1} more)" if location_text else None

    subdivision = (first.get("CountrySubDivisionCode") or "").strip()
    state = subdivision.upper() if len(subdivision) == 2 else US_STATES.get(subdivision.lower())

    company = d.get("OrganizationName") or d.get("DepartmentName")
    return Job(
        source="usajobs",
        source_job_id=str(item.get("MatchedObjectId") or d.get("PositionID")),
        title=title,
        url=url,
        company=company,
        location_text=location_text,
        city=clean_text(first.get("CityName", "").split(",")[0]) if first.get("CityName") else None,
        state=state,
        country="US",
        workplace_type=workplace,
        employment_type=normalize_employment(schedule),
        salary_min=to_number(pay.get("MinimumRange")),
        salary_max=to_number(pay.get("MaximumRange")),
        salary_period=RATE_INTERVALS.get(pay.get("RateIntervalCode")),
        description_snippet=clean_text((details.get("JobSummary") or "")[:280]) or None,
        description_text="\n".join(filter(None, [details.get("JobSummary"), *(details.get("MajorDuties") or [])])) or None,
        posted_at=parse_datetime(d.get("PublicationStartDate")),
    )


class USAJobsSource(Source):
    name = "usajobs"

    def __init__(self, api_key: str, user_agent_email: str, keywords: list[str],
                 results_per_page: int = 250, max_pages: int = 4, days_posted: int = 14,
                 location_name: Optional[str] = None):
        self.location = {"LocationName": location_name} if location_name else {}
        self.keywords = keywords
        self.results_per_page = results_per_page
        self.max_pages = max_pages
        self.days_posted = days_posted
        self.session = make_session({
            "Host": "data.usajobs.gov",
            "User-Agent": user_agent_email,
            "Authorization-Key": api_key,
        })

    def fetch(self) -> Iterable[Job]:
        for keyword in self.keywords:
            for page in range(1, self.max_pages + 1):
                data = get_json(self.session, API_URL, params={
                    "Keyword": keyword,
                    "ResultsPerPage": self.results_per_page,
                    "Page": page,
                    "DatePosted": self.days_posted,
                    **self.location,
                })
                items = ((data or {}).get("SearchResult") or {}).get("SearchResultItems") or []
                for item in items:
                    job = parse_item(item)
                    if job:
                        yield job
                if len(items) < self.results_per_page:
                    break

    def fetch_all(self, results_per_page: int = 500, max_pages: int = 400) -> Iterable[Job]:
        """Every open announcement nationwide, no keyword or place: for the archive."""
        seen = 0
        total = None
        for page in range(1, max_pages + 1):
            data = get_json(self.session, API_URL, params={"ResultsPerPage": results_per_page, "Page": page})
            result = (data or {}).get("SearchResult") or {}
            if total is None:
                total = to_number(result.get("SearchResultCountAll"))
                log.info("USAJOBS reports %s open announcements nationwide", total)
            items = result.get("SearchResultItems") or []
            for item in items:
                job = parse_item(item)
                if job:
                    seen += 1
                    yield job
            if len(items) < results_per_page:
                break
        if total and seen < total * 0.95:
            log.warning("USAJOBS: read %d of %d announcements; the API may cap paging", seen, int(total))

