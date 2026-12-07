import CandidateList, { type CandidateRow } from "@/components/employer/CandidateList";
import { APPLICATION_FIELDS, CANDIDATE_STATUS, requireEmployer } from "@/lib/employer";
import Link from "next/link";

type Props = { searchParams: Promise<Record<string, string | undefined>> };

export default async function CandidatesPage({ searchParams }: Props) {
  const sp = await searchParams;
  const { viewer, db } = await requireEmployer("/employers/candidates");
  let q = db
    .from("job_applications")
    .select(`${APPLICATION_FIELDS}, job:jobs!inner(title,posted_by)`)
    .eq("job.posted_by", viewer.id)
    .order("created_at", { ascending: false })
    .limit(500);
  if (sp.status && CANDIDATE_STATUS[sp.status]) q = q.eq("status", sp.status);
  const { data } = await q;
  const rows = ((data ?? []) as unknown as (CandidateRow & { job: { title: string } })[]).map((r) => ({ ...r, job_title: r.job?.title }));

  return (
    <div className="ws-page">
      <header className="ws-head">
        <h1>Candidates</h1>
      </header>
      <nav className="tab-row" aria-label="Hiring step">
        <Link href="/employers/candidates" className={!sp.status ? "is-active" : undefined}>
          All
        </Link>
        {Object.entries(CANDIDATE_STATUS).map(([k, label]) => (
          <Link key={k} href={`/employers/candidates?status=${k}`} className={sp.status === k ? "is-active" : undefined}>
            {label.replace(" by applicant", "")}
          </Link>
        ))}
      </nav>
      {sp.resume === "missing" && <p className="notice is-error">That resume couldn&apos;t be opened.</p>}
      {rows.length ? (
        <CandidateList rows={rows} showJob />
      ) : (
        <div className="empty-state">
          <h2>No candidates {sp.status ? "at this step" : "yet"}</h2>
          <p className="muted">People who apply to your jobs on JobsMoat show up here, newest first.</p>
        </div>
      )}
      <p className="muted small law-note">
        JobsMoat lists every applicant in the order they applied. We never score, rank or screen out candidates.
      </p>
    </div>
  );
}
