"""Shared HTTP session with retries, timeouts and polite pacing."""

from __future__ import annotations

import logging
import time
from typing import Any, Iterable, Optional

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..models import Job

log = logging.getLogger(__name__)

USER_AGENT = "JobsMoatCollector/0.1 (+https://jobsmoat.com)"


def make_session(extra_headers: Optional[dict] = None) -> requests.Session:
    session = requests.Session()
    retry = Retry(
        total=4,
        backoff_factor=1.5,
        status_forcelist=(429, 500, 502, 503, 504),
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
