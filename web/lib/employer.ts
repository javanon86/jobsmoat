import "server-only";
import { redirect } from "next/navigation";
import { getViewer, loginHref, type Viewer } from "./auth";
import { supabaseForUser } from "./supabase/server";
import type { SupabaseClient } from "@supabase/supabase-js";

export type Company = {
  id: number;
  name: string;
  website: string | null;
  contact_first_name: string;
  contact_last_name: string;
  phone: string | null;
  heard_about: string | null;
  city: string | null;
  about: string | null;
};

export type Post = {
  id: number;
  title: string;
  city: string | null;
  location_text: string | null;
  region: string | null;
  workplace_type: string | null;
  employment_type: string | null;
  salary_min: number | null;
  salary_max: number | null;
  salary_period: string | null;
  description: string | null;
  is_active: boolean;
  review_status: "pending" | "approved" | "rejected";
  sponsor_plan: "free" | "standard" | "premium";
  sponsor_status: "none" | "requested" | "active";
  moat_score: number | null;
  moat_band: "strong" | "moderate" | "exposed" | null;
  soc_code: string | null;
  occupation_title: string | null;
  first_seen_at: string;
};

export const POST_FIELDS =
  "id,title,city,location_text,region,workplace_type,employment_type,salary_min,salary_max,salary_period,description," +
  "is_active,review_status,sponsor_plan,sponsor_status,moat_score,moat_band,soc_code,occupation_title,first_seen_at";

export const COMPANY_FIELDS = "id,name,website,contact_first_name,contact_last_name,phone,heard_about,city,about";

export type Application = {
  id: number;
  job_id: number;
  applicant_id: string;
  full_name: string;
  email: string;
  phone: string | null;
  note: string | null;
  resume_name: string | null;
  status: string;
  created_at: string;
  updated_at: string;
};

export const APPLICATION_FIELDS = "id,job_id,applicant_id,full_name,email,phone,note,resume_name,status,created_at,updated_at";

export { CANDIDATE_STATUS, PLAN_LABEL, postState } from "./employer-labels";

export async function getMyCompany(viewer: Viewer | null): Promise<Company | null> {
  if (!viewer) return null;
  const db = await supabaseForUser();
  if (!db) return null;
  const { data, error } = await db.from("companies").select(COMPANY_FIELDS).eq("owner_id", viewer.id).maybeSingle();
  if (error) {
    // employers.sql not applied yet, or the database is unreachable
    console.error("company lookup failed", error.message);
    return null;
  }
  return (data as Company) ?? null;
}

/** Signed-in employer with a company, or redirect to sign in / create the employer account. */
export async function requireEmployer(next: string): Promise<{ viewer: Viewer; company: Company; db: SupabaseClient }> {
  const viewer = await getViewer();
  if (!viewer) redirect(loginHref(next));
  const company = await getMyCompany(viewer);
  if (!company) redirect("/employers/signup");
  const db = (await supabaseForUser())!;
  return { viewer, company, db };
}
