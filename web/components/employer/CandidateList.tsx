import Link from "next/link";
import type { Application } from "@/lib/employer";
import CandidateStatusSelect from "./StatusSelect";

export type CandidateRow = Application & { job_title?: string };

const dayFmt = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "America/New_York" });

/** Applicants, newest first. JobsMoat never scores, ranks or filters people (NYC Local Law 144). */
export default function CandidateList({ rows, showJob = false }: { rows: CandidateRow[]; showJob?: boolean }) {
  return (
    <ul className="cand-list">
      {rows.map((c) => (
        <li key={c.id} className={`cand-row${c.status === "new" ? " is-new" : ""}`}>
          <span className="inbox-avatar" aria-hidden="true">
            {c.full_name.slice(0, 1).toUpperCase()}
          </span>
          <div className="cand-main">
            <p className="cand-name">
              <strong>{c.full_name}</strong>
              {c.status === "new" && <span className="chip chip-new">New</span>}
            </p>
            <p className="muted small">
              {showJob && c.job_title ? `${c.job_title} · ` : ""}Applied {dayFmt.format(new Date(c.created_at))} ·{" "}
              <a href={`mailto:${c.email}`} className="text-link">
                {c.email}
              </a>
              {c.phone ? ` · ${c.phone}` : ""}
            </p>
            {c.note && <p className="cand-note">“{c.note.length > 220 ? `${c.note.slice(0, 220)}…` : c.note}”</p>}
          </div>
          <div className="cand-actions">
            {c.resume_name ? (
              <a href={`/employers/candidates/${c.id}/resume`} target="_blank" rel="noopener" className="button button-secondary button-sm">
                Resume
              </a>
            ) : (
              <span className="muted small">No resume</span>
            )}
            <Link href={`/employers/messages/${c.id}`} className="button button-secondary button-sm">
              Message
            </Link>
            <CandidateStatusSelect id={c.id} status={c.status} />
          </div>
        </li>
      ))}
    </ul>
  );
}
