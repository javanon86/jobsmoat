import type { Metadata } from "next";

export const metadata: Metadata = {
  title: "JobsMoatBot · JobsMoat",
  description: "How JobsMoat's job collector works, what it reads, and how to opt out.",
};

export default function BotPage() {
  return (
    <article className="prose-page">
      <h1>JobsMoatBot</h1>
      <p>
        JobsMoatBot collects open jobs in New York State so people can find them on JobsMoat. Every job links back
        to the employer&apos;s own posting, where people apply.
      </p>
      <h2>What it reads</h2>
      <ul>
        <li>Public job-board feeds that employers publish through their hiring systems, such as Greenhouse, Lever, Ashby and Workday.</li>
        <li>Public government job listings, such as NYC Open Data and StateJobsNY.</li>
        <li>Only public job postings. It never signs in, and it never collects information about people.</li>
      </ul>
      <h2>How it behaves</h2>
      <ul>
        <li>It identifies itself as <code>JobsMoatBot</code> and follows robots.txt, including Crawl-delay.</li>
        <li>It makes at most about one request a second to any site, and stops when a site rate-limits or challenges it.</li>
        <li>It never tries to get around a block.</li>
      </ul>
      <h2>Opting out</h2>
      <p>
        To stop JobsMoatBot, add <code>User-agent: JobsMoatBot</code> with <code>Disallow: /</code> to your robots.txt.
        To have your jobs removed from JobsMoat, email <a href="mailto:hello@jobsmoat.com">hello@jobsmoat.com</a> from
        your company address and we&apos;ll remove them promptly.
      </p>
    </article>
  );
}
