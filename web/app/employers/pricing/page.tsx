import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "Pricing for employers · JobsMoat",
  description: "Post New York jobs free. Sponsored and Featured jobs charge only when someone starts an application.",
};

const PLANS = [
  {
    key: "free",
    name: "Free",
    price: "$0",
    unit: "always",
    blurb: "Everything you need to hire in New York.",
    cta: "Post a free job",
    features: ["Unlimited job posts", "Moat Score on every post", "Shown in search statewide", "Applications and messages in one place", "Hiring insights for each job"],
  },
  {
    key: "standard",
    name: "Sponsored",
    price: "Pay per application",
    unit: "launching soon",
    blurb: "More people see your job, sooner.",
    cta: "Request Sponsored",
    features: ["Everything in Free", "Shown above free jobs in matching searches", "Marked Sponsored", "You set a monthly budget", "Pay only when someone starts an application"],
    featured: true,
  },
  {
    key: "premium",
    name: "Featured",
    price: "Pay per application",
    unit: "launching soon",
    blurb: "For roles you need to fill fast.",
    cta: "Request Featured",
    features: ["Everything in Sponsored", "A spot in regional job lists people get from JobsMoat", "Priority review of your posts", "Help writing a post that gets applicants"],
  },
];

const ROWS: [string, boolean, boolean, boolean][] = [
  ["Post jobs across New York", true, true, true],
  ["Moat Score on every job", true, true, true],
  ["Candidates and messages", true, true, true],
  ["Hiring insights", true, true, true],
  ["Shown above free jobs", false, true, true],
  ["Regional job lists", false, false, true],
  ["Priority review", false, false, true],
];

function Check({ on }: { on: boolean }) {
  return on ? (
    <span className="yes" aria-label="Included">
      ✓
    </span>
  ) : (
    <span className="no" aria-label="Not included">
      –
    </span>
  );
}

export default function PricingPage() {
  return (
    <div className="pricing-page">
      <header className="pricing-head">
        <p className="eyebrow">For employers</p>
        <h1>Post free. Pay only for results.</h1>
        <p className="lead">
          Every job on JobsMoat is free to post. Paid plans are launching soon: choose one on a post to request it, and we&apos;ll contact
          you before anything is charged. Job seekers never pay.
        </p>
      </header>

      <div className="plan-grid">
        {PLANS.map((p) => (
          <article key={p.key} className={`plan-card${p.featured ? " is-featured" : ""}`}>
            {p.featured && <p className="plan-flag">Most popular at launch</p>}
            <h2>{p.name}</h2>
            <p className="plan-price">
              <strong>{p.price}</strong> <span className="muted">{p.unit}</span>
            </p>
            <p className="muted">{p.blurb}</p>
            <Link href={p.key === "free" ? "/employers/jobs/new" : `/employers/jobs/new?plan=${p.key}`} className={`button ${p.featured ? "button-primary" : "button-outline"}`}>
              {p.cta}
            </Link>
            <ul className="plan-features">
              {p.features.map((f) => (
                <li key={f}>{f}</li>
              ))}
            </ul>
          </article>
        ))}
      </div>

      <section className="compare">
        <h2>Compare plans</h2>
        <div className="table-scroll">
          <table className="method-table compare-table">
            <thead>
              <tr>
                <th scope="col">Feature</th>
                <th scope="col">Free</th>
                <th scope="col">Sponsored</th>
                <th scope="col">Featured</th>
              </tr>
            </thead>
            <tbody>
              {ROWS.map(([label, a, b, c]) => (
                <tr key={label}>
                  <th scope="row">{label}</th>
                  <td><Check on={a} /></td>
                  <td><Check on={b} /></td>
                  <td><Check on={c} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>

      <section className="faq">
        <h2>Questions</h2>
        <details>
          <summary>What counts as an application?</summary>
          <p>Someone opening the Apply form on your job and starting it. Clicks and views are never charged.</p>
        </details>
        <details>
          <summary>Can I pay to raise my Moat Score?</summary>
          <p>No. The score comes from the job title and public occupation data, the same way for every employer. That&apos;s why job seekers trust it.</p>
        </details>
        <details>
          <summary>Do you rank or screen applicants?</summary>
          <p>No. You see every applicant, newest first. JobsMoat never scores, ranks or filters people.</p>
        </details>
        <details>
          <summary>Are you a workforce board?</summary>
          <p>
            No, but we work with them. Local boards send job seekers to JobsMoat, and they get New York hiring data from us.{" "}
            <Link href="/employers" className="text-link">
              More for employers
            </Link>
          </p>
        </details>
      </section>
    </div>
  );
}
