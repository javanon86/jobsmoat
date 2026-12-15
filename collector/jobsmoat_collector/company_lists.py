"""Bulk lists of US employers, beyond the SEC and Wikidata (see seeds.py).

OpenStreetMap: businesses mapped with a website (shops, offices, clinics, contractors,
factories, hotels...). One row per website domain: a chain's 400 stores share a domain and
count as one employer, with the store count kept as a size hint. OSM data is ODbL: the
derived company list stays inside JobsMoat and is not published; the job postings we then
read from employers' own job boards are not derived from OSM.

Form 5500 (Department of Labor): nearly every private employer with a retirement or welfare
plan files one. Public domain. No websites, so it finds no boards; it is the frame of all US
employers by industry (NAICS), state and size, used to measure and weight our coverage.
"""

from __future__ import annotations

import csv
import io
import logging
import re
import zipfile
from collections import Counter, defaultdict
from typing import Iterable, Iterator, Optional
from urllib.parse import urlparse

log = logging.getLogger(__name__)

# ----------------------------------------------------------------------------- OpenStreetMap

WEBSITE_KEYS = ("website", "contact:website", "url")
# objects that are employers (a business or an organization with staff), by tag key
EMPLOYER_KEYS = ("shop", "office", "craft", "healthcare", "industrial", "company")
EMPLOYER_VALUES = {
    "amenity": {"restaurant", "cafe", "fast_food", "bar", "pub", "bank", "pharmacy", "clinic", "doctors",
                "dentist", "hospital", "veterinary", "fuel", "car_wash", "car_rental", "childcare",
                "kindergarten", "nursing_home", "social_facility", "school", "college", "university",
                "cinema", "theatre", "nightclub", "ice_cream", "post_office", "marketplace", "vehicle_inspection"},
    "tourism": {"hotel", "motel", "hostel", "guest_house", "museum", "theme_park", "zoo", "aquarium"},
    "leisure": {"fitness_centre", "sports_centre", "golf_course", "water_park", "bowling_alley",
                "amusement_arcade", "ice_rink", "marina"},
    "man_made": {"works"},
    "landuse": {"industrial"},
    "building": {"industrial", "warehouse", "factory", "commercial", "office", "retail", "hospital"},
}
# sites that are not the employer's own (a page on a platform, a listing, a link page)
NOT_OWN_SITE = {
    "facebook.com", "instagram.com", "twitter.com", "x.com", "linkedin.com", "youtube.com", "tiktok.com",
    "yelp.com", "google.com", "goo.gl", "linktr.ee", "tripadvisor.com", "foursquare.com", "wikipedia.org",
    "squareup.com", "square.site", "business.site", "godaddysites.com", "wixsite.com", "weebly.com",
    "blogspot.com", "wordpress.com", "sites.google.com", "doordash.com", "ubereats.com", "grubhub.com",
    "opentable.com", "resy.com", "toasttab.com", "booking.com", "expedia.com", "hotels.com", "zillow.com",
    "realtor.com", "apartments.com", "nextdoor.com", "bbb.org", "mapquest.com",
    "indeed.com", "glassdoor.com", "ziprecruiter.com", "craigslist.org", "etsy.com", "ebay.com",
}
_US_STATES = {"AL", "AK", "AZ", "AR", "CA", "CO", "CT", "DE", "DC", "FL", "GA", "HI", "ID", "IL", "IN", "IA",
              "KS", "KY", "LA", "ME", "MD", "MA", "MI", "MN", "MS", "MO", "MT", "NE", "NV", "NH", "NJ", "NM",
              "NY", "NC", "ND", "OH", "OK", "OR", "PA", "RI", "SC", "SD", "TN", "TX", "UT", "VT", "VA", "WA",
              "WV", "WI", "WY", "PR"}


def site_domain(url: str) -> Optional[str]:
    """The registrable domain of a website tag, or None for platform pages and junk."""
    url = (url or "").strip().split(";")[0].strip()
    if not url or " " in url:
        return None
    if not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    try:
        host = (urlparse(url).hostname or "").lower().removeprefix("www.")
    except ValueError:
        return None
    if "." not in host or re.match(r"^[\d.]+$", host):
        return None
    parts = host.split(".")
    root = ".".join(parts[-3:]) if len(parts) >= 3 and len(parts[-2]) <= 3 and len(parts[-1]) == 2 \
        else ".".join(parts[-2:])
    if root in NOT_OWN_SITE or host in NOT_OWN_SITE:
        return None
    return root


def is_employer(tags: dict) -> Optional[str]:
    """The tag that makes a mapped object an employer ('shop=hardware'), or None."""
    for key in EMPLOYER_KEYS:
        if tags.get(key) and tags[key] not in ("no", "vacant"):
            return f"{key}={tags[key]}"
    for key, values in EMPLOYER_VALUES.items():
        if tags.get(key) in values:
            return f"{key}={tags[key]}"
    return None


def osm_employers(objects: Iterable[dict]) -> list[dict]:
    """One company-list row per website domain, from OSM objects' tags."""
    by_domain: dict[str, dict] = {}
    for tags in objects:
        site = next((tags[k] for k in WEBSITE_KEYS if tags.get(k)), None)
        if not site or not tags.get("name"):
            continue
        kind = is_employer(tags)
        if not kind:
            continue
        dom = site_domain(site)
        if not dom:
            continue
        row = by_domain.setdefault(dom, {"names": Counter(), "urls": Counter(), "states": Counter(),
                                         "kinds": Counter(), "n": 0})
        row["n"] += 1
        row["names"][tags.get("brand") or tags.get("operator") or tags["name"]] += 1
        url = site.strip().split(";")[0].strip()
        row["urls"][url if re.match(r"^https?://", url, re.I) else "https://" + url] += 1
        state = (tags.get("addr:state") or "").strip().upper()
        if state in _US_STATES:
            row["states"][state] += 1
        row["kinds"][kind] += 1
    out = []
    for dom, r in by_domain.items():
        url = r["urls"].most_common(1)[0][0]
        # a chain's store pages differ; its home page is the domain itself
        home = url if r["n"] == 1 else f"https://{dom}/"
        out.append({"source": "osm", "source_id": dom, "name": r["names"].most_common(1)[0][0][:200],
                    "website": home, "cik": None, "ticker": None, "exchange": None, "size_hint": r["n"],
                    "state": r["states"].most_common(1)[0][0] if r["states"] else None,
                    "kind": r["kinds"].most_common(1)[0][0]})
    return out


def read_osm_tags(path: str) -> Iterator[dict]:
    """Tags of every node, way and relation in an OSM file (pyosmium; no geometry)."""
    import osmium

    for obj in osmium.FileProcessor(path):
        tags = obj.tags
        if len(tags):
            yield {t.k: t.v for t in tags}


# ----------------------------------------------------------------------------- Form 5500

FORM5500_URLS = [
    "https://askebsa.dol.gov/FOIA%20Files/{year}/Latest/F_5500_{year}_Latest.zip",
    "https://askebsa.dol.gov/FOIA%20Files/{year}/Latest/F_5500_SF_{year}_Latest.zip",
]
# column names differ between the Form 5500 and the 5500-SF; matched by pattern
COLUMNS = {
    "ein": [r"^(SF_)?SPONS(_DFE)?_EIN$"],
    "name": [r"^(SF_)?SPONSOR(_DFE)?_NAME$"],
    "dba": [r"^(SF_)?SPONS(OR)?(_DFE)?_DBA_NAME$"],
    "city": [r"^(SF_)?SPONS(_DFE)?_(MAIL_)?US_CITY$"],
    "state": [r"^(SF_)?SPONS(_DFE)?_(MAIL_)?US_STATE$"],
    "zip": [r"^(SF_)?SPONS(_DFE)?_(MAIL_)?US_ZIP$"],
    "naics": [r"^(SF_)?BUSINESS_CODE$"],
    "active": [r"^(SF_)?TOT_ACT(IVE)?_PARTCP(_BOY)?_CNT$", r"^(SF_)?TOT_ACTIVE_PARTCP_CNT$"],
    "total": [r"^(SF_)?TOT_PARTCP_BOY_CNT$"],
}


def pick_columns(header: list[str]) -> dict[str, Optional[str]]:
    up = {h.upper(): h for h in header}
    out = {}
    for field, patterns in COLUMNS.items():
        out[field] = next((up[h] for p in patterns for h in up if re.match(p, h)), None)
    return out


def _int(v) -> int:
    try:
        return int(float(v or 0))
    except ValueError:
        return 0


def form5500_rows(lines: Iterable[str], year: int) -> Iterator[dict]:
    reader = csv.DictReader(lines)
    cols = pick_columns(reader.fieldnames or [])
    log.info("Form 5500 columns: %s", cols)
    if not cols["ein"] or not cols["name"]:
        log.warning("Form 5500 file has no EIN or sponsor name column; header: %s", (reader.fieldnames or [])[:60])
        return
    for row in reader:
        ein = re.sub(r"\D", "", row.get(cols["ein"]) or "")
        name = (row.get(cols["name"]) or "").strip()
        if len(ein) != 9 or not name:
            continue
        active = _int(row.get(cols["active"])) if cols["active"] else 0
        total = _int(row.get(cols["total"])) if cols["total"] else 0
        yield {"ein": ein, "name": name[:200], "dba": (row.get(cols["dba"]) or "").strip()[:200] or None,
               "city": (row.get(cols["city"]) or "").strip().title() or None,
               "state": (row.get(cols["state"]) or "").strip().upper()[:2] or None,
               "zip": (row.get(cols["zip"]) or "").strip()[:5] or None,
               "naics": re.sub(r"\D", "", row.get(cols["naics"]) or "")[:6] or None,
               "participants": active or total, "plan_year": year}


def merge_employers(rows: Iterable[dict]) -> list[dict]:
    """One row per EIN: an employer files one form per plan; keep its largest plan's headcount."""
    best: dict[str, dict] = {}
    for r in rows:
        cur = best.get(r["ein"])
        if cur is None or r["participants"] > cur["participants"]:
            merged = dict(r)
            if cur:
                for k in ("dba", "city", "state", "zip", "naics"):
                    merged[k] = merged[k] or cur[k]
            best[r["ein"]] = merged
        else:
            for k in ("dba", "city", "state", "zip", "naics"):
                cur[k] = cur[k] or r[k]
    return list(best.values())


def read_zip_csv(data: bytes) -> Iterator[str]:
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        name = next(n for n in zf.namelist() if n.lower().endswith(".csv"))
        with zf.open(name) as fh:
            yield from io.TextIOWrapper(fh, encoding="latin-1", newline="")


def download_form5500(session, year: int) -> list[dict]:
    rows: list[dict] = []
    for template in FORM5500_URLS:
        url = template.format(year=year)
        resp = session.get(url, timeout=900, headers={"Accept": "*/*"})
        if resp.status_code != 200 or not resp.content.startswith(b"PK"):
            log.warning("Form 5500: %s answered %s", url, resp.status_code)
            continue
        before = len(rows)
        rows.extend(form5500_rows(read_zip_csv(resp.content), year))
        log.info("Form 5500: %s gave %d filings", url.rsplit("/", 1)[-1], len(rows) - before)
    return rows


def size_band(participants: int) -> str:
    for limit, band in ((20, "1-19"), (100, "20-99"), (500, "100-499"), (5000, "500-4,999")):
        if participants < limit:
            return band
    return "5,000+"


# ----------------------------------------------------------------------------- SAM.gov

SAM_EXTRACTS = "https://api.sam.gov/data-services/v1/extracts"
SAM_LAYOUT = ("https://open.gsa.gov/api/sam-entity-extracts-api/v1/"
              "SAM%20Master%20Extract%20Mapping%20v6.0%20Public%20File%20V2%20Layout.xlsx")
# the public extract's fields we use, by the names its layout gives them
SAM_FIELDS = {
    "uei": r"^(UNIQUE ENTITY ID|UEI)",
    "name": r"^LEGAL BUSINESS NAME",
    "dba": r"^DBA NAME",
    "url": r"^(ENTITY|CORPORATE) URL",
    "state": r"^PHYSICAL ADDRESS PROVINCE OR STATE",
    "country": r"^PHYSICAL ADDRESS COUNTRY CODE",
    "naics": r"^PRIMARY NAICS",
}


def sam_positions(layout_xlsx: bytes) -> dict[str, int]:
    """Column positions (0-based) of SAM_FIELDS in the pipe-delimited extract, read from
    the public layout spreadsheet (a row per field: its order number and its name)."""
    import openpyxl

    wb = openpyxl.load_workbook(io.BytesIO(layout_xlsx), read_only=True, data_only=True)
    found: dict[str, int] = {}
    for ws in wb.worksheets:
        for row in ws.iter_rows(values_only=True):
            nums = [c for c in row if isinstance(c, (int, float)) and 1 <= c <= 400]
            texts = [str(c).strip().upper() for c in row if isinstance(c, str)]
            if not nums or not texts:
                continue
            for field, pattern in SAM_FIELDS.items():
                if field not in found and any(re.match(pattern, t) for t in texts):
                    found[field] = int(nums[0]) - 1
        if len(found) == len(SAM_FIELDS):
            break
    return found


def sam_employers(lines: Iterable[str], pos: dict[str, int]) -> list[dict]:
    """One company-list row per website domain, from the SAM public extract (US entities
    with a website)."""
    by_domain: dict[str, dict] = {}
    need = max(pos.values())
    for line in lines:
        if line.startswith(("BOF", "EOF")):
            continue
        f = line.rstrip("\r\n").split("|")
        if len(f) <= need:
            continue
        country = f[pos["country"]].strip().upper() if "country" in pos else "USA"
        if country not in ("USA", "US"):
            continue
        url = f[pos["url"]].strip()
        dom = site_domain(url)
        if not dom:
            continue
        name = (f[pos["dba"]].strip() if "dba" in pos else "") or f[pos["name"]].strip()
        if dom not in by_domain:
            by_domain[dom] = {"source": "sam", "source_id": dom, "name": name.title()[:200],
                              "website": url if re.match(r"^https?://", url, re.I) else "https://" + url,
                              "cik": None, "ticker": None, "exchange": None, "size_hint": None,
                              "state": f[pos["state"]].strip().upper()[:2] if "state" in pos else None,
                              "kind": f"naics={f[pos['naics']].strip()}" if "naics" in pos and f[pos["naics"]].strip()
                              else None}
    return list(by_domain.values())


def _extract_text(data: bytes, depth: int = 0) -> tuple[str, str]:
    """The data file inside SAM's download (a .dat, possibly inside a second zip)."""
    with zipfile.ZipFile(io.BytesIO(data)) as zf:
        names = [n for n in zf.namelist() if not n.endswith("/")]
        log.info("SAM download holds: %s", names[:10])
        for n in names:
            if n.lower().endswith((".dat", ".txt", ".csv")):
                return zf.read(n).decode("utf-8", errors="replace"), n
        for n in names:
            if n.lower().endswith(".zip") and depth < 2:
                return _extract_text(zf.read(n), depth + 1)
        if names:  # a data file without an extension
            return zf.read(names[0]).decode("utf-8", errors="replace"), names[0]
    return "", ""


def download_sam(session, api_key: str, today) -> tuple[list[str], str]:
    """This month's public entity extract (or last month's before it is out): its lines and name."""
    for months_back in (0, 1):
        y, m = today.year, today.month - months_back
        if m == 0:
            y, m = y - 1, 12
        resp = session.get(SAM_EXTRACTS, params={"api_key": api_key, "fileType": "ENTITY", "sensitivity": "PUBLIC",
                                                 "frequency": "MONTHLY", "date": f"{m:02d}/{y}", "version": "V2",
                                                 "charset": "UTF8"},
                           headers={"Accept": "*/*"}, timeout=900)
        if resp.status_code == 200 and resp.content[:2] == b"PK":
            text, name = _extract_text(resp.content)
            if text:
                return text.splitlines(), name
            log.warning("SAM extract %02d/%d: no data file in the download", m, y)
        log.warning("SAM extract %02d/%d: HTTP %s %s", m, y, resp.status_code, resp.text[:200])
    return [], ""
