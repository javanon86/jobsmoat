import { TITLE_SUGGESTIONS } from "@/lib/moat";

type Props = { job?: string; location?: string; compact?: boolean; buttonLabel?: string };

export default function CheckJobForm({ job = "", location = "", compact = false, buttonLabel = "See my moves" }: Props) {
  return (
    <form className={`check-form${compact ? " is-compact" : ""}`} action="/my-moves" method="get">
      <label className="check-field">
        <span className="check-label">Your current job</span>
        <input
          name="job"
          defaultValue={job}
          placeholder="e.g. Customer service rep"
          list="job-title-suggestions"
          autoComplete="organization-title"
          required
          maxLength={120}
        />
      </label>
      <label className="check-field">
        <span className="check-label">Near</span>
        <input name="l" defaultValue={location} placeholder="City or region in New York" autoComplete="address-level2" maxLength={120} />
      </label>
      <button type="submit" className="button button-primary check-button">
        {buttonLabel} <span aria-hidden="true">→</span>
      </button>
      <datalist id="job-title-suggestions">
        {TITLE_SUGGESTIONS.map((t) => (
          <option key={t} value={t} />
        ))}
      </datalist>
    </form>
  );
}
