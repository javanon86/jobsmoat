import Link from "next/link";
import { notFound } from "next/navigation";
import CandidateList, { type CandidateRow } from "@/components/employer/CandidateList";
import MoatBadge from "@/components/MoatBadge";
import { setPostOpen } from "@/app/employers/actions";
import { APPLICATION_FIELDS, PLAN_LABEL, POST_FIELDS, postState, requireEmployer, type Post } from "@/lib/employer";
import { formatSalary } from "@/lib/format";

export default async function PostPage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  const { viewer, db } = await requireEmployer(`/employers/jobs/${id}`);
  const [{ data }, { data: apps }] = await Promise.all([
    db.from("jobs").select(POST_FIELDS).eq("id", id).eq("posted_by", viewer.id).maybeSingle(),
    db.from("job_applications").select(APPLICATION_FIELDS).eq("job_id", id).order("created_at", { ascending: false }).limit(500),
  ]);
  const post = data as unknown as Post | null;
  if (!post) notFound();
  const state = postState(post);
  const rows = (apps ?? []) as unknown as CandidateRow[];

  return (
    <div className="ws-page">
      <Link href="/employers/jobs" className="text-link small">
        ← All jobs
      </Link>
      <header className="ws-head">
        <div>
          <h1>{post.title}</h1>
          <p className="muted">{[post.city ? `${post.city}, NY` : null, formatSalary(post)].filter(Boolean).join(" · ")}</p>
          <div className="post-tags">
            <span className={`status-pill is-${state.key}`}>{state.label}</span>
            {post.moat_score !== null ? <MoatBadge score={post.moat_score} band={post.moat_band} /> : <span className="chip">Moat Score pending</span>}
            <span className="chip">{PLAN_LABEL[post.sponsor_plan]}</span>
          </div>
        </div>
        <div className="button-row">
          {post.is_active && (
            <Link href={`/jobs/${post.id}`} className="button button-secondary button-sm">
              View live post
            </Link>
          )}
          <Link href={`/employers/jobs/${post.id}/edit`} className="button button-secondary button-sm">
            Edit
          </Link>
          {post.review_status === "approved" && (
            <form action={setPostOpen}>
              <input type="hidden" name="id" value={post.id} />
              <input type="hidden" name="open" value={post.is_active ? "0" : "1"} />
              <button type="submit" className="button button-secondary button-sm">
                {post.is_active ? "Close job" : "Reopen job"}
              </button>
            </form>
          )}
        </div>
      </header>
      {post.review_status === "rejected" && (
        <p className="notice is-error">
          This post wasn&apos;t approved. Common reasons: missing pay range, a job outside New York, or a description that doesn&apos;t describe a real
          opening. Edit it and save to send it back for review, or reply to our email.
        </p>
      )}

      <h2 className="ws-subhead">
        Candidates <span className="count">{rows.length}</span>
      </h2>
      {rows.length ? (
        <CandidateList rows={rows} />
      ) : (
        <div className="empty-state">
          <p className="muted">
            {post.is_active ? "No applications yet. New candidates show up here and in Candidates." : "Candidates show up here once the job is live."}
          </p>
        </div>
      )}
    </div>
  );
}
