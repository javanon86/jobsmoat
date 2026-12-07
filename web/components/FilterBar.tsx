"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useState, useTransition } from "react";
import { NY_REGIONS } from "@/lib/regions";

type Option = { value: string; label: string };

const FILTERS: { name: string; label: string; options: Option[]; defaultValue?: string }[] = [
  {
    name: "moat",
    label: "Moat Score",
    options: [
      { value: "", label: "All scores" },
      { value: "55", label: "Moderate or better (55+)" },
      { value: "75", label: "Strong moat only (75+)" },
    ],
  },
  {
    name: "region",
    label: "New York region",
    options: [{ value: "", label: "All of New York" }, ...NY_REGIONS.map((r) => ({ value: r, label: r }))],
  },
  {
    name: "workplace",
    label: "Workplace type",
    options: [
      { value: "", label: "Any workplace" },
      { value: "onsite", label: "On-site" },
      { value: "hybrid", label: "Hybrid" },
      { value: "remote", label: "Remote" },
    ],
  },
  {
    name: "posted",
    label: "Date posted",
    options: [
      { value: "", label: "Any time" },
      { value: "1", label: "Last 24 hours" },
      { value: "3", label: "Last 3 days" },
      { value: "7", label: "Last 7 days" },
      { value: "14", label: "Last 14 days" },
    ],
  },
  {
    name: "type",
    label: "Job type",
    options: [
      { value: "", label: "Any job type" },
      { value: "full_time", label: "Full time" },
      { value: "part_time", label: "Part time" },
      { value: "contract", label: "Contract" },
      { value: "temporary", label: "Temporary" },
    ],
  },
  {
    name: "sort",
    label: "Sort by",
    options: [
      { value: "", label: "Highest Moat Score" },
      { value: "new", label: "Newest first" },
    ],
  },
];

export default function FilterBar() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const [pending, startTransition] = useTransition();
  const [open, setOpen] = useState(false);

  function update(name: string, value: string) {
    const next = new URLSearchParams(params.toString());
    if (value === "") next.delete(name);
    else next.set(name, value);
    next.delete("page");
    next.delete("job");
    startTransition(() => router.replace(`${pathname}${next.size ? `?${next}` : ""}`, { scroll: false }));
  }

  const activeCount = FILTERS.filter((f) => params.get(f.name) && params.get(f.name) !== f.defaultValue).length;
  const active = activeCount > 0;

  return (
    <div className="filter-area">
    <button
      type="button"
      className="filters-toggle"
      aria-expanded={open}
      aria-controls="filter-bar"
      onClick={() => setOpen((v) => !v)}
    >
      <svg viewBox="0 0 20 20" width="16" height="16" aria-hidden="true">
        <path d="M3 5h14M6 10h8M8.5 15h3" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
      </svg>
      Filters{activeCount ? ` (${activeCount})` : ""}
    </button>
    <div id="filter-bar" className={`filter-bar${open ? " is-open" : ""}`} aria-busy={pending}>
      {FILTERS.map((f) => (
        <label key={f.name} className={`filter${params.get(f.name) && params.get(f.name) !== f.defaultValue ? " is-active" : ""}`}>
          <span className="sr-only">{f.label}</span>
          <select value={params.get(f.name) ?? f.defaultValue ?? ""} onChange={(e) => update(f.name, e.target.value)}>
            {f.options.map((o) => (
              <option key={o.value} value={o.value}>
                {o.label}
              </option>
            ))}
          </select>
        </label>
      ))}
      {active && (
        <button
          type="button"
          className="reset-link"
          onClick={() => {
            const next = new URLSearchParams();
            for (const k of ["q", "l"]) if (params.get(k)) next.set(k, params.get(k)!);
            startTransition(() => router.replace(`${pathname}${next.size ? `?${next}` : ""}`, { scroll: false }));
          }}
        >
          Reset
        </button>
      )}
    </div>
    </div>
  );
}
