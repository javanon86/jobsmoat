"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getViewer, loginHref } from "@/lib/auth";
import { CANDIDATE_STATUS, getMyCompany, requireEmployer } from "@/lib/employer";
import { scoreYourJob } from "@/lib/occupations";
import { supabaseForUser } from "@/lib/supabase/server";

export type FormState = { ok: boolean; message: string; fields?: Record<string, string> } | null;

const text = (form: FormData, name: string, max = 120) => String(form.get(name) || "").trim().slice(0, max);

function cleanWebsite(value: string): string | null {
  if (!value) return null;
  const url = /^https?:\/\//i.test(value) ? value : `https://${value}`;
  try {
    const u = new URL(url);
    return u.hostname.includes(".") ? u.toString().slice(0, 200) : null;
  } catch {
    return null;
  }
}

// ----------------------------------------------------------------------------- company

export async function createCompany(_prev: FormState, form: FormData): Promise<FormState> {
  const viewer = await getViewer();
  if (!viewer) redirect(loginHref("/employers/signup"));
  const db = (await supabaseForUser())!;
  const fields = {
    name: text(form, "name"),
    website: text(form, "website", 200),
    first: text(form, "first_name", 60),
    last: text(form, "last_name", 60),
    phone: text(form, "phone", 30),
    heard: text(form, "heard_about", 60),
  };
  if (!fields.name || !fields.first || !fields.last) {
    return { ok: false, message: "Please fill in your company name and your name.", fields };
  }
  if (fields.website && !cleanWebsite(fields.website)) {
    return { ok: false, message: "That website doesn't look right. Try something like acmeplumbing.com.", fields };
  }
  if (fields.phone && !/^[0-9+().\-\s]{7,30}$/.test(fields.phone)) {
    return { ok: false, message: "Please enter a phone number with digits only.", fields };
  }
  if (!(await getMyCompany(viewer))) {
    const { error } = await db.from("companies").insert({
      owner_id: viewer.id,
      name: fields.name,
      website: cleanWebsite(fields.website),
      contact_first_name: fields.first,
      contact_last_name: fields.last,
      phone: fields.phone || null,
      heard_about: fields.heard || null,
    });
    if (error) {
      console.error("create company failed", error.message);
      return { ok: false, message: "Couldn't create your employer account. Please try again.", fields };
    }
  }
  revalidatePath("/", "layout");
  redirect("/employers/jobs/new?welcome=1");
}

export async function updateCompany(_prev: FormState, form: FormData): Promise<FormState> {
  const { company, db } = await requireEmployer("/employers/company");
  const website = text(form, "website", 200);
  if (website && !cleanWebsite(website)) return { ok: false, message: "That website doesn't look right." };
  const name = text(form, "name");
  const first = text(form, "first_name", 60);
  const last = text(form, "last_name", 60);
  if (!name || !first || !last) return { ok: false, message: "Company name and your name are required." };
  const { error } = await db
    .from("companies")
    .update({
      name,
      website: cleanWebsite(website),
      contact_first_name: first,
      contact_last_name: last,
      phone: text(form, "phone", 30) || null,
      city: text(form, "city", 80) || null,
      about: text(form, "about", 2000) || null,
      updated_at: new Date().toISOString(),
    })
    .eq("id", company.id);
  if (error) {
    console.error("update company failed", error.message);
    return { ok: false, message: "Couldn't save. Please try again." };
  }
  revalidatePath("/employers", "layout");
  return { ok: true, message: "Saved." };
}

// ----------------------------------------------------------------------------- job posts

const WORKPLACES = new Set(["onsite", "hybrid", "remote"]);
const TYPES = new Set(["full_time", "part_time", "contract", "temporary", "internship"]);
const PERIODS = new Set(["hour", "year"]);
const PLANS = new Set(["free", "standard", "premium"]);

function money(value: string): number | null {
  const n = Number(value.replace(/[$,\s]/g, ""));
  return Number.isFinite(n) && n > 0 ? Math.round(n * 100) / 100 : null;
}

export async function savePost(_prev: FormState, form: FormData): Promise<FormState> {
  const id = Number(form.get("id")) || null;
  const { viewer, company, db } = await requireEmployer(id ? `/employers/jobs/${id}/edit` : "/employers/jobs/new");
  const fields = {
    title: text(form, "title", 120),
    city: text(form, "city", 80).replace(/,\s*(ny|new york)$/i, ""),
    workplace: text(form, "workplace_type", 10),
    type: text(form, "employment_type", 20),
    pay_min: text(form, "salary_min", 12),
    pay_max: text(form, "salary_max", 12),
    period: text(form, "salary_period", 10),
    description: String(form.get("description") || "").trim().slice(0, 10000),
    plan: text(form, "sponsor_plan", 10) || "free",
  };
  const fail = (message: string): FormState => ({ ok: false, message, fields });

  if (fields.title.length < 3) return fail("Add a job title.");
  if (!fields.city) return fail("Add the city or town in New York where the work is.");
  if (!WORKPLACES.has(fields.workplace)) return fail("Choose on-site, hybrid or remote.");
  if (!TYPES.has(fields.type)) return fail("Choose a job type.");
  const lo = money(fields.pay_min);
  const hi = money(fields.pay_max) ?? lo;
  if (!lo || !PERIODS.has(fields.period)) {
    return fail("New York law requires a pay range on every job ad. Add the lowest and highest pay.");
  }
  if (hi! < lo) return fail("The highest pay can't be lower than the lowest pay.");
  if (fields.period === "hour" && lo < 15.5) return fail("That's below New York's minimum wage. Check the hourly pay.");
  if (fields.period === "year" && lo < 20000) return fail("Check the yearly pay. It looks too low for a full year.");
  if (fields.description.length < 80) return fail("Describe the job in at least a few sentences (80 characters or more).");
  if (!PLANS.has(fields.plan)) return fail("Choose a plan.");

  const row = {
    title: fields.title,
    city: fields.city,
    state: "NY",
    country: "US",
    location_text: `${fields.city}, NY`,
    workplace_type: fields.workplace,
    employment_type: fields.type,
    salary_min: lo,
    salary_max: hi,
    salary_period: fields.period,
    salary_currency: "USD",
    description: fields.description,
    description_snippet: fields.description.replace(/\s+/g, " ").slice(0, 300),
    sponsor_plan: fields.plan,
  };

  if (id) {
    const { error } = await db.from("jobs").update(row).eq("id", id).eq("posted_by", viewer.id);
    if (error) {
      console.error("update post failed", error.message);
      return fail("Couldn't save your changes. Please try again.");
    }
  } else {
    const { error } = await db.from("jobs").insert({
      ...row,
      source: "jobsmoat",
      dedupe_key: `jobsmoat:${crypto.randomUUID()}`,
      url: "https://jobsmoat.com",
      company: company.name,
      company_id: company.id,
      posted_by: viewer.id,
    });
    if (error) {
      console.error("create post failed", error.message);
      return fail("Couldn't post your job. Please try again.");
    }
  }
  revalidatePath("/employers", "layout");
  redirect(id ? `/employers/jobs?saved=${id}` : "/employers/jobs?posted=1");
}

export async function setPostOpen(form: FormData): Promise<void> {
  const { viewer, db } = await requireEmployer("/employers/jobs");
  const id = Number(form.get("id"));
  const open = form.get("open") === "1";
  const { error } = await db.from("jobs").update({ is_active: open }).eq("id", id).eq("posted_by", viewer.id);
  if (error) console.error("open/close post failed", error.message);
  revalidatePath("/employers", "layout");
}

/** Moat Score preview while the employer types a title (the published score comes from the collector). */
export async function previewMoat(title: string) {
  const t = String(title || "").trim().slice(0, 120);
  if (t.length < 3) return null;
  const job = scoreYourJob(t);
  return {
    score: job.score,
    band: job.band,
    occupation: job.occupation?.display_title ?? null,
    reasons: job.reasons.slice(0, 2),
  };
}

// ----------------------------------------------------------------------------- candidates

export async function setCandidateStatus(form: FormData): Promise<void> {
  const { db } = await requireEmployer("/employers/candidates");
  const id = Number(form.get("id"));
  const status = String(form.get("status") || "");
  if (!CANDIDATE_STATUS[status] || status === "withdrawn") return;
  const { error } = await db
    .from("job_applications")
    .update({ status, updated_at: new Date().toISOString() })
    .eq("id", id)
    .neq("status", "withdrawn");
  if (error) console.error("candidate status failed", error.message);
  revalidatePath("/employers", "layout");
}
