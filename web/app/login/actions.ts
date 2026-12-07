"use server";

import { redirect } from "next/navigation";
import { safeNext, siteOrigin } from "@/lib/auth";
import { supabaseForUser } from "@/lib/supabase/server";

export type EmailLinkState = { ok: boolean; message: string; email?: string } | null;

const EMAIL = /^[^@\s]+@[^@\s]+\.[^@\s]+$/;

async function callbackUrl(next: string): Promise<string> {
  return `${await siteOrigin()}/auth/callback?next=${encodeURIComponent(next)}`;
}

export async function signInWithGoogle(form: FormData): Promise<void> {
  const next = safeNext(form.get("next"));
  const db = await supabaseForUser();
  if (!db) redirect(`/login?error=setup&next=${encodeURIComponent(next)}`);
  const { data, error } = await db.auth.signInWithOAuth({
    provider: "google",
    options: { redirectTo: await callbackUrl(next) },
  });
  if (error || !data.url) {
    console.error("google sign-in failed", error?.message);
    redirect(`/login?error=google&next=${encodeURIComponent(next)}`);
  }
  redirect(data.url);
}

export async function sendEmailLink(_prev: EmailLinkState, form: FormData): Promise<EmailLinkState> {
  // Bots fill in every field; people never see this one.
  if (String(form.get("website") || "")) return { ok: true, message: "Check your email for a sign-in link." };
  const email = String(form.get("email") || "").trim().toLowerCase().slice(0, 200);
  if (!EMAIL.test(email)) return { ok: false, message: "Please enter a valid email address." };
  const db = await supabaseForUser();
  if (!db) return { ok: false, message: "Sign-in isn't set up yet. Please try again soon." };
  const { error } = await db.auth.signInWithOtp({
    email,
    options: { emailRedirectTo: await callbackUrl(safeNext(form.get("next"))), shouldCreateUser: true },
  });
  if (error) {
    console.error("email link failed", error.status, error.message);
    const busy = error.status === 429 || /rate limit/i.test(error.message);
    return {
      ok: false,
      message: busy
        ? "Too many sign-in emails right now. Please wait a minute and try again."
        : "We couldn't send the email. Please check the address and try again.",
    };
  }
  return { ok: true, email, message: `We sent a sign-in link to ${email}. Open it on this device to continue.` };
}

export async function signOut(): Promise<void> {
  const db = await supabaseForUser();
  await db?.auth.signOut();
  redirect("/");
}
