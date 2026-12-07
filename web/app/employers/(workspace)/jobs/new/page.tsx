import PostForm from "@/components/employer/PostForm";
import { requireEmployer } from "@/lib/employer";

type Props = { searchParams: Promise<Record<string, string | undefined>> };

export default async function NewPostPage({ searchParams }: Props) {
  const sp = await searchParams;
  const welcome = sp.welcome === "1";
  const plan = sp.plan === "standard" || sp.plan === "premium" ? sp.plan : "free";
  const { company } = await requireEmployer("/employers/jobs/new");
  return (
    <div className="ws-page">
      <header className="ws-head">
        <div>
          <p className="eyebrow">{company.name}</p>
          <h1>Post a job</h1>
        </div>
      </header>
      {welcome && (
        <p className="notice is-ok" role="status">
          Your employer account is ready. Post your first job below. It&apos;s free.
        </p>
      )}
      <PostForm
        companyName={company.name}
        values={{
          title: "",
          city: company.city || "",
          workplace_type: "onsite",
          employment_type: "full_time",
          salary_min: "",
          salary_max: "",
          salary_period: "hour",
          description: "",
          sponsor_plan: plan,
        }}
      />
    </div>
  );
}
