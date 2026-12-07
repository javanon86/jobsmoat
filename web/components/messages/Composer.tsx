"use client";

import { useActionState, useEffect, useRef } from "react";
import { sendMessage, type MessageState } from "@/app/messages/actions";

export default function Composer({ applicationId, back, placeholder }: { applicationId: number; back: string; placeholder: string }) {
  const [state, action, pending] = useActionState<MessageState, FormData>(sendMessage, null);
  const ref = useRef<HTMLFormElement>(null);
  useEffect(() => {
    if (state?.ok) ref.current?.reset();
  }, [state]);
  return (
    <form action={action} ref={ref} className="composer">
      <input type="hidden" name="application_id" value={applicationId} />
      <input type="hidden" name="back" value={back} />
      <label htmlFor="message-body" className="sr-only">
        Message
      </label>
      <textarea id="message-body" name="body" rows={3} maxLength={4000} placeholder={placeholder} required />
      <div className="composer-row">
        {state && !state.ok ? <span className="signup-error">{state.message}</span> : <span />}
        <button type="submit" className="button button-primary button-sm" disabled={pending}>
          {pending ? "Sending…" : "Send"}
        </button>
      </div>
    </form>
  );
}
