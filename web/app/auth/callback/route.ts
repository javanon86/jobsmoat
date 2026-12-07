import type { EmailOtpType } from "@supabase/supabase-js";
import { NextResponse, type NextRequest } from "next/server";
import { afterSignIn, safeNext } from "@/lib/auth";
import { supabaseForUser } from "@/lib/supabase/server";

// Where Google sign-in and email links come back to.
export async function GET(request: NextRequest) {
  const params = request.nextUrl.searchParams;
  const next = safeNext(params.get("next"));
  const fail = (reason: string) =>
    NextResponse.redirect(new URL(`/login?error=${reason}&next=${encodeURIComponent(next)}`, request.url));

  const db = await supabaseForUser();
  if (!db) return fail("setup");

  const code = params.get("code");
  const tokenHash = params.get("token_hash");
  const type = params.get("type") as EmailOtpType | null;

  if (code) {
    const { error } = await db.auth.exchangeCodeForSession(code);
    if (error) {
      console.error("sign-in code exchange failed", error.message);
      return fail("link");
    }
  } else if (tokenHash && type) {
    // email links that work on any device (see the email template in the README)
    const { error } = await db.auth.verifyOtp({ token_hash: tokenHash, type });
    if (error) {
      console.error("email link verification failed", error.message);
      return fail("link");
    }
  } else {
    return fail(params.get("error_description") ? "denied" : "link");
  }
  return NextResponse.redirect(new URL(await afterSignIn(next), request.url));
}
