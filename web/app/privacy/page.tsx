import type { Metadata } from "next";
import { CONTACT_EMAIL, POLICIES_UPDATED } from "@/lib/site";

export const metadata: Metadata = {
  title: "Privacy Policy · JobsMoat",
  description: "What JobsMoat collects, how we use it, and your choices.",
};

export default function PrivacyPage() {
  const mail = <a href={`mailto:${CONTACT_EMAIL}`}>{CONTACT_EMAIL}</a>;
  return (
    <article className="prose-page">
      <h1>Privacy Policy</h1>
      <p className="muted">Last updated {POLICIES_UPDATED}</p>
      <p className="lead">
        JobsMoat helps you find jobs where people stay essential. We collect as little about you as we can, and we
        never sell your information.
      </p>

      <h2>What we collect</h2>
      <ul>
        <li>
          <strong>Your account.</strong> If you create an account, we keep your email address and, if you sign in with
          Google, the name Google shares with us. You can add your name, current job and location to your profile.
        </li>
        <li>
          <strong>Your resume.</strong> If you upload one, it&apos;s stored privately. Only you can open it, through a
          link that expires after a minute. We don&apos;t send it to employers or anyone else unless you ask us to as
          part of an application.
        </li>
        <li>
          <strong>Saved jobs and applications.</strong> The jobs you save, the jobs you open from JobsMoat to apply, and
          the status you set for each one.
        </li>
        <li>
          <strong>Job alert sign-ups.</strong> If you ask us to email you jobs, we keep your email address, the job
          title and location you entered, and that job&apos;s Moat Score.
        </li>
        <li>
          <strong>Your approximate location.</strong> Our hosting provider tells us the city and state your connection
          comes from so we can pre-fill &quot;Near&quot; with local jobs. We use it for that page view only and
          don&apos;t store it.
        </li>
        <li>
          <strong>What you search for.</strong> Job titles and places you type are used to show results. We don&apos;t
          tie searches to you or keep them in our database.
        </li>
        <li>
          <strong>Basic technical data.</strong> Like most websites, our hosting provider keeps short-lived server logs
          (such as IP address, browser type and pages requested) to run and secure the site. We may also use privacy-
          friendly analytics that count visits without cookies.
        </li>
      </ul>
      <p>
        We use only the cookies needed to keep you signed in. We don&apos;t use advertising cookies or trackers. An account
        is optional: you can search jobs and check your Moat Score without one.
      </p>

      <h2>How we use it</h2>
      <ul>
        <li>To show job listings, Moat Scores, career moves and training near you.</li>
        <li>To run your account: your profile, resume, saved jobs and application tracker.</li>
        <li>To send the job alerts you signed up for. Every email has an unsubscribe link.</li>
        <li>To keep the site working, secure and free of abuse, and to understand which features help people.</li>
      </ul>

      <h2>Who we share it with</h2>
      <p>
        We don&apos;t sell or rent your personal information, and we don&apos;t share it for advertising. We use a few
        service providers to run JobsMoat: website hosting, our database, and an email delivery service for alerts.
        They process data only on our behalf. If you sign in with Google, Google tells us who you are; we don&apos;t get
        your Google password. We may also disclose information if the law requires it.
      </p>
      <p>
        When you click &quot;Apply&quot;, you leave JobsMoat for the employer&apos;s or job board&apos;s site. Their
        privacy policies apply there.
      </p>
      <p>
        Some jobs are posted directly on JobsMoat. When you apply to one of those, we send the employer who posted it
        the name, email, phone number, note and resume you include, and you and that employer can message each other
        here. No other employer sees your application. Employers who post on JobsMoat give us their company name, their
        name and their phone number; we never show the phone number to job seekers.
      </p>

      <h2>How long we keep it</h2>
      <p>
        We keep your account information until you delete your account. Deleting it removes your profile, resume, saved
        jobs and applications right away. We keep alert sign-ups until you unsubscribe or ask us to delete them. Server
        logs are kept only briefly by our hosting provider.
      </p>

      <h2>Your choices</h2>
      <ul>
        <li>Edit your profile, replace or remove your resume, or delete your whole account anytime from your profile page.</li>
        <li>Unsubscribe from alerts any time using the link in any email.</li>
        <li>
          Ask us to see, correct or delete your information by emailing {mail}. We&apos;ll respond within 30 days.
        </li>
      </ul>

      <h2>Children</h2>
      <p>JobsMoat is meant for people 16 and older. We don&apos;t knowingly collect information from younger children.</p>

      <h2>Security</h2>
      <p>
        We use encrypted connections and limit who can access stored data. No system is perfectly secure, so we keep only
        what we need.
      </p>

      <h2>Changes</h2>
      <p>If we change this policy, we&apos;ll update the date above. Big changes will be noted on the site.</p>

      <h2>Contact</h2>
      <p>Questions or requests: {mail}.</p>
    </article>
  );
}
