"""JOLTS from the Bureau of Labor Statistics, and our openings in JOLTS's buckets.

load_jolts reads BLS's public flat files (download.bls.gov/pub/time.series/jt/): the series
list and the data, keeping 2015 on. BLS asks automated users to send a User-Agent with a
contact address. snapshot_buckets counts our US openings by state, JOLTS industry and firm
size for one day, from posting_hashes.
"""

from __future__ import annotations

import logging
import re
from datetime import date, timedelta
from typing import Iterable, Iterator

log = logging.getLogger(__name__)

BLS_JT = "https://download.bls.gov/pub/time.series/jt/"
FIRST_YEAR = 2015


def _rows(text: Iterable[str]) -> Iterator[list[str]]:
    header = None
    for line in text:
        parts = [p.strip() for p in line.rstrip("\n").split("\t")]
        if header is None:
            header = [h.lower() for h in parts]
            continue
        if len(parts) >= len(header) - 1 and parts[0]:
            yield dict(zip(header, parts))


def parse_series(lines: Iterable[str]) -> list[tuple]:
    out = []
    for r in _rows(lines):
        out.append((r.get("series_id"), r.get("seasonal"), r.get("industry_code"), r.get("state_code"),
                    r.get("area_code"), r.get("sizeclass_code"), r.get("dataelement_code"), r.get("ratelevel_code"),
                    r.get("series_title")))
    return out


def parse_data(lines: Iterable[str], first_year: int = FIRST_YEAR) -> Iterator[tuple]:
    for r in _rows(lines):
        period = r.get("period") or ""
        if not re.match(r"^M(0[1-9]|1[0-2])$", period):
            continue  # M13 is the annual average
        try:
            year = int(r.get("year") or 0)
            value = float(r.get("value") or "nan")
        except ValueError:
            continue
        if year < first_year:
            continue
        yield (r["series_id"], date(year, int(period[1:]), 1), value, r.get("footnote_codes") or None)


def data_files(index_html: str) -> list[str]:
    """The jt.data.* files listed in BLS's directory page (the one with every series first)."""
    names = sorted(set(re.findall(r"(jt\.data\.\d+\.[A-Za-z]+)", index_html)))
    every = [n for n in names if n.lower().endswith("allitems")]
    return every or names


def last_business_day(year: int, month: int) -> date:
    """JOLTS counts openings on the last business day of the month (federal holidays aside)."""
    d = (date(year + (month == 12), month % 12 + 1, 1)) - timedelta(days=1)
    while d.weekday() >= 5:
        d -= timedelta(days=1)
    return d


SNAPSHOT_SQL = """
with src as (   -- each source's latest complete run on or before the day: its nationwide
                -- seen list ('us-oracle'), or for New York-only sources their own list
    select case when source like 'us-%%' then substr(source, 4) else source end as source, max(day) as ref
    from archive_chunks
    where kind = 'seen' and day <= %(day)s and day > %(day)s - 8
      and (source like 'us-%%' or source in ('statejobs', 'nycjobs'))
    group by 1
), u as (
    select distinct on (name_key) name_key, participants from employer_universe
    where name_key <> '' order by name_key, participants desc
), p as (
    select ph.source, ph.state, ph.first_seen, ph.moat_score, ph.moat_band, ph.title_industry,
           jm_name_key(ph.company) as name_key,
           -- open: seen in the source's latest run (Workday boards are read once a week)
           ph.last_seen >= src.ref - case when ph.source = 'workday' then 6 else 0 end as is_open,
           -- closed: seen in the run before, gone in today's (daily sources only)
           (src.ref = %(day)s and ph.source <> 'workday' and ph.last_seen = %(day)s - 1) as is_closed
    from posting_hashes ph join src on src.source = ph.source
    where ph.last_seen > %(day)s - 8 and ph.first_seen <= %(day)s
      and ph.source <> 'adzuna' and ph.source not like 'email%%'
      and coalesce(ph.country, 'US') in ('US', 'USA', 'United States')
)
insert into job_buckets (day, state, jolts_industry, industry_basis, size_band, openings, new_postings,
                         closed_postings, scored, avg_moat, exposed)
select %(day)s, coalesce(p.state, 'XX'),   -- XX: in the US, state not given (remote, several places)
       coalesce(%(source_case)s, ei.jolts_industry, p.title_industry, 'unknown') as ind,
       case when %(source_case)s is not null then 'source' when ei.jolts_industry is not null then 'employer'
            when p.title_industry is not null then 'title' else 'none' end as basis,
       case when coalesce(u.participants, ei.participants) is null then 'unknown'
            when coalesce(u.participants, ei.participants) < 20 then '1-19'
            when coalesce(u.participants, ei.participants) < 100 then '20-99'
            when coalesce(u.participants, ei.participants) < 500 then '100-499'
            when coalesce(u.participants, ei.participants) < 5000 then '500-4,999' else '5,000+' end as size,
       count(*) filter (where p.is_open),
       count(*) filter (where p.is_open and p.first_seen = %(day)s),
       count(*) filter (where p.is_closed),
       count(p.moat_score) filter (where p.is_open),
       round(avg(p.moat_score) filter (where p.is_open), 1),
       count(*) filter (where p.is_open and p.moat_band = 'exposed')
from p
left join employer_industry ei on ei.name_key = p.name_key
left join u on u.name_key = p.name_key
where p.is_open or p.is_closed
group by 1, 2, 3, 4, 5
"""
SOURCE_CASE = ("case p.source when 'usajobs' then '910000' when 'statejobs' then '920000' "
               "when 'nycjobs' then '920000' end")


def snapshot_buckets(conn, day: date) -> int:
    """Our openings on `day` in JOLTS's buckets (replaces that day's rows). Uses each
    posting's latest last_seen, so it is right only for the day just collected."""
    conn.execute("set local statement_timeout = '20min'")
    conn.execute("delete from job_buckets where day = %s", (day,))
    sql = SNAPSHOT_SQL.replace("%(source_case)s", SOURCE_CASE)
    n = conn.execute(sql, {"day": day}).rowcount
    conn.commit()
    return n
