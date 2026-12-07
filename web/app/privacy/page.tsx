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
          <strong>Your welcome answers.</strong> After you create an account we ask, optionally, where you are in your
          job search, what job you&apos;re leaving or last had, and where in New York you&apos;re looking. We store the
          Moat Score of that job with your answers.
        </li>
        <li>
          <strong>How you use JobsMoat.</strong> We record pages you visit, what you search for (job titles and
          places), which jobs you open, save or apply to, the job titles you check, the website that sent you (only its
          name, such as google.com) and whether you use a phone or a computer. We tie these to a random code stored in a
          cookie, and to your account if you&apos;re signed in. We don&apos;t record your IP address with them.
        </li>
        <li>
          <strong>Basic technical data.</strong> Like most websites, our hosting provider keeps short-lived server logs
          (such as IP address, browser type and pages requested) to run and secure the site.
        </li>
      </ul>
      <p>
        We use two kinds of cookies, both our own: the cookies that keep you signed in, and the random code above, which
        lets us count visits and see how people use the site (it also remembers which partner or link sent you, for up
        to 90 days). We don&apos;t use advertising cookies or third-party trackers. An account is optional: you can
        search jobs and check your Moat Score without one.
      </p>

      <h2>Check-ins and research (only if you agree)</h2>
      <p>
        When you sign up we ask two separate questions. Both are off unless you turn them on, and you can change either
        one anytime on your profile:
      </p>
      <ul>
        <li>
          <strong>Check-ins.</strong> If you agree, we email you a short check-in about 30, 90 and 180 days later asking
          how your job search is going, for example whether you found a job and what kind.
        </li>
        <li>
          <strong>Research.</strong> If you agree, we include your answers and check-ins, without your name, email or
          other contact details, in reports about New York jobs for workforce boards and researchers. Reports only show
          groups of 10 or more people.
        </li>
      </ul>
      <p>We keep a record of each choice you make and the exact wording you saw.</p>

      <h2>How we use it</h2>
      <ul>
        <li>To show job listings, Moat Scores, career moves and training near you.</li>
        <li>To run your account: your profile, resume, saved jobs and application tracker.</li>
        <li>To send the job alerts you signed up for. Every email has an unsubscribe link.</li>
        <li>To keep the site working, secure and free of abuse, and to understand which features help people.</li>
        <li>
          To produce counts about the New York job market (such as which jobs people search for most), and, only if you
          agreed, the research reports described above.
        </li>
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
        jobs, applications, welcome answers and consent records right away; the usage records described above stay only
        as anonymous counts, no longer tied to you. We keep alert sign-ups until you unsubscribe or ask us to delete them. Server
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
