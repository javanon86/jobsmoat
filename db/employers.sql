-- =============================================================================
-- JobsMoat employers: company accounts, job posts made on JobsMoat, applications
-- to those posts, messages between employers and applicants, and the job seeker
-- preferences used on the signed-in home page.
-- Supabase only (auth.users, auth.uid(), Storage). Runs after accounts.sql. Safe to re-run.
-- Every table is locked down with row-level security.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- Job seeker preferences (signed-in home: "Add pay", "Add commute")
-- ---------------------------------------------------------------------------
alter table public.profiles add column if not exists desired_pay numeric check (desired_pay >= 0 and desired_pay < 10000000);
alter table public.profiles add column if not exists desired_pay_period text check (desired_pay_period in ('hour', 'year'));
alter table public.profiles add column if not exists commute_from text check (char_length(commute_from) <= 120);
alter table public.profiles add column if not exists phone text check (char_length(phone) <= 30);

-- "Not interested": jobs a person has hidden from their lists
create table if not exists public.hidden_jobs (
    user_id     uuid   not null references auth.users (id) on delete cascade,
    job_id      bigint not null references public.jobs (id) on delete cascade,
    created_at  timestamptz not null default now(),
    primary key (user_id, job_id)
);
alter table public.hidden_jobs enable row level security;
drop policy if exists "people manage their hidden jobs" on public.hidden_jobs;
create policy "people manage their hidden jobs" on public.hidden_jobs
    for all to authenticated using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));
grant select, insert, delete on public.hidden_jobs to authenticated;

-- ---------------------------------------------------------------------------
-- Companies: one employer account per signed-in person (for now)
-- ---------------------------------------------------------------------------
create table if not exists public.companies (
    id                  bigserial primary key,
    owner_id            uuid not null unique references auth.users (id) on delete cascade,
    name                text not null check (char_length(name) between 1 and 120),
    website             text check (char_length(website) <= 200),
    contact_first_name  text not null check (char_length(contact_first_name) between 1 and 60),
    contact_last_name   text not null check (char_length(contact_last_name) between 1 and 60),
    phone               text check (char_length(phone) <= 30),
    heard_about         text check (char_length(heard_about) <= 60),
    city                text check (char_length(city) <= 80),
    about               text check (char_length(about) <= 2000),
    created_at          timestamptz not null default now(),
    updated_at          timestamptz not null default now()
);
alter table public.companies enable row level security;
drop policy if exists "owners manage their company" on public.companies;
create policy "owners manage their company" on public.companies
    for all to authenticated using (owner_id = (select auth.uid())) with check (owner_id = (select auth.uid()));
grant select, insert, update on public.companies to authenticated;
grant usage on sequence public.companies_id_seq to authenticated;

-- ---------------------------------------------------------------------------
-- Job posts made on JobsMoat live in the same jobs table (source = 'jobsmoat'),
-- so search, Moat Scores and regions work the same for every job.
-- ---------------------------------------------------------------------------
alter table public.jobs add column if not exists company_id bigint references public.companies (id) on delete set null;
alter table public.jobs add column if not exists posted_by uuid references auth.users (id) on delete set null;
alter table public.jobs add column if not exists description text check (char_length(description) <= 10000);
alter table public.jobs add column if not exists review_status text not null default 'approved'
    check (review_status in ('pending', 'approved', 'rejected'));
alter table public.jobs add column if not exists sponsor_plan text not null default 'free'
    check (sponsor_plan in ('free', 'standard', 'premium'));
alter table public.jobs add column if not exists sponsor_status text not null default 'none'
    check (sponsor_status in ('none', 'requested', 'active'));
create index if not exists jobs_posted_by_idx on public.jobs (posted_by) where posted_by is not null;

-- Employers can't approve their own posts, buy a placement by editing a row, or move a post
-- to someone else. New posts always start in review and closed; JobsMoat approves them.
create or replace function public.guard_employer_job_posts()
returns trigger
language plpgsql
set search_path = ''
as $$
begin
    if current_user not in ('authenticated', 'anon') then
        return new;  -- the collector and admins
    end if;
    new.state := 'NY';  -- JobsMoat is New York only
    if tg_op = 'INSERT' then
        -- Moat Score, occupation and region are filled by the collector, never by the employer
        new.moat_score := null; new.moat_band := null; new.moat_family := null; new.moat_confidence := null;
        new.moat_reasons := null; new.moat_model_version := null; new.soc_code := null;
        new.occupation_title := null; new.county := null; new.region := null;
        new.source := 'jobsmoat';
        new.source_job_id := coalesce(new.source_job_id, gen_random_uuid()::text);
        new.company := (select c.name from public.companies c where c.id = new.company_id);
        new.url := 'https://jobsmoat.com/jobs/' || new.id;  -- applications happen on JobsMoat
        new.is_active := false;
        new.review_status := 'pending';
        new.sponsor_status := case when new.sponsor_plan = 'free' then 'none' else 'requested' end;
        new.first_seen_at := now();
        new.last_seen_at := now();
        new.posted_at := now();
        return new;
    end if;
    if new.source is distinct from old.source or new.posted_by is distinct from old.posted_by
       or new.company_id is distinct from old.company_id or new.review_status is distinct from old.review_status
       or new.sponsor_status is distinct from old.sponsor_status or new.dedupe_key is distinct from old.dedupe_key then
        raise exception 'that change is not allowed';
    end if;
    if new.is_active and not old.is_active and old.review_status <> 'approved' then
        raise exception 'this job is still in review';
    end if;
    if new.title is distinct from old.title or new.city is distinct from old.city
       or new.location_text is distinct from old.location_text then
        -- re-scored and re-located on the collector's next run
        new.moat_score := null; new.moat_band := null; new.moat_family := null; new.moat_confidence := null;
        new.moat_reasons := null; new.moat_model_version := null; new.soc_code := null;
        new.occupation_title := null; new.county := null; new.region := null;
    else
        new.moat_score := old.moat_score; new.moat_band := old.moat_band; new.moat_family := old.moat_family;
        new.moat_confidence := old.moat_confidence; new.moat_reasons := old.moat_reasons;
        new.moat_model_version := old.moat_model_version; new.soc_code := old.soc_code;
        new.occupation_title := old.occupation_title; new.county := old.county; new.region := old.region;
    end if;
    -- a rejected post that is edited goes back for review; so does a new title or description,
    -- so an approved post can't be turned into a different ad
    if old.review_status = 'rejected'
       or new.title is distinct from old.title or new.description is distinct from old.description then
        new.review_status := 'pending';
        new.is_active := false;
    end if;
    if new.sponsor_plan is distinct from old.sponsor_plan then
        new.sponsor_status := case when new.sponsor_plan = 'free' then 'none' else 'requested' end;
    end if;
    new.url := old.url;
    new.company := old.company;
    new.last_seen_at := now();
    return new;
end;
$$;

drop trigger if exists guard_employer_job_posts on public.jobs;
create trigger guard_employer_job_posts before insert or update on public.jobs
    for each row execute function public.guard_employer_job_posts();

drop policy if exists "employers read their own posts" on public.jobs;
create policy "employers read their own posts" on public.jobs
    for select to authenticated using (posted_by = (select auth.uid()));

drop policy if exists "employers create posts for their company" on public.jobs;
create policy "employers create posts for their company" on public.jobs
    for insert to authenticated
    with check (
        posted_by = (select auth.uid())
        and company_id in (select c.id from public.companies c where c.owner_id = (select auth.uid()))
    );

drop policy if exists "employers edit their own posts" on public.jobs;
create policy "employers edit their own posts" on public.jobs
    for update to authenticated
    using (posted_by = (select auth.uid()))
    with check (posted_by = (select auth.uid()));

grant insert, update on public.jobs to authenticated;
grant usage on sequence public.jobs_id_seq to authenticated;

-- ---------------------------------------------------------------------------
-- Applications to jobs posted on JobsMoat ("Apply on JobsMoat")
-- ---------------------------------------------------------------------------
create table if not exists public.job_applications (
    id            bigserial primary key,
    job_id        bigint not null references public.jobs (id) on delete cascade,
    applicant_id  uuid   not null references auth.users (id) on delete cascade,
    full_name     text   not null check (char_length(full_name) between 1 and 120),
    email         text   not null check (char_length(email) between 3 and 200),
    phone         text   check (char_length(phone) <= 30),
    note          text   check (char_length(note) <= 2000),
    resume_path   text,
    resume_name   text,
    status        text   not null default 'new'
                  check (status in ('new', 'reviewing', 'interviewing', 'offer', 'hired', 'not_selected', 'withdrawn')),
    created_at    timestamptz not null default now(),
    updated_at    timestamptz not null default now(),
    unique (job_id, applicant_id)
);
create index if not exists job_applications_job_idx on public.job_applications (job_id, created_at desc);
create index if not exists job_applications_applicant_idx on public.job_applications (applicant_id, created_at desc);
alter table public.job_applications enable row level security;

drop policy if exists "people apply to open JobsMoat posts" on public.job_applications;
create policy "people apply to open JobsMoat posts" on public.job_applications
    for insert to authenticated
    with check (
        applicant_id = (select auth.uid())
        and status = 'new'
        and exists (select 1 from public.jobs j where j.id = job_id and j.source = 'jobsmoat' and j.is_active)
    );

drop policy if exists "applicants read their applications" on public.job_applications;
create policy "applicants read their applications" on public.job_applications
    for select to authenticated using (applicant_id = (select auth.uid()));

drop policy if exists "employers read applications to their posts" on public.job_applications;
create policy "employers read applications to their posts" on public.job_applications
    for select to authenticated
    using (job_id in (select j.id from public.jobs j where j.posted_by = (select auth.uid())));

drop policy if exists "employers update applicant status" on public.job_applications;
create policy "employers update applicant status" on public.job_applications
    for update to authenticated
    using (job_id in (select j.id from public.jobs j where j.posted_by = (select auth.uid())))
    with check (job_id in (select j.id from public.jobs j where j.posted_by = (select auth.uid())) and status <> 'withdrawn');

drop policy if exists "applicants withdraw" on public.job_applications;
create policy "applicants withdraw" on public.job_applications
    for update to authenticated
    using (applicant_id = (select auth.uid()))
    with check (applicant_id = (select auth.uid()) and status = 'withdrawn');

grant select, insert on public.job_applications to authenticated;
grant update (status, updated_at) on public.job_applications to authenticated;
grant usage on sequence public.job_applications_id_seq to authenticated;

-- Who may see an application and its messages: the applicant and the employer who posted the job
create or replace function public.can_access_application(app_id bigint)
returns boolean
language sql
stable
security definer
set search_path = ''
as $$
    select exists (
        select 1
        from public.job_applications a
        join public.jobs j on j.id = a.job_id
        where a.id = app_id
          and (a.applicant_id = (select auth.uid()) or j.posted_by = (select auth.uid()))
    );
$$;
revoke all on function public.can_access_application(bigint) from public, anon;
grant execute on function public.can_access_application(bigint) to authenticated;

-- Applicants can still see a job they applied to after it closes (for their messages and tracker).
-- A security-definer helper avoids a policy loop between jobs and job_applications.
create or replace function public.my_applied_job_ids()
returns setof bigint
language sql
stable
security definer
set search_path = ''
as $$
    select a.job_id from public.job_applications a where a.applicant_id = (select auth.uid());
$$;
revoke all on function public.my_applied_job_ids() from public, anon;
grant execute on function public.my_applied_job_ids() to authenticated;

drop policy if exists "applicants read jobs they applied to" on public.jobs;
create policy "applicants read jobs they applied to" on public.jobs
    for select to authenticated using (id in (select public.my_applied_job_ids()));

-- ---------------------------------------------------------------------------
-- Messages between an employer and an applicant, one thread per application
-- ---------------------------------------------------------------------------
create table if not exists public.application_messages (
    id              bigserial primary key,
    application_id  bigint not null references public.job_applications (id) on delete cascade,
    sender_id       uuid   not null references auth.users (id) on delete cascade,
    body            text   not null check (char_length(body) between 1 and 4000),
    created_at      timestamptz not null default now()
);
create index if not exists application_messages_thread_idx on public.application_messages (application_id, created_at);
alter table public.application_messages enable row level security;

drop policy if exists "participants read messages" on public.application_messages;
create policy "participants read messages" on public.application_messages
    for select to authenticated using (public.can_access_application(application_id));

drop policy if exists "participants send messages" on public.application_messages;
create policy "participants send messages" on public.application_messages
    for insert to authenticated
    with check (sender_id = (select auth.uid()) and public.can_access_application(application_id));

grant select, insert on public.application_messages to authenticated;
grant usage on sequence public.application_messages_id_seq to authenticated;

-- ---------------------------------------------------------------------------
-- Resumes sent with an application: private bucket, <application id>/<file>.
-- The applicant uploads; the applicant and the hiring employer can read.
-- ---------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('applications', 'applications', false, 4194304, array[
    'application/pdf',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
])
on conflict (id) do update
    set public = false,
        file_size_limit = excluded.file_size_limit,
        allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists "applicants upload application resumes" on storage.objects;
create policy "applicants upload application resumes" on storage.objects
    for insert to authenticated
    with check (
        bucket_id = 'applications'
        and (storage.foldername(name))[1] ~ '^[0-9]{1,18}$'
        and exists (
            select 1 from public.job_applications a
            where a.id = ((storage.foldername(name))[1])::bigint and a.applicant_id = (select auth.uid())
        )
    );

drop policy if exists "applicants and employers read application resumes" on storage.objects;
create policy "applicants and employers read application resumes" on storage.objects
    for select to authenticated
    using (
        bucket_id = 'applications'
        and (storage.foldername(name))[1] ~ '^[0-9]{1,18}$'
        and public.can_access_application(((storage.foldername(name))[1])::bigint)
    );

drop policy if exists "applicants delete application resumes" on storage.objects;
create policy "applicants delete application resumes" on storage.objects
    for delete to authenticated
    using (
        bucket_id = 'applications'
        and (storage.foldername(name))[1] ~ '^[0-9]{1,18}$'
        and exists (
            select 1 from public.job_applications a
            where a.id = ((storage.foldername(name))[1])::bigint and a.applicant_id = (select auth.uid())
        )
    );

-- ---------------------------------------------------------------------------
-- Delete my account: also close any jobs the person posted
-- ---------------------------------------------------------------------------
create or replace function public.delete_my_account()
returns void
language plpgsql
security definer
set search_path = ''
as $$
begin
    if auth.uid() is null then
        raise exception 'not signed in';
    end if;
    update public.jobs set is_active = false where posted_by = auth.uid();
    delete from auth.users where id = auth.uid();
end;
$$;

revoke all on function public.delete_my_account() from public, anon;
grant execute on function public.delete_my_account() to authenticated;
