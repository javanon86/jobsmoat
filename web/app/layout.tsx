import type { Metadata } from "next";
import Link from "next/link";
import AccountLink from "@/components/AccountLink";
import MobileMenu from "@/components/MobileMenu";
import { getViewer } from "@/lib/auth";
import NavLinks, { LogoTag, SideSwitch } from "@/components/NavLinks";
import { PageViews } from "@/components/Track";
import { Suspense } from "react";
import { getMyCompany } from "@/lib/employer";
import { headers } from "next/headers";
import { COMING_SOON_HEADER } from "@/lib/launch";
import "./globals.css";

export const metadata: Metadata = {
  title: "JobsMoat · AI is changing work. We help you transform.",
  description:
    "Find jobs where AI is a complement, not a replacement. Every listing comes with a Moat Score from 0 to 100.",
  metadataBase: new URL("https://jobsmoat.com"),
};

export default async function RootLayout({ children }: { children: React.ReactNode }) {
  if ((await headers()).get(COMING_SOON_HEADER)) {
    return (
      <html lang="en">
        <body className="soon-body">
          <main className="site-main">{children}</main>
          <footer className="site-footer">
            <p className="footer-links">
              © {new Date().getFullYear()} JobsMoat · <Link href="/privacy">Privacy Policy</Link> ·{" "}
              <Link href="/terms">Terms of Use</Link>
            </p>
          </footer>
        </body>
      </html>
    );
  }
  const viewer = await getViewer();
  const signedIn = Boolean(viewer);
  const employer = Boolean(await getMyCompany(viewer));
  return (
    <html lang="en">
      <body>
        <header className="site-header">
          <div className="site-header-inner">
            <Link href="/" className="logo" aria-label="JobsMoat home">
              <svg viewBox="0 0 32 32" width="30" height="30" aria-hidden="true">
                <path d="M7 24V12l3-2.5 3 2.5v12M19 24V12l3-2.5 3 2.5v12M13 17h6" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinejoin="round" />
                <path d="M3 27c2.2 0 2.2-1.5 4.4-1.5S9.6 27 11.8 27s2.2-1.5 4.4-1.5 2.2 1.5 4.4 1.5 2.2-1.5 4.4-1.5S27.2 27 29 27" fill="none" stroke="#0e8c84" strokeWidth="2" strokeLinecap="round" />
              </svg>
              <span>
                Jobs<span className="logo-accent">Moat</span>
              </span>
              <LogoTag />
            </Link>
            <NavLinks />
            <div className="header-right">
              <SideSwitch />
              <AccountLink signedIn={signedIn} email={viewer?.email} employer={employer} />
            </div>
            <MobileMenu signedIn={signedIn} employer={employer} />
          </div>
        </header>
        <main className="site-main">{children}</main>
        <Suspense fallback={null}>
          <PageViews />
        </Suspense>
        <footer className="site-footer">
          <p>© {new Date().getFullYear()} JobsMoat. Moat Scores are estimates of AI-disruption risk, not guarantees.</p>
          <p className="footer-links">
            <Link href="/privacy">Privacy Policy</Link> · <Link href="/terms">Terms of Use</Link> ·{" "}
            <Link href="/moat-score">How the Moat Score works</Link>
          </p>
          <p>
            Listings link to the original posting. Some jobs by{" "}
            <a href="https://www.adzuna.com" target="_blank" rel="noopener noreferrer">
              Adzuna
            </a>{" "}
            and{" "}
            <a href="https://www.usajobs.gov" target="_blank" rel="noopener noreferrer">
              USAJOBS
            </a>
            . Training data from{" "}
            <a href="https://www.careeronestop.org" target="_blank" rel="noopener noreferrer">
              CareerOneStop
            </a>
            , sponsored by the U.S. Department of Labor.
          </p>
          <p>
            This site incorporates information from{" "}
            <a href="https://www.onetcenter.org/database.html" target="_blank" rel="noopener noreferrer">
              O*NET 31.0 Database
            </a>{" "}
            by the U.S. Department of Labor, Employment and Training Administration (USDOL/ETA). Used under the{" "}
            <a href="https://creativecommons.org/licenses/by/4.0/" target="_blank" rel="noopener noreferrer">
              CC BY 4.0
            </a>{" "}
            license. O*NET® is a trademark of USDOL/ETA. JobsMoat has modified all or some of this information.
            USDOL/ETA has not approved, endorsed, or tested these modifications.
          </p>
        </footer>
      </body>
    </html>
  );
}
