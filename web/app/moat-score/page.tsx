import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = {
  title: "How the Moat Score works · JobsMoat",
  description: "The Moat Score rates how resistant a job is to AI disruption, from 0 to 100.",
};

export default function MoatScorePage() {
  return (
    <article className="prose-page">
      <h1>How the Moat Score works</h1>
      <p className="lead">
        Every job on JobsMoat gets a Moat Score from 0 to 100. Higher means more of the work depends on what people do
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
          <strong>75–100 · Strong moat</strong>
          <p>Hands-on, licensed or relationship-centered work, like the skilled trades, nursing and emergency response.</p>
        </div>
        <div className="band-card moat-moderate">
          <strong>55–74 · Moderate moat</strong>
          <p>Roles with real human judgment or presence, where some tasks are starting to automate.</p>
        </div>
        <div className="band-card moat-exposed">
          <strong>0–54 · High AI impact</strong>
          <p>Work built around routine text, data or phone tasks that AI already handles well. These roles are changing fastest, so they're hidden by default.</p>
        </div>
      </div>

      <h2>What goes into the score</h2>
      <ul>
        <li>The occupation family the job belongs to, matched from its title.</li>
        <li>A boost for roles that need a license or certification, and for senior roles that rely on judgment.</li>
        <li>A small reduction for entry-level roles and for fully remote work, which is easier to automate or offshore.</li>
      </ul>

      <h2>This is an early version</h2>
      <p>
        Today&apos;s scores come from a rule-based model (version 0). We are building the JobsMoat Index, which breaks
        each occupation into its individual tasks using O*NET data and rates how exposed each task is to AI. Scores
        will be updated every quarter. A Moat Score is an estimate of relative risk, not a guarantee about any job.
      </p>

      <p>
        <Link href="/" className="text-link">
          ← Back to job search
        </Link>
      </p>
    </article>
  );
}
