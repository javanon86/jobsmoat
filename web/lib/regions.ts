// New York State's 10 economic development regions (same as collector/jobsmoat_collector/ny.py)
export const NY_REGIONS = [
  "New York City",
  "Long Island",
  "Mid-Hudson",
  "Capital Region",
  "Central New York",
  "Finger Lakes",
  "Mohawk Valley",
  "North Country",
  "Southern Tier",
  "Western New York",
] as const;

const ALIASES: Record<string, string> = {
  "new york city": "New York City", nyc: "New York City", manhattan: "New York City",
  "long island": "Long Island", "hudson valley": "Mid-Hudson", "mid-hudson": "Mid-Hudson",
  "capital region": "Capital Region", "capital district": "Capital Region",
  "central new york": "Central New York", cny: "Central New York", "finger lakes": "Finger Lakes",
  "mohawk valley": "Mohawk Valley", "north country": "North Country", "southern tier": "Southern Tier",
  "western new york": "Western New York", wny: "Western New York",
};

/** "Long Island", "NYC", "New York, NY" -> the region they mean, if any. */
export function regionFor(text: string): string | undefined {
  const t = text.trim().toLowerCase().replace(/,\s*(ny|new york)$/, "").replace(/\s+/g, " ");
  if (t === "new york") return text.includes(",") ? "New York City" : undefined; // "New York, NY" is the city
  return ALIASES[t];
}

export function isRegion(value: string | undefined): value is string {
  return !!value && (NY_REGIONS as readonly string[]).includes(value);
}
