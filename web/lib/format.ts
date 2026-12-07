import type { Job } from "./jobs";

const PERIOD_LABEL: Record<string, string> = { hour: "hour", day: "day", week: "week", month: "month", year: "year" };

function money(n: number, period: string | null): string {
  if (period === "year" && n >= 1000) {
    return `$${Math.round(n).toLocaleString("en-US")}`;
  }
  return `$${n.toLocaleString("en-US", { maximumFractionDigits: n % 1 === 0 ? 0 : 2 })}`;
}

export function formatSalary(job: Pick<Job, "salary_min" | "salary_max" | "salary_period">): string | null {
  const { salary_min: lo, salary_max: hi, salary_period: period } = job;
  if (!lo && !hi) return null;
  const unit = period ? ` / ${PERIOD_LABEL[period] || period}` : "";
  if (lo && hi && lo !== hi) return `${money(lo, period)}–${money(hi, period)}${unit}`;
  return `${money((lo || hi)!, period)}${unit}`;
}

export function timeAgo(iso: string | null, now = Date.now()): string | null {
  if (!iso) return null;
  const diff = Math.max(0, now - Date.parse(iso));
  const hours = Math.floor(diff / 3_600_000);
  if (hours < 1) return "Just posted";
  if (hours < 24) return `${hours} hour${hours === 1 ? "" : "s"} ago`;
  const days = Math.floor(hours / 24);
  if (days < 30) return `${days} day${days === 1 ? "" : "s"} ago`;
  return "30+ days ago";
}

export function isNew(iso: string | null, now = Date.now()): boolean {
  return !!iso && now - Date.parse(iso) < 2 * 86_400_000;
}

export const EMPLOYMENT_LABEL: Record<string, string> = {
  full_time: "Full time",
  part_time: "Part time",
  contract: "Contract",
  temporary: "Temporary",
  internship: "Internship",
};

export const WORKPLACE_LABEL: Record<string, string> = { onsite: "On-site", remote: "Remote", hybrid: "Hybrid" };

export const BAND_LABEL: Record<string, string> = {
  strong: "Strong moat",
  moderate: "Moderate moat",
  exposed: "High AI impact",
};

export function sourceLabel(source: string): string {
  if (source.startsWith("email:")) {
    const site = source.slice(6);
    return ({ indeed: "Indeed", linkedin: "LinkedIn", glassdoor: "Glassdoor", ziprecruiter: "ZipRecruiter",
      monster: "Monster", simplyhired: "SimplyHired" } as Record<string, string>)[site] || site;
  }
  return ({ jobsmoat: "JobsMoat", usajobs: "USAJOBS", adzuna: "Adzuna", greenhouse: "the employer's site", lever: "the employer's site",
    ashby: "the employer's site" } as Record<string, string>)[source] || "the original site";
}

export function locationLine(job: Job): string {
  const where = job.city && job.state ? `${job.city}, ${job.state}` : job.location_text || job.state || "";
  if (job.workplace_type === "remote") return where && !/remote/i.test(where) ? `Remote · ${where}` : "Remote";
  if (job.workplace_type === "hybrid") return where ? `${where} · Hybrid` : "Hybrid";
  return where;
}

/** Keep the current search when linking to a different job. */
export function withParams(base: Record<string, string | undefined>, changes: Record<string, string | undefined>): string {
  const params = new URLSearchParams();
  for (const [k, v] of Object.entries({ ...base, ...changes })) {
    if (v !== undefined && v !== "") params.set(k, v);
  }
  const s = params.toString();
  return s ? `/?${s}` : "/";
}
