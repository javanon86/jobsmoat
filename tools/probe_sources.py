"""One-off check of live source formats and robots.txt rules (prints only, stores nothing)."""
import json, sys, urllib.robotparser, requests

UA = "JobsMoatBot/0.1 (+https://jobsmoat.com/bot)"
S = requests.Session(); S.headers["User-Agent"] = UA

def robots(url):
    from urllib.parse import urlparse
    u = urlparse(url); rp = urllib.robotparser.RobotFileParser()
    try:
        r = S.get(f"{u.scheme}://{u.netloc}/robots.txt", timeout=20)
        rp.parse(r.text.splitlines()) if r.status_code == 200 else rp.parse([])
        print("ROBOTS", u.netloc, r.status_code, "allowed:", rp.can_fetch(UA, url))
        if r.status_code == 200: print("   ", r.text[:400].replace("\n", " | "))
    except Exception as e: print("ROBOTS", u.netloc, "error", e)

def show(label, resp, n=1500):
    print("=====", label, resp.status_code, resp.headers.get("content-type"))
    print(resp.text[:n])

for u in ["https://boards-api.greenhouse.io/v1/boards/airbnb/jobs", "https://api.lever.co/v0/postings/plaid?mode=json",
          "https://api.ashbyhq.com/posting-api/job-board/ramp", "https://api.smartrecruiters.com/v1/companies/Visa/postings",
          "https://nyp.wd1.myworkdayjobs.com/wday/cxs/nyp/nypcareers/jobs", "https://data.cityofnewyork.us/resource/kpav-sd4t.json",
          "https://statejobs.ny.gov/public/vacancyTable.cfm", "https://index.commoncrawl.org/collinfo.json"]:
    robots(u)

show("nyc jobs", S.get("https://data.cityofnewyork.us/resource/kpav-sd4t.json", params={"$limit": 2}, timeout=30), 3000)
show("nyc count", S.get("https://data.cityofnewyork.us/resource/kpav-sd4t.json", params={"$select": "count(*), count(distinct job_id)"}, timeout=30))
r = S.get("https://statejobs.ny.gov/public/vacancyTable.cfm", timeout=30); show("statejobs table", r, 600)
import re; print("rss links:", set(re.findall(r'href="([^"]*rss[^"]*)"', r.text, re.I)))
for feed in ["https://statejobs.ny.gov/rss/publicrss.cfm", "https://statejobs.ny.gov/rss/employeerss.cfm"]:
    show(feed, S.get(feed, timeout=30), 1500)
wd = S.post("https://nyp.wd1.myworkdayjobs.com/wday/cxs/nyp/nypcareers/jobs", json={"limit": 2, "offset": 0, "searchText": "", "appliedFacets": {}}, timeout=30)
show("workday list", wd, 2500)
try:
    d = wd.json(); print("total", d.get("total")); print(json.dumps([{k: f.get(k) for k in ("facetParameter", "descriptor")} for f in d.get("facets", [])]))
    for f in d.get("facets", []):
        vals = f.get("values", [])
        print(f.get("facetParameter"), json.dumps(vals[:3])[:600])
    p = d["jobPostings"][0]["externalPath"]
    show("workday detail", S.get(f"https://nyp.wd1.myworkdayjobs.com/wday/cxs/nyp/nypcareers{p}", timeout=30), 2500)
except Exception as e: print("workday parse error", e)
ci = S.get("https://index.commoncrawl.org/collinfo.json", timeout=30); print("collinfo", ci.status_code, ci.text[:300])
try:
    cid = ci.json()[0]["id"]
    for pat in ["boards.greenhouse.io/*", "jobs.lever.co/*", "jobs.ashbyhq.com/*", "*.myworkdayjobs.com", "job-boards.greenhouse.io/*"]:
        q = S.get(f"https://index.commoncrawl.org/{cid}-index", params={"url": pat, "output": "json", "showNumPages": "true"}, timeout=60)
        print("CDX pages", pat, q.status_code, q.text[:200])
    q = S.get(f"https://index.commoncrawl.org/{cid}-index", params={"url": "jobs.lever.co/*", "output": "json", "fl": "url", "page": 0}, timeout=120)
    lines = q.text.splitlines(); print("CDX page0 lines", len(lines), lines[:3])
except Exception as e: print("cdx error", e)
