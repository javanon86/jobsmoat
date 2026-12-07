"use server";

import { revalidatePath } from "next/cache";
import { redirect } from "next/navigation";
import { getViewer, loginHref } from "@/lib/auth";
import { supabaseForUser } from "@/lib/supabase/server";
import { recordEvent } from "@/lib/track";

export type ApplyState = { ok: boolean; message: string } | null;

const TYPES: Record<string, string> = {
  "application/pdf": "pdf",
  "application/msword": "doc",
  "application/vnd.openxmlformats-officedocument.wordprocessingml.document": "docx",
};
const MAX_BYTES = 4 * 1024 * 1024;

/** Apply on JobsMoat to a job an employer posted here. The resume is copied into a private
 *  folder that only the applicant and that employer can open. */
export async function applyToJob(_prev: ApplyState, form: FormData): Promise<ApplyState> {
  const jobId = Number(form.get("job_id"));
  const viewer = await getViewer();
  if (!viewer) redirect(loginHref(`/jobs/${jobId}/apply`, "apply"));
  const db = (await supabaseForUser())!;

  const fullName = String(form.get("full_name") || "").trim().slice(0, 120);
  const email = String(form.get("email") || "").trim().slice(0, 200);
  const phone = String(form.get("phone") || "").trim().slice(0, 30) || null;
  const note = String(form.get("note") || "").trim().slice(0, 2000) || null;
  const choice = String(form.get("resume_choice") || "none");
  if (!fullName) return { ok: false, message: "Please add your name." };
  if (!/^\S+@\S+\.\S+$/.test(email)) return { ok: false, message: "Please add an email address the employer can reach." };

  // Work out the resume before saving anything, so a bad file doesn't leave a half-sent application
  let file: Blob | null = null;
  let fileName: string | null = null;
  let ext: string | null = null;
  if (choice === "upload") {
    const upload = form.get("resume");
    if (!(upload instanceof File) || upload.size === 0) return { ok: false, message: "Choose a resume file, or pick another option." };
    ext = TYPES[upload.type] ?? null;
    if (!ext) return { ok: false, message: "Please upload a PDF or Word document." };
    if (upload.size > MAX_BYTES) return { ok: false, message: "That file is over 4 MB." };
    file = upload;
    fileName = upload.name.slice(0, 200);
  } else if (choice === "saved") {
    const { data: profile } = await db.from("profiles").select("resume_path,resume_name").eq("id", viewer.id).maybeSingle();
    if (!profile?.resume_path) return { ok: false, message: "We couldn't find your saved resume. Upload one instead." };
    const { data, error } = await db.storage.from("resumes").download(profile.resume_path);
    if (error || !data) return { ok: false, message: "We couldn't open your saved resume. Upload one instead." };
    file = data;
    fileName = profile.resume_name || "resume";
    ext = profile.resume_path.split(".").pop() || "pdf";
  }

  const { data: app, error } = await db
    .from("job_applications")
    .insert({ job_id: jobId, applicant_id: viewer.id, full_name: fullName, email, phone, note, resume_name: fileName })
    .select("id")
    .single();
  if (error || !app) {
    if (error?.code === "23505") redirect(`/jobs/${jobId}/apply`);
    console.error("apply failed", error?.message);
    return { ok: false, message: "This job isn't taking applications right now, or something went wrong. Please try again." };
  }

  if (file && ext) {
    const contentType = Object.keys(TYPES).find((t) => TYPES[t] === ext) || "application/pdf";
    const { error: upErr } = await db.storage.from("applications").upload(`${app.id}/resume.${ext}`, file, { contentType });
    if (upErr) console.error("application resume upload failed", upErr.message);
  }

  await recordEvent({ type: "apply_submit", job_id: jobId, path: `/jobs/${jobId}/apply` });
  // Keep the person's own tracker in step
  await db.from("applications").upsert(
    { user_id: viewer.id, job_id: jobId, status: "applied", updated_at: new Date().toISOString() },
    { onConflict: "user_id,job_id" },
  );
  revalidatePath("/", "layout");
  redirect(`/jobs/${jobId}/apply?sent=1`);
}
