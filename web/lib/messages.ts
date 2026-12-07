import "server-only";
import { supabaseForUser } from "./supabase/server";

export type ThreadSummary = {
  id: number;
  status: string;
  created_at: string;
  full_name: string;
  job: { id: number; title: string; company: string | null } | null;
  last: { body: string; created_at: string; mine: boolean } | null;
};

export type Thread = {
  id: number;
  status: string;
  created_at: string;
  full_name: string;
  email: string;
  phone: string | null;
  note: string | null;
  resume_name: string | null;
  applicant_id: string;
  job: { id: number; title: string; company: string | null; posted_by: string | null } | null;
  messages: { id: number; body: string; created_at: string; sender_id: string }[];
};

type Row = {
  id: number;
  status: string;
  created_at: string;
  full_name: string;
  job: { id: number; title: string; company: string | null } | null;
  application_messages: { body: string; created_at: string; sender_id: string }[];
};

/** Conversations for the signed-in person: as a job seeker (their applications) or as an employer
 *  (applications to jobs they posted). */
export async function listThreads(userId: string, side: "seeker" | "employer", jobId?: number): Promise<ThreadSummary[]> {
  const db = await supabaseForUser();
  if (!db) return [];
  let q = db
    .from("job_applications")
    .select(
      side === "employer"
        ? "id,status,created_at,full_name,job:jobs!inner(id,title,company,posted_by),application_messages(body,created_at,sender_id)"
        : "id,status,created_at,full_name,job:jobs(id,title,company),application_messages(body,created_at,sender_id)",
    )
    .order("created_at", { ascending: false })
    .order("created_at", { referencedTable: "application_messages", ascending: false })
    .limit(1, { referencedTable: "application_messages" })
    .limit(200);
  q = side === "employer" ? q.eq("job.posted_by", userId) : q.eq("applicant_id", userId);
  if (jobId) q = q.eq("job_id", jobId);
  const { data, error } = await q;
  if (error) {
    console.error("threads lookup failed", error.message);
    return [];
  }
  const rows = (data ?? []) as unknown as Row[];
  return rows
    .map((r) => {
      const m = r.application_messages?.[0];
      return {
        id: r.id,
        status: r.status,
        created_at: r.created_at,
        full_name: r.full_name,
        job: r.job,
        last: m ? { body: m.body, created_at: m.created_at, mine: m.sender_id === userId } : null,
      };
    })
    .sort((a, b) => Date.parse(b.last?.created_at || b.created_at) - Date.parse(a.last?.created_at || a.created_at));
}

export async function getThread(id: number): Promise<Thread | null> {
  if (!Number.isInteger(id) || id <= 0) return null;
  const db = await supabaseForUser();
  if (!db) return null;
  const { data, error } = await db
    .from("job_applications")
    .select(
      "id,status,created_at,full_name,email,phone,note,resume_name,applicant_id,job:jobs(id,title,company,posted_by)," +
        "messages:application_messages(id,body,created_at,sender_id)",
    )
    .eq("id", id)
    .order("created_at", { referencedTable: "application_messages", ascending: true })
    .maybeSingle();
  if (error) {
    console.error("thread lookup failed", error.message);
    return null;
  }
  return (data as unknown as Thread) ?? null;
}

const timeFmt = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", hour: "numeric", minute: "2-digit", timeZone: "America/New_York" });
const dayFmt = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", timeZone: "America/New_York" });

export function when(iso: string, withTime = false): string {
  return (withTime ? timeFmt : dayFmt).format(new Date(iso));
}
