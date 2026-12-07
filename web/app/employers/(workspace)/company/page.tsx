import Link from "next/link";
import CompanyForm from "@/components/employer/CompanyForm";
import { requireEmployer } from "@/lib/employer";

export default async function CompanyPage() {
  const { company, viewer } = await requireEmployer("/employers/company");
  return (
    <div className="ws-page ws-narrow">
      <header className="ws-head">
        <h1>Company profile</h1>
      </header>
      <CompanyForm company={company} />
      <section className="ws-card">
        <h2>Plan and billing</h2>
        <p className="muted">
          You&apos;re on the <strong>Free</strong> plan. Sponsored and Featured jobs are launching soon. Choose one on a job post to
          request it; we&apos;ll contact you at {viewer.email} before anything is charged.
        </p>
        <Link href="/employers/pricing" className="text-link">
          Compare plans
        </Link>
      </section>
    </div>
  );
}
