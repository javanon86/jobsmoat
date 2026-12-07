import Link from "next/link";
import MoatBadge from "@/components/MoatBadge";
import { POST_FIELDS, requireEmployer, type Post } from "@/lib/employer";
import { formatSalary } from "@/lib/format";
import { marketFor } from "@/lib/insights";

function money(n: number, period: string | null) {
  return period === "year" ? `$${Math.round(n).toLocaleString("en-US")}` : `$${n.toFixed(2).replace(/\.00$/, "")}`;
}

export default async function InsightsPage() {
  const { viewer, db } = await requireEmployer("/employers/insights");
  const { data } = await db.from("jobs").select(POST_FIELDS).eq("posted_by", viewer.id).neq("review_status", "rejected").order("first_seen_at", { ascending: false }).limit(20);
  const posts = (data ?? []) as unknown as Post[];
  const markets = await Promise.all(posts.map((p) => (p.soc_code ? marketFor(p.soc_code, p.salary_period, p.id) : Promise.resolve(null))));

  return (
    <div className="ws-page">
      <header className="ws-head">
        <div>
          <h1>Hiring insights</h1>
          <p className="muted">How each of your jobs compares with other open jobs in New York for the same kind of work.</p>
        </div>
      </header>
      {posts.length === 0 ? (
        <div className="empty-state">
          <h2>Post a job to see insights</h2>
          <p className="muted">We compare your pay and Moat Score with similar open jobs across New York.</p>
          <Link href="/employers/jobs/new" className="button button-primary button-sm">
            Post a job
          </Link>
        </div>
      ) : (
        <div className="insight-grid">
          {posts.map((p, i) => {
            const m = markets[i];
            const mine = p.salary_min && p.salary_max ? (p.salary_min + p.salary_max) / 2 : null;
            const diff = m?.medianPay && mine ? Math.round(((mine - m.medianPay) / m.medianPay) * 100) : null;
            return (
              <article key={p.id} className="ws-card insight-card">
                <header>
                  <h2>{p.title}</h2>
                  <p className="muted small">{[p.city ? `${p.city}, NY` : null, formatSalary(p)].filter(Boolean).join(" · ")}</p>
                </header>
                {!p.soc_code || !m ? (
                  <p className="muted">Insights appear once the Moat Score is set, within a few hours of posting.</p>
                ) : (
                  <>
                    <div className="insight-stats">
                      <div>
                        <span className="stat-label">Moat Score</span>
                        <MoatBadge score={p.moat_score} band={p.moat_band} />
                      </div>
                      <div>
                        <span className="stat-label">Similar open jobs in NY</span>
                        <strong className="stat-value">{m.similar.toLocaleString("en-US")}</strong>
                      </div>
                      <div>
                        <span className="stat-label">Typical pay ({p.salary_period === "year" ? "year" : "hour"})</span>
                        <strong className="stat-value">{m.medianPay ? money(m.medianPay, p.salary_period) : "Not enough data"}</strong>
                      </div>
                    </div>
                    {diff !== null && m.sampled >= 5 && (
                      <p className={`pay-compare ${diff < -5 ? "is-low" : diff > 5 ? "is-high" : ""}`}>
                        {diff < -5
                          ? `Your pay midpoint is ${Math.abs(diff)}% below the typical posted pay. Raising it may bring more applicants.`
                          : diff > 5
                            ? `Your pay midpoint is ${diff}% above the typical posted pay. Say so in the first line of your description.`
                            : "Your pay is in line with similar jobs."}
                        <span className="muted small"> Based on {m.sampled} posted ranges.</span>
                      </p>
                    )}
                    {m.regions.length > 0 && (
                      <p className="small">
                        <strong>Where these jobs are:</strong> {m.regions.map((r) => `${r.region} (${r.count})`).join(", ")}
                      </p>
                    )}
                    {m.topEmployers.length > 0 && (
                      <p className="small">
                        <strong>Also hiring:</strong> {m.topEmployers.map((e) => e.company).join(", ")}
                      </p>
                    )}
                    {p.occupation_title && <p className="muted small">Occupation: {p.occupation_title}</p>}
                  </>
                )}
              </article>
            );
          })}
        </div>
      )}
    </div>
  );
}
