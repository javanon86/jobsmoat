import Link from "next/link";

function PersonIcon() {
  return (
    <svg viewBox="0 0 20 20" width="20" height="20" aria-hidden="true">
      <path d="M10 10a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7zM3.5 17c.8-3 3.4-4.5 6.5-4.5s5.7 1.5 6.5 4.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

/** Desktop header: Sign up + Log in, or a Profile link once signed in. */
export default function AccountLink({ signedIn }: { signedIn: boolean }) {
  return signedIn ? (
    <div className="account-buttons">
      <Link href="/profile" className="account-link is-signed-in">
        <PersonIcon />
        <span>Profile</span>
      </Link>
    </div>
  ) : (
    <div className="account-buttons">
      <Link href="/login?mode=signup" className="button button-primary button-sm">
        Sign up
      </Link>
      <Link href="/login" className="button button-outline button-sm">
        Log in
      </Link>
    </div>
  );
}
