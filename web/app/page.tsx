import Link from "next/link";
import { Suspense } from "react";
import FilterBar from "@/components/FilterBar";
import JobCard from "@/components/JobCard";
import JobDetail from "@/components/JobDetail";
import SearchForm from "@/components/SearchForm";
import { getJob, minMoat, searchJobs, type SearchParams } from "@/lib/jobs";
import { withParams } from "@/lib/format";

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

export default async function SearchPage({ searchParams }: PageProps) {
  const raw = await searchParams;
  const params = toParams(raw);
  const result = await searchJobs(params);
  const selectedId = Number(Array.isArray(raw.job) ? raw.job[0] : raw.job);
  const explicit = Number.isInteger(selectedId) && selectedId > 0;
  const selected = explicit
    ? result.jobs.find((j) => j.id === selectedId) || (await getJob(selectedId))
    : result.jobs[0] || null;

  const base = params as Record<string, string | undefined>;
  const totalPages = Math.max(1, Math.ceil(result.total / result.pageSize));
  const moat = minMoat(params);

  return (
    <>
      <section className="search-hero">
        <div className="search-intro">
          <h1 className="search-headline">AI is changing work. We help you transform.</h1>
          <p className="search-tagline">
            Find jobs where AI makes you more valuable, not replaceable. Every job comes with a Moat Score.
          </p>
        </div>
        <div className="search-panel">
          <SearchForm params={params} />
          <Suspense fallback={null}>
            <FilterBar />
          </Suspense>
        </div>
      </section>

      {result.usingSample && (
        <p className="sample-notice">Preview mode: showing sample jobs. Connect the Supabase database to show live listings.</p>
      )}

      <div className="results-head">
        <p className="results-count">
          <strong>{result.total.toLocaleString("en-US")}</strong> {result.total === 1 ? "job" : "jobs"}
          {params.q ? ` for “${params.q}”` : ""}
          {params.l ? ` in ${params.l}` : ""}
          {moat > 0 ? ` · Moat Score ${moat}+` : ""}
        </p>
      </div>

      <div className={`results${explicit && selected ? " has-selection" : ""}`}>
        <div className="results-list">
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
            <JobDetail job={selected} backHref={explicit ? withParams(base, {}) : undefined} />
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
