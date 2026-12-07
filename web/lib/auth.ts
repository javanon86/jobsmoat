import "server-only";
import { headers } from "next/headers";
import { supabaseForUser } from "./supabase/server";

export type Viewer = { id: string; email: string | null };

/** The signed-in visitor, verified, or null. */
export async function getViewer(): Promise<Viewer | null> {
  const db = await supabaseForUser();
  if (!db) return null;
  const { data } = await db.auth.getClaims();
  const claims = data?.claims;
  if (!claims?.sub) return null;
  return { id: claims.sub, email: (claims.email as string | undefined) ?? null };
}

/** Only allow redirects back into this site ("/profile"), never to other sites. */
export function safeNext(value: unknown, fallback = "/profile"): string {
  const s = typeof value === "string" ? value.trim() : "";
  return s.startsWith("/") && !s.startsWith("//") && !s.startsWith("/\\") ? s : fallback;
}

export function loginHref(next: string, reason?: "apply" | "save"): string {
  const q = new URLSearchParams({ next });
  if (reason) q.set("reason", reason);
  return `/login?${q}`;
}

/** https://jobsmoat.com (or the preview / local address) for sign-in links. */
export async function siteOrigin(): Promise<string> {
  const h = await headers();
  const host = h.get("x-forwarded-host") || h.get("host") || "jobsmoat.com";
  const proto = h.get("x-forwarded-proto") || (host.startsWith("localhost") ? "http" : "https");
  return `${proto}://${host}`;
}

/** Whether the signed-in visitor has saved this job. */
export async function isJobSaved(viewer: Viewer | null, jobId: number): Promise<boolean> {
  if (!viewer) return false;
  const db = await supabaseForUser();
  const { data } = await db!.from("saved_jobs").select("job_id").eq("user_id", viewer.id).eq("job_id", jobId).maybeSingle();
  return Boolean(data);
}

/** The signed-in visitor's saved job title and location, used to pre-fill forms. */
export async function getMyProfile(
  viewer: Viewer | null,
): Promise<{ full_name: string | null; current_job: string | null; location: string | null } | null> {
  if (!viewer) return null;
  const db = await supabaseForUser();
  const { data } = await db!.from("profiles").select("full_name,current_job,location").eq("id", viewer.id).maybeSingle();
  return data ?? null;
}
