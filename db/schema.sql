-- JobsMoat database schema (PostgreSQL 15+ / Supabase)
-- Run once in the Supabase SQL editor, or: psql "$DATABASE_URL" -f db/schema.sql
-- Safe to re-run: every statement is idempotent.

-- ---------------------------------------------------------------------------
-- jobs: one row per unique posting, merged across sources by dedupe_key
-- ---------------------------------------------------------------------------
create table if not exists jobs (
    id                  bigserial primary key,
    dedupe_key          text        not null unique,   -- hash of title|company|location
    source              text        not null,          -- usajobs | adzuna | greenhouse | lever | ashby | email:indeed ...
    source_job_id       text        not null,
    source_priority     smallint    not null default 1, -- higher wins when two sources hold the same job

    title               text        not null,
    company             text,
    location_text       text,
    city                text,
    state               text,
    country             text        default 'US',
    workplace_type      text        check (workplace_type in ('onsite', 'remote', 'hybrid')),
    employment_type     text,       -- full_time | part_time | contract | temporary | internship

    salary_min          numeric,
    salary_max          numeric,
    salary_period       text        check (salary_period in ('hour', 'day', 'week', 'month', 'year')),
    salary_currency     text        default 'USD',

    url                 text        not null,          -- link out to the original posting / apply page
    description_snippet text,       -- only stored for sources whose terms allow it (never for email alerts)

    posted_at           timestamptz,
    first_seen_at       timestamptz not null default now(),
    last_seen_at        timestamptz not null default now(),
    is_active           boolean     not null default true,

    -- Moat Score (0-100, higher = more resistant to AI disruption)
    moat_score          smallint    check (moat_score between 0 and 100),
    moat_band           text,       -- strong | moderate | exposed
    moat_family         text,       -- occupation family the scorer matched
    moat_confidence     text,       -- high | low
    moat_reasons        text[],
    moat_model_version  text,

    search_tsv          tsvector generated always as (
        setweight(to_tsvector('english', coalesce(title, '')), 'A') ||
        setweight(to_tsvector('english', coalesce(company, '')), 'B') ||
        setweight(to_tsvector('english', coalesce(location_text, '')), 'C')
    ) stored
);

create index if not exists jobs_source_job_idx    on jobs (source, source_job_id);
create index if not exists jobs_active_posted_idx on jobs (is_active, posted_at desc);
create index if not exists jobs_moat_idx          on jobs (is_active, moat_score desc);
create index if not exists jobs_state_idx         on jobs (state);
create index if not exists jobs_search_idx        on jobs using gin (search_tsv);

-- ---------------------------------------------------------------------------
-- employer_boards: companies whose public ATS job boards we poll
-- ---------------------------------------------------------------------------
create table if not exists employer_boards (
    id           bigserial primary key,
    ats          text not null check (ats in ('greenhouse', 'lever', 'ashby')),
    board_token  text not null,          -- e.g. the "acme" in boards.greenhouse.io/acme
    company_name text not null,
    enabled      boolean not null default true,
    notes        text,
    unique (ats, board_token)
);
-- Discovery (collector `discover-boards` / `check-boards`) adds Workday and these columns
alter table employer_boards drop constraint if exists employer_boards_ats_check;
alter table employer_boards add constraint employer_boards_ats_check
    check (ats in ('greenhouse', 'lever', 'ashby', 'workday', 'adp', 'paylocity', 'icims', 'oracle', 'workable', 'bamboohr',
                   'smartrecruiters', 'careersite'));
alter table employer_boards add column if not exists ny_jobs integer;
alter table employer_boards add column if not exists total_jobs integer;
alter table employer_boards add column if not exists checked_at timestamptz;
alter table employer_boards add column if not exists check_problem text;
alter table employer_boards add column if not exists found_via text not null default 'manual';
alter table employer_boards add column if not exists seen_pages integer;
alter table employer_boards add column if not exists created_at timestamptz not null default now();
create index if not exists employer_boards_check_idx on employer_boards (ats, checked_at);

-- Which Common Crawl crawls have been searched for each hiring system (`discover-more`,
-- daily): newest crawls first, then back through older ones, so new boards keep coming.
create table if not exists discovery_crawls (
    crawl        text not null,
    ats          text not null,
    boards_found integer not null,
    new_boards   integer not null,
    finished_at  timestamptz not null default now(),
    primary key (crawl, ats)
);
alter table discovery_crawls enable row level security;
-- whether that crawl's per-board job counts (cc_board_jobs) were saved too
alter table discovery_crawls add column if not exists history_saved boolean not null default false;
alter table discovery_crawls add column if not exists crawl_date date;

-- History from Common Crawl: for each crawl, how many distinct job pages of each board it
-- captured. A noisy but long record (2016 on) of each employer's openings, for testing our
-- counts against past JOLTS. Crawl coverage varies, so use shares and changes, not levels.
create table if not exists cc_board_jobs (
    crawl       text not null,
    crawl_date  date not null,
    ats         text not null,
    board_token text not null,
    pages       integer not null,     -- all captured pages of the board
    job_ids     integer not null,     -- distinct job pages captured
    primary key (crawl, ats, board_token)
);
create index if not exists cc_board_jobs_date_idx on cc_board_jobs (crawl_date);
alter table cc_board_jobs enable row level security;

-- Company lists (SEC public companies, Wikidata listed companies with a website) searched
-- for job boards by `find-company-boards`, and which boards each company led to. The
-- ticker link is what ties the jobs data to stocks: trust 'website_link' and 'name_match';
-- 'name_guess' is a board that answered to the company's name, which may be someone else's.
create table if not exists company_seeds (
    id           bigserial primary key,
    source       text not null,
    source_id    text not null,
    name         text not null,
    website      text,
    cik          text,
    ticker       text,
    exchange     text,
    checked_at   timestamptz,
    check_result text,
    created_at   timestamptz not null default now(),
    unique (source, source_id)
);
create index if not exists company_seeds_check_idx on company_seeds (checked_at);
alter table company_seeds add column if not exists size_hint integer;   -- OSM: places sharing the website
alter table company_seeds add column if not exists state text;
alter table company_seeds add column if not exists kind text;           -- OSM: e.g. shop=hardware
-- one-off: companies found to have no board on Dec 12 before 19:03:31 UTC are checked again
-- (most were checked by code that did not yet count careers pages with job markup as boards).
-- Rows checked later are untouched, so re-running this changes nothing.
update company_seeds set checked_at = null
 where check_result = 'none' and checked_at >= '2026-12-12' and checked_at < '2026-12-12 19:03:31+00';
alter table company_seeds enable row level security;
create table if not exists company_boards (
    seed_id     bigint not null references company_seeds (id) on delete cascade,
    ats         text not null,
    board_token text not null,
    found_how   text not null check (found_how in ('website_link', 'name_match', 'name_guess')),
    found_at    timestamptz not null default now(),
    primary key (seed_id, ats, board_token)
);
alter table company_boards enable row level security;

-- ---------------------------------------------------------------------------
-- ingestion_runs: one row per source per collector run (for monitoring)
-- ---------------------------------------------------------------------------
create table if not exists ingestion_runs (
    id           bigserial primary key,
    source       text not null,
    started_at   timestamptz not null default now(),
    finished_at  timestamptz,
    fetched      integer default 0,
    upserted     integer default 0,
    deactivated  integer default 0,
    error        text
);

-- ---------------------------------------------------------------------------
-- occupations: the JobsMoat Index (O*NET occupations with Moat Scores)
-- ---------------------------------------------------------------------------
create table if not exists occupations (
    soc_code     text primary key,       -- O*NET-SOC code, e.g. 47-2111.00 (Electricians)
    title        text not null,
    moat_score   smallint check (moat_score between 0 and 100),
    rationale    text,
    updated_at   timestamptz default now()
);
alter table occupations add column if not exists display_title text;
alter table occupations add column if not exists band          text;
alter table occupations add column if not exists exposure      numeric;
alter table occupations add column if not exists human_anchor  numeric;
alter table occupations add column if not exists job_zone      smallint;
-- an early version stored confidence as a number; switch it to text once
do $$ begin
    if exists (select 1 from information_schema.columns where table_name = 'occupations'
               and column_name = 'confidence' and data_type <> 'text') then
        alter table occupations drop column confidence;
    end if;
end $$;
alter table occupations add column if not exists confidence    text;

-- New York focus: county and economic development region (collector/jobsmoat_collector/ny.py)
alter table jobs add column if not exists county text;
alter table jobs add column if not exists region text;
create index if not exists jobs_region_idx on jobs (region) where is_active;

-- JobsMoat Index v1: each job is tagged with its O*NET occupation
alter table jobs add column if not exists soc_code         text;
alter table jobs add column if not exists occupation_title text;
create index if not exists jobs_soc_idx on jobs (is_active, soc_code, moat_score desc);

-- ---------------------------------------------------------------------------
-- Row-level security: the public website may read active jobs only.
-- The collector connects as the database owner and bypasses RLS.
-- ---------------------------------------------------------------------------
alter table jobs            enable row level security;
alter table employer_boards enable row level security;
alter table ingestion_runs  enable row level security;
alter table occupations     enable row level security;

drop policy if exists "public can read active jobs" on jobs;
create policy "public can read active jobs" on jobs
    for select using (is_active);

drop policy if exists "public can read occupations" on occupations;
create policy "public can read occupations" on occupations
    for select using (true);

-- ---------------------------------------------------------------------------
-- alert_signups: emails from the "Your moves" page (job title + location)
-- The website may insert, but nobody can read these through the public API.
-- ---------------------------------------------------------------------------
create table if not exists alert_signups (
    id            bigserial primary key,
    email         text not null check (email ~* '^[^@[:space:]]+@[^@[:space:]]+\.[^@[:space:]]+$'),
    job_title     text,
    location      text,
    current_score smallint,
    created_at    timestamptz not null default now(),
    unique (email, job_title, location)
);

alter table alert_signups enable row level security;

-- ---------------------------------------------------------------------------
-- The posting archive: JobsMoat keeps every version of every posting it sees.
-- Each collector run writes the postings that are new or changed since their last
-- archived version (full description included) plus the list of ids seen, as gzip
-- JSON-lines chunks. Chunks wait here until `archive-upload` moves them to object
-- storage, then only their path is kept. Nothing here is reachable through the API.
-- ---------------------------------------------------------------------------
create table if not exists posting_hashes (
    source        text        not null,
    source_job_id text        not null,
    content_hash  text        not null,
    archived_at   timestamptz not null default now(),
    primary key (source, source_job_id)
);

create table if not exists archive_chunks (
    id          bigserial   primary key,
    created_at  timestamptz not null default now(),
    day         date        not null default current_date,
    source      text        not null,
    kind        text        not null check (kind in ('postings', 'seen')),
    rows        integer     not null,
    bytes       integer     not null,
    data        bytea,                 -- gzip JSON lines; null once uploaded
    path        text,                  -- object storage key once uploaded
    uploaded_at timestamptz
);
create index if not exists archive_chunks_pending_idx on archive_chunks (id) where uploaded_at is null;

-- One row per day per slice: the time series workforce boards and researchers ask for.
create table if not exists daily_stats (
    day               date    not null,
    dimension         text    not null,   -- all | source | region | band | family | employment | workplace
    value             text    not null,
    active_jobs       integer not null,
    new_jobs          integer not null,
    with_pay          integer not null,
    median_annual_pay numeric,
    avg_moat          numeric,
    primary key (day, dimension, value)
);

alter table posting_hashes enable row level security;
alter table archive_chunks enable row level security;
alter table daily_stats    enable row level security;

-- Supabase already has the "anon" role; plain Postgres (tests, local dev) needs it created.
do $$ begin
    if not exists (select 1 from pg_roles where rolname = 'anon') then
        create role anon nologin;
    end if;
end $$;
drop policy if exists "anyone can sign up for alerts" on alert_signups;
create policy "anyone can sign up for alerts" on alert_signups
    for insert to anon with check (true);

-- ---------------------------------------------------------------------------
-- Data API access for the website (anon / publishable key).
-- Since mid-2026, new Supabase projects don't expose tables automatically;
-- these grants opt in. Row-level security above still limits what is visible.
-- ---------------------------------------------------------------------------
grant usage on schema public to anon;
grant select on jobs, occupations to anon;
grant insert on alert_signups to anon;
grant usage on sequence alert_signups_id_seq to anon;


-- ---------------------------------------------------------------------------
-- Every US employer with a benefit plan (Form 5500 and 5500-SF, Department of Labor,
-- public domain): the frame used to measure what share of employers, by industry, state
-- and size, our job boards cover, and to weight counts to match JOLTS. `load-form5500`.
create or replace function jm_name_key(n text) returns text language sql immutable as $$
    select regexp_replace(
             regexp_replace(lower(coalesce(n, '')),
               '\m(inc|incorporated|corp|corporation|co|company|ltd|limited|llc|llp|lp|plc|pc|pllc|holdings|holding|group|the|and)\M',
               '', 'g'),
             '[^a-z0-9]', '', 'g')
$$;
create table if not exists employer_universe (
    ein          text primary key,
    name         text not null,
    dba_name     text,
    city         text,
    state        text,
    zip          text,
    naics        text,
    participants integer not null default 0,
    plan_year    integer not null,
    name_key     text generated always as (jm_name_key(name)) stored,
    updated_at   timestamptz not null default now()
);
create index if not exists employer_universe_name_key_idx on employer_universe (name_key);
alter table employer_universe enable row level security;
create index if not exists employer_boards_name_key_idx on employer_boards (jm_name_key(company_name));

-- ---------------------------------------------------------------------------
-- Facts about each archived posting, for counting openings like JOLTS does: when it was
-- first and last seen open, where, the employer, and its AI exposure (moat). Kept up to date
-- by archive.record (new and changed postings) and write_seen_list (every posting seen).
alter table posting_hashes add column if not exists first_seen  date;
alter table posting_hashes add column if not exists last_seen   date;
alter table posting_hashes add column if not exists company     text;
alter table posting_hashes add column if not exists state       text;
alter table posting_hashes add column if not exists country     text;
alter table posting_hashes add column if not exists soc_code    text;
alter table posting_hashes add column if not exists moat_family text;
alter table posting_hashes add column if not exists moat_score  smallint;
alter table posting_hashes add column if not exists moat_band   text;
alter table posting_hashes add column if not exists title_industry text;  -- a guess from the title
create index if not exists posting_hashes_last_seen_idx on posting_hashes (last_seen);

-- SEC industry code for public companies (EDGAR), filled by tag-industries
alter table company_seeds add column if not exists sic text;

-- Each employer's JOLTS industry (by name key), from the best source we have.
create table if not exists employer_industry (
    name_key      text primary key,
    jolts_industry text not null,
    source        text not null,  -- sec, form5500, sam or osm
    detail        text,          -- the SIC, NAICS or OSM kind it came from
    participants  integer,       -- Form 5500 headcount where matched (firm size)
    updated_at    timestamptz not null default now()
);
alter table employer_industry enable row level security;
alter table employer_industry drop constraint if exists employer_industry_source_check;

-- JOLTS from BLS (jt.series and jt.data files), loaded by load-jolts.
create table if not exists jolts_series (
    series_id      text primary key,
    seasonal       text,
    industry_code  text,
    state_code     text,
    area_code      text,
    sizeclass_code text,
    dataelement_code text,
    ratelevel_code text,
    title          text
);
create table if not exists jolts_data (
    series_id text not null,
    period    date not null,     -- the month (first day)
    value     numeric,
    footnote  text,
    primary key (series_id, period)
);
alter table jolts_series enable row level security;
alter table jolts_data enable row level security;

-- Our openings by JOLTS bucket, each day after the nationwide run: US postings seen open
-- that day, by state, JOLTS industry, firm size and how the industry was known, with AI
-- exposure. Month-end days line up with JOLTS's reference date (last business day).
create table if not exists job_buckets (
    day            date not null,
    state          text not null,
    jolts_industry text not null,      -- 'unknown' when neither employer nor title tells
    industry_basis text not null,      -- employer | source | title | none
    size_band      text not null,      -- Form 5500 headcount band, or 'unknown'
    openings       integer not null,
    new_postings   integer not null,   -- first seen that day
    closed_postings integer not null,  -- last seen the day before, gone that day
    scored         integer not null,
    avg_moat       numeric(5,1),
    exposed        integer not null,   -- moat band 'exposed'
    primary key (day, state, jolts_industry, industry_basis, size_band)
);
alter table job_buckets enable row level security;


-- ---------------------------------------------------------------------------
-- Same-employer index. Each board read in full in a nightly run, with its open jobs that
-- night (board_reads); each day's index links only boards read in full on both that day
-- and the day before, so new boards, boards that failed or were cut short, and runs that
-- stopped early never move it (employer_index, built by employer-index after each run).
create table if not exists board_reads (
    day         date not null,
    ats         text not null,
    board_token text not null,
    company     text,
    open_jobs   integer not null,
    open_us     integer not null,
    capped      boolean not null default false,  -- list cut short by a cap: left out
    primary key (day, ats, board_token)
);
alter table board_reads enable row level security;
create table if not exists employer_index (
    day        date not null,
    segment    text not null,     -- 'US', 'outside US', or a JOLTS industry code (US jobs)
    boards     integer not null,  -- boards in both days' reads
    open_prev  integer not null,
    open_now   integer not null,
    link       numeric(8,5),      -- open_now / open_prev
    index_value numeric(9,3),     -- chained, 100 on the first day
    primary key (day, segment)
);
alter table employer_index enable row level security;
