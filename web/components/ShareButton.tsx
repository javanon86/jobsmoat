"use client";

import { useState } from "react";

type Props = { path: string; title: string; text?: string; label?: string };

export default function ShareButton({ path, title, text, label }: Props) {
  const [copied, setCopied] = useState(false);

  async function share() {
    const url = new URL(path, window.location.origin).toString();
    try {
      if (navigator.share) {
        await navigator.share({ title, text, url });
        return;
      }
      await navigator.clipboard.writeText(text ? `${text} ${url}` : url);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      /* share sheet dismissed */
    }
  }

  if (label) {
    return (
      <button type="button" className="button button-secondary" onClick={share}>
        {copied ? "Link copied" : label}
      </button>
    );
  }

  return (
    <button type="button" className="icon-button" onClick={share} aria-label={copied ? "Link copied" : "Share this job"} title={copied ? "Link copied" : "Share"}>
      {copied ? (
        <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
          <path d="M4 10.5l4 4 8-9" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      ) : (
        <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
          <path d="M10 3v10M6 7l4-4 4 4M4 12v4h12v-4" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      )}
    </button>
  );
}
