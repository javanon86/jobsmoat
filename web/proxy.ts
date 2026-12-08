import { createServerClient } from "@supabase/ssr";
import { NextResponse, type NextRequest } from "next/server";
import { supabaseKey, supabaseUrl } from "@/lib/env";
import { COMING_SOON_HEADER, OPEN_WHILE_SOON, PREVIEW_COOKIE, comingSoon, previewKey } from "@/lib/launch";

/** Coming-soon mode: everything but a few pages goes to the holding page, except for preview. */
function holdingPage(request: NextRequest): NextResponse | null {
  if (!comingSoon()) return null;
  const { pathname, searchParams } = request.nextUrl;
  const key = previewKey();
  if (key && searchParams.get("preview") === key) {
    const res = NextResponse.redirect(new URL(pathname, request.url));
    res.cookies.set(PREVIEW_COOKIE, key, { httpOnly: true, secure: true, sameSite: "lax", path: "/", maxAge: 60 * 60 * 24 * 90 });
    return res;
  }
  if (key && request.cookies.get(PREVIEW_COOKIE)?.value === key) return null;
  if (!OPEN_WHILE_SOON.has(pathname)) return NextResponse.redirect(new URL("/", request.url));
  const headers = new Headers(request.headers);
  headers.set(COMING_SOON_HEADER, "1");
  return NextResponse.next({ request: { headers } });
}

// Keeps signed-in visitors' sessions fresh. Skips everyone else (no Supabase cookie).
export async function proxy(request: NextRequest) {
  const held = holdingPage(request);
  if (held) return held;
  const url = supabaseUrl();
  const key = supabaseKey();
  if (!url || !key || !request.cookies.getAll().some((c) => c.name.startsWith("sb-"))) {
    return NextResponse.next({ request });
  }
  let response = NextResponse.next({ request });
  const supabase = createServerClient(url, key, {
    cookies: {
      getAll() {
        return request.cookies.getAll();
      },
      setAll(cookiesToSet, headers) {
        cookiesToSet.forEach(({ name, value }) => request.cookies.set(name, value));
        response = NextResponse.next({ request });
        cookiesToSet.forEach(({ name, value, options }) => response.cookies.set(name, value, options));
        Object.entries(headers ?? {}).forEach(([k, v]) => response.headers.set(k, v));
      },
    },
  });
  await supabase.auth.getClaims();
  return response;
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:svg|png|jpg|jpeg|gif|webp|ico)$).*)"],
};
