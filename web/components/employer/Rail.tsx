"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

const ICONS: Record<string, string> = {
  post: "M12 5v14M5 12h14",
  jobs: "M4 8h16v11H4zM9 8V5h6v3M4 13h16",
  candidates: "M9 11a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM3 19c.6-3 3-4.5 6-4.5s5.4 1.5 6 4.5M16 11a2.5 2.5 0 1 0 0-5M17.5 14.5c1.8.4 3 1.8 3.5 4.5",
  messages: "M4 5h16v11h-9l-5 4v-4H4z",
  insights: "M4 20V10M10 20V4M16 20v-7M22 20H2",
  company: "M4 20V6l8-3 8 3v14M9 20v-5h6v5M8 9h1M15 9h1M8 12h1M15 12h1",
};

const ITEMS = [
  { href: "/employers/jobs/new", label: "Post a job", icon: "post", match: (p: string) => p === "/employers/jobs/new" },
  { href: "/employers/jobs", label: "Jobs", icon: "jobs", match: (p: string) => p.startsWith("/employers/jobs") && p !== "/employers/jobs/new" },
  { href: "/employers/candidates", label: "Candidates", icon: "candidates", match: (p: string) => p.startsWith("/employers/candidates") },
  { href: "/employers/messages", label: "Messages", icon: "messages", match: (p: string) => p.startsWith("/employers/messages") },
  { href: "/employers/insights", label: "Insights", icon: "insights", match: (p: string) => p.startsWith("/employers/insights") },
  { href: "/employers/company", label: "Company", icon: "company", match: (p: string) => p.startsWith("/employers/company") },
];

/** Left icon rail in the employer workspace (a bottom tab bar on phones). */
export default function Rail({ newCandidates }: { newCandidates: number }) {
  const pathname = usePathname();
  return (
    <nav className="rail" aria-label="Employer">
      {ITEMS.map((item) => {
        const active = item.match(pathname);
        return (
          <Link key={item.href} href={item.href} className={`rail-item${active ? " is-active" : ""}${item.icon === "post" ? " is-post" : ""}`} aria-current={active ? "page" : undefined}>
            <span className="rail-icon" aria-hidden="true">
              <svg viewBox="0 0 24 24" width="22" height="22">
                <path d={ICONS[item.icon]} fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
              {item.icon === "candidates" && newCandidates > 0 && <span className="rail-dot">{newCandidates > 99 ? "99+" : newCandidates}</span>}
            </span>
            <span className="rail-label">{item.label}</span>
          </Link>
        );
      })}
    </nav>
  );
}
