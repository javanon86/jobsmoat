import { NextResponse, type NextRequest } from "next/server";
import { getViewer, loginHref } from "@/lib/auth";
import { supabaseForUser } from "@/lib/supabase/server";

// Opens your own resume through a short-lived private link.
export async function GET(request: NextRequest) {
  const viewer = await getViewer();
  if (!viewer) return NextResponse.redirect(new URL(loginHref("/profile"), request.url));
  const db = (await supabaseForUser())!;
  const { data: profile } = await db.from("profiles").select("resume_path").eq("id", viewer.id).maybeSingle();
  if (!profile?.resume_path) return NextResponse.redirect(new URL("/profile", request.url));
  const { data, error } = await db.storage.from("resumes").createSignedUrl(profile.resume_path, 60);
  if (error || !data) return NextResponse.redirect(new URL("/profile?resume_error=1", request.url));
  return NextResponse.redirect(data.signedUrl);
}
