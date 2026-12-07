import type { Metadata } from "next";
import Link from "next/link";
import CheckJobForm from "@/components/CheckJobForm";
import JobCard from "@/components/JobCard";
import MoatBadge from "@/components/MoatBadge";
import ShareButton from "@/components/ShareButton";
import SignupForm from "@/components/SignupForm";
import TrainingList from "@/components/TrainingList";
import WioaCallout from "@/components/WioaCallout";
import { findMoves } from "@/lib/jobs";
import { BAND_LABEL, withParams } from "@/lib/format";
import { visitorLocation } from "@/lib/location";
import { familyLabel, moveThreshold, movesFor } from "@/lib/moat";
import { careerMoves, scoreYourJob, whyItFits } from "@/lib/occupations";
import Track from "@/components/Track";

type Props = { searchParams: Promise<Record<string, string | string[] | undefined>> };

function one(v: string | string[] | undefined): string {
  return (Array.isArray(v) ? v[0] : v || "").trim().slice(0, 120);
}

export async function generateMetadata({ searchParams }: Props): Promise<Metadata> {
  const job = one((await searchParams).job);
  if (!job) return { title: "What's your job today? · JobsMoat" };
  const s = scoreYourJob(job);
  return {
    title: `${s.title}: Moat Score ${s.score} · Your best moves · JobsMoat`,
    description: `See how AI is changing work as a ${s.title}, and the strongest jobs to move into near you.`,
  };
}

const BAND_INTRO = {
  exposed: "AI is changing this work quickly. Here are strong moves that build on what you already know.",
  moderate: "Parts of this work are shifting to AI. These moves build on your strengths.",
  strong: "Your work already has a strong moat. Here are even stronger roles near you.",
};

type MoveCard = { key: string; family: string; title: string; label: string; why: string; training?: string | null };

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

export default async function MyMovesPage({ searchParams }: Props) {
  const raw = await searchParams;
  const job = one(raw.job);
  const l = one(raw.l) || (await visitorLocation());

  // ---------------------------------------------------------------- step 1: ask the question
  if (!job) {
    return (
      <section className="moves-ask">
        <div className="hero-shape" aria-hidden="true" />
        <h1>What&apos;s your job today?</h1>
        <p className="moves-ask-sub">
          Get your job&apos;s Moat Score and the strongest moves near you. It takes 10 seconds and no sign-up.
        </p>
        <div className="moves-ask-card">
          <CheckJobForm location={l} />
        </div>
      </section>
    );
  }

  // ---------------------------------------------------------------- step 2: score + moves
  const you = scoreYourJob(job);
  // JobsMoat Index moves when the title matched an O*NET occupation; hand-built v0 moves otherwise
  const indexMoves = careerMoves(you.occupation?.code ?? null, 6);
  const moves: MoveCard[] = indexMoves.length
    ? indexMoves.map((m) => ({
        key: m.code,
        family: m.code,
        title: m.occupation.display_title,
        label: `Moat Score ${m.occupation.score} · +${m.occupation.score - you.score}`,
        why: whyItFits(m),
        training: m.occupation.training,
      }))
    : movesFor(you.family).map((m) => ({
        key: m.search,
        family: m.family,
        title: cap(m.search),
        label: familyLabel(m.family) || "",
        why: m.why,
      }));
  const families = [...new Set(moves.map((m) => m.family))];
  const min = moveThreshold(you.score);
  const found = await findMoves(families, l || undefined, min);
  // Jobs in the suggested occupations come first, in the order of the moves list
  const order = new Map(families.map((f, i) => [f, i]));
  const related = [...found.related].sort(
    (a, b) =>
      (order.get(a.moat_family || "") ?? 99) - (order.get(b.moat_family || "") ?? 99) ||
      (b.moat_score ?? 0) - (a.moat_score ?? 0),
  );
  const { others, widened, statewide } = found;
  const best = related[0] || others[0];
  const where = widened || !l ? "across the U.S." : statewide ? `in and around ${l}` : `near ${l}`;
  const shareText = best
    ? `My job: ${you.title} · Moat Score ${you.score}. My best move ${where}: ${best.title} · ${best.moat_score}.`
    : `My job: ${you.title} · Moat Score ${you.score}.`;
  const selfPath = `/my-moves?${new URLSearchParams({ job: you.title, ...(l ? { l } : {}) })}`;
  const trainFor = moves.slice(0, 2);

  return (
    <div className="moves">
      <Track type="check_job" query={you.title} place={l || null} moat_score={you.score} />
      <div className="hero-shape" aria-hidden="true" />
      <div className="moves-edit">
        <CheckJobForm job={you.title} location={l} compact buttonLabel="Update" />
      </div>

      <section className={`moves-you moat-${you.band}`}>
        <MoatBadge score={you.score} band={you.band} size="lg" />
        <div className="moves-you-text">
          <p className="eyebrow">Your job today</p>
          <h1>{you.title}</h1>
          <p className="moves-you-band">
            Moat Score {you.score} · {BAND_LABEL[you.band]}
            {you.occupation ? ` · ${you.occupation.title}` : you.familyLabel ? ` · ${you.familyLabel}` : ""}
          </p>
          <ul className="moat-reasons">
            {you.reasons.map((r) => (
              <li key={r}>{r}</li>
            ))}
          </ul>
          <p className="moves-you-intro">
            {!you.occupation && you.confidence === "low"
              ? "We couldn't match this title to an occupation yet, so here are the strongest jobs near you."
              : BAND_INTRO[you.band]}
          </p>
          {you.occupation && you.confidence === "low" && (
            <p className="muted moves-match-note">
              Closest match: {you.occupation.display_title}. Not right? Try a more common title for your job.
            </p>
          )}
        </div>
      </section>

      {moves.length > 0 && (
        <section className="moves-section">
          <h2>Roles that fit your experience</h2>
          <div className="move-paths">
            {moves.map((m) => (
              <Link key={m.key} className="move-path" href={withParams({}, { q: m.title, l: l || undefined })}>
                <span className="move-path-family">{m.label}</span>
                <strong className="move-path-title">{m.title}</strong>
                <span className="move-path-why">{m.why}</span>
                {m.training && <span className="move-path-training">{m.training}</span>}
                <span className="move-path-cta">See jobs →</span>
              </Link>
            ))}
          </div>
        </section>
      )}

      <section className="moves-section">
        <h2>Your best moves {where}</h2>
        {widened && l && <p className="muted">No matching jobs near {l} yet, so we widened the search.</p>}
        {related.length + others.length === 0 ? (
          <div className="empty-state">
            <p>No jobs with a Moat Score of {min}+ yet. New jobs arrive every few hours.</p>
            <Link className="text-link" href="/">Browse all jobs</Link>
          </div>
        ) : (
          <div className="moves-grid">
            {[...related, ...others].map((j) => (
              <JobCard key={j.id} job={j} href={`/jobs/${j.id}`} selected={false} delta={(j.moat_score ?? 0) - you.score} />
            ))}
          </div>
        )}
      </section>

      {trainFor.length > 0 && (
        <section className="moves-section">
          <h2>Training to make the move</h2>
          <div className="training-grid">
            {trainFor.map((m) => (
              <TrainingList key={m.key} keyword={m.title} location={l || undefined} heading={m.title} why={m.training || m.why} />
            ))}
          </div>
          <WioaCallout />
          <p className="muted">
            <Link className="text-link" href={`/training?${new URLSearchParams({ q: trainFor[0].title, ...(l ? { l } : {}) })}`}>
              Search more training →
            </Link>
          </p>
        </section>
      )}

      <section className="moves-bottom">
        <div className="moves-share">
          <h2>Share your result</h2>
          <p className="share-card">{shareText}</p>
          <ShareButton path={selfPath} title="My JobsMoat result" text={shareText} label="Share my result" />
        </div>
        <div className="moves-signup">
          <h2>Get new moves by email</h2>
          <p className="muted">We&apos;ll send high-scoring jobs {where} that fit your experience. Unsubscribe anytime.</p>
          <SignupForm job={you.title} location={l} score={you.score} />
        </div>
      </section>
    </div>
  );
}
