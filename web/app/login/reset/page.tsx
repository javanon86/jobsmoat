import type { Metadata } from "next";
import Link from "next/link";
import { getViewer } from "@/lib/auth";
import ResetForm from "./ResetForm";

export const metadata: Metadata = { title: "Set a new password · JobsMoat", robots: { index: false } };
export const dynamic = "force-dynamic";

export default async function ResetPage() {
  const viewer = await getViewer(); // the reset link signs you in for this step
  return (
    <article className="auth-card">
      <h1>Set a new password</h1>
      {viewer ? (
        <>
          <p className="auth-lead">For {viewer.email}</p>
          <ResetForm />
        </>
      ) : (
        <>
          <p className="auth-lead">This reset link has expired or was already used.</p>
          <p className="auth-switch">
            <Link href="/login/forgot">Send a new reset link</Link>
          </p>
        </>
      )}
    </article>
  );
}
