import Link from "next/link";
import { notFound, redirect } from "next/navigation";
import Inbox from "@/components/messages/Inbox";
import ThreadView from "@/components/messages/ThreadView";
import CandidateStatusSelect from "@/components/employer/StatusSelect";
import { CANDIDATE_STATUS, requireEmployer } from "@/lib/employer";
import { getThread, listThreads } from "@/lib/messages";

export default async function EmployerThreadPage({ params }: { params: Promise<{ id: string }> }) {
  const id = Number((await params).id);
  const { viewer } = await requireEmployer(`/employers/messages/${id}`);
  const thread = await getThread(id);
  if (!thread) notFound();
  if (thread.job?.posted_by !== viewer.id) redirect(`/messages/${id}`);
  const threads = await listThreads(viewer.id, "employer");
  return (
    <div className="ws-page messages-page has-thread">
      <header className="ws-head">
        <h1>Messages</h1>
      </header>
      <div className="messages-layout">
        <Inbox threads={threads} hrefBase="/employers/messages" side="employer" activeId={id} empty={null} />
        <div>
          <Link href="/employers/messages" className="back-link thread-back">
            ← All messages
          </Link>
          <ThreadView
            thread={thread}
            viewerId={viewer.id}
            side="employer"
            back={`/employers/messages/${id}`}
            statusLabel={CANDIDATE_STATUS[thread.status] || thread.status}
            aside={
              <div className="thread-tools">
                {thread.resume_name && (
                  <a href={`/employers/candidates/${thread.id}/resume`} target="_blank" rel="noopener" className="button button-secondary button-sm">
                    Resume
                  </a>
                )}
                <CandidateStatusSelect id={thread.id} status={thread.status} />
              </div>
            }
          />
        </div>
      </div>
    </div>
  );
}
