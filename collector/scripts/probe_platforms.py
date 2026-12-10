"""One-off check of hiring systems that blue-collar employers use, before building readers.

For each platform it reports:
  * how big it looks in Common Crawl (index pages for its URL pattern, employers seen in a sample)
  * whether robots.txt lets JobsMoatBot read a job list on a few of those employers
  * whether a public job list answers, and roughly how many jobs it holds

It sends a handful of polite requests per platform (robots.txt first, paced, our own user
agent) and never retries a refusal. Output: a Markdown table on stdout and in probe.md.

    python scripts/probe_platforms.py [platform ...]
"""

from __future__ import annotations

import json
import logging
import re
import sys
from collections import Counter
from dataclasses import dataclass
from typing import Callable, Optional
from urllib.parse import parse_qs, urlparse

import requests

from jobsmoat_collector.discovery import CommonCrawl
from jobsmoat_collector.sources.base import BOARD_RETRY_STATUSES, Robots, make_session

log = logging.getLogger("probe")


@dataclass
class Platform:
    name: str
    used_by: str
    patterns: list[str]
    tenant: Callable[[str], Optional[str]]          # captured URL -> employer id
    list_url: Callable[[str], str]                  # employer id -> public job list
    kind: str = "json"                              # json | html
    method: str = "GET"
    body: Optional[dict] = None


def _host(url: str) -> str:
    return (urlparse(url).hostname or "").lower()


def _seg(url: str, i: int) -> Optional[str]:
    segs = [s for s in urlparse(url).path.split("/") if s]
    return segs[i] if len(segs) > i else None


def _sub(url: str, domain: str, skip=("www", "api", "app", "help", "support", "status")) -> Optional[str]:
    h = _host(url)
    if not h.endswith("." + domain):
        return None
    sub = h[: -len(domain) - 1]
    return None if not sub or sub in skip or "." in sub else sub


def _param(url: str, key: str) -> Optional[str]:
    vals = {k.lower(): v for k, v in parse_qs(urlparse(url).query).items()}.get(key.lower())
    return vals[0] if vals else None


PLATFORMS = [
    Platform("icims", "hospitals, retail, logistics, manufacturing", ["*.icims.com/jobs/*"],
             lambda u: _host(u) if _host(u).endswith(".icims.com") and _host(u) != "www.icims.com" else None,
             lambda t: f"https://{t}/jobs/search?ss=1&in_iframe=1", kind="html"),
    Platform("ukg", "manufacturing, healthcare, retail (UKG Pro / UltiPro)",
             ["recruiting.ultipro.com/*", "recruiting2.ultipro.com/*"],
             lambda u: (f"{_host(u)}/{_seg(u, 0)}/JobBoard/{_seg(u, 2)}"
                        if (_seg(u, 1) or "").lower() == "jobboard" and _seg(u, 2) else None),
             lambda t: f"https://{t}/?q=", kind="html"),
    Platform("paylocity", "small and mid-size employers, construction, services",
             ["recruiting.paylocity.com/recruiting/jobs/*"],
             lambda u: _seg(u, 3) if (_seg(u, 2) or "").lower() == "all" else None,
             lambda t: f"https://recruiting.paylocity.com/recruiting/jobs/All/{t}", kind="html"),
    Platform("paycom", "mid-size employers, restaurants, healthcare", ["www.paycomonline.net/v4/ats/web.php/jobs*"],
             lambda u: _param(u, "clientkey"),
             lambda t: f"https://www.paycomonline.net/v4/ats/web.php/jobs?clientkey={t}", kind="html"),
    Platform("adp", "mid-size employers of every kind (Workforce Now)",
             ["workforcenow.adp.com/mascsr/default/mdf/recruitment/recruitment.html*"],
             lambda u: _param(u, "cid"),
             lambda t: ("https://workforcenow.adp.com/mascsr/default/careercenter/public/events/staffing/v1/"
                        f"job-requisitions?cid={t}&$top=20")),
    Platform("bamboohr", "small businesses, trades contractors", ["*.bamboohr.com/careers*", "*.bamboohr.com/jobs*"],
             lambda u: _sub(u, "bamboohr.com"), lambda t: f"https://{t}.bamboohr.com/careers/list"),
    Platform("jazzhr", "small businesses, staffing, trades", ["*.applytojob.com/apply*"],
             lambda u: _sub(u, "applytojob.com"), lambda t: f"https://{t}.applytojob.com/apply", kind="html"),
    Platform("workable", "small and mid-size employers", ["apply.workable.com/*"],
             lambda u: _seg(u, 0) if _seg(u, 0) not in (None, "api", "j", "careers") else None,
             lambda t: f"https://apply.workable.com/api/v1/widget/accounts/{t}"),
    Platform("dayforce", "retail, hospitality, healthcare (Dayforce)", ["jobs.dayforcehcm.com/*"],
             lambda u: _seg(u, 1) if _seg(u, 1) else None,
             lambda t: f"https://jobs.dayforcehcm.com/en-US/{t}/CANDIDATEPORTAL", kind="html"),
    Platform("oracle", "large employers, hospitals, utilities (Oracle Recruiting Cloud)",
             ["*.oraclecloud.com/hcmUI/CandidateExperience/*"],
             lambda u: (f"{_host(u)}|{m.group(1)}" if (m := re.search(r"/sites/([A-Za-z0-9_]+)", urlparse(u).path))
                        else None),
             lambda t: ("https://{0}/hcmRestApi/resources/latest/recruitingCEJobRequisitions?onlyData=true"
                        "&expand=requisitionList&finder=findReqs;siteNumber={1},limit=25").format(*t.split("|"))),
    Platform("taleo", "large employers, hospitals, government contractors", ["*.taleo.net/careersection/*"],
             lambda u: _host(u) if _host(u).endswith(".taleo.net") else None,
             lambda t: f"https://{t}/careersection/2/jobsearch.ftl", kind="html"),
    Platform("successfactors", "large employers, manufacturing", ["*.successfactors.com/career*"],
             lambda u: f"{_host(u)}|{c}" if (c := _param(u, "company")) else None,
             lambda t: "https://{0}/career?company={1}".format(*t.split("|")), kind="html"),
    Platform("jobvite", "healthcare, mid-size employers", ["jobs.jobvite.com/*"],
             lambda u: _seg(u, 0) if _seg(u, 0) not in (None, "careers", "api") else None,
             lambda t: f"https://jobs.jobvite.com/{t}/jobs", kind="html"),
    Platform("rippling", "small and mid-size employers", ["ats.rippling.com/*"],
             lambda u: _seg(u, 0) if _seg(u, 0) not in (None, "api") else None,
             lambda t: f"https://api.rippling.com/platform/api/ats/v1/board/{t}/jobs"),
    Platform("recruitee", "small and mid-size employers", ["*.recruitee.com/*"],
             lambda u: _sub(u, "recruitee.com"), lambda t: f"https://{t}.recruitee.com/api/offers/"),
    Platform("breezy", "small businesses", ["*.breezy.hr/*"],
             lambda u: _sub(u, "breezy.hr"), lambda t: f"https://{t}.breezy.hr/json"),
]


def _count_json(data) -> Optional[int]:
    """Size of the biggest list in a JSON answer, or a total field if there is one."""
    if isinstance(data, list):
        return len(data)
    if not isinstance(data, dict):
        return None
    for key in ("total", "totalCount", "count", "TotalJobCount", "meta"):
        v = data.get(key)
        if isinstance(v, int):
            return v
        if isinstance(v, dict) and isinstance(v.get("totalNumber"), int):
            return v["totalNumber"]
    best = None
    for v in data.values():
        n = _count_json(v) if isinstance(v, (list, dict)) else None
        if n is not None and (best is None or n > best):
            best = n
    return best


def probe(p: Platform, cc: CommonCrawl, crawl: str, session: requests.Session, robots: Robots,
          max_pages: int, samples: int) -> dict:
    tenants: Counter = Counter()
    index_pages = 0
    for pattern in p.patterns:
        endpoint = f"https://index.commoncrawl.org/{crawl}-index"
        base = {"url": pattern, "output": "json", "fl": "url", "filter": "=status:200"}
        info = cc._get(endpoint, {**base, "showNumPages": "true"})
        pages = int((info.json() if info else {}).get("pages") or 0)
        index_pages += pages
        for page in range(min(pages, max_pages)):
            resp = cc._get(endpoint, {**base, "page": page})
            for line in (resp.text.splitlines() if resp else []):
                try:
                    t = p.tenant(json.loads(line)["url"])
                except (ValueError, KeyError):
                    continue
                if t:
                    tenants[t] += 1
    results = []
    for t, _ in tenants.most_common(samples):
        url = p.list_url(t)
        row = {"tenant": t, "robots": None, "status": None, "jobs": None}
        try:
            row["robots"] = "allowed" if robots.allowed(url) else (
                "unreadable" if not robots.readable(url) else "disallowed")
            if row["robots"] == "allowed":
                robots.wait(url, minimum=2.0)
                resp = session.request(p.method, url, timeout=30, json=p.body,
                                       headers={"Accept": "application/json" if p.kind == "json" else "text/html"})
                row["status"] = resp.status_code
                if resp.ok and p.kind == "json":
                    try:
                        row["jobs"] = _count_json(resp.json())
                    except ValueError:
                        row["status"] = f"{resp.status_code} not JSON"
                elif resp.ok:
                    html = resp.text
                    row["jobs"] = f"{len(html) // 1000} KB, JobPosting={'JobPosting' in html}"
        except requests.RequestException as exc:
            row["status"] = type(exc).__name__
        results.append(row)
        log.info("%s %s: %s", p.name, t, row)
    return {"platform": p, "index_pages": index_pages, "sampled_pages": min(index_pages, max_pages * len(p.patterns)),
            "tenants_in_sample": len(tenants), "samples": results}


def main(argv: list[str]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    wanted = set(argv) or {p.name for p in PLATFORMS}
    session = make_session(retry_statuses=BOARD_RETRY_STATUSES)
    robots = Robots(session)
    cc = CommonCrawl(pause=2.0)
    crawl = cc.latest_crawls(1)[0]
    rows = [probe(p, cc, crawl, session, robots, max_pages=3, samples=4) for p in PLATFORMS if p.name in wanted]

    out = [f"# Hiring-system check ({crawl})", "",
           "| Platform | Used by | Index pages | Employers in sample | robots.txt (of samples) | Public list answered | Jobs on sampled boards |",
           "| --- | --- | --- | --- | --- | --- | --- |"]
    for r in rows:
        s = r["samples"]
        rob = Counter(x["robots"] for x in s)
        ok = sum(1 for x in s if isinstance(x["status"], int) and x["status"] == 200)
        jobs = "; ".join(str(x["jobs"]) for x in s if x["jobs"] is not None) or "-"
        out.append(f"| {r['platform'].name} | {r['platform'].used_by} | {r['index_pages']} | {r['tenants_in_sample']} "
                   f"| {', '.join(f'{k} {v}' for k, v in rob.items()) or 'no samples'} | {ok} of {len(s)} | {jobs} |")
    out += ["", "Details:", ""]
    for r in rows:
        for x in r["samples"]:
            out.append(f"- {r['platform'].name} `{x['tenant']}`: robots {x['robots']}, status {x['status']}, jobs {x['jobs']}")
    text = "\n".join(out)
    print(text)
    with open("probe.md", "w") as f:
        f.write(text + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
