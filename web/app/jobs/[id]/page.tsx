import type { Metadata } from "next";
import { notFound } from "next/navigation";
import JobDetail from "@/components/JobDetail";
import { getJob } from "@/lib/jobs";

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
  return (
    <div className="single-job">
      <JobDetail job={job} backHref="/" />
    </div>
  );
}
