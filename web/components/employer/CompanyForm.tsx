"use client";

import { useActionState } from "react";
import { updateCompany, type FormState } from "@/app/employers/actions";
import type { Company } from "@/lib/employer";

export default function CompanyForm({ company }: { company: Company }) {
  const [state, action, pending] = useActionState<FormState, FormData>(updateCompany, null);
  return (
    <form action={action} className="ws-card form-stack">
      <label className="field">
        <span>Company name *</span>
        <input name="name" defaultValue={company.name} required maxLength={120} />
      </label>
      <div className="form-row-2">
        <label className="field">
          <span>Website</span>
          <input name="website" defaultValue={company.website ?? ""} maxLength={200} placeholder="acmeplumbing.com" />
        </label>
        <label className="field">
          <span>Main city in New York</span>
          <input name="city" defaultValue={company.city ?? ""} maxLength={80} placeholder="e.g. Buffalo" />
        </label>
      </div>
      <div className="form-row-2">
        <label className="field">
          <span>Your first name *</span>
          <input name="first_name" defaultValue={company.contact_first_name} required maxLength={60} />
        </label>
        <label className="field">
          <span>Your last name *</span>
          <input name="last_name" defaultValue={company.contact_last_name} required maxLength={60} />
        </label>
      </div>
      <label className="field">
        <span>Phone (not shown to job seekers)</span>
        <input name="phone" defaultValue={company.phone ?? ""} maxLength={30} inputMode="tel" />
      </label>
      <label className="field">
        <span>About the company</span>
        <textarea name="about" defaultValue={company.about ?? ""} rows={5} maxLength={2000} placeholder="What you do, where you work, and what it's like to work there." />
      </label>
      <div className="button-row">
        <button type="submit" className="button button-primary" disabled={pending}>
          {pending ? "Saving…" : "Save"}
        </button>
        {state && <span className={state.ok ? "form-ok" : "signup-error"}>{state.message}</span>}
      </div>
    </form>
  );
}
