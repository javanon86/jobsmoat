import "server-only";
import { supabaseKey, supabaseUrl } from "./env";
import { isRegion, regionFor } from "./regions";
import { createClient, SupabaseClient } from "@supabase/supabase-js";
import sampleJobs from "@/data/sample-jobs.json";

export type Job = {
  id: number;
  source: string;
  source_job_id: string;
  title: string;
  company: string | null;
  location_text: string | null;
  city: string | null;
  state: string | null;
  country: string | null;
  county?: string | null;
  region?: string | null;
  workplace_type: "onsite" | "remote" | "hybrid" | null;
  employment_type: string | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_period: string | null;
  salary_currency: string | null;
  url: string;
  description_snippet: string | null;
  description?: string | null;
  posted_at: string | null;
  moat_score: number | null;
  moat_band: "strong" | "moderate" | "exposed" | null;
  moat_family: string | null;
  moat_confidence: string | null;
  moat_reasons: string[] | null;
  moat_model_version: string | null;
  soc_code?: string | null;
  occupation_title?: string | null;
};

export type SearchParams = {
  q?: string;
  l?: string;
  workplace?: string;
  posted?: string;
  type?: string;
  moat?: string;
  region?: string;
  sort?: string;
  page?: string;
};

/** Extra filters for a signed-in person's "Jobs for you" list. */
export type SearchOptions = {
  exclude?: number[]; // jobs they marked Not interested
  minPay?: { amount: number; period: "hour" | "year" }; // hide jobs that top out below this
};

const HOURS_PER_YEAR = 2080;

function payFloor(minPay: NonNullable<SearchOptions["minPay"]>): { yearly: number; hourly: number } {
  const yearly = minPay.period === "year" ? minPay.amount : minPay.amount * HOURS_PER_YEAR;
  return { yearly: Math.round(yearly), hourly: Math.round((yearly / HOURS_PER_YEAR) * 100) / 100 };
}

export type SearchResult = { jobs: Job[]; total: number; page: number; pageSize: number; usingSample: boolean };

export const PAGE_SIZE = 20;
export const DEFAULT_MIN_MOAT = 0; // show every job; highest Moat Score first

const COLUMNS =
  "id,source,source_job_id,title,company,location_text,city,state,country,county,region,workplace_type,employment_type," +
  "salary_min,salary_max,salary_period,salary_currency,url,description_snippet,posted_at,moat_score,moat_band," +
  "moat_family,moat_confidence,moat_reasons,moat_model_version,soc_code,occupation_title,description";

let client: SupabaseClient | null | undefined;

export function supabase(): SupabaseClient | null {
  if (client !== undefined) return client;
  const url = supabaseUrl();
  const key = supabaseKey();
  client = url && key ? createClient(url, key, { auth: { persistSession: false } }) : null;
  return client;
}

export function minMoat(params: SearchParams): number {
  const n = Number(params.moat);
  return Number.isFinite(n) && params.moat !== undefined && params.moat !== "" ? n : DEFAULT_MIN_MOAT;
}

export function parseWhere(l?: string): { city?: string; state?: string; text?: string; region?: string } {
  const value = (l || "").trim();
  if (!value) return {};
  if (/^(new york state|ny state|new york, ny state)$/i.test(value)) return { state: "NY" };
  const region = regionFor(value);
  if (region) return { region, state: "NY" };
  if (/^[a-z]{2}$/i.test(value)) return { state: value.toUpperCase() };
  const m = value.match(/^(.+?),\s*([a-z]{2})$/i);
  if (m) return { city: m[1].trim(), state: m[2].toUpperCase() };
  return { text: value };
}

function pageOf(params: SearchParams): number {
  const n = Number(params.page);
  return Number.isInteger(n) && n > 0 ? n : 1;
}

// ---------------------------------------------------------------------------- Supabase

async function searchSupabase(db: SupabaseClient, params: SearchParams, opts: SearchOptions = {}): Promise<SearchResult> {
  const page = pageOf(params);
  let query = db.from("jobs").select(COLUMNS, { count: "exact" }).eq("is_active", true).gte("moat_score", minMoat(params));

  const q = (params.q || "").trim();
  if (q) query = query.textSearch("search_tsv", q, { type: "websearch", config: "english" });

  const where = parseWhere(params.l);
  if (where.state) query = query.eq("state", where.state);
  if (where.city) query = query.ilike("city", `%${where.city}%`);
  if (where.text) query = query.ilike("location_text", `%${where.text}%`);
  if (where.region) query = query.eq("region", where.region);
  if (isRegion(params.region)) query = query.eq("region", params.region);

  if (params.workplace) query = query.eq("workplace_type", params.workplace);
  if (params.type) query = query.eq("employment_type", params.type);
  const days = Number(params.posted);
  if (days > 0) query = query.gte("posted_at", new Date(Date.now() - days * 86_400_000).toISOString());
  if (opts.exclude?.length) query = query.not("id", "in", `(${opts.exclude.map(Number).join(",")})`);
  if (opts.minPay) {
    const { yearly, hourly } = payFloor(opts.minPay);
    // keep jobs with no listed pay, and jobs whose top of range reaches the person's pay
    query = query.or(
      `salary_max.is.null,salary_period.not.in.(hour,year),and(salary_period.eq.year,salary_max.gte.${yearly}),and(salary_period.eq.hour,salary_max.gte.${hourly})`,
    );
  }

  query =
    params.sort === "new"
      ? query.order("posted_at", { ascending: false, nullsFirst: false })
      : query.order("moat_score", { ascending: false }).order("posted_at", { ascending: false, nullsFirst: false });

  const from = (page - 1) * PAGE_SIZE;
  const { data, count, error } = await query.range(from, from + PAGE_SIZE - 1);
  if (error) throw new Error(`Job search failed: ${error.message}`);
  return { jobs: (data as unknown as Job[]) || [], total: count || 0, page, pageSize: PAGE_SIZE, usingSample: false };
}

// ---------------------------------------------------------------------------- sample data (no database configured)

function searchSample(params: SearchParams, opts: SearchOptions = {}): SearchResult {
  const page = pageOf(params);
  const terms = (params.q || "").toLowerCase().split(/\s+/).filter(Boolean);
  const where = parseWhere(params.l);
  const days = Number(params.posted);
  const cutoff = days > 0 ? Date.now() - days * 86_400_000 : null;

  let jobs = (sampleJobs as Job[]).filter((j) => (j.moat_score ?? 0) >= minMoat(params));
  if (terms.length) {
    jobs = jobs.filter((j) => {
      const hay = `${j.title} ${j.company} ${j.location_text}`.toLowerCase();
      return terms.every((t) => hay.includes(t));
    });
  }
  if (where.state) jobs = jobs.filter((j) => j.state === where.state);
  if (where.city) jobs = jobs.filter((j) => (j.city || "").toLowerCase().includes(where.city!.toLowerCase()));
  if (where.text) jobs = jobs.filter((j) => (j.location_text || "").toLowerCase().includes(where.text!.toLowerCase()));
  if (params.workplace) jobs = jobs.filter((j) => j.workplace_type === params.workplace);
  if (params.type) jobs = jobs.filter((j) => j.employment_type === params.type);
  if (cutoff) jobs = jobs.filter((j) => j.posted_at && Date.parse(j.posted_at) >= cutoff);
  if (opts.exclude?.length) jobs = jobs.filter((j) => !opts.exclude!.includes(j.id));
  if (opts.minPay) {
    const { yearly, hourly } = payFloor(opts.minPay);
    jobs = jobs.filter((j) => {
      if (j.salary_max === null) return true;
      if (j.salary_period === "year") return j.salary_max >= yearly;
      if (j.salary_period === "hour") return j.salary_max >= hourly;
      return true;
    });
  }

  jobs = [...jobs].sort((a, b) =>
    params.sort === "new"
      ? Date.parse(b.posted_at || "0") - Date.parse(a.posted_at || "0")
      : (b.moat_score ?? 0) - (a.moat_score ?? 0) || Date.parse(b.posted_at || "0") - Date.parse(a.posted_at || "0"),
  );
  const from = (page - 1) * PAGE_SIZE;
  return { jobs: jobs.slice(from, from + PAGE_SIZE), total: jobs.length, page, pageSize: PAGE_SIZE, usingSample: true };
}

// ---------------------------------------------------------------------------- public API

export async function searchJobs(params: SearchParams, opts: SearchOptions = {}): Promise<SearchResult> {
  const db = supabase();
  return db ? searchSupabase(db, params, opts) : searchSample(params, opts);
}

export async function getJob(id: number): Promise<Job | null> {
  if (!Number.isInteger(id) || id <= 0) return null;
  const db = supabase();
  if (!db) return (sampleJobs as Job[]).find((j) => j.id === id) || null;
  const { data, error } = await db.from("jobs").select(COLUMNS).eq("id", id).eq("is_active", true).maybeSingle();
  if (error) throw new Error(`Job lookup failed: ${error.message}`);
  return (data as unknown as Job) || null;
}

// ---------------------------------------------------------------------------- career moves

export type MovesResult = { related: Job[]; others: Job[]; widened: boolean; statewide: boolean };

const MOVE_LIMIT = 6;

function sampleMoves(families: string[], l: string | undefined, min: number): { related: Job[]; others: Job[] } {
  const where = parseWhere(l);
  const pool = (sampleJobs as Job[])
    .filter((j) => (j.moat_score ?? 0) >= min)
    .filter((j) => !where.state || j.state === where.state)
    .filter((j) => !where.city || (j.city || "").toLowerCase().includes(where.city.toLowerCase()))
    .filter((j) => !where.text || (j.location_text || "").toLowerCase().includes(where.text.toLowerCase()))
    .sort((a, b) => (b.moat_score ?? 0) - (a.moat_score ?? 0));
  const related = pool.filter((j) => j.moat_family && families.includes(j.moat_family)).slice(0, MOVE_LIMIT);
  const others = pool.filter((j) => !related.includes(j)).slice(0, MOVE_LIMIT);
  return { related, others };
}

async function supabaseMoves(db: SupabaseClient, families: string[], l: string | undefined, min: number) {
  const where = parseWhere(l);
  const base = () => {
    let q = db.from("jobs").select(COLUMNS).eq("is_active", true).gte("moat_score", min);
    if (where.state) q = q.eq("state", where.state);
    if (where.city) q = q.ilike("city", `%${where.city}%`);
    if (where.text) q = q.ilike("location_text", `%${where.text}%`);
    if (where.region) q = q.eq("region", where.region);
    return q;
  };
  const order = { ascending: false, nullsFirst: false } as const;
  let related: Job[] = [];
  if (families.length) {
    const { data, error } = await base().in("moat_family", families).order("moat_score", order)
      .order("posted_at", order).limit(MOVE_LIMIT);
    if (error) throw new Error(`Moves lookup failed: ${error.message}`);
    related = (data as unknown as Job[]) || [];
  }
  let othersQuery = base();
  if (families.length) othersQuery = othersQuery.not("moat_family", "in", `(${families.join(",")})`);
  const { data, error } = await othersQuery.order("moat_score", order).order("posted_at", order).limit(MOVE_LIMIT);
  if (error) throw new Error(`Moves lookup failed: ${error.message}`);
  return { related, others: (data as unknown as Job[]) || [] };
}

/** High-scoring jobs in `families` (and others) near `l`. Fills thin city results from the rest of
 *  the state, and falls back to anywhere when the area has nothing yet. */
export async function findMoves(families: string[], l: string | undefined, min: number): Promise<MovesResult> {
  const db = supabase();
  const run = (where: string | undefined) => (db ? supabaseMoves(db, families, where, min) : Promise.resolve(sampleMoves(families, where, min)));
  const local = await run(l);
  let statewide = false;
  const where = parseWhere(l);
  if (where.city && where.state && local.related.length + local.others.length < 4) {
    const state = await run(where.state);
    const seen = new Set([...local.related, ...local.others].map((j) => j.id));
    const more = (list: Job[]) => list.filter((j) => !seen.has(j.id));
    const related = [...local.related, ...more(state.related)].slice(0, MOVE_LIMIT);
    const others = [...local.others, ...more(state.others)].slice(0, MOVE_LIMIT);
    statewide = related.length + others.length > local.related.length + local.others.length;
    local.related = related;
    local.others = others;
  }
  if (l && local.related.length + local.others.length === 0) {
    return { ...(await run(undefined)), widened: true, statewide: false };
  }
  return { ...local, widened: false, statewide };
}
