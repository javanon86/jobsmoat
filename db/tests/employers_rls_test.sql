-- Access-rule tests for db/employers.sql. Run on a scratch database:
--   psql -f db/tests/supabase_mock.sql -f db/schema.sql -f db/accounts.sql -f db/employers.sql
--   psql -f db/tests/employers_rls_test.sql   (each line T1..T27 shows the expected result)
\set ON_ERROR_STOP 0
\set QUIET 1
\pset tuples_only on
insert into auth.users values ('11111111-1111-1111-1111-111111111111','boss@acme.test'),
 ('22222222-2222-2222-2222-222222222222','seeker@x.test'),('33333333-3333-3333-3333-333333333333','other@x.test')
 on conflict do nothing;
-- a scraped job
insert into jobs (source, source_job_id, dedupe_key, title, url, state, is_active, moat_score)
 values ('greenhouse','g1','gh:g1','Electrician','https://x/1','NY',true,88);

create or replace function as_user(u text) returns void language plpgsql as $$
begin perform set_config('request.jwt.claim.sub', u, false); end $$;

-- EMPLOYER
set role authenticated; select as_user('11111111-1111-1111-1111-111111111111');
insert into companies (owner_id, name, contact_first_name, contact_last_name) values (auth.uid(),'Acme Plumbing','Pat','Lee');
select 'T1 employer sees own company: ' || count(*) from companies;
insert into jobs (source, dedupe_key, title, url, state, is_active, review_status, moat_score, company_id, posted_by, salary_min, salary_max, salary_period, city, location_text, sponsor_plan, sponsor_status)
 values ('greenhouse','jm:1','Plumber','https://jobsmoat.com/x','CA',true,'approved',99,(select id from companies),auth.uid(),30,45,'hour','Albany','Albany, NY','premium','active');
select 'T2 post forced into review: ' || source||','||is_active||','||review_status||','||coalesce(moat_score::text,'null')||','||state||','||sponsor_status from jobs where posted_by=auth.uid();
update jobs set is_active=true where posted_by=auth.uid();
select 'T3 (expect error above: still in review)';
update jobs set review_status='approved' where posted_by=auth.uid();
select 'T4 (expect error above: not allowed)';
update jobs set moat_score=100 where posted_by=auth.uid();
select 'T5 moat score unchanged: ' || coalesce(moat_score::text,'null') from jobs where posted_by=auth.uid();
-- try to post for another company id
insert into jobs (dedupe_key,title,url,company_id,posted_by) values ('jm:2','X','u',999,auth.uid());
select 'T6 (expect RLS error above)';
update jobs set title='hacked' where source='greenhouse';
select 'T7 scraped job title: ' || title from jobs where source='greenhouse';
reset role;

-- admin approves (collector path)
update jobs set review_status='approved', is_active=true, moat_score=91 where source='jobsmoat';

-- SEEKER
set role authenticated; select as_user('22222222-2222-2222-2222-222222222222');
select 'T8 seeker sees jobs: ' || count(*) from jobs;
select 'T9 seeker sees companies: ' || count(*) from companies;
insert into job_applications (job_id, applicant_id, full_name, email) values ((select id from jobs where source='jobsmoat'), auth.uid(),'Sam Seeker','seeker@x.test');
insert into job_applications (job_id, applicant_id, full_name, email) values ((select id from jobs where source='greenhouse'), auth.uid(),'Sam','s@x');
select 'T10 (expect RLS error above: cannot apply to scraped job)';
insert into job_applications (job_id, applicant_id, full_name, email, status) values ((select id from jobs where source='jobsmoat'), auth.uid(),'Sam','s@x','hired');
select 'T11 (expect error above)';
update job_applications set status='hired';
select 'T12 seeker status after trying hired: ' || status from job_applications;
insert into application_messages (application_id, sender_id, body) values ((select id from job_applications), auth.uid(), 'Hi, I applied');
insert into storage.objects (bucket_id,name) values ('applications', (select id from job_applications)::text || '/resume.pdf');
select 'T13 seeker resume upload: ' || count(*) from storage.objects;
insert into hidden_jobs (user_id, job_id) values (auth.uid(), (select id from jobs where source='greenhouse'));
reset role;

-- EMPLOYER sees the applicant
set role authenticated; select as_user('11111111-1111-1111-1111-111111111111');
select 'T14 employer sees applications: ' || count(*) from job_applications;
update job_applications set status='interviewing';
select 'T15 status: ' || status from job_applications;
insert into application_messages (application_id, sender_id, body) values ((select id from job_applications), auth.uid(), 'Can you come in Tuesday?');
select 'T16 employer sees messages: ' || count(*) from application_messages;
select 'T17 employer sees resume: ' || count(*) from storage.objects;
select 'T18 employer sees hidden jobs of seeker: ' || count(*) from hidden_jobs;
reset role;

-- STRANGER
set role authenticated; select as_user('33333333-3333-3333-3333-333333333333');
select 'T19 stranger sees applications/messages/resumes/companies: ' || (select count(*) from job_applications)||'/'||(select count(*) from application_messages)||'/'||(select count(*) from storage.objects)||'/'||(select count(*) from companies);
insert into application_messages (application_id, sender_id, body) values ((select max(id) from job_applications), auth.uid(), 'spam');
select 'T20 (expect RLS error above)';
reset role;

-- ANON
set role anon;
select 'T21 anon sees active jobs: ' || count(*) from jobs;
reset role;
-- collector: expiry must not close direct posts
update jobs set last_seen_at = now() - interval '90 days';
update jobs set is_active = false where is_active and source <> 'jobsmoat' and last_seen_at < now() - make_interval(days => 30);
select 'T22 active after expiry: ' || string_agg(source, ',') from jobs where is_active;
-- seeker withdraws
set role authenticated; select as_user('22222222-2222-2222-2222-222222222222');
update job_applications set status='withdrawn';
select 'T23 after withdraw: ' || status from job_applications;
reset role;
reset role;
update jobs set is_active=false where source='jobsmoat';
set role authenticated; select as_user('22222222-2222-2222-2222-222222222222');
select 'T24 applicant still sees closed job: ' || count(*) from jobs where source='jobsmoat';
select as_user('33333333-3333-3333-3333-333333333333');
select 'T25 stranger sees closed job: ' || count(*) from jobs where source='jobsmoat';
reset role;
update jobs set is_active=true, review_status='approved' where source='jobsmoat';
set role authenticated; select as_user('11111111-1111-1111-1111-111111111111');
update jobs set salary_max=50 where posted_by=auth.uid();
select 'T26 pay change stays live: ' || is_active || ',' || review_status from jobs where posted_by=auth.uid();
update jobs set title='Master Plumber' where posted_by=auth.uid();
select 'T27 title change back to review: ' || is_active || ',' || review_status || ',' || coalesce(moat_score::text,'null') from jobs where posted_by=auth.uid();
reset role;
