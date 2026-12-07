// Free New York State training and career help, shown on the training page.
const RESOURCES = [
  {
    name: "New York State Career Centers",
    what: "Free career counseling, workshops and training vouchers at 90+ centers statewide.",
    href: "https://www.labor.ny.gov/career-center-locator",
  },
  {
    name: "NYS Registered Apprenticeship",
    what: "Earn while you learn in the trades, healthcare and more. Paid job plus classroom training.",
    href: "https://dol.ny.gov/apprenticeship/become-apprentice",
  },
  {
    name: "SUNY Apprenticeship Programs",
    what: "Apprenticeship classes at SUNY campuses, often with help paying for training.",
    href: "https://suny.edu/apprenticeship",
  },
  {
    name: "NYC Workforce1 Career Centers",
    what: "For NYC residents 18+: free job training, career coaching and job matching in all five boroughs.",
    href: "https://www.nyc.gov/workforce1",
  },
  {
    name: "NYC Construction Site Safety Training",
    what: "Free 40-hour SST training and card for NYC residents, required on most city job sites.",
    href: "https://www.nyc.gov/sst",
  },
];

export default function NyResources() {
  return (
    <section className="ny-resources" aria-labelledby="ny-resources-title">
      <h2 id="ny-resources-title">Free help in New York</h2>
      <ul>
        {RESOURCES.map((r) => (
          <li key={r.href}>
            <a href={r.href} target="_blank" rel="noopener noreferrer" className="text-link">
              {r.name} ↗
            </a>
            <p className="muted">{r.what}</p>
          </li>
        ))}
      </ul>
    </section>
  );
}
