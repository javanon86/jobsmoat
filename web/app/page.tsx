import Link from "next/link";
import { Suspense } from "react";
import FilterBar from "@/components/FilterBar";
import CheckJobForm from "@/components/CheckJobForm";
import { getMyProfile, getViewer, isJobSaved } from "@/lib/auth";
import JobCard from "@/components/JobCard";
import JobDetail from "@/components/JobDetail";
import SearchForm from "@/components/SearchForm";
import ForYouPrefs from "@/components/ForYouPrefs";
import Track from "@/components/Track";
import { getJob, minMoat, searchJobs, type SearchOptions, type SearchParams } from "@/lib/jobs";
import { regionFor } from "@/lib/regions";
import { supabaseForUser } from "@/lib/supabase/server";
import { withParams } from "@/lib/format";
import { visitorLocation } from "@/lib/location";
import { headers } from "next/headers";
import ComingSoon from "@/components/ComingSoon";
import { COMING_SOON_HEADER } from "@/lib/launch";

type PageProps = { searchParams: Promise<Record<string, string | string[] | undefined>> };

const KEYS = ["q", "l", "workplace", "posted", "type", "moat", "sort", "page"] as const;

function toParams(raw: Record<string, string | string[] | undefined>): SearchParams {
  const out: Record<string, string> = {};
  for (const k of KEYS) {
    const v = raw[k];
    const s = Array.isArray(v) ? v[0] : v;
    if (s) out[k] = s.slice(0, 120);
  }
  return out as SearchParams;
}

type ForYou = {
  first: string | null;
  pay: number | null;
  period: "hour" | "year" | null;
  commute: string | null;
  hasResume: boolean;
  hidden: number[];
};

/** A signed-in person's name, pay and commute preferences and the jobs they marked Not interested. */
async function forYou(userId: string): Promise<ForYou | null> {
  const db = await supabaseForUser();
  if (!db) return null;
  const [{ data: p, error }, { data: hidden }] = await Promise.all([
    db.from("profiles").select("full_name,desired_pay,desired_pay_period,commute_from,resume_name").eq("id", userId).maybeSingle(),
    db.from("hidden_jobs").select("job_id").eq("user_id", userId).order("created_at", { ascending: false }).limit(500),
  ]);
  if (error) return null; // preferences columns not set up yet
  return {
    first: p?.full_name?.split(" ")[0] ?? null,
    pay: p?.desired_pay ? Number(p.desired_pay) : null,
    period: p?.desired_pay_period ?? null,
    commute: p?.commute_from ?? null,
    hasResume: Boolean(p?.resume_name),
    hidden: (hidden ?? []).map((h) => h.job_id as number),
  };
}

export default async function SearchPage({ searchParams }: PageProps) {
  if ((await headers()).get(COMING_SOON_HEADER)) return <ComingSoon />;
  const raw = await searchParams;
  const params = toParams(raw);
  const viewer = await getViewer();
  const isLanding = Object.keys(params).length === 0;
  const you = viewer ? await forYou(viewer.id) : null;

  // Signed in: hide Not interested jobs everywhere; on the home page also match pay and commute
  const opts: SearchOptions = { exclude: you?.hidden };
  const listParams: SearchParams = { ...params };
  if (isLanding && you) {
    if (you.pay && you.period) opts.minPay = { amount: you.pay, period: you.period };
    if (you.commute) listParams.l = regionFor(you.commute) || you.commute;
  }
  let result = await searchJobs(listParams, opts);
  let widened = false;
  if (isLanding && listParams.l && result.total < 5) {
    // nothing nearby yet: show the rest of New York
    result = await searchJobs({ ...params, l: "New York State" }, opts);
    widened = true;
  }
  const selectedId = Number(Array.isArray(raw.job) ? raw.job[0] : raw.job);
  const explicit = Number.isInteger(selectedId) && selectedId > 0;
  const selected = explicit
    ? result.jobs.find((j) => j.id === selectedId) || (await getJob(selectedId))
    : result.jobs[0] || null;

  const base = params as Record<string, string | undefined>;
  const totalPages = Math.max(1, Math.ceil(result.total / result.pageSize));
  const moat = minMoat(params);
  const me = isLanding ? await getMyProfile(viewer) : null;
  const here = isLanding ? me?.location || (await visitorLocation()) : "";
  const saved = selected ? await isJobSaved(viewer, selected.id) : false;

  const countLine = (
    <>
      <strong>{result.total.toLocaleString("en-US")}</strong> {result.total === 1 ? "job" : "jobs"}
      {params.q ? ` for “${params.q}”` : ""}
      {params.l ? ` in ${params.l}` : ""}
      {moat > 0 ? ` · Moat Score ${moat}+` : ""}
    </>
  );

  return (
    <>
      <div className="hero-shape" aria-hidden="true" />

      <section className="search-hero">
        <div className="search-panel">
          <SearchForm params={params} />
        </div>
      </section>

      {result.usingSample && (
        <p className="sample-notice">Preview mode: showing sample jobs. Connect the Supabase database to show live listings.</p>
      )}

      {!isLanding && <Track type="search" query={params.q ?? null} place={params.l ?? params.region ?? null} result_count={result.total} />}
      {explicit && selected && <Track type="job_view" job_id={selected.id} moat_score={selected.moat_score} />}
      <div className={`results${explicit && selected ? " has-selection" : ""}`}>
        <div className="results-list">
          {isLanding && you ? (
            <section className="welcome for-you">
              <h1 className="welcome-title">Hello{you.first ? `, ${you.first}` : ""}</h1>
              <p className="welcome-tagline">Jobs for you across New York, strongest Moat Score first.</p>
              <ForYouPrefs pay={you.pay} period={you.period} commute={you.commute} />
              {!you.hasResume && (
                <Link href="/profile#resume" className="nudge-card">
                  <span className="nudge-icon" aria-hidden="true">
                    <svg viewBox="0 0 24 24" width="26" height="26">
                      <path d="M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h6" fill="none" stroke="currentColor" strokeWidth="1.7" strokeLinejoin="round" />
                    </svg>
                  </span>
                  <span>
                    <strong>Make applying faster</strong>
                    <span className="muted"> Add your resume once and use it for every job posted on JobsMoat.</span>
                  </span>
                  <span aria-hidden="true">→</span>
                </Link>
              )}
              <h2 className="list-title">Jobs for you</h2>
              <p className="results-count">
                {[
                  you.commute ? (widened ? `Few jobs near ${you.commute} yet, so here's all of New York` : `Near ${you.commute}`) : null,
                  you.pay ? "matching your pay" : null,
                  you.hidden.length ? `${you.hidden.length} hidden` : null,
                ]
                  .filter(Boolean)
                  .join(" · ") || "Add your pay and commute to tailor this list."}
              </p>
            </section>
          ) : isLanding ? (
            <section className="welcome">
              <h1 className="welcome-title">AI is changing work. We help you transform.</h1>
              <p className="welcome-tagline">
                Find New York jobs where AI makes you more valuable, not replaceable. Every job comes with a Moat Score.
              </p>
              <div className="quick-chips">
                <Link className="quick-chip" href={withParams({}, { moat: "75" })}>
                  <span aria-hidden="true">★</span> Strong moat only
                </Link>
                <Link className="quick-chip" href={withParams({}, { sort: "new" })}>
                  <span aria-hidden="true">↓</span> Newest jobs
                </Link>
              </div>

              <Link className="button button-primary moves-cta" href="/my-moves">
                What&apos;s your job today? <span aria-hidden="true">→</span>
              </Link>

              <div className="promo-card">
                <div className="promo-head">
                  <h2>What&apos;s your job today?</h2>
                  <p>See its Moat Score and the strongest moves near you. No sign-up needed.</p>
                </div>
                <div className="promo-body">
                  <CheckJobForm job={me?.current_job || ""} location={here} />
                </div>
              </div>

              <h2 className="list-title">{raw.sort === "new" ? "Latest jobs" : "Jobs by Moat Score"}</h2>
            </section>
          ) : (
            <h1 className="results-title">{countLine}</h1>
          )}

          <Suspense fallback={null}>
            <FilterBar />
          </Suspense>
          {isLanding && !you && <p className="results-count">{countLine}</p>}

          {result.jobs.length === 0 ? (
            <div className="empty-state">
              <h2>No jobs match yet</h2>
              <p>Try a broader title or location{moat > 0 ? ", or include all Moat Scores" : ""}.</p>
              {moat > 0 && (
                <Link className="text-link" href={withParams(base, { moat: "0", page: undefined })}>
                  Show all Moat Scores
                </Link>
              )}
            </div>
          ) : (
            result.jobs.map((job) => (
              <JobCard
                key={job.id}
                job={job}
                href={withParams(base, { job: String(job.id) })}
                selected={selected?.id === job.id}
              />
            ))
          )}

          {totalPages > 1 && (
            <nav className="pagination" aria-label="Pages">
              {result.page > 1 ? (
                <Link href={withParams(base, { page: String(result.page - 1) })}>← Previous</Link>
              ) : (
                <span />
              )}
              <span>
                Page {result.page} of {totalPages}
              </span>
              {result.page < totalPages ? (
                <Link href={withParams(base, { page: String(result.page + 1) })}>Next →</Link>
              ) : (
                <span />
              )}
            </nav>
          )}
        </div>

        <aside className="results-detail" aria-label="Job details">
          {selected ? (
            <JobDetail
              job={selected}
              backHref={explicit ? withParams(base, {}) : undefined}
              signedIn={Boolean(viewer)}
              saved={saved}
              returnPath={withParams(base, { job: String(selected.id) })}
            />
          ) : (
            <div className="detail-placeholder">
              <h2>Work that grows with AI</h2>
              <p>Search above to find roles built on human skill, judgment and trust.</p>
            </div>
          )}
        </aside>
      </div>
    </>
  );
}
