"use server";

import { redirect } from "next/navigation";
import { afterSignIn, safeNext, siteOrigin } from "@/lib/auth";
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
  return { ok: true, email, message: `We sent a link to ${email}. Tap it to finish signing in.` };
}

// ----------------------------------------------------------------------------- email + password

export type AuthState = { ok: boolean; message: string } | null;

const MIN_PASSWORD = 8;

function readCredentials(form: FormData) {
  return {
    email: String(form.get("email") || "").trim().toLowerCase().slice(0, 200),
    password: String(form.get("password") || ""),
    next: safeNext(form.get("next")),
  };
}

export async function signUpWithPassword(_prev: AuthState, form: FormData): Promise<AuthState> {
  if (String(form.get("website") || "")) return { ok: true, message: "Check your email to confirm your account." };
  const { email, password, next } = readCredentials(form);
  if (!EMAIL.test(email)) return { ok: false, message: "Please enter a valid email address." };
  if (password.length < MIN_PASSWORD) return { ok: false, message: `Use at least ${MIN_PASSWORD} characters for your password.` };
  const db = await supabaseForUser();
  if (!db) return { ok: false, message: "Sign-up isn't set up yet. Please try again soon." };

  const { data, error } = await db.auth.signUp({ email, password, options: { emailRedirectTo: await callbackUrl(next) } });
  if (error) {
    console.error("sign-up failed", error.status, error.message);
    if (/already registered|already exists/i.test(error.message)) {
      return { ok: false, message: "An account with this email already exists. Log in instead." };
    }
    if (/password/i.test(error.message)) return { ok: false, message: "Please choose a stronger password." };
    if (error.status === 429) return { ok: false, message: "Too many tries right now. Please wait a minute and try again." };
    return { ok: false, message: "We couldn't create your account. Please try again." };
  }
  // Supabase hides whether an email is taken: an existing account comes back with no identities
  if (data.user && data.user.identities?.length === 0) {
    return { ok: false, message: "An account with this email already exists. Log in instead." };
  }
  if (data.session) redirect(await afterSignIn(next)); // email confirmation is turned off: signed in right away
  return { ok: true, message: `Almost done! We sent a confirmation link to ${email}. Tap it to finish creating your account.` };
}

export async function logInWithPassword(_prev: AuthState, form: FormData): Promise<AuthState> {
  const { email, password, next } = readCredentials(form);
  if (!EMAIL.test(email) || !password) return { ok: false, message: "Enter your email and password." };
  const db = await supabaseForUser();
  if (!db) return { ok: false, message: "Log-in isn't set up yet. Please try again soon." };
  const { error } = await db.auth.signInWithPassword({ email, password });
  if (error) {
    if (/not confirmed/i.test(error.message)) {
      return { ok: false, message: "Please confirm your email first. Check your inbox for the link we sent." };
    }
    if (error.status === 429) return { ok: false, message: "Too many tries. Please wait a minute and try again." };
    return { ok: false, message: "That email and password don't match. Try again or reset your password." };
  }
  redirect(await afterSignIn(next));
}

export async function sendPasswordReset(_prev: AuthState, form: FormData): Promise<AuthState> {
  const email = String(form.get("email") || "").trim().toLowerCase().slice(0, 200);
  if (!EMAIL.test(email)) return { ok: false, message: "Please enter a valid email address." };
  const db = await supabaseForUser();
  if (!db) return { ok: false, message: "Password reset isn't set up yet. Please try again soon." };
  const { error } = await db.auth.resetPasswordForEmail(email, { redirectTo: await callbackUrl("/login/reset") });
  if (error) {
    console.error("password reset failed", error.status, error.message);
    if (error.status === 429) return { ok: false, message: "Too many emails right now. Please wait a minute and try again." };
  }
  // same answer either way, so the form doesn't reveal who has an account
  return { ok: true, message: `If ${email} has a JobsMoat account, we sent a link to reset your password.` };
}

export async function setNewPassword(_prev: AuthState, form: FormData): Promise<AuthState> {
  const password = String(form.get("password") || "");
  if (password.length < MIN_PASSWORD) return { ok: false, message: `Use at least ${MIN_PASSWORD} characters.` };
  const db = await supabaseForUser();
  const { data } = (await db?.auth.getClaims()) ?? { data: null };
  if (!db || !data?.claims) return { ok: false, message: "Your reset link has expired. Please request a new one." };
  const { error } = await db.auth.updateUser({ password });
  if (error) {
    console.error("password update failed", error.message);
    return { ok: false, message: /different|same/i.test(error.message)
      ? "Please choose a password you haven't used here before."
      : "Couldn't update your password. Please try again." };
  }
  redirect("/profile?password=updated");
}

export async function signOut(): Promise<void> {
  const db = await supabaseForUser();
  await db?.auth.signOut();
  redirect("/");
}
