-- =============================================================================
-- JobsMoat outcome data: what job people are leaving, their consent choices, and
-- privacy-friendly usage events. Supabase only. Runs after accounts.sql. Safe to re-run.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- Profile answers from the welcome step (all optional)
-- ---------------------------------------------------------------------------
alter table public.profiles add column if not exists job_situation text
    check (job_situation in ('working_looking', 'job_ending', 'not_working', 'student', 'returning', 'other'));
alter table public.profiles add column if not exists leaving_soc_code text check (char_length(leaving_soc_code) <= 12);
alter table public.profiles add column if not exists leaving_moat_score smallint check (leaving_moat_score between 0 and 100);
alter table public.profiles add column if not exists referred_by text check (char_length(referred_by) <= 80);
alter table public.profiles add column if not exists onboarded_at timestamptz;

-- Consent choices: off unless the person turns them on; each change is logged below
alter table public.profiles add column if not exists consent_checkins boolean not null default false;
alter table public.profiles add column if not exists consent_checkins_at timestamptz;
alter table public.profiles add column if not exists consent_research boolean not null default false;
alter table public.profiles add column if not exists consent_research_at timestamptz;

create table if not exists public.consent_log (
    id            bigserial primary key,
    user_id       uuid not null references auth.users (id) on delete cascade,
    consent       text not null check (consent in ('checkins', 'research')),
    granted       boolean not null,
    wording       text not null check (char_length(wording) <= 600),  -- the exact sentence the person saw
    created_at    timestamptz not null default now()
);
create index if not exists consent_log_user_idx on public.consent_log (user_id, created_at desc);
alter table public.consent_log enable row level security;
drop policy if exists "people record their own consent" on public.consent_log;
create policy "people record their own consent" on public.consent_log
    for insert to authenticated with check (user_id = (select auth.uid()));
drop policy if exists "people read their own consent" on public.consent_log;
create policy "people read their own consent" on public.consent_log
    for select to authenticated using (user_id = (select auth.uid()));
grant select, insert on public.consent_log to authenticated;
grant usage on sequence public.consent_log_id_seq to authenticated;

-- ---------------------------------------------------------------------------
-- Usage events: searches, job views, apply clicks. No IP address, no ad trackers.
-- session_id is a random first-party cookie. If an account is deleted, its events
-- stay only as anonymous counts (user_id is cleared).
-- Nobody can read events through the website; reports run with the database password.
-- ---------------------------------------------------------------------------
create table if not exists public.events (
    id            bigserial primary key,
    created_at    timestamptz not null default now(),
    session_id    uuid not null,
    user_id       uuid references auth.users (id) on delete set null,
    type          text not null check (type in ('page_view', 'search', 'job_view', 'apply_click', 'apply_submit',
                                                'save_job', 'check_job', 'signup')),
    path          text check (char_length(path) <= 300),
    job_id        bigint,
    query         text check (char_length(query) <= 200),
    place         text check (char_length(place) <= 120),
    result_count  integer,
    moat_score    smallint,
    referrer      text check (char_length(referrer) <= 200),
    utm_source    text check (char_length(utm_source) <= 80),
    utm_campaign  text check (char_length(utm_campaign) <= 80),
    device        text check (device in ('mobile', 'tablet', 'desktop'))
);
create index if not exists events_time_idx on public.events (created_at desc);
create index if not exists events_type_time_idx on public.events (type, created_at desc);
alter table public.events enable row level security;
drop policy if exists "the website adds events" on public.events;
create policy "the website adds events" on public.events
    for insert to anon, authenticated
    with check (user_id is null or user_id = (select auth.uid()));
grant insert on public.events to anon, authenticated;
grant usage on sequence public.events_id_seq to anon, authenticated;
