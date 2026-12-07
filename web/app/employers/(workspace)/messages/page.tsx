import Inbox from "@/components/messages/Inbox";
import { requireEmployer } from "@/lib/employer";
import { listThreads } from "@/lib/messages";

export default async function EmployerMessagesPage() {
  const { viewer } = await requireEmployer("/employers/messages");
  const threads = await listThreads(viewer.id, "employer");
  return (
    <div className="ws-page messages-page">
      <header className="ws-head">
        <h1>Messages</h1>
      </header>
      <div className="messages-layout">
        <Inbox
          threads={threads}
          hrefBase="/employers/messages"
          side="employer"
          empty={
            <>
              <p>
                <strong>No conversations yet</strong>
              </p>
              <p className="muted">Each person who applies gets a conversation here. You can message them from Candidates too.</p>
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
