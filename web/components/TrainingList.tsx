import { findTraining, trainingFinderUrl, type TrainingProgram } from "@/lib/training";

type Props = { keyword: string; location?: string; limit?: number; heading?: string; why?: string };

function Program({ p }: { p: TrainingProgram }) {
  const where = [p.city, p.state].filter(Boolean).join(", ");
  const meta = [p.award, p.formats.join(" / "), where, p.distance !== null ? `${p.distance.toFixed(0)} mi` : null]
    .filter(Boolean)
    .join(" · ");
  const body = (
    <>
      <div className="program-top">
        {p.wioa && <span className="chip chip-check" title="On the state's Eligible Training Provider List">May be free with WIOA</span>}
      </div>
      <strong className="program-name">{p.name}</strong>
      <span className="program-school">{p.school}</span>
      {meta && <span className="program-meta">{meta}</span>}
    </>
  );
  return p.url ? (
    <a className="program" href={p.url} target="_blank" rel="nofollow noopener noreferrer">
      {body}
      <span className="program-cta">Visit school ↗</span>
    </a>
  ) : (
    <div className="program">{body}</div>
  );
}

/** Server component: live programs when the CareerOneStop API is configured, a link-out card otherwise. */
export default async function TrainingList({ keyword, location, limit = 3, heading, why }: Props) {
  const result = await findTraining(keyword, location, limit);
  const finder = trainingFinderUrl(keyword, location);

  return (
    <div className="training-block">
      {heading && <h3 className="training-heading">{heading}</h3>}
      {why && <p className="muted training-why">{why}</p>}
      {result && result.programs.length > 0 ? (
        <>
          <div className="programs">
            {result.programs.map((p) => (
              <Program key={p.id} p={p} />
            ))}
          </div>
          {result.total > result.programs.length && (
            <a className="text-link" href={finder} target="_blank" rel="noopener noreferrer">
              See all {result.total.toLocaleString("en-US")} programs ↗
            </a>
          )}
        </>
      ) : (
        <a className="program program-link" href={finder} target="_blank" rel="noopener noreferrer">
          <strong className="program-name">Find {keyword} training{location ? ` near ${location}` : ""}</strong>
          <span className="program-school">
            {result ? "No programs listed nearby yet. Search a wider area on CareerOneStop." : "Search community colleges and training schools on CareerOneStop, the U.S. Department of Labor's training finder."}
          </span>
          <span className="program-cta">Search programs ↗</span>
        </a>
      )}
    </div>
  );
}
