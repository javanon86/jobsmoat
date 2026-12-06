import Link from "next/link";
import type { Job } from "@/lib/jobs";
import { EMPLOYMENT_LABEL, WORKPLACE_LABEL, formatSalary, isNew, locationLine, timeAgo } from "@/lib/format";
import MoatBadge from "./MoatBadge";

type Props = { job: Job; href: string; selected: boolean; delta?: number };

export default function JobCard({ job, href, selected, delta }: Props) {
  const salary = formatSalary(job);
  return (
    <Link href={href} scroll={false} className={`job-card${selected ? " is-selected" : ""}`} aria-current={selected ? "true" : undefined}>
      <div className="job-card-top">
        <MoatBadge score={job.moat_score} band={job.moat_band} />
        {delta !== undefined && delta > 0 && <span className="chip chip-delta">+{delta} vs your job</span>}
        {isNew(job.posted_at) && <span className="chip chip-new">New</span>}
      </div>
      <h3 className="job-card-title">{job.title}</h3>
      <p className="job-card-company">{job.company || "Employer"}</p>
      <p className="job-card-location">{locationLine(job)}</p>
      <div className="job-card-chips">
        {salary && <span className="chip chip-strong">{salary}</span>}
        {job.employment_type && (
          <span className="chip chip-check">
            <svg viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
              <path d="M3 8.5l3 3 7-7" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
            </svg>
            {EMPLOYMENT_LABEL[job.employment_type] || job.employment_type}
          </span>
        )}
        {job.workplace_type && job.workplace_type !== "onsite" && <span className="chip">{WORKPLACE_LABEL[job.workplace_type]}</span>}
      </div>
      <p className="job-card-age">{timeAgo(job.posted_at)}</p>
    </Link>
  );
}
