"use client";

import { usePathname, useSearchParams } from "next/navigation";
import { useEffect, useRef } from "react";

type Props = {
  type: "search" | "job_view" | "check_job";
  job_id?: number | null;
  query?: string | null;
  place?: string | null;
  result_count?: number | null;
  moat_score?: number | null;
};

function send(data: Record<string, unknown>) {
  try {
    const body = JSON.stringify(data);
    if (navigator.sendBeacon) navigator.sendBeacon("/api/t", new Blob([body], { type: "application/json" }));
    else void fetch("/api/t", { method: "POST", body, keepalive: true, headers: { "content-type": "application/json" } });
  } catch {
    // tracking never gets in anyone's way
  }
}

/** Records one usage event when it appears (and again if what it describes changes). */
export default function Track(props: Props) {
  const pathname = usePathname();
  const key = JSON.stringify(props);
  const last = useRef<string | null>(null);
  useEffect(() => {
    if (last.current === key) return;
    last.current = key;
    send({ ...props, path: pathname });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [key, pathname]);
  return null;
}

/** One page_view per page, with where the visitor came from on their first page. */
export function PageViews() {
  const pathname = usePathname();
  const params = useSearchParams();
  const first = useRef(true);
  useEffect(() => {
    const qs = params.toString();
    send({
      type: "page_view",
      path: qs ? `${pathname}?${qs}`.slice(0, 300) : pathname,
      referrer: first.current ? document.referrer : null,
      utm_source: params.get("utm_source"),
      utm_campaign: params.get("utm_campaign"),
      ref_code: params.get("ref"),
    });
    first.current = false;
  }, [pathname, params]);
  return null;
}
