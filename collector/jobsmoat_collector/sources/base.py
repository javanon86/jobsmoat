"""Shared HTTP session with retries, timeouts and polite pacing."""

from __future__ import annotations

import logging
import time
import urllib.robotparser
from typing import Any, Iterable, Optional
from urllib.parse import urlparse

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..models import Job

log = logging.getLogger(__name__)

# Every request names JobsMoat and links to a page that explains the crawler and how to opt out.
USER_AGENT = "JobsMoatBot/1.0 (+https://jobsmoat.com/bot)"
ROBOTS_AGENT = "JobsMoatBot"


RETRY_STATUSES = (429, 500, 502, 503, 504)
# Job boards: a 429 means "slow down", so never retry it; stop and come back another day.
BOARD_RETRY_STATUSES = (500, 502, 503, 504)
# Workday hosts thousands of employers on one platform; ask it for at most one page every few seconds.
WORKDAY_MIN_GAP = 3.0


def make_session(extra_headers: Optional[dict] = None, retry_statuses: tuple = RETRY_STATUSES) -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=4,
        backoff_factor=1.5,
        status_forcelist=retry_statuses,
        allowed_methods=("GET",),
        respect_retry_after_header=True,
    )
    session.mount("https://", HTTPAdapter(max_retries=retry))
    session.headers.update({"User-Agent": USER_AGENT, "Accept": "application/json"})
    if extra_headers:
        session.headers.update(extra_headers)
    return session


def get_json(session: requests.Session, url: str, params: Optional[dict] = None,
             pause: float = 0.3) -> Any:
    resp = session.get(url, params=params, timeout=30)
    if resp.status_code == 404:
        log.warning("404 from %s", resp.url)
        return None
    resp.raise_for_status()
    if pause:
        time.sleep(pause)
    return resp.json()


class Source:
    """Interface every source implements."""

    name: str = "base"

    def fetch(self) -> Iterable[Job]:  # pragma: no cover - interface
        raise NotImplementedError


class Robots:
    """robots.txt rules per host, fetched once per run. Follows the usual conventions:
    a missing robots.txt (4xx) allows everything; an error or rate limit (5xx, 429)
    means stay away from that host for this run. Also reports any Crawl-delay."""

    def __init__(self, session: requests.Session):
        self.session = session
        self._cache: dict[str, Optional[urllib.robotparser.RobotFileParser]] = {}
        self._last_hit: dict[str, float] = {}

    def _parser(self, host: str, scheme: str = "https") -> Optional[urllib.robotparser.RobotFileParser]:
        if host not in self._cache:
            rp = urllib.robotparser.RobotFileParser()
            url = f"{scheme}://{host}/robots.txt"
            self._pace(self._key(host), WORKDAY_MIN_GAP if self._key(host) != host else 0.0)
            try:
                # one plain request: a rate-limited host gets no retries from us
                resp = requests.get(url, timeout=20, headers={"User-Agent": USER_AGENT})
                if resp.status_code == 429 or resp.status_code >= 500:
                    log.warning("robots.txt for %s answered %s: skipping the host this run", host, resp.status_code)
                    self._cache[host] = None
                    return None
                rp.parse(resp.text.splitlines() if resp.status_code == 200 else [])
            except requests.RequestException as exc:
                log.warning("robots.txt for %s failed (%s): skipping the host this run", host, exc)
                self._cache[host] = None
                return None
            self._cache[host] = rp
        return self._cache[host]

    @staticmethod
    def _key(host: str) -> str:
        # Workday sites share one platform: pace them together, not per employer
        return "myworkdayjobs.com" if host.endswith(".myworkdayjobs.com") else host

    def _pace(self, key: str, delay: float) -> None:
        elapsed = time.monotonic() - self._last_hit.get(key, 0.0)
        if elapsed < delay:
            time.sleep(delay - elapsed)
        self._last_hit[key] = time.monotonic()

    def readable(self, url: str) -> bool:
        """False when robots.txt couldn't be read this run (rate limited or down)."""
        u = urlparse(url)
        return self._parser(u.netloc, u.scheme or "https") is not None

    def allowed(self, url: str) -> bool:
        u = urlparse(url)
        rp = self._parser(u.netloc, u.scheme or "https")
        return bool(rp and rp.can_fetch(ROBOTS_AGENT, url))

    def wait(self, url: str, minimum: float = 1.0) -> None:
        """Pause so this host sees at most one request per max(minimum, Crawl-delay) seconds."""
        host = urlparse(url).netloc
        rp = self._cache.get(host)
        key = self._key(host)
        delay = max(minimum, float((rp and rp.crawl_delay(ROBOTS_AGENT)) or 0))
        if key != host:
            delay = max(delay, WORKDAY_MIN_GAP)
        self._pace(key, delay)
