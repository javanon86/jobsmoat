"""Job-alert email reader.

Reads unread alert emails from a dedicated inbox over IMAP and pulls out ONLY the
job title, company, location and a link back to the original posting. Descriptions
are never stored, and every job on the site links out to the source to apply.

Each site's email layout is different and changes over time. The parsers below find
job links by URL pattern (stable) and read title/company/location from the text
around each link (heuristic). Forward real alert emails into tests/fixtures/ and add
a test whenever a site changes its layout.
"""

from __future__ import annotations

import email
import hashlib
import imaplib
import logging
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from email.message import Message
from email.policy import default as default_policy
from email.utils import parseaddr, parsedate_to_datetime
from typing import Callable, Iterable, Optional
from urllib.parse import parse_qs, unquote, urlencode, urlparse, urlunparse

from bs4 import BeautifulSoup, Tag

from ..models import Job
from ..normalize import STATE_CODES, US_STATES, clean_text, to_number
from .base import Source

log = logging.getLogger(__name__)


# ----------------------------------------------------------------------------- link rules per site

@dataclass(frozen=True)
class SiteRule:
    key: str
    sender_domains: tuple[str, ...]
    link_pattern: re.Pattern
    canonicalize: Callable[[str], Optional[tuple[str, str]]]  # href -> (job_id, clean_url)


def _deep_unquote(url: str) -> str:
    """Click-tracking wrappers often URL-encode the real link one or more times."""
    for _ in range(3):
        decoded = unquote(url)
        if decoded == url:
            break
        url = decoded
    return url


def _indeed(href: str):
    m = re.search(r"[?&]jk=([0-9a-f]{12,20})", _deep_unquote(href), re.I)
    if not m:
        return None
    jk = m.group(1).lower()
    return jk, f"https://www.indeed.com/viewjob?jk={jk}"


def _linkedin(href: str):
    m = re.search(r"/jobs/view/(?:[^/?]*-)?(\d{6,})", _deep_unquote(href))
    if not m:
        return None
    job_id = m.group(1)
    return job_id, f"https://www.linkedin.com/jobs/view/{job_id}"


def _glassdoor(href: str):
    url = _deep_unquote(href)
    m = re.search(r"(?:jobListingId|jl)=(\d{6,})", url)
    if not m:
        return None
    job_id = m.group(1)
    return job_id, f"https://www.glassdoor.com/job-listing/?jl={job_id}"


_TRACKING_PARAMS = re.compile(r"^(utm_|mc_|trk|tracking|ref|src|source|campaign|email|uid|token)", re.I)


def _strip_tracking(href: str) -> str:
    parsed = urlparse(_deep_unquote(href))
    query = {k: v for k, v in parse_qs(parsed.query).items() if not _TRACKING_PARAMS.match(k)}
    return urlunparse(parsed._replace(query=urlencode(query, doseq=True), fragment=""))


def _hashed(href: str):
    clean = _strip_tracking(href)
    return hashlib.sha1(clean.encode()).hexdigest()[:20], clean


SITE_RULES: tuple[SiteRule, ...] = (
    SiteRule("indeed", ("indeed.com", "indeedemail.com"),
             re.compile(r"indeed\.com/(rc/clk|viewjob|pagead/clk|r/|m/viewjob)|[?&]jk=", re.I), _indeed),
    SiteRule("linkedin", ("linkedin.com",),
             re.compile(r"linkedin\.com/(comm/)?jobs/view/", re.I), _linkedin),
    SiteRule("glassdoor", ("glassdoor.com",),
             re.compile(r"glassdoor\.com/.*(jobListingId|partner/jobListing|job-listing|jl=)", re.I), _glassdoor),
    SiteRule("ziprecruiter", ("ziprecruiter.com",),
             re.compile(r"ziprecruiter\.com/(c/|job/|jobs/|k/|ek/|km/)", re.I), _hashed),
    SiteRule("monster", ("monster.com",),
             re.compile(r"monster\.com/job-openings/|monster\.com/jobs/", re.I), _hashed),
    SiteRule("simplyhired", ("simplyhired.com",),
             re.compile(r"simplyhired\.com/job/", re.I), _hashed),
)


def rule_for_sender(sender: str) -> Optional[SiteRule]:
    domain = parseaddr(sender)[1].lower().rsplit("@", 1)[-1]
    for rule in SITE_RULES:
        if any(domain == d or domain.endswith("." + d) for d in rule.sender_domains):
            return rule
    return None


# ----------------------------------------------------------------------------- text heuristics

_JUNK_LINES = re.compile(
    r"^(new|just posted|easily apply|easy apply|apply now|view job|view all jobs|see all jobs|"
    r"responsive employer|urgently hiring|actively recruiting|promoted|be an early applicant|"
    r"\d+ (applicants|connections?).*|\d+\s*(d|h|days?|hours?) ago|today|"
    r"save|share|unsubscribe|manage alerts?|this job is a match.*)$", re.I)
_LINK_NOISE = re.compile(r"^(view|apply|see|save|more|details|unsubscribe|manage|learn more|"
                         r"view job|view all|see all|see more jobs|search jobs)\b", re.I)
_SALARY = re.compile(r"\$\s?([\d,.]+)\s*(k)?(?:\s*[-–to]+\s*\$?\s?([\d,.]+)\s*(k)?)?\s*(?:an?|per|/)?\s*(hour|hr|year|yr|annually|month|week|day)?", re.I)


def looks_like_location(line: str) -> bool:
    low = line.lower()
    if low.startswith("remote") or low in {"hybrid", "on-site", "onsite"} or "remote" in low:
        return True
    m = re.search(r",\s*([A-Za-z]{2})\b", line)
    if m and m.group(1).upper() in STATE_CODES:
        return True
    return any(state in low for state in US_STATES) and "," in line


def parse_salary(line: str):
    m = _SALARY.search(line)
    if not m:
        return None
    lo = to_number(m.group(1))
    hi = to_number(m.group(3)) if m.group(3) else None
    if lo and m.group(2):
        lo *= 1000
    if hi and m.group(4):
        hi *= 1000
    unit = (m.group(5) or "").lower()
    period = {"hour": "hour", "hr": "hour", "year": "year", "yr": "year", "annually": "year",
              "month": "month", "week": "week", "day": "day"}.get(unit)
    if period is None and lo:
        period = "hour" if lo < 300 else "year"
    return lo, hi, period


def _context_lines(anchor: Tag, title: str) -> list[str]:
    """Text lines from the smallest ancestor block that holds more than the title."""
    node: Optional[Tag] = anchor
    for _ in range(6):
        node = node.parent if node is not None else None
        if node is None:
            break
        text = node.get_text("\n")
        lines = [clean_text(l) for l in text.split("\n")]
        lines = [l for l in lines if l]
        if len(lines) >= 2 and len(" ".join(lines)) < 600:
            return lines
    return []


def extract_jobs_from_html(html: str, rule: SiteRule) -> list[dict]:
    soup = BeautifulSoup(html, "html.parser")
    seen: set[str] = set()
    found: list[dict] = []
    for a in soup.find_all("a", href=True):
        href = a["href"]
        if not rule.link_pattern.search(href) and not rule.link_pattern.search(_deep_unquote(href)):
            continue
        title = clean_text(a.get_text(" "))
        if not title or len(title) < 3 or len(title) > 140 or _LINK_NOISE.match(title):
            continue
        canon = rule.canonicalize(href)
        if not canon:
            continue
        job_id, url = canon
        if job_id in seen:
            continue
        seen.add(job_id)

        company = location = None
        salary = None
        lines = _context_lines(a, title)
        after_title = False
        for line in lines:
            if not after_title:
                after_title = line == title or title in line
                continue
            if _JUNK_LINES.match(line):
                continue
            if salary is None and "$" in line:
                salary = parse_salary(line)
                continue
            if location is None and looks_like_location(line):
                location = line
            elif company is None and not looks_like_location(line):
                company = line
            if company and location and salary is not None:
                break

        found.append({"job_id": job_id, "url": url, "title": title,
                      "company": company, "location": location, "salary": salary})
    return found


def _html_body(msg: Message) -> Optional[str]:
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/html":
                return part.get_content()
        return None
    return msg.get_content() if msg.get_content_type() == "text/html" else None


def parse_email_message(msg: Message) -> list[Job]:
    rule = rule_for_sender(msg.get("From", ""))
    if rule is None:
        return []
    html = _html_body(msg)
    if not html:
        return []
    try:
        received = parsedate_to_datetime(msg.get("Date")) if msg.get("Date") else None
    except (TypeError, ValueError):
        received = None
    jobs = []
    for item in extract_jobs_from_html(html, rule):
        lo, hi, period = item["salary"] or (None, None, None)
        jobs.append(Job(
            source=f"email:{rule.key}",
            source_job_id=item["job_id"],
            title=item["title"],
            url=item["url"],
            company=item["company"],
            location_text=item["location"],
            salary_min=lo,
            salary_max=hi,
            salary_period=period,
            description_snippet=None,  # never store descriptions from alert emails
            posted_at=received or datetime.now(timezone.utc),
        ))
    return jobs


# ----------------------------------------------------------------------------- IMAP source

class EmailAlertsSource(Source):
    name = "email_alerts"

    def __init__(self, host: str, user: str, password: str, folder: str = "INBOX",
                 lookback_days: int = 3, mark_seen: bool = False):
        self.host = host
        self.user = user
        self.password = password
        self.folder = folder
        self.lookback_days = lookback_days
        self.mark_seen = mark_seen

    def fetch(self) -> Iterable[Job]:
        since = (datetime.now(timezone.utc) - timedelta(days=self.lookback_days)).strftime("%d-%b-%Y")
        imap = imaplib.IMAP4_SSL(self.host)
        try:
            imap.login(self.user, self.password)
            imap.select(f'"{self.folder}"')
            # Read and unread mail alike: opening an alert in Gmail must not hide it from us.
            # Runs overlap (every 6 hours, 3 days back); re-reading an email changes nothing.
            status, data = imap.search(None, "SINCE", since)
            if status != "OK":
                log.warning("IMAP search failed: %s", status)
                return
            ids = data[0].split()
            per_sender: dict[str, int] = {}
            for msg_id in ids:
                status, parts = imap.fetch(msg_id, "(BODY.PEEK[])")
                if status != "OK" or not parts or not isinstance(parts[0], tuple):
                    continue
                msg = email.message_from_bytes(parts[0][1], policy=default_policy)
                rule = rule_for_sender(msg.get("From", ""))
                if not rule:
                    continue
                per_sender[rule.key] = per_sender.get(rule.key, 0) + 1
                jobs = parse_email_message(msg)
                if not jobs:
                    log.warning("No jobs parsed from alert: %s | %s", msg.get("From"), msg.get("Subject"))
                yield from jobs
                if self.mark_seen:
                    imap.store(msg_id, "+FLAGS", "\\Seen")
            found = ", ".join(f"{k} {v}" for k, v in sorted(per_sender.items())) or "none"
            log.info("Inbox: %d emails in the last %d days; job alerts: %s", len(ids), self.lookback_days, found)
        finally:
            try:
                imap.logout()
            except Exception:
                pass
