import Link from "next/link";
import type { Job } from "@/lib/jobs";
import { BAND_LABEL, EMPLOYMENT_LABEL, formatSalary, locationLine, sourceLabel, timeAgo } from "@/lib/format";
import MoatBadge from "./MoatBadge";

type Props = { job: Job; backHref?: string };

export default function JobDetail({ job, backHref }: Props) {
  const salary = formatSalary(job);
  const fromEmail = job.source.startsWith("email:");
  const band = job.moat_band || "moderate";
  return (
    <article className="job-detail">
      {backHref && (
        <Link href={backHref} scroll={false} className="back-link">
          ← Back to results
        </Link>
      )}
      <p className="job-detail-company">{job.company || "Employer"}</p>
      <h2 className="job-detail-title">{job.title}</h2>
      <p className="job-detail-meta">
        {[locationLine(job), job.employment_type && EMPLOYMENT_LABEL[job.employment_type], timeAgo(job.posted_at)]
          .filter(Boolean)
          .join(" · ")}
      </p>
      {salary && <p className="job-detail-salary">{salary}</p>}

      <a className="apply-button" href={job.url} target="_blank" rel="nofollow noopener noreferrer">
        {fromEmail ? `View on ${sourceLabel(job.source)}` : `Apply on ${sourceLabel(job.source)}`}
        <span aria-hidden="true"> ↗</span>
      </a>

      <section className={`moat-panel moat-${band}`} aria-labelledby={`moat-${job.id}`}>
        <MoatBadge score={job.moat_score} band={job.moat_band} size="lg" />
        <div>
          <h3 id={`moat-${job.id}`} className="moat-panel-title">
            Moat Score: {BAND_LABEL[band]}
          </h3>
          <ul className="moat-reasons">
            {(job.moat_reasons || []).map((reason) => (
              <li key={reason}>{reason}</li>
            ))}
          </ul>
          <Link href="/moat-score" className="moat-panel-link">
            How the Moat Score works
          </Link>
        </div>
      </section>

      {job.description_snippet ? (
        <section className="job-detail-description">
          <h3>About the role</h3>
          <p>{job.description_snippet}</p>
          <p className="muted">
            Read the full posting on{" "}
            <a href={job.url} target="_blank" rel="nofollow noopener noreferrer">
              {sourceLabel(job.source)}
            </a>
            .
          </p>
        </section>
      ) : (
        <p className="muted job-detail-description">
          Full details, requirements and the application are on{" "}
          <a href={job.url} target="_blank" rel="nofollow noopener noreferrer">
            {sourceLabel(job.source)}
          </a>
          .
        </p>
      )}
    </article>
  );
}
