"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getViewer, loginHref, safeNext } from "@/lib/auth";
import { recordEvent } from "@/lib/track";
import { supabaseForUser } from "@/lib/supabase/server";

async function requireViewer(next: string, reason?: "save") {
  const viewer = await getViewer();
  if (!viewer) redirect(loginHref(next, reason));
  const db = await supabaseForUser();
  return { viewer, db: db! };
}

// ----------------------------------------------------------------------------- saved jobs

export async function toggleSavedJob(form: FormData): Promise<void> {
  const jobId = Number(form.get("job_id"));
  const back = safeNext(form.get("back"), `/jobs/${jobId}`);
  const { viewer, db } = await requireViewer(back, "save");
  if (!Number.isInteger(jobId) || jobId <= 0) return;
  if (form.get("saved") === "1") {
    await db.from("saved_jobs").delete().eq("user_id", viewer.id).eq("job_id", jobId);
  } else {
    const { error } = await db.from("saved_jobs").upsert({ user_id: viewer.id, job_id: jobId }, { ignoreDuplicates: true });
    if (error) console.error("save job failed", error.message);
    else await recordEvent({ type: "save_job", job_id: jobId, path: back });
  }
  revalidatePath("/", "layout");
}

// ----------------------------------------------------------------------------- applications

const STATUSES = new Set(["started", "applied", "interviewing", "offer", "not_selected", "withdrawn"]);

export async function updateApplication(form: FormData): Promise<void> {
  const { viewer, db } = await requireViewer("/profile");
  const jobId = Number(form.get("job_id"));
  const status = String(form.get("status") || "");
  if (form.get("remove") === "1") {
    await db.from("applications").delete().eq("user_id", viewer.id).eq("job_id", jobId);
  } else if (STATUSES.has(status)) {
    await db
      .from("applications")
      .update({ status, updated_at: new Date().toISOString() })
      .eq("user_id", viewer.id)
      .eq("job_id", jobId);
  }
  revalidatePath("/profile");
}

// ----------------------------------------------------------------------------- profile

export type FormState = { ok: boolean; message: string } | null;

export async function saveProfile(_prev: FormState, form: FormData): Promise<FormState> {
  const { viewer, db } = await requireViewer("/profile");
  const field = (name: string) => String(form.get(name) || "").trim().slice(0, 120) || null;
  const { error } = await db.from("profiles").upsert({
    id: viewer.id,
    full_name: field("full_name"),
    current_job: field("current_job"),
    location: field("location"),
    updated_at: new Date().toISOString(),
  });
  if (error) {
    console.error("profile save failed", error.message);
    return { ok: false, message: "Couldn't save your profile. Please try again." };
  }
  revalidatePath("/", "layout");
  return { ok: true, message: "Saved." };
}

const RESUME_TYPES: Record<string, string> = {
  "application/pdf": "pdf",
  "application/msword": "doc",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
};
const MAX_RESUME_BYTES = 4 * 1024 * 1024;

export async function uploadResume(_prev: FormState, form: FormData): Promise<FormState> {
  const { viewer, db } = await requireViewer("/profile");
  const file = form.get("resume");
  if (!(file instanceof File) || file.size === 0) return { ok: false, message: "Choose a file to upload." };
  const ext = RESUME_TYPES[file.type];
  if (!ext) return { ok: false, message: "Please upload a PDF or Word document." };
  if (file.size > MAX_RESUME_BYTES) return { ok: false, message: "That file is over 4 MB. Please upload a smaller one." };

  const { data: current } = await db.from("profiles").select("resume_path").eq("id", viewer.id).maybeSingle();
  const path = `${viewer.id}/resume-${Date.now()}.${ext}`;
  const { error } = await db.storage.from("resumes").upload(path, file, { contentType: file.type, upsert: false });
  if (error) {
    console.error("resume upload failed", error.message);
    return { ok: false, message: "Upload failed. Please try again." };
  }
  const { error: saveError } = await db.from("profiles").upsert({
    id: viewer.id,
    resume_path: path,
    resume_name: file.name.slice(0, 200),
    resume_uploaded_at: new Date().toISOString(),
    updated_at: new Date().toISOString(),
  });
  if (saveError) {
    await db.storage.from("resumes").remove([path]);
    return { ok: false, message: "Upload failed. Please try again." };
  }
  if (current?.resume_path) await db.storage.from("resumes").remove([current.resume_path]);
  revalidatePath("/profile");
  return { ok: true, message: "Resume uploaded." };
}

export async function deleteResume(): Promise<void> {
  const { viewer, db } = await requireViewer("/profile");
  const { data } = await db.from("profiles").select("resume_path").eq("id", viewer.id).maybeSingle();
  if (data?.resume_path) await db.storage.from("resumes").remove([data.resume_path]);
  await db
    .from("profiles")
    .update({ resume_path: null, resume_name: null, resume_uploaded_at: null, updated_at: new Date().toISOString() })
    .eq("id", viewer.id);
  revalidatePath("/profile");
}

export async function deleteAccount(form: FormData): Promise<void> {
  const { viewer, db } = await requireViewer("/profile");
  if (String(form.get("confirm") || "").trim().toUpperCase() !== "DELETE") redirect("/profile?confirm=1#delete");
  const { data: files } = await db.storage.from("resumes").list(viewer.id);
  if (files?.length) await db.storage.from("resumes").remove(files.map((f) => `${viewer.id}/${f.name}`));
  // resumes sent with applications on JobsMoat
  const { data: sent } = await db.from("job_applications").select("id").eq("applicant_id", viewer.id).limit(1000);
  for (const app of sent ?? []) {
    const { data: appFiles } = await db.storage.from("applications").list(String(app.id));
    if (appFiles?.length) await db.storage.from("applications").remove(appFiles.map((f) => `${app.id}/${f.name}`));
  }
  const { error } = await db.rpc("delete_my_account");
  if (error) {
    console.error("account delete failed", error.message);
    redirect("/profile?delete_error=1#delete");
  }
  await db.auth.signOut();
  redirect("/?account_deleted=1");
}

// ----------------------------------------------------------------------------- not interested

export async function hideJob(form: FormData): Promise<void> {
  const jobId = Number(form.get("job_id"));
  const back = safeNext(form.get("back"), "/");
  const { viewer, db } = await requireViewer(back);
  if (!Number.isInteger(jobId) || jobId <= 0) return;
  if (form.get("undo") === "1") {
    await db.from("hidden_jobs").delete().eq("user_id", viewer.id).eq("job_id", jobId);
  } else {
    const { error } = await db.from("hidden_jobs").upsert({ user_id: viewer.id, job_id: jobId }, { ignoreDuplicates: true });
    if (error) console.error("hide job failed", error.message);
  }
  revalidatePath("/", "layout");
  // after hiding, drop the job from the URL so the next one shows
  if (form.get("undo") !== "1") redirect(back.replace(/([?&])job=\d+&?/, "$1").replace(/[?&]$/, ""));
}

// ----------------------------------------------------------------------------- pay and commute

export async function savePreferences(_prev: FormState, form: FormData): Promise<FormState> {
  const back = safeNext(form.get("back"), "/");
  const { viewer, db } = await requireViewer(back);
  const rawPay = String(form.get("desired_pay") || "").replace(/[$,\s]/g, "");
  const pay = rawPay ? Number(rawPay) : null;
  const period = String(form.get("desired_pay_period") || "year");
  const commute = String(form.get("commute_from") || "").trim().slice(0, 120) || null;
  if (pay !== null && (!Number.isFinite(pay) || pay <= 0 || pay > 5_000_000)) {
    return { ok: false, message: "Enter pay as a number, like 25 or 65000." };
  }
  if (!["hour", "year"].includes(period)) return { ok: false, message: "Choose per hour or per year." };
  const { error } = await db.from("profiles").upsert({
    id: viewer.id,
    desired_pay: pay,
    desired_pay_period: pay === null ? null : period,
    commute_from: commute,
    updated_at: new Date().toISOString(),
  });
  if (error) {
    console.error("preferences save failed", error.message);
    return { ok: false, message: "Couldn't save. Please try again." };
  }
  revalidatePath("/", "layout");
  return { ok: true, message: "Saved. Your job list is updated." };
}

// ----------------------------------------------------------------------------- consent choices

export async function saveConsents(_prev: FormState, form: FormData): Promise<FormState> {
  const { viewer, db } = await requireViewer("/profile");
  const { CONSENT_CHECKINS, CONSENT_RESEARCH } = await import("@/lib/consent");
  const { data: before } = await db.from("profiles").select("consent_checkins,consent_research").eq("id", viewer.id).maybeSingle();
  const checkins = form.get("consent_checkins") === "on";
  const research = form.get("consent_research") === "on";
  const now = new Date().toISOString();
  const { error } = await db.from("profiles").upsert({
    id: viewer.id,
    consent_checkins: checkins,
    consent_checkins_at: checkins ? now : null,
    consent_research: research,
    consent_research_at: research ? now : null,
    updated_at: now,
  });
  if (error) {
    console.error("consent save failed", error.message);
    return { ok: false, message: "Couldn't save. Please try again." };
  }
  const changes = [];
  if (Boolean(before?.consent_checkins) !== checkins) changes.push({ user_id: viewer.id, consent: "checkins", granted: checkins, wording: CONSENT_CHECKINS });
  if (Boolean(before?.consent_research) !== research) changes.push({ user_id: viewer.id, consent: "research", granted: research, wording: CONSENT_RESEARCH });
  if (changes.length) await db.from("consent_log").insert(changes);
  revalidatePath("/profile");
  return { ok: true, message: "Saved." };
}
