"use client";

import { useActionState } from "react";
import { saveConsents, type FormState } from "@/app/account/actions";
import { CONSENT_CHECKINS, CONSENT_RESEARCH } from "@/lib/consent";

export default function ConsentForm({ checkins, research }: { checkins: boolean; research: boolean }) {
  const [state, action, pending] = useActionState<FormState, FormData>(saveConsents, null);
  return (
    <form action={action} className="form-stack">
      <label className="choice consent">
        <input type="checkbox" name="consent_checkins" defaultChecked={checkins} />
        <span>{CONSENT_CHECKINS}</span>
      </label>
      <label className="choice consent">
        <input type="checkbox" name="consent_research" defaultChecked={research} />
        <span>{CONSENT_RESEARCH}</span>
      </label>
      <div className="button-row">
        <button type="submit" className="button button-secondary button-sm" disabled={pending}>
          {pending ? "Saving…" : "Save choices"}
        </button>
        {state && <span className={state.ok ? "form-ok" : "signup-error"}>{state.message}</span>}
      </div>
    </form>
  );
}
