"""Public employer job boards: Greenhouse, Lever, Ashby and Workday.

Greenhouse, Lever and Ashby publish documented, unauthenticated job-board APIs that power
companies' own careers pages. Workday careers sites load their jobs from a public JSON
endpoint that the page's own search box calls. Boards come from data/boards.csv or the
employer_boards table (filled by `discover-boards` and `check-boards`):
  greenhouse -> boards.greenhouse.io/<token>  or job-boards.greenhouse.io/<token>
  lever      -> jobs.lever.co/<token>
  ashby      -> jobs.ashbyhq.com/<token>
  workday    -> <tenant>.<pod>.myworkdayjobs.com/<site>   token: "<tenant>/<pod>/<site>"

Every request follows robots.txt and paces itself per host (see base.Robots).
"""

from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from typing import Iterable, Optional
from urllib.parse import urlparse

from ..models import Job
from ..normalize import (clean_text, html_to_snippet, html_to_text, normalize_employment, parse_datetime,
                         parse_location, parse_pay_text, parse_workday_location, to_number)
from .base import BOARD_RETRY_STATUSES, Robots, Source, make_session

log = logging.getLogger(__name__)


@dataclass
class Board:
    ats: str
    token: str
    company_name: str


# ----------------------------------------------------------------------------- Greenhouse

def lever_full_text(j: dict) -> Optional[str]:
    """Lever splits a posting into an opening, lists (requirements etc.) and a closing."""
    parts = [j.get("description") or j.get("descriptionPlain") or ""]
    for block in j.get("lists") or []:
        parts.append(f"<h3>{block.get('text') or ''}</h3><ul>{block.get('content') or ''}</ul>")
    parts.append(j.get("additional") or j.get("additionalPlain") or "")
    joined = "\n".join(p for p in parts if p)
    return joined or None


def parse_greenhouse(j: dict, board: Board) -> Optional[Job]:
    if not j.get("title") or not j.get("absolute_url"):
        return None
    location = (j.get("location") or {}).get("name")
    snippet = html_to_snippet(j.get("content"), limit=4000)
    lo, hi, period = parse_pay_text(snippet)
    return Job(
        source="greenhouse",
        source_job_id=f"{board.token}:{j.get('id')}",
        title=j["title"],
        url=j["absolute_url"],
        company=j.get("company_name") or board.company_name,
        location_text=location,
        salary_min=lo,
        salary_max=hi,
        salary_period=period,
        description_snippet=html_to_snippet(j.get("content")),
        description_text=html_to_text(j.get("content")),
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
    lo, hi, period = to_number(salary.get("min")), to_number(salary.get("max")), _LEVER_INTERVALS.get(salary.get("interval"))
    if lo is None:
        lo, hi, period = parse_pay_text(" ".join(filter(None, [j.get("descriptionPlain"), j.get("additionalPlain")])))
    return Job(
        source="lever",
        source_job_id=f"{board.token}:{j.get('id')}",
        title=j["text"],
        url=j["hostedUrl"],
        company=board.company_name,
        location_text=cats.get("location"),
        workplace_type={"remote": "remote", "hybrid": "hybrid", "onsite": "onsite", "on-site": "onsite"}.get(workplace),
        employment_type=normalize_employment(cats.get("commitment")),
        salary_min=lo,
        salary_max=hi,
        salary_period=period,
        salary_currency=salary.get("currency") or "USD",
        description_snippet=html_to_snippet(j.get("descriptionPlain") or j.get("description")),
        description_text=html_to_text(lever_full_text(j)),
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

    if salary_min is None:
        salary_min, salary_max, period = parse_pay_text(j.get("descriptionPlain"))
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
        description_text=html_to_text(j.get("descriptionHtml") or j.get("descriptionPlain")),
        posted_at=parse_datetime(j.get("publishedAt")),
    )


# ----------------------------------------------------------------------------- Workday

_NY_TEXT = re.compile(r"\bNew York\b|\bNY\b|\bN\.Y\.", re.I)


def workday_parts(token: str) -> tuple[str, str, str]:
    tenant, pod, site = token.split("/", 2)
    return tenant, pod, site


def workday_api(token: str) -> str:
    tenant, pod, site = workday_parts(token)
    return f"https://{tenant}.{pod}.myworkdayjobs.com/wday/cxs/{tenant}/{site}"


def workday_public(token: str, path: str) -> str:
    tenant, pod, site = workday_parts(token)
    return f"https://{tenant}.{pod}.myworkdayjobs.com/en-US/{site}{path}"


def workday_ny_facets(facets: list) -> tuple[Optional[str], list[str], int]:
    """Find the location filter values that are in New York. Workday nests facets
    (e.g. locationMainGroup > locations), so walk the tree and group leaf values by the
    parameter they belong to. Returns (parameter, value ids, job count) for the location
    parameter with the most New York jobs, or (None, [], 0)."""
    found: dict[str, tuple[list[str], int]] = {}

    def walk(items, param):
        for item in items or []:
            p = item.get("facetParameter") or param
            if item.get("values"):
                walk(item["values"], p)
            elif item.get("id") and p and "location" in p.lower() and _NY_TEXT.search(item.get("descriptor") or ""):
                ids, count = found.get(p, ([], 0))
                found[p] = (ids + [item["id"]], count + int(item.get("count") or 0))

    walk(facets, None)
    if not found:
        return None, [], 0
    param = max(found, key=lambda k: found[k][1])
    return param, found[param][0], found[param][1]


def parse_workday_posting(item: dict, board: "Board") -> Optional[Job]:
    """A row of a Workday job list. City and state come from the location text when it
    names one place; detail pages fill in the rest."""
    title, path = item.get("title"), item.get("externalPath")
    if not title or not path:
        return None
    loc = item.get("locationsText") or ""
    city, state = parse_workday_location(loc)
    if not state:
        city, state, _ = parse_location(loc) if "location" not in loc.lower() else (None, None, None)
    req = next((b for b in item.get("bulletFields") or [] if b), None) or path.rsplit("_", 1)[-1]
    return Job(
        source="workday",
        source_job_id=f"{board.token}:{req}",
        title=title,
        url=workday_public(board.token, path),
        company=board.company_name,
        location_text=loc or None,
        city=city,
        state=state,
    )


def apply_workday_detail(job: Job, info: dict) -> Job:
    """Fill a job from Workday's detail endpoint (jobPostingInfo)."""
    places = [info.get("location")] + list(info.get("additionalLocations") or [])
    for place in filter(None, places):
        city, state = parse_workday_location(place)
        if not state:
            city, state, _ = parse_location(place)
        if state == "NY" or (state and not job.state):
            job.city, job.state, job.location_text = city, state, place
            if state == "NY":
                break
    text = html_to_snippet(info.get("jobDescription"), limit=6000)
    job.description_snippet = html_to_snippet(info.get("jobDescription"))
    job.description_text = html_to_text(info.get("jobDescription"))
    job.salary_min, job.salary_max, job.salary_period = parse_pay_text(text)
    job.employment_type = normalize_employment(info.get("timeType"))
    remote = (info.get("remoteType") or "").lower()
    job.workplace_type = "remote" if "remote" in remote else "hybrid" if "hybrid" in remote else job.workplace_type
    job.posted_at = parse_datetime(info.get("startDate")) or job.posted_at
    return job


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
ATS_TYPES = ("greenhouse", "lever", "ashby", "workday", "adp", "paylocity", "icims", "oracle", "workable", "bamboohr",
             "smartrecruiters", "careersite")
WORKDAY_PAGE = 20  # Workday's list endpoint returns at most 20 per call
WORKDAY_MAX_JOBS = 2000  # per board per run, New York jobs only
WORKDAY_MAX_LIST = 10000  # per board, nationwide list-only read


def parse_board_payload(board: Board, payload) -> list[Job]:
    if payload is None:
        return []
    raw = payload if isinstance(payload, list) else payload.get("jobs", [])
    parser = PARSERS[board.ats]
    return [job for job in (parser(item, board) for item in raw) if job]


class BoardBlocked(Exception):
    """The site asked us to stay away (robots.txt, a rate limit or a challenge page)."""


class BoardClient:
    """Polite HTTP for job boards: robots.txt, per-host pacing, no retries past a block."""

    def __init__(self, session=None, pause: float = 1.2):
        self.session = session or make_session(retry_statuses=BOARD_RETRY_STATUSES)
        self.robots = Robots(self.session)
        self.pause = pause

    def request(self, method: str, url: str, raw: bool = False, **kw):
        if not self.robots.readable(url):
            raise BoardBlocked(f"unavailable: robots.txt for {urlparse(url).netloc} could not be read (rate limited or down)")
        if not self.robots.allowed(url):
            raise BoardBlocked(f"robots.txt disallows {url}")
        self.robots.wait(url, self.pause)
        if raw:
            resp = self.session.request(method, url, timeout=(15, 30), stream=True, **kw)
            try:
                if resp.status_code in (401, 403, 429):
                    raise BoardBlocked(f"{resp.status_code} from {url}")
                if resp.status_code == 404:
                    return None
                resp.raise_for_status()
                text = read_capped(resp)
            finally:
                resp.close()
            if re.search(r"captcha|cf-challenge|are you a robot", text[:5000], re.I):
                raise BoardBlocked(f"challenge page from {url}")
            return text
        resp = self.session.request(method, url, timeout=40, **kw)
        if resp.status_code in (401, 403, 429) or "json" not in (resp.headers.get("content-type") or ""):
            if resp.status_code == 404:
                return None
            raise BoardBlocked(f"{resp.status_code} from {url}")
        if resp.status_code == 404:
            return None
        resp.raise_for_status()
        return resp.json()

    def get(self, url, **kw):
        return self.request("GET", url, **kw)

    def post(self, url, **kw):
        return self.request("POST", url, **kw)

    def get_text(self, url, **kw):
        """An HTML page (for systems without a JSON list)."""
        return self.request("GET", url, raw=True, **kw)


RAW_MAX_BYTES = 15_000_000   # a page larger than this is cut off
RAW_MAX_SECONDS = 90         # a server that sends a page very slowly is cut off too


def read_capped(resp, max_bytes: int = RAW_MAX_BYTES, max_seconds: float = RAW_MAX_SECONDS) -> str:
    """A response body read with a size and total-time limit, so no website can stall a run."""
    start, chunks, size = time.monotonic(), [], 0
    for chunk in resp.iter_content(65536):
        chunks.append(chunk)
        size += len(chunk)
        if size >= max_bytes or time.monotonic() - start > max_seconds:
            break
    return b"".join(chunks).decode(resp.encoding or "utf-8", errors="replace")


def fetch_board(client: BoardClient, board: Board, known: frozenset = frozenset(),
                touched: Optional[set] = None, ny_only: bool = True, details: bool = True) -> list[Job]:
    """All jobs on one board (New York jobs only for Workday, which can be very large).
    For Workday, jobs whose id is in `known` skip the detail call and are added to
    `touched` instead, so the run still counts them as seen."""
    from .career_sites import fetch_careersite, fetch_smartrecruiters
    from .more_boards import FETCHERS

    if board.ats == "careersite":
        return fetch_careersite(client, board, known, touched)
    if board.ats == "smartrecruiters":
        return fetch_smartrecruiters(client, board)
    if board.ats in FETCHERS:
        return FETCHERS[board.ats](client, board)
    if board.ats != "workday":
        payload = client.get(URLS[board.ats].format(token=board.token), params=PARAMS[board.ats])
        return parse_board_payload(board, payload)

    api = workday_api(board.token)
    first = client.post(f"{api}/jobs", json={"limit": WORKDAY_PAGE, "offset": 0, "searchText": "", "appliedFacets": {}})
    if not first:
        return []
    applied: dict = {}
    total = int(first.get("total") or 0)
    param, ids, _count = workday_ny_facets(first.get("facets") or [])
    if ny_only and param:
        applied = {param: ids}
        first = client.post(f"{api}/jobs", json={"limit": WORKDAY_PAGE, "offset": 0, "searchText": "", "appliedFacets": applied})
        total = int((first or {}).get("total") or 0)
    elif ny_only and total > 400:
        log.info("workday/%s: no location filter and %d jobs; skipped", board.token, total)
        return []

    rows = list((first or {}).get("jobPostings") or [])
    offset = WORKDAY_PAGE
    while offset < min(total, WORKDAY_MAX_JOBS if ny_only else WORKDAY_MAX_LIST):
        page = client.post(f"{api}/jobs", json={"limit": WORKDAY_PAGE, "offset": offset, "searchText": "", "appliedFacets": applied})
        batch = (page or {}).get("jobPostings") or []
        if not batch:
            break
        rows.extend(batch)
        offset += WORKDAY_PAGE

    jobs = []
    for item in rows:
        job = parse_workday_posting(item, board)
        if not job:
            continue
        loc = item.get("locationsText") or ""
        if ny_only and not applied and job.state != "NY" and not _NY_TEXT.search(loc + " " + item.get("externalPath", "")):
            continue
        if not details:  # nationwide list-only read: one request per 20 jobs
            jobs.append(job)
            continue
        if job.source_job_id in known and job.state == "NY":
            if touched is not None:
                touched.add(job.source_job_id)
            continue
        try:
            detail = client.get(f"{api}{item['externalPath']}")
        except BoardBlocked:
            raise
        except Exception as exc:  # keep the list row without details
            log.warning("workday detail %s failed: %s", item.get("externalPath"), exc)
            detail = None
        if detail:
            job = apply_workday_detail(job, detail.get("jobPostingInfo") or {})
            org = (detail.get("hiringOrganization") or {}).get("name")
            if org:
                job.company = org
        jobs.append(job)
    return jobs


class ATSBoardsSource(Source):
    """Polls every enabled employer board. Each board is fetched in full (Workday: all of
    its New York jobs), so jobs that disappear from a board can be closed right away."""

    name = "ats"

    def __init__(self, boards: list[Board], known: frozenset = frozenset()):
        self.boards = boards
        self.client = BoardClient()
        self.known = known
        self.completed_boards: list[Board] = []
        self.touched_ids: set[str] = set()

    def fetch(self) -> Iterable[Job]:
        for board in self.boards:
            try:
                jobs = fetch_board(self.client, board, self.known, self.touched_ids)
            except BoardBlocked as exc:
                log.warning("Board %s/%s skipped: %s", board.ats, board.token, exc)
                continue
            except Exception as exc:  # one bad board must not stop the rest
                log.warning("Board %s/%s failed: %s", board.ats, board.token, exc)
                continue
            log.info("%s/%s: %d jobs", board.ats, board.token, len(jobs))
            self.completed_boards.append(board)
            yield from jobs
