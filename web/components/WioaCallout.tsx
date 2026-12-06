import { AJC_FINDER_URL, APPRENTICESHIP_FINDER_URL } from "@/lib/training";

export default function WioaCallout() {
  return (
    <aside className="wioa-callout">
      <h3>Training may be free</h3>
      <p>
        If you&apos;ve been laid off or are at risk, the federal WIOA program can pay for training at approved schools.
        Your local American Job Center decides who qualifies. Apprenticeships pay you while you learn.
      </p>
      <div className="wioa-links">
        <a className="button button-primary" href={AJC_FINDER_URL} target="_blank" rel="noopener noreferrer">
          Find your American Job Center ↗
        </a>
        <a className="button button-secondary" href={APPRENTICESHIP_FINDER_URL} target="_blank" rel="noopener noreferrer">
          Find apprenticeships ↗
        </a>
      </div>
    </aside>
  );
}
