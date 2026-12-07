import "server-only";
import { supabase } from "./jobs";

export type MarketInsight = {
  similar: number; // open New York jobs in the same occupation
  medianPay: number | null; // middle of posted ranges, in the post's pay period
  sampled: number; // how many of those listed pay in that period
  regions: { region: string; count: number }[];
  topEmployers: { company: string; count: number }[];
};

type Row = { salary_min: number | null; salary_max: number | null; salary_period: string | null; region: string | null; company: string | null };

function median(values: number[]): number | null {
  if (!values.length) return null;
  const s = [...values].sort((a, b) => a - b);
  const mid = Math.floor(s.length / 2);
  return s.length % 2 ? s[mid] : (s[mid - 1] + s[mid]) / 2;
}

function top<T extends string>(items: (T | null)[], n: number) {
  const counts = new Map<T, number>();
  for (const i of items) if (i) counts.set(i, (counts.get(i) ?? 0) + 1);
  return [...counts.entries()].sort((a, b) => b[1] - a[1]).slice(0, n);
}

/** Hiring insights from JobsMoat's public job data: how a post compares with other open New York
 *  jobs in the same occupation. Uses only aggregate, public listing data. */
export async function marketFor(socCode: string, period: string | null, excludeId: number): Promise<MarketInsight | null> {
  const db = supabase();
  if (!db) return null;
  const { data, count, error } = await db
    .from("jobs")
    .select("salary_min,salary_max,salary_period,region,company", { count: "exact" })
    .eq("is_active", true)
    .eq("state", "NY")
    .eq("soc_code", socCode)
    .neq("id", excludeId)
    .limit(1000);
  if (error) return null;
  const rows = (data ?? []) as Row[];
  const mids = rows
    .filter((r) => r.salary_period === period && (r.salary_min || r.salary_max))
    .map((r) => ((r.salary_min ?? r.salary_max)! + (r.salary_max ?? r.salary_min)!) / 2);
  return {
    similar: count ?? rows.length,
    medianPay: median(mids),
    sampled: mids.length,
    regions: top(rows.map((r) => r.region), 4).map(([region, count]) => ({ region, count })),
    topEmployers: top(rows.map((r) => r.company), 5).map(([company, count]) => ({ company, count })),
  };
}
