import Link from "next/link";
import { getViewer } from "@/lib/auth";

function PersonIcon() {
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
      <path d="M10 10a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM3.5 17c.8-3 3.4-4.5 6.5-4.5s5.7 1.5 6.5 4.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

export default async function AccountLink() {
  const viewer = await getViewer();
  return viewer ? (
    <Link href="/profile" className="account-link is-signed-in" aria-label="Your profile">
      <PersonIcon />
      <span className="account-label">Profile</span>
    </Link>
  ) : (
    <Link href="/login" className="account-link" aria-label="Sign up or sign in">
      <PersonIcon />
      <span className="account-label">Sign up / Sign in</span>
    </Link>
  );
}
