import { recordEvent } from "@/lib/track";
import { NextResponse, type NextRequest } from "next/server";
import { getViewer, loginHref } from "@/lib/auth";
import { getJob } from "@/lib/jobs";
import { supabaseForUser } from "@/lib/supabase/server";

// Apply: requires sign-in, records the job in the person's Applied list, then opens the posting.
export async function GET(request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  const job = await getJob(id);
  if (!job) return NextResponse.redirect(new URL("/?missing=1", request.url));

  // Jobs posted on JobsMoat are applied to here, not on another site
  if (job.source === "jobsmoat") return NextResponse.redirect(new URL(`/jobs/${id}/apply`, request.url));

  const viewer = await getViewer();
  if (!viewer) return NextResponse.redirect(new URL(loginHref(`/apply/${id}`, "apply"), request.url));
  // counted once, as the person leaves for the employer's application
  await recordEvent({ type: "apply_click", job_id: id, moat_score: job.moat_score, path: `/apply/${id}` });

  const db = await supabaseForUser();
  const { error } = await db!
    .from("applications")
    .upsert({ user_id: viewer.id, job_id: id }, { onConflict: "user_id,job_id", ignoreDuplicates: true });
  if (error) console.error("could not record application", error.message);

  return NextResponse.redirect(job.url);
}
