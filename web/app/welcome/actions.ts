"use server";

import { redirect } from "next/navigation";
import { getViewer, loginHref, safeNext } from "@/lib/auth";
import { CONSENT_CHECKINS, CONSENT_RESEARCH, SITUATIONS } from "@/lib/consent";
import { scoreYourJob } from "@/lib/occupations";
import { supabaseForUser } from "@/lib/supabase/server";
import { firstTouch, recordEvent } from "@/lib/track";

export type WelcomeState = { ok: boolean; message: string } | null;

const SITUATION_VALUES = new Set(SITUATIONS.map((s) => s.value));

/** Save the welcome answers and consent choices, then continue where the person was going. */
export async function saveWelcome(_prev: WelcomeState, form: FormData): Promise<WelcomeState> {
  const next = safeNext(form.get("next"), "/");
  const viewer = await getViewer();
  if (!viewer) redirect(loginHref("/welcome"));
  const db = (await supabaseForUser())!;

  const skip = form.get("skip") === "1";
  const situation = String(form.get("situation") || "");
  const job = String(form.get("leaving_job") || "").trim().slice(0, 120);
  const location = String(form.get("location") || "").trim().slice(0, 120);
  const checkins = !skip && form.get("consent_checkins") === "on";
  const research = !skip && form.get("consent_research") === "on";
  const now = new Date().toISOString();
  const scored = !skip && job.length >= 2 ? scoreYourJob(job) : null;

  const row: Record<string, unknown> = {
    id: viewer.id,
    onboarded_at: now,
    referred_by: await firstTouch(),
    updated_at: now,
  };
  if (!skip) {
    Object.assign(row, {
      job_situation: SITUATION_VALUES.has(situation) ? situation : null,
      consent_checkins: checkins,
      consent_checkins_at: checkins ? now : null,
      consent_research: research,
      consent_research_at: research ? now : null,
    });
    if (job) Object.assign(row, { current_job: job, leaving_soc_code: scored?.occupation?.code ?? null, leaving_moat_score: scored?.score ?? null });
    if (location) row.location = location;
  }
  const { error } = await db.from("profiles").upsert(row);
  if (error) {
    console.error("welcome save failed", error.message);
    return { ok: false, message: "Couldn't save your answers. Please try again." };
  }
  if (!skip) {
    const { error: logError } = await db.from("consent_log").insert([
      { user_id: viewer.id, consent: "checkins", granted: checkins, wording: CONSENT_CHECKINS },
      { user_id: viewer.id, consent: "research", granted: research, wording: CONSENT_RESEARCH },
    ]);
    if (logError) console.error("consent log failed", logError.message);
  }
  await recordEvent({ type: "signup", path: "/welcome", query: job || null, moat_score: scored?.score ?? null });
  redirect(next);
}
