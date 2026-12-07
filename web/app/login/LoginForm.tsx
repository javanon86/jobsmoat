"use client";

import Link from "next/link";
import { useActionState, useState } from "react";
import {
  logInWithPassword,
  sendEmailLink,
  signInWithGoogle,
  signUpWithPassword,
  type AuthState,
  type EmailLinkState,
} from "./actions";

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

export function PasswordField({ autoComplete, label = "Password" }: { autoComplete: string; label?: string }) {
  const [show, setShow] = useState(false);
  return (
    <div className="auth-field">
      <label htmlFor="auth-password">{label}</label>
      <div className="password-wrap">
        <input
          id="auth-password"
          name="password"
          type={show ? "text" : "password"}
          placeholder={autoComplete === "new-password" ? "At least 8 characters" : "Enter password"}
          required
          minLength={autoComplete === "new-password" ? 8 : undefined}
          autoComplete={autoComplete}
        />
        <button type="button" className="password-toggle" onClick={() => setShow((v) => !v)} aria-pressed={show}>
          {show ? "Hide" : "Show"}
        </button>
      </div>
    </div>
  );
}

function EmailLinkForm({ next }: { next: string }) {
  const [state, action, pending] = useActionState<EmailLinkState, FormData>(sendEmailLink, null);
  if (state?.ok) {
    return (
      <p className="auth-notice" role="status">
        {state.message}
      </p>
    );
  }
  return (
    <form action={action} className="auth-form auth-link-form">
      <input type="hidden" name="next" value={next} />
      <input className="honeypot" type="text" name="website" tabIndex={-1} autoComplete="off" aria-hidden="true" />
      <div className="auth-field">
        <label htmlFor="link-email">Email address</label>
        <input id="link-email" type="email" name="email" placeholder="Enter email address" required autoComplete="email" />
      </div>
      <button type="submit" className="button button-outline auth-submit" disabled={pending}>
        {pending ? "Sending…" : "Email me a log-in link"}
      </button>
      {state && !state.ok && (
        <p className="signup-error" role="alert">
          {state.message}
        </p>
      )}
    </form>
  );
}

export default function AuthForm({ mode, next }: { mode: "signup" | "login"; next: string }) {
  const signup = mode === "signup";
  const [state, action, pending] = useActionState<AuthState, FormData>(signup ? signUpWithPassword : logInWithPassword, null);
  const [useLink, setUseLink] = useState(false);
  const q = `next=${encodeURIComponent(next)}`;

  if (state?.ok) {
    return (
      <div className="auth-notice" role="status">
        <p className="auth-notice-title">Check your email</p>
        <p>{state.message}</p>
        <p className="muted">No email after a minute? Check your spam folder.</p>
      </div>
    );
  }

  return (
    <div className="auth-body">
      <form action={signInWithGoogle}>
        <input type="hidden" name="next" value={next} />
        <button type="submit" className="button auth-google">
          <GoogleIcon /> Continue with Google
        </button>
      </form>

      <div className="login-or" aria-hidden="true">
        <span>or</span>
      </div>

      {useLink ? (
        <EmailLinkForm next={next} />
      ) : (
        <form action={action} className="auth-form">
          <input type="hidden" name="next" value={next} />
          <input className="honeypot" type="text" name="website" tabIndex={-1} autoComplete="off" aria-hidden="true" />
          <div className="auth-field">
            <label htmlFor="auth-email">Email address</label>
            <input id="auth-email" type="email" name="email" placeholder="Enter email address" required autoComplete="email" />
          </div>
          <PasswordField autoComplete={signup ? "new-password" : "current-password"} />
          {!signup && (
            <Link href={`/login/forgot?${q}`} className="auth-forgot">
              Forgot password?
            </Link>
          )}
          <button type="submit" className="button button-primary auth-submit" disabled={pending}>
            {pending ? (signup ? "Creating account…" : "Logging in…") : signup ? "Create account" : "Log in"}
          </button>
          {state && !state.ok && (
            <p className="signup-error" role="alert">
              {state.message}{" "}
              {/exists/.test(state.message) && <Link href={`/login?${q}`}>Log in</Link>}
            </p>
          )}
        </form>
      )}

      <p className="auth-switch">
        {signup ? (
          <Link href={`/login?${q}`}>Already have an account? Log in</Link>
        ) : (
          <Link href={`/login?mode=signup&${q}`}>New to JobsMoat? Create an account</Link>
        )}
      </p>
      {!signup && (
        <p className="auth-switch auth-switch-small">
          <button type="button" className="link-button" onClick={() => setUseLink((v) => !v)}>
            {useLink ? "Log in with a password instead" : "Email me a log-in link instead"}
          </button>
        </p>
      )}
    </div>
  );
}
