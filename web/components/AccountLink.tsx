"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { signOut } from "@/app/login/actions";
import { isEmployerPath } from "./NavLinks";

type Props = { signedIn: boolean; email?: string | null; employer?: boolean; unread?: number };

function PersonIcon() {
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
      <path d="M10 10a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM3.5 17c.8-3 3.4-4.5 6.5-4.5s5.7 1.5 6.5 4.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

function ChatIcon() {
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
      <path d="M3 4.5h14v9H8l-4 3v-3H3z" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinejoin="round" />
    </svg>
  );
}

/** Desktop header: Sign up + Log in, or Messages and the account menu once signed in. */
export default function AccountLink({ signedIn, email, employer = false }: Props) {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const pathname = usePathname();
  const inEmployer = isEmployerPath(pathname);

  useEffect(() => setOpen(false), [pathname]);
  useEffect(() => {
    if (!open) return;
    const close = (e: MouseEvent | KeyboardEvent) => {
      if (e instanceof KeyboardEvent ? e.key === "Escape" : !ref.current?.contains(e.target as Node)) setOpen(false);
    };
    document.addEventListener("mousedown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("mousedown", close);
      document.removeEventListener("keydown", close);
    };
  }, [open]);

  if (!signedIn) {
    const next = inEmployer ? "&next=%2Femployers%2Fsignup" : "";
    return (
      <div className="account-buttons">
        <Link href={`/login?mode=signup${next}`} className="button button-primary button-sm">
          Sign up
        </Link>
        <Link href={inEmployer ? "/login?next=%2Femployers%2Fjobs" : "/login"} className="button button-outline button-sm">
          Log in
        </Link>
      </div>
    );
  }

  return (
    <div className="account-buttons" ref={ref}>
      <Link href={inEmployer ? "/employers/messages" : "/messages"} className="header-icon" aria-label="Messages" title="Messages">
        <ChatIcon />
      </Link>
      <button
        type="button"
        className={`header-icon${open ? " is-open" : ""}`}
        aria-label="Account menu"
        aria-expanded={open}
        aria-haspopup="menu"
        onClick={() => setOpen((v) => !v)}
      >
        <PersonIcon />
      </button>
      {open && (
        <div className="account-menu" role="menu">
          {email && <p className="account-menu-email">{email}</p>}
          {inEmployer ? (
            <>
              <Link role="menuitem" href="/employers/jobs">Jobs</Link>
              <Link role="menuitem" href="/employers/candidates">Candidates</Link>
              <Link role="menuitem" href="/employers/company">Company profile</Link>
              <Link role="menuitem" href="/employers/pricing">Plans and billing</Link>
              <hr />
              <Link role="menuitem" href="/">Switch to job seeker</Link>
            </>
          ) : (
            <>
              <Link role="menuitem" href="/profile">Profile</Link>
              <Link role="menuitem" href="/profile#saved">My jobs</Link>
              <Link role="menuitem" href="/messages">Messages</Link>
              <Link role="menuitem" href="/my-moves">Check your job</Link>
              <hr />
              <Link role="menuitem" href={employer ? "/employers/jobs" : "/employers"}>
                {employer ? "Employer dashboard" : "For employers"}
              </Link>
            </>
          )}
          <form action={signOut}>
            <button type="submit" role="menuitem" className="account-menu-signout">
              Sign out
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
