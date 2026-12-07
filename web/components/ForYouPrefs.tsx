"use client";

import { useActionState, useEffect, useState } from "react";
import { savePreferences, type FormState } from "@/app/account/actions";

type Props = { pay: number | null; period: string | null; commute: string | null };

function payLabel(pay: number, period: string | null) {
  return period === "hour" ? `$${pay % 1 ? pay.toFixed(2) : pay}+ an hour` : `$${Math.round(pay).toLocaleString("en-US")}+ a year`;
}

/** "Add pay" and "Add commute" chips on the signed-in home page, each opening a small form. */
export default function ForYouPrefs({ pay, period, commute }: Props) {
  const [open, setOpen] = useState<null | "pay" | "commute">(null);
  const [state, action, pending] = useActionState<FormState, FormData>(savePreferences, null);
  useEffect(() => {
    if (state?.ok) setOpen(null);
  }, [state]);

  return (
    <div className="for-you-prefs">
      <div className="quick-chips">
        <button type="button" className={`quick-chip${pay ? " is-set" : ""}`} aria-expanded={open === "pay"} onClick={() => setOpen(open === "pay" ? null : "pay")}>
          <span aria-hidden="true">{pay ? "✓" : "+"}</span> {pay ? payLabel(pay, period) : "Add pay"}
        </button>
        <button
          type="button"
          className={`quick-chip${commute ? " is-set" : ""}`}
          aria-expanded={open === "commute"}
          onClick={() => setOpen(open === "commute" ? null : "commute")}
        >
          <span aria-hidden="true">{commute ? "✓" : "+"}</span> {commute ? `Near ${commute}` : "Add commute"}
        </button>
      </div>
      {open && (
        <form action={action} className="pref-panel">
          <input type="hidden" name="back" value="/" />
          {/* both fields are sent so saving one keeps the other */}
          {open === "pay" ? (
            <>
              <label className="field">
                <span>Lowest pay you&apos;d take</span>
                <div className="pay-input">
                  <span aria-hidden="true">$</span>
                  <input name="desired_pay" inputMode="decimal" defaultValue={pay ?? ""} placeholder={period === "hour" ? "25" : "55,000"} autoFocus />
                  <select name="desired_pay_period" defaultValue={period || "year"} aria-label="Per">
                    <option value="hour">an hour</option>
                    <option value="year">a year</option>
                  </select>
                </div>
              </label>
              <input type="hidden" name="commute_from" value={commute ?? ""} />
              <p className="muted small">We hide jobs that top out below this. Jobs with no listed pay still show.</p>
            </>
          ) : (
            <>
              <label className="field">
                <span>Where are you commuting from?</span>
                <input name="commute_from" defaultValue={commute ?? ""} placeholder="City or region, e.g. Albany or Long Island" autoFocus />
              </label>
              <input type="hidden" name="desired_pay" value={pay ?? ""} />
              <input type="hidden" name="desired_pay_period" value={period ?? "year"} />
              <p className="muted small">We show jobs in your part of New York first.</p>
            </>
          )}
          <div className="button-row">
            <button type="submit" className="button button-primary button-sm" disabled={pending}>
              {pending ? "Saving…" : "Save"}
            </button>
            <button type="button" className="button button-secondary button-sm" onClick={() => setOpen(null)}>
              Cancel
            </button>
          </div>
          {state && !state.ok && <p className="signup-error">{state.message}</p>}
        </form>
      )}
    </div>
  );
}
