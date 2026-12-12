"""One-off: print sample list and detail responses from each new hiring system, so parsers
can be written against real data. A few polite requests each, robots.txt checked first."""

from __future__ import annotations

import json
import re
import sys

from jobsmoat_collector.sources.base import BOARD_RETRY_STATUSES, Robots, make_session

S = make_session(retry_statuses=BOARD_RETRY_STATUSES)
R = Robots(S)


def get(url, accept="application/json", method="GET", body=None):
    if not R.allowed(url):
        print(f"ROBOTS DISALLOW {url}")
        return None
    R.wait(url, minimum=2.0)
    r = S.request(method, url, timeout=30, json=body, headers={"Accept": accept})
    print(f"\n===== {r.status_code} {url}\n{r.text[:7000]}\n===== end")
    return r


def adp():
    cid = "b2392ef7-b3a9-4810-a630-21c1c5264f12"
    base = "https://workforcenow.adp.com/mascsr/default/careercenter/public/events/staffing/v1/job-requisitions"
    r = get(f"{base}?cid={cid}&timeStamp=1&lang=en_US&locale=en_US&$top=3")
    try:
        item = r.json()["jobRequisitions"][0]["itemID"]
        get(f"{base}/{item}?cid={cid}&timeStamp=1&lang=en_US&locale=en_US")
    except Exception as exc:
        print("adp detail skipped", exc)


def paylocity():
    r = get("https://recruiting.paylocity.com/recruiting/jobs/All/82c2cc31-fe87-4023-ac2b-e0967073cc6b", "text/html")
    if r is not None:
        m = re.search(r"window\.pageData\s*=\s*(\{.*?\});\s*</script>", r.text, re.S)
        print("PAGEDATA", m.group(1)[:5000] if m else "none")
        ids = re.findall(r"/Recruiting/Jobs/Details/(\d+)", r.text)
        if ids:
            d = get(f"https://recruiting.paylocity.com/Recruiting/Jobs/Details/{ids[0]}", "text/html")
            if d is not None:
                for blk in re.findall(r'<script type="application/ld\+json">(.*?)</script>', d.text, re.S)[:2]:
                    print("LDJSON", blk[:4000])


def icims():
    host = "careers-allwayscaring.icims.com"
    r = get(f"https://{host}/jobs/search?ss=1&in_iframe=1", "text/html")
    if r is not None:
        i = r.text.find("iCIMS_JobsTable")
        print("TABLE", r.text[i:i + 6000] if i >= 0 else r.text[-6000:])
        ids = re.findall(r"/jobs/(\d+)/[^\"'?]*/job", r.text)
        if ids:
            d = get(f"https://{host}/jobs/{ids[0]}/job?in_iframe=1", "text/html")
            if d is not None:
                for blk in re.findall(r'<script type="application/ld\+json">(.*?)</script>', d.text, re.S)[:2]:
                    print("LDJSON", blk[:4000])


def oracle():
    host, site = "emit.fa.ca3.oraclecloud.com", "CX_2001"
    base = f"https://{host}/hcmRestApi/resources/latest"
    r = get(f"{base}/recruitingCEJobRequisitions?onlyData=true&expand=requisitionList.secondaryLocations"
            f"&finder=findReqs;siteNumber={site},limit=3,offset=0")
    try:
        rid = r.json()["items"][0]["requisitionList"][0]["Id"]
        get(f'{base}/recruitingCEJobRequisitionDetails?expand=all&onlyData=true&finder=ById;Id="{rid}",siteNumber={site}')
    except Exception as exc:
        print("oracle detail skipped", exc)


def workable():
    get("https://apply.workable.com/api/v1/widget/accounts/csncollision?details=true")


def bamboohr():
    r = get("https://aqt.bamboohr.com/careers/list")
    try:
        jid = r.json()["result"][0]["id"]
        get(f"https://aqt.bamboohr.com/careers/{jid}/detail")
    except Exception as exc:
        print("bamboohr detail skipped", exc)


def bamboohr_html():
    # boards whose /careers/list answered 200 but not JSON on Dec 10
    for tok in ("xencor", "yellowstone", "zicasso"):
        r = get(f"https://{tok}.bamboohr.com/careers/list")
        if r is not None:
            print("FINAL URL", r.url, "TYPE", r.headers.get("content-type"), "HISTORY", [h.status_code for h in r.history])


def smartrecruiters():
    for host in ("api.smartrecruiters.com", "jobs.smartrecruiters.com", "careers.smartrecruiters.com"):
        r = S.get(f"https://{host}/robots.txt", timeout=30)
        print(f"\n===== ROBOTS {host} {r.status_code}\n{r.text[:3000]}\n===== end")
    get("https://careers.smartrecruiters.com/BoschGroup", "text/html")
    get("https://jobs.smartrecruiters.com/BoschGroup", "text/html")


def government():
    # state and local government job sites: robots.txt and whether job pages carry JobPosting markup
    for host in ("www.governmentjobs.com", "www.schooljobs.com", "calcareers.ca.gov", "www.applitrack.com",
                 "jobs.myflorida.com", "www.statejobs.ny.gov"):
        try:
            r = S.get(f"https://{host}/robots.txt", timeout=30)
            print(f"\n===== ROBOTS {host} {r.status_code}\n{r.text[:1500]}\n===== end")
        except Exception as exc:
            print(f"ROBOTS {host} failed {exc!r}")
    r = get("https://www.governmentjobs.com/careers/colorado", "text/html")
    if r is not None:
        links = re.findall(r'href="(/careers/colorado/jobs/\d+/[^"]+)"', r.text)
        print("GOVJOBS LINKS", len(links), links[:3])
        if links:
            d = get("https://www.governmentjobs.com" + links[0], "text/html")
            if d is not None:
                print("LDJSON", re.findall(r'application/ld\+json[^>]*>(.{0,600})', d.text, re.S)[:1])


def workday():
    # list without location facets, as the nationwide read will do
    get("https://pfizer.wd1.myworkdayjobs.com/wday/cxs/pfizer/PfizerCareers/jobs", method="POST",
        body={"limit": 3, "offset": 0, "appliedFacets": {}, "searchText": ""})


if __name__ == "__main__":
    for name in sys.argv[1:] or ["adp", "paylocity", "icims", "oracle", "workable", "bamboohr", "smartrecruiters", "workday"]:
        print(f"\n#################### {name}")
        try:
            globals()[name]()
        except Exception as exc:
            print(f"{name} failed: {exc!r}")
