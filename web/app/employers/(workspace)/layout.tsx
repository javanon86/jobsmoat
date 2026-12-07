import type { Metadata } from "next";
import Rail from "@/components/employer/Rail";
import { requireEmployer } from "@/lib/employer";

export const metadata: Metadata = { title: "Employer dashboard · JobsMoat", robots: { index: false } };
export const dynamic = "force-dynamic";

export default async function WorkspaceLayout({ children }: { children: React.ReactNode }) {
  const { viewer, db } = await requireEmployer("/employers/jobs");
  const { count } = await db
    .from("job_applications")
    .select("id, job:jobs!inner(posted_by)", { count: "exact", head: true })
    .eq("job.posted_by", viewer.id)
    .eq("status", "new");
  return (
    <div className="workspace">
      <Rail newCandidates={count ?? 0} />
      <div className="workspace-main">{children}</div>
    </div>
  );
}
