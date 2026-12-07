import type { Metadata } from "next";
import Link from "next/link";
import { getViewer } from "@/lib/auth";
import { getMyCompany } from "@/lib/employer";

export const metadata: Metadata = {
  title: "Hire in New York · JobsMoat for employers",
  description:
    "Post New York jobs free. Reach people looking for work AI can't replace, including job seekers sent by local workforce boards.",
};

export const dynamic = "force-dynamic";

const QUICK = [
  { href: "/employers/jobs/new", title: "Post a job", body: "Free, with the pay range New York requires." },
  { href: "/employers/candidates", title: "Candidates", body: "Everyone who applied, newest first." },
  { href: "/employers/messages", title: "Messages", body: "Talk with applicants in one place." },
  { href: "/employers/insights", title: "Hiring insights", body: "Your pay and Moat Score against the market." },
];

export default async function EmployersPage() {
  const viewer = await getViewer();
  const company = await getMyCompany(viewer);
  const start = company ? "/employers/jobs/new" : "/employers/signup";

  return (
    <div className="employers-landing">
      <div className="hero-shape" aria-hidden="true" />
      <section className="emp-hero">
        <div>
          <p className="eyebrow">JobsMoat for employers · New York</p>
          <h1>Hire people for work AI can&apos;t replace.</h1>
          <p className="lead">
            JobsMoat is New York&apos;s job site for skilled, hands-on and people-first work. Post free, and reach job seekers who are choosing
            careers built to last, including people sent by local workforce boards.
          </p>
          <div className="button-row">
            <Link href={start} className="button button-primary">
              {company ? "Post a job" : "Post a job, free"}
            </Link>
            {company ? (
              <Link href="/employers/jobs" className="button button-outline">
                Go to your dashboard
              </Link>
            ) : (
              <Link href="/login?for=employer&next=%2Femployers%2Fjobs" className="button button-outline">
                Employer log in
              </Link>
            )}
          </div>
        </div>
        <div className="emp-hero-card" aria-hidden="true">
          <p className="eyebrow">Your post, as job seekers see it</p>
          <p className="emp-mock-title">Licensed Electrician</p>
          <p className="muted">Acme Electric · Rochester, NY</p>
          <div className="post-tags">
            <span className="moat-badge moat-strong">
              <span className="moat-badge-score">86</span> Strong moat
            </span>
            <span className="chip chip-strong">$32–$46 / hour</span>
          </div>
          <span className="button button-primary button-sm emp-mock-apply">Apply now</span>
        </div>
      </section>

      {company && (
        <section className="quick-grid" aria-label="Quick actions">
          {QUICK.map((q) => (
            <Link key={q.href} href={q.href} className="quick-card">
              <strong>{q.title}</strong>
              <span className="muted">{q.body}</span>
              <span aria-hidden="true" className="quick-arrow">
                →
              </span>
            </Link>
          ))}
        </section>
      )}

      <section className="emp-why">
        <h2>Why employers post on JobsMoat</h2>
        <div className="why-grid">
          <article>
            <h3>Only New York</h3>
            <p className="muted">Every job and every job seeker is in New York State, from Buffalo to Montauk. No national noise.</p>
          </article>
          <article>
            <h3>Candidates who want to stay</h3>
            <p className="muted">
              People here are looking for careers with a strong Moat Score: trades, healthcare, field and care work. They&apos;re choosing your
              kind of job on purpose.
            </p>
          </article>
          <article>
            <h3>Workforce board referrals</h3>
            <p className="muted">
              Local workforce boards and career centers send trained and certified job seekers to JobsMoat. Your post reaches them too.
            </p>
          </article>
          <article>
            <h3>Fair by design</h3>
            <p className="muted">
              Every applicant is listed in the order they applied. We never score or rank people, and every post shows its pay range.
            </p>
          </article>
        </div>
      </section>

      <section className="emp-steps">
        <h2>How it works</h2>
        <ol className="step-cards">
          <li>
            <strong>Create your employer account</strong>
            <span className="muted">Your company name and contact. Takes two minutes.</span>
          </li>
          <li>
            <strong>Post a job</strong>
            <span className="muted">Title, city, pay range and description. You see its Moat Score as you type.</span>
          </li>
          <li>
            <strong>Hire</strong>
            <span className="muted">After a quick review it goes live. Review candidates and message them here.</span>
          </li>
        </ol>
        <div className="button-row center">
          <Link href={start} className="button button-primary">
            Get started
          </Link>
          <Link href="/employers/pricing" className="button button-secondary">
            See pricing
          </Link>
        </div>
      </section>
    </div>
  );
}
