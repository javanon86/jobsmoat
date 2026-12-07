"use client";

import { useActionState } from "react";
import { PasswordField } from "../LoginForm";
import { setNewPassword, type AuthState } from "../actions";

export default function ResetForm() {
  const [state, action, pending] = useActionState<AuthState, FormData>(setNewPassword, null);
  return (
    <form action={action} className="auth-form">
      <PasswordField autoComplete="new-password" label="New password" />
      <button type="submit" className="button button-primary auth-submit" disabled={pending}>
        {pending ? "Saving…" : "Save new password"}
      </button>
      {state && !state.ok && (
        <p className="signup-error" role="alert">
          {state.message}
        </p>
      )}
    </form>
  );
}
