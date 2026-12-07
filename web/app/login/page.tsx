import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { getViewer, safeNext } from "@/lib/auth";
import LoginForm from "./LoginForm";

export const metadata: Metadata = {
  title: "Sign in · JobsMoat",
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
  apply: { title: "Sign in to apply", lead: "Create a free account to apply and keep track of every job you apply to." },
  save: { title: "Sign in to save jobs", lead: "Create a free account to save jobs and come back to them anytime." },
  default: { title: "Sign in to JobsMoat", lead: "Save jobs, track your applications and keep your resume ready. It's free." },
};

export default async function LoginPage({ searchParams }: Props) {
  const params = await searchParams;
  const next = safeNext(params.next);
  if (await getViewer()) redirect(next);
  const copy = HEADINGS[params.reason === "apply" || params.reason === "save" ? params.reason : "default"];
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
      <LoginForm next={next} />
      <p className="login-legal">
        By continuing, you agree to our <Link href="/terms">Terms of Use</Link> and{" "}
        <Link href="/privacy">Privacy Policy</Link>. We&apos;ll never post or share anything without asking.
      </p>
    </article>
  );
}
