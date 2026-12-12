"""Two more kinds of employer job board:

careersite   an employer's own careers pages, on any system (or none), whose job pages carry
             schema.org JobPosting markup (the standard Google for Jobs reads). Board token:
             the careers page URL. Job pages are found from links on that page and from the
             site's job sitemaps (listed in its robots.txt); each new job page is read once,
             and known ones about once a week, so a night's read stays small.
smartrecruiters  SmartRecruiters' postings API. Not read for now: its robots.txt allows only
             LinkedIn's crawler. Boards linked from company sites are still recorded.
"""

from __future__ import annotations

import json
import logging
import re
import zlib
from datetime import datetime, timezone
from typing import Iterable, Optional
from urllib.parse import urljoin, urlparse, urlunparse, parse_qsl, urlencode

from ..models import Job
from ..normalize import US_STATES, clean_text, html_to_snippet, html_to_text, normalize_employment, parse_datetime, to_number

log = logging.getLogger(__name__)

CAREERSITE_MAX_NEW = 100      # new job pages read per site per night (the rest on later nights)
CAREERSITE_MAX_URLS = 5000    # job URLs gathered per site
CAREERSITE_RECHECK_DAYS = 7   # known job pages are read again about once a week
_JSONLD = re.compile(r"""<script[^>]+type\s*=\s*["']application/ld\+json["'][^>]*>(.*?)</script>""", re.I | re.S)
_JOB_PATH = re.compile(r"/(job|jobs|careers?|positions?|openings?|opportunit(y|ies)|vacanc(y|ies)|requisitions?|req|posting|apply)"
                       r"(/|-|_|\.|$)", re.I)
_ID_SEGMENT = re.compile(r"(\d{3,}|[0-9a-f]{8}-[0-9a-f]{4}|[a-z0-9]+-[a-z0-9]+-[a-z0-9]+)", re.I)
_TRACKING = re.compile(r"^(utm_|gh_src|source|src|ref|lang|locale|mode)", re.I)
_PERIOD = {"hour": "hour", "day": "day", "week": "week", "month": "month", "year": "year"}


# ----------------------------------------------------------------------------- JobPosting markup

def jobpostings_in(html_text: str) -> list[dict]:
    """Every schema.org JobPosting object in a page's JSON-LD (also inside @graph or lists)."""
    out = []

    def walk(node):
        if isinstance(node, list):
            for n in node:
                walk(n)
        elif isinstance(node, dict):
            kind = node.get("@type")
            kinds = kind if isinstance(kind, list) else [kind]
            if "JobPosting" in kinds:
                out.append(node)
            for key in ("@graph", "itemListElement", "item", "mainEntity"):
                if key in node:
                    walk(node[key])

    for m in _JSONLD.finditer(html_text or ""):
        raw = m.group(1).strip().replace("\n", " ")
        try:
            walk(json.loads(raw))
        except ValueError:
            try:
                walk(json.loads(re.sub(r",\s*([}\]])", r"\1", raw)))  # trailing commas
            except ValueError:
                continue
    return out


def _first(v):
    return v[0] if isinstance(v, list) and v else v


def _text(v) -> Optional[str]:
    v = _first(v)
    if isinstance(v, dict):
        v = v.get("name") or v.get("value") or v.get("@value")
    return clean_text(str(v)) if v not in (None, "") else None


def job_from_posting(obj: dict, url: str, board, job_id: str) -> Optional[Job]:
    title = _text(obj.get("title")) or _text(obj.get("name"))
    if not title:
        return None
    org = obj.get("hiringOrganization")
    company = _text(org) if org else None
    loc = _first(obj.get("jobLocation")) or {}
    addr = (loc.get("address") if isinstance(loc, dict) else None) or {}
    if isinstance(addr, str):
        addr = {"streetAddress": addr}
    city = _text(addr.get("addressLocality"))
    region = _text(addr.get("addressRegion"))
    state = region.upper() if region and len(region) == 2 else US_STATES.get((region or "").lower())
    country = _text(addr.get("addressCountry"))
    if country and country.lower() in ("us", "usa", "united states", "united states of america"):
        country = "US"
    remote = "TELECOMMUTE" in json.dumps(obj.get("jobLocationType") or "").upper()
    pay = obj.get("baseSalary") or {}
    value = (pay.get("value") if isinstance(pay, dict) else None) or {}
    if not isinstance(value, dict):
        value = {"value": value}
    lo = to_number(value.get("minValue") or value.get("value")) or None
    hi = to_number(value.get("maxValue") or value.get("value")) or None
    unit = str(value.get("unitText") or (pay.get("unitText") if isinstance(pay, dict) else "") or "").lower()
    period = next((p for k, p in _PERIOD.items() if k in unit), None)
    desc_html = obj.get("description") or ""
    posted = parse_datetime(_text(obj.get("datePosted")))
    location_text = ", ".join(x for x in (city, region) if x) or None
    return Job(source="careersite", source_job_id=job_id, title=title, url=_text(obj.get("url")) or url,
               company=company or board.company_name, location_text=location_text, city=city, state=state,
               country=country or ("US" if state else None), workplace_type="remote" if remote else None,
               employment_type=normalize_employment(_text(obj.get("employmentType"))),
               salary_min=lo, salary_max=hi, salary_period=period if (lo or hi) else None,
               salary_currency=(pay.get("currency") if isinstance(pay, dict) else None) or "USD",
               description_snippet=html_to_snippet(desc_html), description_text=html_to_text(desc_html),
               department=_text(obj.get("occupationalCategory")) or _text(obj.get("industry")), posted_at=posted)


# ----------------------------------------------------------------------------- finding job pages

def clean_url(url: str) -> str:
    """A job page's URL without tracking parameters or fragment: its id in the archive."""
    u = urlparse(url)
    query = urlencode([(k, v) for k, v in parse_qsl(u.query, keep_blank_values=True) if not _TRACKING.match(k)])
    return urlunparse((u.scheme.lower(), (u.hostname or "").lower() + (f":{u.port}" if u.port else ""),
                       u.path.rstrip("/") or "/", "", query, ""))


def _root(host: str) -> str:
    parts = host.removeprefix("www.").split(".")
    return ".".join(parts[-3:]) if len(parts) >= 3 and len(parts[-2]) <= 3 and len(parts[-1]) == 2 else ".".join(parts[-2:])


def looks_like_job_page(url: str) -> bool:
    path = urlparse(url).path
    if not _JOB_PATH.search(path):
        return False
    last = [s for s in path.split("/") if s][-1:] or [""]
    return bool(_ID_SEGMENT.search(last[0])) or bool(re.search(r"[?&](id|jobid|job_id|req|reqid|posting)=", url, re.I))


def job_links(html_text: str, page_url: str) -> list[str]:
    """Links on a careers page, on the same site, that look like single job pages."""
    root = _root((urlparse(page_url).hostname or "").lower())
    out, seen = [], set()
    for m in re.finditer(r"""href\s*=\s*["']([^"'<>\s#]+)["']""", html_text or "", re.I):
        url = urljoin(page_url, m.group(1))
        host = (urlparse(url).hostname or "").lower()
        if not url.startswith("http") or _root(host) != root or not looks_like_job_page(url):
            continue
        key = clean_url(url)
        if key not in seen and key != clean_url(page_url):
            seen.add(key)
            out.append(url)
    return out


def sitemap_job_urls(client, page_url: str, limit: int = CAREERSITE_MAX_URLS) -> list[str]:
    """Job page URLs from the sitemaps that the site's robots.txt lists."""
    u = urlparse(page_url)
    host = (u.hostname or "").lower()
    try:
        parser = client.robots._parser(u.netloc, u.scheme or "https")
        maps = list((parser.site_maps() if parser else None) or [])
    except Exception:
        return []
    found: list[str] = []
    queue = maps[:5]
    visited = 0
    while queue and visited < 12 and len(found) < limit:
        sm = queue.pop(0)
        visited += 1
        try:
            text = client.get_text(sm, headers={"Accept": "application/xml,text/xml,*/*"})
        except Exception:
            continue
        if not text or text.startswith("\x1f\x8b"):
            continue
        locs = re.findall(r"<loc>\s*([^<\s]+)\s*</loc>", text)
        if "<sitemapindex" in text[:2000]:
            # follow only child sitemaps about jobs
            queue += [u for u in locs if re.search(r"job|career|position|opening|vacanc|requisition", u, re.I)][:8]
            continue
        for u in locs:
            if looks_like_job_page(u) and _root((urlparse(u).hostname or "").lower()) == _root(host):
                found.append(u)
    return found[:limit]


def _due(job_id: str, today: Optional[datetime] = None) -> bool:
    """Whether a known job page is due for its weekly re-read (spread across the week)."""
    day = (today or datetime.now(timezone.utc)).toordinal()
    return zlib.crc32(job_id.encode()) % CAREERSITE_RECHECK_DAYS == day % CAREERSITE_RECHECK_DAYS


def fetch_careersite(client, board, known: frozenset = frozenset(), touched: Optional[set] = None,
                     today: Optional[datetime] = None) -> list[Job]:
    page = client.get_text(board.token, headers={"Accept": "text/html"})
    if not page:
        return []
    jobs: list[Job] = []
    for obj in jobpostings_in(page):  # a careers page that lists its jobs in markup
        url = _text(obj.get("url")) or board.token
        job = job_from_posting(obj, url, board, clean_url(url) + ("#" + (_text(obj.get("identifier")) or "")
                                                                   if not obj.get("url") else ""))
        if job:
            jobs.append(job)
    urls = job_links(page, board.token)
    urls += [u for u in sitemap_job_urls(client, board.token) if u not in urls]
    new_reads = 0
    for url in urls[:CAREERSITE_MAX_URLS]:
        job_id = clean_url(url)
        if job_id in known and not _due(job_id, today):
            if touched is not None:
                touched.add(job_id)
            continue
        if new_reads >= CAREERSITE_MAX_NEW:
            break
        new_reads += 1
        try:
            html_text = client.get_text(url, headers={"Accept": "text/html"})
        except Exception as exc:
            if "429" in str(exc):
                break
            continue
        for obj in jobpostings_in(html_text or "")[:1]:
            job = job_from_posting(obj, url, board, job_id)
            if job:
                jobs.append(job)
    return jobs


def has_job_markup(client, careers_url: str, html_text: str) -> bool:
    """Whether a careers page leads to job pages with JobPosting markup (reads at most 2 pages)."""
    if jobpostings_in(html_text):
        return True
    for url in job_links(html_text, careers_url)[:2]:
        try:
            if jobpostings_in(client.get_text(url, headers={"Accept": "text/html"}) or ""):
                return True
        except Exception:
            continue
    return False


# ----------------------------------------------------------------------------- SmartRecruiters

SR_API = "https://api.smartrecruiters.com/v1/companies/{token}/postings"
SR_PAGE = 100
SR_MAX = 10000


def parse_smartrecruiters(item: dict, board) -> Optional[Job]:
    jid, title = item.get("id"), item.get("name")
    if not jid or not title:
        return None
    loc = item.get("location") or {}
    ident = (item.get("company") or {}).get("identifier") or board.token
    region = loc.get("region") or ""
    state = region.upper() if len(region) == 2 else US_STATES.get(region.lower())
    country = (loc.get("country") or "").upper() or None
    workplace = "remote" if loc.get("remote") else ("hybrid" if loc.get("hybrid") else None)
    return Job(source="smartrecruiters", source_job_id=f"{board.token}:{jid}", title=clean_text(title),
               url=f"https://jobs.smartrecruiters.com/{ident}/{jid}",
               company=(item.get("company") or {}).get("name") or board.company_name,
               location_text=loc.get("fullLocation") or ", ".join(x for x in (loc.get("city"), region) if x) or None,
               city=loc.get("city"), state=state if country in (None, "US") else None, country=country,
               workplace_type=workplace,
               employment_type=normalize_employment((item.get("typeOfEmployment") or {}).get("label")),
               department=(item.get("department") or {}).get("label") or (item.get("function") or {}).get("label"),
               posted_at=parse_datetime(item.get("releasedDate")))


def fetch_smartrecruiters(client, board) -> list[Job]:
    jobs: list[Job] = []
    offset, total = 0, None
    while offset < min(total if total is not None else SR_MAX, SR_MAX):
        data = client.get(SR_API.format(token=board.token), params={"limit": SR_PAGE, "offset": offset})
        if not data:
            break
        total = int(data.get("totalFound") or 0)
        batch = data.get("content") or []
        if not batch:
            break
        jobs += [j for j in (parse_smartrecruiters(i, board) for i in batch) if j]
        offset += SR_PAGE
    return jobs
