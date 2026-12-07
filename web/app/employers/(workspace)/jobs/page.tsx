import Link from "next/link";
import JobsTable, { EmptyJobs, type PostRow } from "@/components/employer/JobsTable";
import { POST_FIELDS, postState, requireEmployer, type Post } from "@/lib/employer";

type Props = { searchParams: Promise<Record<string, string | undefined>> };

const STATUS_FILTERS = [
  { value: "", label: "All" },
  { value: "open", label: "Open" },
  { value: "review", label: "In review" },
  { value: "closed", label: "Closed" },
  { value: "rejected", label: "Not approved" },
];

export default async function EmployerJobsPage({ searchParams }: Props) {
  const sp = await searchParams;
  const { viewer, company, db } = await requireEmployer("/employers/jobs");
  const [{ data: posts }, { data: apps }] = await Promise.all([
    db.from("jobs").select(POST_FIELDS).eq("posted_by", viewer.id).order("first_seen_at", { ascending: false }).limit(500),
    db.from("job_applications").select("job_id,status, job:jobs!inner(posted_by)").eq("job.posted_by", viewer.id).limit(5000),
  ]);
  const counts = new Map<number, { total: number; fresh: number }>();
  for (const a of (apps ?? []) as { job_id: number; status: string }[]) {
    const c = counts.get(a.job_id) ?? { total: 0, fresh: 0 };
    c.total += 1;
    if (a.status === "new") c.fresh += 1;
    counts.set(a.job_id, c);
  }
  const all: PostRow[] = ((posts ?? []) as unknown as Post[]).map((p) => ({ ...p, ...(counts.get(p.id) ?? { total: 0, fresh: 0 }) }));

  const status = sp.status || "";
  const q = (sp.q || "").trim().toLowerCase();
  const where = (sp.where || "").trim().toLowerCase();
  const plan = sp.plan || "";
  const shown = all.filter(
    (p) =>
      (!status || postState(p).key === status) &&
      (!q || p.title.toLowerCase().includes(q)) &&
      (!where || `${p.city} ${p.region}`.toLowerCase().includes(where)) &&
      (!plan || p.sponsor_plan === plan),
  );
  const inReview = all.filter((p) => p.review_status === "pending").length;

  return (
    <div className="ws-page">
      <header className="ws-head">
        <div>
          <p className="eyebrow">{company.name}</p>
          <h1>Jobs</h1>
        </div>
        <Link href="/employers/jobs/new" className="button button-primary">
          Post a job
        </Link>
      </header>

      {sp.posted && (
        <p className="notice is-ok" role="status">
          Your job is posted and in review. We check every post (usually within one business day), then it goes live across New York.
        </p>
      )}
      {sp.saved && (
        <p className="notice is-ok" role="status">
          Changes saved.
        </p>
      )}
      {inReview > 0 && !sp.posted && (
        <p className="notice">
          {inReview} {inReview === 1 ? "job is" : "jobs are"} in review. We check every post before it goes live, usually within one business day.
        </p>
      )}

      {all.length === 0 ? (
        <EmptyJobs />
      ) : (
        <>
          <form className="ws-filters" role="search">
            <label className="filter">
              <span className="sr-only">Status</span>
              <select name="status" defaultValue={status}>
                {STATUS_FILTERS.map((f) => (
                  <option key={f.value} value={f.value}>
                    {f.value ? f.label : "Status: All"}
                  </option>
                ))}
              </select>
            </label>
            <input name="q" defaultValue={sp.q} placeholder="Job title" aria-label="Job title" className="ws-input" />
            <input name="where" defaultValue={sp.where} placeholder="Location" aria-label="Location" className="ws-input" />
            <label className="filter">
              <span className="sr-only">Plan</span>
              <select name="plan" defaultValue={plan}>
                <option value="">Plan: All</option>
                <option value="free">Free</option>
                <option value="standard">Sponsored</option>
                <option value="premium">Featured</option>
              </select>
            </label>
            <button type="submit" className="button button-secondary button-sm">
              Filter
            </button>
            {(status || q || where || plan) && (
              <Link href="/employers/jobs" className="reset-link">
                Clear
              </Link>
            )}
          </form>
          <p className="results-count">
            {shown.length} of {all.length} jobs
          </p>
          {shown.length ? <JobsTable posts={shown} /> : <p className="empty-state">No jobs match these filters.</p>}
        </>
      )}
    </div>
  );
}
