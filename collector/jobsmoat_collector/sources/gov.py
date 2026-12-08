"""Government job feeds for New York.

nycjobs   - City of New York jobs from NYC Open Data (dataset kpav-sd4t), one request a run.
statejobs - New York State agency jobs from the public StateJobsNY vacancy table, plus each
            new vacancy's detail page for pay, city and duties (one page a second).

Both are complete lists, so a job missing from the latest run has closed.
"""

from __future__ import annotations

import logging
import re
from datetime import date, datetime
from typing import Iterable, Optional

from bs4 import BeautifulSoup

from ..models import Job
from ..normalize import clean_text, html_to_snippet, html_to_text, parse_datetime, to_number
from .base import Robots, Source, make_session

log = logging.getLogger(__name__)

# ----------------------------------------------------------------------------- NYC Jobs

NYC_URL = "https://data.cityofnewyork.us/resource/kpav-sd4t.json"
NYC_PERIODS = {"annual": "year", "hourly": "hour", "daily": "day"}
_ABBREVIATIONS = {"DEPT": "Dept", "DVLPMNT": "Development", "SVCS": "Services", "ADMIN": "Administration",
                  "NYC": "NYC", "HRA": "HRA", "DOE": "DOE", "FDNY": "FDNY", "NYPD": "NYPD"}


def agency_name(raw: Optional[str]) -> Optional[str]:
    """"HOUSING PRESERVATION & DVLPMNT" -> "NYC Housing Preservation & Development"."""
    raw = clean_text(raw)
    if not raw:
        return None
    words = [_ABBREVIATIONS.get(w, w.capitalize() if w.isalpha() else w) for w in raw.split()]
    words = [w.lower() if w.lower() in {"of", "and", "for", "the"} and i else w for i, w in enumerate(words)]
    name = " ".join(words)
    return name if name.startswith("NYC") else f"NYC {name}"


def _past_deadline(post_until: Optional[str], today: date) -> bool:
    if not post_until:
        return False
    for fmt in ("%d-%b-%Y", "%Y-%m-%dT%H:%M:%S.%f", "%m/%d/%Y"):
        try:
            return datetime.strptime(post_until, fmt).date() < today
        except ValueError:
            continue
    return False


NYC_TEXT_FIELDS = (("job_description", "Job description"), ("minimum_qual_requirements", "Minimum qualifications"),
                   ("preferred_skills", "Preferred skills"), ("additional_information", "Additional information"))


def parse_nyc_rows(rows: list[dict], today: Optional[date] = None) -> list[Job]:
    """One job per job_id, public (External) postings only, skipping ones past their deadline."""
    today = today or date.today()
    jobs: dict[str, Job] = {}
    for r in rows:
        job_id, title = r.get("job_id"), r.get("business_title")
        if not job_id or not title or (r.get("posting_type") or "").lower() != "external":
            continue
        if job_id in jobs or _past_deadline(r.get("post_until"), today):
            continue
        place = clean_text(r.get("work_location"))
        lo, hi = to_number(r.get("salary_range_from")), to_number(r.get("salary_range_to"))
        jobs[job_id] = Job(
            source="nycjobs",
            source_job_id=str(job_id),
            title=title,
            url=f"https://cityjobs.nyc.gov/job/{job_id}",
            company=agency_name(r.get("agency")),
            location_text=f"{place}, New York, NY" if place else "New York, NY",
            city="New York",
            state="NY",
            employment_type={"F": "full_time", "P": "part_time"}.get((r.get("full_time_part_time_indicator") or "").upper()),
            salary_min=lo if lo else None,
            salary_max=hi if hi else None,
            salary_period=NYC_PERIODS.get((r.get("salary_frequency") or "").lower()),
            description_snippet=html_to_snippet(r.get("job_description")),
            description_text=html_to_text("\n".join(
                f"<h3>{label}</h3><p>{r[key]}</p>" for key, label in NYC_TEXT_FIELDS if r.get(key))),
            posted_at=parse_datetime(r.get("posting_date")),
        )
    return list(jobs.values())


class NYCJobsSource(Source):
    name = "nycjobs"
    job_source = "nycjobs"
    complete = True

    def __init__(self):
        self.session = make_session()
        self.robots = Robots(self.session)
        self.touched_ids: set[str] = set()

    def fetch(self) -> Iterable[Job]:
        if not self.robots.allowed(NYC_URL):
            log.warning("NYC Open Data robots.txt disallows the jobs dataset; skipped")
            return []
        resp = self.session.get(NYC_URL, params={"$limit": 50000, "posting_type": "External"}, timeout=120)
        resp.raise_for_status()
        jobs = parse_nyc_rows(resp.json())
        log.info("NYC Jobs: %d open public postings", len(jobs))
        return jobs


# ----------------------------------------------------------------------------- StateJobsNY

STATE_TABLE = "https://statejobs.ny.gov/public/vacancyTable.cfm"
STATE_DETAIL = "https://statejobs.ny.gov/public/vacancyDetailsView.cfm?id={id}"
_STATE_PERIODS = {"annually": "year", "annual": "year", "hourly": "hour", "biweekly": None}
_DEPT_OF = re.compile(r"^(.*?),\s*(Department|Office|Division|Commission|Board) of\s*$", re.I)


def state_agency(raw: Optional[str]) -> Optional[str]:
    """"Transportation, Department of" -> "NYS Department of Transportation"."""
    raw = clean_text(raw)
    if not raw:
        return None
    m = _DEPT_OF.match(raw)
    name = f"{m.group(2).title()} of {m.group(1)}" if m else raw
    return name if re.match(r"^(NYS|New York)", name) else f"NYS {name}"


def parse_state_table(page: str) -> list[dict]:
    """Rows of the public vacancy table: id, title, grade, posted, deadline, agency, county."""
    soup = BeautifulSoup(page, "html.parser")
    table = soup.find("table", id="vacancyTable")
    rows = []
    for tr in (table.find_all("tr") if table else []):
        cells = [clean_text(td.get_text(" ")) for td in tr.find_all("td")]
        if len(cells) < 7 or not (cells[0] or "").isdigit():
            continue
        rows.append(dict(zip(("id", "title", "grade", "posted", "deadline", "agency", "county"), cells)))
    return rows


def _labelled(lines: list[str], label: str) -> Optional[str]:
    """The line after a label on the detail page ("City" -> "Herkimer")."""
    for i, line in enumerate(lines):
        if line.strip().lower() == label.lower() and i + 1 < len(lines):
            return clean_text(lines[i + 1])
    return None


def parse_state_detail(page: str, row: dict) -> Job:
    """A vacancy detail page plus its table row -> Job."""
    soup = BeautifulSoup(page, "html.parser")
    lines = [ln for ln in (clean_text(t) for t in soup.get_text("\n").split("\n")) if ln]
    lo = hi = period = None
    pay = _labelled(lines, "Salary Range") or ""
    m = re.search(r"\$\s?([\d,]+(?:\.\d+)?)\s*to\s*\$\s?([\d,]+(?:\.\d+)?)\s*(\w+)?", pay)
    if m:
        lo, hi = to_number(m.group(1).replace(",", "")), to_number(m.group(2).replace(",", ""))
        period = _STATE_PERIODS.get((m.group(3) or "").lower(), None)
        if period is None and hi:
            period = "hour" if hi < 300 else "year"
    city = _labelled(lines, "City") or None
    county = (row.get("county") or "").strip() or _labelled(lines, "County")
    telecommute = (_labelled(lines, "Telecommuting allowed?") or "").lower().startswith("yes")
    duties = _labelled(lines, "Duties Description")
    return Job(
        source="statejobs",
        source_job_id=row["id"],
        title=row["title"],
        url=STATE_DETAIL.format(id=row["id"]),
        company=state_agency(_labelled(lines, "Agency") or row.get("agency")),
        location_text=", ".join(filter(None, [city, f"{county} County" if county else None, "NY"])),
        city=city,
        state="NY",
        county=county or None,
        workplace_type="hybrid" if telecommute else "onsite",
        employment_type={"full-time": "full_time", "part-time": "part_time"}.get((_labelled(lines, "Employment Type") or "").lower()),
        salary_min=lo,
        salary_max=hi,
        salary_period=period,
        description_snippet=html_to_snippet(duties),
        description_text="\n".join(lines) or None,
        posted_at=parse_datetime(row.get("posted")),
    )


class StateJobsSource(Source):
    """The table lists every open vacancy; detail pages are fetched only for vacancies not
    already stored, one a second. Known vacancies are recorded as seen (touched_ids)."""

    name = "statejobs"
    job_source = "statejobs"
    complete = True

    def __init__(self, known: frozenset = frozenset(), max_details: int = 3000):
        self.session = make_session({"Accept": "text/html"})
        self.robots = Robots(self.session)
        self.known = known
        self.max_details = max_details
        self.touched_ids: set[str] = set()

    def fetch(self) -> Iterable[Job]:
        if not self.robots.allowed(STATE_TABLE):
            log.warning("StateJobsNY robots.txt disallows the vacancy table; skipped")
            return
        resp = self.session.get(STATE_TABLE, timeout=120)
        resp.raise_for_status()
        rows = parse_state_table(resp.text)
        log.info("StateJobsNY: %d vacancies listed", len(rows))
        fetched = 0
        for row in rows:
            if row["id"] in self.known:
                self.touched_ids.add(row["id"])
                continue
            if fetched >= self.max_details:
                continue  # picked up next run
            url = STATE_DETAIL.format(id=row["id"])
            self.robots.wait(url, 1.0)
            try:
                detail = self.session.get(url, timeout=60)
                detail.raise_for_status()
            except Exception as exc:
                log.warning("StateJobsNY vacancy %s failed: %s", row["id"], exc)
                continue
            fetched += 1
            yield parse_state_detail(detail.text, row)
