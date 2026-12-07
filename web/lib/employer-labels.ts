// Labels shared by server pages and client components in the employer workspace.

/** Employer-side status names, in hiring order. */
export const CANDIDATE_STATUS: Record<string, string> = {
  new: "New",
  reviewing: "Reviewing",
  interviewing: "Interviewing",
  offer: "Offer made",
  hired: "Hired",
  not_selected: "Not selected",
  withdrawn: "Withdrawn by applicant",
};

export const PLAN_LABEL: Record<string, string> = { free: "Free", standard: "Sponsored", premium: "Featured" };

/** What an employer sees for a post: in review, open, closed or not approved. */
export function postState(p: { is_active: boolean; review_status: string }): { key: string; label: string } {
  if (p.review_status === "pending") return { key: "review", label: "In review" };
  if (p.review_status === "rejected") return { key: "rejected", label: "Not approved" };
  return p.is_active ? { key: "open", label: "Open" } : { key: "closed", label: "Closed" };
}

