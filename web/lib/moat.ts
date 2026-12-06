// Scores a typed job title exactly like the Python collector does, using the rules it
// exports (collector: `python -m jobsmoat_collector export-rules`). Keep the two in sync.
import rules from "../data/moat-rules.json";

export type Move = { family: string; why: string; search: string };

export type TitleScore = {
  title: string;
  score: number;
  band: "strong" | "moderate" | "exposed";
  family: string | null;
  familyLabel: string | null;
  confidence: "high" | "low";
  reasons: string[];
};

// Python patterns use only \b, escapes and alternation, which mean the same thing in JS
// (no "u" flag, so Python-style escapes like "\ " and "\-" stay valid).
const FAMILIES = rules.families.map((f) => ({ ...f, rx: new RegExp(f.pattern, "i") }));
const MODIFIERS = rules.modifiers.map((m) => ({ ...m, rx: new RegExp(m.pattern, "i") }));
const MOVES = rules.moves as Record<string, Move[]>;

export function bandFor(score: number): TitleScore["band"] {
  return (rules.bands.find((b) => score >= b.floor)?.name || "exposed") as TitleScore["band"];
}

export function familyLabel(key: string | null): string | null {
  return FAMILIES.find((f) => f.key === key)?.label ?? null;
}

export function scoreTitle(rawTitle: string): TitleScore {
  const title = rawTitle.trim().replace(/\s+/g, " ").slice(0, 120);
  const family = FAMILIES.find((f) => f.rx.test(title)) || null;
  const reasons: string[] = [];
  let score: number;
  if (family) {
    score = family.base;
    reasons.push(family.reason);
  } else {
    score = rules.default_score;
    reasons.push(rules.unknown_reason);
  }
  for (const m of MODIFIERS) {
    if (m.key === "leadership" && (!family || family.key === "management")) continue;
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
    family: family?.key ?? null,
    familyLabel: family?.label ?? null,
    confidence: family ? "high" : "low",
    reasons,
  };
}

export function movesFor(family: string | null): Move[] {
  return (family && MOVES[family]) || [];
}

/** Lowest score a "better move" must reach, given the person's current score. */
export function moveThreshold(current: number): number {
  return current >= 75 ? 75 : Math.max(55, current + 10);
}

export const TITLE_SUGGESTIONS = [
  "Accountant", "Administrative Assistant", "Bookkeeper", "Business Analyst", "Call Center Representative",
  "Cashier", "Claims Adjuster", "Content Writer", "Copywriter", "Customer Service Representative",
  "Data Analyst", "Data Entry Clerk", "Delivery Driver", "Electrician", "Executive Assistant",
  "Financial Analyst", "Graphic Designer", "HVAC Technician", "Insurance Underwriter", "Line Cook",
  "Loan Officer", "Maintenance Technician", "Marketing Coordinator", "Medical Biller", "Medical Coder",
  "Office Manager", "Paralegal", "Payroll Specialist", "Pharmacy Technician", "Plumber",
  "Receptionist", "Registered Nurse", "Retail Sales Associate", "Sales Representative", "Server",
  "Software Developer", "Store Manager", "Teacher", "Telemarketer", "Translator", "Truck Driver",
  "Warehouse Associate", "Web Developer", "Welder",
];
