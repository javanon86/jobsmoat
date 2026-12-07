-- =============================================================================
-- JobsMoat accounts: profiles, saved jobs, applications and private resumes.
-- Supabase only (uses auth.users, auth.uid() and Storage). Safe to re-run.
-- Applied by `python -m jobsmoat_collector setup-accounts` (the "Database setup"
-- GitHub workflow) or by pasting into the Supabase SQL editor.
-- Every table is locked to its owner with row-level security.
-- =============================================================================

-- ---------------------------------------------------------------------------
-- Profiles: one row per signed-in person
-- ---------------------------------------------------------------------------
create table if not exists public.profiles (
    id                  uuid primary key references auth.users (id) on delete cascade,
    full_name           text check (char_length(full_name) <= 120),
    current_job         text check (char_length(current_job) <= 120),
    location            text check (char_length(location) <= 120),
    resume_path         text,
    resume_name         text,
    resume_uploaded_at  timestamptz,
    created_at          timestamptz not null default now(),
    updated_at          timestamptz not null default now()
);

alter table public.profiles enable row level security;

drop policy if exists "people read their own profile" on public.profiles;
create policy "people read their own profile" on public.profiles
    for select to authenticated using (id = (select auth.uid()));

drop policy if exists "people create their own profile" on public.profiles;
create policy "people create their own profile" on public.profiles
    for insert to authenticated with check (id = (select auth.uid()));

drop policy if exists "people update their own profile" on public.profiles;
create policy "people update their own profile" on public.profiles
    for update to authenticated using (id = (select auth.uid())) with check (id = (select auth.uid()));

-- ---------------------------------------------------------------------------
-- Saved jobs
-- ---------------------------------------------------------------------------
create table if not exists public.saved_jobs (
    user_id     uuid   not null references auth.users (id) on delete cascade,
    job_id      bigint not null references public.jobs (id) on delete cascade,
    created_at  timestamptz not null default now(),
    primary key (user_id, job_id)
);

alter table public.saved_jobs enable row level security;

drop policy if exists "people manage their saved jobs" on public.saved_jobs;
create policy "people manage their saved jobs" on public.saved_jobs
    for all to authenticated using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

-- ---------------------------------------------------------------------------
-- Applications: logged when someone clicks Apply; they update the status
-- ---------------------------------------------------------------------------
create table if not exists public.applications (
    id          bigserial primary key,
    user_id     uuid   not null references auth.users (id) on delete cascade,
    job_id      bigint not null references public.jobs (id) on delete cascade,
    status      text   not null default 'started'
                check (status in ('started', 'applied', 'interviewing', 'offer', 'not_selected', 'withdrawn')),
    created_at  timestamptz not null default now(),
    updated_at  timestamptz not null default now(),
    unique (user_id, job_id)
);

create index if not exists applications_user_idx on public.applications (user_id, updated_at desc);

alter table public.applications enable row level security;

drop policy if exists "people manage their applications" on public.applications;
create policy "people manage their applications" on public.applications
    for all to authenticated using (user_id = (select auth.uid())) with check (user_id = (select auth.uid()));

-- ---------------------------------------------------------------------------
-- Data API access (new Supabase projects need explicit grants)
-- ---------------------------------------------------------------------------
grant usage on schema public to authenticated;
grant select on public.jobs, public.occupations to authenticated;
grant insert on public.alert_signups to authenticated;
grant usage on sequence public.alert_signups_id_seq to authenticated;
grant select, insert, update on public.profiles to authenticated;
grant select, insert, delete on public.saved_jobs to authenticated;
grant select, insert, update, delete on public.applications to authenticated;
grant usage on sequence public.applications_id_seq to authenticated;

-- ---------------------------------------------------------------------------
-- Resumes: private bucket; each person can only touch files in their own folder
-- (resumes/<user id>/...). 4 MB max, PDF or Word.
-- ---------------------------------------------------------------------------
insert into storage.buckets (id, name, public, file_size_limit, allowed_mime_types)
values ('resumes', 'resumes', false, 4194304, array[
    'application/pdf',
    'application/msword',
    'application/vnd.openxmlformats-officedocument.wordprocessingml.document'
])
on conflict (id) do update
    set public = false,
        file_size_limit = excluded.file_size_limit,
        allowed_mime_types = excluded.allowed_mime_types;

drop policy if exists "people read their own resumes" on storage.objects;
create policy "people read their own resumes" on storage.objects
    for select to authenticated
    using (bucket_id = 'resumes' and (storage.foldername(name))[1] = (select auth.uid())::text);

drop policy if exists "people upload their own resumes" on storage.objects;
create policy "people upload their own resumes" on storage.objects
    for insert to authenticated
    with check (bucket_id = 'resumes' and (storage.foldername(name))[1] = (select auth.uid())::text);

drop policy if exists "people replace their own resumes" on storage.objects;
create policy "people replace their own resumes" on storage.objects
    for update to authenticated
    using (bucket_id = 'resumes' and (storage.foldername(name))[1] = (select auth.uid())::text)
    with check (bucket_id = 'resumes' and (storage.foldername(name))[1] = (select auth.uid())::text);

drop policy if exists "people delete their own resumes" on storage.objects;
create policy "people delete their own resumes" on storage.objects
    for delete to authenticated
    using (bucket_id = 'resumes' and (storage.foldername(name))[1] = (select auth.uid())::text);

-- ---------------------------------------------------------------------------
-- Delete my account: removes the sign-in and (by cascade) profile, saved jobs
-- and applications. The website deletes the resume file first.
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
    delete from auth.users where id = auth.uid();
end;
$$;

revoke all on function public.delete_my_account() from public, anon;
grant execute on function public.delete_my_account() to authenticated;
