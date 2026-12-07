import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import MoatBadge from "@/components/MoatBadge";
import { deleteAccount, deleteResume, hideJob, toggleSavedJob, updateApplication } from "@/app/account/actions";
import ForYouPrefs from "@/components/ForYouPrefs";
import ConsentForm from "@/components/ConsentForm";
import { signOut } from "@/app/login/actions";
import { getViewer, loginHref } from "@/lib/auth";
import { locationLine } from "@/lib/format";
import type { Job } from "@/lib/jobs";
import { supabaseForUser } from "@/lib/supabase/server";
import { ProfileForm, ResumeForm, StatusSelect } from "./ProfileForms";

export const metadata: Metadata = { title: "Your profile · JobsMoat", robots: { index: false } };
export const dynamic = "force-dynamic";

type Props = { searchParams: Promise<Record<string, string | undefined>> };

const JOB_FIELDS = "id,title,company,location_text,city,state,workplace_type,moat_score,moat_band";
type JobSummary = Pick<Job, "id" | "title" | "company" | "location_text" | "city" | "state" | "workplace_type" | "moat_score" | "moat_band">;
type SavedRow = { created_at: string; job: JobSummary | null };
type AppRow = { job_id: number; status: string; updated_at: string; job: JobSummary | null };

// The employer's hiring step, for jobs applied to on JobsMoat
const DIRECT_STATUS: Record<string, string> = {
  new: "Sent",
  reviewing: "Being reviewed",
  interviewing: "Interviewing",
  offer: "Offer",
  hired: "Hired",
  not_selected: "Not selected",
  withdrawn: "Withdrawn",
};

const dateFmt = new Intl.DateTimeFormat("en-US", { month: "short", day: "numeric", year: "numeric" });

function JobLine({ job }: { job: JobSummary }) {
  return (
    <div className="profile-job">
      <MoatBadge score={job.moat_score} band={job.moat_band} />
      <div>
        <Link href={`/jobs/${job.id}`} className="profile-job-title">
          {job.title}
        </Link>
        <p className="muted">{[job.company, locationLine(job as Job)].filter(Boolean).join(" · ")}</p>
      </div>
    </div>
  );
}

export default async function ProfilePage({ searchParams }: Props) {
  const viewer = await getViewer();
  if (!viewer) redirect(loginHref("/profile"));
  const params = await searchParams;
  const db = (await supabaseForUser())!;

  const [{ data: profile }, { data: saved }, { data: apps }, { data: prefs }, { data: direct }, { data: hidden }] = await Promise.all([
    db.from("profiles").select("full_name,current_job,location,resume_name,resume_uploaded_at").eq("id", viewer.id).maybeSingle(),
    db.from("saved_jobs").select(`created_at, job:jobs(${JOB_FIELDS})`).order("created_at", { ascending: false }).limit(100),
    db.from("applications").select(`job_id,status,updated_at, job:jobs(${JOB_FIELDS})`).order("updated_at", { ascending: false }).limit(200),
    db.from("profiles").select("desired_pay,desired_pay_period,commute_from,consent_checkins,consent_research").eq("id", viewer.id).maybeSingle(),
    db.from("job_applications").select("id,job_id,status").eq("applicant_id", viewer.id).limit(500),
    db.from("hidden_jobs").select(`created_at, job:jobs(${JOB_FIELDS})`).eq("user_id", viewer.id).order("created_at", { ascending: false }).limit(50),
  ]);
  // Jobs applied to on JobsMoat: the employer's hiring step and the conversation
  const directByJob = new Map(((direct ?? []) as { id: number; job_id: number; status: string }[]).map((d) => [d.job_id, d]));
  const hiddenRows = ((hidden ?? []) as unknown as SavedRow[]).filter((r) => r.job);
  const savedRows = ((saved ?? []) as unknown as SavedRow[]).filter((r) => r.job);
  const appRows = (apps ?? []) as unknown as AppRow[];
  const p = profile ?? { full_name: null, current_job: null, location: null, resume_name: null, resume_uploaded_at: null };
  const checkHref = p.current_job
    ? `/my-moves?${new URLSearchParams({ job: p.current_job, ...(p.location ? { l: p.location } : {}) })}`
    : null;

  return (
    <div className="profile-page">
      <header className="profile-head">
        <div>
          <h1>{p.full_name ? `Hi, ${p.full_name.split(" ")[0]}` : "Your profile"}</h1>
          <p className="muted">
            {viewer.email} ·{" "}
            <Link href="/login/forgot?next=%2Fprofile" className="text-link">
              Change password
            </Link>
          </p>
          {params.password === "updated" && <p className="form-ok">Your password was updated.</p>}
        </div>
        <form action={signOut}>
          <button type="submit" className="button">
            Log out
          </button>
        </form>
      </header>

      <section className="profile-card">
        <h2>About you</h2>
        <ProfileForm profile={p} />
        {checkHref && (
          <p className="profile-hint">
            <Link href={checkHref} className="text-link">
              See the Moat Score and best moves for {p.current_job} →
            </Link>
          </p>
        )}
      </section>

      <section className="profile-card" id="preferences">
        <h2>Jobs for you</h2>
        <p className="muted">Your home page shows jobs near where you commute from and at or above the pay you want.</p>
        <ForYouPrefs pay={prefs?.desired_pay ? Number(prefs.desired_pay) : null} period={prefs?.desired_pay_period ?? null} commute={prefs?.commute_from ?? null} />
      </section>

      <section className="profile-card" id="resume">
        <h2>Resume</h2>
        {p.resume_name ? (
          <div className="resume-current">
            <p>
              <strong>{p.resume_name}</strong>
              {p.resume_uploaded_at && <span className="muted"> · uploaded {dateFmt.format(new Date(p.resume_uploaded_at))}</span>}
            </p>
            <div className="resume-actions">
              <a href="/profile/resume" target="_blank" rel="noopener" className="text-link">
                View
              </a>
              <form action={deleteResume}>
                <button type="submit" className="link-button">
                  Remove
                </button>
              </form>
            </div>
          </div>
        ) : (
          <p className="muted">Keep your resume here so it&apos;s ready when you apply. Only you can see it.</p>
        )}
        {params.resume_error && <p className="signup-error">Couldn&apos;t open your resume. Please try again.</p>}
        <ResumeForm hasResume={Boolean(p.resume_name)} />
      </section>

      <section className="profile-card" id="saved">
        <h2>Saved jobs {savedRows.length > 0 && <span className="count">{savedRows.length}</span>}</h2>
        {savedRows.length === 0 ? (
          <p className="muted">
            Tap <strong>Save</strong> on any job to keep it here. <Link href="/" className="text-link">Find jobs</Link>
          </p>
        ) : (
          <ul className="profile-list">
            {savedRows.map(({ job }) => (
              <li key={job!.id}>
                <JobLine job={job!} />
                <div className="profile-row-actions">
                  <a href={`/apply/${job!.id}`} target="_blank" rel="noopener" className="button button-primary button-sm">
                    Apply
                  </a>
                  <form action={toggleSavedJob}>
                    <input type="hidden" name="job_id" value={job!.id} />
                    <input type="hidden" name="saved" value="1" />
                    <input type="hidden" name="back" value="/profile" />
                    <button type="submit" className="link-button">
                      Remove
                    </button>
                  </form>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className="profile-card">
        <h2>Applications {appRows.length > 0 && <span className="count">{appRows.length}</span>}</h2>
        {appRows.length === 0 ? (
          <p className="muted">Jobs you apply to from JobsMoat show up here so you can track where each one stands.</p>
        ) : (
          <ul className="profile-list">
            {appRows.map((row) => (
              <li key={row.job_id}>
                {row.job ? (
                  <JobLine job={row.job} />
                ) : (
                  <p className="muted">This job is no longer listed.</p>
                )}
                <div className="profile-row-actions">
                  {directByJob.has(row.job_id) ? (
                    <Link href={`/messages/${directByJob.get(row.job_id)!.id}`} className="button button-secondary button-sm">
                      {DIRECT_STATUS[directByJob.get(row.job_id)!.status] || "Applied"} · Messages
                    </Link>
                  ) : (
                    <StatusSelect jobId={row.job_id} status={row.status} />
                  )}
                  <form action={updateApplication}>
                    <input type="hidden" name="job_id" value={row.job_id} />
                    <input type="hidden" name="remove" value="1" />
                    <button type="submit" className="link-button" aria-label="Remove from applications">
                      Remove
                    </button>
                  </form>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      {hiddenRows.length > 0 && (
        <section className="profile-card" id="hidden">
          <h2>
            Not interested <span className="count">{hiddenRows.length}</span>
          </h2>
          <p className="muted">These jobs are hidden from your lists.</p>
          <ul className="profile-list">
            {hiddenRows.map(({ job }) => (
              <li key={job!.id}>
                <JobLine job={job!} />
                <form action={hideJob}>
                  <input type="hidden" name="job_id" value={job!.id} />
                  <input type="hidden" name="undo" value="1" />
                  <input type="hidden" name="back" value="/profile" />
                  <button type="submit" className="link-button">
                    Show again
                  </button>
                </form>
              </li>
            ))}
          </ul>
        </section>
      )}

      <section className="profile-card" id="choices">
        <h2>Check-ins and your data</h2>
        <p className="muted">Both are optional, and you can change them anytime.</p>
        <ConsentForm checkins={Boolean(prefs?.consent_checkins)} research={Boolean(prefs?.consent_research)} />
      </section>

      <section className="profile-card profile-danger" id="delete">
        <h2>Delete account</h2>
        <p className="muted">
          Permanently deletes your profile, resume, saved jobs and applications. This can&apos;t be undone.
        </p>
        {params.delete_error && <p className="signup-error">Something went wrong. Please try again.</p>}
        <form action={deleteAccount} className="delete-form">
          <label htmlFor="confirm-delete">
            Type <strong>DELETE</strong> to confirm
          </label>
          <input id="confirm-delete" name="confirm" autoComplete="off" required />
          <button type="submit" className="button button-danger">
            Delete my account
          </button>
          {params.confirm && <p className="signup-error">Please type DELETE to confirm.</p>}
        </form>
      </section>
    </div>
  );
}
