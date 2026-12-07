// The exact consent sentences people see. Each choice is stored with the wording shown
// (consent_log), so changing a sentence here means people are asked again.

export const CONSENT_CHECKINS =
  "Email me a short check-in at 30, 90 and 180 days asking how my job search is going. I can stop anytime.";

export const CONSENT_RESEARCH =
  "Use my answers, without my name or contact details, in reports about New York jobs for workforce boards and researchers. Groups smaller than 10 people are never shown.";

export const SITUATIONS: { value: string; label: string }[] = [
  { value: "working_looking", label: "Working, and looking for something more secure" },
  { value: "job_ending", label: "My job is ending, or I was laid off" },
  { value: "not_working", label: "Not working right now" },
  { value: "student", label: "In school or training" },
  { value: "returning", label: "Coming back to work after time away" },
  { value: "other", label: "Something else" },
];
