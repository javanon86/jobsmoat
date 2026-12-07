import "server-only";
import { cookies, headers } from "next/headers";
import { getViewer } from "./auth";
import { supabaseForUser } from "./supabase/server";

// Privacy-friendly usage events (db/outcomes.sql). No IP address and no third-party trackers:
// a random first-party session cookie, the page, and what was searched or clicked.

export const SESSION_COOKIE = "jm_sid";
export const REF_COOKIE = "jm_ref";
export const EVENT_TYPES = ["page_view", "search", "job_view", "apply_click", "apply_submit", "save_job", "check_job", "signup"] as const;
export type EventType = (typeof EVENT_TYPES)[number];

export type EventData = {
  type: EventType;
  path?: string | null;
  job_id?: number | null;
  query?: string | null;
  place?: string | null;
  result_count?: number | null;
  moat_score?: number | null;
  referrer?: string | null;
  utm_source?: string | null;
  utm_campaign?: string | null;
};

const BOT = /bot|crawl|spider|slurp|preview|facebookexternalhit|headless|lighthouse|monitor|curl|wget|python|httpclient/i;
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const cut = (v: unknown, n: number) => (typeof v === "string" && v.trim() ? v.trim().slice(0, n) : null);
const int = (v: unknown) => (typeof v === "number" && Number.isFinite(v) ? Math.round(v) : null);

export function deviceFrom(ua: string): "mobile" | "tablet" | "desktop" {
  if (/ipad|tablet/i.test(ua)) return "tablet";
  if (/mobi|iphone|android/i.test(ua)) return "mobile";
  return "desktop";
}

/** Only the site name of where a visitor came from ("google.com"), never the full address. */
export function referrerDomain(ref: unknown, ownHost?: string | null): string | null {
  if (typeof ref !== "string" || !ref) return null;
  try {
    const host = new URL(ref).hostname.replace(/^www\./, "");
    return host && host !== ownHost?.replace(/^www\./, "") ? host.slice(0, 200) : null;
  } catch {
    return null;
  }
}

export function clean(data: EventData) {
  return {
    type: data.type,
    path: cut(data.path, 300),
    job_id: int(data.job_id),
    query: cut(data.query, 200),
    place: cut(data.place, 120),
    result_count: int(data.result_count),
    moat_score: int(data.moat_score),
    referrer: cut(data.referrer, 200),
    utm_source: cut(data.utm_source, 80),
    utm_campaign: cut(data.utm_campaign, 80),
  };
}

/** Record an event from a server action or route handler. Never throws. */
export async function recordEvent(data: EventData, sessionId?: string): Promise<void> {
  try {
    const h = await headers();
    const ua = h.get("user-agent") || "";
    if (!ua || BOT.test(ua)) return;
    const jar = await cookies();
    let sid = sessionId || jar.get(SESSION_COOKIE)?.value || "";
    if (!UUID.test(sid)) {
      sid = crypto.randomUUID();
      try {
        jar.set(SESSION_COOKIE, sid, { httpOnly: true, sameSite: "lax", secure: true, path: "/", maxAge: 60 * 60 * 24 * 365 });
      } catch {
        // not settable here (server component); the next tracked page sets it
      }
    }
    const db = await supabaseForUser();
    if (!db) return;
    const viewer = await getViewer();
    const { error } = await db.from("events").insert({ ...clean(data), session_id: sid, user_id: viewer?.id ?? null, device: deviceFrom(ua) });
    if (error) console.error("event not recorded", error.message);
  } catch (err) {
    console.error("event not recorded", err);
  }
}

/** Where this visitor first came from (a ?ref= code or utm_source), kept for their sign-up. */
export async function firstTouch(): Promise<string | null> {
  return (await cookies()).get(REF_COOKIE)?.value?.slice(0, 80) || null;
}
