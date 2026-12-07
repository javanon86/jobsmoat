"use client";

import { useRef } from "react";
import { setCandidateStatus } from "@/app/employers/actions";
import { CANDIDATE_STATUS } from "@/lib/employer-labels";

export default function CandidateStatusSelect({ id, status }: { id: number; status: string }) {
  const ref = useRef<HTMLFormElement>(null);
  if (status === "withdrawn") return <span className="status-pill is-closed">Withdrawn</span>;
  return (
    <form action={setCandidateStatus} ref={ref}>
      <input type="hidden" name="id" value={id} />
      <label className="sr-only" htmlFor={`cand-${id}`}>
        Hiring step
      </label>
      <select id={`cand-${id}`} name="status" defaultValue={status} className="status-select" onChange={() => ref.current?.requestSubmit()}>
        {Object.entries(CANDIDATE_STATUS)
          .filter(([k]) => k !== "withdrawn")
          .map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
      </select>
    </form>
  );
}
