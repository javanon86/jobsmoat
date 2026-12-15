"""Postgres writes: upserts, run logging, deactivating stale jobs."""

from __future__ import annotations

import logging
import re
import time
from pathlib import Path
from typing import Iterable, Optional

import psycopg

from .models import Job
from .sources.ats_boards import Board

log = logging.getLogger(__name__)

SCHEMA_PATH = Path(__file__).resolve().parents[2] / "db" / "schema.sql"
ACCOUNTS_PATH = SCHEMA_PATH.parent / "accounts.sql"
EMPLOYERS_PATH = SCHEMA_PATH.parent / "employers.sql"
OUTCOMES_PATH = SCHEMA_PATH.parent / "outcomes.sql"

COLUMNS = (
    "dedupe_key", "source", "source_job_id", "source_priority", "title", "company", "location_text",
    "city", "state", "country", "county", "region", "workplace_type", "employment_type", "salary_min", "salary_max",
    "salary_period", "salary_currency", "url", "description_snippet", "posted_at",
    "moat_score", "moat_band", "moat_family", "moat_confidence", "moat_reasons", "moat_model_version",
    "soc_code", "occupation_title",
)
# Fields a higher- or equal-priority source may overwrite on an existing job
OVERWRITABLE = [c for c in COLUMNS if c not in ("dedupe_key",)]

_set_clause = ",\n        ".join(
    f"{c} = case when excluded.source_priority >= jobs.source_priority "
    f"then coalesce(excluded.{c}, jobs.{c}) else jobs.{c} end"
    for c in OVERWRITABLE
)

UPSERT_SQL = f"""
insert into jobs ({", ".join(COLUMNS)})
values ({", ".join("%(" + c + ")s" for c in COLUMNS)})
on conflict (dedupe_key) do update set
        {_set_clause},
        last_seen_at = now(),
        is_active = true
"""


def connect(database_url: str) -> psycopg.Connection:
    # prepare_threshold=None keeps this compatible with Supabase's transaction pooler
    return psycopg.connect(database_url, prepare_threshold=None, autocommit=False)


# Lets the website's anon key read jobs and occupations and add alert signups.
# New Supabase projects need these explicitly; row-level security still applies.
WEB_GRANTS = """
grant usage on schema public to anon;
grant select on jobs, occupations to anon;
grant insert on alert_signups to anon;
grant usage on sequence alert_signups_id_seq to anon;
"""


def apply_web_grants(conn: psycopg.Connection) -> None:
    conn.execute(WEB_GRANTS)
    conn.commit()


def apply_accounts(conn: psycopg.Connection, path: Path = ACCOUNTS_PATH, employers: Path = EMPLOYERS_PATH,
                   outcomes: Path = OUTCOMES_PATH) -> None:
    """Accounts, employer and outcome tables, resume storage and policies (Supabase only)."""
    conn.execute(path.read_text())
    conn.execute(employers.read_text())
    conn.execute(outcomes.read_text())
    conn.commit()


def _skip_done(conn: psycopg.Connection, sql: str) -> str:
    """Drop the schema statements that would change nothing but still take a table lock:
    ALTER TABLE ... ADD COLUMN IF NOT EXISTS on a column that exists, ENABLE ROW LEVEL
    SECURITY where it is on, CREATE INDEX IF NOT EXISTS for an index that exists, and a
    check constraint re-created with the same values. While nationwide runs write all day,
    such a lock waits behind them and the schema update times out."""
    cols = {(t, c) for t, c in conn.execute(
        "select table_name, column_name from information_schema.columns where table_schema = 'public'").fetchall()}
    rls = {r[0] for r in conn.execute(
        "select relname from pg_class c join pg_namespace n on n.oid = c.relnamespace "
        "where n.nspname = 'public' and c.relrowsecurity").fetchall()}
    indexes = {r[0] for r in conn.execute("select indexname from pg_indexes where schemaname = 'public'").fetchall()}
    checks = {r[0]: r[1] for r in conn.execute(
        "select conname, pg_get_constraintdef(oid) from pg_constraint where contype = 'c'").fetchall()}

    def add_column(m):
        return "" if (m.group(1), m.group(2)) in cols else m.group(0)

    def enable_rls(m):
        return "" if m.group(1) in rls else m.group(0)

    def create_index(m):
        return "" if m.group(1) in indexes else m.group(0)

    def recheck(m):
        wanted = set(re.findall(r"'([^']*)'", m.group(3)))
        have = set(re.findall(r"'([^']*)'", checks.get(m.group(2), "")))
        return "" if m.group(2) in checks and wanted == have else m.group(0)

    def drop_check(m):
        return m.group(0) if m.group(2) in checks else ""

    sql = re.sub(r"(?im)^alter table (\w+) drop constraint if exists (\w+);\s*alter table \1 add constraint \2\s+"
                 r"check \((.*?)\);", recheck, sql, flags=re.S | re.I | re.M)
    sql = re.sub(r"(?im)^alter table (\w+) drop constraint if exists (\w+);$(?!\s*alter table \1 add constraint)",
                 drop_check, sql)
    sql = re.sub(r"(?im)^alter table (\w+) add column if not exists (\w+) [^;]*;", add_column, sql)
    sql = re.sub(r"(?im)^alter table (\w+) enable row level security;", enable_rls, sql)
    sql = re.sub(r"(?im)^create (?:unique )?index if not exists (\w+) on [^;]*;", create_index, sql)
    return sql


def apply_schema(conn: psycopg.Connection, path: Path = SCHEMA_PATH, tries: int = 6) -> None:
    """Apply db/schema.sql, waiting at most 15 s for any table lock and retrying a few
    times a minute apart, so a busy table never stalls the update for long."""
    for attempt in range(1, tries + 1):
        try:
            sql = _skip_done(conn, path.read_text())
            conn.commit()
            conn.execute("set lock_timeout = '15s'")
            conn.execute(sql)
            conn.commit()
            conn.execute("set lock_timeout = 0")
            return
        except (psycopg.errors.LockNotAvailable, psycopg.errors.QueryCanceled):
            conn.rollback()
            if attempt == tries:
                raise
            log.warning("Schema update waited too long for a table lock; trying again in a minute")
            time.sleep(60)


def _row(job: Job) -> dict:
    return {
        "dedupe_key": job.dedupe_key,
        "source": job.source,
        "source_job_id": job.source_job_id,
        "source_priority": job.source_priority,
        "title": job.title,
        "company": job.company,
        "location_text": job.location_text,
        "city": job.city,
        "state": job.state,
        "country": job.country,
        "county": job.county,
        "region": job.region,
        "workplace_type": job.workplace_type,
        "employment_type": job.employment_type,
        "salary_min": job.salary_min,
        "salary_max": job.salary_max,
        "salary_period": job.salary_period,
        "salary_currency": job.salary_currency,
        "url": job.url,
        "description_snippet": job.description_snippet,
        "posted_at": job.posted_at,
        "moat_score": job.moat_score,
        "moat_band": job.moat_band,
        "moat_family": job.moat_family,
        "moat_confidence": job.moat_confidence,
        "moat_reasons": job.moat_reasons,
        "moat_model_version": job.moat_model_version,
        "soc_code": job.soc_code,
        "occupation_title": job.occupation_title,
    }


def upsert_jobs(conn: psycopg.Connection, jobs: Iterable[Job]) -> int:
    rows = [_row(j) for j in jobs]
    if not rows:
        return 0
    with conn.cursor() as cur:
        # A (source, source_job_id) pair can collide with a row stored under an older
        # dedupe_key (e.g. the employer renamed the role). Update that row's key first.
        for r in rows:
            cur.execute(
                "update jobs set dedupe_key = %(dedupe_key)s "
                "where source = %(source)s and source_job_id = %(source_job_id)s "
                "and dedupe_key <> %(dedupe_key)s "
                "and not exists (select 1 from jobs j2 where j2.dedupe_key = %(dedupe_key)s)",
                r,
            )
        cur.executemany(UPSERT_SQL, rows)
    conn.commit()
    return len(rows)


def start_run(conn: psycopg.Connection, source: str) -> int:
    run_id = conn.execute("insert into ingestion_runs (source) values (%s) returning id", (source,)).fetchone()[0]
    conn.commit()
    return run_id


def finish_run(conn: psycopg.Connection, run_id: int, fetched: int, upserted: int,
               deactivated: int = 0, error: Optional[str] = None) -> None:
    conn.execute(
        "update ingestion_runs set finished_at = now(), fetched = %s, upserted = %s, "
        "deactivated = %s, error = %s where id = %s",
        (fetched, upserted, deactivated, error, run_id),
    )
    conn.commit()


def deactivate_missing_from_boards(conn: psycopg.Connection, boards: list[Board],
                                   seen_ids: set[str]) -> int:
    """Board fetches are complete, so a job missing from a board's response has closed."""
    total = 0
    for board in boards:
        prefix = f"{board.token}:"
        cur = conn.execute(
            "select id, source_job_id from jobs where source = %s and is_active "
            "and source_job_id like %s",
            (board.ats, prefix + "%"),
        )
        stale = [row[0] for row in cur.fetchall() if row[1] not in seen_ids]
        if stale:
            conn.execute("update jobs set is_active = false where id = any(%s)", (stale,))
            total += len(stale)
    conn.commit()
    return total


def deactivate_expired(conn: psycopg.Connection, ttl_days: int) -> int:
    cur = conn.execute(
        "update jobs set is_active = false where is_active and last_seen_at < now() - "
        "case when source = 'jobsmoat' then interval '60 days' else make_interval(days => %s) end",
        (ttl_days,),
    )
    conn.commit()
    return cur.rowcount or 0


def load_occupations(conn: psycopg.Connection, occupations: list[dict]) -> int:
    """Refresh the occupations table from the built index."""
    with conn.cursor() as cur:
        cur.executemany(
            "insert into occupations (soc_code, title, display_title, moat_score, band, exposure, human_anchor, "
            "job_zone, confidence, rationale, updated_at) values (%(code)s, %(title)s, %(display_title)s, %(score)s, "
            "%(band)s, %(exposure)s, %(human_anchor)s, %(job_zone)s, %(confidence)s, %(rationale)s, now()) "
            "on conflict (soc_code) do update set title = excluded.title, display_title = excluded.display_title, "
            "moat_score = excluded.moat_score, band = excluded.band, exposure = excluded.exposure, "
            "human_anchor = excluded.human_anchor, job_zone = excluded.job_zone, confidence = excluded.confidence, "
            "rationale = excluded.rationale, updated_at = now()",
            [{**o, "rationale": " | ".join(o["reasons"])} for o in occupations],
        )
    conn.commit()
    return len(occupations)


def load_boards(conn: psycopg.Connection, ats: Optional[list[str]] = None) -> list[Board]:
    rows = conn.execute(
        "select ats, board_token, company_name from employer_boards where enabled "
        "and (%s::text[] is null or ats = any(%s::text[])) order by ats, board_token",
        (ats, ats),
    ).fetchall()
    return [Board(ats=r[0], token=r[1], company_name=r[2]) for r in rows]


def boards_for_archive(conn: psycopg.Connection, ats: str) -> list[Board]:
    """Every board known to have jobs anywhere, for the nationwide archive (not the website)."""
    rows = conn.execute(
        "select ats, board_token, company_name from employer_boards where ats = %s "
        "and (enabled or coalesce(total_jobs, 0) > 0 or checked_at is null) order by board_token",
        (ats,),
    ).fetchall()
    return [Board(ats=r[0], token=r[1], company_name=r[2]) for r in rows]


def add_board_candidates(conn: psycopg.Connection, ats: str, counts: dict[str, int],
                         found_via: str = "common_crawl", names: Optional[dict[str, str]] = None) -> int:
    """Store newly found boards switched off until a check sees jobs on them."""
    names = names or {}
    rows = [(ats, tok, names.get(tok) or tok.split("/")[0], found_via, n) for tok, n in counts.items()]
    with conn.cursor() as cur:
        cur.executemany(
            "insert into employer_boards (ats, board_token, company_name, enabled, found_via, seen_pages) "
            "values (%s, %s, %s, false, %s, %s) "
            "on conflict (ats, board_token) do update set seen_pages = "
            "greatest(coalesce(employer_boards.seen_pages, 0), excluded.seen_pages)",
            rows,
        )
    conn.commit()
    return len(rows)


def upsert_seeds(conn: psycopg.Connection, seeds: list[dict]) -> int:
    """Company lists. A Wikidata company with a CIK the SEC list has fills in that SEC row's
    website instead of adding a second row for the same company."""
    by_cik = {r[0]: r[1] for r in conn.execute(
        "select cik, id from company_seeds where source = 'sec' and cik is not null").fetchall()}
    added = 0
    with conn.cursor() as cur:
        for s in seeds:
            if s["source"] == "wikidata" and s.get("cik") in by_cik:
                cur.execute("update company_seeds set website = coalesce(website, %s), "
                            "exchange = coalesce(exchange, %s), "
                            "checked_at = case when website is null then null else checked_at end "
                            "where id = %s", (s["website"], s.get("exchange"), by_cik[s["cik"]]))
                continue
            cur.execute(
                "insert into company_seeds (source, source_id, name, website, cik, ticker, exchange) "
                "values (%s, %s, %s, %s, %s, %s, %s) on conflict (source, source_id) do update set "
                "name = excluded.name, ticker = coalesce(excluded.ticker, company_seeds.ticker), "
                "website = coalesce(company_seeds.website, excluded.website), "
                "exchange = coalesce(excluded.exchange, company_seeds.exchange) returning (xmax = 0)",
                (s["source"], s["source_id"], s["name"], s.get("website"), s.get("cik"), s.get("ticker"),
                 s.get("exchange")))
            added += bool(cur.fetchone()[0])
    conn.commit()
    return added


def _bulk_upsert_seeds_chunk(conn: psycopg.Connection, seeds: list[dict]) -> int:
    """Large company lists (OSM): copy into a temporary table, then one insert. A website
    that changed sends the company back to be checked."""
    with conn.cursor() as cur:
        cur.execute("set local statement_timeout = '30min'")
        cur.execute("create temporary table seed_load (source text, source_id text, name text, website text, "
                    "size_hint integer, state text, kind text) on commit drop")
        with cur.copy("copy seed_load from stdin") as cp:
            for s in seeds:
                cp.write_row((s["source"], s["source_id"], s["name"], s.get("website"), s.get("size_hint"),
                              s.get("state"), s.get("kind")))
        cur.execute(
            "insert into company_seeds (source, source_id, name, website, size_hint, state, kind) "
            "select distinct on (source, source_id) source, source_id, name, website, size_hint, state, kind "
            "from seed_load on conflict (source, source_id) do update set name = excluded.name, "
            "size_hint = excluded.size_hint, state = excluded.state, kind = excluded.kind, "
            "website = excluded.website, checked_at = case when company_seeds.website is distinct from "
            "excluded.website then null else company_seeds.checked_at end returning (xmax = 0)")
        added = sum(1 for (new,) in cur.fetchall() if new)
    conn.commit()
    return added


def _upsert_universe_chunk(conn: psycopg.Connection, rows: list[dict]) -> int:
    """Form 5500 employers; a later plan year replaces an earlier one."""
    with conn.cursor() as cur:
        cur.execute("set local statement_timeout = '30min'")
        cur.execute("create temporary table universe_load (ein text, name text, dba_name text, city text, "
                    "state text, zip text, naics text, participants integer, plan_year integer) on commit drop")
        with cur.copy("copy universe_load from stdin") as cp:
            for r in rows:
                cp.write_row((r["ein"], r["name"], r.get("dba"), r.get("city"), r.get("state"), r.get("zip"),
                              r.get("naics"), r.get("participants") or 0, r["plan_year"]))
        cur.execute(
            "insert into employer_universe (ein, name, dba_name, city, state, zip, naics, participants, plan_year) "
            "select distinct on (ein) ein, name, dba_name, city, state, zip, naics, participants, plan_year "
            "from universe_load order by ein, plan_year desc, participants desc "
            "on conflict (ein) do update set name = excluded.name, dba_name = excluded.dba_name, "
            "city = excluded.city, state = excluded.state, zip = excluded.zip, naics = excluded.naics, "
            "participants = excluded.participants, plan_year = excluded.plan_year, updated_at = now() "
            "where excluded.plan_year >= employer_universe.plan_year")
        n = cur.rowcount
    conn.commit()
    return n


BULK_CHUNK = 20000  # rows per transaction: the database pooler drops very long statements


def bulk_upsert_seeds(conn: psycopg.Connection, seeds: list[dict]) -> int:
    """Large company lists (OSM), in chunks. A website that changed sends the company back
    to be checked."""
    return sum(_bulk_upsert_seeds_chunk(conn, seeds[i:i + BULK_CHUNK]) for i in range(0, len(seeds), BULK_CHUNK))


def upsert_universe(conn: psycopg.Connection, rows: list[dict]) -> int:
    """Form 5500 employers, in chunks; a later plan year replaces an earlier one."""
    rows = sorted(rows, key=lambda r: r["ein"])
    return sum(_upsert_universe_chunk(conn, rows[i:i + BULK_CHUNK]) for i in range(0, len(rows), BULK_CHUNK))


def seeds_to_check(conn: psycopg.Connection, limit: int, recheck_days: int = 90,
                   shard: Optional[tuple[int, int]] = None) -> list[dict]:
    """Companies to look at next: public companies first, then OSM businesses with the most
    places. With a shard (i, n), the public companies all go to shard 0, so one runner does
    the name lookups, and OSM businesses are split by id."""
    where, params = "", []
    if shard:
        i, n = shard
        where = ("and ((source in ('sec', 'wikidata') and %s = 0) "
                 "or (source not in ('sec', 'wikidata') and id %% %s = %s))")
        params = [i, n, i]
    rows = conn.execute(
        "select id, source, name, website, ticker from company_seeds "
        "where (checked_at is null or checked_at < now() - make_interval(days => %s)) " + where +
        " order by checked_at nulls first, (source not in ('sec', 'wikidata')), (website is null), "
        "size_hint desc nulls last, id limit %s", (recheck_days, *params, limit)).fetchall()
    return [dict(id=r[0], source=r[1], name=r[2], website=r[3], ticker=r[4]) for r in rows]


def record_seed(conn: psycopg.Connection, seed: dict, found: list[tuple[str, str, str]], result: str) -> int:
    """Store what was found for one company; returns how many boards were new to us."""
    new = 0
    for ats, tok, how in found:
        before = conn.execute("select 1 from employer_boards where ats = %s and board_token = %s",
                              (ats, tok)).fetchone()
        if not before:
            add_board_candidates(conn, ats, {tok: 1}, found_via=f"company_{how}", names={tok: seed["name"]})
            new += 1
        conn.execute("insert into company_boards (seed_id, ats, board_token, found_how) values (%s, %s, %s, %s) "
                     "on conflict do nothing", (seed["id"], ats, tok, how))
    conn.execute("update company_seeds set checked_at = now(), check_result = %s where id = %s", (result, seed["id"]))
    conn.commit()
    return new


def count_boards(conn: psycopg.Connection, ats: str) -> int:
    return conn.execute("select count(*) from employer_boards where ats = %s", (ats,)).fetchone()[0]


def crawls_done(conn: psycopg.Connection, with_history: bool = False) -> set[tuple[str, str]]:
    sql = "select crawl, ats from discovery_crawls" + (" where history_saved" if with_history else "")
    return {(r[0], r[1]) for r in conn.execute(sql).fetchall()}


def mark_crawl_done(conn: psycopg.Connection, crawl: str, ats: str, found: int, new: int,
                    history: bool = False, day=None) -> None:
    conn.execute(
        "insert into discovery_crawls (crawl, ats, boards_found, new_boards, history_saved, crawl_date) "
        "values (%s, %s, %s, %s, %s, %s) on conflict (crawl, ats) do update set "
        "boards_found = greatest(discovery_crawls.boards_found, excluded.boards_found), "
        "new_boards = discovery_crawls.new_boards + excluded.new_boards, "
        "history_saved = discovery_crawls.history_saved or excluded.history_saved, "
        "crawl_date = coalesce(excluded.crawl_date, discovery_crawls.crawl_date), finished_at = now()",
        (crawl, ats, found, new, history, day),
    )
    conn.commit()


def save_crawl_history(conn: psycopg.Connection, crawl: str, day, ats: str, pages: dict, jobs: dict) -> int:
    rows = [(crawl, day, ats, tok, n, len(jobs.get(tok, ()))) for tok, n in pages.items()]
    with conn.cursor() as cur:
        cur.execute("set local statement_timeout = '20min'")
        cur.execute("delete from cc_board_jobs where crawl = %s and ats = %s", (crawl, ats))
        with cur.copy("copy cc_board_jobs (crawl, crawl_date, ats, board_token, pages, job_ids) from stdin") as cp:
            for r in rows:
                cp.write_row(r)
    conn.commit()
    return len(rows)


def boards_to_check(conn: psycopg.Connection, ats: str, stale_days: int, limit: int) -> list[Board]:
    rows = conn.execute(
        "select ats, board_token, company_name from employer_boards "
        "where ats = %s and found_via <> 'manual' "
        "and (checked_at is null or checked_at < now() - make_interval(days => %s) "
        # a check stopped by a rate limit or an outage is retried the next day, not next month
        "or (checked_at < now() - interval '20 hours' and (check_problem like 'blocked: 429%%' "
        "or check_problem like 'blocked: unavailable%%' or check_problem like 'error:%%'))) "
        "order by checked_at nulls first, seen_pages desc nulls last limit %s",
        (ats, stale_days, limit),
    ).fetchall()
    return [Board(ats=r[0], token=r[1], company_name=r[2]) for r in rows]


def record_board_check(conn: psycopg.Connection, board: Board, ny_jobs: Optional[int], total: int,
                       name: Optional[str], problem: Optional[str]) -> None:
    conn.execute(
        "update employer_boards set checked_at = now(), ny_jobs = %s, total_jobs = %s, check_problem = %s, "
        "company_name = coalesce(%s, company_name), "
        "enabled = case when %s::int is null then enabled else %s::int > 0 end "
        "where ats = %s and board_token = %s and found_via <> 'manual'",
        (ny_jobs, total, problem, name, ny_jobs, ny_jobs, board.ats, board.token),
    )
    conn.commit()


def active_source_ids(conn: psycopg.Connection, source: str) -> frozenset:
    rows = conn.execute("select source_job_id from jobs where source = %s and is_active", (source,)).fetchall()
    return frozenset(r[0] for r in rows)


def known_ids(conn: psycopg.Connection, source: str, backfill: int) -> frozenset:
    """Active ids a source may skip re-reading. Up to `backfill` live jobs never saved to the
    posting archive are left out, so their full details get read and archived this run."""
    active = active_source_ids(conn, source)
    try:
        archived = {r[0] for r in conn.execute(
            "select source_job_id from posting_hashes where source = %s", (source,)).fetchall()}
    except psycopg.errors.UndefinedTable:
        conn.rollback()
        return active
    missing = sorted(active - archived)[:backfill]
    return frozenset(active - set(missing))


def archived_ids(conn: psycopg.Connection, source: str) -> frozenset:
    """Every id a source has in the posting archive (career sites skip re-reading them)."""
    return frozenset(r[0] for r in conn.execute(
        "select source_job_id from posting_hashes where source = %s", (source,)).fetchall())


def touch_jobs(conn: psycopg.Connection, source: str, ids: Iterable[str]) -> int:
    """Mark jobs as seen in this run without rewriting them."""
    ids = list(ids)
    if not ids:
        return 0
    n = conn.execute(
        "update jobs set last_seen_at = now(), is_active = true where source = %s and source_job_id = any(%s)",
        (source, ids),
    ).rowcount
    conn.commit()
    return n


def close_missing(conn: psycopg.Connection, source: str, seen_ids: set[str]) -> int:
    """For complete feeds: close the source's active jobs that weren't in this run."""
    n = conn.execute(
        "update jobs set is_active = false where source = %s and is_active and not (source_job_id = any(%s))",
        (source, list(seen_ids)),
    ).rowcount
    conn.commit()
    return n


def sync_boards(conn: psycopg.Connection, boards: list[Board]) -> int:
    with conn.cursor() as cur:
        cur.executemany(
            "insert into employer_boards (ats, board_token, company_name) values (%s, %s, %s) "
            "on conflict (ats, board_token) do update set company_name = excluded.company_name, enabled = true",
            [(b.ats, b.token, b.company_name) for b in boards],
        )
    conn.commit()
    return len(boards)


def deactivate_outside_states(conn: psycopg.Connection, states: tuple[str, ...]) -> int:
    """Close active jobs outside the states JobsMoat covers (or with no known state)."""
    cur = conn.execute(
        "update jobs set is_active = false where is_active and source <> 'jobsmoat' "
        "and (state is null or not (state = any(%s)))",
        (list(states),),
    )
    conn.commit()
    return cur.rowcount


def rescore_jobs(conn: psycopg.Connection, score, only_unscored_posts: bool = False) -> tuple[int, int]:
    """Re-run scoring on every active job (after the index or matcher improves) and fill in
    city/state for jobs whose location was only "US". Returns (rescored, located).
    With only_unscored_posts, score just the jobs employers posted on JobsMoat that have no score yet."""
    from .models import Job
    from .normalize import find_city_state

    from . import ny

    rows = conn.execute(
        """select id, source, source_job_id, title, url, workplace_type, description_snippet, state,
                  city, county, location_text
           from jobs where """
        + ("source = 'jobsmoat' and moat_score is null" if only_unscored_posts else "is_active")
    ).fetchall()
    rescored = located = 0
    updates = []
    for job_id, source, source_job_id, title, url, workplace, snippet, state, city0, county0, loc0 in rows:
        job = score(Job(source=source, source_job_id=source_job_id, title=title, url=url, workplace_type=workplace))
        city = new_state = None
        if state is None:
            city, new_state = find_city_state(title, snippet)
            located += new_state is not None
        county = region = None
        if (new_state or state) == "NY":
            county, region = ny.locate(city or city0, county0, loc0)
        updates.append((job.moat_score, job.moat_band, job.moat_family, job.moat_confidence, job.moat_reasons,
                        job.moat_model_version, job.soc_code, job.occupation_title,
                        city, new_state, county, region, new_state, city, new_state, job_id))
        rescored += 1
    with conn.cursor() as cur:
        # one batched round trip instead of one per job
        cur.executemany(
            """update jobs set moat_score = %s, moat_band = %s, moat_family = %s, moat_confidence = %s,
                   moat_reasons = %s, moat_model_version = %s, soc_code = %s, occupation_title = %s,
                   city = coalesce(%s, city), state = coalesce(%s, state),
                   county = coalesce(%s, county), region = coalesce(%s, region),
                   location_text = case when %s::text is not null then %s || ', ' || %s else location_text end
               where id = %s""",
            updates,
        )
    conn.commit()
    return rescored, located


def pending_posts(conn: psycopg.Connection) -> list[tuple]:
    """Jobs employers posted on JobsMoat that are waiting for review."""
    return conn.execute(
        """select j.id, c.name, j.title, j.location_text, j.salary_min, j.salary_max, j.salary_period,
                  j.moat_score, j.sponsor_plan, j.first_seen_at
           from jobs j left join companies c on c.id = j.company_id
           where j.source = 'jobsmoat' and j.review_status = 'pending'
           order by j.first_seen_at"""
    ).fetchall()


def review_posts(conn: psycopg.Connection, approve: list[int], reject: list[int]) -> tuple[int, int]:
    """Approve (publish) or reject employer posts. A post must have a pay range to be approved
    (New York pay transparency law)."""
    a = conn.execute(
        """update jobs set review_status = 'approved', is_active = true, last_seen_at = now()
           where source = 'jobsmoat' and id = any(%s) and salary_min is not null""",
        (approve,),
    ).rowcount
    r = conn.execute(
        "update jobs set review_status = 'rejected', is_active = false where source = 'jobsmoat' and id = any(%s)",
        (reject,),
    ).rowcount
    conn.commit()
    return a, r


# ---------------------------------------------------------------------------
# Industries (tag-industries)
# ---------------------------------------------------------------------------

def ciks_without_sic(conn: psycopg.Connection, limit: int) -> list[tuple[int, str]]:
    """Public companies that lead to a board (or all, once those are done) with no SIC yet."""
    return conn.execute(
        "select s.id, s.cik from company_seeds s where s.cik is not null and s.sic is null "
        "order by exists (select 1 from company_boards b where b.seed_id = s.id) desc, s.id limit %s",
        (limit,)).fetchall()


def set_sic(conn: psycopg.Connection, seed_id: int, sic: str) -> None:
    conn.execute("update company_seeds set sic = %s where id = %s", (sic, seed_id))
    conn.commit()


def industry_inputs(conn: psycopg.Connection) -> dict[str, list[tuple]]:
    """Name keys of employers we have postings or boards for, with what each source says."""
    conn.execute("set local statement_timeout = '20min'")
    out = {}
    # every company name in postings and boards, as name keys
    conn.execute("create temporary table our_keys on commit drop as "
                 "select distinct jm_name_key(company) as k from posting_hashes where company is not null "
                 "union select distinct jm_name_key(company_name) from employer_boards where company_name is not null")
    conn.execute("delete from our_keys where k is null or k = ''")
    linked = ("from company_seeds s join company_boards b on b.seed_id = s.id and b.found_how <> 'name_guess' "
              "join employer_boards e on e.ats = b.ats and e.board_token = b.board_token ")
    out["sec"] = conn.execute(
        "select jm_name_key(e.company_name), s.sic " + linked + "where s.sic is not null "
        "union select jm_name_key(s.name), s.sic from company_seeds s where s.sic is not null").fetchall()
    out["osm"] = conn.execute(
        "select jm_name_key(e.company_name), s.kind " + linked + "where s.source = 'osm' and s.kind is not null "
        "union select jm_name_key(s.name), s.kind from company_seeds s join our_keys k on k.k = jm_name_key(s.name) "
        "where s.source = 'osm' and s.kind is not null").fetchall()
    out["sam"] = conn.execute(
        "select jm_name_key(e.company_name), s.kind " + linked + "where s.source = 'sam' and s.kind is not null "
        "union select jm_name_key(s.name), s.kind from company_seeds s join our_keys k on k.k = jm_name_key(s.name) "
        "where s.source = 'sam' and s.kind is not null").fetchall()
    out["form5500"] = conn.execute(
        "select u.name_key, u.naics, u.participants from employer_universe u join our_keys k on k.k = u.name_key "
        "order by u.participants desc").fetchall()
    conn.commit()
    return out


def replace_employer_industry(conn: psycopg.Connection, rows: list[tuple]) -> int:
    with conn.cursor() as cur:
        cur.execute("set local statement_timeout = '20min'")
        cur.execute("delete from employer_industry")
        with cur.copy("copy employer_industry (name_key, jolts_industry, source, detail, participants) "
                      "from stdin") as cp:
            for r in rows:
                cp.write_row(r)
    conn.commit()
    return len(rows)


# ---------------------------------------------------------------------------
# Same-employer index
# ---------------------------------------------------------------------------

def save_board_reads(conn: psycopg.Connection, rows: list[tuple]) -> int:
    if not rows:
        return 0
    with conn.cursor() as cur:
        cur.executemany(
            "insert into board_reads (day, ats, board_token, company, open_jobs, open_us, capped) "
            "values (%s, %s, %s, %s, %s, %s, %s) on conflict (day, ats, board_token) do update set "
            "company = excluded.company, open_jobs = excluded.open_jobs, open_us = excluded.open_us, "
            "capped = excluded.capped", rows)
    conn.commit()
    return len(rows)
