// Matches a typed job title to an O*NET occupation. Mirrors
// collector/jobsmoat_collector/index/titles.py exactly (a test compares the two).

export const MIN_SCORE = 0.55;

const STOPWORDS = new Set([
  "a", "an", "and", "the", "of", "for", "in", "to", "with", "at", "on", "or", "by",
  "i", "ii", "iii", "iv", "v", "sr", "senior", "jr", "junior", "lead", "entry", "level", "trainee",
  "remote", "hybrid", "onsite", "site", "full", "part", "time", "fulltime", "parttime", "temporary",
  "needed", "wanted", "hiring", "urgently", "immediate", "immediately", "now", "new", "hour", "hourly",
  "shift", "night", "nights", "day", "days", "weekend", "weekends", "bonus", "sign", "per", "up",
  "position", "opening", "opportunity", "job", "role", "w", "us", "usa",
  "prn", "diem", "ft", "pt", "w2", "benefit", "benefited", "week", "weekly", "relocate", "relocation",
]);

const ABBREVIATIONS: Record<string, string> = {
  rep: "representative", reps: "representative", tech: "technician", techs: "technician",
  mgr: "manager", asst: "assistant", admin: "administrative", coord: "coordinator",
  spec: "specialist", eng: "engineer", dev: "developer", svc: "service", cust: "customer",
  maint: "maintenance", mech: "mechanic", elec: "electrician", hvacr: "hvac", surg: "surgical",
};

const DIGIT = /[0-9]/;
// pieces of a long posting title: "Travel Nurse - RN - ER | Joplin, MO" -> "Travel Nurse", "RN", ...
const SEGMENT_SPLIT = /\s+[-\u2013\u2014]+\s*|\s*[-\u2013\u2014]+\s+|[|\u2022\u00b7,/:;()[\]]/;
export const SEGMENT_SKIP = 0.85; // a whole-title match this good is kept as is
export const SEGMENT_MIN = 0.75; // a single piece must match at least this well

export function singularize(word: string): string {
  if (word.length > 4 && word.endsWith("ies")) return word.slice(0, -3) + "y";
  if (word.length > 4 && word.endsWith("es") && "sxz".includes(word[word.length - 3])) return word.slice(0, -2);
  if (word.length > 3 && word.endsWith("s") && !word.endsWith("ss") && !word.endsWith("us")) return word.slice(0, -1);
  return word;
}

export function normalize(title: string): string {
  const text = (title || "").toLowerCase().replace(/&/g, " and ").replace(/\(.*?\)|\[.*?\]/g, " ");
  const words = text
    .split(/[^a-z0-9]+/)
    .filter((w) => w && !STOPWORDS.has(w))
    .map((w) => singularize(ABBREVIATIONS[w] ?? w))
    .filter((w) => !STOPWORDS.has(w));
  return words.join(" ");
}

export type TitleMatch = { code: string; score: number; matched: string };

function round6(x: number): number {
  return Math.round(x * 1e6) / 1e6;
}

export class TitleMatcher {
  private exact = new Map<string, string>();
  private keys: { key: string; code: string; tokens: string[] }[] = [];
  private idf = new Map<string, number>();
  private maxIdf: number;
  private inverted = new Map<string, number[]>();
  private norms: number[] = [];

  constructor(entries: [string, string][]) {
    const df = new Map<string, number>();
    for (const [key, code] of entries) {
      if (this.exact.has(key)) continue;
      const tokens = [...new Set(key.split(" "))];
      this.exact.set(key, code);
      this.keys.push({ key, code, tokens });
      for (const t of tokens) df.set(t, (df.get(t) || 0) + 1);
    }
    const n = this.keys.length;
    for (const [t, c] of df) this.idf.set(t, Math.log((n + 1) / (c + 0.5)));
    this.maxIdf = Math.log((n + 1) / 0.5);
    this.keys.forEach((k, i) => {
      for (const t of k.tokens) {
        const list = this.inverted.get(t);
        if (list) list.push(i);
        else this.inverted.set(t, [i]);
      }
      this.norms.push(Math.sqrt(k.tokens.reduce((s, t) => s + this.idf.get(t)! ** 2, 0)));
    });
  }

  /** Match the whole title; if that's weak, try each piece of a long posting title. */
  match(title: string): TitleMatch | null {
    let best = this.matchKey(normalize(title));
    if (best && best.score >= SEGMENT_SKIP) return best;
    const pieces = (title || "").split(SEGMENT_SPLIT).filter((p) => p && p.trim());
    if (pieces.length > 1) {
      for (const piece of pieces) {
        const key = normalize(piece);
        if (key.length < 2) continue; // skip "m", "w", "d" from "(m/w/d)"
        const found = this.matchKey(key);
        if (found && found.score >= SEGMENT_MIN && (!best || found.score > best.score)) best = found;
      }
    }
    if (!best || best.score < SEGMENT_MIN) {
      // ignore words no job title uses ("Chrysler Certified Automotive Technician")
      const words = normalize(title).split(" ").filter(Boolean);
      const known = words.filter((w) => this.idf.has(w));
      if (known.length >= 3 && known.length < words.length) {
        const found = this.matchKey(known.join(" "));
        if (found && found.score >= SEGMENT_MIN && (!best || found.score > best.score)) best = found;
      }
    }
    return best;
  }

  private matchKey(rawKey: string): TitleMatch | null {
    // drop requisition numbers and pay figures ("45681", "1694") unless they're a known title word
    const key = rawKey
      .split(" ")
      .filter((t) => t && (this.idf.has(t) || !DIGIT.test(t)))
      .join(" ");
    if (!key) return null;
    const exact = this.exact.get(key);
    if (exact) return { code: exact, score: 1, matched: key };
    const qTokens = [...new Set(key.split(" "))];
    const qNorm = Math.sqrt(qTokens.reduce((s, t) => s + (this.idf.get(t) ?? this.maxIdf) ** 2, 0));
    const scores = new Map<number, number>();
    for (const t of qTokens) {
      const w = this.idf.get(t);
      if (w === undefined) continue;
      for (const i of this.inverted.get(t)!) scores.set(i, (scores.get(i) || 0) + w * w);
    }
    let best: { score: number; words: number; key: string; i: number } | null = null;
    for (const [i, dot] of scores) {
      const score = round6(dot / (qNorm * this.norms[i]));
      const cand = { score, words: -this.keys[i].tokens.length, key: this.keys[i].key, i };
      if (
        !best ||
        cand.score > best.score ||
        (cand.score === best.score && cand.words > best.words) ||
        (cand.score === best.score && cand.words === best.words && cand.key < best.key)
      ) {
        best = cand;
      }
    }
    if (!best || best.score < MIN_SCORE) return null;
    return { code: this.keys[best.i].code, score: best.score, matched: this.keys[best.i].key };
  }
}
