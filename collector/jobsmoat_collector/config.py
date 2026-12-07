"""Settings from environment variables (or a .env file) plus the bundled data files."""

from __future__ import annotations

import csv
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Optional

from dotenv import load_dotenv

from .sources.ats_boards import Board

DATA_DIR = Path(__file__).parent / "data"

load_dotenv()


def _env(name: str, default: Optional[str] = None) -> Optional[str]:
    value = os.getenv(name, default)
    return value.strip() if isinstance(value, str) and value.strip() else default


def _flag(name: str, default: bool) -> bool:
    value = _env(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def load_search_terms(path: Path = DATA_DIR / "search_terms.txt") -> list[str]:
    terms = []
    for line in path.read_text().splitlines():
        line = line.split("#", 1)[0].strip()
        if line:
            terms.append(line)
    return terms


def load_boards_csv(path: Path = DATA_DIR / "boards.csv") -> list[Board]:
    boards = []
    with path.open() as fh:
        rows = (line for line in fh if line.strip() and not line.lstrip().startswith("#"))
        for row in csv.DictReader(rows):
            if (row.get("enabled") or "true").strip().lower() in {"false", "0", "no"}:
                continue
            boards.append(Board(ats=row["ats"].strip().lower(), token=row["token"].strip(),
                                company_name=row["company_name"].strip()))
    return boards


@dataclass
class Settings:
    database_url: Optional[str] = field(default_factory=lambda: _env("DATABASE_URL"))

    usajobs_api_key: Optional[str] = field(default_factory=lambda: _env("USAJOBS_API_KEY"))
    usajobs_email: Optional[str] = field(default_factory=lambda: _env("USAJOBS_USER_AGENT_EMAIL"))

    # Two-letter states to collect, comma separated; empty = all of the US. JobsMoat starts with New York.
    target_states: tuple[str, ...] = field(default_factory=lambda: tuple(
        s.strip().upper() for s in (_env("TARGET_STATES", "NY") or "").split(",") if s.strip()))
    adzuna_app_id: Optional[str] = field(default_factory=lambda: _env("ADZUNA_APP_ID"))
    adzuna_app_key: Optional[str] = field(default_factory=lambda: _env("ADZUNA_APP_KEY"))
    # sized for Adzuna "API Access" (5,000 a month, 2,000 a week, 500 a day):
    # 4 runs a day x 38 = 152 a day, 1,064 a week, 4,712 in a 31-day month
    adzuna_calls_per_run: int = field(default_factory=lambda: int(_env("ADZUNA_CALLS_PER_RUN", "38")))

    email_alerts_enabled: bool = field(default_factory=lambda: _flag("EMAIL_ALERTS_ENABLED", True))
    imap_host: str = field(default_factory=lambda: _env("ALERTS_IMAP_HOST", "imap.gmail.com"))
    imap_user: Optional[str] = field(default_factory=lambda: _env("ALERTS_IMAP_USER"))
    imap_password: Optional[str] = field(default_factory=lambda: _env("ALERTS_IMAP_PASSWORD"))
    imap_folder: str = field(default_factory=lambda: _env("ALERTS_IMAP_FOLDER", "INBOX"))

    # Jobs not seen again within this many days are hidden from the site
    job_ttl_days: int = field(default_factory=lambda: int(_env("JOB_TTL_DAYS", "21")))
    # Cap keyword searches per run (helps stay inside free API quotas)
    max_keywords: int = field(default_factory=lambda: int(_env("MAX_KEYWORDS_PER_RUN", "40")))
