import { NextResponse, type NextRequest } from "next/server";
import { EVENT_TYPES, REF_COOKIE, SESSION_COOKIE, recordEvent, referrerDomain, type EventData } from "@/lib/track";

// Usage events from the browser (components/Track.tsx). Always answers 204.
export async function POST(request: NextRequest) {
  const res = new NextResponse(null, { status: 204 });
  let body: Partial<EventData> & { url?: string; ref_code?: string } = {};
  try {
    const text = await request.text();
    if (text.length > 4000) return res;
    body = JSON.parse(text);
  } catch {
    return res;
  }
  if (!body.type || !(EVENT_TYPES as readonly string[]).includes(body.type)) return res;

  let sid = request.cookies.get(SESSION_COOKIE)?.value;
  if (!sid) {
    sid = crypto.randomUUID();
    res.cookies.set(SESSION_COOKIE, sid, { httpOnly: true, sameSite: "lax", secure: true, path: "/", maxAge: 60 * 60 * 24 * 365 });
  }
  // remember the first place a visitor came from, for their sign-up
  const ref = (body.ref_code || body.utm_source || "").toString().trim().slice(0, 80);
  if (ref && /^[\w.\-]+$/.test(ref) && !request.cookies.get(REF_COOKIE)) {
    res.cookies.set(REF_COOKIE, ref, { httpOnly: true, sameSite: "lax", secure: true, path: "/", maxAge: 60 * 60 * 24 * 90 });
  }
  await recordEvent({ ...(body as EventData), referrer: referrerDomain(body.referrer, request.nextUrl.hostname) }, sid);
  return res;
}
