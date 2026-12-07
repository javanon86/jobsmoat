import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import { getViewer } from "@/lib/auth";
import { getMyCompany } from "@/lib/employer";
import EmployerSignupForm from "./SignupForm";

export const metadata: Metadata = { title: "Create an employer account · JobsMoat", robots: { index: false } };
export const dynamic = "force-dynamic";

export default async function EmployerSignupPage() {
  const viewer = await getViewer();
  if (viewer && (await getMyCompany(viewer))) redirect("/employers/jobs");
  const next = encodeURIComponent("/employers/signup");

  return (
    <div className="employer-signup">
      <article className="auth-card employer-card">
        <p className="step-label">Step {viewer ? "2" : "1"} of 2</p>
        <h1>Create an employer account</h1>
        {viewer ? (
          <>
            <p className="auth-lead">
              Signed in as <strong>{viewer.email}</strong>. Tell us about your company.
            </p>
            <EmployerSignupForm />
          </>
        ) : (
          <>
            <p className="auth-lead">First, sign in or create your free JobsMoat login. Then add your company.</p>
            <div className="form-stack">
              <Link href={`/login?mode=signup&for=employer&next=${next}`} className="button button-primary">
                Create a login
              </Link>
              <Link href={`/login?for=employer&next=${next}`} className="button button-outline">
                I already have a login
              </Link>
            </div>
          </>
        )}
        <p className="seeker-switch">
          <Link href="/" className="text-link">
            I&apos;m looking for a job →
          </Link>
        </p>
      </article>
      <p className="muted small employer-legal">
        By creating an employer account you agree to our <Link href="/terms">Terms of Use</Link>. Every job must be a real opening in New York
        with a pay range, as New York law requires.
      </p>
    </div>
  );
}
