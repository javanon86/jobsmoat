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
]);

const ABBREVIATIONS: Record<string, string> = {
  rep: "representative", reps: "representative", tech: "technician", techs: "technician",
  mgr: "manager", asst: "assistant", admin: "administrative", coord: "coordinator",
  spec: "specialist", eng: "engineer", dev: "developer", svc: "service", cust: "customer",
  maint: "maintenance", mech: "mechanic", elec: "electrician", hvacr: "hvac",
};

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

  match(title: string): TitleMatch | null {
    const key = normalize(title);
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
