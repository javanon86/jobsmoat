"use client";

import Link from "next/link";
import { useActionState, useEffect, useState, useTransition } from "react";
import { previewMoat, savePost, type FormState } from "@/app/employers/actions";
import { BAND_LABEL } from "@/lib/format";

export type PostValues = {
  id?: number;
  title: string;
  city: string;
  workplace_type: string;
  employment_type: string;
  salary_min: string;
  salary_max: string;
  salary_period: string;
  description: string;
  sponsor_plan: string;
};

type Preview = Awaited<ReturnType<typeof previewMoat>>;

const PLANS = [
  { value: "free", name: "Free", price: "$0", blurb: "Listed in search across New York." },
  { value: "standard", name: "Sponsored", price: "Pay per application", blurb: "Shown above free jobs. Launching soon: we'll contact you before any charge." },
  { value: "premium", name: "Featured", price: "Pay per application", blurb: "Sponsored, plus a spot in regional job lists. Launching soon." },
];

export default function PostForm({ values, companyName }: { values: PostValues; companyName: string }) {
  const [state, action, pending] = useActionState<FormState, FormData>(savePost, null);
  const v = { ...values, ...(state?.fields ?? {}) } as PostValues & Record<string, string>;
  const [title, setTitle] = useState(v.title);
  const [preview, setPreview] = useState<Preview>(null);
  const [, startTransition] = useTransition();

  useEffect(() => {
    const t = setTimeout(() => startTransition(async () => setPreview(await previewMoat(title))), 350);
    return () => clearTimeout(t);
  }, [title]);

  return (
    <form action={action} className="post-form">
      {values.id && <input type="hidden" name="id" value={values.id} />}
      <div className="post-form-main">
        <section className="ws-card">
          <h2>Job basics</h2>
          <label className="field">
            <span>Job title *</span>
            <input name="title" value={title} onChange={(e) => setTitle(e.target.value)} required maxLength={120} placeholder="e.g. Licensed Electrician" />
          </label>
          <p className="muted small">Hiring for {companyName}</p>
          <div className="form-row-2">
            <label className="field">
              <span>City or town in New York *</span>
              <input name="city" defaultValue={v.city} required maxLength={80} placeholder="e.g. Rochester" />
            </label>
            <label className="field">
              <span>Where the work happens *</span>
              <select name="workplace_type" defaultValue={v.workplace_type || "onsite"}>
                <option value="onsite">On-site</option>
                <option value="hybrid">Hybrid</option>
                <option value="remote">Remote (New York based)</option>
              </select>
            </label>
          </div>
          <label className="field">
            <span>Job type *</span>
            <select name="employment_type" defaultValue={v.employment_type || "full_time"}>
              <option value="full_time">Full time</option>
              <option value="part_time">Part time</option>
              <option value="contract">Contract</option>
              <option value="temporary">Temporary</option>
              <option value="internship">Internship or apprenticeship</option>
            </select>
          </label>
        </section>

        <section className="ws-card">
          <h2>Pay range *</h2>
          <p className="muted small">New York law requires the pay range in every job ad. Use the real range you&apos;d pay.</p>
          <div className="pay-row">
            <label className="field">
              <span>From</span>
              <div className="money">
                <span aria-hidden="true">$</span>
                <input name="salary_min" defaultValue={v.salary_min} inputMode="decimal" required placeholder="28" />
              </div>
            </label>
            <label className="field">
              <span>To</span>
              <div className="money">
                <span aria-hidden="true">$</span>
                <input name="salary_max" defaultValue={v.salary_max} inputMode="decimal" placeholder="42" />
              </div>
            </label>
            <label className="field">
              <span>Per</span>
              <select name="salary_period" defaultValue={v.salary_period || "hour"}>
                <option value="hour">Hour</option>
                <option value="year">Year</option>
              </select>
            </label>
          </div>
        </section>

        <section className="ws-card">
          <h2>Description *</h2>
          <label className="field">
            <span className="sr-only">Job description</span>
            <textarea
              name="description"
              defaultValue={v.description}
              rows={12}
              maxLength={10000}
              required
              placeholder={"What the job is, a typical day, required licenses or training, schedule, and benefits.\n\nLeave a blank line between paragraphs."}
            />
          </label>
        </section>

        <section className="ws-card">
          <h2>Plan</h2>
          <div className="plan-choices">
            {PLANS.map((p) => (
              <label key={p.value} className="plan-choice">
                <input type="radio" name="sponsor_plan" value={p.value} defaultChecked={(v.sponsor_plan || "free") === p.value} />
                <span>
                  <strong>{p.name}</strong> <span className="muted">· {p.price}</span>
                  <span className="plan-blurb">{p.blurb}</span>
                </span>
              </label>
            ))}
          </div>
          <Link href="/employers/pricing" className="text-link small">
            Compare plans
          </Link>
        </section>

        {state && !state.ok && (
          <p className="notice is-error" role="alert">
            {state.message}
          </p>
        )}
        <div className="button-row">
          <button type="submit" className="button button-primary" disabled={pending}>
            {pending ? "Saving…" : values.id ? "Save changes" : "Post job for review"}
          </button>
          <Link href="/employers/jobs" className="button button-secondary">
            Cancel
          </Link>
        </div>
      </div>

      <aside className="post-form-side">
        <div className={`ws-card moat-preview${preview ? ` moat-${preview.band}` : ""}`}>
          <p className="eyebrow">Moat Score preview</p>
          {preview ? (
            <>
              <p className="moat-preview-score">
                <strong>{preview.score}</strong>
                <span>/100 · {BAND_LABEL[preview.band]}</span>
              </p>
              {preview.occupation && <p className="small">Matched to: {preview.occupation}</p>}
              <ul className="moat-reasons small">
                {preview.reasons.map((r) => (
                  <li key={r}>{r}</li>
                ))}
              </ul>
            </>
          ) : (
            <p className="muted small">Type a job title to see how job seekers will see this role.</p>
          )}
          <p className="muted small">
            The score comes from the job title and public occupation data. You can&apos;t buy or change it. Job seekers trust it for
            that reason.
          </p>
        </div>
        <div className="ws-card">
          <p className="eyebrow">What happens next</p>
          <ol className="steps small">
            <li>We review your post, usually within one business day.</li>
            <li>It goes live in search across New York with its Moat Score.</li>
            <li>Candidates apply on JobsMoat. You see them under Candidates and can message them.</li>
          </ol>
        </div>
      </aside>
    </form>
  );
}
