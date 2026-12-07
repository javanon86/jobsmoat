"use client";

import { useActionState, useRef } from "react";
import { saveProfile, updateApplication, uploadResume, type FormState } from "@/app/account/actions";

type Profile = { full_name: string | null; current_job: string | null; location: string | null };

export function ProfileForm({ profile }: { profile: Profile }) {
  const [state, action, pending] = useActionState<FormState, FormData>(saveProfile, null);
  return (
    <form action={action} className="profile-form">
      <label>
        Name
        <input name="full_name" defaultValue={profile.full_name ?? ""} maxLength={120} autoComplete="name" />
      </label>
      <label>
        Current or most recent job
        <input name="current_job" defaultValue={profile.current_job ?? ""} maxLength={120} placeholder="e.g. Customer service rep" />
      </label>
      <label>
        Location
        <input name="location" defaultValue={profile.location ?? ""} maxLength={120} placeholder="City, state" autoComplete="address-level2" />
      </label>
      <div className="profile-form-actions">
        <button type="submit" className="button button-primary" disabled={pending}>
          {pending ? "Saving…" : "Save profile"}
        </button>
        {state && (
          <span className={state.ok ? "form-ok" : "signup-error"} role="status">
            {state.message}
          </span>
        )}
      </div>
    </form>
  );
}

export function ResumeForm({ hasResume }: { hasResume: boolean }) {
  const [state, action, pending] = useActionState<FormState, FormData>(uploadResume, null);
  const formRef = useRef<HTMLFormElement>(null);
  return (
    <form action={action} ref={formRef} className="resume-form">
      <label className="button resume-pick">
        {pending ? "Uploading…" : hasResume ? "Replace resume" : "Upload resume"}
        <input
          type="file"
          name="resume"
          accept=".pdf,.doc,.docx,application/pdf,application/msword,application/vnd.openxmlformats-officedocument.wordprocessingml.document"
          className="sr-only"
          disabled={pending}
          onChange={() => formRef.current?.requestSubmit()}
        />
      </label>
      <span className="muted">PDF or Word, up to 4 MB</span>
      {state && (
        <p className={state.ok ? "form-ok" : "signup-error"} role="status">
          {state.message}
        </p>
      )}
    </form>
  );
}

export const STATUS_LABEL: Record<string, string> = {
  started: "Started",
  applied: "Applied",
  interviewing: "Interviewing",
  offer: "Offer",
  not_selected: "Not selected",
  withdrawn: "Withdrawn",
};

export function StatusSelect({ jobId, status }: { jobId: number; status: string }) {
  const formRef = useRef<HTMLFormElement>(null);
  return (
    <form action={updateApplication} ref={formRef}>
      <input type="hidden" name="job_id" value={jobId} />
      <label className="sr-only" htmlFor={`status-${jobId}`}>
        Status
      </label>
      <select id={`status-${jobId}`} name="status" defaultValue={status} onChange={() => formRef.current?.requestSubmit()}>
        {Object.entries(STATUS_LABEL).map(([value, label]) => (
          <option key={value} value={value}>
            {label}
          </option>
        ))}
      </select>
    </form>
  );
}
