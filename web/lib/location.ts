import "server-only";
import { headers } from "next/headers";

/** "City, ST" from Vercel's IP location headers (US only), or "" when unknown. */
export async function visitorLocation(): Promise<string> {
  const h = await headers();
  if (h.get("x-vercel-ip-country") !== "US") return "";
  const region = h.get("x-vercel-ip-country-region") || "";
  let city = h.get("x-vercel-ip-city") || "";
  try {
    city = decodeURIComponent(city);
  } catch {
    /* keep raw */
  }
  // JobsMoat covers New York State: only pre-fill places there
  return city && region === "NY" ? `${city}, ${region}` : "";
}
