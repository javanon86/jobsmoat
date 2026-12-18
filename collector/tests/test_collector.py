import email
import json
import os
from email.policy import default as default_policy
from pathlib import Path

import pytest

from jobsmoat_collector.cli import process, rotate
from jobsmoat_collector.models import Job
from jobsmoat_collector.moat import score_job
from jobsmoat_collector.normalize import finalize, html_to_snippet, make_dedupe_key, parse_location
from jobsmoat_collector.sources.adzuna import parse_result
from jobsmoat_collector.sources.ats_boards import Board, parse_board_payload
from jobsmoat_collector.sources.email_alerts import parse_email_message
from jobsmoat_collector.sources.usajobs import parse_item

FIXTURES = Path(__file__).parent / "fixtures"


def load(name):
    return json.loads((FIXTURES / name).read_text())


def load_eml(name):
    return email.message_from_bytes((FIXTURES / name).read_bytes(), policy=default_policy)


def scored(title, **kw):
    return score_job(finalize(Job(source="test", source_job_id="1", title=title, url="-", **kw)))


# ----------------------------------------------------------------------------- normalize

@pytest.mark.parametrize("text,expected", [
    ("Austin, TX", ("Austin", "TX", "US")),
    ("Austin, Texas, United States", ("Austin", "TX", "US")),
    ("New York, NY 10001 (Hybrid)", ("New York", "NY", "US")),
    ("Winston-Salem, NC", ("Winston-Salem", "NC", "US")),
    ("Remote - US", (None, None, "US")),
    ("Toronto, Ontario, Canada", ("Toronto", None, "CA")),
])
def test_parse_location(text, expected):
    assert parse_location(text) == expected


def test_dedupe_key_ignores_case_punctuation_and_company_suffix():
    a = make_dedupe_key("HVAC Technician", "CoolAir, Inc.", "Denver", "CO", None)
    b = make_dedupe_key("hvac technician", "CoolAir", "denver", "co", None)
    assert a == b


def test_html_snippet_unescapes_and_truncates():
    snippet = html_to_snippet("&lt;p&gt;Hello &lt;b&gt;world&lt;/b&gt;&lt;/p&gt;" + " word" * 200, limit=40)
    assert snippet.startswith("Hello world")
    assert snippet.endswith("…") and len(snippet) <= 41


# ----------------------------------------------------------------------------- Moat Score

def test_trades_and_care_score_strong():
    assert scored("Journeyman Electrician").moat_band == "strong"
    assert scored("Registered Nurse - ICU").moat_band == "strong"
    assert scored("Firefighter/EMT").moat_band == "strong"


def test_exposed_roles_score_low():
    for title in ["Receptionist", "Data Entry Clerk", "Customer Service Representative", "Paralegal",
                  "Medical Billing Specialist", "Retail Sales Associate"]:
        assert scored(title).moat_band == "exposed", title


def test_unknown_role_is_neutral_and_low_confidence():
    job = scored("Chief Vibes Officer")
    assert job.moat_score == 50 and job.moat_confidence == "low"


def test_adjustments():
    base = scored("Plumber").moat_score
    assert scored("Licensed Plumber").moat_score > base
    assert scored("Customer Service Representative", location_text="Remote").moat_score < \
        scored("Customer Service Representative").moat_score


def test_order_avoids_false_matches():
    assert scored("Deputy Director of Finance").moat_family != "public_safety"
    assert scored("Pharmacy Technician").moat_family == "pharmacy_tech"
    assert scored("Software Developer").moat_family == "software_it"


def test_scores_stay_in_range():
    for title in ["Senior Licensed Master Electrician Lead", "Entry Level Remote Data Entry Trainee"]:
        assert 5 <= scored(title, location_text="Remote").moat_score <= 95


# ----------------------------------------------------------------------------- API sources

def test_usajobs_parse():
    items = load("usajobs_search.json")["SearchResult"]["SearchResultItems"]
    nurse, contact = [parse_item(i) for i in items]
    assert nurse.title == "Registered Nurse (Med/Surg)"
    assert (nurse.city, nurse.state) == ("Tampa", "FL")
    assert (nurse.salary_min, nurse.salary_max, nurse.salary_period) == (78000, 121000, "year")
    assert nurse.employment_type == "full_time"
    assert contact.workplace_type == "remote"
    assert contact.salary_period == "hour"
    assert "+1 more" in contact.location_text


def test_adzuna_parse_drops_predicted_salary():
    electrician, csr = [parse_result(r) for r in load("adzuna_search.json")["results"]]
    assert (electrician.city, electrician.state) == ("Columbus", "OH")
    assert electrician.salary_min == 62000 and electrician.salary_period == "year"
    assert "commercial" in electrician.description_snippet and "<" not in electrician.description_snippet
    assert csr.salary_min is None


def test_greenhouse_parse():
    jobs = parse_board_payload(Board("greenhouse", "coolair", "CoolAir"), load("greenhouse_board.json"))
    assert len(jobs) == 2
    assert jobs[0].company == "CoolAir Mechanical"
    assert jobs[0].description_snippet.startswith("Diagnose and repair residential HVAC")
    assert jobs[0].source_job_id == "coolair:7001"


def test_lever_parse():
    (job,) = parse_board_payload(Board("lever", "pipeworks", "PipeWorks Plumbing"), load("lever_board.json"))
    assert job.workplace_type == "onsite"
    assert (job.salary_min, job.salary_max, job.salary_period) == (30, 45, "hour")
    assert job.posted_at.year == 2025 or job.posted_at.year == 2026


def test_ashby_parse_skips_unlisted():
    jobs = parse_board_payload(Board("ashby", "motionpt", "Motion PT"), load("ashby_board.json"))
    assert [j.title for j in jobs] == ["Physical Therapist"]
    pt = jobs[0]
    assert (pt.city, pt.state, pt.workplace_type) == ("Boston", "MA", "onsite")
    assert (pt.salary_min, pt.salary_max, pt.salary_period) == (85000, 105000, "year")


# ----------------------------------------------------------------------------- email alerts

def test_indeed_alert():
    jobs = parse_email_message(load_eml("alert_indeed.eml"))
    by_title = {j.title: j for j in jobs}
    assert set(by_title) == {"Commercial Electrician", "Apprentice Electrician", "Data Entry Clerk"}

    ce = by_title["Commercial Electrician"]
    assert ce.source == "email:indeed"
    assert ce.url == "https://www.indeed.com/viewjob?jk=1a2b3c4d5e6f7a8b"  # tracking stripped
    assert (ce.company, ce.location_text) == ("Brightline Electric", "Columbus, OH")
    assert (ce.salary_min, ce.salary_max, ce.salary_period) == (32, 40, "hour")
    assert ce.description_snippet is None

    ae = by_title["Apprentice Electrician"]  # link wrapped in a click tracker
    assert ae.url.endswith("jk=9f8e7d6c5b4a3f2e")
    assert (ae.company, ae.location_text) == ("Volt Services Inc.", "Dublin, OH 43017")


def test_linkedin_alert():
    jobs = parse_email_message(load_eml("alert_linkedin.eml"))
    assert [j.title for j in jobs] == ["Registered Nurse - ICU", "Travel Nurse RN - Med Surg"]
    icu, travel = jobs
    assert icu.url == "https://www.linkedin.com/jobs/view/4123456789"
    assert (icu.company, icu.location_text) == ("Riverside Health System", "Newport News, VA")
    assert travel.location_text == "Norfolk, Virginia, United States"
    assert travel.salary_period == "week"


def test_unknown_sender_ignored():
    msg = load_eml("alert_indeed.eml")
    msg.replace_header("From", "Someone <hello@example.com>")
    assert parse_email_message(msg) == []


# ----------------------------------------------------------------------------- pipeline

def test_process_dedupes_and_prefers_higher_priority():
    a = Job(source="email:indeed", source_job_id="x", title="HVAC Technician", url="u1",
            company="CoolAir Inc", location_text="Denver, CO")
    b = Job(source="greenhouse", source_job_id="y", title="HVAC Technician", url="u2",
            company="CoolAir", location_text="Denver, CO")
    (job,) = process([a, b])
    assert job.source == "greenhouse" and job.moat_score is not None


def test_rotate_covers_all_terms():
    terms = [str(i) for i in range(10)]
    assert sorted(rotate(terms, 100)) == terms
    assert len(rotate(terms, 4)) == 4


# ----------------------------------------------------------------------------- database (optional)

@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="set TEST_DATABASE_URL to run")
def test_database_roundtrip():
    from jobsmoat_collector import db

    conn = db.connect(os.environ["TEST_DATABASE_URL"])
    conn.execute("drop table if exists jobs, employer_boards, ingestion_runs, occupations cascade")
    conn.commit()
    db.apply_schema(conn)
    db.apply_schema(conn)  # idempotent

    email_job, = process([Job(source="email:indeed", source_job_id="jk1", title="HVAC Service Technician",
                              url="https://www.indeed.com/viewjob?jk=jk1", company="CoolAir Mechanical, Inc.",
                              location_text="Denver, CO")])
    assert db.upsert_jobs(conn, [email_job]) == 1

    board = Board("greenhouse", "coolair", "CoolAir")
    gh_jobs = process(parse_board_payload(board, load("greenhouse_board.json")))
    db.upsert_jobs(conn, gh_jobs)

    rows = conn.execute("select source, url, moat_band from jobs order by id").fetchall()
    # The Greenhouse HVAC posting merged into the email row and took over (higher priority)
    assert len(rows) == 2
    assert rows[0][0] == "greenhouse" and "greenhouse.io" in rows[0][1]

    # A job that vanishes from its board is closed
    closed = db.deactivate_missing_from_boards(conn, [board], {"coolair:7001"})
    assert closed == 1
    active = conn.execute("select count(*) from jobs where is_active").fetchone()[0]
    assert active == 1

    # Full-text search column works
    hit = conn.execute("select title from jobs where search_tsv @@ websearch_to_tsquery('english', 'hvac')").fetchone()
    assert hit[0] == "HVAC Service Technician"
    conn.close()


# ----------------------------------------------------------------------------- shared rules

def test_web_rules_file_is_up_to_date():
    from jobsmoat_collector.moat.score import export_rules
    rules_path = Path(__file__).resolve().parents[2] / "web" / "data" / "moat-rules.json"
    assert json.loads(rules_path.read_text()) == json.loads(json.dumps(export_rules())), \
        "Run: python -m jobsmoat_collector export-rules"


def test_moves_point_to_real_families():
    from jobsmoat_collector.moat.moves import MOVES
    from jobsmoat_collector.moat.score import FAMILIES
    keys = {f.key for f in FAMILIES}
    for source, moves in MOVES.items():
        assert source in keys, source
        for move in moves:
            assert move["family"] in keys, (source, move)
            assert move["why"] and move["search"]


# ----------------------------------------------------------------------------- JobsMoat Index (v1)

import shutil
import subprocess

from jobsmoat_collector.index import get_index, score_job as score_with_index
from jobsmoat_collector.index.titles import normalize

INDEX_TITLES = [
    # real posting titles from Adzuna
    "Travel Nurse - RN - ER - Emergency Room - $1694 / Week", "45681 Automotive Technician/Mechanic",
    "43767 Chrysler Certified Automotive Technician", "Licensed Practical Nurse | Joplin, MO | Part-Time Benefited",
    "Physiotherapeut (m/w/d)", "Surg Tech II - Part Time Night - Downey - OR", "General Foreperson",
    "Oshawa, ON, Canada • Diesel Mechanic • Earn $44-46 per hour • Tuition reimbursement",
    "RN - Regional Float Pool - Part Time - Nights - Mercy South and Surrounding Communities",
    "Chief Vibes Officer", "Pipefitter- (Augusta, GA) - Austin Industrial (HAL)",
    "Journeyman Electrician", "Senior Customer Service Rep - Remote", "RN - ICU Nights", "Registered Nurse - Med/Surg",
    "Paralegal II", "CDL-A Truck Driver", "HVAC Service Technician", "Line Cook", "Licensed Master Plumber",
    "Data Entry Clerk", "Software Engineer III", "Store Manager", "Certified Nursing Assistant (CNA)",
    "Firefighter/EMT", "Dental Hygienist", "Phlebotomist", "Welder Fabricator", "Diesel Mechanic", "Receptionist",
    "Claims Adjuster", "Uber Driver", "Chief Vibes Officer", "Sr. HVAC Tech", "Admin Asst", "Cust Svc Rep",
]


def indexed(title, **kw):
    return score_with_index(finalize(Job(source="test", source_job_id="1", title=title, url="-", **kw)))


def test_index_is_bundled():
    index = get_index()
    assert index is not None and len(index.occupations) > 900


def test_index_scores_make_sense():
    electrician, csr, developer = indexed("Journeyman Electrician"), indexed("Customer Service Representative"), indexed("Software Developer")
    assert electrician.soc_code == "47-2111.00" and electrician.moat_band == "strong"
    assert csr.soc_code == "43-4051.00" and csr.moat_band == "exposed"
    assert developer.moat_score < electrician.moat_score
    assert electrician.moat_model_version.startswith("v2")
    assert any(r.startswith("Stays human") for r in electrician.moat_reasons)


def test_index_handles_abbreviations_and_noise():
    assert indexed("Sr. HVAC Tech").soc_code == "49-9021.00"
    assert indexed("Cust Svc Rep - Remote").soc_code == "43-4051.00"


def test_calibration_keeps_people_jobs_up_and_routine_jobs_down():
    from jobsmoat_collector.index import get_index

    occ = get_index().occupations
    score = lambda code: occ[code]["score"]
    assert score("29-1141.00") >= 60  # registered nurses
    assert score("33-3051.00") >= 65  # police patrol officers
    assert score("47-2111.00") >= 80 and score("47-2181.00") >= 80  # electricians, roofers
    assert score("53-3032.00") < score("47-2111.00") - 20  # truck drivers: self-driving factor
    assert score("51-6031.00") < 55  # sewing machine operators: robotics factor
    assert score("43-4051.00") < 25  # customer service representatives


def test_rescore_fills_city_and_updates_scores():
    from jobsmoat_collector import db
    from jobsmoat_collector.index import score_job

    conn = db.connect(os.environ["TEST_DATABASE_URL"])
    conn.execute("drop table if exists jobs, employer_boards, ingestion_runs, occupations cascade")
    conn.commit()
    db.apply_schema(conn)
    job, = process([Job(source="adzuna", source_job_id="a1", url="https://www.adzuna.com/x/a1",
                        title="Licensed Practical Nurse | Joplin, MO | Part-Time Benefited", location_text="US")])
    db.upsert_jobs(conn, [job])
    conn.execute("update jobs set moat_score = 1, moat_model_version = 'old'")
    conn.commit()
    assert db.rescore_jobs(conn, score_job) == (1, 1)
    city, state, loc, score, code = conn.execute(
        "select city, state, location_text, moat_score, soc_code from jobs").fetchone()
    assert (city, state, loc, code) == ("Joplin", "MO", "Joplin, MO", "29-2061.00")
    assert score > 50


def test_adzuna_finds_city_in_title_when_location_is_only_us():
    from jobsmoat_collector.sources.adzuna import parse_result

    job = parse_result({"id": 9, "title": "Pipefitter- (Augusta, GA) - Austin Industrial",
                        "redirect_url": "https://www.adzuna.com/x/9", "location": {"display_name": "US", "area": ["US"]}})
    assert (job.city, job.state, job.location_text) == ("Augusta", "GA", "Augusta, GA")


def test_adzuna_keeps_jobs_when_a_later_request_fails(monkeypatch):
    import requests
    from jobsmoat_collector.sources import adzuna

    calls = []

    def fake(session, url, params=None, pause=0):
        calls.append(params["what_phrase"])
        if len(calls) > 1:
            raise requests.exceptions.RetryError("too many 503 error responses")
        return {"results": [{"id": "1", "title": "Electrician", "redirect_url": "https://www.adzuna.com/x/1",
                             "location": {"display_name": "Columbus, Ohio", "area": ["US", "Ohio", "Franklin County", "Columbus"]}}]}

    monkeypatch.setattr(adzuna, "get_json", fake)
    src = adzuna.AdzunaSource("id", "key", ["electrician", "plumber", "welder"], max_pages=1, max_calls=3)
    jobs = list(src.fetch())
    assert len(jobs) == 1 and len(calls) == 2


def test_new_york_regions_and_state_filter():
    from jobsmoat_collector import ny
    from jobsmoat_collector.cli import process

    assert ny.locate("Brooklyn") == ("Kings", "New York City")
    assert ny.locate(None, "Erie County") == ("Erie", "Western New York")
    assert ny.locate("Nowhere", None, "Long Island, NY") == (None, "Long Island")
    assert sum(len(c) for c in ny.REGIONS.values()) == 62
    jobs = process([
        Job(source="adzuna", source_job_id="1", url="https://x/1", title="Electrician", location_text="Hauppauge, NY"),
        Job(source="adzuna", source_job_id="2", url="https://x/2", title="Electrician", location_text="Austin, TX"),
    ], ("NY",))
    assert [(j.city, j.county, j.region) for j in jobs] == [("Hauppauge", "Suffolk", "Long Island")]


def test_long_posting_titles_match_their_occupation():
    from jobsmoat_collector.index import get_index

    m = get_index().matcher
    assert m.match("Travel Nurse - RN - ER - Emergency Room - $1694 / Week").code == "29-1141.00"
    assert m.match("45681 Automotive Technician/Mechanic").code == "49-3023.00"
    assert m.match("Licensed Practical Nurse | Joplin, MO | Part-Time Benefited").code == "29-2061.00"
    assert m.match("Physiotherapeut (m/w/d)") is None
    assert m.match("Chief Vibes Officer") is None


def test_unmatched_titles_fall_back_to_rules():
    job = indexed("Chief Vibes Officer")
    assert job.soc_code is None and job.moat_model_version.startswith("v0")


def test_remote_and_license_adjust_index_score():
    base = indexed("Plumber").moat_score
    assert indexed("Licensed Plumber").moat_score > base
    assert indexed("Customer Service Representative", workplace_type="remote").moat_score <= indexed("Customer Service Representative").moat_score


@pytest.mark.skipif(shutil.which("node") is None, reason="node not installed")
def test_website_title_matcher_matches_python():
    """web/lib/titles.ts must give the same answers as index/titles.py."""
    web = Path(__file__).resolve().parents[2] / "web"
    script = (
        "import { TitleMatcher, normalize } from './lib/titles.ts';"
        "import fs from 'node:fs';"
        "const data = JSON.parse(fs.readFileSync('./data/index/titles.json', 'utf8'));"
        "const m = new TitleMatcher(data.titles);"
        "const titles = JSON.parse(process.argv[1]);"
        "console.log(JSON.stringify(titles.map(t => { const r = m.match(t); return [normalize(t), r ? r.code : null, r ? r.score : null]; })));"
    )
    out = subprocess.run(["node", "--experimental-strip-types", "--no-warnings", "--input-type=module", "-e", script,
                          json.dumps(INDEX_TITLES)], cwd=web, capture_output=True, text=True, check=True)
    js = json.loads(out.stdout)
    index = get_index()
    for title, (js_key, js_code, js_score) in zip(INDEX_TITLES, js):
        py = index.matcher.match(title)
        assert normalize(title) == js_key, title
        assert (py.code if py else None) == js_code, title
        assert (round(py.score, 6) if py else None) == js_score, title


# ----------------------------------------------------------------------------- free web collector

from datetime import date as _date

from jobsmoat_collector.discovery import in_shard, token_from_url
from jobsmoat_collector.normalize import parse_pay_text, parse_workday_location
from jobsmoat_collector.sources.ats_boards import (apply_workday_detail, parse_workday_posting,
                                                   workday_ny_facets, workday_public)
from jobsmoat_collector.sources.gov import agency_name, parse_nyc_rows, parse_state_detail, parse_state_table, state_agency


@pytest.mark.parametrize("text,expected", [
    ("Pay range: $28.50 - $34.00 per hour", (28.5, 34.0, "hour")),
    ("The salary range is $62,868 – $72,298.", (62868, 72298, "year")),
    ("$85K–$105K annually", (85000, 105000, "year")),
    ("401k match and a $500 sign-on bonus", (None, None, None)),
])
def test_pay_written_in_text(text, expected):
    assert parse_pay_text(text) == expected


def test_workday_locations():
    assert parse_workday_location("United States - New York - Rochester") == ("Rochester", "NY")
    assert parse_workday_location("USA-NY-New York") == ("New York", "NY")
    assert parse_workday_location("Remote") == (None, None)


@pytest.mark.parametrize("ats,url,token", [
    ("greenhouse", "https://boards.greenhouse.io/acmehvac/jobs/4012345", "acmehvac"),
    ("greenhouse", "https://boards.greenhouse.io/embed/job_board?for=NorthwellHealth", "northwellhealth"),
    ("greenhouse", "https://job-boards.greenhouse.io/robots.txt", None),
    ("lever", "https://jobs.lever.co/PipeWorks/2b1c-uuid", "pipeworks"),
    ("ashby", "https://jobs.ashbyhq.com/Ramp/abc", "Ramp"),
    ("workday", "https://pfizer.wd1.myworkdayjobs.com/en-US/PfizerCareers/job/United-States---New-York/Nurse_R123", "pfizer/wd1/PfizerCareers"),
    ("workday", "https://nyp.wd1.myworkdayjobs.com/wday/cxs/nyp/nypcareers/jobs", None),
    ("workday", "https://example.com/careers", None),
])
def test_board_ids_from_captured_urls(ats, url, token):
    assert token_from_url(ats, url) == token


def test_shards_split_every_board_once():
    keys = [f"greenhouse/b{i}" for i in range(200)]
    seen = [k for i in range(4) for k in keys if in_shard(k, (i, 4))]
    assert sorted(seen) == sorted(keys)


WORKDAY_LIST = {
    "total": 3,
    "facets": [
        {"facetParameter": "jobFamilyGroup", "values": [{"descriptor": "Nursing", "id": "f1", "count": 40}]},
        {"facetParameter": "locationMainGroup", "values": [
            {"facetParameter": "locations", "values": [
                {"descriptor": "New York, NY", "id": "loc-nyc", "count": 2},
                {"descriptor": "USA - New York - Rochester", "id": "loc-roc", "count": 1},
                {"descriptor": "Boston, MA", "id": "loc-bos", "count": 9}]}]},
    ],
    "jobPostings": [
        {"title": "Registered Nurse", "externalPath": "/job/New-York-NY/Registered-Nurse_R101",
         "locationsText": "New York, NY", "postedOn": "Posted Today", "bulletFields": ["R101"]},
        {"title": "HVAC Mechanic", "externalPath": "/job/USA---New-York---Rochester/HVAC-Mechanic_R102",
         "locationsText": "2 Locations", "bulletFields": ["R102"]},
    ],
}


def test_workday_finds_new_york_location_filters():
    param, ids, count = workday_ny_facets(WORKDAY_LIST["facets"])
    assert param == "locations" and ids == ["loc-nyc", "loc-roc"] and count == 3


def test_workday_rows_and_detail():
    board = Board("workday", "acme/wd5/External", "acme")
    nurse = parse_workday_posting(WORKDAY_LIST["jobPostings"][0], board)
    assert (nurse.city, nurse.state, nurse.source_job_id) == ("New York", "NY", "acme/wd5/External:R101")
    assert nurse.url == workday_public("acme/wd5/External", "/job/New-York-NY/Registered-Nurse_R101")
    hvac = parse_workday_posting(WORKDAY_LIST["jobPostings"][1], board)
    assert hvac.state is None  # "2 Locations" needs the detail page
    hvac = apply_workday_detail(hvac, {
        "location": "Boston, MA", "additionalLocations": ["USA - New York - Rochester"],
        "jobDescription": "<p>Maintain chillers. Pay: $32.00 - $41.50 per hour.</p>",
        "timeType": "Full time", "startDate": "2026-12-01"})
    assert (hvac.city, hvac.state) == ("Rochester", "NY")
    assert (hvac.salary_min, hvac.salary_max, hvac.salary_period) == (32.0, 41.5, "hour")
    assert hvac.employment_type == "full_time"


def test_nyc_jobs_rows():
    rows = [
        {"job_id": "810533", "agency": "HOUSING PRESERVATION & DVLPMNT", "posting_type": "External",
         "business_title": "Hearing Representative", "full_time_part_time_indicator": "F",
         "salary_range_from": "62868", "salary_range_to": "72298", "salary_frequency": "Annual",
         "work_location": "100 Gold Street", "job_description": "About the Agency: HPD.",
         "posting_date": "2026-11-10T00:00:00.000", "post_until": "10-DEC-2026"},
        {"job_id": "810533", "posting_type": "Internal", "business_title": "Hearing Representative"},
        {"job_id": "700001", "posting_type": "External", "business_title": "Old job", "post_until": "01-JAN-2026"},
    ]
    (job,) = parse_nyc_rows(rows, today=_date(2026, 12, 7))
    assert job.url == "https://cityjobs.nyc.gov/job/810533"
    assert job.company == "NYC Housing Preservation & Development"
    assert (job.salary_min, job.salary_max, job.salary_period, job.employment_type) == (62868, 72298, "year", "full_time")
    assert agency_name("DEPT OF ENVIRONMENT PROTECTION") == "NYC Dept of Environment Protection"


def test_state_jobs_table_and_detail():
    rows = parse_state_table((FIXTURES / "statejobs_table.html").read_text())
    assert [r["id"] for r in rows] == ["230254", "230225"]
    assert rows[0]["county"] == "Herkimer"
    job = parse_state_detail((FIXTURES / "statejobs_detail.html").read_text(), rows[0])
    assert job.company == "NYS Department of Transportation"
    assert (job.city, job.county, job.state) == ("Herkimer", "Herkimer", "NY")
    assert (job.salary_min, job.salary_max, job.salary_period) == (37862, 46843, "year")
    assert job.employment_type == "full_time" and job.workplace_type == "onsite"
    assert job.description_snippet.startswith("Office Assistants perform")
    assert state_agency("Office of Mental Health") == "NYS Office of Mental Health"


@pytest.mark.skipif(not os.getenv("TEST_DATABASE_URL"), reason="needs TEST_DATABASE_URL")
def test_board_discovery_and_complete_feeds_in_database():
    from jobsmoat_collector import db

    conn = db.connect(os.environ["TEST_DATABASE_URL"])
    conn.execute("drop table if exists jobs, employer_boards, ingestion_runs, occupations cascade")
    conn.commit()
    db.apply_schema(conn)
    db.apply_schema(conn)

    db.add_board_candidates(conn, "workday", {"acme/wd5/External": 12, "beta/wd1/Careers": 3})
    db.add_board_candidates(conn, "greenhouse", {"coolair": 4})
    assert db.load_boards(conn) == []  # found boards start switched off
    todo = db.boards_to_check(conn, "workday", stale_days=30, limit=10)
    assert [b.token for b in todo] == ["acme/wd5/External", "beta/wd1/Careers"]  # most-seen first
    db.record_board_check(conn, todo[0], 7, 300, "Acme Health", None)
    db.record_board_check(conn, todo[1], 0, 40, None, None)
    on = db.load_boards(conn, ["workday"])
    assert [(b.token, b.company_name) for b in on] == [("acme/wd5/External", "Acme Health")]
    db.record_board_check(conn, todo[0], None, 0, None, "blocked: 429")  # unreadable: stays on
    assert len(db.load_boards(conn, ["workday"])) == 1
    assert db.boards_to_check(conn, "workday", stale_days=30, limit=10) == []
    # a rate-limited check comes back the next day; a clean one waits for the monthly re-check
    conn.execute("update employer_boards set checked_at = now() - interval '1 day' where ats = 'workday'")
    conn.commit()
    assert [b.token for b in db.boards_to_check(conn, "workday", stale_days=30, limit=10)] == ["acme/wd5/External"]
    db.record_board_check(conn, todo[0], None, 0, None, "blocked: unavailable: robots.txt for acme could not be read")
    conn.execute("update employer_boards set checked_at = now() - interval '1 day' where ats = 'workday'")
    conn.commit()
    assert [b.token for b in db.boards_to_check(conn, "workday", stale_days=30, limit=10)] == ["acme/wd5/External"]
    db.record_board_check(conn, todo[0], None, 0, None, "blocked: robots.txt disallows https://x")
    conn.execute("update employer_boards set checked_at = now() - interval '1 day' where ats = 'workday'")
    conn.commit()
    assert db.boards_to_check(conn, "workday", stale_days=30, limit=10) == []

    jobs = process(parse_nyc_rows([
        {"job_id": str(i), "posting_type": "External", "business_title": f"Inspector {i}", "agency": "BUILDINGS"}
        for i in range(4)]))
    db.upsert_jobs(conn, jobs)
    assert db.active_source_ids(conn, "nycjobs") == frozenset({"0", "1", "2", "3"})
    assert db.touch_jobs(conn, "nycjobs", ["1"]) == 1
    assert db.close_missing(conn, "nycjobs", {"0", "1", "2"}) == 1
    assert db.active_source_ids(conn, "nycjobs") == frozenset({"0", "1", "2"})
    conn.close()


def test_discover_more_searches_each_crawl_once_newest_first():
    import argparse
    from jobsmoat_collector import cli, db
    from jobsmoat_collector.config import Settings

    conn = db.connect(os.environ["TEST_DATABASE_URL"])
    conn.execute("drop table if exists employer_boards, discovery_crawls, cc_board_jobs cascade")
    conn.commit()
    db.apply_schema(conn)
    db.add_board_candidates(conn, "greenhouse", {"known": 2})

    class FakeCC:
        def __init__(self):
            self.asked = []

        def all_crawls(self):
            return ["CC-MAIN-2026-49", "CC-MAIN-2026-44", "CC-MAIN-2019-51"]

        def urls(self, crawl, pattern):
            self.asked.append((crawl, pattern))
            if "greenhouse" in pattern and crawl == "CC-MAIN-2026-44":
                return iter(["https://boards.greenhouse.io/known/jobs/1001", "https://boards.greenhouse.io/fresh/jobs/2002",
                             "https://boards.greenhouse.io/fresh/jobs/2003?gh_src=x", "https://boards.greenhouse.io/fresh"])
            return iter([])

    settings = Settings(database_url=os.environ["TEST_DATABASE_URL"])
    base = dict(ats="greenhouse,ashby", hours=1.0, since=2020)
    cc = FakeCC()
    assert cli.cmd_discover_more(argparse.Namespace(**base, mark_latest_done=1), settings, cc=cc) == 0
    assert cc.asked == []  # only recorded the newest crawl as searched
    assert cli.cmd_discover_more(argparse.Namespace(**base, mark_latest_done=0), settings, cc=cc) == 0
    assert {c for c, _ in cc.asked} == {"CC-MAIN-2026-44"}  # 2019 is older than --since
    assert db.count_boards(conn, "greenhouse") == 2
    row = conn.execute("select boards_found, new_boards from discovery_crawls "
                       "where crawl = 'CC-MAIN-2026-44' and ats = 'greenhouse'").fetchone()
    assert row == (2, 1)
    hist = conn.execute("select crawl_date, board_token, pages, job_ids from cc_board_jobs order by 2").fetchall()
    from datetime import date
    # the fake answers both Greenhouse host patterns, so each page is counted twice
    assert hist == [(date(2026, 10, 26), "fresh", 6, 2), (date(2026, 10, 26), "known", 2, 1)]
    cc.asked.clear()
    cli.cmd_discover_more(argparse.Namespace(**base, mark_latest_done=0), settings, cc=cc)
    assert cc.asked == []  # nothing left to search
    conn.close()


def test_board_client_stops_on_unreadable_robots_and_paces_workday(monkeypatch):
    import time as _time
    from jobsmoat_collector.sources import base as base_mod
    from jobsmoat_collector.sources.ats_boards import BoardBlocked, BoardClient

    calls = []

    class Resp:
        def __init__(self, status, text=""):
            self.status_code, self.text = status, text

    def fake_get(url, timeout=None, headers=None):
        calls.append(url)
        return Resp(429) if "busy" in url else Resp(404)

    monkeypatch.setattr(base_mod.requests, "get", fake_get)
    sleeps = []
    monkeypatch.setattr(base_mod.time, "sleep", lambda s: sleeps.append(s))
    client = BoardClient()
    with pytest.raises(BoardBlocked, match="unavailable"):
        client.get("https://busy.wd1.myworkdayjobs.com/wday/cxs/busy/x/jobs")
    with pytest.raises(BoardBlocked, match="unavailable"):  # remembered: no second robots.txt request
        client.get("https://busy.wd1.myworkdayjobs.com/wday/cxs/busy/x/jobs")
    assert calls == ["https://busy.wd1.myworkdayjobs.com/robots.txt"]
    # a second Workday employer shares the platform's pace
    client.robots._parser("calm.wd5.myworkdayjobs.com")
    assert sleeps and max(sleeps) > 2.5
    # boards never retry a 429
    assert 429 not in client.session.get_adapter("https://x").max_retries.status_forcelist


def test_posting_archive_keeps_new_and_changed_versions_only():
    import os
    from datetime import date

    from jobsmoat_collector import archive, db
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    conn = db.connect(url)
    conn.execute("drop table if exists posting_hashes, archive_chunks, daily_stats cascade")
    conn.commit()
    db.apply_schema(conn)

    def job(i, pay=50000, text="Wire buildings"):
        return Job(source="greenhouse", source_job_id=f"acme:{i}", title=f"Electrician {i}", url=f"https://x/{i}",
                   state="NY", salary_min=pay, salary_period="year", description_text=text)

    saved, seen = archive.record(conn, "ats", [job(1), job(2)], {"acme:3"})
    assert (saved, seen) == (2, 3)
    saved, _ = archive.record(conn, "ats", [job(1), job(2)])
    assert saved == 0  # nothing changed: only the seen list is written
    saved, _ = archive.record(conn, "ats", [job(1), job(2, text="Wire buildings and install solar")])
    assert saved == 1

    rows = conn.execute("select kind, rows, data from archive_chunks order by id").fetchall()
    assert [(k, n) for k, n, _ in rows] == [("postings", 2), ("seen", 3), ("seen", 2), ("postings", 1), ("seen", 2)]
    changed = archive.read_chunk(bytes(rows[3][2]))[0]
    assert changed["change"] == "changed" and "solar" in changed["description_text"]
    assert archive.read_chunk(bytes(rows[1][2]))[0]["ids"] == ["acme:1", "acme:2", "acme:3"]

    # email alerts never keep descriptions
    alert = Job(source="email:indeed", source_job_id="e1", title="Plumber", url="https://x/e1",
                description_text="from an alert", description_snippet="alert")
    archive.record(conn, "email", [alert])
    last = conn.execute("select data from archive_chunks where kind = 'postings' order by id desc limit 1").fetchone()[0]
    rec = archive.read_chunk(bytes(last))[0]
    assert rec["description_text"] is None and rec["description_snippet"] is None

    uploaded = {}
    assert archive.upload_pending(conn, lambda path, data: uploaded.__setitem__(path, data)) == 7
    assert all(p.startswith("jobs/") and p.endswith(".jsonl.gz") for p in uploaded)
    assert conn.execute("select count(*) from archive_chunks where data is not null").fetchone()[0] == 0
    assert archive.upload_pending(conn, lambda p, d: None) == 0
    conn.close()


def test_daily_stats_snapshot():
    import os
    from datetime import date

    from jobsmoat_collector import archive, db
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    conn = db.connect(url)
    conn.execute("drop table if exists jobs, daily_stats cascade")
    conn.commit()
    db.apply_schema(conn)
    jobs = process([
        Job(source="greenhouse", source_job_id="1", title="Electrician", url="https://x/1", location_text="Albany, NY",
            salary_min=30, salary_max=40, salary_period="hour"),
        Job(source="adzuna", source_job_id="2", title="Data Entry Clerk", url="https://x/2", location_text="Buffalo, NY"),
    ])
    db.upsert_jobs(conn, jobs)
    assert archive.snapshot_stats(conn, date(2026, 12, 8)) > 0
    total = conn.execute("select active_jobs, new_jobs, with_pay, median_annual_pay from daily_stats "
                         "where day = '2026-12-08' and dimension = 'all'").fetchone()
    assert total[0] == 2 and total[2] == 1 and float(total[3]) == 35 * 2080
    archive.snapshot_stats(conn, date(2026, 12, 8))  # same day again: updated, not duplicated
    assert conn.execute("select count(*) from daily_stats where dimension = 'all'").fetchone()[0] == 1
    conn.close()


def test_nationwide_archive_goes_straight_to_storage_and_never_touches_jobs(monkeypatch):
    import argparse
    import os

    from jobsmoat_collector import archive, cli, db
    from jobsmoat_collector.config import Settings
    from jobsmoat_collector.sources import ats_boards
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    conn = db.connect(url)
    conn.execute("drop table if exists jobs, employer_boards, posting_hashes, archive_chunks cascade")
    conn.commit()
    db.apply_schema(conn)
    db.add_board_candidates(conn, "greenhouse", {"acme": 5, "beta": 2, "nojobs": 1})
    conn.execute("update employer_boards set total_jobs = 3 where board_token in ('acme', 'beta')")
    conn.execute("update employer_boards set enabled = false, total_jobs = 0 where board_token = 'nojobs'")
    conn.commit()

    def fake_fetch(client, board, known=frozenset(), touched=None, ny_only=True, details=True):
        assert ny_only is False
        if board.token == "beta":
            raise ats_boards.BoardBlocked("403 from beta")
        return [Job(source="greenhouse", source_job_id=f"acme:{i}", title=f"Analyst {i}", url=f"https://x/{i}",
                    location_text=loc, description_text="Model credit risk") for i, loc in
                enumerate(["Austin, TX", "Chicago, IL", "New York, NY"])]

    uploaded = {}
    monkeypatch.setattr(ats_boards, "fetch_board", fake_fetch)
    monkeypatch.setattr(archive, "storage_from_env", lambda: {"bucket": "archive"})
    monkeypatch.setattr(archive, "s3_putter", lambda cfg: lambda path, data: uploaded.__setitem__(path, data))
    monkeypatch.setenv("DATABASE_URL", url)
    args = argparse.Namespace(ats="greenhouse", shard=None, limit=0, chunk=2, hours=1.0)
    assert cli.cmd_archive_national(args, Settings()) == 0

    rows = conn.execute("select kind, rows, data is null, path from archive_chunks order by id").fetchall()
    assert [(k, n) for k, n, _, _ in rows] == [("postings", 3), ("seen", 3)]
    assert all(empty and path in uploaded for _, _, empty, path in rows)  # nothing waits in the database
    states = {r["state"] for path, data in uploaded.items() if "/postings/" in path for r in archive.read_chunk(data)}
    assert states == {"TX", "IL", "NY"}
    assert conn.execute("select count(*) from jobs").fetchone()[0] == 0  # website untouched

    uploaded.clear()  # second day, nothing changed: only the seen list
    assert cli.cmd_archive_national(args, Settings()) == 0
    assert [p for p in uploaded if "/postings/" in p] == []

    # without object storage the chunks wait in the database for archive-upload
    monkeypatch.setattr(archive, "storage_from_env", lambda: None)
    conn.execute("truncate posting_hashes")
    conn.commit()
    before = conn.execute("select max(id) from archive_chunks").fetchone()[0]
    assert cli.cmd_archive_national(args, Settings()) == 0
    waiting = conn.execute("select kind, rows from archive_chunks where id > %s and data is not null "
                           "and uploaded_at is null order by id", (before,)).fetchall()
    assert waiting == [("postings", 3), ("seen", 3)]
    conn.close()


def test_known_ids_leave_unarchived_jobs_to_be_read_again():
    import os

    from jobsmoat_collector import archive, db
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    conn = db.connect(url)
    conn.execute("drop table if exists jobs, posting_hashes, archive_chunks cascade")
    conn.commit()
    db.apply_schema(conn)
    jobs = process([Job(source="statejobs", source_job_id=str(i), title=f"Clerk {i}", url=f"https://x/{i}",
                        city="Albany", state="NY") for i in range(5)])
    db.upsert_jobs(conn, jobs)
    archive.record(conn, "statejobs", jobs[:2])
    known = db.known_ids(conn, "statejobs", backfill=2)
    assert len(known) == 3 and {j.source_job_id for j in jobs[:2]} <= known
    assert db.known_ids(conn, "statejobs", backfill=10) == frozenset(j.source_job_id for j in jobs[:2])
    conn.close()


def test_usajobs_fetch_all_pages_until_short_page(monkeypatch):
    from jobsmoat_collector.sources import usajobs

    def item(i, state="Texas"):
        return {"MatchedObjectId": str(i), "MatchedObjectDescriptor": {
            "PositionTitle": f"Electrician {i}", "PositionURI": f"https://usajobs.gov/job/{i}",
            "OrganizationName": "VA", "PositionLocationDisplay": "Austin, Texas",
            "PositionLocation": [{"CityName": "Austin, Texas", "CountrySubDivisionCode": state}]}}

    pages = {1: [item(1), item(2)], 2: [item(3, "New York")]}
    calls = []

    def fake_get_json(session, url, params=None):
        calls.append(params)
        return {"SearchResult": {"SearchResultCountAll": 3, "SearchResultItems": pages.get(params["Page"], [])}}

    monkeypatch.setattr(usajobs, "get_json", fake_get_json)
    src = usajobs.USAJobsSource("key", "me@example.com", [])
    jobs = list(src.fetch_all(results_per_page=2, cap=10))
    assert [j.source_job_id for j in jobs] == ["1", "2", "3"]
    assert {j.state for j in jobs} == {"TX", "NY"}
    assert all("Keyword" not in c and "LocationName" not in c for c in calls) and len(calls) == 2


def test_usajobs_reads_each_state_when_the_national_total_hits_the_cap(monkeypatch):
    from jobsmoat_collector.sources import usajobs

    def item(i):
        return {"MatchedObjectId": str(i), "MatchedObjectDescriptor": {
            "PositionTitle": "Nurse", "PositionURI": f"https://usajobs.gov/job/{i}", "OrganizationName": "VA",
            "PositionLocation": [{"CityName": "Austin, Texas", "CountrySubDivisionCode": "Texas"}]}}

    calls = []

    def fake_get_json(session, url, params=None):
        calls.append(params)
        if "LocationName" not in params:
            return {"SearchResult": {"SearchResultCountAll": 2, "SearchResultItems": [item(1), item(2)]}}
        extra = [item(2), item(3)] if params["LocationName"] == "Texas" else []  # 2 again: no duplicate
        return {"SearchResult": {"SearchResultCountAll": len(extra), "SearchResultItems": extra}}

    monkeypatch.setattr(usajobs, "get_json", fake_get_json)
    jobs = list(usajobs.USAJobsSource("k", "me@example.com", []).fetch_all(results_per_page=5, cap=2))
    assert sorted(j.source_job_id for j in jobs) == ["1", "2", "3"]
    assert {"Texas", "New York", "California"} <= {c.get("LocationName") for c in calls}


def test_email_alerts_read_opened_messages_and_count_alerts(monkeypatch, caplog):
    import logging

    from jobsmoat_collector.sources import email_alerts

    alert = (b"From: Indeed <alert@indeed.com>\r\nSubject: 5 new jobs\r\nContent-Type: text/html\r\n\r\n"
             b'<a href="https://www.indeed.com/viewjob?jk=abcdef1234567890">Electrician</a><br>Acme - Albany, NY')
    other = b"From: Friend <a@example.com>\r\nSubject: hi\r\n\r\nhello"

    class FakeIMAP:
        def __init__(self, host):
            self.stored = []
        def login(self, u, p): pass
        def select(self, f): pass
        def search(self, charset, *criteria):
            assert "UNSEEN" not in criteria
            return "OK", [b"1 2"]
        def fetch(self, i, what):
            return "OK", [(b"x", alert if i == b"1" else other)]
        def store(self, *a): self.stored.append(a)
        def logout(self): pass

    monkeypatch.setattr(email_alerts.imaplib, "IMAP4_SSL", FakeIMAP)
    with caplog.at_level(logging.INFO):
        jobs = list(email_alerts.EmailAlertsSource("h", "u", "p").fetch())
    assert [j.title for j in jobs] == ["Electrician"]
    assert "job alerts: indeed 1" in caplog.text


def _board(ats, token, name=None):
    from jobsmoat_collector.sources.ats_boards import Board
    return Board(ats=ats, token=token, company_name=name or token)


def test_adp_requisition_parses_pay_place_and_type():
    from jobsmoat_collector.sources.more_boards import parse_adp
    item = {"itemID": "9201067698495_540", "requisitionTitle": "Retail Sales Associate at Loveland ",
            "customFieldGroup": {"codeFields": [{"codeValue": "HR", "nameCode": {"codeValue": "SalaryType"}, "shortName": "Hourly"}],
                                 "stringFields": [{"nameCode": {"codeValue": "JobClass"}, "stringValue": "Sales"}]},
            "payGradeRange": {"minimumRate": {"amountValue": 0.0}, "maximumRate": {"amountValue": 13.0}},
            "postDate": "2026-12-09T21:54:00",
            "requisitionLocations": [{"address": {"cityName": "Loveland", "countrySubdivisionLevel1": {"codeValue": "OH"},
                                                  "postalCode": "45140"}, "nameCode": {"shortName": " Loveland, OH, US"}}],
            "workLevelCode": {"shortName": "Regular Full Time"}}
    job = parse_adp(item, _board("adp", "b2392ef7-b3a9-4810-a630-21c1c5264f12"))
    assert (job.title, job.city, job.state, job.country) == ("Retail Sales Associate at Loveland", "Loveland", "OH", "US")
    assert (job.salary_min, job.salary_max, job.salary_period) == (None, 13.0, "hour")
    assert job.employment_type == "full_time" and job.department == "Sales"
    assert job.source_job_id == "b2392ef7-b3a9-4810-a630-21c1c5264f12:9201067698495_540"
    assert "jobId=9201067698495_540" in job.url and job.posted_at.year == 2026


def test_paylocity_page_data_and_company_from_title():
    from jobsmoat_collector.sources.more_boards import parse_paylocity_page
    page = ('<meta property="og:title" content="PCRK Group - Job Opportunities" />\n<script>\n'
            'window.pageData = {"Jobs":[{"JobId":4724394,"JobTitle":"Floating General Manager","LocationName":"HEADQUARTERS",'
            '"PublishedDate":"2026-12-09T20:00:36-06:00","Description":"","IsRemote":false,"HiringDepartment":null,'
            '"JobLocation":{"City":null,"State":"MD","Country":"USA"}},'
            '{"JobId":3374670,"JobTitle":"Front Desk Sales Associate","PublishedDate":"2026-12-09T18:24:54-06:00",'
            '"IsRemote":true,"JobLocation":{"City":"Strongsville","State":"OH","Country":"USA"}}]};\n</script>')
    jobs = parse_paylocity_page(page, _board("paylocity", "82c2cc31-fe87-4023-ac2b-e0967073cc6b"))
    assert [(j.title, j.city, j.state, j.country, j.company) for j in jobs] == [
        ("Floating General Manager", None, "MD", "US", "PCRK Group"),
        ("Front Desk Sales Associate", "Strongsville", "OH", "US", "PCRK Group")]
    assert jobs[1].workplace_type == "remote" and jobs[0].url.endswith("/Jobs/Details/4724394")


def test_icims_list_rows():
    from jobsmoat_collector.sources.more_boards import parse_icims_page
    page = """<div class="iCIMS_JobListingRow row"><div class="col-xs-12 title">
      <a href="https://careers-allwayscaring.icims.com/jobs/12345/caregiver/job?in_iframe=1"><span>Title</span><h3>Caregiver</h3></a></div>
      <div class="col-xs-6 header left"><span>Location</span><span>US-OH-Columbus</span></div>
      <div class="col-xs-6 header right"><span>Posted Date</span><span>12/8/2026</span></div></div>
      <div class="iCIMS_JobListingRow row"><a href="/jobs/12346/home-health-aide/job">Home Health Aide</a>
      <span>US-PA-Pittsburgh</span></div>"""
    jobs = parse_icims_page(page, _board("icims", "careers-allwayscaring.icims.com"))
    assert [(j.title, j.city, j.state) for j in jobs] == [("Caregiver", "Columbus", "OH"), ("Home Health Aide", "Pittsburgh", "PA")]
    assert jobs[0].company == "allwayscaring" and jobs[0].posted_at.day == 8
    assert jobs[1].url == "https://careers-allwayscaring.icims.com/jobs/12346/job"


def test_oracle_workable_bamboohr():
    from jobsmoat_collector.sources.more_boards import parse_bamboohr, parse_oracle, parse_workable
    o = parse_oracle({"Id": "AUR_XYNN8", "Title": "Electrician", "PostedDate": "2026-12-08", "PrimaryLocationCountry": "US",
                      "PrimaryLocation": "Houston, Texas, United States", "ShortDescriptionStr": "Wire plants.",
                      "WorkplaceType": ""}, _board("oracle", "emit.fa.ca3.oraclecloud.com|CX_2001"),
                     "emit.fa.ca3.oraclecloud.com", "CX_2001")
    assert (o.city, o.state, o.country) == ("Houston", "TX", "US") and o.url.endswith("/sites/CX_2001/job/AUR_XYNN8")
    assert o.source_job_id == "emit.fa.ca3.oraclecloud.com:AUR_XYNN8"  # same requisition on another site: same id
    w = parse_workable({"name": "CSN Collision", "jobs": [{
        "title": "A-Level Auto Body Technician", "shortcode": "0400DC5264", "employment_type": "Full-time",
        "telecommuting": False, "department": "CSN USA Shops", "url": "https://apply.workable.com/j/0400DC5264",
        "published_on": "2026-02-04", "country": "United States", "city": "Rosemount", "state": "Minnesota",
        "description": "<p>Repair vehicles.</p>"}]}, _board("workable", "csncollision"))
    assert [(j.company, j.city, j.state, j.country, j.employment_type) for j in w] == [
        ("CSN Collision", "Rosemount", "MN", "US", "full_time")]
    assert w[0].description_text == "Repair vehicles."
    b = parse_bamboohr({"result": [{"id": "27", "jobOpeningName": "Plumber", "departmentLabel": "Field",
                                    "employmentStatusLabel": "Full-Time", "location": {"city": "Austin", "state": "Texas"},
                                    "atsLocation": {"country": None, "state": None, "city": None}, "isRemote": None}]},
                       _board("bamboohr", "acme"))
    assert [(j.title, j.city, j.state, j.country, j.url) for j in b] == [
        ("Plumber", "Austin", "TX", "US", "https://acme.bamboohr.com/careers/27")]


def test_board_ids_for_new_systems():
    from jobsmoat_collector.discovery import token_from_url as t
    assert t("adp", "https://workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html?cid=B2392EF7-B3A9-4810-A630-21C1C5264F12&ccId=1") == "b2392ef7-b3a9-4810-a630-21c1c5264f12"
    assert t("paylocity", "https://recruiting.paylocity.com/recruiting/jobs/All/82c2cc31-fe87-4023-ac2b-e0967073cc6b/PCRK") == "82c2cc31-fe87-4023-ac2b-e0967073cc6b"
    assert t("paylocity", "https://recruiting.paylocity.com/recruiting/jobs/Details/123") is None
    assert t("icims", "https://careers-acme.icims.com/jobs/123/x/job") == "careers-acme.icims.com"
    assert t("icims", "https://www.icims.com/jobs/1") is None
    assert t("oracle", "https://eeho.fa.us2.oraclecloud.com/hcmUI/CandidateExperience/en/sites/CX_1/job/9") == "eeho.fa.us2.oraclecloud.com|CX_1"
    assert t("workable", "https://apply.workable.com/csncollision/j/ABC/") == "csncollision"
    assert t("workable", "https://apply.workable.com/j/ABC") is None
    assert t("bamboohr", "https://acme.bamboohr.com/careers/12") == "acme"
    assert t("bamboohr", "https://documentation.bamboohr.com/careers") is None


def test_nationwide_workday_is_list_only_and_stops_when_rate_limited(monkeypatch):
    import argparse
    import os

    from jobsmoat_collector import archive, cli, db
    from jobsmoat_collector.config import Settings
    from jobsmoat_collector.sources import ats_boards
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL not set")
    conn = db.connect(url)
    conn.execute("drop table if exists jobs, employer_boards, posting_hashes, archive_chunks cascade")
    conn.commit()
    db.apply_schema(conn)
    db.add_board_candidates(conn, "workday", {f"t{i}/wd1/Careers": 1 for i in range(5)})
    calls = []

    def fake_fetch(client, board, known=frozenset(), touched=None, ny_only=True, details=True):
        assert details is False and ny_only is False
        calls.append(board.token)
        if len(calls) == 2:
            raise ats_boards.BoardBlocked("429 from workday")
        return [Job(source="workday", source_job_id=f"{board.token}:1", title="Nurse", url="https://x",
                    location_text="Albany, NY")]

    monkeypatch.setattr(ats_boards, "fetch_board", fake_fetch)
    monkeypatch.setattr(archive, "storage_from_env", lambda: None)
    monkeypatch.setattr(cli, "RATE_LIMIT_STOP", 1)
    monkeypatch.setattr(cli.time, "sleep", lambda s: None)
    monkeypatch.setenv("DATABASE_URL", url)
    args = argparse.Namespace(ats="workday", shard="0/1", limit=0, chunk=100, hours=1.0)
    assert cli.cmd_archive_national(args, Settings()) == 0
    assert len(calls) == 2  # stopped once the rate-limit budget was used
    rows = dict(conn.execute("select board_token, total_jobs from employer_boards where checked_at is not null").fetchall())
    assert rows[calls[0]] == 1 and rows[calls[1]] == 0
    assert conn.execute("select enabled from employer_boards where board_token = %s", (calls[0],)).fetchone()[0]
    conn.close()


def test_company_pages_and_names_lead_to_boards():
    from jobsmoat_collector.seeds import boards_in_page, careers_links, name_slugs

    html = """<a href="/about">About</a><a href="/careers">Join our team</a>
    <a href="https://boards.greenhouse.io/acme/jobs/123">Engineer</a>
    <iframe src="https://boards.greenhouse.io/embed/job_board?for=acmeembed"></iframe>
    <script>var u = "https://acme.wd5.myworkdayjobs.com/en-US/External/job/NY/123";</script>
    <a href="https://jobs.lever.co/acmelever">Lever</a><a href="https://www.greenhouse.io/blog">x</a>"""
    assert boards_in_page(html, "https://www.acme.com/") == {
        ("greenhouse", "acme"), ("greenhouse", "acmeembed"), ("workday", "acme/wd5/External"), ("lever", "acmelever")}
    assert careers_links(html, "https://www.acme.com/") == ["https://www.acme.com/careers"]
    assert careers_links('<a href="https://other.com/careers">Careers</a>', "https://acme.com/") == []
    assert name_slugs("Acme Widgets, Inc.") == ["acmewidgets", "acme-widgets"]
    assert name_slugs("The Home Depot, Inc.") == ["homedepot", "home-depot"]
    assert name_slugs("Inc.") == []


def test_find_company_boards_in_database():
    import argparse
    from jobsmoat_collector import cli, db
    from jobsmoat_collector.config import Settings
    from jobsmoat_collector.sources.ats_boards import BoardBlocked

    conn = db.connect(os.environ["TEST_DATABASE_URL"])
    conn.execute("drop table if exists employer_boards, company_boards, company_seeds cascade")
    conn.commit()
    db.apply_schema(conn)
    db.add_board_candidates(conn, "greenhouse", {"oldco": 3})

    class Resp:
        def __init__(self, data):
            self.data = data

        def raise_for_status(self):
            pass

        def json(self):
            return self.data

    class FakeSession:
        def get(self, url, **kw):
            if "sec.gov" in url:
                return Resp({"0": {"cik_str": 111, "ticker": "ACME", "title": "Acme Widgets Inc"},
                             "1": {"cik_str": 222, "ticker": "OLD", "title": "Oldco Corp"}})
            return Resp({"results": {"bindings": [
                {"item": {"value": "http://www.wikidata.org/entity/Q1"}, "itemLabel": {"value": "Oldco"},
                 "website": {"value": "https://oldco.com/"}, "cik": {"value": "222"},
                 "ticker": {"value": "OLD"}, "exchangeLabel": {"value": "New York Stock Exchange"}},
                {"item": {"value": "http://www.wikidata.org/entity/Q2"}, "itemLabel": {"value": "Brightco"},
                 "website": {"value": "https://brightco.com/"}}]}})

    class FakeClient:
        def get_text(self, url, **kw):
            return {"https://oldco.com/": '<a href="https://boards.greenhouse.io/oldco">Jobs</a>',
                    "https://brightco.com/": '<a href="/careers">Careers</a>',
                    "https://brightco.com/careers": '<a href="https://apply.workable.com/brightco/">Open roles</a>',
                    }.get(url)

        def get(self, url, **kw):
            if url == "https://boards-api.greenhouse.io/v1/boards/acmewidgets":
                return {"name": "Acme Widgets"}
            if "lever" in url:
                raise BoardBlocked("429 from api.lever.co")
            return None

    settings = Settings(database_url=os.environ["TEST_DATABASE_URL"])
    os.environ["SEC_CONTACT_EMAIL"] = "test@example.com"
    args = argparse.Namespace(load="sec,wikidata", hours=1.0, limit=100, no_guess=False)
    assert cli.cmd_find_company_boards(args, settings, client=FakeClient(), session=FakeSession()) == 0
    seeds = conn.execute("select source, name, website, ticker, check_result from company_seeds order by id").fetchall()
    assert seeds == [("sec", "Acme Widgets Inc", None, "ACME", "found 1"),
                     ("sec", "Oldco Corp", "https://oldco.com/", "OLD", "found 1"),
                     ("wikidata", "Brightco", "https://brightco.com/", None, "found 1")]
    links = conn.execute("select s.ticker, b.ats, b.board_token, b.found_how from company_boards b "
                         "join company_seeds s on s.id = b.seed_id order by 2, 3").fetchall()
    assert links == [("ACME", "greenhouse", "acmewidgets", "name_match"),
                     ("OLD", "greenhouse", "oldco", "website_link"),
                     (None, "workable", "brightco", "website_link")]
    boards = conn.execute("select ats, board_token, found_via, company_name from employer_boards "
                          "order by 1, 2").fetchall()
    assert ("greenhouse", "acmewidgets", "company_name_match", "Acme Widgets Inc") in boards
    assert ("greenhouse", "oldco", "common_crawl", "oldco") in boards  # already known: left as it was
    assert db.seeds_to_check(conn, 10) == []  # all checked; again in 90 days
    conn.close()


def test_osm_businesses_become_one_row_per_website(tmp_path):
    pytest.importorskip("osmium")
    from jobsmoat_collector.company_lists import osm_employers, read_osm_tags, site_domain

    osm = tmp_path / "x.osm"
    osm.write_text("""<?xml version='1.0' encoding='UTF-8'?>
<osm version="0.6">
 <node id="1" lat="40.7" lon="-73.9"><tag k="shop" v="hardware"/><tag k="name" v="Ace Hardware"/>
  <tag k="brand" v="Ace Hardware"/><tag k="website" v="https://www.acehardware.com/store-details/123"/>
  <tag k="addr:state" v="NY"/></node>
 <node id="2" lat="40.8" lon="-73.9"><tag k="shop" v="hardware"/><tag k="name" v="Ace Hardware of Queens"/>
  <tag k="brand" v="Ace Hardware"/><tag k="website" v="acehardware.com/store-details/456"/></node>
 <node id="3" lat="40.8" lon="-73.9"><tag k="craft" v="plumber"/><tag k="name" v="Joe's Plumbing"/>
  <tag k="website" v="http://joesplumbing.com/about"/><tag k="addr:state" v="ny"/></node>
 <node id="4" lat="40.8" lon="-73.9"><tag k="amenity" v="bench"/><tag k="name" v="Bench"/>
  <tag k="website" v="https://bench.example.com"/></node>
 <node id="5" lat="40.8" lon="-73.9"><tag k="amenity" v="restaurant"/><tag k="name" v="Pizza Place"/>
  <tag k="website" v="https://www.facebook.com/pizzaplace"/></node>
</osm>""")
    rows = {r["source_id"]: r for r in osm_employers(read_osm_tags(str(osm)))}
    assert set(rows) == {"acehardware.com", "joesplumbing.com"}
    ace = rows["acehardware.com"]
    assert (ace["name"], ace["website"], ace["size_hint"], ace["state"], ace["kind"]) == \
        ("Ace Hardware", "https://acehardware.com/", 2, "NY", "shop=hardware")
    assert rows["joesplumbing.com"]["website"] == "http://joesplumbing.com/about"
    assert site_domain("shop.example.co.uk") == "example.co.uk"
    assert site_domain("https://linktr.ee/x") is None


def test_form5500_employers_and_coverage_in_database():
    from jobsmoat_collector import cli, db
    from jobsmoat_collector.company_lists import form5500_rows, merge_employers

    csv_text = ("ACK_ID,SPONS_DFE_EIN,SPONSOR_DFE_NAME,SPONS_DFE_DBA_NAME,SPONS_DFE_MAIL_US_CITY,"
                "SPONS_DFE_MAIL_US_STATE,SPONS_DFE_MAIL_US_ZIP,BUSINESS_CODE,TOT_ACTIVE_PARTCP_CNT,TOT_PARTCP_BOY_CNT\n"
                "a,12-3456789,ACME WIDGETS INC,,BUFFALO,NY,14201,332900,850,900\n"
                "b,123456789,ACME WIDGETS INC,,BUFFALO,NY,14201,332900,40,40\n"
                "c,987654321,SMALL SHOP LLC,,ALBANY,NY,12207,445110,,12\n"
                "d,bad,NO EIN CO,,X,NY,1,1,1,1\n")
    rows = list(form5500_rows(csv_text.splitlines(keepends=True), 2024))
    assert len(rows) == 3
    emp = {e["ein"]: e for e in merge_employers(rows)}
    assert emp["123456789"]["participants"] == 850 and emp["987654321"]["participants"] == 12
    sf = ("ACK_ID,SF_SPONS_EIN,SF_SPONSOR_NAME,SF_SPONS_US_CITY,SF_SPONS_US_STATE,SF_SPONS_US_ZIP,"
          "SF_BUSINESS_CODE,SF_TOT_ACT_PARTCP_BOY_CNT\nx,111222333,TINY CO,TROY,NY,12180,238220,7\n")
    assert [r["participants"] for r in form5500_rows(sf.splitlines(keepends=True), 2024)] == [7]

    conn = db.connect(os.environ["TEST_DATABASE_URL"])
    conn.execute("drop table if exists employer_boards, company_boards, company_seeds, employer_universe cascade")
    conn.commit()
    db.apply_schema(conn)
    db.apply_schema(conn)
    assert db.upsert_universe(conn, list(emp.values())) == 2
    db.add_board_candidates(conn, "greenhouse", {"acmewidgets": 1}, names={"acmewidgets": "Acme Widgets, Inc."})
    assert db.bulk_upsert_seeds(conn, [{"source": "osm", "source_id": "acme.com", "name": "Acme",
                                        "website": "https://acme.com/", "size_hint": 3}]) == 1
    assert db.bulk_upsert_seeds(conn, [{"source": "osm", "source_id": "acme.com", "name": "Acme",
                                        "website": "https://acme.com/", "size_hint": 4}]) == 0
    assert [s["name"] for s in db.seeds_to_check(conn, 10, shard=(1, 2))] == \
        (["Acme"] if conn.execute("select id % 2 from company_seeds").fetchone()[0] == 1 else [])
    sql = cli.STATS_QUERIES["Employer universe, Form 5500 (size band / employers / with a board we found, by name / share)"]
    got = conn.execute(sql).fetchall()
    assert [(r[0], r[1], r[2]) for r in got] == [("1 1-19", 1, 0), ("4 500-4,999", 1, 1)]
    conn.close()


def test_career_site_job_markup_and_smartrecruiters():
    from datetime import datetime, timezone
    from jobsmoat_collector.sources.ats_boards import Board
    from jobsmoat_collector.sources.career_sites import (clean_url, fetch_careersite, job_links, jobpostings_in,
                                                         looks_like_job_page, parse_smartrecruiters, _due)

    job_page = """<html><script type="application/ld+json">{"@context":"https://schema.org","@graph":[
      {"@type":"Organization","name":"Acme"},
      {"@type":"JobPosting","title":"Warehouse Associate","datePosted":"2026-12-01",
       "hiringOrganization":{"@type":"Organization","name":"Acme Logistics"},
       "jobLocation":{"@type":"Place","address":{"addressLocality":"Albany","addressRegion":"NY","addressCountry":"US"}},
       "employmentType":"FULL_TIME","baseSalary":{"currency":"USD","value":{"minValue":19,"maxValue":22,"unitText":"HOUR"}},
       "description":"<p>Load trucks.</p>"}]}</script></html>"""
    careers = """<a href="/careers/jobs/12345-warehouse-associate?utm_source=x">Warehouse</a>
      <a href="/careers/jobs/67890-driver">Driver</a><a href="/about">About</a>
      <a href="https://other.com/jobs/55555">Elsewhere</a>"""
    assert len(jobpostings_in(job_page)) == 1
    assert looks_like_job_page("https://acme.com/careers/jobs/12345-warehouse-associate")
    assert not looks_like_job_page("https://acme.com/careers")
    links = job_links(careers, "https://www.acme.com/careers")
    assert [clean_url(u) for u in links] == ["https://www.acme.com/careers/jobs/12345-warehouse-associate",
                                             "https://www.acme.com/careers/jobs/67890-driver"]

    class FakeRobots:
        def _parser(self, host, scheme="https"):
            return None

    class FakeClient:
        robots = FakeRobots()

        def __init__(self):
            self.read = []

        def get_text(self, url, **kw):
            self.read.append(url)
            return careers if url.endswith("/careers") else job_page

    board = Board(ats="careersite", token="https://www.acme.com/careers", company_name="acme.com")
    client = FakeClient()
    jobs = fetch_careersite(client, board)
    assert len(jobs) == 2
    j = jobs[0]
    assert (j.title, j.company, j.city, j.state, j.salary_min, j.salary_max, j.salary_period, j.employment_type) == \
        ("Warehouse Associate", "Acme Logistics", "Albany", "NY", 19, 22, "hour", "full_time")
    assert j.source == "careersite" and j.source_job_id == "https://www.acme.com/careers/jobs/12345-warehouse-associate"
    assert "Load trucks" in j.description_text
    # known pages are not read again unless due for the weekly re-read
    day = datetime(2026, 12, 12, tzinfo=timezone.utc)
    known = frozenset(clean_url(u) for u in links)
    touched: set = set()
    client = FakeClient()
    jobs = fetch_careersite(client, board, known, touched, today=day)
    due = {k for k in known if _due(k, day)}
    assert {j.source_job_id for j in jobs} == due and touched == known - due

    sr = parse_smartrecruiters({"id": "744000", "name": "Line Cook", "releasedDate": "2026-12-01T10:00:00.000Z",
                                "company": {"identifier": "AcmeFoods", "name": "Acme Foods"},
                                "location": {"city": "Buffalo", "region": "NY", "country": "us", "remote": False},
                                "typeOfEmployment": {"label": "Part-time"}, "department": {"label": "Kitchen"}},
                               Board(ats="smartrecruiters", token="AcmeFoods", company_name="AcmeFoods"))
    assert (sr.source_job_id, sr.company, sr.state, sr.country, sr.employment_type, sr.url) == \
        ("AcmeFoods:744000", "Acme Foods", "NY", "US", "part_time", "https://jobs.smartrecruiters.com/AcmeFoods/744000")


def test_company_site_with_job_markup_becomes_a_careersite_board():
    from jobsmoat_collector.discovery import token_from_url
    from jobsmoat_collector.seeds import boards_in_page, scan_website

    assert token_from_url("smartrecruiters", "https://jobs.smartrecruiters.com/AcmeFoods/744000-line-cook") == "AcmeFoods"
    assert boards_in_page('<a href="https://careers.smartrecruiters.com/AcmeFoods">Jobs</a>', "https://acme.com/") == \
        {("smartrecruiters", "AcmeFoods")}
    pages = {
        "https://acme.com/": '<a href="/careers">Careers</a>',
        "https://acme.com/careers": '<a href="/careers/job/4411">Cook</a>',
        "https://acme.com/careers/job/4411": '<script type="application/ld+json">{"@type":"JobPosting","title":"Cook"}</script>',
    }

    class FakeClient:
        def get_text(self, url, **kw):
            return pages.get(url)

    assert scan_website(FakeClient(), "https://acme.com/") == {("careersite", "https://acme.com/careers")}


def test_read_capped_stops_large_or_slow_pages():
    from jobsmoat_collector.sources.ats_boards import read_capped

    class Resp:
        encoding = "utf-8"

        def __init__(self, n):
            self.n = n

        def iter_content(self, size):
            for _ in range(self.n):
                yield b"x" * size

    assert len(read_capped(Resp(10), max_bytes=65536 * 3)) == 65536 * 3
    assert len(read_capped(Resp(2))) == 65536 * 2
    assert len(read_capped(Resp(10 ** 6), max_seconds=0)) == 65536


def test_industry_codes_from_each_source():
    from jobsmoat_collector.industry import from_naics, from_osm_kind, from_sic, from_title

    assert from_naics("622110") == "620000" and from_naics("336111") == "320000" and from_naics("311") == "340000"
    assert from_naics("111110") is None and from_naics("113310") == "110099" and from_naics("921") == "920000"
    assert from_sic("7372") == "510000" and from_sic("7370") == "540099" and from_sic("5812") == "720000"
    assert from_sic("3711") == "320000" and from_sic("2834") == "340000" and from_sic("6022") == "520000"
    assert from_osm_kind("shop=hardware") == "440000" and from_osm_kind("amenity=restaurant") == "720000"
    assert from_osm_kind("craft=plumber") == "230000" and from_osm_kind("healthcare=clinic") == "620000"
    assert from_osm_kind("building=commercial") is None
    assert from_title("Registered Nurse (RN) - ICU") == "620000" and from_title("Line Cook") == "720000"
    assert from_title("CDL-A Truck Driver") == "480099" and from_title("Chief of Staff") is None


def test_jolts_files_and_month_end():
    from datetime import date
    from jobsmoat_collector.jolts import data_files, last_business_day, parse_data, parse_series

    series = parse_series(["series_id\tseasonal\tindustry_code\tstate_code\tarea_code\tsizeclass_code\t"
                           "dataelement_code\tratelevel_code\tfootnote_codes\tbegin_year\tbegin_period\tend_year\t"
                           "end_period\tseries_title\n",
                           "JTS000000000000000JOL\tS\t000000\t00\t00000\t00\tJO\tL\t\t2000\tM12\t2026\tM10\t"
                           "Job openings levels, Total nonfarm\n"])
    assert series[0][:8] == ("JTS000000000000000JOL", "S", "000000", "00", "00000", "00", "JO", "L")
    data = list(parse_data(["series_id\tyear\tperiod\tvalue\tfootnote_codes\n",
                            "JTS000000000000000JOL       \t2026\tM10\t   7700\t\n",
                            "JTS000000000000000JOL\t2026\tM13\t7600\t\n",
                            "JTS000000000000000JOL\t2014\tM01\t4600\t\n"]))
    assert data == [("JTS000000000000000JOL", date(2026, 10, 1), 7700.0, None)]
    assert data_files('<a href="jt.data.0.Current">x</a> <a href="jt.data.1.AllItems">y</a>') == ["jt.data.1.AllItems"]
    assert last_business_day(2026, 12) == date(2026, 12, 31) and last_business_day(2027, 1) == date(2027, 1, 29)


def test_posting_facts_buckets_and_employer_industry():
    import argparse
    from datetime import date, datetime, timezone
    from jobsmoat_collector import archive, cli, db
    from jobsmoat_collector.config import Settings
    from jobsmoat_collector.jolts import snapshot_buckets
    from jobsmoat_collector.models import Job

    conn = db.connect(os.environ["TEST_DATABASE_URL"])
    conn.execute("drop table if exists posting_hashes, archive_chunks, job_buckets, employer_industry, "
                 "employer_universe, company_boards, company_seeds, employer_boards cascade")
    conn.commit()
    db.apply_schema(conn)

    def job(i, company, title, state="NY", country="US", score=40, band="moderate"):
        return Job(source="greenhouse", source_job_id=f"acme:{i}", title=title, url="https://x", company=company,
                   state=state, country=country, moat_score=score, moat_band=band)

    d1 = datetime(2026, 12, 14, 7, tzinfo=timezone.utc)
    d2 = datetime(2026, 12, 15, 7, tzinfo=timezone.utc)
    archive.record(conn, "us-greenhouse", [job(1, "Acme Health Inc", "Registered Nurse"),
                                        job(2, "Acme Health Inc", "Billing Clerk", score=20, band="exposed"),
                                        job(3, "Mystery Co", "Chief of Staff"),
                                        job(4, "Acme Health Inc", "Nurse", country="CA", state=None)], now=d1)
    # next day: job 2 is gone, job 5 is new, jobs 1 and 3 unchanged
    archive.record(conn, "us-greenhouse", [job(1, "Acme Health Inc", "Registered Nurse"),
                                        job(3, "Mystery Co", "Chief of Staff"),
                                        job(5, "Acme Health Inc", "Line Cook")], now=d2)
    row = conn.execute("select first_seen, last_seen, company, title_industry from posting_hashes "
                       "where source_job_id = 'acme:1'").fetchone()
    assert row == (date(2026, 12, 14), date(2026, 12, 15), "Acme Health Inc", "620000")

    conn.execute("insert into employer_universe (ein, name, naics, participants, plan_year) "
                 "values ('123456789', 'ACME HEALTH INC', '622110', 2500, 2024)")
    conn.commit()
    assert cli.cmd_tag_industries(argparse.Namespace(sec_limit=0),
                                  Settings(database_url=os.environ["TEST_DATABASE_URL"])) == 0
    assert conn.execute("select name_key, jolts_industry, source, participants from employer_industry").fetchall() == \
        [("acmehealth", "620000", "form5500", 2500)]

    snapshot_buckets(conn, date(2026, 12, 15))
    rows = conn.execute("select state, jolts_industry, industry_basis, size_band, openings, new_postings, "
                        "closed_postings, exposed from job_buckets order by 2, 3").fetchall()
    assert rows == [("NY", "620000", "employer", "500-4,999", 2, 1, 1, 1 - 1),
                    ("NY", "unknown", "none", "unknown", 1, 0, 0, 0)]
    conn.close()


def test_locations_outside_the_us_are_marked():
    from jobsmoat_collector.models import Job
    from jobsmoat_collector.normalize import finalize, parse_location

    assert parse_location("London, United Kingdom") == ("London", None, "GB")
    assert parse_location("Bengaluru") == ("Bengaluru", None, "IN")
    assert parse_location("Toronto, ON") == ("Toronto", None, "CA")
    assert parse_location("Dublin, OH") == ("Dublin", "OH", "US")
    assert parse_location("Remote - US") == (None, None, "US")
    j = finalize(Job(source="greenhouse", source_job_id="1", title="Engineer", url="x", location_text="Berlin"))
    assert (j.state, j.country) == (None, "DE")
    j = finalize(Job(source="greenhouse", source_job_id="2", title="Engineer", url="x", location_text="Austin, TX"))
    assert (j.state, j.country) == ("TX", "US")



def test_job_ids_in_captured_urls():
    from jobsmoat_collector.discovery import crawl_date, job_id_from_url

    assert job_id_from_url("greenhouse", "https://boards.greenhouse.io/acme/jobs/4012345") == "4012345"
    assert job_id_from_url("greenhouse", "https://boards.greenhouse.io/acme") is None
    assert job_id_from_url("lever", "https://jobs.lever.co/acme/0a1b2c3d-1111-2222-3333-444455556666/apply") == \
        "0a1b2c3d-1111-2222-3333-444455556666"
    assert job_id_from_url("workday", "https://acme.wd5.myworkdayjobs.com/en-US/External/job/New-York-NY/"
                                      "Software-Engineer_R12345") == "r12345"
    assert job_id_from_url("icims", "https://careers-acme.icims.com/jobs/12345/nurse/job") == "12345"
    assert job_id_from_url("paylocity", "https://recruiting.paylocity.com/Recruiting/Jobs/Details/987654") == "987654"
    assert job_id_from_url("workable", "https://apply.workable.com/acme/j/A1B2C3D4E5/") == "a1b2c3d4e5"
    assert crawl_date("CC-MAIN-2026-49").isoformat() == "2026-11-30"


def test_sam_extract_rows_and_layout():
    import io
    import openpyxl
    from jobsmoat_collector.company_lists import sam_employers, sam_positions

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.append(["Column Order", "SAM Data Element", "Format"])
    for i, name in enumerate(["UNIQUE ENTITY ID SAM", "BLANK", "LEGAL BUSINESS NAME", "DBA NAME",
                              "PHYSICAL ADDRESS PROVINCE OR STATE", "PHYSICAL ADDRESS COUNTRY CODE",
                              "ENTITY URL", "PRIMARY NAICS"], 1):
        ws.append([i, name, "STRING"])
    buf = io.BytesIO()
    wb.save(buf)
    pos = sam_positions(buf.getvalue())
    assert pos == {"uei": 0, "name": 2, "dba": 3, "state": 4, "country": 5, "url": 6, "naics": 7}
    lines = ["BOF PUBLIC V2 00000000 20261206 0000002 0000001",
             "ABC123||ACME PLUMBING LLC||NY|USA|www.acmeplumbing.com|238220",
             "DEF456||ACME PLUMBING OF QUEENS LLC||NY|USA|https://acmeplumbing.com/queens|238220",
             "GHI789||MAPLE CO|Maple Bakery|ON|CAN|maplebakery.ca|311811",
             "JKL012||NO SITE INC||TX|USA||541511",
             "EOF PUBLIC V2"]
    rows = sam_employers(lines, pos)
    assert [(r["source_id"], r["name"], r["website"], r["state"], r["kind"]) for r in rows] == \
        [("acmeplumbing.com", "Acme Plumbing Llc", "https://www.acmeplumbing.com", "NY", "naics=238220")]


def test_schema_update_skips_statements_already_applied():
    from jobsmoat_collector import db

    conn = db.connect(os.environ["TEST_DATABASE_URL"])
    db.apply_schema(conn)
    sql = db._skip_done(conn, db.SCHEMA_PATH.read_text())
    conn.commit()
    import re
    assert not re.search(r"(?im)^alter table \w+ add column if not exists", sql)
    assert not re.search(r"(?im)^alter table \w+ enable row level security", sql)
    assert "add constraint employer_boards_ats_check" not in sql
    db.apply_schema(conn)  # a second run is harmless
    conn.close()


def test_same_employer_index_links_only_boards_read_both_days():
    from datetime import date
    from jobsmoat_collector import cli, db

    conn = db.connect(os.environ["TEST_DATABASE_URL"])
    conn.execute("drop table if exists board_reads, employer_index, employer_industry cascade")
    conn.commit()
    db.apply_schema(conn)
    d1, d2, d3 = date(2026, 12, 15), date(2026, 12, 16), date(2026, 12, 17)
    db.save_board_reads(conn, [
        (d1, "greenhouse", "acme", "Acme Health", 100, 90, False),
        (d1, "greenhouse", "beta", "Beta", 50, 50, False),
        (d2, "greenhouse", "acme", "Acme Health", 110, 99, False),   # +10% US
        (d2, "greenhouse", "new", "Newco", 500, 500, False),         # new board: not linked
        (d3, "greenhouse", "acme", "Acme Health", 99, 90, False),
        (d3, "greenhouse", "beta", "Beta", 60, 60, False),           # beta missed d2: not linked
        (d3, "greenhouse", "new", "Newco", 450, 450, False),
        (d3, "careersite", "x", "X", 5, 5, True),                    # capped: left out
    ])
    conn.execute("insert into employer_industry (name_key, jolts_industry, source) values ('acmehealth', '620000', 'sec')")
    conn.commit()
    cli.build_employer_index(conn)
    us = conn.execute("select day, boards, index_value from employer_index where segment = 'US' order by day").fetchall()
    assert [(d, b) for d, b, _ in us] == [(d1, 0), (d2, 1), (d3, 2)]
    assert float(us[1][2]) == 110.0
    # d3: acme 99 -> 90, newco 500 -> 450: 540 / 599
    assert abs(float(us[2][2]) - 110.0 * 540 / 599) < 0.01
    health = conn.execute("select index_value from employer_index where segment = '620000' order by day").fetchall()
    assert [round(float(h[0]), 3) for h in health] == [100.0, 110.0, round(110.0 * 90 / 99, 3)]
    conn.close()


def test_cli_has_no_two_functions_or_commands_with_one_name():
    import re
    from collections import Counter
    from pathlib import Path

    src = (Path(__file__).parent.parent / "jobsmoat_collector" / "cli.py").read_text()
    defs = Counter(re.findall(r"(?m)^def (\w+)\(", src))
    commands = Counter(re.findall(r'sub\.add_parser\("([\w-]+)"', src))
    assert [n for n, c in defs.items() if c > 1] == []
    assert [n for n, c in commands.items() if c > 1] == []


def test_a_company_site_that_hangs_is_given_up_on():
    import time as _t
    from jobsmoat_collector import cli

    class SlowSeeds:
        @staticmethod
        def find_for_seed(client, seed, skip, guess=True):
            _t.sleep(5)
            return [("greenhouse", "x", "website_link")]

    start = _t.monotonic()
    assert cli._find_with_timeout(SlowSeeds, None, {"name": "Slow", "website": "https://slow.example"}, set(),
                                  True, 0.2) == ([], "error: timeout")
    assert _t.monotonic() - start < 2
