import type { Metadata } from "next";
import Link from "next/link";
import { safeNext } from "@/lib/auth";
import ForgotForm from "./ForgotForm";

export const metadata: Metadata = { title: "Reset your password · JobsMoat", robots: { index: false } };

type Props = { searchParams: Promise<Record<string, string | undefined>> };

export default async function ForgotPage({ searchParams }: Props) {
  const next = safeNext((await searchParams).next);
  return (
    <article className="auth-card">
      <h1>Reset your password</h1>
      <p className="auth-lead">Enter the email you signed up with and we&apos;ll send you a link to set a new password.</p>
      <ForgotForm />
      <p className="auth-switch">
        <Link href={`/login?next=${encodeURIComponent(next)}`}>Back to log in</Link>
      </p>
    </article>
  );
}
