import Link from "next/link";
import MoatBadge from "@/components/MoatBadge";
import { setPostOpen } from "@/app/employers/actions";
import { PLAN_LABEL, postState, type Post } from "@/lib/employer";
import { formatSalary } from "@/lib/format";

export type PostRow = Post & { total: number; fresh: number };

const dayFmt = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric" });

/** The employer's job list. Presentational, so it can be previewed without a database. */
export default function JobsTable({ posts }: { posts: PostRow[] }) {
  return (
    <ul className="post-list">
      {posts.map((p) => {
        const state = postState(p);
        return (
          <li key={p.id} className="post-row">
            <div className="post-main">
              <Link href={`/employers/jobs/${p.id}`} className="post-title">
                {p.title}
              </Link>
              <p className="muted">
                {[p.city ? `${p.city}, NY` : p.location_text, formatSalary(p), `Posted ${dayFmt.format(new Date(p.first_seen_at))}`]
                  .filter(Boolean)
                  .join(" · ")}
              </p>
              <div className="post-tags">
                <span className={`status-pill is-${state.key}`}>{state.label}</span>
                {p.moat_score !== null ? <MoatBadge score={p.moat_score} band={p.moat_band} /> : <span className="chip">Moat Score pending</span>}
                <span className="chip">{PLAN_LABEL[p.sponsor_plan]}{p.sponsor_status === "requested" ? " (requested)" : ""}</span>
              </div>
            </div>
            <Link href={`/employers/jobs/${p.id}`} className="post-count">
              <strong>{p.total}</strong>
              <span>candidate{p.total === 1 ? "" : "s"}</span>
              {p.fresh > 0 && <span className="post-new">{p.fresh} new</span>}
            </Link>
            <div className="post-actions">
              <Link href={`/employers/jobs/${p.id}/edit`} className="button button-secondary button-sm">
                Edit
              </Link>
              {p.review_status === "approved" && (
                <form action={setPostOpen}>
                  <input type="hidden" name="id" value={p.id} />
                  <input type="hidden" name="open" value={p.is_active ? "0" : "1"} />
                  <button type="submit" className="button button-secondary button-sm">
                    {p.is_active ? "Close" : "Reopen"}
                  </button>
                </form>
              )}
            </div>
          </li>
        );
      })}
    </ul>
  );
}

export function EmptyJobs() {
  return (
    <div className="empty-jobs">
      <svg viewBox="0 0 220 140" width="220" height="140" aria-hidden="true">
        <rect x="30" y="30" width="160" height="96" rx="12" fill="#e3f4f2" />
        <rect x="48" y="50" width="78" height="10" rx="5" fill="#0e8c84" />
        <rect x="48" y="70" width="120" height="8" rx="4" fill="#bfe3de" />
        <rect x="48" y="86" width="96" height="8" rx="4" fill="#bfe3de" />
        <circle cx="168" cy="40" r="20" fill="#0b2239" />
        <path d="M168 31v18M159 40h18" stroke="#fff" strokeWidth="3.4" strokeLinecap="round" />
        <path d="M20 128c8 0 8-5 16-5s8 5 16 5 8-5 16-5 8 5 16 5 8-5 16-5 8 5 16 5 8-5 16-5 8 5 16 5 8-5 16-5 8 5 16 5" fill="none" stroke="#0e8c84" strokeWidth="3" strokeLinecap="round" />
      </svg>
      <h2>Post your first job</h2>
      <p className="muted">It&apos;s free. Every post shows its Moat Score and reaches job seekers across New York, including people sent by local workforce boards.</p>
      <Link href="/employers/jobs/new" className="button button-primary">
        Post a job
      </Link>
    </div>
  );
}
