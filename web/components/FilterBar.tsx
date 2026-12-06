"use client";

import { usePathname, useRouter, useSearchParams } from "next/navigation";
import { useTransition } from "react";

type Option = { value: string; label: string };

const FILTERS: { name: string; label: string; options: Option[]; defaultValue?: string }[] = [
  {
    name: "moat",
    label: "Moat Score",
    defaultValue: "55",
    options: [
      { value: "75", label: "Strong moat only (75+)" },
      { value: "55", label: "Moderate or better (55+)" },
      { value: "0", label: "Show all scores" },
    ],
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
      { value: "", label: "Newest first" },
      { value: "moat", label: "Highest Moat Score" },
    ],
  },
];

export default function FilterBar() {
  const router = useRouter();
  const pathname = usePathname();
  const params = useSearchParams();
  const [pending, startTransition] = useTransition();

  function update(name: string, value: string) {
    const next = new URLSearchParams(params.toString());
    if (value === "") next.delete(name);
    else next.set(name, value);
    next.delete("page");
    next.delete("job");
    startTransition(() => router.replace(`${pathname}${next.size ? `?${next}` : ""}`, { scroll: false }));
  }

  const active = FILTERS.some((f) => params.get(f.name) && params.get(f.name) !== f.defaultValue);

  return (
    <div className="filter-bar" aria-busy={pending}>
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
  );
}
