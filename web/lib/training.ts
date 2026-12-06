import "server-only";

// Training programs from CareerOneStop (sponsored by the U.S. Department of Labor).
// Free API: request access at careeronestop.org/Developers/WebAPI, then set
// CAREERONESTOP_USER_ID and CAREERONESTOP_API_TOKEN. Without them the site links out instead.

export type TrainingProgram = {
  id: string;
  name: string;
  school: string;
  city: string | null;
  state: string | null;
  distance: number | null;
  award: string | null;
  formats: string[];
  wioa: boolean; // on the state's Eligible Training Provider List: WIOA can pay for it
  url: string | null;
};

export type TrainingResult = { programs: TrainingProgram[]; total: number };

export const AJC_FINDER_URL = "https://www.careeronestop.org/LocalHelp/AmericanJobCenters/find-american-job-centers.aspx";
export const APPRENTICESHIP_FINDER_URL = "https://www.apprenticeship.gov/apprenticeship-job-finder";

export function trainingFinderUrl(keyword: string, location?: string): string {
  const params = new URLSearchParams({ keyword, ...(location ? { location } : {}) });
  return `https://www.careeronestop.org/Toolkit/Training/find-local-training.aspx?${params}`;
}

export function trainingConfigured(): boolean {
  return !!(process.env.CAREERONESTOP_USER_ID && process.env.CAREERONESTOP_API_TOKEN);
}

/** Turn a job title like "Senior HVAC Service Technician (Nights)" into a training keyword. */
export function trainingKeyword(title: string): string {
  return title
    .replace(/\(.*?\)/g, " ")
    .split(/\s[-–|]\s/)[0]
    .replace(/\b(senior|sr\.?|junior|jr\.?|lead|entry[- ]level|trainee|i{1,3}|iv)\b/gi, " ")
    .replace(/\s+/g, " ")
    .trim();
}

type RawProgram = {
  DetailId?: string | number;
  EtaProgramName?: string;
  CipTitle?: string;
  SchoolName?: string;
  City?: string;
  StateAbbr?: string;
  Distance?: number | string | null;
  AwardLevel?: string;
  Format?: string[] | string;
  DataSource?: string;
  SchoolURL?: string;
};

function toProgram(p: RawProgram): TrainingProgram | null {
  const name = (p.EtaProgramName || p.CipTitle || "").trim();
  const school = (p.SchoolName || "").trim();
  if (!name || !school) return null;
  const rawUrl = (p.SchoolURL || "").trim();
  const distance = p.Distance === null || p.Distance === undefined || p.Distance === "" ? null : Number(p.Distance);
  return {
    id: String(p.DetailId ?? `${school}-${name}`),
    name,
    school,
    city: p.City || null,
    state: p.StateAbbr || null,
    distance: Number.isFinite(distance) ? distance : null,
    award: p.AwardLevel || null,
    formats: Array.isArray(p.Format) ? p.Format : p.Format ? [p.Format] : [],
    wioa: p.DataSource === "Y" || p.DataSource === "W",
    url: rawUrl ? (/^https?:\/\//i.test(rawUrl) ? rawUrl : `https://${rawUrl}`) : null,
  };
}

/** Programs near `location` for `keyword`, WIOA-eligible first. null = not configured or the API failed. */
export async function findTraining(keyword: string, location?: string, limit = 5): Promise<TrainingResult | null> {
  const userId = process.env.CAREERONESTOP_USER_ID;
  const token = process.env.CAREERONESTOP_API_TOKEN;
  if (!userId || !token || !keyword.trim()) return null;

  const seg = (v: string | number) => encodeURIComponent(String(v));
  // keyword / location / radius / programLength / school / programName / programFormat / occupation /
  // filterBySource / area / sortColumns / sortDirection / startRecord / limitRecord
  const path = [
    "v2/training/programs", seg(userId), seg(keyword.trim()), seg(location?.trim() || "0"), seg(location ? 30 : 0),
    "0", "0", "0", "0", "0", "0", "0", "0", "0", "0", seg(Math.min(limit * 4, 50)),
  ].join("/");

  try {
    const base = process.env.CAREERONESTOP_API_BASE || "https://api.careeronestop.org";
    const res = await fetch(`${base}/${path}`, {
      headers: { Authorization: `Bearer ${token}`, Accept: "application/json" },
      next: { revalidate: 86_400 }, // program lists change about once a year
      signal: AbortSignal.timeout(8000),
    });
    if (res.status === 404) return { programs: [], total: 0 };
    if (!res.ok) {
      console.error("CareerOneStop training search failed", res.status);
      return null;
    }
    const data = (await res.json()) as { SchoolPrograms?: RawProgram[]; RecordCount?: number };
    const programs = (data.SchoolPrograms || [])
      .map(toProgram)
      .filter((p): p is TrainingProgram => p !== null)
      .sort((a, b) => Number(b.wioa) - Number(a.wioa) || (a.distance ?? 999) - (b.distance ?? 999));
    return { programs: programs.slice(0, limit), total: data.RecordCount ?? programs.length };
  } catch (err) {
    console.error("CareerOneStop training search error", err);
    return null;
  }
}
