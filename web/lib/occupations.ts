import "server-only";
// The JobsMoat Index on the website: match a typed title to an O*NET occupation, score it the way
// the collector scores postings, and look up that occupation's best career moves.
import occupationsData from "../data/index/occupations.json";
import titlesData from "../data/index/titles.json";
import transitionsData from "../data/index/transitions.json";
import rules from "../data/moat-rules.json";
import { bandFor, scoreTitle as scoreTitleRules, type TitleScore } from "./moat";
import { TitleMatcher } from "./titles";

export type Occupation = {
  code: string;
  title: string; // O*NET name, e.g. "Electricians"
  display_title: string; // e.g. "Electrician"
  score: number;
  band: "strong" | "moderate" | "exposed";
  exposure: number;
  human_anchor: number;
  job_zone: number | null;
  training: string | null;
  confidence: string;
  reasons: string[];
};

export type Transition = {
  code: string;
  similarity: number;
  gain: number;
  zone_change: number;
  shared_skills: string[];
  onet_related: boolean;
  curated: boolean;
};

export type CareerMove = Transition & { occupation: Occupation };

export type YourJob = TitleScore & { occupation: Occupation | null; matchScore: number | null; modelVersion: string };

export const INDEX_VERSION: string = occupationsData.model_version;
export const INDEX_SOURCES: string[] = occupationsData.sources;

const OCCUPATIONS = new Map<string, Occupation>((occupationsData.occupations as Occupation[]).map((o) => [o.code, o]));
const TRANSITIONS = transitionsData.transitions as Record<string, Transition[]>;
let matcher: TitleMatcher | null = null;

function getMatcher(): TitleMatcher {
  matcher ??= new TitleMatcher(titlesData.titles as [string, string][]);
  return matcher;
}

const MODIFIERS = rules.modifiers.map((m) => ({ ...m, rx: new RegExp(m.pattern, "i") }));

export function getOccupation(code: string | null | undefined): Occupation | null {
  return (code && OCCUPATIONS.get(code)) || null;
}

/** Score a typed job title: O*NET occupation + the same adjustments the collector applies. */
export function scoreYourJob(rawTitle: string): YourJob {
  const title = rawTitle.trim().replace(/\s+/g, " ").slice(0, 120);
  const match = getMatcher().match(title);
  const occupation = match ? getOccupation(match.code) : null;
  if (!match || !occupation) {
    const fallback = scoreTitleRules(title);
    return { ...fallback, occupation: null, matchScore: null, modelVersion: rules.model_version };
  }
  let score = occupation.score;
  const reasons = occupation.reasons.slice(0, 3);
  for (const m of MODIFIERS) {
    if (m.rx.test(title)) {
      score += m.points;
      reasons.push(m.reason);
    }
  }
  score = Math.max(rules.min_score, Math.min(rules.max_score, score));
  return {
    title,
    score,
    band: bandFor(score),
    family: occupation.code,
    familyLabel: occupation.display_title,
    confidence: match.score >= 0.8 ? "high" : "low",
    reasons,
    occupation,
    matchScore: match.score,
    modelVersion: INDEX_VERSION,
  };
}

/** The best higher-moat moves for an occupation, strongest fit first. */
export function careerMoves(code: string | null, limit = 6): CareerMove[] {
  if (!code) return [];
  return (TRANSITIONS[code] || [])
    .map((t) => ({ ...t, occupation: getOccupation(t.code)! }))
    .filter((m) => m.occupation)
    .slice(0, limit);
}

export function whyItFits(move: CareerMove): string {
  const skills = move.shared_skills.slice(0, 3);
  const parts: string[] = [];
  if (skills.length) parts.push(`Uses your ${listJoin(skills.map((s) => s.toLowerCase()))} skills`);
  else if (move.onet_related) parts.push("A closely related occupation");
  else parts.push("A strong next step from your experience");
  if (move.zone_change <= 0) parts.push("similar training to your current job");
  else if (move.zone_change === 1) parts.push("a step up in training");
  else parts.push("a big step up in training");
  return parts.join("; ");
}

function listJoin(items: string[]): string {
  if (items.length <= 1) return items.join("");
  return `${items.slice(0, -1).join(", ")} and ${items[items.length - 1]}`;
}
