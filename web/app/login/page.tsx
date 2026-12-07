import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { getViewer, safeNext } from "@/lib/auth";
import AuthForm from "./LoginForm";

export const metadata: Metadata = {
  title: "Create an account or log in · JobsMoat",
  robots: { index: false },
};

type Props = { searchParams: Promise<Record<string, string | undefined>> };

const ERRORS: Record<string, string> = {
  link: "That link didn't work. It may have expired or already been used. Please try again.",
  google: "Google sign-in didn't work. Please try again, or use your email.",
  denied: "Sign-in was cancelled.",
  setup: "Sign-in isn't set up yet. Please try again soon.",
};

export default async function LoginPage({ searchParams }: Props) {
  const params = await searchParams;
  const next = safeNext(params.next);
  if (await getViewer()) redirect(next);

  // Apply and Save start on "Create an account", like the big job sites
  const reason = params.reason === "apply" || params.reason === "save" ? params.reason : null;
  const mode = params.mode === "signup" || (reason && params.mode !== "login") ? "signup" : "login";
  const title =
    mode === "login"
      ? "Log in"
      : reason === "apply"
        ? "Create an account to apply"
        : reason === "save"
          ? "Create an account to save jobs"
          : "Create an account";
  const forEmployer = params.for === "employer" || next.startsWith("/employers");
  const lead = forEmployer
    ? mode === "login"
      ? "Log in to your employer account."
      : "Create your login, then add your company. Posting is free."
    : mode === "login"
      ? "Welcome back."
      : "Save jobs, track every application and keep your resume ready.";
  const error = params.error ? ERRORS[params.error] || ERRORS.link : null;

  return (
    <article className="auth-card">
      <p className="auth-pill">
        {forEmployer ? (
          <>
            <span aria-hidden="true">★</span> <strong>Hire</strong> for work AI can&apos;t replace
          </>
        ) : (
          <>
            <span aria-hidden="true">★</span> <strong>Find work</strong> where AI makes you more valuable
          </>
        )}
      </p>
      <h1>{title}</h1>
      <p className="auth-lead">{lead}</p>
      {error && (
        <p className="signup-error auth-error" role="alert">
          {error}
        </p>
      )}
      <AuthForm mode={mode} next={next} />
      <p className="login-legal">
        {mode === "signup" ? 'By clicking "Create account" or continuing with Google, you agree to our' : "By continuing, you agree to our"}{" "}
        <Link href="/terms">Terms of Use</Link> and <Link href="/privacy">Privacy Policy</Link>. We never sell your
        information.
      </p>
    </article>
  );
}
