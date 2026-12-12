"""Find employer job boards from lists of companies, beyond what Common Crawl captured.

1. Load company lists: the SEC's list of public companies (name, ticker, CIK) and Wikidata's
   listed companies with an official website (CC0). Both are public and free to use.
2. For a company with a website: read its home page, and its careers page if the home page
   links to one, and pick out links to the ten hiring systems we read.
3. For a public company with no website on file: try its name as the board ID on the
   hiring systems that answer a plain lookup (Greenhouse, Lever, Ashby, Workable, BambooHR).
   Greenhouse returns the employer's name, so a guess there is confirmed when names match;
   other guesses are kept but marked as guesses.

Every request goes through BoardClient: robots.txt first, paced per host, nothing retried
after a block. A hiring system that rate-limits us is left alone for the rest of the run.
"""

from __future__ import annotations

import logging
import re
from typing import Iterable, Optional
from urllib.parse import urljoin, urlparse

import requests

from .discovery import token_from_url
from .sources.ats_boards import BoardBlocked

log = logging.getLogger(__name__)

SEC_TICKERS = "https://www.sec.gov/files/company_tickers.json"
WIKIDATA_SPARQL = "https://query.wikidata.org/sparql"
# Listed companies (a stock exchange ticker) with an official website, and the SEC CIK where known
WIKIDATA_QUERY = """
SELECT ?item ?itemLabel ?website ?ticker ?exchangeLabel ?cik WHERE {
  ?item p:P414 ?listing .
  ?listing ps:P414 ?exchange .
  OPTIONAL { ?listing pq:P249 ?ticker . }
  ?item wdt:P856 ?website .
  OPTIONAL { ?item wdt:P5531 ?cik . }
  SERVICE wikibase:label { bd:serviceParam wikibase:language "en". }
}
"""

# Hosts that carry each hiring system's public job pages
ATS_HOSTS = {
    "greenhouse": lambda h: h in ("boards.greenhouse.io", "job-boards.greenhouse.io"),
    "lever": lambda h: h == "jobs.lever.co",
    "ashby": lambda h: h == "jobs.ashbyhq.com",
    "workday": lambda h: h.endswith(".myworkdayjobs.com"),
    "adp": lambda h: h == "workforcenow.adp.com",
    "paylocity": lambda h: h == "recruiting.paylocity.com",
    "icims": lambda h: h.endswith(".icims.com"),
    "oracle": lambda h: h.endswith(".oraclecloud.com"),
    "workable": lambda h: h == "apply.workable.com",
    "bamboohr": lambda h: h.endswith(".bamboohr.com"),
    "smartrecruiters": lambda h: h in ("jobs.smartrecruiters.com", "careers.smartrecruiters.com"),
}
_LINK = re.compile(r"""(?:href|src|data-src|action)\s*=\s*["']([^"'<>\s]+)["']""", re.I)
_BARE = re.compile(r"""https?://[A-Za-z0-9.\-]+\.(?:greenhouse\.io|lever\.co|ashbyhq\.com|myworkdayjobs\.com|"""
                   r"""adp\.com|paylocity\.com|icims\.com|oraclecloud\.com|workable\.com|bamboohr\.com|smartrecruiters\.com)"""
                   r"""[^"'<>\s\\]*""", re.I)
_CAREERS_WORDS = re.compile(r"career|jobs|join[-_ ]?(?:us|our)|work[-_ ](?:with|for)[-_ ]us|opportunit|hiring", re.I)
_SUFFIXES = {"inc", "incorporated", "corp", "corporation", "co", "company", "ltd", "limited", "llc", "lp", "plc",
             "holdings", "holding", "group", "the", "sa", "nv", "ag", "se", "trust", "bancorp"}


# ----------------------------------------------------------------------------- company lists

def load_sec(session: requests.Session, contact_email: str) -> list[dict]:
    """The SEC's public-company list. The SEC asks for a contact address in the User-Agent."""
    resp = session.get(SEC_TICKERS, headers={"User-Agent": f"JobsMoat research {contact_email}",
                                             "Accept": "application/json"}, timeout=60)
    resp.raise_for_status()
    rows = {}
    for item in resp.json().values():
        cik = str(item.get("cik_str") or "").zfill(10)
        if not cik.strip("0"):
            continue
        row = rows.setdefault(cik, {"source": "sec", "source_id": cik, "name": item.get("title") or "",
                                    "website": None, "cik": cik, "ticker": item.get("ticker"), "exchange": None})
        if not row["ticker"]:
            row["ticker"] = item.get("ticker")
    return [r for r in rows.values() if r["name"]]


def load_wikidata(session: requests.Session) -> list[dict]:
    resp = session.get(WIKIDATA_SPARQL, params={"query": WIKIDATA_QUERY, "format": "json"},
                       headers={"Accept": "application/sparql-results+json"}, timeout=300)
    resp.raise_for_status()
    rows: dict[str, dict] = {}
    for b in resp.json()["results"]["bindings"]:
        qid = b["item"]["value"].rsplit("/", 1)[-1]
        site = b.get("website", {}).get("value")
        if not site or not site.startswith("http"):
            continue
        cik = b.get("cik", {}).get("value")
        row = rows.setdefault(qid, {"source": "wikidata", "source_id": qid,
                                    "name": b.get("itemLabel", {}).get("value") or qid, "website": site,
                                    "cik": cik.zfill(10) if cik and cik.isdigit() else None,
                                    "ticker": b.get("ticker", {}).get("value"),
                                    "exchange": b.get("exchangeLabel", {}).get("value")})
        # prefer a US listing when a company has several
        exch = (b.get("exchangeLabel", {}).get("value") or "")
        if re.search(r"New York Stock Exchange|NASDAQ|Nasdaq|NYSE", exch) and b.get("ticker"):
            row["ticker"], row["exchange"] = b["ticker"]["value"], exch
    return list(rows.values())


# ----------------------------------------------------------------------------- reading websites

def _host(url: str) -> str:
    try:
        return (urlparse(url).hostname or "").lower()
    except ValueError:
        return ""


def _site_root(host: str) -> str:
    parts = host.removeprefix("www.").split(".")
    # good enough for .com/.org/.io; keeps example.co.uk as co.uk's sibling
    return ".".join(parts[-3:]) if len(parts) >= 3 and len(parts[-2]) <= 3 and len(parts[-1]) == 2 else ".".join(parts[-2:])


def boards_in_page(html: str, page_url: str) -> set[tuple[str, str]]:
    """(hiring system, board ID) for every link in a page that points at a job board."""
    found = set()
    links = {urljoin(page_url, m.group(1)) for m in _LINK.finditer(html)}
    links |= {m.group(0) for m in _BARE.finditer(html)}
    for link in links:
        host = _host(link)
        for ats, matches in ATS_HOSTS.items():
            if host and matches(host):
                tok = token_from_url(ats, link)
                if tok:
                    found.add((ats, tok))
    return found


def careers_links(html: str, page_url: str, limit: int = 2) -> list[str]:
    """Links on the company's own site that look like its careers page."""
    root = _site_root(_host(page_url))
    out = []
    for m in re.finditer(r"""<a\b[^>]*href\s*=\s*["']([^"'<>\s#]+)["'][^>]*>(.*?)</a>""", html, re.I | re.S):
        href, text = m.group(1), re.sub(r"<[^>]+>", " ", m.group(2))
        url = urljoin(page_url, href)
        if not url.startswith("http") or _site_root(_host(url)) != root:
            continue
        if _CAREERS_WORDS.search(href) or _CAREERS_WORDS.search(text):
            if url not in out and url.rstrip("/") != page_url.rstrip("/"):
                out.append(url)
        if len(out) >= limit:
            break
    return out


def scan_website(client, website: str) -> set[tuple[str, str]]:
    """Job boards linked from a company's home page or, failing that, its careers pages.
    A careers page on the company's own site whose job pages carry JobPosting markup is
    itself a board ('careersite', token = that page's URL)."""
    from .sources.career_sites import has_job_markup

    html = client.get_text(website, headers={"Accept": "text/html"})
    if not html:
        return set()
    found = boards_in_page(html, website)
    if found:
        return found
    pages = []
    for url in careers_links(html, website):
        try:
            page = client.get_text(url, headers={"Accept": "text/html"})
        except BoardBlocked:
            continue
        if page:
            pages.append((url, page))
            found |= boards_in_page(page, url)
            if found:
                return found
    for url, page in pages:
        if has_job_markup(client, url, page):
            return {("careersite", url)}
    return found


# ----------------------------------------------------------------------------- guessing by name

def name_slugs(name: str) -> list[str]:
    """Board IDs a company is likely to use: 'Acme Widgets, Inc.' -> ['acmewidgets', 'acme-widgets']."""
    words = [w for w in re.split(r"[^a-z0-9]+", name.lower().replace("&", " and ")) if w]
    while words and words[-1] in _SUFFIXES:
        words.pop()
    while words and words[0] == "the":
        words.pop(0)
    if not words:
        return []
    out = ["".join(words)]
    if len(words) > 1:
        out.append("-".join(words))
    return [s for i, s in enumerate(out) if 3 <= len(s) <= 40 and s not in out[:i]]


def _same_name(a: str, b: str) -> bool:
    na, nb = (name_slugs(x)[:1] for x in (a, b))
    if not (na and nb):
        return False
    a1, b1 = na[0], nb[0]
    return a1 == b1 or (min(len(a1), len(b1)) >= 5 and (a1.startswith(b1) or b1.startswith(a1)))


GUESS_URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{slug}",
    "lever": "https://api.lever.co/v0/postings/{slug}?mode=json&limit=1",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{slug}",
    "workable": "https://apply.workable.com/api/v1/widget/accounts/{slug}",
    "bamboohr": "https://{slug}.bamboohr.com/careers/list",
    "smartrecruiters": "https://api.smartrecruiters.com/v1/companies/{slug}/postings?limit=1",
}


def guess_boards(client, name: str, skip: set) -> list[tuple[str, str, str]]:
    """(hiring system, board ID, 'name_match' or 'name_guess') for boards that answer to the name.
    Systems in `skip` (rate-limited this run) are left alone; a new block is added to it."""
    found = []
    for ats, template in GUESS_URLS.items():
        if ats in skip:
            continue
        for slug in name_slugs(name):
            if ats == "bamboohr" and not re.match(r"^[a-z0-9][a-z0-9-]*$", slug):
                continue
            try:
                data = client.get(template.format(slug=slug))
            except BoardBlocked as exc:
                if "429" in str(exc) or "unavailable" in str(exc):
                    log.warning("%s is rate limiting name lookups; leaving it for today", ats)
                    skip.add(ats)
                    break
                continue  # a 401/403 or a page instead of data: no such board
            except requests.RequestException:
                continue
            if not data:
                continue
            if ats == "greenhouse":
                how = "name_match" if _same_name(data.get("name") or "", name) else "name_guess"
            elif ats == "lever":
                if not isinstance(data, list) or not data:
                    continue
                how = "name_guess"
            elif ats == "ashby":
                if not (data.get("jobs") if isinstance(data, dict) else None):
                    continue
                how = "name_guess"
            elif ats == "smartrecruiters":
                if not isinstance(data, dict) or not int(data.get("totalFound") or 0):
                    continue
                first = (data.get("content") or [{}])[0]
                how = "name_match" if _same_name((first.get("company") or {}).get("name") or "", name) else "name_guess"
            elif ats == "workable":
                if not isinstance(data, dict) or not (data.get("jobs") or data.get("name")):
                    continue
                how = "name_match" if _same_name(data.get("name") or "", name) else "name_guess"
            else:  # bamboohr
                if not isinstance(data, dict) or "result" not in data:
                    continue
                how = "name_guess"
            found.append((ats, slug.lower() if ats != "ashby" else slug, how))
            break
    return found


def find_for_seed(client, seed: dict, skip: set, guess: bool = True) -> list[tuple[str, str, str]]:
    """Boards for one company: links from its website first, name lookups for public companies."""
    if seed.get("website"):
        try:
            links = scan_website(client, seed["website"])
        except BoardBlocked as exc:
            log.debug("%s: %s", seed["website"], exc)
            links = set()
        except requests.RequestException:
            links = set()
        if links:
            return [(ats, tok, "website_link") for ats, tok in sorted(links)]
    if guess and seed.get("ticker"):
        return guess_boards(client, seed["name"], skip)
    return []


def iter_new(found: Iterable[tuple[str, str, str]], known: set) -> list[tuple[str, str, str]]:
    return [f for f in found if (f[0], f[1]) not in known]
