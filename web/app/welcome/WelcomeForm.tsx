"use client";

import Link from "next/link";
import { useActionState } from "react";
import { CONSENT_CHECKINS, CONSENT_RESEARCH, SITUATIONS } from "@/lib/consent";
import { saveWelcome, type WelcomeState } from "./actions";

type Props = { next: string; job: string; location: string };

export default function WelcomeForm({ next, job, location }: Props) {
  const [state, action, pending] = useActionState<WelcomeState, FormData>(saveWelcome, null);
  return (
    <form action={action} className="form-stack">
      <input type="hidden" name="next" value={next} />
      <fieldset className="field choice-group">
        <legend>Where are you right now?</legend>
        {SITUATIONS.map((s) => (
          <label key={s.value} className="choice">
            <input type="radio" name="situation" value={s.value} />
            <span>{s.label}</span>
          </label>
        ))}
      </fieldset>
      <label className="field">
        <span>What job are you leaving, or did you last have?</span>
        <input name="leaving_job" defaultValue={job} maxLength={120} placeholder="e.g. Customer service rep, warehouse associate" />
        <small className="muted">We use it to show how your next job compares on the Moat Score.</small>
      </label>
      <label className="field">
        <span>Where in New York are you looking?</span>
        <input name="location" defaultValue={location} maxLength={120} placeholder="City or region, e.g. Buffalo or Long Island" />
      </label>

      <fieldset className="field consent-box">
        <legend>Help other New Yorkers (optional)</legend>
        <label className="choice consent">
          <input type="checkbox" name="consent_checkins" />
          <span>{CONSENT_CHECKINS}</span>
        </label>
        <label className="choice consent">
          <input type="checkbox" name="consent_research" />
          <span>{CONSENT_RESEARCH}</span>
        </label>
        <small className="muted">
          We never sell your personal information. You can change these anytime on your profile. See our{" "}
          <Link href="/privacy" className="text-link">
            privacy policy
          </Link>
          .
        </small>
      </fieldset>

      {state && !state.ok && (
        <p className="signup-error" role="alert">
          {state.message}
        </p>
      )}
      <div className="button-row">
        <button type="submit" className="button button-primary" disabled={pending}>
          {pending ? "Saving…" : "Continue"}
        </button>
        <button type="submit" name="skip" value="1" className="button button-secondary" disabled={pending}>
          Skip for now
        </button>
      </div>
    </form>
  );
}
