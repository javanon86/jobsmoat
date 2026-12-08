/**
 * Coming-soon mode. The public site shows only a holding page (plus the pages the crawler,
 * privacy and terms links point to) until JOBSMOAT_LIVE=true is set in Vercel.
 * Set JOBSMOAT_PREVIEW_KEY in Vercel and open https://jobsmoat.com/?preview=<key> once to
 * use the full site yourself; a cookie keeps you in for 90 days.
 */
export const PREVIEW_COOKIE = "jm_preview";
export const COMING_SOON_HEADER = "x-jm-coming-soon";
export const OPEN_WHILE_SOON = new Set(["/", "/bot", "/privacy", "/terms", "/moat-score"]);

export function comingSoon(): boolean {
  return process.env.JOBSMOAT_LIVE !== "true";
}

export function previewKey(): string | null {
  const key = process.env.JOBSMOAT_PREVIEW_KEY;
  return key && key.length >= 12 ? key : null;
}
