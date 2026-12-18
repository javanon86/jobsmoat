"""Command line entry point.

  jobsmoat-collect init-db                 create tables (idempotent)
  jobsmoat-collect sync-boards             copy data/boards.csv into employer_boards
  jobsmoat-collect run                     run every configured source
  jobsmoat-collect run --sources ats,email --dry-run --out jobs.json
  jobsmoat-collect run --sources ats --ats workday --shard 0/4   one slice of the Workday boards
  jobsmoat-collect discover-boards         find employer boards in Common Crawl (switched off)
  jobsmoat-collect discover-more           daily: search older and new crawls for more boards
  jobsmoat-collect find-company-boards     daily: find boards from SEC and Wikidata company lists
  jobsmoat-collect check-boards --ats greenhouse   count New York jobs; switch boards on or off
  jobsmoat-collect score "Journeyman Electrician"
  jobsmoat-collect export-rules            refresh web/data/moat-rules.json after editing the scorer
  jobsmoat-collect build-index --onet DIR --exposure FILE   rebuild the JobsMoat Index from O*NET
  jobsmoat-collect load-index              copy the index into the occupations table
  jobsmoat-collect snapshot-stats          save today's job counts by region, band, family ...
  jobsmoat-collect archive-upload          move archived postings to object storage
  jobsmoat-collect archive-national --ats greenhouse --shard 0/4   every job, every state, into the archive
"""

from __future__ import annotations

import argparse
import json
import logging
from collections import Counter
import sys
import time
import zlib
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Optional

from . import db, ny
from .config import Settings, load_boards_csv, load_search_terms
from .models import Job
from .index import score_job
from .normalize import US_STATES, finalize
from .sources.adzuna import AdzunaSource
from .sources.ats_boards import ATSBoardsSource, Board
from .sources.email_alerts import EmailAlertsSource
from .sources.gov import NYCJobsSource, StateJobsSource
from .sources.usajobs import USAJobsSource

log = logging.getLogger("jobsmoat")

ALL_SOURCES = ("usajobs", "adzuna", "ats", "email", "nycjobs", "statejobs")


def rotate(terms: list[str], limit: int) -> list[str]:
    """Use a different slice of keywords each day so every term gets covered."""
    if limit <= 0 or limit >= len(terms):
        return terms
    start = (date.today().toordinal() * limit) % len(terms)
    return (terms + terms)[start:start + limit]


def build_sources(settings: Settings, wanted: set[str], conn=None, ats: Optional[list[str]] = None,
                  shard: Optional[tuple[int, int]] = None):
    terms = rotate(load_search_terms(), settings.max_keywords)
    sources = []
    if "usajobs" in wanted:
        if settings.usajobs_api_key and settings.usajobs_email:
            sources.append(USAJobsSource(settings.usajobs_api_key, settings.usajobs_email, terms,
                                         location_name=_state_name(settings)))
        else:
            log.info("Skipping USAJOBS: set USAJOBS_API_KEY and USAJOBS_USER_AGENT_EMAIL")
    if "adzuna" in wanted:
        if settings.adzuna_app_id and settings.adzuna_app_key:
            # one page of the newest 50 jobs per keyword, a different slice of keywords each run
            all_terms = load_search_terms()
            n = settings.adzuna_calls_per_run
            slot = (date.today().toordinal() * 4 + datetime.now(timezone.utc).hour // 6) * n
            start = slot % max(len(all_terms), 1)
            adz_terms = (all_terms + all_terms)[start:start + n]
            sources.append(AdzunaSource(settings.adzuna_app_id, settings.adzuna_app_key, adz_terms,
                                        max_pages=1, max_calls=n, state_name=_state_name(settings)))
        else:
            log.info("Skipping Adzuna: set ADZUNA_APP_ID and ADZUNA_APP_KEY")
    if "ats" in wanted:
        from .discovery import in_shard

        boards = {(b.ats, b.token): b for b in load_boards_csv() if not ats or b.ats in ats}
        if conn is not None:
            boards.update({(b.ats, b.token): b for b in db.load_boards(conn, ats)})
        chosen = [b for b in boards.values() if in_shard(f"{b.ats}/{b.token}", shard)]
        if chosen:
            known = db.known_ids(conn, "workday", backfill=300) if conn is not None else frozenset()
            sources.append(ATSBoardsSource(chosen, known=known))
            log.info("Employer boards this run: %d", len(chosen))
        else:
            log.info("Skipping employer boards: none listed in boards.csv or employer_boards")
    if "nycjobs" in wanted:
        sources.append(NYCJobsSource())
    if "statejobs" in wanted:
        known = db.known_ids(conn, "statejobs", backfill=2500) if conn is not None else frozenset()
        sources.append(StateJobsSource(known=known))
    if "email" in wanted:
        if settings.email_alerts_enabled and settings.imap_user and settings.imap_password:
            sources.append(EmailAlertsSource(settings.imap_host, settings.imap_user,
                                             settings.imap_password, settings.imap_folder))
        else:
            log.info("Skipping email alerts: set ALERTS_IMAP_USER and ALERTS_IMAP_PASSWORD")
    return sources


def _state_name(settings: Settings) -> Optional[str]:
    """Full state name for APIs that filter by place, when collecting exactly one state."""
    if len(settings.target_states) != 1:
        return None
    code = settings.target_states[0]
    return next((name.title() for name, c in US_STATES.items() if c == code), None)


def score_all(jobs, states: tuple[str, ...] = ()) -> list[Job]:
    """Normalize + score every posting, keep only the target states. Postings are kept even
    when several share a title, employer and city (separate openings): the archive needs them."""
    out: list[Job] = []
    ids: set[tuple[str, str]] = set()
    for job in jobs:
        job = finalize(job)
        if states and job.state not in states:
            continue
        if job.state == "NY":
            job.county, job.region = ny.locate(job.city, job.county, job.location_text)
        job = score_job(job)
        key = (job.source, job.source_job_id)
        if key not in ids:
            ids.add(key)
            out.append(job)
    return out


def dedupe(jobs: list[Job]) -> list[Job]:
    """One listing per title, employer and city for the website, keeping the best source."""
    out: dict[str, Job] = {}
    for job in jobs:
        existing = out.get(job.dedupe_key)
        if existing is None or job.source_priority > existing.source_priority:
            out[job.dedupe_key] = job
    return list(out.values())


def process(jobs, states: tuple[str, ...] = ()) -> list[Job]:
    """Normalize + score, keep only the target states, and drop duplicates inside one batch."""
    return dedupe(score_all(jobs, states))


def cmd_run(args, settings: Settings) -> int:
    wanted = set(args.sources.split(",")) if args.sources else set(ALL_SOURCES)
    unknown = wanted - set(ALL_SOURCES)
    if unknown:
        log.error("Unknown sources: %s (choose from %s)", ", ".join(unknown), ", ".join(ALL_SOURCES))
        return 2

    conn = None
    if not args.dry_run:
        if not settings.database_url:
            log.error("DATABASE_URL is not set (use --dry-run to test without a database)")
            return 2
        conn = db.connect(settings.database_url)

    all_jobs: list[Job] = []
    failures = 0
    shard = _parse_shard(args.shard) if getattr(args, "shard", None) else None
    ats = [a.strip() for a in args.ats.split(",")] if getattr(args, "ats", None) else None
    for source in build_sources(settings, wanted, conn, ats=ats, shard=shard):
        run_id = db.start_run(conn, source.name) if conn else None
        fetched = upserted = deactivated = 0
        try:
            scored = score_all(source.fetch(), settings.target_states)
            jobs = dedupe(scored)
            fetched = len(jobs)
            if conn:
                upserted = db.upsert_jobs(conn, jobs)
                touched = getattr(source, "touched_ids", set())
                _archive(conn, source.name, scored, touched)
                if isinstance(source, ATSBoardsSource):
                    db.touch_jobs(conn, "workday", touched)
                    seen = {j.source_job_id for j in jobs} | touched
                    deactivated = db.deactivate_missing_from_boards(conn, source.completed_boards, seen)
                elif getattr(source, "complete", False):
                    db.touch_jobs(conn, source.job_source, touched)
                    seen = {j.source_job_id for j in jobs if j.source == source.job_source} | touched
                    active = len(db.active_source_ids(conn, source.job_source))
                    if seen and len(seen) >= 0.5 * active:
                        deactivated = db.close_missing(conn, source.job_source, seen)
                    else:
                        log.warning("%s: only %d of %d active jobs seen; not closing any", source.name, len(seen), active)
                db.finish_run(conn, run_id, fetched, upserted, deactivated)
            all_jobs.extend(jobs)
            log.info("%s: %d jobs (%d upserted, %d closed)", source.name, fetched, upserted, deactivated)
        except Exception as exc:  # keep going with the other sources
            failures += 1
            log.exception("%s failed", source.name)
            if conn:
                conn.rollback()
                db.finish_run(conn, run_id, fetched, upserted, deactivated, error=str(exc)[:2000])

    if conn:
        if settings.target_states:
            outside = db.deactivate_outside_states(conn, settings.target_states)
            log.info("Closed %d jobs outside %s", outside, ", ".join(settings.target_states))
        expired = db.deactivate_expired(conn, settings.job_ttl_days)
        log.info("Expired %d jobs not seen in %d days", expired, settings.job_ttl_days)
        from .index import score_job

        posts, _ = db.rescore_jobs(conn, score_job, only_unscored_posts=True)
        if posts:
            log.info("Scored %d new employer posts (waiting for review: %d)", posts, len(db.pending_posts(conn)))
        conn.close()

    if args.out:
        with open(args.out, "w") as fh:
            json.dump([j.to_dict() for j in all_jobs], fh, indent=2, default=str)
        log.info("Wrote %d jobs to %s", len(all_jobs), args.out)
    return 1 if failures else 0


def _archive(conn, source_name: str, jobs, touched) -> None:
    """Save new and changed postings to the archive. A failure here never stops collection."""
    from . import archive

    try:
        saved, seen = archive.record(conn, source_name, jobs, touched)
        log.info("%s: archived %d new or changed postings (%d seen)", source_name, saved, seen)
    except Exception:
        conn.rollback()
        log.exception("%s: archiving failed", source_name)


def cmd_archive_upload(args, settings: Settings) -> int:
    from . import archive

    cfg = archive.storage_from_env()
    conn = db.connect(settings.database_url)
    waiting = conn.execute("select count(*), coalesce(sum(bytes), 0) from archive_chunks where uploaded_at is null").fetchone()
    if not cfg:
        log.warning("No archive storage set up yet (ARCHIVE_S3_* secrets); %d chunks (%.1f MB) wait in the database",
                    waiting[0], waiting[1] / 1e6)
        return 0
    moved = archive.upload_pending(conn, archive.s3_putter(cfg))
    log.info("Uploaded %d archive chunks to %s", moved, cfg["bucket"])
    return 0


# Workday: a list-only read of one seventh of its boards each night (it rate-limits hard)
NATIONAL_ATS = ("greenhouse", "lever", "ashby", "adp", "paylocity", "icims", "oracle", "workable", "bamboohr", "workday",
                "smartrecruiters", "careersite")
NATIONAL_FEEDS = ("usajobs",)
RATE_LIMIT_PAUSE = 60
# seconds between requests to one host in the nationwide run, where the default 1.2 s is
# too quick for a system whose boards all share one API (Workable rate-limited us on Dec 14)
NATIONAL_PAUSE = {"workable": 3.0}   # seconds to wait after a 429 before the next board
RATE_LIMIT_STOP = 10    # rate limits in one run before giving up until the next night


_US = ("US", "USA", "United States")


def _board_read(board, jobs: list) -> tuple:
    """One board's complete read tonight, for the same-employer index: its open jobs, how
    many in the US, and whether a cap cut the list short (then it is left out)."""
    from .sources.ats_boards import WORKDAY_MAX_LIST

    companies = Counter(j.company for j in jobs if j.company)
    company = companies.most_common(1)[0][0] if companies else board.company_name
    capped = (board.ats == "workday" and len(jobs) >= WORKDAY_MAX_LIST) or board.ats == "careersite"
    us = sum(1 for j in jobs if (j.country or "US") in _US)
    return (datetime.now(timezone.utc).date(), board.ats, board.token, (company or "")[:200] or None,
            len(jobs), us, capped)


def _archive_feed(args, settings: Settings, conn, put) -> int:
    """Nationwide government feeds: read in full, archive, never touch the jobs table."""
    from . import archive

    if args.ats == "usajobs":
        if not (settings.usajobs_api_key and settings.usajobs_email):
            log.warning("USAJOBS keys not set; skipping")
            return 0
        jobs = score_all(USAJobsSource(settings.usajobs_api_key, settings.usajobs_email, []).fetch_all())
    label = f"us-{args.ats}"
    saved = 0
    for i in range(0, len(jobs), args.chunk):
        saved += archive.record(conn, label, jobs[i:i + args.chunk], sink=put, write_seen=False)[0]
    archive.write_seen_list(conn, label, (j.source_job_id for j in jobs), sink=put)
    if jobs:
        db.save_board_reads(conn, [_board_read(Board(ats=args.ats, token="all", company_name="US federal government"),
                                               jobs)])
    states = len({j.state for j in jobs if j.state})
    log.info("%s: %d jobs seen across %d states, %d new or changed postings archived", label, len(jobs), states, saved)
    return 0


def cmd_archive_national(args, settings: Settings) -> int:
    """Archive every job on every known board, in every state. Website stays New York only:
    nothing here touches the jobs table. Chunks go straight to object storage when it is set
    up; until then they wait in the database and `archive-upload` moves them later."""
    from . import archive
    from .discovery import in_shard
    from .sources.ats_boards import BoardBlocked, BoardClient, fetch_board

    cfg = archive.storage_from_env()
    if not cfg:
        log.info("No object storage yet (ARCHIVE_S3_* secrets): archive chunks wait in the database")
    conn = db.connect(settings.database_url)
    put = archive.s3_putter(cfg) if cfg else None
    if args.ats in NATIONAL_FEEDS:
        return _archive_feed(args, settings, conn, put)
    shard = _parse_shard(args.shard) if args.shard else None
    if args.ats == "workday" and shard is None:
        shard = (datetime.now(timezone.utc).weekday(), 7)  # each board about once a week
    boards = [b for b in db.boards_for_archive(conn, args.ats) if in_shard(f"{b.ats}/{b.token}", shard)]
    # a different order each day: if a rate limit stops the run, other boards go unread tomorrow
    today = datetime.now(timezone.utc).date().isoformat()
    boards.sort(key=lambda b: zlib.crc32(f"{today}/{b.token}".encode()))
    if args.limit:
        boards = boards[: args.limit]
    label = f"us-{args.ats}"
    client = BoardClient(pause=NATIONAL_PAUSE.get(args.ats, 1.2))
    buffer: list[Job] = []
    seen: set[str] = set()
    touched: set[str] = set()  # careersite: known job pages not read again tonight
    known = db.archived_ids(conn, args.ats) if args.ats == "careersite" else frozenset()
    conn.commit()  # no open transaction while boards are read
    saved = read = failed = 0
    rate_limited = limit_hits = 0
    reads: list[tuple] = []   # each board read in full tonight: the same-employer index
    deadline = time.monotonic() + args.hours * 3600
    for board in boards:
        if time.monotonic() > deadline:
            # stop in time to save tonight's seen list and board reads before the job's time
            # limit; the shuffled order means other boards come first tomorrow
            log.warning("%s: time is up with %d boards left; saving what was read", args.ats,
                        len(boards) - read - failed)
            break
        try:
            jobs = score_all(fetch_board(client, board, known, touched, ny_only=False, details=args.ats != "workday"))
        except BoardBlocked as exc:
            failed += 1
            log.warning("%s/%s skipped: %s", board.ats, board.token, exc)
            db.record_board_check(conn, board, None, 0, None, f"blocked: {exc}"[:500])
            # a 429 means slow down; an unreadable robots.txt only counts where every board
            # shares one host (Workday), not when one of Oracle's or iCIMS's many hosts is down
            if "429" in str(exc) or ("unavailable" in str(exc) and args.ats == "workday"):
                rate_limited += 1
                limit_hits += 1
                if rate_limited >= 3 or limit_hits >= RATE_LIMIT_STOP:
                    log.warning("%s is rate limiting us; stopping this run (%d boards left)", args.ats,
                                len(boards) - read - failed)
                    break
                time.sleep(RATE_LIMIT_PAUSE)  # asked to slow down: wait a minute before the next board
            continue
        except Exception as exc:  # one bad board must not stop the rest
            failed += 1
            log.warning("%s/%s failed: %s", board.ats, board.token, exc)
            db.record_board_check(conn, board, None, 0, None, f"error: {exc}"[:500])
            continue
        read += 1
        rate_limited = 0
        reads.append(_board_read(board, jobs))
        jobs = [j for j in jobs if j.source_job_id not in seen]  # same posting on two boards: once
        companies = Counter(j.company for j in jobs if j.company)
        # also counts as the board's New York check, so it stays switched on or off correctly
        db.record_board_check(conn, board, sum(1 for j in jobs if j.state == "NY"), len(jobs),
                              companies.most_common(1)[0][0] if companies and args.ats != "workday" else None, None)
        buffer.extend(jobs)
        seen.update(j.source_job_id for j in jobs)
        if len(buffer) >= args.chunk:
            saved += archive.record(conn, label, buffer, sink=put, write_seen=False)[0]
            buffer = []
    if buffer:
        saved += archive.record(conn, label, buffer, sink=put, write_seen=False)[0]
    seen |= touched
    archive.write_seen_list(conn, label, seen, sink=put)
    db.save_board_reads(conn, reads)
    log.info("%s: %d boards read, %d failed, %d jobs seen, %d new or changed postings archived",
             label, read, failed, len(seen), saved)
    return 0


def cmd_snapshot_stats(args, settings: Settings) -> int:
    from . import archive

    conn = db.connect(settings.database_url)
    n = archive.snapshot_stats(conn)
    log.info("Saved %d daily stats rows", n)
    return 0


def _parse_shard(text: str) -> tuple[int, int]:
    i, n = (int(x) for x in text.split("/"))
    if not 0 <= i < n:
        raise SystemExit("--shard must look like 0/4")
    return i, n


def cmd_discover_boards(args, settings: Settings) -> int:
    """Find employer boards on Common Crawl and store them switched off."""
    from .discovery import harvest

    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    ats_list = [a.strip() for a in args.ats.split(",")]
    with db.connect(settings.database_url) as conn:
        def store(ats, counts):
            log.info("%s: %d boards found, stored %d", ats, len(counts), db.add_board_candidates(conn, ats, dict(counts)))
        harvest(ats_list, crawls=args.crawls, on_found=store)
    return 0


def cmd_discover_more(args, settings: Settings, cc=None) -> int:
    """Daily: search the Common Crawl crawls not yet searched (newest first, then older
    ones back to --since) for more employer boards, until --hours runs out. New boards
    are read by the next nationwide run."""
    from .discovery import CommonCrawl, crawl_date, crawl_year, harvest_one

    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    ats_list = [a.strip() for a in args.ats.split(",")]
    deadline = time.monotonic() + args.hours * 3600
    cc = cc or CommonCrawl()
    crawls = [c for c in cc.all_crawls() if crawl_year(c) >= args.since]
    totals = {"searched": 0, "boards_seen": 0, "new_boards": 0}
    with db.connect(settings.database_url) as conn:
        if args.mark_latest_done:
            for crawl in crawls[:args.mark_latest_done]:
                for ats in ats_list:
                    db.mark_crawl_done(conn, crawl, ats, 0, 0, history=True)  # skipped entirely
            log.info("Marked %s as already searched", crawls[:args.mark_latest_done])
            return 0
        done = db.crawls_done(conn, with_history=True)
    todo = [(c, a) for c in crawls for a in ats_list if (c, a) not in done]
    log.info("%d crawl/system pairs left to search", len(todo))
    for crawl, ats in todo:
        if time.monotonic() > deadline:
            log.info("Time is up; the rest waits for tomorrow")
            break
        # the search can take an hour: no database connection is held open meanwhile
        jobs: dict = {}
        counter, finished = harvest_one(cc, crawl, ats, deadline, jobs=jobs)
        with db.connect(settings.database_url) as conn:
            new = 0
            if counter:
                before = db.count_boards(conn, ats)
                db.add_board_candidates(conn, ats, dict(counter))
                new = db.count_boards(conn, ats) - before
            if finished:
                day = crawl_date(crawl)
                if counter and day:
                    db.save_crawl_history(conn, crawl, day, ats, dict(counter), jobs)
                db.mark_crawl_done(conn, crawl, ats, len(counter), new, history=True, day=day)
                totals["searched"] += 1
        totals["boards_seen"] += len(counter)
        totals["new_boards"] += new
        totals["job_pages"] = totals.get("job_pages", 0) + sum(len(v) for v in jobs.values())
        log.info("%s %s: %d boards seen, %d new, %d job pages%s", crawl, ats, len(counter), new,
                 sum(len(v) for v in jobs.values()), "" if finished else " (stopped early; searched again tomorrow)")
    log.info("discover-more summary: %s", totals)
    return 0


SEED_TIMEOUT = 180  # seconds one company may take; a site that hangs longer is given up on


def _find_with_timeout(seedmod, client, seed: dict, skip: set, guess: bool, timeout: float) -> tuple[list, str]:
    """Look for one company's boards in a thread of its own, so a website that hangs (slow
    DNS, a connection that never closes) costs at most `timeout` seconds, not the whole run."""
    import threading

    out: dict = {}

    def work():
        try:
            out["found"] = seedmod.find_for_seed(client, seed, skip, guess=guess)
        except Exception as exc:
            out["error"] = type(exc).__name__

    t = threading.Thread(target=work, daemon=True)
    t.start()
    t.join(timeout)
    if t.is_alive():
        log.warning("%s: no answer within %d s; given up", seed.get("website") or seed["name"], timeout)
        return [], "error: timeout"
    if "error" in out:
        return [], f"error: {out['error']}"
    found = out.get("found") or []
    return found, (f"found {len(found)}" if found else "none")


def cmd_find_company_boards(args, settings: Settings, client=None, session=None) -> int:
    """Daily: load the SEC and Wikidata company lists, then look for job boards on the
    websites of companies not yet checked (and by name for public companies), until --hours
    runs out. New boards are read by the next nationwide run."""
    import os
    from . import seeds as seedmod
    from .sources.ats_boards import BoardClient
    from .sources.base import make_session

    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    deadline = time.monotonic() + args.hours * 3600
    session = session or make_session()
    client = client or BoardClient()
    totals = {"companies": 0, "with_board": 0, "boards": 0, "new_boards": 0}
    with db.connect(settings.database_url) as conn:
        lists = [x.strip() for x in (args.load or "").split(",") if x.strip()]
        for name in lists:
            try:
                if name == "sec":
                    email = os.environ.get("SEC_CONTACT_EMAIL") or settings.usajobs_email
                    if not email:
                        log.warning("No contact email for the SEC list (SEC_CONTACT_EMAIL); skipped")
                        continue
                    rows = seedmod.load_sec(session, email)
                elif name == "wikidata":
                    rows = seedmod.load_wikidata(session)
                else:
                    log.warning("Unknown company list %s", name)
                    continue
                log.info("%s list: %d companies, %d new", name, len(rows), db.upsert_seeds(conn, rows))
            except Exception as exc:  # one list failing should not stop the search
                log.warning("Could not load the %s list: %s", name, exc)
        skip: set = set()
        shard = _parse_shard(args.shard) if getattr(args, "shard", None) else None
        todo = db.seeds_to_check(conn, args.limit, shard=shard)
        conn.commit()
    # the database pooler allows few sessions: connect only to store each company's result
    for n, seed in enumerate(todo, 1):
        if time.monotonic() > deadline:
            log.info("Time is up; the rest waits for tomorrow")
            break
        if n % 500 == 0:
            log.info("progress: %d companies checked, %s", n - 1, totals)
        found, result = _find_with_timeout(seedmod, client, seed, skip, not args.no_guess, SEED_TIMEOUT)
        try:
            with db.connect(settings.database_url) as conn:
                new = db.record_seed(conn, seed, found, result)
        except Exception as exc:  # e.g. a lock or a full pool: skip this company today
            log.warning("%s: could not store (%s); checked again tomorrow", seed["name"], type(exc).__name__)
            continue
        totals["companies"] += 1
        totals["with_board"] += bool(found)
        totals["boards"] += len(found)
        totals["new_boards"] += new
        if new:
            log.info("%s: %s", seed["name"], ", ".join(f"{a}/{t} ({h})" for a, t, h in found))
    log.info("find-company-boards summary: %s", totals)
    return 0


def cmd_load_osm(args, settings: Settings) -> int:
    """Load OpenStreetMap businesses with a website (from a file already filtered to objects
    with a website tag) into the company list."""
    from .company_lists import osm_employers, read_osm_tags

    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    rows = osm_employers(read_osm_tags(args.file))
    kinds = Counter(r["kind"].split("=")[0] for r in rows)
    log.info("OSM: %d employer websites (%s)", len(rows), ", ".join(f"{k} {n}" for k, n in kinds.most_common(8)))
    with db.connect(settings.database_url) as conn:
        log.info("OSM: %d new companies in the list", db.bulk_upsert_seeds(conn, rows))
    return 0


def cmd_load_sam(args, settings: Settings, session=None) -> int:
    """Load US businesses with a website from SAM.gov's monthly public entity extract."""
    import os
    from .company_lists import SAM_LAYOUT, download_sam, sam_employers, sam_positions
    from .sources.base import make_session

    key = os.environ.get("SAM_API_KEY")
    if not settings.database_url or not key:
        log.error("DATABASE_URL and SAM_API_KEY are needed")
        return 2
    session = session or make_session()
    layout = session.get(SAM_LAYOUT, timeout=120, headers={"Accept": "*/*"})
    layout.raise_for_status()
    pos = sam_positions(layout.content)
    log.info("SAM layout positions: %s", pos)
    if not {"name", "url"} <= set(pos):
        log.error("SAM layout: could not find the name and website columns")
        return 1
    lines, name = download_sam(session, key, datetime.now(timezone.utc).date())
    if not lines:
        return 1
    rows = sam_employers(lines, pos)
    log.info("SAM %s: %d lines, %d US business websites", name, len(lines), len(rows))
    with db.connect(settings.database_url) as conn:
        log.info("SAM: %d new companies in the list", db.bulk_upsert_seeds(conn, rows))
    return 0


def cmd_load_form5500(args, settings: Settings, session=None) -> int:
    """Load Form 5500 employers (one row per EIN) for the given plan years."""
    from .company_lists import download_form5500, merge_employers
    from .sources.base import make_session

    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    session = session or make_session()
    with db.connect(settings.database_url) as conn:
        for year in sorted(int(y) for y in args.years.split(",")):
            employers = merge_employers(download_form5500(session, year))
            log.info("Form 5500 %d: %d employers, %d rows written", year, len(employers),
                     db.upsert_universe(conn, employers) if employers else 0)
    return 0


def cmd_tag_industries(args, settings: Settings, session=None) -> int:
    """Give each employer a JOLTS industry: SEC SIC codes (fetched from EDGAR for public
    companies), then Form 5500 NAICS codes, then OpenStreetMap business kinds."""
    import os
    from .industry import from_naics, from_osm_kind, from_sic
    from .sources.base import make_session

    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    session = session or make_session()
    email = os.environ.get("SEC_CONTACT_EMAIL") or settings.usajobs_email
    with db.connect(settings.database_url) as conn:
        fetched = 0
        if email and args.sec_limit:
            for seed_id, cik in db.ciks_without_sic(conn, args.sec_limit):
                time.sleep(0.15)  # the SEC asks for at most 10 requests a second
                try:
                    resp = session.get(f"https://data.sec.gov/submissions/CIK{cik}.json", timeout=30,
                                       headers={"User-Agent": f"JobsMoat research {email}", "Accept": "application/json"})
                except Exception as exc:
                    log.warning("EDGAR %s: %s", cik, exc)
                    continue
                if resp.status_code == 429:
                    log.warning("EDGAR is rate limiting us; stopping for today")
                    break
                sic = (resp.json().get("sic") or "") if resp.status_code == 200 else ""
                db.set_sic(conn, seed_id, sic or "none")
                fetched += 1
            log.info("EDGAR: %d industry codes fetched", fetched)
        inputs = db.industry_inputs(conn)
        best: dict[str, tuple] = {}
        sizes: dict[str, int] = {}
        for key, naics, participants in inputs["form5500"]:
            sizes.setdefault(key, participants)  # largest first
        sam_rows = [(k, kind.split("=", 1)[1]) for k, kind in inputs["sam"] if kind and kind.startswith("naics=")]
        for source, rows, fn in (("osm", inputs["osm"], from_osm_kind),
                                 ("sam", sam_rows, from_naics),
                                 ("form5500", [(k, n) for k, n, _ in inputs["form5500"]], from_naics),
                                 ("sec", inputs["sec"], from_sic)):   # later sources win
            for key, detail in rows:
                code = fn(detail) if detail and detail != "none" else None
                if key and code and (source not in ("form5500", "sam") or key not in best or best[key][1] != source):
                    best[key] = (code, source, detail)
        rows = [(k, code, src, str(detail)[:60], sizes.get(k)) for k, (code, src, detail) in best.items()]
        by_source = Counter(r[2] for r in rows)
        log.info("Employer industries: %d (%s)", db.replace_employer_industry(conn, rows),
                 ", ".join(f"{k} {n}" for k, n in by_source.most_common()))
    return 0


def cmd_load_jolts(args, settings: Settings, session=None) -> int:
    """Load JOLTS series and data (2015 on) from BLS's flat files."""
    import os
    from . import jolts
    from .sources.base import make_session

    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    email = os.environ.get("SEC_CONTACT_EMAIL") or settings.usajobs_email
    session = session or make_session()
    headers = {"User-Agent": f"JobsMoat research {email}", "Accept": "text/plain,text/html,*/*"}

    def fetch(name: str) -> str:
        resp = session.get(jolts.BLS_JT + name, headers=headers, timeout=300)
        resp.raise_for_status()
        return resp.text

    series = jolts.parse_series(fetch("jt.series").splitlines())
    files = jolts.data_files(fetch(""))
    log.info("JOLTS: %d series; data files %s", len(series), files)
    with db.connect(settings.database_url) as conn:
        with conn.cursor() as cur:
            cur.execute("set local statement_timeout = '20min'")
            cur.execute("create temporary table js on commit drop as select * from jolts_series limit 0")
            with cur.copy("copy js from stdin") as cp:
                for r in series:
                    cp.write_row(r)
            cur.execute("insert into jolts_series select distinct on (series_id) * from js on conflict (series_id) "
                        "do update set title = excluded.title")
        conn.commit()
        total = 0
        for name in files[:1]:
            rows = list(jolts.parse_data(fetch(name).splitlines()))
            for i in range(0, len(rows), 50000):
                with conn.cursor() as cur:
                    cur.execute("set local statement_timeout = '20min'")
                    cur.execute("create temporary table jd on commit drop as select * from jolts_data limit 0")
                    with cur.copy("copy jd from stdin") as cp:
                        for r in rows[i:i + 50000]:
                            cp.write_row(r)
                    cur.execute("insert into jolts_data select distinct on (series_id, period) * from jd "
                                "on conflict (series_id, period) do update set value = excluded.value, "
                                "footnote = excluded.footnote")
                conn.commit()
            total += len(rows)
        latest = conn.execute("select max(period) from jolts_data").fetchone()[0]
        log.info("JOLTS: %d data points since %d, latest month %s", total, jolts.FIRST_YEAR, latest)
    return 0


def cmd_snapshot_buckets(args, settings: Settings) -> int:
    """Our openings in JOLTS's buckets for a day (default: today, after the nationwide run)."""
    from . import jolts

    day = date.fromisoformat(args.day) if args.day else datetime.now(timezone.utc).date()
    with db.connect(settings.database_url) as conn:
        n = jolts.snapshot_buckets(conn, day)
        total = conn.execute("select coalesce(sum(openings), 0) from job_buckets where day = %s", (day,)).fetchone()[0]
    log.info("Buckets for %s: %d rows, %d US openings", day, n, total)
    return 0


INDEX_LINKS_SQL = """
with r as (
    select b.day, b.ats, b.board_token, b.open_jobs, b.open_us,
           case when b.ats = 'usajobs' then '910000' else coalesce(ei.jolts_industry, 'unknown') end as ind
    from board_reads b left join employer_industry ei on ei.name_key = jm_name_key(b.company)
    where not b.capped
), p as (
    select t.day, t.ind, t.open_us as us_t, y.open_us as us_y,
           t.open_jobs - t.open_us as f_t, y.open_jobs - y.open_us as f_y
    from r t join r y on y.ats = t.ats and y.board_token = t.board_token and y.day = t.day - 1
)
select day, 'US', count(*), sum(us_y), sum(us_t) from p group by day
union all select day, 'outside US', count(*), sum(f_y), sum(f_t) from p group by day
union all select day, ind, count(*), sum(us_y), sum(us_t) from p group by day, ind
"""


def build_employer_index(conn) -> int:
    """Chain each day's same-employer links into an index, 100 on the first day."""
    links = conn.execute(INDEX_LINKS_SQL).fetchall()
    by_segment: dict[str, list] = {}
    for day, seg, boards, prev, now in links:
        by_segment.setdefault(seg, []).append((day, boards, int(prev or 0), int(now or 0)))
    rows = []
    for seg, items in by_segment.items():
        items.sort()
        level = 100.0
        first = items[0][0]
        rows.append((first - timedelta(days=1), seg, 0, 0, 0, None, 100.0))
        for day, boards, prev, now in items:
            link = now / prev if prev else None
            if link is not None:
                level *= link
            rows.append((day, seg, boards, prev, now, round(link, 5) if link is not None else None, round(level, 3)))
    with conn.cursor() as cur:
        cur.execute("delete from employer_index")
        cur.executemany("insert into employer_index (day, segment, boards, open_prev, open_now, link, index_value) "
                        "values (%s, %s, %s, %s, %s, %s, %s)", rows)
    conn.commit()
    return len(rows)


def cmd_employer_index(args, settings: Settings) -> int:
    with db.connect(settings.database_url) as conn:
        n = build_employer_index(conn)
        last = conn.execute("select day, index_value, boards from employer_index where segment = 'US' "
                            "order by day desc limit 1").fetchone()
    log.info("Same-employer index: %d rows; latest US %s", n, last)
    return 0


def cmd_backfill_facts(args, settings: Settings) -> int:
    """One-off: fill posting facts for postings archived before they were kept."""
    from . import archive

    cfg = archive.storage_from_env()
    get = archive.s3_getter(cfg) if cfg else (lambda path: None)
    with db.connect(settings.database_url) as conn:
        facts, seen = archive.backfill_facts(conn, get)
    log.info("Backfill: %d postings filled, %d seen marks", facts, seen)
    return 0


def cmd_check_boards(args, settings: Settings) -> int:
    """Count New York jobs on boards not checked lately; switch each on when it has any."""
    from .discovery import check_boards, in_shard

    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    shard = _parse_shard(args.shard) if args.shard else None
    totals = {"checked": 0, "with_ny": 0, "ny_jobs": 0, "problems": 0}
    with db.connect(settings.database_url) as conn:
        boards = [b for b in db.boards_to_check(conn, args.ats, args.stale_days, args.limit)
                  if in_shard(f"{b.ats}/{b.token}", shard)]
        log.info("%s: checking %d boards", args.ats, len(boards))
        for board, ny, total, name, problem in check_boards(boards):
            db.record_board_check(conn, board, ny, total, name, problem)
            totals["checked"] += 1
            totals["problems"] += bool(problem)
            if ny:
                totals["with_ny"] += 1
                totals["ny_jobs"] += ny
                log.info("%s/%s: %d New York jobs of %d", board.ats, board.token, ny, total)
            if problem and board.ats == "workday" and ("blocked: 429" in problem or "blocked: unavailable" in problem):
                log.warning("Workday is rate limiting us; stopping this shard early")
                break
    log.info("%s summary: %s", args.ats, totals)
    return 0


def cmd_init_db(args, settings: Settings) -> int:
    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    with db.connect(settings.database_url) as conn:
        db.apply_schema(conn)
    log.info("Schema applied")
    return 0


def cmd_sync_boards(args, settings: Settings) -> int:
    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    boards = load_boards_csv()
    with db.connect(settings.database_url) as conn:
        count = db.sync_boards(conn, boards)
    log.info("Synced %d boards", count)
    return 0


RULES_PATH = Path(__file__).resolve().parents[2] / "web" / "data" / "moat-rules.json"


def cmd_export_rules(args, settings: Settings) -> int:
    from .moat.score import export_rules

    path = Path(args.out) if args.out else RULES_PATH
    path.write_text(json.dumps(export_rules(), indent=1) + "\n")
    log.info("Wrote scoring rules to %s", path)
    return 0


def cmd_build_index(args, settings: Settings) -> int:
    from .index.build import build

    occ = build(Path(args.onet), Path(args.exposure))
    if args.load:
        if not settings.database_url:
            log.error("DATABASE_URL is not set")
            return 2
        with db.connect(settings.database_url) as conn:
            log.info("Loaded %d occupations", db.load_occupations(conn, occ.to_dict("records")))
    return 0


def cmd_load_index(args, settings: Settings) -> int:
    """Copy the bundled JobsMoat Index (data/index/occupations.json) into the occupations table."""
    from .index import INDEX_DIR

    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    occupations = json.loads((INDEX_DIR / "occupations.json").read_text())["occupations"]
    with db.connect(settings.database_url) as conn:
        log.info("Loaded %d occupations", db.load_occupations(conn, occupations))
        try:
            db.apply_web_grants(conn)
            log.info("Website read access to jobs and occupations is set")
        except Exception as exc:  # tables missing or not the owner: say so, keep collecting
            conn.rollback()
            log.warning("Could not set website access (run db/schema.sql in Supabase): %s", exc)
    return 0


STATS_QUERIES = {
    "Database size (Supabase Pro includes 8 GB)": """select pg_size_pretty(pg_database_size(current_database())),
                       (select count(*) from jobs) as all_jobs, (select count(*) from jobs where is_active) as live_jobs""",
    "Posting archive (chunks / postings / MB waiting in the database / MB uploaded)": """select count(*),
                       coalesce(sum(rows) filter (where kind = 'postings'), 0),
                       round(coalesce(sum(bytes) filter (where uploaded_at is null), 0) / 1e6, 1),
                       round(coalesce(sum(bytes) filter (where uploaded_at is not null), 0) / 1e6, 1) from archive_chunks""",
    "Archived postings by source (postings / employers)": """select source, count(*),
                       count(distinct split_part(source_job_id, ':', 1)) from posting_hashes
                       group by 1 order by 2 desc""",
    "Oracle overlap (postings / distinct host + requisition)": """select count(*),
                       count(distinct split_part(split_part(source_job_id, ':', 1), '|', 1) || ':' ||
                                      split_part(source_job_id, ':', 2))
                       from posting_hashes where source = 'oracle'""",
    "Daily stats series (days kept)": """select count(distinct day), min(day), max(day) from daily_stats""",
    "Usage, last 7 days (events / visitors)": """select type, count(*), count(distinct session_id) from events
                       where created_at > now() - interval '7 days' group by 1 order by 2 desc""",
    "Top searches, last 30 days": """select lower(query), count(*) from events where type = 'search' and query is not null
                       and created_at > now() - interval '30 days' group by 1 order by 2 desc limit 25""",
    "Top Check your job titles, last 30 days": """select lower(query), count(*), round(avg(moat_score)) from events
                       where type = 'check_job' and created_at > now() - interval '30 days' group by 1 order by 2 desc limit 25""",
    "Where visitors came from, last 30 days": """select coalesce(utm_source, referrer, 'direct'), count(distinct session_id) from events
                       where type = 'page_view' and created_at > now() - interval '30 days' group by 1 order by 2 desc limit 15""",
    "Sign-ups (all / answered / check-ins yes / research yes / gave a job)": """select count(*), count(job_situation),
                       count(*) filter (where consent_checkins), count(*) filter (where consent_research),
                       count(leaving_soc_code) from profiles""",
    "Sign-ups by who referred them": """select coalesce(referred_by, 'none'), count(*) from profiles group by 1 order by 2 desc""",
    "Employer boards (found / checked / with New York jobs / on)": """select ats, count(*), count(checked_at),
                       count(*) filter (where ny_jobs > 0), count(*) filter (where enabled), coalesce(sum(ny_jobs), 0)
                       from employer_boards group by 1 order by 1""",
    "New employer boards found per day, last 14 days (day / system / boards)": """select created_at::date, ats,
                       count(*) from employer_boards where created_at > now() - interval '14 days'
                       group by 1, 2 order by 1 desc, 3 desc""",
    "Crawl search progress (crawls searched / boards seen / new boards)": """select
                       count(distinct crawl), coalesce(sum(boards_found), 0), coalesce(sum(new_boards), 0)
                       from discovery_crawls""",
    "Company lists (list / companies / checked / with a board / boards)": """select s.source, count(distinct s.id),
                       count(distinct s.id) filter (where s.checked_at is not null),
                       count(distinct b.seed_id), count(b.*)
                       from company_seeds s left join company_boards b on b.seed_id = s.id group by 1 order by 1""",
    "Employer universe, Form 5500 (size band / employers / with a board we found, by name / share)": """
                       with u as (select case when participants < 20 then '1 1-19' when participants < 100 then '2 20-99'
                                  when participants < 500 then '3 100-499' when participants < 5000 then '4 500-4,999'
                                  else '5 5,000+' end band, name_key from employer_universe where name_key <> ''),
                       b as (select distinct jm_name_key(company_name) k from employer_boards)
                       select band, count(*), count(b.k), round(100.0 * count(b.k) / nullif(count(*), 0), 1)
                       from u left join b on b.k = u.name_key group by 1 order by 1""",
    "US openings today by JOLTS industry (industry / openings / % from employer or source / avg moat / % exposed)": """
                       with d as (select max(day) d from job_buckets where day <= (select max(day) from archive_chunks where kind = 'seen' and source like 'us-%'))
                       select b.jolts_industry, sum(openings),
                              round(100.0 * sum(openings) filter (where industry_basis in ('employer', 'source'))
                                    / nullif(sum(openings), 0), 0),
                              round(sum(avg_moat * scored) / nullif(sum(scored), 0), 1),
                              round(100.0 * sum(exposed) / nullif(sum(scored), 0), 1)
                       from job_buckets b, d where b.day = d.d group by 1 order by 2 desc""",
    "Open postings by source, latest run (source / open / US with a state / outside the US / no state or country)": """
                       with src as (select source, max(last_seen) ref from posting_hashes
                                    where last_seen > current_date - 8 group by source)
                       select ph.source, count(*),
                              count(*) filter (where ph.state is not null and coalesce(ph.country, 'US') in ('US', 'USA', 'United States')),
                              count(*) filter (where ph.country is not null and ph.country not in ('US', 'USA', 'United States')),
                              count(*) filter (where ph.state is null and (ph.country is null or ph.country in ('US', 'USA', 'United States')))
                       from posting_hashes ph join src using (source)
                       where ph.last_seen >= src.ref - case when ph.source = 'workday' then 6 else 0 end
                       group by 1 order by 2 desc""",
    "US openings today by firm size (size / openings)": """
                       with d as (select max(day) d from job_buckets where day <= (select max(day) from archive_chunks where kind = 'seen' and source like 'us-%'))
                       select size_band, sum(openings) from job_buckets b, d where b.day = d.d group by 1 order by 1""",
    "Openings vs JOLTS, latest JOLTS month (industry / JOLTS thousands, SA / ours that month-end / ours as %)": """
                       with m as (select max(period) p from jolts_data jd join jolts_series js using (series_id)
                                  where js.dataelement_code = 'JO' and js.industry_code = '000000'),
                       j as (select js.industry_code ind, jd.value from jolts_data jd join jolts_series js using (series_id), m
                             where jd.period = m.p and js.seasonal = 'S' and js.state_code = '00'
                               and js.sizeclass_code = '00' and js.dataelement_code = 'JO' and js.ratelevel_code = 'L'),
                       o as (select jolts_industry ind, sum(openings) n from job_buckets
                             where day = (select max(day) from job_buckets, m where day < (m.p + interval '1 month'))
                             group by 1)
                       select j.ind, j.value, o.n, round(100.0 * o.n / nullif(j.value * 1000, 0), 1)
                       from j left join o on o.ind = j.ind order by j.value desc""",
    "Common Crawl history (year / crawls / boards captured / job pages captured)": """select
                       extract(year from crawl_date)::int, count(distinct crawl), count(distinct (ats, board_token)),
                       sum(job_ids) from cc_board_jobs group by 1 order by 1""",
    "Same-employer trend since Dec 10: employers read every night since then (day / US open / US new / US gone / outside US open)": """
                       with e as (select source, company from posting_hashes where company is not null
                                  and source not in ('adzuna') group by 1, 2 having min(first_seen) <= date '2026-12-10'),
                       p as (select ph.* from posting_hashes ph join e using (source, company)),
                       d as (select generate_series(date '2026-12-10', current_date - 1, interval '1 day')::date as day)
                       select d.day,
                         count(*) filter (where p.first_seen <= d.day and p.last_seen >= d.day
                                          and coalesce(p.country, 'US') in ('US', 'USA', 'United States')),
                         count(*) filter (where p.first_seen = d.day and coalesce(p.country, 'US') in ('US', 'USA', 'United States')),
                         count(*) filter (where p.last_seen = d.day - 1 and coalesce(p.country, 'US') in ('US', 'USA', 'United States')),
                         count(*) filter (where p.first_seen <= d.day and p.last_seen >= d.day
                                          and coalesce(p.country, 'US') not in ('US', 'USA', 'United States'))
                       from d cross join p group by 1 order by 1""",
    "JOLTS total nonfarm, last 13 months (month / openings thousands SA / openings rate / hires thousands / quits thousands)": """
                       select jd.period,
                         max(jd.value) filter (where js.dataelement_code = 'JO' and js.ratelevel_code = 'L'),
                         max(jd.value) filter (where js.dataelement_code = 'JO' and js.ratelevel_code = 'R'),
                         max(jd.value) filter (where js.dataelement_code = 'HI' and js.ratelevel_code = 'L'),
                         max(jd.value) filter (where js.dataelement_code = 'QU' and js.ratelevel_code = 'L')
                       from jolts_data jd join jolts_series js using (series_id)
                       where js.seasonal = 'S' and js.industry_code = '000000' and js.state_code = '00'
                         and js.sizeclass_code = '00' and jd.period >= (select max(period) from jolts_data) - interval '12 months'
                       group by 1 order by 1""",
    "Same-employer index, last 14 days (day / US index / US boards / outside-US index)": """
                       select u.day, u.index_value, u.boards, o.index_value from employer_index u
                       left join employer_index o on o.day = u.day and o.segment = 'outside US'
                       where u.segment = 'US' order by u.day desc limit 14""",
    "Same-employer index by sector, US jobs (industry / index now / change over the last 7 days, % / boards)": """
                       with l as (select segment, max(day) d from employer_index group by 1)
                       select e.segment, e.index_value,
                              round(100.0 * (e.index_value / nullif(w.index_value, 0) - 1), 1), e.boards
                       from employer_index e join l on l.segment = e.segment and l.d = e.day
                       left join employer_index w on w.segment = e.segment and w.day = e.day - 7
                       where e.segment not in ('US', 'outside US') order by e.boards desc""",
    "Boards by how they were found": """select found_via, count(*) from employer_boards group by 1 order by 2 desc""",
    "Public companies linked to a board (tickers / confirmed by website or name)": """select
                       count(distinct s.ticker), count(distinct s.ticker) filter (where b.found_how <> 'name_guess')
                       from company_seeds s join company_boards b on b.seed_id = s.id where s.ticker is not null""",
    "Jobs by band": """select moat_band, count(*), round(avg(moat_score)) from jobs where is_active
                       group by 1 order by 3 desc""",
    "Jobs by source and scoring model": """select source, moat_model_version, count(*) from jobs where is_active
                                           group by 1, 2 order by 3 desc""",
    "Location detail": """select case when city is not null and state is not null then 'city + state'
                                      when state is not null then 'state only'
                                      else 'no city or state' end, count(*)
                          from jobs where is_active group by 1 order by 2 desc""",
    "Jobs by state": """select coalesce(state, '(none)'), count(*) from jobs where is_active
                        group by 1 order by 2 desc limit 10""",
    "New York jobs by region": """select coalesce(region, '(no region)'), count(*), round(avg(moat_score))
                                  from jobs where is_active and state = 'NY' group by 1 order by 2 desc""",
    "New York places with no region": """select coalesce(city, location_text), count(*) from jobs
                                         where is_active and state = 'NY' and region is null
                                         group by 1 order by 2 desc limit 15""",
    "Most common location text with no state": """select location_text, count(*) from jobs
                                                   where is_active and state is null
                                                   group by 1 order by 2 desc limit 10""",
    "Sample titles scored by fallback rules": """select title, moat_score from jobs
                                                 where is_active and moat_model_version like 'v0%'
                                                 order by random() limit 40""",
}


def cmd_rescore(args, settings: Settings) -> int:
    """Re-score all active jobs with the current index and fill in missing cities."""
    from .index import score_job

    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    with db.connect(settings.database_url) as conn:
        rescored, located = db.rescore_jobs(conn, score_job)
    log.info("Re-scored %d jobs; found a city for %d more", rescored, located)
    return 0


def cmd_setup_accounts(args, settings: Settings) -> int:
    """Create or update account tables, resume storage and their access rules in Supabase."""
    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    with db.connect(settings.database_url) as conn:
        db.apply_schema(conn)
        db.apply_web_grants(conn)
        db.apply_accounts(conn)
        tables = conn.execute(
            """select string_agg(table_name, ', ' order by table_name) from information_schema.tables
               where table_schema = 'public' and table_name in ('profiles', 'saved_jobs', 'applications', 'companies',
                                                            'job_applications', 'application_messages', 'hidden_jobs',
                                                            'consent_log', 'events')"""
        ).fetchone()[0]
        bucket = conn.execute("select count(*) from storage.buckets where id in ('resumes', 'applications')").fetchone()[0] == 2
    log.info("Account tables ready: %s; resume storage: %s", tables, "ready" if bucket else "MISSING")
    return 0


def cmd_stats(args, settings: Settings) -> int:
    """Print a quick health report of the jobs table."""
    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    with db.connect(settings.database_url) as conn:
        for heading, sql in STATS_QUERIES.items():
            print(f"\n== {heading}")
            for row in conn.execute(sql).fetchall():
                print("  " + " | ".join("" if v is None else str(v) for v in row))
    return 0


def cmd_score(args, settings: Settings) -> int:
    job = score_job(finalize(Job(source="cli", source_job_id="0", title=args.title, url="-",
                                 location_text=args.location)))
    print(f"{job.title}: {job.moat_score} ({job.moat_band}, occupation={job.occupation_title or job.moat_family}, "
          f"confidence={job.moat_confidence}, model={job.moat_model_version})")
    for reason in job.moat_reasons:
        print(f"  - {reason}")
    return 0


def _ids(text: str | None) -> list[int]:
    return [int(x) for x in (text or "").replace(" ", "").split(",") if x]


def cmd_review_posts(args, settings: Settings) -> int:
    """List employer posts waiting for review, then approve or reject the ids given."""
    if not settings.database_url:
        log.error("DATABASE_URL is not set")
        return 2
    from .index import score_job

    with db.connect(settings.database_url) as conn:
        db.rescore_jobs(conn, score_job, only_unscored_posts=True)
        approve, reject = _ids(args.approve), _ids(args.reject)
        if approve or reject:
            a, r = db.review_posts(conn, approve, reject)
            log.info("Approved %d, rejected %d", a, r)
            if a < len(approve):
                log.warning("Some posts were not approved: a post needs a pay range (NY Labor Law 194-b)")
        rows = db.pending_posts(conn)
    print(f"{len(rows)} posts waiting for review")
    for job_id, company, title, where, lo, hi, period, score, plan, created in rows:
        pay = f"${lo:,.0f}-${hi or lo:,.0f}/{period}" if lo is not None else "NO PAY RANGE"
        print(f"  #{job_id}  {title} | {company} | {where} | {pay} | Moat {score} | {plan} | {created:%Y-%m-%d}")
    return 0


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="jobsmoat-collect", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("-v", "--verbose", action="store_true")
    sub = parser.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="collect jobs from every configured source")
    run.add_argument("--sources", help=f"comma-separated subset of: {', '.join(ALL_SOURCES)}")
    run.add_argument("--dry-run", action="store_true", help="fetch and score but don't write to the database")
    run.add_argument("--out", help="also write the scored jobs to this JSON file")
    run.add_argument("--ats", help="only these hiring systems for employer boards, e.g. workday")
    run.add_argument("--shard", help="one slice of the employer boards, e.g. 0/4")
    run.set_defaults(func=cmd_run)

    sub.add_parser("init-db", help="create database tables").set_defaults(func=cmd_init_db)
    disc = sub.add_parser("discover-boards", help="find employer boards in Common Crawl (stored switched off)")
    disc.add_argument("--ats", default="greenhouse,lever,ashby,workday,adp,paylocity,icims,oracle,workable,bamboohr")
    disc.add_argument("--crawls", type=int, default=2, help="how many recent monthly crawls to read")
    disc.set_defaults(func=cmd_discover_boards)
    more = sub.add_parser("discover-more", help="daily: search more Common Crawl crawls for new boards")
    more.add_argument("--ats", default="greenhouse,ashby,adp,paylocity,icims,oracle,workable,bamboohr,lever,workday")
    more.add_argument("--hours", type=float, default=4.0, help="stop starting new searches after this long")
    more.add_argument("--since", type=int, default=2016, help="oldest crawl year to search (history from 2016)")
    more.add_argument("--mark-latest-done", type=int, default=0,
                      help="only record the newest N crawls as already searched, then stop")
    more.set_defaults(func=cmd_discover_more)
    fcb = sub.add_parser("find-company-boards", help="daily: find job boards from company lists (SEC, Wikidata)")
    fcb.add_argument("--load", default="sec,wikidata", help="company lists to load first (empty = none)")
    fcb.add_argument("--hours", type=float, default=4.0)
    fcb.add_argument("--limit", type=int, default=50000)
    fcb.add_argument("--no-guess", action="store_true", help="only follow website links; no name lookups")
    fcb.add_argument("--shard", help="one slice of the companies, e.g. 0/8 (public companies all go to 0)")
    fcb.set_defaults(func=cmd_find_company_boards)
    lo = sub.add_parser("load-osm", help="load OpenStreetMap businesses with a website into the company list")
    lo.add_argument("--file", required=True, help="an .osm.pbf already filtered to objects with a website tag")
    lo.set_defaults(func=cmd_load_osm)
    ls_ = sub.add_parser("load-sam", help="load US businesses with a website from SAM.gov (monthly extract)")
    ls_.set_defaults(func=cmd_load_sam)
    lf = sub.add_parser("load-form5500", help="load Form 5500 employers (the frame for coverage and weighting)")
    lf.add_argument("--years", default="2023,2024", help="plan years, oldest first")
    lf.set_defaults(func=cmd_load_form5500)
    ti = sub.add_parser("tag-industries", help="give each employer a JOLTS industry (SEC, Form 5500, OSM)")
    ti.add_argument("--sec-limit", type=int, default=3000, help="public companies to look up on EDGAR this run")
    ti.set_defaults(func=cmd_tag_industries)
    lj = sub.add_parser("load-jolts", help="load JOLTS series and data from BLS")
    lj.set_defaults(func=cmd_load_jolts)
    sb = sub.add_parser("snapshot-buckets", help="count today's US openings in JOLTS's buckets")
    sb.add_argument("--day", help="YYYY-MM-DD (default today; right only for the day just collected)")
    sb.set_defaults(func=cmd_snapshot_buckets)
    ei = sub.add_parser("employer-index", help="same-employer index from each night's complete board reads")
    ei.set_defaults(func=cmd_employer_index)
    bf = sub.add_parser("backfill-facts", help="one-off: posting facts for postings archived before Dec 15")
    bf.set_defaults(func=cmd_backfill_facts)
    chk = sub.add_parser("check-boards", help="count New York jobs on found boards; switch them on or off")
    chk.add_argument("--ats", required=True, choices=["greenhouse", "lever", "ashby", "workday"])
    chk.add_argument("--shard", help="one slice, e.g. 0/4")
    chk.add_argument("--stale-days", type=int, default=30)
    chk.add_argument("--limit", type=int, default=20000)
    chk.set_defaults(func=cmd_check_boards)
    sub.add_parser("sync-boards", help="load data/boards.csv into the database").set_defaults(func=cmd_sync_boards)

    bi = sub.add_parser("build-index", help="rebuild the JobsMoat Index from O*NET + AI-exposure data")
    bi.add_argument("--onet", required=True, help="folder with the O*NET database text files")
    bi.add_argument("--exposure", required=True, help="GPTs-are-GPTs data/full_labelset.tsv")
    bi.add_argument("--load", action="store_true", help="also load occupations into the database")
    bi.set_defaults(func=cmd_build_index)

    sub.add_parser("rescore", help="re-score active jobs with the current index").set_defaults(func=cmd_rescore)
    sub.add_parser("setup-accounts", help="create account tables and resume storage (Supabase)").set_defaults(
        func=cmd_setup_accounts)
    rp = sub.add_parser("review-posts", help="list employer posts waiting for review; approve or reject them")
    rp.add_argument("--approve", help="comma-separated job ids to publish")
    rp.add_argument("--reject", help="comma-separated job ids to reject")
    rp.set_defaults(func=cmd_review_posts)
    sub.add_parser("stats", help="print a health report of the jobs table").set_defaults(func=cmd_stats)
    sub.add_parser("archive-upload", help="move archived postings to object storage").set_defaults(func=cmd_archive_upload)
    nat = sub.add_parser("archive-national", help="archive every job on every known board, all states (storage only)")
    nat.add_argument("--ats", required=True, choices=NATIONAL_ATS + NATIONAL_FEEDS)
    nat.add_argument("--shard", help="one slice of the boards, e.g. 0/4")
    nat.add_argument("--limit", type=int, default=0, help="read at most this many boards (testing)")
    nat.add_argument("--chunk", type=int, default=5000, help="postings per archive file")
    nat.add_argument("--hours", type=float, default=4.75,
                     help="stop reading new boards after this long (the job's limit is 5.5 hours)")
    nat.set_defaults(func=cmd_archive_national)
    sub.add_parser("snapshot-stats", help="save today's job counts by region, band, family ...").set_defaults(
        func=cmd_snapshot_stats)
    sub.add_parser("load-index", help="load the bundled index into the occupations table").set_defaults(func=cmd_load_index)

    export = sub.add_parser("export-rules", help="write the scoring rules the website uses")
    export.add_argument("--out", help="output path (default: web/data/moat-rules.json)")
    export.set_defaults(func=cmd_export_rules)

    score = sub.add_parser("score", help="show the Moat Score for a job title")
    score.add_argument("title")
    score.add_argument("--location", default=None)
    score.set_defaults(func=cmd_score)

    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    return args.func(args, Settings())


if __name__ == "__main__":
    sys.exit(main())
