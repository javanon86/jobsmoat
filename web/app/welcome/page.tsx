import type { Metadata } from "next";
import { redirect } from "next/navigation";
import { getViewer, loginHref, safeNext } from "@/lib/auth";
import { supabaseForUser } from "@/lib/supabase/server";
import WelcomeForm from "./WelcomeForm";

export const metadata: Metadata = { title: "Welcome · JobsMoat", robots: { index: false } };
export const dynamic = "force-dynamic";

type Props = { searchParams: Promise<Record<string, string | undefined>> };

export default async function WelcomePage({ searchParams }: Props) {
  const next = safeNext((await searchParams).next, "/");
  const viewer = await getViewer();
  if (!viewer) redirect(loginHref("/welcome"));
  const db = (await supabaseForUser())!;
  const { data } = await db.from("profiles").select("current_job,location").eq("id", viewer.id).maybeSingle();
  return (
    <div className="welcome-page">
      <article className="auth-card welcome-card">
        <p className="step-label">Almost done</p>
        <h1>Welcome to JobsMoat</h1>
        <p className="auth-lead">Three quick questions so we can show jobs that fit. Everything here is optional.</p>
        <WelcomeForm next={next} job={data?.current_job ?? ""} location={data?.location ?? ""} />
      </article>
    </div>
  );
}
