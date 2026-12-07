import Link from "next/link";
import type { Job } from "@/lib/jobs";
import { BAND_LABEL, EMPLOYMENT_LABEL, WORKPLACE_LABEL, formatSalary, locationLine, sourceLabel, timeAgo } from "@/lib/format";
import MoatBadge from "./MoatBadge";
import ShareButton from "./ShareButton";
import { trainingKeyword } from "@/lib/training";
import { hideJob, toggleSavedJob } from "@/app/account/actions";

type Props = { job: Job; backHref?: string; signedIn?: boolean; saved?: boolean; returnPath?: string };

function Icon({ d }: { d: string }) {
  return (
    <svg className="detail-icon" viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
      <path d={d} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

const ICONS = {
  pay: "M2.5 5.5h15v9h-15zM10 8a2 2 0 1 0 0 4 2 2 0 0 0 0-4zM5 8v4M15 8v4",
  type: "M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM10 6v4l3 2",
  place: "M10 18s6-5.3 6-10A6 6 0 0 0 4 8c0 4.7 6 10 6 10zM10 6.5a1.5 1.5 0 1 0 0 3 1.5 1.5 0 0 0 0-3z",
};

export default function JobDetail({ job, backHref, signedIn = false, saved = false, returnPath }: Props) {
  const salary = formatSalary(job);
  const fromEmail = job.source.startsWith("email:");
  const band = job.moat_band || "moderate";
  const type = job.employment_type ? EMPLOYMENT_LABEL[job.employment_type] || job.employment_type : null;
  const workplace = job.workplace_type ? WORKPLACE_LABEL[job.workplace_type] : null;
  // Apply and "read the full posting" go through /apply: sign-in first, then it's tracked
  const direct = job.source === "jobsmoat"; // posted on JobsMoat: apply here
  const applyHref = direct ? `/jobs/${job.id}/apply` : `/apply/${job.id}`;
  const external = signedIn && !direct ? { target: "_blank", rel: "noopener" } : {};

  return (
    <article className="job-detail">
      <header className="job-detail-head">
        {backHref && (
          <Link href={backHref} scroll={false} className="back-link">
            ← Back to results
          </Link>
        )}
        <h2 className="job-detail-title">{job.title}</h2>
        <p className="job-detail-company">{job.company || "Employer"}</p>
        <p className="job-detail-location">{locationLine(job)}</p>
        <p className="job-detail-meta">{[salary, type].filter(Boolean).join(" · ")}</p>
        <div className="job-detail-actions">
          <a className="button button-primary apply-button" href={applyHref} {...external}>
            {direct ? "Apply now" : fromEmail ? `View on ${sourceLabel(job.source)}` : `Apply on ${sourceLabel(job.source)}`}
            {!direct && <span aria-hidden="true"> ↗</span>}
          </a>
          <form action={toggleSavedJob}>
            <input type="hidden" name="job_id" value={job.id} />
            <input type="hidden" name="saved" value={saved ? "1" : "0"} />
            <input type="hidden" name="back" value={returnPath || `/jobs/${job.id}`} />
            <button type="submit" className={`button save-button${saved ? " is-saved" : ""}`} aria-pressed={saved}>
              {saved ? "★ Saved" : "☆ Save"}
            </button>
          </form>
          <ShareButton path={`/jobs/${job.id}`} title={job.title} />
          {signedIn && (
            <form action={hideJob}>
              <input type="hidden" name="job_id" value={job.id} />
              <input type="hidden" name="back" value={returnPath || "/"} />
              <button type="submit" className="icon-button" aria-label="Not interested" title="Not interested">
                <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
                  <path d="M10 3a7 7 0 1 0 0 14 7 7 0 0 0 0-14zM5 5l10 10" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
                </svg>
              </button>
            </form>
          )}
        </div>
        {direct && <p className="direct-note">Posted on JobsMoat · apply in about a minute</p>}
        {!signedIn && <p className="apply-note">Free account required to apply. Track every job you apply to.</p>}
      </header>

      <div className="job-detail-body">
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
            {job.occupation_title && (
              <p className="moat-panel-basis">Based on the occupation: {job.occupation_title}</p>
            )}
            <Link href="/moat-score" className="moat-panel-link">
              How the Moat Score works
            </Link>
          </div>
        </section>

        <section className="job-facts">
          <h3>Job details</h3>
          {salary && (
            <div className="fact">
              <Icon d={ICONS.pay} />
              <div>
                <strong>Pay</strong>
                <span>{salary}</span>
              </div>
            </div>
          )}
          {(type || workplace) && (
            <div className="fact">
              <Icon d={ICONS.type} />
              <div>
                <strong>Job type</strong>
                <span>{[type, workplace].filter(Boolean).join(" · ")}</span>
              </div>
            </div>
          )}
          <div className="fact">
            <Icon d={ICONS.place} />
            <div>
              <strong>Location</strong>
              <span>{locationLine(job) || "See posting"}</span>
            </div>
          </div>
          {job.posted_at && <p className="muted fact-note">Posted {timeAgo(job.posted_at)?.toLowerCase()}</p>}
        </section>

        <Link
          className="train-link"
          href={`/training?${new URLSearchParams({ q: trainingKeyword(job.title), ...(job.city && job.state ? { l: `${job.city}, ${job.state}` } : {}) })}`}
        >
          <span>
            <strong>Need training for this job?</strong>
            <span className="muted"> Find local programs and apprenticeships.</span>
          </span>
          <span aria-hidden="true">→</span>
        </Link>

        {direct && job.description ? (
          <section className="job-detail-description">
            <h3>Full job description</h3>
            {job.description.split(/\n{2,}/).map((para, i) => (
              <p key={i} className="pre-line">
                {para}
              </p>
            ))}
          </section>
        ) : job.description_snippet ? (
          <section className="job-detail-description">
            <h3>About the role</h3>
            <p>{job.description_snippet}</p>
            <p className="muted">
              Read the full posting on{" "}
              <a href={applyHref} {...external}>
                {sourceLabel(job.source)}
              </a>
              .
            </p>
          </section>
        ) : (
          <p className="muted job-detail-description">
            Full details, requirements and the application are on{" "}
            <a href={applyHref} {...external}>
              {sourceLabel(job.source)}
            </a>
            .
          </p>
        )}
      </div>
    </article>
  );
}
