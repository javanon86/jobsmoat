"use client";

import { useActionState } from "react";
import { createCompany, type FormState } from "@/app/employers/actions";

const HEARD = [
  "Search engine (Google, Bing)",
  "Workforce board or career center",
  "Chamber of commerce or trade group",
  "Union or apprenticeship program",
  "A job seeker or colleague",
  "Social media",
  "News or podcast",
  "Other",
];

export default function EmployerSignupForm() {
  const [state, action, pending] = useActionState<FormState, FormData>(createCompany, null);
  const f = state?.fields ?? {};
  return (
    <form action={action} className="form-stack">
      <label className="field">
        <span>Company name *</span>
        <input name="name" defaultValue={f.name} required maxLength={120} autoComplete="organization" />
      </label>
      <label className="field">
        <span>Company website (optional)</span>
        <input name="website" defaultValue={f.website} maxLength={200} placeholder="acmeplumbing.com" autoComplete="url" />
      </label>
      <div className="form-row-2">
        <label className="field">
          <span>First name *</span>
          <input name="first_name" defaultValue={f.first} required maxLength={60} autoComplete="given-name" />
        </label>
        <label className="field">
          <span>Last name *</span>
          <input name="last_name" defaultValue={f.last} required maxLength={60} autoComplete="family-name" />
        </label>
      </div>
      <label className="field">
        <span>Phone number</span>
        <input name="phone" defaultValue={f.phone} maxLength={30} inputMode="tel" autoComplete="tel" />
        <small className="muted">Not shown to job seekers. We use it only about your account.</small>
      </label>
      <label className="field">
        <span>How did you hear about us?</span>
        <select name="heard_about" defaultValue={f.heard || ""}>
          <option value="">Choose one</option>
          {HEARD.map((h) => (
            <option key={h} value={h}>
              {h}
            </option>
          ))}
        </select>
      </label>
      {state && !state.ok && (
        <p className="signup-error" role="alert">
          {state.message}
        </p>
      )}
      <button type="submit" className="button button-primary" disabled={pending}>
        {pending ? "Creating…" : "Continue"}
      </button>
    </form>
  );
}
