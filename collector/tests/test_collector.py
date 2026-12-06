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
    ("Toronto, Ontario, Canada", ("Toronto", None, "Canada")),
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
