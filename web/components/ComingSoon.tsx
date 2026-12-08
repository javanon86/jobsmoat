import Link from "next/link";

export default function ComingSoon() {
  return (
    <section className="coming-soon">
      <p className="coming-soon-tag">Coming soon</p>
      <h1>
        Jobs<span className="logo-accent">Moat</span>
      </h1>
      <p className="coming-soon-lead">New York jobs, each rated for how well it holds up as AI changes work.</p>
      <p className="coming-soon-note">
        We&rsquo;re building it now. <Link href="/moat-score">See how the Moat Score works</Link>.
      </p>
    </section>
  );
}
