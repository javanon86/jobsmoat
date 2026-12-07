import type { Metadata } from "next";
import Link from "next/link";
import { redirect } from "next/navigation";
import Inbox from "@/components/messages/Inbox";
import { getViewer, loginHref } from "@/lib/auth";
import { listThreads } from "@/lib/messages";

export const metadata: Metadata = { title: "Messages · JobsMoat", robots: { index: false } };
export const dynamic = "force-dynamic";

export default async function MessagesPage() {
  const viewer = await getViewer();
  if (!viewer) redirect(loginHref("/messages"));
  const threads = await listThreads(viewer.id, "seeker");
  return (
    <div className="messages-page">
      <h1>Messages</h1>
      <div className="messages-layout">
        <Inbox
          threads={threads}
          hrefBase="/messages"
          side="seeker"
          empty={
            <>
              <p>
                <strong>No messages yet</strong>
              </p>
              <p className="muted">
                When you apply to a job posted on JobsMoat, your conversation with the employer shows up here.
              </p>
              <Link href="/" className="button button-primary button-sm">
                Find jobs
              </Link>
            </>
          }
        />
        <div className="thread-placeholder">
          <p className="muted">Choose a conversation.</p>
        </div>
      </div>
    </div>
  );
}
