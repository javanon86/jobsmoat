import { NextResponse, type NextRequest } from "next/server";
import { getViewer, loginHref } from "@/lib/auth";
import { supabaseForUser } from "@/lib/supabase/server";

// Opens an applicant's resume through a short-lived private link. Storage rules allow only the
// applicant and the employer who posted the job.
export async function GET(request: NextRequest, { params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  const viewer = await getViewer();
  if (!viewer) return NextResponse.redirect(new URL(loginHref("/employers/candidates"), request.url));
  if (!Number.isInteger(id) || id <= 0) return NextResponse.redirect(new URL("/employers/candidates", request.url));
  const db = (await supabaseForUser())!;
  const { data: files } = await db.storage.from("applications").list(String(id), { limit: 5 });
  const file = files?.find((f) => f.name.startsWith("resume."));
  if (!file) return NextResponse.redirect(new URL("/employers/candidates?resume=missing", request.url));
  const { data, error } = await db.storage.from("applications").createSignedUrl(`${id}/${file.name}`, 60);
  if (error || !data) return NextResponse.redirect(new URL("/employers/candidates?resume=missing", request.url));
  return NextResponse.redirect(data.signedUrl);
}
