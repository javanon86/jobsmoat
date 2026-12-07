import type { Metadata } from "next";
import { notFound } from "next/navigation";
import JobDetail from "@/components/JobDetail";
import { getJob } from "@/lib/jobs";
import Track from "@/components/Track";
import { getViewer, isJobSaved } from "@/lib/auth";

type Props = { params: Promise<{ id: string }> };

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const job = await getJob(Number((await params).id));
  if (!job) return { title: "Job not found · JobsMoat" };
  return {
    title: `${job.title}${job.company ? ` at ${job.company}` : ""} · JobsMoat`,
    description: `Moat Score ${job.moat_score}/100. ${job.moat_reasons?.[0] ?? ""}`,
  };
}

export default async function JobPage({ params }: Props) {
  const job = await getJob(Number((await params).id));
  if (!job) notFound();
  const viewer = await getViewer();
  const saved = await isJobSaved(viewer, job.id);
  return (
    <div className="single-job">
      <Track type="job_view" job_id={job.id} moat_score={job.moat_score} />
      <JobDetail job={job} backHref="/" signedIn={Boolean(viewer)} saved={saved} returnPath={`/jobs/${job.id}`} />
    </div>
  );
}
