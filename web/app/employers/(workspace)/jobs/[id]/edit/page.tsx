import { notFound } from "next/navigation";
import PostForm from "@/components/employer/PostForm";
import { POST_FIELDS, requireEmployer, type Post } from "@/lib/employer";

export default async function EditPostPage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  const { viewer, company, db } = await requireEmployer(`/employers/jobs/${id}/edit`);
  const { data } = await db.from("jobs").select(POST_FIELDS).eq("id", id).eq("posted_by", viewer.id).maybeSingle();
  const post = data as unknown as Post | null;
  if (!post) notFound();
  return (
    <div className="ws-page">
      <header className="ws-head">
        <div>
          <p className="eyebrow">{company.name}</p>
          <h1>Edit job</h1>
        </div>
      </header>
      <p className="notice">A new title or description sends the job back for a quick review, and the Moat Score refreshes within a few hours. Pay, city and plan changes go live right away.</p>
      <PostForm
        companyName={company.name}
        values={{
          id: post.id,
          title: post.title,
          city: post.city || "",
          workplace_type: post.workplace_type || "onsite",
          employment_type: post.employment_type || "full_time",
          salary_min: post.salary_min?.toString() || "",
          salary_max: post.salary_max?.toString() || "",
          salary_period: post.salary_period || "hour",
          description: post.description || "",
          sponsor_plan: post.sponsor_plan,
        }}
      />
    </div>
  );
}
