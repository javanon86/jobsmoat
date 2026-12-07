import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import MoatBadge from "@/components/MoatBadge";
import { getViewer, loginHref } from "@/lib/auth";
import { formatSalary, locationLine } from "@/lib/format";
import { getJob } from "@/lib/jobs";
import { supabaseForUser } from "@/lib/supabase/server";
import ApplyForm from "./ApplyForm";

export const metadata: Metadata = { title: "Apply · JobsMoat", robots: { index: false } };
export const dynamic = "force-dynamic";

type Props = { params: Promise<{ id: string }>; searchParams: Promise<Record<string, string | undefined>> };

const dateFmt = new Intl.DateTimeFormat("en-US", { month: "long", day: "numeric" });

export default async function ApplyPage({ params, searchParams }: Props) {
  const id = Number((await params).id);
  const sent = (await searchParams).sent === "1";
  const viewer = await getViewer();
  if (!viewer) redirect(loginHref(`/jobs/${id}/apply`, "apply"));
  const job = await getJob(id);
  if (!job) notFound();
  if (job.source !== "jobsmoat") redirect(`/apply/${id}`);

  const db = (await supabaseForUser())!;
  const [{ data: existing }, { data: profile }] = await Promise.all([
    db.from("job_applications").select("id,created_at,status").eq("job_id", id).eq("applicant_id", viewer.id).maybeSingle(),
    db.from("profiles").select("full_name,phone,resume_name").eq("id", viewer.id).maybeSingle(),
  ]);

  return (
    <div className="apply-page">
      <aside className="apply-job">
        <MoatBadge score={job.moat_score} band={job.moat_band} />
        <h1>{job.title}</h1>
        <p className="apply-company">{job.company}</p>
        <p className="muted">{[locationLine(job), formatSalary(job)].filter(Boolean).join(" · ")}</p>
        <Link href={`/jobs/${job.id}`} className="text-link">
          See the full job
        </Link>
      </aside>

      <section className="apply-card">
        {existing ? (
          <div className="apply-done" role="status">
            <p className="apply-done-title">{sent ? "Application sent" : "You've applied"}</p>
            <p>
              {sent
                ? `${job.company} has your application. You'll get their replies in Messages.`
                : `You applied on ${dateFmt.format(new Date(existing.created_at))}.`}
            </p>
            <div className="button-row">
              <Link href={`/messages/${existing.id}`} className="button button-primary">
                Message the employer
              </Link>
              <Link href="/" className="button button-secondary">
                Keep looking
              </Link>
            </div>
          </div>
        ) : (
          <>
            <h2>Apply on JobsMoat</h2>
            <p className="muted">Takes about a minute. Your details go only to {job.company}.</p>
            <ApplyForm
              jobId={job.id}
              name={profile?.full_name || ""}
              email={viewer.email || ""}
              phone={profile?.phone || ""}
              savedResume={profile?.resume_name || null}
            />
          </>
        )}
      </section>
    </div>
  );
}
