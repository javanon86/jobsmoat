"use client";

import { useActionState } from "react";
import { sendEmailLink, signInWithGoogle, type EmailLinkState } from "./actions";

function GoogleIcon() {
  return (
    <svg viewBox="0 0 48 48" width="20" height="20" aria-hidden="true">
      <path fill="#EA4335" d="M24 9.5c3.5 0 6.6 1.2 9.1 3.6l6.8-6.8C35.8 2.4 30.3 0 24 0 14.6 0 6.6 5.4 2.6 13.2l7.9 6.2C12.4 13.6 17.7 9.5 24 9.5z" />
      <path fill="#4285F4" d="M46.1 24.5c0-1.6-.1-3.1-.4-4.5H24v9h12.4c-.5 2.9-2.2 5.3-4.6 7l7.4 5.7c4.3-4 6.9-9.9 6.9-17.2z" />
      <path fill="#FBBC05" d="M10.5 28.6c-.5-1.4-.8-3-.8-4.6s.3-3.2.8-4.6l-7.9-6.2C.9 16.5 0 20.1 0 24s.9 7.5 2.6 10.8l7.9-6.2z" />
      <path fill="#34A853" d="M24 48c6.5 0 11.9-2.1 15.8-5.8l-7.4-5.7c-2.1 1.4-4.8 2.3-8.4 2.3-6.3 0-11.6-4.1-13.5-9.9l-7.9 6.2C6.6 42.6 14.6 48 24 48z" />
    </svg>
  );
}

export default function LoginForm({ next }: { next: string }) {
  const [state, action, pending] = useActionState<EmailLinkState, FormData>(sendEmailLink, null);

  if (state?.ok) {
    return (
      <div className="login-sent" role="status">
        <p className="login-sent-title">Check your email</p>
        <p>{state.message}</p>
        <p className="muted">No email after a minute? Check spam, or go back and try again.</p>
      </div>
    );
  }

  return (
    <div className="login-options">
      <form action={signInWithGoogle}>
        <input type="hidden" name="next" value={next} />
        <button type="submit" className="button login-google">
          <GoogleIcon /> Continue with Google
        </button>
      </form>

      <div className="login-or" aria-hidden="true">
        <span>or</span>
      </div>

      <form action={action} className="login-email">
        <input type="hidden" name="next" value={next} />
        <input className="honeypot" type="text" name="website" tabIndex={-1} autoComplete="off" aria-hidden="true" />
        <label htmlFor="login-email">Email address</label>
        <input id="login-email" type="email" name="email" placeholder="you@example.com" required autoComplete="email" />
        <button type="submit" className="button button-primary" disabled={pending}>
          {pending ? "Sending…" : "Email me a sign-in link"}
        </button>
        {state && !state.ok && (
          <p className="signup-error" role="alert">
            {state.message}
          </p>
        )}
      </form>
    </div>
  );
}
