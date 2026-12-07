import type { SearchParams } from "@/lib/jobs";

const KEEP = ["moat", "workplace", "posted", "type", "sort"] as const;

export default function SearchForm({ params }: { params: SearchParams }) {
  return (
    <form className="search-form" action="/" method="get" role="search">
      <label className="search-field">
        <span className="sr-only">What</span>
        <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
          <circle cx="8.5" cy="8.5" r="5.5" fill="none" stroke="currentColor" strokeWidth="1.8" />
          <path d="M13 13l4 4" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
        </svg>
        <input name="q" defaultValue={params.q || ""} placeholder="Job title, skill or company" autoComplete="off" />
      </label>
      <span className="search-divider" aria-hidden="true" />
      <label className="search-field">
        <span className="sr-only">Where</span>
        <svg viewBox="0 0 20 20" width="18" height="18" aria-hidden="true">
          <path d="M10 18s6-5.3 6-10A6 6 0 0 0 4 8c0 4.7 6 10 6 10z" fill="none" stroke="currentColor" strokeWidth="1.8" />
          <circle cx="10" cy="8" r="2" fill="currentColor" />
        </svg>
        <input name="l" defaultValue={params.l || ""} placeholder="City or region (e.g. Buffalo, Long Island)" autoComplete="off" />
      </label>
      {KEEP.map((k) => (params[k] ? <input key={k} type="hidden" name={k} value={params[k]} /> : null))}
      <button type="submit" className="search-button">
        Search
      </button>
    </form>
  );
}
