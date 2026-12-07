"use client";

import Link from "next/link";

export default function ErrorPage({ reset }: { error: Error; reset: () => void }) {
  return (
    <article className="prose-page">
      <h1>We couldn&apos;t load jobs right now</h1>
      <p>Something went wrong on our side. Please try again in a moment.</p>
      <p>
        <button className="button button-primary" onClick={() => reset()}>
          Try again
        </button>{" "}
        <Link href="/moat-score" className="text-link">
          How the Moat Score works
        </Link>
      </p>
    </article>
  );
}
