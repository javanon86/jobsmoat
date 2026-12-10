"""Readers for hiring systems used heavily by blue-collar and mid-size employers:
ADP Workforce Now, Paylocity, iCIMS, Oracle Recruiting Cloud, Workable and BambooHR.

Each reads one employer's public job list (robots.txt checked and pacing applied by
BoardClient). Lists only, apart from Workable, whose list includes descriptions: reading
every job's detail page would multiply the requests. Board tokens:

    adp        the cid in workforcenow.adp.com/...recruitment.html?cid=...
    paylocity  the GUID in recruiting.paylocity.com/recruiting/jobs/All/<guid>
    icims      the careers host, e.g. careers-acme.icims.com
    oracle     "<host>|<site number>", e.g. ecqz.fa.us2.oraclecloud.com|CX_1
    workable   the account in apply.workable.com/<account>
    bamboohr   the subdomain in <sub>.bamboohr.com
"""

from __future__ import annotations

import html
import json
import logging
import re
from typing import Optional

from bs4 import BeautifulSoup

from ..models import Job
from ..normalize import US_STATES, clean_text, html_to_snippet, html_to_text, normalize_employment, parse_datetime, to_number

log = logging.getLogger(__name__)

MORE_ATS = ("adp", "paylocity", "icims", "oracle", "workable", "bamboohr")
MAX_PAGES = 50

_COUNTRIES = {"us": "US", "usa": "US", "united states": "US", "united states of america": "US",
              "ca": "CA", "can": "CA", "canada": "CA"}


def _state(value: Optional[str]) -> Optional[str]:
    v = (value or "").strip()
    if len(v) == 2 and v.isalpha():
        return v.upper()
    return US_STATES.get(v.lower())


def _country(value: Optional[str]) -> Optional[str]:
    v = (value or "").strip()
    return _COUNTRIES.get(v.lower(), v.upper() if len(v) == 2 else (v or None))


def _job(board, job_id, title, url, id_prefix: Optional[str] = None, **kw) -> Optional[Job]:
    if not job_id or not title or not url:
        return None
    return Job(source=board.ats, source_job_id=f"{id_prefix or board.token}:{job_id}", title=clean_text(title), url=url,
               company=kw.pop("company", None) or board.company_name, **kw)


# ----------------------------------------------------------------------------- ADP

ADP_LIST = "https://workforcenow.adp.com/mascsr/default/careercenter/public/events/staffing/v1/job-requisitions"
ADP_PAGE = 100
_ADP_PERIOD = {"hourly": "hour", "salary": "year", "salaried": "year", "annual": "year", "yearly": "year",
               "weekly": "week", "monthly": "month", "daily": "day"}


def _adp_field(item: dict, group: str, name: str, key: str):
    for f in (item.get("customFieldGroup") or {}).get(group) or []:
        if (f.get("nameCode") or {}).get("codeValue") == name:
            return f.get(key)
    return None


def parse_adp(item: dict, board) -> Optional[Job]:
    loc = (item.get("requisitionLocations") or [{}])[0]
    addr = loc.get("address") or {}
    label = clean_text((loc.get("nameCode") or {}).get("shortName"))
    country = _country(label.rsplit(",", 1)[-1]) if label and "," in label else None
    pay = item.get("payGradeRange") or {}
    lo = to_number((pay.get("minimumRate") or {}).get("amountValue")) or None
    hi = to_number((pay.get("maximumRate") or {}).get("amountValue")) or None
    salary_type = (_adp_field(item, "codeFields", "SalaryType", "shortName") or "").lower()
    item_id = item.get("itemID")
    return _job(
        board, item_id, item.get("requisitionTitle"),
        f"https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid={board.token}&jobId={item_id}&lang=en_US",
        location_text=label, city=clean_text(addr.get("cityName")) or None,
        state=_state((addr.get("countrySubdivisionLevel1") or {}).get("codeValue")), country=country,
        employment_type=normalize_employment((item.get("workLevelCode") or {}).get("shortName")),
        salary_min=lo, salary_max=hi, salary_period=_ADP_PERIOD.get(salary_type) if (lo or hi) else None,
        department=_adp_field(item, "stringFields", "JobClass", "stringValue"),
        posted_at=parse_datetime(item.get("postDate")),
    )


def fetch_adp(client, board) -> list[Job]:
    jobs, skip = [], 0
    for _ in range(MAX_PAGES):
        data = client.get(ADP_LIST, params={"cid": board.token, "lang": "en_US", "locale": "en_US",
                                           "$top": ADP_PAGE, "$skip": skip})
        rows = (data or {}).get("jobRequisitions") or []
        jobs.extend(j for j in (parse_adp(r, board) for r in rows) if j)
        if len(rows) < ADP_PAGE:
            break
        skip += ADP_PAGE
    return jobs


# ----------------------------------------------------------------------------- Paylocity

_PAGE_DATA = re.compile(r"window\.pageData\s*=\s*(\{.*?\});\s*(?:</script>|\n)", re.S)
_OG_TITLE = re.compile(r'<meta property="og:title" content="([^"]+)"')


def parse_paylocity_page(text: str, board) -> list[Job]:
    m = _PAGE_DATA.search(text or "")
    if not m:
        return []
    data = json.loads(m.group(1))
    t = _OG_TITLE.search(text)
    company = html.unescape(t.group(1)).rsplit(" - Job Opportunities", 1)[0].strip() if t else None
    jobs = []
    for r in data.get("Jobs") or []:
        loc = r.get("JobLocation") or {}
        city, state = clean_text(loc.get("City")) or None, _state(loc.get("State"))
        place = ", ".join(p for p in (city, state) if p) or clean_text(r.get("LocationName")) or None
        job = _job(board, r.get("JobId"), r.get("JobTitle"),
                   f"https://recruiting.paylocity.com/Recruiting/Jobs/Details/{r.get('JobId')}",
                   company=company, location_text=place, city=city, state=state, country=_country(loc.get("Country")),
                   workplace_type="remote" if r.get("IsRemote") else None,
                   department=clean_text(r.get("HiringDepartment")) or None,
                   posted_at=parse_datetime(r.get("PublishedDate")),
                   description_snippet=html_to_snippet(r.get("Description")) if r.get("Description") else None)
        if job:
            jobs.append(job)
    return jobs


def fetch_paylocity(client, board) -> list[Job]:
    text = client.get_text(f"https://recruiting.paylocity.com/recruiting/jobs/All/{board.token}")
    return parse_paylocity_page(text, board)


# ----------------------------------------------------------------------------- iCIMS

_ICIMS_LINK = re.compile(r"/jobs/(\d+)/[^/?#\"']+/job")
_ICIMS_LOC = re.compile(r"\b(US|USA|CA)-([A-Z]{2})-([A-Za-z0-9 .'&()/-]+?)(?=\s{2,}|\s*\||\s*$|\s+(?:ID|Category|Posted|Type)\b)")
_DATE = re.compile(r"\b(\d{1,2}/\d{1,2}/\d{4})\b")


def parse_icims_page(text: str, board) -> list[Job]:
    soup = BeautifulSoup(text or "", "html.parser")
    jobs, seen = [], set()
    for a in soup.find_all("a", href=_ICIMS_LINK):
        job_id = _ICIMS_LINK.search(a["href"]).group(1)
        if job_id in seen:
            continue
        title = clean_text(re.sub(r"^\s*Title\s*", "", a.get_text(" ")))
        if not title:
            continue
        seen.add(job_id)
        row = a.find_parent(class_=re.compile(r"iCIMS_JobListingRow|row")) or a.parent
        row_text = clean_text(row.get_text("  ")) if row else ""
        city = state = country = None
        m = _ICIMS_LOC.search(row_text or "")
        if m:
            country, state, city = _country(m.group(1)), m.group(2), clean_text(m.group(3))
        d = _DATE.search(row_text or "")
        jobs.append(_job(board, job_id, title, f"https://{board.token}/jobs/{job_id}/job",
                         company=board.company_name if board.company_name != board.token else _icims_company(board.token),
                         location_text=", ".join(p for p in (city, state) if p) or None, city=city, state=state,
                         country=country, posted_at=parse_datetime(d.group(1)) if d else None))
    return [j for j in jobs if j]


def _icims_company(host: str) -> str:
    sub = host.split(".")[0]
    return re.sub(r"^(careers|jobs|external|uscareers|careers-us)-", "", sub)


def fetch_icims(client, board) -> list[Job]:
    jobs: dict[str, Job] = {}
    for page in range(MAX_PAGES):
        text = client.get_text(f"https://{board.token}/jobs/search", params={"ss": 1, "in_iframe": 1, "pr": page})
        found = parse_icims_page(text, board)
        new = [j for j in found if j.source_job_id not in jobs]
        if not new:
            break
        jobs.update((j.source_job_id, j) for j in new)
    return list(jobs.values())


# ----------------------------------------------------------------------------- Oracle Recruiting Cloud

ORACLE_PAGE = 100


def parse_oracle(r: dict, board, host: str, site: str) -> Optional[Job]:
    place = clean_text(r.get("PrimaryLocation")) or None
    parts = [p.strip() for p in (place or "").split(",")]
    city = parts[0] if len(parts) >= 3 else None
    state = _state(parts[-2]) if len(parts) >= 2 else None
    workplace = (r.get("WorkplaceType") or r.get("WorkplaceTypeCode") or "").lower()
    # One Oracle tenant often has several career sites listing the same requisitions:
    # the id is per host, so a requisition counts once however many sites show it.
    return _job(board, r.get("Id"), r.get("Title"),
                f"https://{host}/hcmUI/CandidateExperience/en/sites/{site}/job/{r.get('Id')}", id_prefix=host,
                company=clean_text(r.get("LegalEmployer") or r.get("BusinessUnit")) or None,
                location_text=place, city=city, state=state, country=_country(r.get("PrimaryLocationCountry")),
                workplace_type="remote" if "remote" in workplace else ("hybrid" if "hybrid" in workplace else None),
                employment_type=normalize_employment(r.get("JobSchedule") or r.get("WorkerType")),
                department=clean_text(r.get("JobFamily") or r.get("Department")) or None,
                description_snippet=clean_text(r.get("ShortDescriptionStr")) or None,
                description_text=clean_text(r.get("ShortDescriptionStr")) or None,
                posted_at=parse_datetime(r.get("PostedDate")))


def fetch_oracle(client, board) -> list[Job]:
    host, site = board.token.split("|", 1)
    url = f"https://{host}/hcmRestApi/resources/latest/recruitingCEJobRequisitions"
    jobs, offset = [], 0
    for _ in range(MAX_PAGES):
        data = client.get(url, params={"onlyData": "true", "expand": "requisitionList.secondaryLocations",
                                       "finder": f"findReqs;siteNumber={site},limit={ORACLE_PAGE},offset={offset}"})
        item = ((data or {}).get("items") or [{}])[0]
        rows = item.get("requisitionList") or []
        jobs.extend(j for j in (parse_oracle(r, board, host, site) for r in rows) if j)
        total = int(item.get("TotalJobsCount") or 0)
        offset += ORACLE_PAGE
        if not rows or offset >= total:
            break
    return jobs


# ----------------------------------------------------------------------------- Workable

def parse_workable(payload: dict, board) -> list[Job]:
    company = clean_text(payload.get("name")) or None
    jobs = []
    for r in payload.get("jobs") or []:
        state, country = _state(r.get("state")), _country(r.get("country"))
        locs = r.get("locations") or []
        if not state and locs:
            state = _state(locs[0].get("region"))
            country = country or _country(locs[0].get("countryCode"))
        desc = r.get("description")
        job = _job(board, r.get("shortcode"), r.get("title"), r.get("url") or r.get("shortlink"), company=company,
                   location_text=", ".join(p for p in (r.get("city"), r.get("state"), r.get("country")) if p) or None,
                   city=clean_text(r.get("city")) or None, state=state, country=country,
                   workplace_type="remote" if r.get("telecommuting") else None,
                   employment_type=normalize_employment(r.get("employment_type")),
                   department=clean_text(r.get("department")) or None,
                   description_snippet=html_to_snippet(desc) if desc else None,
                   description_text=html_to_text(desc) if desc else None,
                   posted_at=parse_datetime(r.get("published_on") or r.get("created_at")))
        if job:
            jobs.append(job)
    return jobs


def fetch_workable(client, board) -> list[Job]:
    data = client.get(f"https://apply.workable.com/api/v1/widget/accounts/{board.token}", params={"details": "true"})
    return parse_workable(data or {}, board)


# ----------------------------------------------------------------------------- BambooHR

def parse_bamboohr(payload: dict, board) -> list[Job]:
    jobs = []
    for r in payload.get("result") or []:
        ats_loc, loc = r.get("atsLocation") or {}, r.get("location") or {}
        city = clean_text(ats_loc.get("city") or loc.get("city")) or None
        state = _state(ats_loc.get("state") or loc.get("state"))
        country = _country(ats_loc.get("country")) or ("US" if state else None)
        job = _job(board, r.get("id"), r.get("jobOpeningName"), f"https://{board.token}.bamboohr.com/careers/{r.get('id')}",
                   location_text=", ".join(p for p in (city, loc.get("state")) if p) or None,
                   city=city, state=state, country=country,
                   workplace_type="remote" if r.get("isRemote") else None,
                   employment_type=normalize_employment(r.get("employmentStatusLabel")),
                   department=clean_text(r.get("departmentLabel")) or None)
        if job:
            jobs.append(job)
    return jobs


def fetch_bamboohr(client, board) -> list[Job]:
    return parse_bamboohr(client.get(f"https://{board.token}.bamboohr.com/careers/list") or {}, board)


FETCHERS = {"adp": fetch_adp, "paylocity": fetch_paylocity, "icims": fetch_icims, "oracle": fetch_oracle,
            "workable": fetch_workable, "bamboohr": fetch_bamboohr}
