"""Cleaning helpers shared by every source: text, locations, salaries, dedupe keys."""

from __future__ import annotations

import hashlib
import html
import re
from datetime import datetime, timezone
from typing import Optional

from bs4 import BeautifulSoup

from .models import Job

US_STATES = {
    "alabama": "AL", "alaska": "AK", "arizona": "AZ", "arkansas": "AR", "california": "CA",
    "colorado": "CO", "connecticut": "CT", "delaware": "DE", "district of columbia": "DC",
    "florida": "FL", "georgia": "GA", "hawaii": "HI", "idaho": "ID", "illinois": "IL",
    "indiana": "IN", "iowa": "IA", "kansas": "KS", "kentucky": "KY", "louisiana": "LA",
    "maine": "ME", "maryland": "MD", "massachusetts": "MA", "michigan": "MI", "minnesota": "MN",
    "mississippi": "MS", "missouri": "MO", "montana": "MT", "nebraska": "NE", "nevada": "NV",
    "new hampshire": "NH", "new jersey": "NJ", "new mexico": "NM", "new york": "NY",
    "north carolina": "NC", "north dakota": "ND", "ohio": "OH", "oklahoma": "OK", "oregon": "OR",
    "pennsylvania": "PA", "rhode island": "RI", "south carolina": "SC", "south dakota": "SD",
    "tennessee": "TN", "texas": "TX", "utah": "UT", "vermont": "VT", "virginia": "VA",
    "washington": "WA", "west virginia": "WV", "wisconsin": "WI", "wyoming": "WY",
    "puerto rico": "PR",
}
STATE_CODES = set(US_STATES.values())

_WS = re.compile(r"\s+")
_COMPANY_SUFFIX = re.compile(r"\b(inc|llc|l\.l\.c|corp|corporation|co|company|ltd|plc|lp|llp)\b\.?", re.I)
_NON_ALNUM = re.compile(r"[^a-z0-9 ]+")


def clean_text(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    value = html.unescape(str(value))
    value = _WS.sub(" ", value).strip()
    return value or None


def html_to_text(raw_html: Optional[str]) -> Optional[str]:
    """The whole description as plain text, line breaks kept, for the posting archive."""
    if not raw_html:
        return None
    soup = BeautifulSoup(html.unescape(raw_html), "html.parser")
    lines = (clean_text(line) for line in soup.get_text("\n").splitlines())
    text = "\n".join(line for line in lines if line)
    return text or None


def html_to_snippet(raw_html: Optional[str], limit: int = 280) -> Optional[str]:
    """Turn an HTML description into a short plain-text snippet."""
    if not raw_html:
        return None
    # Some APIs (Greenhouse) return HTML that is itself HTML-escaped.
    text = BeautifulSoup(html.unescape(raw_html), "html.parser").get_text(" ")
    text = clean_text(text)
    if not text:
        return None
    if len(text) <= limit:
        return text
    cut = text[:limit].rsplit(" ", 1)[0]
    return cut.rstrip(",.;:") + "…"


_STATE_NAMES = "|".join(sorted((re.escape(n.title()) for n in US_STATES), key=len, reverse=True))
_CITY_STATE = re.compile(
    r"([A-Z][A-Za-z.'\-]+(?:[ \t]+[A-Z][A-Za-z.'\-]+){0,2}),[ \t]*"
    r"(?:([A-Z]{2})(?![A-Za-z\-])|(" + _STATE_NAMES + r")(?![A-Za-z]))"
)


def find_city_state(*texts: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """First "City, ST" or "City, State" found in the given texts, e.g. a title like
    "Licensed Practical Nurse | Joplin, MO". Returns (None, None) if there isn't one."""
    for text in texts:
        for m in _CITY_STATE.finditer(text or ""):
            code = m.group(2)
            state = code if code in STATE_CODES else US_STATES.get((m.group(3) or "").lower())
            if state:
                return m.group(1).strip(), state
    return None, None


# Places outside the US that job boards list without saying the country
_COUNTRIES = {
    "canada": "CA", "united kingdom": "GB", "uk": "GB", "england": "GB", "scotland": "GB", "wales": "GB",
    "ireland": "IE", "germany": "DE", "france": "FR", "spain": "ES", "portugal": "PT", "italy": "IT",
    "netherlands": "NL", "belgium": "BE", "switzerland": "CH", "austria": "AT", "sweden": "SE", "norway": "NO",
    "denmark": "DK", "finland": "FI", "poland": "PL", "czech republic": "CZ", "czechia": "CZ", "romania": "RO",
    "hungary": "HU", "greece": "GR", "turkey": "TR", "israel": "IL", "india": "IN", "china": "CN",
    "japan": "JP", "south korea": "KR", "korea": "KR", "singapore": "SG", "australia": "AU",
    "new zealand": "NZ", "mexico": "MX", "brazil": "BR", "argentina": "AR", "colombia": "CO", "chile": "CL",
    "peru": "PE", "philippines": "PH", "malaysia": "MY", "indonesia": "ID", "thailand": "TH", "vietnam": "VN",
    "united arab emirates": "AE", "uae": "AE", "saudi arabia": "SA", "south africa": "ZA", "nigeria": "NG",
    "kenya": "KE", "egypt": "EG", "pakistan": "PK", "ukraine": "UA", "hong kong": "HK", "taiwan": "TW",
    "costa rica": "CR", "puerto rico": None, "emea": "EMEA", "apac": "APAC", "latam": "LATAM", "europe": "EU",
}
_FOREIGN_CITIES = {
    "london": "GB", "manchester": "GB", "edinburgh": "GB", "dublin": "IE", "toronto": "CA", "vancouver": "CA",
    "montreal": "CA", "montréal": "CA", "calgary": "CA", "ottawa": "CA", "berlin": "DE", "munich": "DE",
    "hamburg": "DE", "frankfurt": "DE", "paris": "FR", "amsterdam": "NL", "madrid": "ES", "barcelona": "ES",
    "lisbon": "PT", "milan": "IT", "zurich": "CH", "stockholm": "SE", "copenhagen": "DK", "warsaw": "PL",
    "krakow": "PL", "kraków": "PL", "prague": "CZ", "bucharest": "RO", "tel aviv": "IL", "bangalore": "IN",
    "bengaluru": "IN", "hyderabad": "IN", "mumbai": "IN", "pune": "IN", "chennai": "IN", "gurgaon": "IN",
    "gurugram": "IN", "noida": "IN", "new delhi": "IN", "delhi": "IN", "tokyo": "JP", "seoul": "KR",
    "shanghai": "CN", "beijing": "CN", "shenzhen": "CN", "sydney": "AU", "melbourne": "AU", "auckland": "NZ",
    "sao paulo": "BR", "são paulo": "BR", "mexico city": "MX", "guadalajara": "MX", "bogota": "CO",
    "bogotá": "CO", "buenos aires": "AR", "manila": "PH", "dubai": "AE", "cape town": "ZA", "lagos": "NG",
}
_PROVINCES = {"ON", "BC", "QC", "AB", "MB", "SK", "NS", "NB", "NL", "PE"}


def foreign_country(text: Optional[str]) -> Optional[str]:
    """The country code when a location names a place outside the US, else None."""
    t = (text or "").lower()
    if not t:
        return None
    for name, code in _COUNTRIES.items():
        if code and re.search(rf"(^|[\s,(/-]){re.escape(name)}($|[\s,)/-])", t):
            return code
    first = re.split(r"[,|/(-]", t)[0].strip()
    if first in _FOREIGN_CITIES:
        return _FOREIGN_CITIES[first]
    if re.search(r",\s*(%s)\b" % "|".join(_PROVINCES), text or ""):
        return "CA"
    return None


def parse_location(text: Optional[str]) -> tuple[Optional[str], Optional[str], Optional[str]]:
    """Best-effort split of a location string into (city, state, country)."""
    text = clean_text(text)
    if not text:
        return None, None, None
    lowered = text.lower()
    if lowered in {"remote", "anywhere", "united states", "usa", "us", "remote - us", "remote, us",
                   "remote (us)", "remote - united states", "remote, united states"}:
        return None, None, "US"

    # Drop ZIP codes and parenthetical notes: "New York, NY 10001 (Hybrid)"
    text = re.sub(r"\(.*?\)", "", text)
    text = re.sub(r"\b\d{5}(-\d{4})?\b", "", text)
    parts = [p.strip() for p in re.split(r"[,|/·]|\s+-\s+", text) if p.strip()]
    parts = [p for p in parts if p.lower() not in {"remote", "hybrid", "on-site", "onsite"}]

    country = "US"
    if parts and parts[-1].lower() in {"united states", "usa", "us", "united states of america"}:
        parts = parts[:-1]

    city = state = None
    # Two-letter codes first, so "New York, NY" reads as city + state
    for i, part in enumerate(parts):
        if len(part) == 2 and part.upper() in STATE_CODES:
            state = part.upper()
            city = parts[i - 1] if i > 0 else None
            break
    if state is None:
        for i, part in enumerate(parts):
            if part.lower() in US_STATES and (i > 0 or len(parts) == 1):
                state = US_STATES[part.lower()]
                city = parts[i - 1] if i > 0 else None
                break
    if state is None and parts:
        # Not a recognizable US location (could be another country)
        foreign = foreign_country(text)
        if foreign:
            country = foreign
            city = parts[0]
        elif len(parts) >= 2 and parts[-1].lower() not in US_STATES:
            country = parts[-1]
            city = parts[0]
        else:
            city = parts[0]
    return clean_text(city), state, country


def detect_workplace(*texts: Optional[str]) -> Optional[str]:
    blob = " ".join(t for t in texts if t).lower()
    if not blob:
        return None
    if "hybrid" in blob:
        return "hybrid"
    if re.search(r"\bremote\b|work from home|\bwfh\b|telework", blob):
        return "remote"
    return None


def normalize_employment(value: Optional[str]) -> Optional[str]:
    if not value:
        return None
    v = value.lower().replace("-", "").replace("_", "").replace(" ", "")
    if "fulltime" in v or v == "permanent":
        return "full_time"
    if "parttime" in v:
        return "part_time"
    if "contract" in v or "contractor" in v:
        return "contract"
    if "temp" in v or "seasonal" in v:
        return "temporary"
    if "intern" in v:
        return "internship"
    return None


def _norm_token(value: Optional[str], drop_suffix: bool = False) -> str:
    if not value:
        return ""
    v = value.lower()
    if drop_suffix:
        v = _COMPANY_SUFFIX.sub(" ", v)
    v = _NON_ALNUM.sub(" ", v)
    return _WS.sub(" ", v).strip()


def make_dedupe_key(title: str, company: Optional[str], city: Optional[str],
                    state: Optional[str], location_text: Optional[str]) -> str:
    where = f"{_norm_token(city)} {_norm_token(state)}".strip() or _norm_token(location_text)
    basis = "|".join([_norm_token(title), _norm_token(company, drop_suffix=True), where])
    return hashlib.sha1(basis.encode("utf-8")).hexdigest()


def parse_datetime(value) -> Optional[datetime]:
    """Accept ISO strings, epoch seconds or epoch milliseconds."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    if isinstance(value, (int, float)):
        seconds = value / 1000 if value > 10_000_000_000 else value
        return datetime.fromtimestamp(seconds, tz=timezone.utc)
    text = str(value).strip().replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(text)
    except ValueError:
        try:
            dt = datetime.strptime(text, "%m/%d/%Y")  # US date, e.g. iCIMS lists
        except ValueError:
            return None
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def to_number(value) -> Optional[float]:
    if value in (None, ""):
        return None
    try:
        number = float(str(value).replace(",", "").replace("$", ""))
    except ValueError:
        return None
    return number if number > 0 else None


def finalize(job: Job) -> Job:
    """Clean every field and compute derived ones. Call on every job before scoring."""
    job.title = clean_text(job.title) or "Untitled role"
    job.company = clean_text(job.company)
    job.location_text = clean_text(job.location_text)
    if not (job.city or job.state):
        job.city, job.state, country = parse_location(job.location_text)
        # Job.country defaults to "US"; a location that names another country wins
        if country and country != "US" and not job.state:
            job.country = country
        job.country = job.country or country
    elif not job.state and job.country in (None, "US"):
        job.country = foreign_country(job.location_text) or job.country
    job.workplace_type = job.workplace_type or detect_workplace(job.location_text, job.title)
    if job.workplace_type is None and (job.city or job.state):
        job.workplace_type = "onsite"
    if job.salary_min and job.salary_max and job.salary_min > job.salary_max:
        job.salary_min, job.salary_max = job.salary_max, job.salary_min
    job.dedupe_key = make_dedupe_key(job.title, job.company, job.city, job.state, job.location_text)
    return job


# ----------------------------------------------------------------------------- pay written in text

_PAY_RANGE = re.compile(
    r"\$\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)\s*(k\b)?"          # $62,868 or $28.50 or $85k
    r"\s*(?:-|–|—|to)\s*"
    r"\$?\s?(\d{1,3}(?:,\d{3})+|\d+(?:\.\d{1,2})?)\s*(k\b)?"
    r"(?:\s*(?:USD|usd))?"
    r"\s*(?:per|/|an|a|an?\s+)?\s*(hour|hr|hourly|year|yr|annually|annual|annum|week|month|day|daily)?",
    re.I,
)
_PERIOD_WORDS = {"hour": "hour", "hr": "hour", "hourly": "hour", "year": "year", "yr": "year",
                 "annually": "year", "annual": "year", "annum": "year", "week": "week",
                 "month": "month", "day": "day", "daily": "day"}


def parse_pay_text(text: Optional[str]) -> tuple[Optional[float], Optional[float], Optional[str]]:
    """First pay range written in a job description, e.g. "$28.50 - $34.00 per hour" or
    "$85K–$105K". New York's pay transparency law means most New York postings have one.
    Returns (min, max, period) or (None, None, None)."""
    if not text:
        return None, None, None
    for m in _PAY_RANGE.finditer(text):
        lo = float(m.group(1).replace(",", "")) * (1000 if m.group(2) else 1)
        hi = float(m.group(3).replace(",", "")) * (1000 if m.group(4) or (m.group(2) and float(m.group(3).replace(",", "")) < 1000) else 1)
        if lo <= 0 or hi < lo or hi > 5 * lo:
            continue
        period = _PERIOD_WORDS.get((m.group(5) or "").lower())
        if period is None:
            period = "hour" if hi < 300 else "year" if hi >= 15000 else None
        if period is None:
            continue
        if period == "hour" and not (7 <= lo <= 500):
            continue
        if period == "year" and not (15000 <= lo <= 2_000_000):
            continue
        return lo, hi, period
    return None, None, None


_WD_LOCATION = re.compile(
    r"^(?:US|USA|U\.S\.|United States(?: of America)?)\s*[-,]\s*([A-Za-z .]+?)\s*[-,]\s*(.+)$", re.I)


def parse_workday_location(text: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    """Workday style locations: "United States - New York - Rochester", "USA-NY-New York",
    "US, NY, Albany". Returns (city, state) or (None, None) when the form isn't one of these."""
    text = clean_text(text)
    if not text:
        return None, None
    m = _WD_LOCATION.match(text)
    if not m:
        return None, None
    state_part = m.group(1).strip()
    state = state_part.upper() if state_part.upper() in STATE_CODES else US_STATES.get(state_part.lower())
    if not state:
        return None, None
    city = re.split(r"\s*[-,]\s*", m.group(2).strip())[0]
    return clean_text(city), state
