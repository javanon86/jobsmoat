import Link from "next/link";
import type { Job } from "@/lib/jobs";
import { EMPLOYMENT_LABEL, WORKPLACE_LABEL, formatSalary, isNew, locationLine, timeAgo } from "@/lib/format";
import MoatBadge from "./MoatBadge";

type Props = { job: Job; href: string; selected: boolean };

export default function JobCard({ job, href, selected }: Props) {
  const salary = formatSalary(job);
  const initial = (job.company || job.title).trim().charAt(0).toUpperCase();
  return (
    <Link href={href} scroll={false} className={`job-card${selected ? " is-selected" : ""}`} aria-current={selected ? "true" : undefined}>
      <div className="job-card-top">
        <span className="company-mark" aria-hidden="true">{initial}</span>
        <span className="job-card-company">{job.company || "Employer"}</span>
        {isNew(job.posted_at) && <span className="chip chip-new">New</span>}
      </div>
      <h3 className="job-card-title">{job.title}</h3>
      <p className="job-card-location">{locationLine(job)}</p>
      {salary && <p className="job-card-salary">{salary}</p>}
      <div className="job-card-chips">
        {job.employment_type && <span className="chip">{EMPLOYMENT_LABEL[job.employment_type] || job.employment_type}</span>}
        {job.workplace_type && job.workplace_type !== "onsite" && <span className="chip">{WORKPLACE_LABEL[job.workplace_type]}</span>}
      </div>
      <div className="job-card-bottom">
        <span className="job-card-age">{timeAgo(job.posted_at)}</span>
        <MoatBadge score={job.moat_score} band={job.moat_band} />
      </div>
    </Link>
  );
}
