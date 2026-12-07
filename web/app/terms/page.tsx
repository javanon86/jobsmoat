import type { Metadata } from "next";
import Link from "next/link";
import { CONTACT_EMAIL, POLICIES_UPDATED } from "@/lib/site";

export const metadata: Metadata = {
  title: "Terms of Use · JobsMoat",
  description: "The terms for using JobsMoat.",
};

export default function TermsPage() {
  return (
    <article className="prose-page">
      <h1>Terms of Use</h1>
      <p className="muted">Last updated {POLICIES_UPDATED}</p>
      <p className="lead">By using JobsMoat, you agree to these terms. Please read them along with our{" "}
        <Link href="/privacy" className="text-link">Privacy Policy</Link>.
      </p>

      <h2>What JobsMoat is</h2>
      <p>
        JobsMoat is a job search site that shows job listings from other sources along with a Moat Score, our estimate of
        how much a job depends on human skill, judgment and trust as AI changes work. We are not an employer, staffing
        agency or recruiter, and we don&apos;t take part in hiring decisions.
      </p>

      <h2>Job listings</h2>
      <p>
        Listings come from public job feeds, employer career pages and job alerts. We show a summary and link to the
        original posting. We don&apos;t verify every listing and can&apos;t promise that a job is accurate, still open or
        legitimate. Check details with the employer, and never pay to apply or share sensitive information like your
        Social Security or bank account number before you&apos;ve confirmed an employer is real.
      </p>

      <h2>Moat Scores, career moves and training</h2>
      <p>
        Moat Scores, suggested career moves and training results are estimates based on public data and research (see{" "}
        <Link href="/moat-score" className="text-link">How the Moat Score works</Link>). They are general information,
        not career, financial or legal advice, and they don&apos;t guarantee any job, wage or outcome. Training details
        come from CareerOneStop and providers; confirm cost, eligibility and schedules with the provider.
      </p>

      <h2>Your account</h2>
      <p>
        An account is free and optional for browsing. You need one to apply through JobsMoat or to save jobs. Keep access
        to your email or Google account secure, since it&apos;s how you sign in. Make sure what you put in your profile
        and resume is accurate and yours to share. You can delete your account anytime from your profile page. We may
        suspend accounts that misuse the site.
      </p>

      <h2>Applying to jobs</h2>
      <p>
        For most listings, &quot;Apply&quot; takes you to the employer&apos;s or job board&apos;s site, and you apply
        there under their terms. We note that you opened the job so it appears in your application tracker. Whether and
        how an employer responds is up to them.
      </p>
      <p>
        Jobs marked &quot;Posted on JobsMoat&quot; are applied to here. Your application goes only to the employer who
        posted the job.
      </p>

      <h2>Employers</h2>
      <p>
        If you post jobs, you agree that each post is a real, open job in New York State, that it states the pay range
        you in good faith expect to pay as New York law requires, and that it follows equal employment opportunity and
        other employment laws. We review posts before they go live and may decline or remove any post. Use applicant
        information only to consider people for the job they applied to. Moat Scores can&apos;t be bought or changed.
        Paid plans are described on the pricing page and are never charged without your agreement.
      </p>

      <h2>Job alerts</h2>
      <p>If you sign up for alerts, we&apos;ll email you jobs that match. You can unsubscribe at any time.</p>

      <h2>Using the site</h2>
      <p>You agree not to:</p>
      <ul>
        <li>Copy, scrape or download listings or scores in bulk, or use bots to access the site.</li>
        <li>Interfere with the site&apos;s security or operation, or try to access data that isn&apos;t yours.</li>
        <li>Use the site for anything unlawful, misleading or harmful to others.</li>
      </ul>

      <h2>Our content</h2>
      <p>
        The JobsMoat name, logo, design and Moat Scores belong to JobsMoat. Listings belong to their sources. Occupation
        data comes from the O*NET Database (U.S. Department of Labor), used under the CC BY 4.0 license. Other names and
        trademarks belong to their owners.
      </p>

      <h2>Other websites</h2>
      <p>
        Links to employers, job boards and training providers go to sites we don&apos;t control. We aren&apos;t
        responsible for their content, practices or hiring decisions.
      </p>

      <h2>No warranties</h2>
      <p>
        JobsMoat is provided &quot;as is&quot; and &quot;as available&quot;. To the extent the law allows, we make no
        warranties of any kind, including about the accuracy of listings or scores, or that the site will always be
        available or error-free.
      </p>

      <h2>Limitation of liability</h2>
      <p>
        To the extent the law allows, JobsMoat isn&apos;t liable for any indirect, incidental or consequential damages,
        or for lost wages or opportunities, arising from your use of the site or any listing, score or link on it.
      </p>

      <h2>Changes</h2>
      <p>
        We may update these terms. We&apos;ll change the date above when we do, and continuing to use the site means you
        accept the updated terms.
      </p>

      <h2>Contact</h2>
      <p>
        Questions: <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>.
      </p>
    </article>
  );
}
