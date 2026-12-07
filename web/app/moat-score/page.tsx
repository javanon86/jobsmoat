import type { Metadata } from "next";
import Link from "next/link";
import { BAND_LABEL } from "@/lib/format";
import { getOccupation, INDEX_VERSION } from "@/lib/occupations";

export const metadata: Metadata = {
  title: "How the Moat Score works · JobsMoat",
  description:
    "The Moat Score rates how much of a job depends on human skill, judgment and trust, using O*NET occupation data and published AI-exposure research.",
};

const EXAMPLES = [
  "47-2111.00", // Electricians
  "31-1131.00", // Nursing Assistants
  "49-9021.00", // HVAC
  "53-3032.00", // Truck drivers
  "29-1141.00", // Registered Nurses
  "23-2011.00", // Paralegals
  "43-4051.00", // Customer Service Representatives
  "15-1252.00", // Software Developers
];

export default function MoatScorePage() {
  const examples = EXAMPLES.map(getOccupation).filter((o) => o !== null);
  return (
    <article className="prose-page">
      <h1>How the Moat Score works</h1>
      <p className="lead">
        Every job on JobsMoat gets a Moat Score from 5 to 95. Higher means more of the work depends on what people do
        best: hands-on skill, judgment and trust.
      </p>

      <h2>AI as a complement</h2>
      <p>
        AI is transforming nearly every job. In high-scoring roles, it takes over paperwork, scheduling and routine
        analysis, freeing people to focus on the human core of the work. That&apos;s your moat: the part of the job that
        grows more valuable as AI handles the rest. JobsMoat helps you find those roles and make the move.
      </p>

      <h2>What the bands mean</h2>
      <div className="band-grid">
        <div className="band-card moat-strong">
          <strong>75–95 · Strong moat</strong>
          <p>Hands-on, licensed or relationship-centered work, like the skilled trades, patient care and emergency response.</p>
        </div>
        <div className="band-card moat-moderate">
          <strong>55–74 · Moderate moat</strong>
          <p>Roles with real human judgment or presence, where some tasks such as paperwork are shifting to AI.</p>
        </div>
        <div className="band-card moat-exposed">
          <strong>5–54 · High AI impact</strong>
          <p>Work built around routine text, data or phone tasks that AI already handles well. These roles are changing fastest, so they&apos;re listed after higher-scoring jobs.</p>
        </div>
      </div>

      <h2>How we calculate it</h2>
      <p>
        The score is built for each of about 900 occupations in the U.S. Department of Labor&apos;s O*NET database, then
        applied to every job posting.
      </p>
      <ol>
        <li>
          <strong>How much AI can help with the work.</strong> Each occupation is broken into its O*NET tasks, weighted by
          how important each task is. Each task&apos;s exposure to AI tools comes from published research that rated
          about 19,000 tasks, averaging the ratings of human experts and an AI model.
        </li>
        <li>
          <strong>What keeps people essential.</strong> From O*NET&apos;s work-context and work-activity ratings, we take
          each occupation&apos;s three strongest human anchors: hands-on work with tools, close contact with people,
          caring for others, responsibility for safety, outdoor or hazardous settings, repairing equipment, handling
          conflict, and leading or coaching people.
        </li>
        <li>
          <strong>Robots and self-driving vehicles.</strong> Routine physical work in controlled settings, like
          factory lines and sorting, lose points because robots are advancing fastest there. Hands-on care for people
          is exempt. Jobs built mainly around driving lose some points for self-driving technology.
        </li>
        <li>
          <strong>Combining them.</strong> Equal weight on how little of the work AI can do and on the human anchors,
          minus the automation factors. The result is ranked against all occupations, so a score of 80 means the work is
          more protected than about 80% of occupations.
        </li>
        <li>
          <strong>Adjusting for each posting.</strong> Each job title is matched to its occupation using O*NET&apos;s
          40,000+ job titles. A posting gains a few points for a license or certification and for senior roles, and
          loses a few for entry-level or fully remote work.
        </li>
      </ol>

      <h3>Examples</h3>
      <table className="method-table">
        <thead>
          <tr>
            <th>Occupation</th>
            <th>Moat Score</th>
            <th>AI can help with</th>
          </tr>
        </thead>
        <tbody>
          {examples.map((o) => (
            <tr key={o.code}>
              <td>{o.display_title}</td>
              <td>
                {o.score} · {BAND_LABEL[o.band]}
              </td>
              <td>About {Math.round((o.exposure * 100) / 5) * 5}% of tasks</td>
            </tr>
          ))}
        </tbody>
      </table>

      <h2>Career moves</h2>
      <p>
        &quot;Check your job&quot; suggests higher-scoring occupations that fit your experience. They are ranked by how much
        your skills, knowledge and work activities overlap (from O*NET profiles), how much higher the Moat Score is, and
        how much extra training you&apos;d need. Moves O*NET lists as related, and moves our team has reviewed, rank
        higher. We favor common jobs with accessible training.
      </p>

      <h2>What the score doesn&apos;t capture yet</h2>
      <ul>
        <li>
          AI exposure comes from research on AI tools that work with text, data and images. Our robotics and
          self-driving adjustments are estimates from O*NET work traits, not forecasts of when those technologies arrive.
        </li>
        <li>
          Scores are relative to other occupations, not a forecast of how many jobs will exist. Even high-scoring jobs
          change as AI takes over paperwork.
        </li>
        <li>A Moat Score is an estimate of relative risk, never a guarantee about any job.</li>
      </ul>
      <p>We update the index as new O*NET data and research are released, at least once a year.</p>

      <h2>Sources</h2>
      <ul>
        <li>
          <a href="https://www.onetcenter.org/database.html" target="_blank" rel="noopener noreferrer">
            O*NET 31.0 Database
          </a>
          , U.S. Department of Labor, Employment and Training Administration, used under CC BY 4.0.
        </li>
        <li>
          Eloundou, Manning, Mishkin &amp; Rock, &quot;GPTs are GPTs: An Early Look at the Labor Market Impact Potential of
          Large Language Models&quot; (2023), task-level exposure ratings (
          <a href="https://github.com/openai/GPTs-are-GPTs" target="_blank" rel="noopener noreferrer">
            data
          </a>
          , MIT license).
        </li>
      </ul>
      <p className="muted">Model version {INDEX_VERSION}.</p>

      <p>
        <Link href="/" className="text-link">
          ← Back to job search
        </Link>
      </p>
    </article>
  );
}
