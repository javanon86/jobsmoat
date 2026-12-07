"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";
import { createPortal } from "react-dom";
import { signOut } from "@/app/login/actions";

import { EMPLOYER_LINKS, SEEKER_LINKS, isEmployerPath } from "./NavLinks";

/** Phone header menu: Sign up / Log in on top, then the site links. */
export default function MobileMenu({ signedIn, employer = false }: { signedIn: boolean; employer?: boolean }) {
  const [open, setOpen] = useState(false);
  const pathname = usePathname();
  const inEmployer = isEmployerPath(pathname);
  const LINKS = inEmployer
    ? [
        ...EMPLOYER_LINKS,
        { href: "/employers/candidates", label: "Candidates" },
        { href: "/employers/messages", label: "Messages" },
        { href: "/employers/insights", label: "Hiring insights" },
        { href: "/", label: "Find jobs (job seekers)" },
      ]
    : [
        ...SEEKER_LINKS,
        ...(signedIn ? [{ href: "/messages", label: "Messages" }] : []),
        { href: employer ? "/employers/jobs" : "/employers", label: employer ? "Employer dashboard" : "Employers / Post a job" },
      ];

  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    document.body.style.overflow = open ? "hidden" : "";
    return () => {
      document.body.style.overflow = "";
    };
  }, [open]);

  return (
    <>
      <button type="button" className="menu-button" aria-label="Open menu" aria-expanded={open} onClick={() => setOpen(true)}>
        <svg viewBox="0 0 24 24" width="26" height="26" aria-hidden="true">
          <path d="M4 7h16M4 12h16M4 17h16" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round" />
        </svg>
      </button>
      {open &&
        // rendered on <body>: the header's blur effect would otherwise trap a full-screen overlay
        createPortal(
        <div className="mobile-menu" role="dialog" aria-modal="true" aria-label="Menu">
          <div className="mobile-menu-top">
            {signedIn ? (
              <>
                <Link href="/profile" className="button button-primary button-sm" onClick={() => setOpen(false)}>
                  My profile
                </Link>
                <form action={signOut}>
                  <button type="submit" className="button button-outline-light button-sm">
                    Log out
                  </button>
                </form>
              </>
            ) : (
              <>
                <Link href="/login?mode=signup" className="button button-primary button-sm" onClick={() => setOpen(false)}>
                  Sign up
                </Link>
                <Link href="/login" className="button button-outline-light button-sm" onClick={() => setOpen(false)}>
                  Log in
                </Link>
              </>
            )}
            <button type="button" className="mobile-menu-close" aria-label="Close menu" onClick={() => setOpen(false)}>
              <svg viewBox="0 0 24 24" width="28" height="28" aria-hidden="true">
                <path d="M6 6l12 12M18 6L6 18" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" />
              </svg>
            </button>
          </div>
          <nav className="mobile-menu-links" aria-label="Main">
            {LINKS.map((l) => (
              <Link key={l.href} href={l.href} onClick={() => setOpen(false)}>
                {l.label}
              </Link>
            ))}
          </nav>
          {!inEmployer && (
          <div className="mobile-menu-card">
            <p className="mobile-menu-card-title">Keep your resume ready</p>
            <p>Save jobs, track every application and have your resume on hand when you apply.</p>
            <Link
              href={signedIn ? "/profile" : "/login?mode=signup&next=%2Fprofile"}
              className="button button-primary button-sm"
              onClick={() => setOpen(false)}
            >
              {signedIn ? "Add my resume" : "Create free account"}
            </Link>
          </div>
          )}
        </div>,
        document.body,
      )}
    </>
  );
}
