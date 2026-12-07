"use client";

import Link from "next/link";
import { useActionState } from "react";
import { signupForAlerts, type SignupState } from "@/app/my-moves/actions";

type Props = { job: string; location: string; score: number };

export default function SignupForm({ job, location, score }: Props) {
  const [state, action, pending] = useActionState<SignupState, FormData>(
    signupForAlerts,
    null,
  );

  if (state?.ok) {
    return (
      <p className="signup-done" role="status">
        {state.message}
      </p>
    );
  }
  return (
    <>
      <form className="signup-form" action={action}>
        <input type="hidden" name="job" value={job} />
        <input type="hidden" name="l" value={location} />
        <input type="hidden" name="score" value={score} />
        <input
          className="honeypot"
          type="text"
          name="website"
          tabIndex={-1}
          autoComplete="off"
          aria-hidden="true"
        />
        <label className="sr-only" htmlFor="signup-email">
          Email
        </label>
        <input
          id="signup-email"
          type="email"
          name="email"
          placeholder="you@example.com"
          required
          autoComplete="email"
        />
        <button
          type="submit"
          className="button button-primary"
          disabled={pending}
        >
          {pending ? "Signing up…" : "Email me these jobs"}
        </button>
        {state && !state.ok && (
          <p className="signup-error" role="alert">
            {state.message}
          </p>
        )}
      </form>
      <p className="signup-note">
        By signing up, you agree to our <Link href="/privacy">Privacy Policy</Link>.
      </p>
    </>
  );
}
