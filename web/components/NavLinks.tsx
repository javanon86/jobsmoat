"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";

export const SEEKER_LINKS = [
  { href: "/", label: "Find jobs" },
  { href: "/my-moves", label: "Check your job" },
  { href: "/training", label: "Find training" },
  { href: "/moat-score", label: "How the Moat Score works" },
];

export const EMPLOYER_LINKS = [
  { href: "/employers/jobs", label: "Dashboard" },
  { href: "/employers/jobs/new", label: "Post a job" },
  { href: "/employers/pricing", label: "Pricing" },
];

export function isEmployerPath(pathname: string): boolean {
  return pathname === "/employers" || pathname.startsWith("/employers/");
}

export default function NavLinks() {
  const pathname = usePathname();
  const employer = isEmployerPath(pathname);
  const links = employer ? EMPLOYER_LINKS : SEEKER_LINKS;
  return (
    <nav className="site-nav" aria-label="Main">
      {links.map((link) => {
        const active =
          link.href === "/"
            ? pathname === "/" || pathname.startsWith("/jobs")
            : link.href === "/employers/jobs"
              ? /^\/employers\/(jobs|candidates|messages|insights|company)(\/|$)/.test(pathname) && pathname !== "/employers/jobs/new"
              : pathname.startsWith(link.href);
        return (
          <Link key={link.href} href={link.href} className={active ? "is-active" : undefined} aria-current={active ? "page" : undefined}>
            {link.label}
          </Link>
        );
      })}
    </nav>
  );
}

/** "for employers" next to the logo inside the employer area. */
export function LogoTag() {
  const pathname = usePathname();
  return isEmployerPath(pathname) ? <span className="logo-tag">for employers</span> : null;
}

/** The link to the other side of the site: "Employers / Post a job" or "Find jobs". */
export function SideSwitch() {
  const pathname = usePathname();
  return isEmployerPath(pathname) ? (
    <Link href="/" className="side-switch">
      Find jobs
    </Link>
  ) : (
    <Link href="/employers" className="side-switch">
      Employers / Post a job
    </Link>
  );
}
