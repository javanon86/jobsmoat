"use client";

import { useActionState } from "react";
import { sendPasswordReset, type AuthState } from "../actions";

export default function ForgotForm() {
  const [state, action, pending] = useActionState<AuthState, FormData>(sendPasswordReset, null);
  if (state?.ok) {
    return (
      <div className="auth-notice" role="status">
        <p className="auth-notice-title">Check your email</p>
        <p>{state.message}</p>
      </div>
    );
  }
  return (
    <form action={action} className="auth-form">
      <div className="auth-field">
        <label htmlFor="forgot-email">Email address</label>
        <input id="forgot-email" type="email" name="email" placeholder="Enter email address" required autoComplete="email" />
      </div>
      <button type="submit" className="button button-primary auth-submit" disabled={pending}>
        {pending ? "Sending…" : "Send reset link"}
      </button>
      {state && !state.ok && (
        <p className="signup-error" role="alert">
          {state.message}
        </p>
      )}
    </form>
  );
}
