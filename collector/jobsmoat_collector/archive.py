"""The posting archive and the daily stats series.

JobsMoat is a data business, so nothing it sees is thrown away:

* Every collector run archives each posting that is new or has changed since its last
  archived version (full description included) and the list of every id it saw, so any
  day's job market can be rebuilt later. Unchanged postings cost one hash comparison.
* Chunks are gzip JSON lines. They wait in `archive_chunks` until `archive-upload` moves
  them to S3-compatible object storage (Supabase Storage, Cloudflare R2, ...).
* `snapshot-stats` writes one row per day per slice (region, Moat band, occupation family,
  source ...) to `daily_stats`: small enough to keep in the database forever.

Descriptions from email alerts are never archived, same as the jobs table.
"""

from __future__ import annotations

import gzip
import hashlib
import io
import json
import logging
import os
from dataclasses import asdict
from datetime import date, datetime, timezone
from typing import Iterable, Optional

import psycopg

from .models import Job

log = logging.getLogger(__name__)

ARCHIVE_VERSION = 1
# Fields that change on every run without the posting changing
_VOLATILE = {"dedupe_key"}


def _clean(job: Job) -> dict:
    d = asdict(job)
    for k in _VOLATILE:
        d.pop(k, None)
    if job.source.startswith("email"):
        d["description_text"] = None
        d["description_snippet"] = None
    return d


def content_hash(job: Job) -> str:
    payload = json.dumps(_clean(job), sort_keys=True, default=str, ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()[:32]


def _gzip_lines(records: Iterable[dict]) -> tuple[bytes, int]:
    buf = io.BytesIO()
    n = 0
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0) as gz:
        for r in records:
            gz.write(json.dumps(r, default=str, ensure_ascii=False).encode() + b"\n")
            n += 1
    return buf.getvalue(), n


def read_chunk(data: bytes) -> list[dict]:
    return [json.loads(line) for line in gzip.decompress(data).splitlines() if line.strip()]


def _store(conn: psycopg.Connection, day: date, source: str, kind: str, rows: int, data: bytes, sink=None) -> None:
    """Save a chunk: in the database to wait for upload, or straight to object storage when
    `sink(path, data)` is given (large nationwide runs never pass through the database)."""
    if sink is None:
        conn.execute(
            "insert into archive_chunks (day, source, kind, rows, bytes, data) values (%s, %s, %s, %s, %s, %s)",
            (day, source, kind, rows, len(data), data),
        )
        return
    chunk_id = conn.execute(
        "insert into archive_chunks (day, source, kind, rows, bytes) values (%s, %s, %s, %s, %s) returning id",
        (day, source, kind, rows, len(data)),
    ).fetchone()[0]
    path = chunk_path(day, source, kind, chunk_id)
    sink(path, data)
    conn.execute("update archive_chunks set path = %s, uploaded_at = now() where id = %s", (path, chunk_id))


def record(conn: psycopg.Connection, source: str, jobs: list[Job], seen_ids: Iterable[str] = (),
           now: Optional[datetime] = None, sink=None, write_seen: bool = True) -> tuple[int, int]:
    """Archive one source's run. Returns (postings archived, ids seen)."""
    now = now or datetime.now(timezone.utc)
    by_source: dict[str, list[Job]] = {}
    for j in jobs:
        by_source.setdefault(j.source, []).append(j)

    archived = 0
    for job_source, group in by_source.items():
        hashes = {j.source_job_id: content_hash(j) for j in group}
        known = dict(conn.execute(
            "select source_job_id, content_hash from posting_hashes where source = %s and source_job_id = any(%s)",
            (job_source, list(hashes)),
        ).fetchall())
        changed = [j for j in group if known.get(j.source_job_id) != hashes[j.source_job_id]]
        if not changed:
            continue
        data, n = _gzip_lines(
            {"v": ARCHIVE_VERSION, "archived_at": now.isoformat(), "content_hash": hashes[j.source_job_id],
             "change": "changed" if j.source_job_id in known else "new", **_clean(j)}
            for j in changed
        )
        _store(conn, now.date(), job_source, "postings", n, data, sink)
        with conn.cursor() as cur:
            cur.executemany(
                "insert into posting_hashes (source, source_job_id, content_hash, archived_at) values (%s, %s, %s, %s) "
                "on conflict (source, source_job_id) do update set content_hash = excluded.content_hash, "
                "archived_at = excluded.archived_at",
                [(job_source, j.source_job_id, hashes[j.source_job_id], now) for j in changed],
            )
        archived += n

    seen = sorted({*seen_ids, *(j.source_job_id for j in jobs)})
    if seen and write_seen:
        write_seen_list(conn, source, seen, now, sink, commit=False)
    conn.commit()
    return archived, len(seen)


def write_seen_list(conn: psycopg.Connection, source: str, ids: Iterable[str], now: Optional[datetime] = None,
                    sink=None, commit: bool = True) -> int:
    now = now or datetime.now(timezone.utc)
    ids = sorted(set(ids))
    if ids:
        data, _ = _gzip_lines([{"v": ARCHIVE_VERSION, "seen_at": now.isoformat(), "run_source": source, "ids": ids}])
        _store(conn, now.date(), source, "seen", len(ids), data, sink)
        if commit:
            conn.commit()
    return len(ids)


# ---------------------------------------------------------------------------
# Object storage
# ---------------------------------------------------------------------------

def storage_from_env() -> Optional[dict]:
    keys = ("ARCHIVE_S3_ENDPOINT", "ARCHIVE_S3_ACCESS_KEY_ID", "ARCHIVE_S3_SECRET_ACCESS_KEY", "ARCHIVE_S3_BUCKET")
    if not all(os.environ.get(k) for k in keys):
        return None
    return {
        "endpoint": os.environ["ARCHIVE_S3_ENDPOINT"],
        "key_id": os.environ["ARCHIVE_S3_ACCESS_KEY_ID"],
        "secret": os.environ["ARCHIVE_S3_SECRET_ACCESS_KEY"],
        "bucket": os.environ["ARCHIVE_S3_BUCKET"],
        "region": os.environ.get("ARCHIVE_S3_REGION") or "us-east-1",
    }


def chunk_path(day: date, source: str, kind: str, chunk_id: int) -> str:
    safe = "".join(c if c.isalnum() or c in "-_" else "-" for c in source)
    return f"jobs/{day:%Y/%m/%d}/{kind}/{safe}-{chunk_id}.jsonl.gz"


def upload_pending(conn: psycopg.Connection, put, limit: int = 5000) -> int:
    """Move waiting chunks to object storage. `put(path, data)` uploads one file."""
    rows = conn.execute(
        "select id, day, source, kind, data from archive_chunks where uploaded_at is null and data is not null "
        "order by id limit %s",
        (limit,),
    ).fetchall()
    for chunk_id, day, source, kind, data in rows:
        path = chunk_path(day, source, kind, chunk_id)
        put(path, bytes(data))
        conn.execute("update archive_chunks set path = %s, uploaded_at = now(), data = null where id = %s",
                     (path, chunk_id))
        conn.commit()
    return len(rows)


def s3_putter(cfg: dict):
    import boto3  # only needed where uploads run

    client = boto3.client("s3", endpoint_url=cfg["endpoint"], aws_access_key_id=cfg["key_id"],
                          aws_secret_access_key=cfg["secret"], region_name=cfg["region"])

    def put(path: str, data: bytes) -> None:
        client.put_object(Bucket=cfg["bucket"], Key=path, Body=data, ContentType="application/x-ndjson",
                          ContentEncoding="gzip")
    return put


# ---------------------------------------------------------------------------
# Daily stats
# ---------------------------------------------------------------------------

_ANNUAL = ("case salary_period when 'hour' then 2080 when 'day' then 260 when 'week' then 52 "
           "when 'month' then 12 when 'year' then 1 end")
_DIMENSIONS = {
    "all": "'New York'",
    "source": "split_part(source, ':', 1)",
    "region": "coalesce(region, 'Unknown')",
    "band": "coalesce(moat_band, 'unscored')",
    "family": "coalesce(moat_family, 'unknown')",
    "employment": "coalesce(employment_type, 'unknown')",
    "workplace": "coalesce(workplace_type, 'unknown')",
}


def snapshot_stats(conn: psycopg.Connection, day: Optional[date] = None) -> int:
    day = day or datetime.now(timezone.utc).date()
    total = 0
    for dim, expr in _DIMENSIONS.items():
        total += conn.execute(
            f"""
            insert into daily_stats (day, dimension, value, active_jobs, new_jobs, with_pay, median_annual_pay, avg_moat)
            select %(day)s, %(dim)s, {expr} as value, count(*),
                   count(*) filter (where first_seen_at::date = %(day)s),
                   count(*) filter (where salary_min is not null or salary_max is not null),
                   percentile_cont(0.5) within group (order by
                       coalesce((salary_min + salary_max) / 2, salary_min, salary_max) * {_ANNUAL}),
                   round(avg(moat_score), 1)
            from jobs where is_active
            group by 3
            on conflict (day, dimension, value) do update set
                active_jobs = excluded.active_jobs, new_jobs = excluded.new_jobs, with_pay = excluded.with_pay,
                median_annual_pay = excluded.median_annual_pay, avg_moat = excluded.avg_moat
            """,
            {"day": day, "dim": dim},
        ).rowcount
    conn.commit()
    return total
