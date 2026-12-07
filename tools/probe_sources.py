"""One-off check of live source formats (prints only, stores nothing)."""
import re, requests
S = requests.Session(); S.headers["User-Agent"] = "JobsMoatBot/0.1 (+https://jobsmoat.com/bot)"
d = S.get("https://statejobs.ny.gov/public/vacancyDetailsView.cfm?id=230254", timeout=30)
t = re.sub(r"<[^>]+>", "\n", d.text); t = re.sub(r"\n\s*\n+", "\n", t)
i = t.find("Vacancy ID"); print(t[i:i + 3500])
