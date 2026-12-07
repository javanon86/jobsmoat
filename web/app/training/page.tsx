import type { Metadata } from "next";
import Link from "next/link";
import MoatBadge from "@/components/MoatBadge";
import TrainingList from "@/components/TrainingList";
import WioaCallout from "@/components/WioaCallout";
import NyResources from "@/components/NyResources";
import { BAND_LABEL, withParams } from "@/lib/format";
import { visitorLocation } from "@/lib/location";
import { scoreYourJob } from "@/lib/occupations";

export const metadata: Metadata = {
  title: "Find training for high-moat jobs · JobsMoat",
  description: "Find local training and apprenticeships for jobs where AI makes you more valuable, not replaceable.",
};

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

const POPULAR = [
  "Electrician", "HVAC technician", "Plumber", "Welder", "Certified nursing assistant", "Phlebotomist",
  "Medical assistant", "Paramedic", "Dental hygienist", "Diesel mechanic", "Wind turbine technician", "Surgical technologist",
];

function one(v: string | string[] | undefined): string {
  return (Array.isArray(v) ? v[0] : v || "").trim().slice(0, 100);
}

export default async function TrainingPage({ searchParams }: Props) {
  const raw = await searchParams;
  const q = one(raw.q);
  const l = one(raw.l) || (await visitorLocation());
  const target = q ? scoreYourJob(q) : null;

  return (
    <div className="training-page">
      <div className="hero-shape" aria-hidden="true" />
      <header className="training-intro">
        <h1>Train for work AI makes more valuable</h1>
        <p>Find local programs and apprenticeships for high-moat jobs. Many take under a year, and some are free.</p>
      </header>

      <form className="search-form training-form" action="/training" method="get" role="search">
        <label className="search-field">
          <span className="sr-only">Job to train for</span>
          <input name="q" defaultValue={q} placeholder="Job to train for (e.g. electrician)" autoComplete="off" required />
        </label>
        <span className="search-divider" aria-hidden="true" />
        <label className="search-field">
          <span className="sr-only">Where</span>
          <input name="l" defaultValue={l} placeholder="City or ZIP in New York" autoComplete="off" />
        </label>
        <button type="submit" className="search-button">Find training</button>
      </form>

      <div className="quick-chips training-chips">
        {POPULAR.map((p) => (
          <Link key={p} className="quick-chip" href={`/training?${new URLSearchParams({ q: p, ...(l ? { l } : {}) })}`}>
            {p}
          </Link>
        ))}
      </div>

      {target && (
        <section className="training-results">
          <div className={`training-target moat-${target.band}`}>
            <MoatBadge score={target.score} band={target.band} />
            <p>
              <strong>{target.title}</strong> · {BAND_LABEL[target.band]}
              {target.band === "exposed" && " — consider training for a role with a stronger moat."}
            </p>
            <Link className="text-link" href={withParams({}, { q: target.title, l: l || undefined })}>
              See {target.title.toLowerCase()} jobs →
            </Link>
          </div>
          <TrainingList keyword={q} location={l || undefined} limit={8} heading={`Programs${l ? ` near ${l}` : ""}`} />
        </section>
      )}

      <WioaCallout />
      <NyResources />
    </div>
  );
}
