import type { Metadata } from "next";
import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import Inbox from "@/components/messages/Inbox";
import ThreadView from "@/components/messages/ThreadView";
import { getViewer, loginHref } from "@/lib/auth";
import { getThread, listThreads } from "@/lib/messages";

export const metadata: Metadata = { title: "Messages · JobsMoat", robots: { index: false } };
export const dynamic = "force-dynamic";

// What the applicant sees for each hiring step
const SEEKER_STATUS: Record<string, string> = {
  new: "Sent",
  reviewing: "Being reviewed",
  interviewing: "Interviewing",
  offer: "Offer",
  hired: "Hired",
  not_selected: "Not selected",
  withdrawn: "Withdrawn",
};

export default async function ThreadPage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  const viewer = await getViewer();
  if (!viewer) redirect(loginHref(`/messages/${id}`));
  const thread = await getThread(id);
  if (!thread) notFound();
  // the employer's side of this conversation lives in the employer workspace
  if (thread.applicant_id !== viewer.id) redirect(`/employers/messages/${id}`);
  const threads = await listThreads(viewer.id, "seeker");
  return (
    <div className="messages-page has-thread">
      <h1>Messages</h1>
      <div className="messages-layout">
        <Inbox threads={threads} hrefBase="/messages" side="seeker" activeId={id} empty={null} />
        <div>
          <Link href="/messages" className="back-link thread-back">
            ← All messages
          </Link>
          <ThreadView thread={thread} viewerId={viewer.id} side="seeker" back={`/messages/${id}`} statusLabel={SEEKER_STATUS[thread.status] || thread.status} />
        </div>
      </div>
    </div>
  );
}
