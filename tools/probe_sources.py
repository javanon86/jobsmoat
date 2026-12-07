"""One-off check of live source formats (prints only, stores nothing)."""
import json, re, time, requests
S = requests.Session(); S.headers["User-Agent"] = "JobsMoatBot/0.1 (+https://jobsmoat.com/bot)"
r = S.get("https://data.cityofnewyork.us/resource/kpav-sd4t.json", params={"$limit": 1, "posting_type": "External"}, timeout=30)
print("NYC", r.status_code); rec = r.json()[0]
print(json.dumps({k: (v[:120] if isinstance(v, str) else v) for k, v in rec.items()}, indent=1))
print("NYC freq", S.get("https://data.cityofnewyork.us/resource/kpav-sd4t.json", params={"$select": "salary_frequency, count(*)", "$group": "salary_frequency"}, timeout=30).text)
r = S.get("https://statejobs.ny.gov/public/vacancyTable.cfm", timeout=30)
html = r.text; i = html.find("<table"); print("STATE table at", i, "len", len(html))
print(re.sub(r"\s+", " ", html[i:i + 2500]))
print("STATE rows", html.count("<tr"))
m = re.search(r'href="(vacancyDetailsView\.cfm\?id=\d+)"', html); print("detail link", m and m.group(1))
if m:
    d = S.get("https://statejobs.ny.gov/public/" + m.group(1), timeout=30)
    t = re.sub(r"<[^>]+>", " ", d.text); t = re.sub(r"\s+", " ", t)
    j = t.find("Salary"); print("DETAIL", d.status_code, t[max(0, j - 600): j + 900])
for host, tenant, site in [("pfizer.wd1.myworkdayjobs.com", "pfizer", "PfizerCareers"), ("mskcc.wd1.myworkdayjobs.com", "mskcc", "MSKCC"), ("nvidia.wd5.myworkdayjobs.com", "nvidia", "NVIDIAExternalCareerSite")]:
    w = S.post(f"https://{host}/wday/cxs/{tenant}/{site}/jobs", json={"limit": 1, "offset": 0, "searchText": "", "appliedFacets": {}}, timeout=30)
    print("WORKDAY", host, w.status_code, w.headers.get("content-type"), w.text[:160].replace("\n", " "))
    time.sleep(2)
cid = S.get("https://index.commoncrawl.org/collinfo.json", timeout=30).json()[0]["id"]
for pat in ["job-boards.greenhouse.io/*", "jobs.ashbyhq.com/*"]:
    q = S.get(f"https://index.commoncrawl.org/{cid}-index", params={"url": pat, "output": "json", "fl": "url,status", "page": 0}, timeout=180)
    lines = q.text.splitlines(); print("CDX", pat, q.status_code, len(lines)); print("\n".join(lines[:: max(1, len(lines) // 15)][:15]))
    time.sleep(3)
