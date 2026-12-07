import Link from "next/link";
import type { Thread } from "@/lib/messages";
import { when } from "@/lib/messages";
import Composer from "./Composer";

type Props = { thread: Thread; viewerId: string; side: "seeker" | "employer"; back: string; statusLabel: string; aside?: React.ReactNode };

/** One conversation between an applicant and the employer. */
export default function ThreadView({ thread, viewerId, side, back, statusLabel, aside }: Props) {
  const other = side === "employer" ? thread.full_name : thread.job?.company || "the employer";
  return (
    <section className="thread">
      <header className="thread-head">
        <div>
          <h2>{other}</h2>
          <p className="muted">
            {thread.job ? (
              <Link href={side === "employer" ? `/employers/jobs/${thread.job.id}` : `/jobs/${thread.job.id}`} className="text-link">
                {thread.job.title}
              </Link>
            ) : (
              "Job no longer listed"
            )}{" "}
            · Applied {when(thread.created_at)} · <span className="status-pill">{statusLabel}</span>
          </p>
        </div>
        {aside}
      </header>
      <ol className="thread-messages">
        {thread.note && (
          <li className={`bubble ${side === "seeker" ? "is-mine" : ""}`}>
            <p className="bubble-label">Note with the application</p>
            <p className="pre-line">{thread.note}</p>
          </li>
        )}
        {thread.messages.map((m) => (
          <li key={m.id} className={`bubble${m.sender_id === viewerId ? " is-mine" : ""}`}>
            <p className="pre-line">{m.body}</p>
            <time className="bubble-time">{when(m.created_at, true)}</time>
          </li>
        ))}
        {!thread.note && thread.messages.length === 0 && (
          <li className="thread-empty muted">
            {side === "employer" ? `Start the conversation with ${thread.full_name}.` : "No messages yet. You can write to the employer here."}
          </li>
        )}
      </ol>
      <Composer applicationId={thread.id} back={back} placeholder={`Write to ${other}…`} />
    </section>
  );
}
