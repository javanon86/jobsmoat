import Link from "next/link";
import type { ThreadSummary } from "@/lib/messages";
import { when } from "@/lib/messages";

type Props = {
  threads: ThreadSummary[];
  hrefBase: string; // "/messages" or "/employers/messages"
  side: "seeker" | "employer";
  activeId?: number;
  empty: React.ReactNode;
};

/** Conversation list: one row per application. */
export default function Inbox({ threads, hrefBase, side, activeId, empty }: Props) {
  if (threads.length === 0) return <div className="inbox-empty">{empty}</div>;
  return (
    <ul className="inbox">
      {threads.map((t) => {
        const who = side === "employer" ? t.full_name : t.job?.company || "Employer";
        const preview = t.last ? `${t.last.mine ? "You: " : ""}${t.last.body}` : side === "employer" ? "Applied. No messages yet." : "You applied. No messages yet.";
        return (
          <li key={t.id}>
            <Link href={`${hrefBase}/${t.id}`} className={`inbox-row${activeId === t.id ? " is-active" : ""}`}>
              <span className="inbox-avatar" aria-hidden="true">
                {who.slice(0, 1).toUpperCase()}
              </span>
              <span className="inbox-text">
                <span className="inbox-top">
                  <strong>{who}</strong>
                  <span className="muted">{when(t.last?.created_at || t.created_at)}</span>
                </span>
                <span className="inbox-job">{t.job?.title || "Job no longer listed"}</span>
                <span className="inbox-preview muted">{preview}</span>
              </span>
            </Link>
          </li>
        );
      })}
    </ul>
  );
}
