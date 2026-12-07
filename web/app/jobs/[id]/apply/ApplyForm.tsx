"use client";

import { useActionState, useState } from "react";
import { applyToJob, type ApplyState } from "./actions";

type Props = {
  jobId: number;
  name: string;
  email: string;
  phone: string;
  savedResume: string | null;
};

export default function ApplyForm({ jobId, name, email, phone, savedResume }: Props) {
  const [state, action, pending] = useActionState<ApplyState, FormData>(applyToJob, null);
  const [choice, setChoice] = useState(savedResume ? "saved" : "upload");
  return (
    <form action={action} className="form-stack">
      <input type="hidden" name="job_id" value={jobId} />
      <div className="form-row-2">
        <label className="field">
          <span>Full name *</span>
          <input name="full_name" defaultValue={name} required maxLength={120} autoComplete="name" />
        </label>
        <label className="field">
          <span>Phone</span>
          <input name="phone" defaultValue={phone} maxLength={30} autoComplete="tel" inputMode="tel" />
        </label>
      </div>
      <label className="field">
        <span>Email *</span>
        <input type="email" name="email" defaultValue={email} required maxLength={200} autoComplete="email" />
      </label>

      <fieldset className="field choice-group">
        <legend>Resume</legend>
        {savedResume && (
          <label className="choice">
            <input type="radio" name="resume_choice" value="saved" checked={choice === "saved"} onChange={() => setChoice("saved")} />
            <span>
              Use my saved resume <strong>{savedResume}</strong>
            </span>
          </label>
        )}
        <label className="choice">
          <input type="radio" name="resume_choice" value="upload" checked={choice === "upload"} onChange={() => setChoice("upload")} />
          <span>Upload a file</span>
        </label>
        {choice === "upload" && (
          <input
            type="file"
            name="resume"
            className="file-input"
            accept=".pdf,.doc,.docx,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          />
        )}
        <label className="choice">
          <input type="radio" name="resume_choice" value="none" checked={choice === "none"} onChange={() => setChoice("none")} />
          <span>Apply without a resume</span>
        </label>
      </fieldset>

      <label className="field">
        <span>Note to the employer (optional)</span>
        <textarea name="note" rows={4} maxLength={2000} placeholder="A few lines on why you're a good fit, when you can start, or your license or certification." />
      </label>

      {state && !state.ok && (
        <p className="signup-error" role="alert">
          {state.message}
        </p>
      )}
      <button type="submit" className="button button-primary" disabled={pending}>
        {pending ? "Sending…" : "Send application"}
      </button>
      <p className="muted small">
        The employer sees your name, email, phone, note and resume. JobsMoat never scores or ranks applicants.
      </p>
    </form>
  );
}
