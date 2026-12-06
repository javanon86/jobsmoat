import { BAND_LABEL } from "@/lib/format";

type Props = { score: number | null; band: string | null; size?: "sm" | "lg" };

export default function MoatBadge({ score, band, size = "sm" }: Props) {
  if (score === null || score === undefined) return null;
  const b = band || "moderate";
  if (size === "lg") {
    const r = 34;
    const c = 2 * Math.PI * r;
    return (
      <div className={`moat-ring moat-${b}`} role="img" aria-label={`Moat Score ${score} of 100, ${BAND_LABEL[b]}`}>
        <svg viewBox="0 0 80 80" width="80" height="80" aria-hidden="true">
          <circle cx="40" cy="40" r={r} className="moat-ring-track" />
          <circle
            cx="40"
            cy="40"
            r={r}
            className="moat-ring-value"
            strokeDasharray={`${(score / 100) * c} ${c}`}
            transform="rotate(-90 40 40)"
          />
        </svg>
        <span className="moat-ring-score">{score}</span>
      </div>
    );
  }
  return (
    <span className={`moat-badge moat-${b}`} title={`Moat Score ${score}/100 · ${BAND_LABEL[b]}`}>
      <span className="moat-badge-icon" aria-hidden="true">
        <svg viewBox="0 0 16 16" width="12" height="12">
          <path d="M2 13h12M3 13V6l2-1.5L7 6v7M9 13V6l2-1.5L13 6v7" fill="none" stroke="currentColor" strokeWidth="1.5" strokeLinejoin="round" />
        </svg>
      </span>
      <span className="moat-badge-score">{score}</span>
      <span className="moat-badge-label">{BAND_LABEL[b]}</span>
    </span>
  );
}
