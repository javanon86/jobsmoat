"use server";

import { supabase } from "@/lib/jobs";

export type SignupState = { ok: boolean; message: string } | null;

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

export async function signupForAlerts(_prev: SignupState, form: FormData): Promise<SignupState> {
  // Bots fill in every field; people never see this one.
  if (String(form.get("website") || "")) return { ok: true, message: "Thanks! You're on the list." };

  const email = String(form.get("email") || "").trim().toLowerCase().slice(0, 200);
  if (!EMAIL.test(email)) return { ok: false, message: "Please enter a valid email address." };

  const db = supabase();
  if (!db) return { ok: false, message: "Email alerts turn on once the database is connected." };

  const score = Number(form.get("score"));
  const { error } = await db.from("alert_signups").insert({
    email,
    job_title: String(form.get("job") || "").slice(0, 120) || null,
    location: String(form.get("l") || "").slice(0, 120) || null,
    current_score: Number.isFinite(score) ? score : null,
  });
  if (error && error.code !== "23505") {
    console.error("alert signup failed", error.message);
    return { ok: false, message: "Something went wrong. Please try again." };
  }
  return { ok: true, message: "You're in! We'll email you new high-scoring jobs near you." };
}
