"""Find employer job boards with New York jobs.

1. harvest: list job-board pages captured by Common Crawl on each hiring system's domain
   (boards.greenhouse.io/<token>/..., jobs.lever.co/<token>/..., jobs.ashbyhq.com/<token>/...,
   <tenant>.<pod>.myworkdayjobs.com/<site>/...) and pull out each employer's board ID.
2. check: read each new board once, count its New York jobs, and switch the board on when
   there are any. Boards are re-checked every 30 days, since employers start and stop hiring.

The Common Crawl index server is shared and often busy, so requests are slow, serial and
retried with long back-off, as its operators ask.
"""

from __future__ import annotations

import json
import logging
import re
import time
from collections import Counter
from typing import Iterable, Optional
from urllib.parse import parse_qs, urlparse

import requests

from .models import Job
from .normalize import finalize
from .sources.ats_boards import (Board, BoardBlocked, BoardClient, URLS, _NY_TEXT, fetch_board,
                                 parse_board_payload, workday_api, workday_ny_facets)
from .sources.base import make_session

log = logging.getLogger(__name__)

CC_INDEX = "https://index.commoncrawl.org"
PATTERNS = {
    "greenhouse": ["boards.greenhouse.io/*", "job-boards.greenhouse.io/*"],
    "lever": ["jobs.lever.co/*"],
    "ashby": ["jobs.ashbyhq.com/*"],
    "workday": ["*.myworkdayjobs.com"],
    "adp": ["workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html*"],
    "paylocity": ["recruiting.paylocity.com/recruiting/jobs/*"],
    "icims": ["*.icims.com/jobs/*"],
    "oracle": ["*.oraclecloud.com/hcmUI/CandidateExperience/*"],
    "workable": ["apply.workable.com/*"],
    "bamboohr": ["*.bamboohr.com/careers*", "*.bamboohr.com/jobs*"],
    "smartrecruiters": ["jobs.smartrecruiters.com/*", "careers.smartrecruiters.com/*"],
}
_GUID = re.compile(r"^[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}$")
_SUBDOMAIN = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}$")
_SKIP_SUBDOMAINS = {"www", "api", "app", "help", "support", "status", "documentation", "partners", "marketplace"}
_TOKEN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.\-]{0,79}$")
_LOCALE = re.compile(r"^[a-z]{2}(-[A-Za-z]{2})?$")
_SKIP_SEGMENTS = {"embed", "robots.txt", "favicon.ico", "static", "assets", "api", "v0", "v1",
                  "wday", "login", "sitemap.xml", "job", "jobs", "search", "", "_next", "careers"}


def token_from_url(ats: str, url: str) -> Optional[str]:
    """The board ID in a captured job-board URL, or None."""
    try:
        u = urlparse(url)
    except ValueError:
        return None
    host = (u.hostname or "").lower()
    segs = [s for s in u.path.split("/") if s]
    if ats == "greenhouse":
        if segs and segs[0] == "embed":
            tok = (parse_qs(u.query).get("for") or [None])[0]
        else:
            tok = segs[0] if segs else None
        return tok.lower() if tok and _TOKEN.match(tok) and tok.lower() not in _SKIP_SEGMENTS else None
    if ats in ("lever", "ashby"):
        tok = segs[0] if segs else None
        if not tok or not _TOKEN.match(tok) or tok.lower() in _SKIP_SEGMENTS:
            return None
        return tok.lower() if ats == "lever" else tok
    if ats == "workday":
        parts = host.split(".")
        if len(parts) < 4 or not host.endswith(".myworkdayjobs.com") or not re.match(r"^wd\d+$", parts[1]):
            return None
        tenant, pod = parts[0], parts[1]
        while segs and _LOCALE.match(segs[0]):
            segs = segs[1:]
        site = segs[0] if segs else None
        if not site or site.lower() in _SKIP_SEGMENTS or not _TOKEN.match(site):
            return None
        return f"{tenant}/{pod}/{site}"
    if ats == "adp":
        cid = next((v[0] for k, v in parse_qs(u.query).items() if k.lower() == "cid"), None)
        return cid.lower() if cid and _GUID.match(cid) else None
    if ats == "paylocity":
        low = [s.lower() for s in segs]
        if len(segs) >= 4 and low[:3] == ["recruiting", "jobs", "all"] and _GUID.match(segs[3]):
            return segs[3].lower()
        return None
    if ats == "icims":
        if not host.endswith(".icims.com") or host.count(".") != 2:
            return None
        sub = host.split(".")[0]
        return host if _SUBDOMAIN.match(sub) and sub not in _SKIP_SUBDOMAINS and "jobs" in [s.lower() for s in segs[:1]] else None
    if ats == "oracle":
        m = re.search(r"/sites/([A-Za-z0-9_]{1,40})(?:/|$)", u.path)
        return f"{host}|{m.group(1)}" if m and host.endswith(".oraclecloud.com") and ".fa." in host else None
    if ats == "workable":
        tok = segs[0] if segs else None
        if not tok or tok.lower() in _SKIP_SEGMENTS | {"j", "api", "careers"} or not _TOKEN.match(tok):
            return None
        return tok.lower()
    if ats == "smartrecruiters":
        tok = segs[0] if segs else None
        if not tok or tok.lower() in _SKIP_SEGMENTS | {"oneclick-ui", "ni", "sr-jobs", "widget"} or not _TOKEN.match(tok):
            return None
        return tok
    if ats == "bamboohr":
        if not host.endswith(".bamboohr.com") or host.count(".") != 2:
            return None
        sub = host.split(".")[0]
        return sub if _SUBDOMAIN.match(sub) and sub not in _SKIP_SUBDOMAINS else None
    return None


class CommonCrawl:
    def __init__(self, session: Optional[requests.Session] = None, pause: float = 3.0):
        self.session = session or make_session()
        self.pause = pause

    def _get(self, url: str, params: dict, tries: int = 7):
        wait = 15.0
        for attempt in range(tries):
            try:
                resp = self.session.get(url, params=params, timeout=240)
                if resp.status_code == 200:
                    time.sleep(self.pause)
                    return resp
                if resp.status_code == 404:
                    return None
                log.info("Common Crawl answered %s; retrying in %.0fs", resp.status_code, wait)
            except requests.RequestException as exc:
                log.info("Common Crawl request failed (%s); retrying in %.0fs", exc, wait)
            time.sleep(wait)
            wait = min(wait * 2, 300)
        log.warning("Common Crawl gave up on %s %s", url, params)
        return None

    def all_crawls(self) -> list[str]:
        """Every crawl the index server has, newest first (CC-MAIN-YYYY-WW)."""
        resp = self._get(f"{CC_INDEX}/collinfo.json", {})
        return [c["id"] for c in (resp.json() if resp else [])]

    def latest_crawls(self, n: int) -> list[str]:
        return self.all_crawls()[:n]

    def urls(self, crawl: str, pattern: str) -> Iterable[str]:
        endpoint = f"{CC_INDEX}/{crawl}-index"
        base = {"url": pattern, "output": "json", "fl": "url", "filter": "=status:200"}
        info = self._get(endpoint, {**base, "showNumPages": "true"})
        pages = int((info.json() if info else {}).get("pages") or 0)
        log.info("%s %s: %d index pages", crawl, pattern, pages)
        for page in range(pages):
            resp = self._get(endpoint, {**base, "page": page})
            if not resp:
                continue
            for line in resp.text.splitlines():
                try:
                    yield json.loads(line)["url"]
                except (ValueError, KeyError):
                    continue


def harvest(ats_list: Iterable[str], crawls: int = 2, cc: Optional[CommonCrawl] = None,
            on_found=None) -> dict[str, Counter]:
    """Board IDs per hiring system, with how many captured pages mention each.
    `on_found(ats, counter)` runs after each system in each crawl, so a slow or cut-off
    run keeps what it has found so far."""
    cc = cc or CommonCrawl()
    found: dict[str, Counter] = {}
    for crawl in cc.latest_crawls(crawls):
        for ats in ats_list:
            counter = found.setdefault(ats, Counter())
            for pattern in PATTERNS[ats]:
                for url in cc.urls(crawl, pattern):
                    tok = token_from_url(ats, url)
                    if tok:
                        counter[tok] += 1
            log.info("%s after %s: %d boards", ats, crawl, len(counter))
            if on_found and counter:
                on_found(ats, counter)
    return found


def crawl_year(crawl: str) -> int:
    m = re.match(r"CC-MAIN-(\d{4})-", crawl)
    return int(m.group(1)) if m else 0


_JOB_ID = {
    "greenhouse": [r"/jobs/(\d{4,})", r"[?&]gh_jid=(\d{4,})"],
    "lever": [r"^/[^/]+/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"],
    "ashby": [r"^/[^/]+/([0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})"],
    "workday": [r"/job/[^?]*?_([A-Za-z]{0,6}[-_]?\d[\w-]*)(?:[/?]|$)", r"/job/[^/?]+/([^/?]+)$"],
    "adp": [r"[?&]jobId=(\d+)"],
    "paylocity": [r"/Details/(\d+)"],
    "icims": [r"/jobs/(\d+)/"],
    "oracle": [r"/job/(\d+)"],
    "workable": [r"^/[^/]+/j/([0-9A-Fa-f]{6,})"],
    "bamboohr": [r"/careers/(\d+)", r"[?&]id=(\d+)"],
    "smartrecruiters": [r"^/[^/]+/(\d{6,})"],
}


def job_id_from_url(ats: str, url: str) -> Optional[str]:
    """The job's ID when a captured URL is a single job's page (not the board's list)."""
    try:
        u = urlparse(url)
    except ValueError:
        return None
    target = u.path + ("?" + u.query if u.query else "")
    for pattern in _JOB_ID.get(ats, []):
        m = re.search(pattern, target, re.I)
        if m:
            return m.group(1).lower()
    return None


def harvest_one(cc, crawl: str, ats: str, deadline: Optional[float] = None,
                jobs: Optional[dict] = None) -> tuple[Counter, bool]:
    """Board IDs for one hiring system in one crawl. Stops early at `deadline`
    (time.monotonic()); the second value says whether the whole crawl was read. When `jobs`
    is given, it collects each board's job IDs captured in that crawl (its history)."""
    counter: Counter = Counter()
    for pattern in PATTERNS[ats]:
        for url in cc.urls(crawl, pattern):
            if deadline is not None and time.monotonic() > deadline:
                return counter, False
            tok = token_from_url(ats, url)
            if tok:
                counter[tok] += 1
                if jobs is not None:
                    jid = job_id_from_url(ats, url)
                    if jid:
                        jobs.setdefault(tok, set()).add(jid)
    return counter, True


def crawl_date(crawl: str):
    """The Monday of the ISO week a crawl is named for (CC-MAIN-2026-49 -> 2026-11-30)."""
    from datetime import date

    m = re.match(r"CC-MAIN-(\d{4})-(\d{2})$", crawl)
    return date.fromisocalendar(int(m.group(1)), int(m.group(2)), 1) if m else None


# ----------------------------------------------------------------------------- checking boards

def board_name(client: BoardClient, board: Board) -> Optional[str]:
    """The employer's display name, where the hiring system publishes one."""
    try:
        if board.ats == "greenhouse":
            info = client.get(f"https://boards-api.greenhouse.io/v1/boards/{board.token}")
            return (info or {}).get("name")
    except Exception:
        return None
    return None


def count_ny(client: BoardClient, board: Board) -> tuple[int, int, Optional[str]]:
    """(New York jobs, all jobs, employer name) for one board, reading as little as possible."""
    if board.ats == "workday":
        api = workday_api(board.token)
        first = client.post(f"{api}/jobs", json={"limit": 20, "offset": 0, "searchText": "", "appliedFacets": {}})
        if not first:
            return 0, 0, None
        total = int(first.get("total") or 0)
        param, _ids, ny = workday_ny_facets(first.get("facets") or [])
        if not param:  # no location filter: estimate from the first page
            rows = first.get("jobPostings") or []
            ny = sum(1 for r in rows if _NY_TEXT.search((r.get("locationsText") or "") + " " + (r.get("externalPath") or "")))
        name = None
        rows = first.get("jobPostings") or []
        if ny and rows:
            try:
                detail = client.get(f"{api}{rows[0]['externalPath']}")
                name = ((detail or {}).get("hiringOrganization") or {}).get("name")
            except Exception:
                name = None
        return ny, total, name
    if board.ats == "greenhouse":  # the list without descriptions is much lighter
        jobs = parse_board_payload(board, client.get(URLS["greenhouse"].format(token=board.token)))
    else:
        jobs = fetch_board(client, board, ny_only=False)
    ny = sum(1 for j in jobs if finalize(j).state == "NY")
    return ny, len(jobs), (board_name(client, board) if ny else None)


def check_boards(boards: list[Board], client: Optional[BoardClient] = None) -> Iterable[tuple[Board, Optional[int], int, Optional[str], Optional[str]]]:
    """Yields (board, ny_jobs or None when unreadable, total_jobs, name, problem)."""
    client = client or BoardClient()
    for board in boards:
        try:
            ny, total, name = count_ny(client, board)
            yield board, ny, total, name, None
        except BoardBlocked as exc:
            yield board, None, 0, None, f"blocked: {exc}"[:300]
        except Exception as exc:
            yield board, None, 0, None, f"error: {exc}"[:300]


def in_shard(key: str, shard: Optional[tuple[int, int]]) -> bool:
    """Stable split of boards across parallel jobs: shard (i, n) takes keys hashing to i."""
    if not shard:
        return True
    import hashlib

    i, n = shard
    return int(hashlib.md5(key.encode()).hexdigest(), 16) % n == i
