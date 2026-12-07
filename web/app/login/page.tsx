import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { getViewer, safeNext } from "@/lib/auth";
import LoginForm from "./LoginForm";

export const metadata: Metadata = {
  title: "Sign up or log in · JobsMoat",
  robots: { index: false },
};

type Props = { searchParams: Promise<Record<string, string | undefined>> };

const ERRORS: Record<string, string> = {
  link: "That sign-in link didn't work. It may have expired or been opened in a different browser. Please try again.",
  google: "Google sign-in didn't work. Please try again, or use an email link.",
  denied: "Sign-in was cancelled.",
  setup: "Sign-in isn't set up yet. Please try again soon.",
};

const HEADINGS = {
  apply: { title: "Sign up or log in to apply", lead: "Create a free account to apply and keep track of every job you apply to." },
  save: { title: "Sign up or log in to save jobs", lead: "Create a free account to save jobs and come back to them anytime." },
  signup: { title: "Create your free account", lead: "Save jobs, track your applications and keep your resume ready." },
  default: { title: "Log in to JobsMoat", lead: "Welcome back. Pick how you signed up." },
};

export default async function LoginPage({ searchParams }: Props) {
  const params = await searchParams;
  const next = safeNext(params.next);
  if (await getViewer()) redirect(next);
  const mode = params.reason === "apply" || params.reason === "save" ? params.reason : params.mode === "signup" ? "signup" : "default";
  const copy = HEADINGS[mode];
  const error = params.error ? ERRORS[params.error] || ERRORS.link : null;

  return (
    <article className="login-card">
      <h1>{copy.title}</h1>
      <p className="lead">{copy.lead}</p>
      {error && (
        <p className="signup-error" role="alert">
          {error}
        </p>
      )}
      {mode === "default" ? (
        <p className="login-new">
          <strong>New here?</strong>{" "}
          <Link href={`/login?mode=signup&next=${encodeURIComponent(next)}`}>Create a free account</Link>. It takes a few
          seconds, with no password to remember.
        </p>
      ) : (
        <p className="login-new">
          No password needed. Your account is created the first time you continue. Already have one?{" "}
          <Link href={`/login?next=${encodeURIComponent(next)}`}>Log in</Link> the same way.
        </p>
      )}
      <LoginForm next={next} />
      <p className="login-legal">
        By continuing, you agree to our <Link href="/terms">Terms of Use</Link> and{" "}
        <Link href="/privacy">Privacy Policy</Link>. We&apos;ll never post or share anything without asking.
      </p>
    </article>
  );
}
