# JobsMoat

**AI is changing work. We help you transform.**

Job search for roles where AI is a complement, not a replacement. Every listing gets a **Moat Score** (0–100) for how much of the work depends on human skill, judgment and trust.

```
 USAJOBS API ─┐
 Adzuna API ──┤                                   ┌───────────────┐      ┌──────────────────┐
 Greenhouse ──┼─► collector (Python, every 6h) ──►│ Supabase      │ ───► │ jobsmoat.com     │
 Lever ───────┤   normalize → dedupe → Moat Score │ Postgres      │      │ Next.js on Vercel│
 Ashby ───────┤                                   └───────────────┘      └──────────────────┘
 Alert emails ┘   (GitHub Actions)
```

| Folder | What it is |
| --- | --- |
| `collector/` | Python package that fetches jobs, scores them and loads them into Postgres |
| `db/schema.sql` | Database tables, search index and read-only access rules for the website |
| `web/` | The jobsmoat.com search site (Next.js) |
| `.github/workflows/` | `collect.yml` runs the collector every 6 hours; `ci.yml` runs the tests |

## Training for high-moat jobs (`/training`)

The training finder lists local programs and apprenticeships for any job. It appears in three places: its own page, the "Check your job" results (training for your top two moves), and a link on every job.

- **Data:** CareerOneStop's free training API, sponsored by the U.S. Department of Labor. Programs on a state's Eligible Training Provider List are marked **"May be free with WIOA,"** because WIOA can pay for them for eligible laid-off and at-risk workers. Those programs are listed first.
- **Setup:** request API access at careeronestop.org/Developers/WebAPI. Then add `CAREERONESTOP_USER_ID` and `CAREERONESTOP_API_TOKEN` in Vercel. Without them, the site links to CareerOneStop's own training finder instead.
- **Later revenue:** clicks out to schools are where paid training-lead partnerships plug in, as described in the business plan.

## Where the jobs come from

| Source | What it is | Cost | Key needed |
| --- | --- | --- | --- |
| USAJOBS | Official federal jobs API, built for third-party job sites | Free | Yes |
| Adzuna | Job aggregator API; listings must link through Adzuna and credit it (the site footer does) | Free tier | Yes |
| Greenhouse, Lever, Ashby | Public job-board APIs that power companies' own careers pages | Free | No — add companies to `collector/jobsmoat_collector/data/boards.csv` |
| Job-alert emails | Alerts from Indeed, LinkedIn, Glassdoor, ZipRecruiter, Monster and SimplyHired, read from a dedicated inbox | Free | Gmail app password |

**About alert emails.** Indeed, LinkedIn and similar sites forbid automated collection and reuse of their listings in their terms. To keep exposure low, the email reader stores only the title, company, location, any salary line and a clean link back to the original posting. It never stores descriptions, and every job sends people to the source site to apply. You can turn it off anytime by setting the repository variable `EMAIL_ALERTS_ENABLED` to `false`. Talk to a lawyer before relying on this source at scale.

## New York focus

JobsMoat covers New York State first. The collector keeps only New York jobs (`TARGET_STATES`, default `NY`; set it to empty for the whole U.S.), asks Adzuna and USAJOBS for New York results, and closes jobs outside the target states on each run. Every New York job gets its county and one of the state's 10 economic development regions (`collector/jobsmoat_collector/ny.py`; city-to-county data from kelvins/US-Cities-Database, MIT). The site has a region filter and understands region names in location searches ("Long Island", "Western New York").

## The JobsMoat Index and Moat Score (v2)

Every job gets a **Moat Score** from 5 to 95: **75+** strong moat, **55–74** moderate, **under 55** high AI impact. The site lists every job, highest score first. The full method is on the site's "How the Moat Score works" page.

**How the index is built** (`collector/jobsmoat_collector/index/build.py`), for each of the 923 O*NET occupations:

1. **AI exposure:** the importance-weighted share of the occupation's tasks that AI tools can speed up. Task ratings come from "GPTs are GPTs" (Eloundou et al., 2023), averaging the human and model labels.
2. **Human anchors:** the occupation's three strongest traits that keep people essential (hands-on work, close contact, caring for others, safety responsibility, outdoor or hazardous settings, repair), from O*NET Work Context and Work Activities.
3. **Automation (v2):** a robotics factor for routine physical work in controlled settings with little decision-making (hands-on care exempt), and a self-driving factor for driving-centered jobs (exempt when people, safety, leadership or repair dominate).
4. **Score:** 0.5 × (1 − exposure) + 0.5 × anchors − 0.25 × robotics − 0.15 × self-driving, ranked against all occupations and mapped to 5–95.

**Postings:** each job title is matched to an occupation using O*NET's 40,000+ job titles (`index/titles.py`; the site's `web/lib/titles.ts` is identical, and a test checks they agree). Postings gain points for licensed and senior roles and lose points for entry-level and remote work. Titles that don't match fall back to the v0 rules (`moat/score.py`).

**Career moves** (`transitions.json`): for each occupation, the best higher-scoring moves, ranked by:

- skill, knowledge and work-activity overlap
- score gain, minus extra training needed
- a boost for O*NET's related occupations and for the hand-picked moves in `moat/moves.py`

Candidates come from the common, accessible jobs listed in `index/destinations.txt` (edit freely).

**Rebuilding** (when O*NET or the research data updates):

```bash
pip install -e "collector[index]"
# O*NET: onetcenter.org/database.html -> All Files (CSV, text or Excel), unzipped
# Exposure: github.com/openai/GPTs-are-GPTs -> data/full_labelset.tsv
python -m jobsmoat_collector build-index --onet path/to/db_31_0_excel --exposure path/to/full_labelset.tsv
```

This writes `collector/jobsmoat_collector/data/index/` and `web/data/index/`; commit both. The collector workflow copies occupations into the database on every run (`load-index`).

**Known limits:** the exposure data covers AI tools for text, data and images; the robotics and self-driving factors are estimates from O*NET work traits. Scores are relative to other occupations. Data comes from O*NET 31.0 (USDOL/ETA, CC BY 4.0) and GPTs-are-GPTs (MIT); keep the attribution in the site footer.

## Accounts (sign-in, profile, resume)

Visitors can browse and check their job without an account. **Apply** and **Save** ask them to sign in (Google or an email link). Signed-in people get a profile page (`/profile`) with their details, a private resume, saved jobs, an application tracker and account deletion.

- **Database:** `db/accounts.sql` (profiles, saved_jobs, applications, a private `resumes` storage bucket, row-level security so people only ever see their own data, and `delete_my_account()`). The **Database setup** workflow applies it whenever `db/` changes, or run it from the Actions tab.
- **Website:** `lib/supabase/server.ts` (session from cookies), `proxy.ts` (keeps sessions fresh), `app/login`, `app/auth/callback`, `app/profile`, `app/apply/[id]` (sign-in, record the application, then open the posting).

**Supabase settings (one-time, in the Supabase dashboard):**

1. Authentication → URL Configuration: Site URL `https://jobsmoat.com`; Redirect URLs `https://jobsmoat.com/**`, `https://www.jobsmoat.com/**`, `https://jobsmoat.vercel.app/**`, `http://localhost:3000/**`.
2. Authentication → Sign In / Providers → Google: turn on, paste the Client ID and Secret from Google Cloud (OAuth client, type "Web application", authorized redirect URI `https://<project>.supabase.co/auth/v1/callback`).
3. Authentication → Emails → templates "Magic link" and "Confirm signup": make the button link `{{ .RedirectTo }}&token_hash={{ .TokenHash }}&type=email` so links work even when opened in a different browser or app.
4. Before launch, set up custom SMTP (Authentication → Emails → SMTP) so sign-in emails aren't limited to a few per hour.

## Posting archive and daily stats (`collector/jobsmoat_collector/archive.py`)

JobsMoat keeps everything it collects.

- **Every version of every posting:** each collector run archives the postings that are new or changed since their last saved version, with the full description (never for email alerts), plus the list of every id seen, so any day's New York job market can be rebuilt. Unchanged postings only cost a hash check (`posting_hashes`).
- **Where it goes:** gzip JSON-lines chunks wait in `archive_chunks` until `archive-upload` moves them to S3-compatible storage at `jobs/YYYY/MM/DD/{postings|seen}/{source}-{id}.jsonl.gz`. Set the `ARCHIVE_S3_ENDPOINT`, `ARCHIVE_S3_REGION`, `ARCHIVE_S3_ACCESS_KEY_ID`, `ARCHIVE_S3_SECRET_ACCESS_KEY` and `ARCHIVE_S3_BUCKET` secrets (Supabase Storage → S3 access keys, private bucket `archive`).
- **Oracle ids:** from Dec 11 an Oracle posting's id is `<host>:<requisition>`, so a requisition shown on several of one employer's career sites counts once. The Dec 10 files use `<host>|<site>:<requisition>`; drop the `|<site>` part to join them.
- **Daily stats:** `snapshot-stats` saves one row per day for New York overall and per source, region, Moat band, occupation family, employment type and workplace type: live jobs, new jobs, jobs with pay, median annual pay, average Moat Score. Kept in the database forever (`daily_stats`).
- **Every job nationwide:** `archive-national` reads every known Greenhouse, Lever, Ashby, ADP Workforce Now, Paylocity, iCIMS, Oracle Recruiting Cloud, Workable and BambooHR board (job lists; ADP, Paylocity, iCIMS, Oracle and BambooHR without full descriptions), a seventh of the Workday boards each night (job list only, stops at the first rate limit) (any board with jobs anywhere, not just New York) and writes new or changed postings straight to object storage, daily via **Archive every job nationwide**. The website and the `jobs` table stay New York only.  Until the storage secrets exist, its chunks wait in the database (Supabase Pro has room) and `archive-upload` moves them later.
- Both run in the `archive` job of **Collect employer boards and state jobs**; **Job stats** reports archive size and how many days of stats exist.

## Outcome data and usage (`db/outcomes.sql`)

- **Welcome step (`/welcome`):** after someone's first sign-in they're asked, optionally, where they are in their search, what job they're leaving or last had (stored with its Moat Score and occupation code), and where they're looking. Employers skip it.
- **Consent:** two separate opt-in boxes, off by default: check-in emails at 30, 90 and 180 days, and use of their answers in anonymous reports (groups of 10 or more). Every choice is logged in `consent_log` with the exact wording shown (`lib/consent.ts`). People change them on their profile.
- **Usage events:** `events` records page views, searches, job views, saves, apply clicks, applications, Check your job titles and sign-ups, tied to a random first-party cookie (`jm_sid`) and the account if signed in. No IP address, no third-party trackers. `?ref=<code>` or `utm_source` on any link is remembered for 90 days and saved with the sign-up, so invite links show which channel works (e.g. `https://jobsmoat.com/?ref=friends`). The website can add events but never read them; the **Job stats** workflow reports them.

## Employers (`/employers`)

Employers post New York jobs directly on JobsMoat, free. Layout follows the big job sites, in JobsMoat's design.

- **Pages:** `/employers` (landing), `/employers/pricing` (Free, Sponsored, Featured; paid plans are request-only until billing exists), `/employers/signup` (create the company after signing in), then a workspace with a left icon rail (a bottom tab bar on phones): Post a job, Jobs, Candidates, Messages, Insights, Company.
- **Posts live in the `jobs` table** with `source = 'jobsmoat'`, so search, regions and Moat Scores work the same. A database trigger forces every new post into review (closed), blocks employers from approving their own posts or setting a Moat Score, and sends a post back to review when its title or description changes. The collector scores new posts on each run and never expires them early (60 days after the last edit).
- **Review posts:** run the **Review employer posts** workflow in GitHub Actions. With empty boxes it lists posts waiting; put job ids in *approve* or *reject* and run again. A post needs a pay range to be approved (NY Labor Law 194-b). Locally: `python -m jobsmoat_collector review-posts --approve 12,13`.
- **Applying:** job seekers apply on `/jobs/{id}/apply` with their saved or a new resume. The resume is copied into the private `applications` bucket, readable only by the applicant and the employer who posted the job. Each application has a message thread (`/messages`, `/employers/messages`).
- **Fair hiring:** candidates are listed newest first. JobsMoat never scores, ranks or screens applicants (NYC Local Law 144).
- **Job seekers:** signed-in home says hello, has *Add pay* / *Add commute* chips that tailor "Jobs for you", a resume nudge, and a *Not interested* button that hides a job everywhere (undo from the profile).
- **Access-rule tests:** `db/tests/` runs the rules on plain Postgres with a small Supabase stand-in (see the top of `db/tests/employers_rls_test.sql`).

## Check your job (`/my-moves`)

Visitors type their current job and see three things:

- that job's Moat Score
- related roles that fit their experience
- the highest-scoring jobs near them, with the city filled in automatically from Vercel's location headers

Thin city results are topped up from the rest of the state. Visitors can share their result or sign up for emails, and signups go to the `alert_signups` table. The website can only add rows there and can't read them; view signups in Supabase's Table Editor.

---

## Setup (about an hour, all free tiers)

### 1. Database — Supabase
1. Create a project at [supabase.com](https://supabase.com) and save the database password.
2. Open **SQL Editor**, paste the contents of `db/schema.sql` and run it. It's safe to re-run whenever the schema changes, such as when the `alert_signups` table was added.
3. Collect three values:
   - **Project Settings → Database → Connection string → Session pooler** → this is `DATABASE_URL`. Use the pooler, not the direct connection: GitHub's servers can't reach the direct one.
   - **Project Settings → API** → Project URL (`SUPABASE_URL`) and the `anon` public key (`SUPABASE_ANON_KEY`).

### 2. API keys
- USAJOBS: request a key at [developer.usajobs.gov](https://developer.usajobs.gov/apirequest/). Use the same email for `USAJOBS_USER_AGENT_EMAIL`.
- Adzuna: register at [developer.adzuna.com](https://developer.adzuna.com/) for an app ID and key.

### 3. Job-alert inbox — Gmail
1. Create a new Gmail account just for this, e.g. `jobsmoat.alerts@gmail.com`.
2. Turn on **2-Step Verification**, then create an **App Password** (Google Account → Security). That's `ALERTS_IMAP_PASSWORD`.
3. Sign up for job alerts on each site with that address. Use durable-job keywords (`collector/jobsmoat_collector/data/search_terms.txt` has a list) and a broad location such as "United States", or set up alerts for your target cities.
4. Forward one real alert from each site to yourself and save it as `.eml` into `collector/tests/fixtures/`. The parsers were built from sample layouts, so check them against real emails (see *Checking email parsers* below).

### 4. GitHub secrets
In the repo, go to **Settings → Secrets and variables → Actions → New repository secret** and add:

`DATABASE_URL`, `USAJOBS_API_KEY`, `USAJOBS_USER_AGENT_EMAIL`, `ADZUNA_APP_ID`, `ADZUNA_APP_KEY`, `ALERTS_IMAP_USER`, `ALERTS_IMAP_PASSWORD`

Any source without its secrets is skipped, so you can add them one at a time. Then open **Actions → Collect jobs → Run workflow** to test a run. After that it runs every 6 hours on its own.

### 5. Website — Vercel
1. At [vercel.com](https://vercel.com), click **Add New → Project** and import this repo.
2. Set **Root Directory** to `web`.
3. Add environment variables `SUPABASE_URL` and `SUPABASE_ANON_KEY`, then deploy.
4. Without these variables, the site runs in preview mode with sample jobs.

### 6. Domain — GoDaddy → Vercel
1. In Vercel, go to **Project → Settings → Domains** and add `jobsmoat.com` and `www.jobsmoat.com`.
2. Vercel shows the DNS records to create, usually an **A** record for `@` and a **CNAME** for `www`.
3. In GoDaddy, go to **My Products → jobsmoat.com → DNS**. Remove the parking records for `@` and `www`, then add the records Vercel showed you.
4. DNS changes can take up to a few hours to take effect. Vercel sets up HTTPS automatically.

---

## Running locally

```bash
# collector
cd collector
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp ../.env.example .env              # fill in what you have
python -m jobsmoat_collector init-db
python -m jobsmoat_collector run --dry-run --out jobs.json   # fetch + score, no database writes
python -m jobsmoat_collector run                             # load into the database
pytest -q                                                    # tests (set TEST_DATABASE_URL to include DB tests)

# website
cd ../web
npm install
npm run dev                          # http://localhost:3000 (sample data unless SUPABASE_* are set)
```

Useful flags: `run --sources ats,email` runs a subset, and `-v` shows debug logs.

## Free web collector (employer boards and government feeds)

- **Government feeds:** `nycjobs` (NYC Open Data, every 6 hours) and `statejobs` (StateJobsNY vacancy table plus each new vacancy's page, daily).
- **Employer boards:** Greenhouse, Lever, Ashby and Workday. `discover-boards` finds boards in the Common Crawl index and stores them switched off; `check-boards` counts each board's New York jobs and switches it on when there are any. The **Discover employer boards** workflow runs both monthly; **Collect employer boards and state jobs** reads every switched-on board daily and checks up to 300 Workday boards a day (Workday rate-limits hard). A check stopped by a rate limit is retried the next day.
- **Manners:** the collector is `JobsMoatBot` (see `/bot`), follows robots.txt and Crawl-delay, waits at least 1.2 seconds between requests to any one site (3 seconds for Workday, whose sites count as one), never retries a board that answers 429, and skips a site that rate-limits or challenges it. SmartRecruiters is left out because its API's robots.txt blocks all bots but LinkedIn's.
- **Pay:** when a posting has no pay fields, the collector reads the pay range written in the description (New York's pay transparency law means most postings have one).
- **Database size:** the **Job stats** workflow prints the database size; move Supabase to Pro before it nears the free plan's 500 MB.

## Adding employers

Add rows to `collector/jobsmoat_collector/data/boards.csv`:

```
ats,token,company_name,enabled
greenhouse,acmehealth,Acme Health,true
```

The token is the slug from the careers URL: `boards.greenhouse.io/<token>`, `jobs.lever.co/<token>` or `jobs.ashbyhq.com/<token>`. The CSV is read on every run. `python -m jobsmoat_collector sync-boards` also copies the list into the `employer_boards` table. Favor employers with lots of durable roles: hospital systems, utilities, construction firms, HVAC/plumbing/electrical service companies, home health agencies and veterinary groups.

## Checking email parsers

```bash
cd collector
python - <<'EOF'
import email
from email.policy import default
from jobsmoat_collector.sources.email_alerts import parse_email_message
msg = email.message_from_bytes(open("tests/fixtures/YOUR_FILE.eml", "rb").read(), policy=default)
for j in parse_email_message(msg):
    print(j.title, "|", j.company, "|", j.location_text, "|", j.url)
EOF
```

If titles are right but company or location is wrong, adjust `_JUNK_LINES` or `looks_like_location()` in `email_alerts.py` and add a test like `test_indeed_alert`.

## How jobs stay fresh

- Each run updates `last_seen_at` on every job it sees again.
- A job missing from an employer's board on the next run is closed right away.
- Any job not seen for `JOB_TTL_DAYS` (default 21) is hidden.
- The same job from two sources is merged by title, company and location. The more reliable source wins: employer boards and USAJOBS first, then Adzuna, then alert emails.
- `ingestion_runs` logs every run with counts and errors.
