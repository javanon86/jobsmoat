import "server-only";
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
  workplace_type: "onsite" | "remote" | "hybrid" | null;
  employment_type: string | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_period: string | null;
  salary_currency: string | null;
  url: string;
  description_snippet: string | null;
  posted_at: string | null;
  moat_score: number | null;
  moat_band: "strong" | "moderate" | "exposed" | null;
  moat_family: string | null;
  moat_confidence: string | null;
  moat_reasons: string[] | null;
  moat_model_version: string | null;
};

export type SearchParams = {
  q?: string;
  l?: string;
  workplace?: string;
  posted?: string;
  type?: string;
  moat?: string;
  sort?: string;
  page?: string;
};

export type SearchResult = { jobs: Job[]; total: number; page: number; pageSize: number; usingSample: boolean };

export const PAGE_SIZE = 20;
export const DEFAULT_MIN_MOAT = 55;

const COLUMNS =
  "id,source,source_job_id,title,company,location_text,city,state,country,workplace_type,employment_type," +
  "salary_min,salary_max,salary_period,salary_currency,url,description_snippet,posted_at,moat_score,moat_band," +
  "moat_family,moat_confidence,moat_reasons,moat_model_version";

let client: SupabaseClient | null | undefined;

function supabase(): SupabaseClient | null {
  if (client !== undefined) return client;
  const url = process.env.SUPABASE_URL;
  const key = process.env.SUPABASE_ANON_KEY;
  client = url && key ? createClient(url, key, { auth: { persistSession: false } }) : null;
  return client;
}

export function minMoat(params: SearchParams): number {
  const n = Number(params.moat);
  return Number.isFinite(n) && params.moat !== undefined && params.moat !== "" ? n : DEFAULT_MIN_MOAT;
}

function parseWhere(l?: string): { city?: string; state?: string; text?: string } {
  const value = (l || "").trim();
  if (!value) return {};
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

async function searchSupabase(db: SupabaseClient, params: SearchParams): Promise<SearchResult> {
  const page = pageOf(params);
  let query = db.from("jobs").select(COLUMNS, { count: "exact" }).eq("is_active", true).gte("moat_score", minMoat(params));

  const q = (params.q || "").trim();
  if (q) query = query.textSearch("search_tsv", q, { type: "websearch", config: "english" });

  const where = parseWhere(params.l);
  if (where.state) query = query.eq("state", where.state);
  if (where.city) query = query.ilike("city", `%${where.city}%`);
  if (where.text) query = query.ilike("location_text", `%${where.text}%`);

  if (params.workplace) query = query.eq("workplace_type", params.workplace);
  if (params.type) query = query.eq("employment_type", params.type);
  const days = Number(params.posted);
  if (days > 0) query = query.gte("posted_at", new Date(Date.now() - days * 86_400_000).toISOString());

  query =
    params.sort === "moat"
      ? query.order("moat_score", { ascending: false }).order("posted_at", { ascending: false, nullsFirst: false })
      : query.order("posted_at", { ascending: false, nullsFirst: false });

  const from = (page - 1) * PAGE_SIZE;
  const { data, count, error } = await query.range(from, from + PAGE_SIZE - 1);
  if (error) throw new Error(`Job search failed: ${error.message}`);
  return { jobs: (data as unknown as Job[]) || [], total: count || 0, page, pageSize: PAGE_SIZE, usingSample: false };
}

// ---------------------------------------------------------------------------- sample data (no database configured)

function searchSample(params: SearchParams): SearchResult {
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

  jobs = [...jobs].sort((a, b) =>
    params.sort === "moat"
      ? (b.moat_score ?? 0) - (a.moat_score ?? 0)
      : Date.parse(b.posted_at || "0") - Date.parse(a.posted_at || "0"),
  );
  const from = (page - 1) * PAGE_SIZE;
  return { jobs: jobs.slice(from, from + PAGE_SIZE), total: jobs.length, page, pageSize: PAGE_SIZE, usingSample: true };
}

// ---------------------------------------------------------------------------- public API

export async function searchJobs(params: SearchParams): Promise<SearchResult> {
  const db = supabase();
  return db ? searchSupabase(db, params) : searchSample(params);
}

export async function getJob(id: number): Promise<Job | null> {
  if (!Number.isInteger(id) || id <= 0) return null;
  const db = supabase();
  if (!db) return (sampleJobs as Job[]).find((j) => j.id === id) || null;
  const { data, error } = await db.from("jobs").select(COLUMNS).eq("id", id).eq("is_active", true).maybeSingle();
  if (error) throw new Error(`Job lookup failed: ${error.message}`);
  return (data as unknown as Job) || null;
}
