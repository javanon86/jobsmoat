"""Industries in JOLTS's own codes, for weighting our openings to JOLTS and for AI disruption
by sector.

Each employer gets a JOLTS industry from the best source we have for it: its SEC filing
(SIC code) for public companies, its Form 5500 (NAICS business code), or the kind of place
OpenStreetMap maps it as. Postings from government sources are government. A posting whose
employer has none of these gets a guess from its job title, kept apart as a guess.
"""

from __future__ import annotations

import re
from typing import Optional

# JOLTS industry codes (jt.industry): the sectors JOLTS publishes, private and government
JOLTS_INDUSTRIES = {
    "110099": "Mining and logging",
    "230000": "Construction",
    "320000": "Durable goods manufacturing",
    "340000": "Nondurable goods manufacturing",
    "420000": "Wholesale trade",
    "440000": "Retail trade",
    "480099": "Transportation, warehousing, and utilities",
    "510000": "Information",
    "520000": "Finance and insurance",
    "530000": "Real estate and rental and leasing",
    "540099": "Professional and business services",
    "610000": "Educational services",
    "620000": "Health care and social assistance",
    "710000": "Arts, entertainment, and recreation",
    "720000": "Accommodation and food services",
    "810000": "Other services",
    "910000": "Federal",
    "920000": "State and local",
}
# the supersector each sector rolls up to, as JOLTS publishes them
SUPERSECTOR = {
    "110099": "110099", "230000": "230000", "320000": "300000", "340000": "300000", "420000": "400000",
    "440000": "400000", "480099": "400000", "510000": "510000", "520000": "510099", "530000": "510099",
    "540099": "540099", "610000": "600000", "620000": "600000", "710000": "700000", "720000": "700000",
    "810000": "810000", "910000": "900000", "920000": "900000",
}
_DURABLE_NAICS3 = {"321", "327", "331", "332", "333", "334", "335", "336", "337", "339"}


def from_naics(naics: Optional[str]) -> Optional[str]:
    """JOLTS industry for a NAICS code (2 to 6 digits). None for farming or unknown."""
    n = re.sub(r"\D", "", naics or "")
    if len(n) < 2:
        return None
    two, three = n[:2], n[:3]
    if two == "11":
        return "110099" if three == "113" else None  # logging is in JOLTS; farming is not
    if two == "21":
        return "110099"
    if two == "22":
        return "480099"
    if two == "23":
        return "230000"
    if two in ("31", "32", "33"):
        if len(n) >= 3:
            return "320000" if three in _DURABLE_NAICS3 else "340000"
        return "320000" if two == "33" else "340000"
    return {"42": "420000", "44": "440000", "45": "440000", "48": "480099", "49": "480099", "51": "510000",
            "52": "520000", "53": "530000", "54": "540099", "55": "540099", "56": "540099", "61": "610000",
            "62": "620000", "71": "710000", "72": "720000", "81": "810000", "92": "920000"}.get(two)


def from_sic(sic: Optional[str]) -> Optional[str]:
    """JOLTS industry for an SEC SIC code."""
    s = re.sub(r"\D", "", sic or "")
    if len(s) < 2:
        return None
    two, four = int(s[:2]), int(s[:4].ljust(4, "0"))
    if two <= 9:
        return "110099" if two == 8 else None  # forestry; farming is outside JOLTS
    if 10 <= two <= 14:
        return "110099"
    if 15 <= two <= 17:
        return "230000"
    if 20 <= two <= 39:
        return "320000" if two in (24, 25, 32, 33, 34, 35, 36, 37, 38, 39) else "340000"
    if 40 <= two <= 47:
        return "480099"
    if two == 48:
        return "510000"
    if two == 49:
        return "480099"
    if two in (50, 51):
        return "420000"
    if two == 58:
        return "720000"
    if 52 <= two <= 59:
        return "440000"
    if two in (60, 61, 62, 63, 64, 67):
        return "520000"
    if two == 65:
        return "530000"
    if two == 70:
        return "720000"
    if two == 73:
        return "510000" if four == 7372 else "540099"  # software publishers are Information
    if two == 78:
        return "510000"
    if two == 79:
        return "710000"
    if two == 80 or two == 83:
        return "620000"
    if two == 82:
        return "610000"
    if two in (81, 87, 89):
        return "540099"
    if two in (72, 75, 76, 84, 86, 88):
        return "810000"
    if 91 <= two <= 97:
        return "920000"
    return None


_OSM = [
    (r"^amenity=(restaurant|cafe|fast_food|bar|pub|ice_cream|nightclub)$", "720000"),
    (r"^tourism=(hotel|motel|hostel|guest_house)$", "720000"),
    (r"^amenity=(bank)$|^office=(insurance|financial|tax_advisor|accountant)$", "520000"),
    (r"^office=(estate_agent|property_management)$|^amenity=car_rental$", "530000"),
    (r"^amenity=(clinic|doctors|dentist|hospital|nursing_home|social_facility|childcare)$|^healthcare=",
     "620000"),
    (r"^amenity=(school|college|university|kindergarten)$|^office=educational_institution$", "610000"),
    (r"^amenity=(cinema|theatre)$|^tourism=(museum|theme_park|zoo|aquarium)$|^leisure=", "710000"),
    (r"^amenity=(fuel|pharmacy|marketplace)$|^shop=", "440000"),
    (r"^amenity=(car_wash|vehicle_inspection)$|^office=(ngo|association|religion|union)$", "810000"),
    (r"^amenity=post_office$", "910000"),
    (r"^office=government$", "920000"),
    (r"^office=(lawyer|architect|consulting|engineer|it|advertising_agency|employment_agency|research|surveyor)$"
     r"|^amenity=veterinary$", "540099"),
    (r"^craft=(brewery|winery|distillery|bakery|confectionery)$", "340000"),
    (r"^craft=(plumber|electrician|carpenter|roofer|hvac|builder|painter|tiler|floorer|plasterer|glaziery|"
     r"stonemason|insulation|window_construction|scaffolder|metal_construction|landscaper)$", "230000"),
    (r"^craft=(car_repair|shoemaker|tailor|key_cutter|locksmith|photographer)$", "810000"),
    (r"^(man_made=works|landuse=industrial|building=(industrial|factory)|industrial=)", "320000"),
    (r"^building=warehouse$", "480099"),
]


def from_osm_kind(kind: Optional[str]) -> Optional[str]:
    for pattern, code in _OSM:
        if kind and re.search(pattern, kind):
            return code
    return None


# a last resort for employers we know nothing about: the job title
_TITLES = [
    (r"\b(rn|lpn|cna|nurse|nursing|physician|therapist|clinical|medical|dental|pharmac|caregiver|patient|"
     r"behavioral health|home health|phlebotom|radiolog|sonograph|surgical)\b", "620000"),
    (r"\b(teacher|teaching|professor|faculty|tutor|paraprofessional|school|instructor|lecturer)\b", "610000"),
    (r"\b(cook|chef|server|bartender|barista|dishwasher|host(ess)?|line cook|housekeep|front desk|"
     r"restaurant|food service|hotel)\b", "720000"),
    (r"\b(cashier|retail|store|merchandis|stocker|sales associate|shift lead|store manager)\b", "440000"),
    (r"\b(cdl|truck driver|delivery driver|driver|warehouse|forklift|picker|packer|dispatcher|logistics|"
     r"material handler)\b", "480099"),
    (r"\b(carpenter|electrician|plumber|hvac|construction|laborer|roofer|superintendent|estimator|"
     r"foreman|welder)\b", "230000"),
    (r"\b(machinist|assembler|production|manufacturing|cnc|operator|fabricat|quality inspector)\b", "320000"),
    (r"\b(teller|underwrit|loan officer|claims|actuar|banker|financial advisor|insurance)\b", "520000"),
    (r"\b(software|developer|engineer|data scientist|devops|it support|analyst|accountant|attorney|"
     r"paralegal|consultant|recruiter|marketing|designer)\b", "540099"),
]


def from_title(title: Optional[str]) -> Optional[str]:
    t = (title or "").lower()
    for pattern, code in _TITLES:
        if re.search(pattern, t):
            return code
    return None


SOURCE_INDUSTRY = {"usajobs": "910000", "statejobs": "920000", "nycjobs": "920000"}

REGIONS = {  # Census regions, as JOLTS publishes them
    "Northeast": {"CT", "ME", "MA", "NH", "NJ", "NY", "PA", "RI", "VT"},
    "South": {"AL", "AR", "DE", "DC", "FL", "GA", "KY", "LA", "MD", "MS", "NC", "OK", "SC", "TN", "TX", "VA", "WV"},
    "Midwest": {"IL", "IN", "IA", "KS", "MI", "MN", "MO", "NE", "ND", "OH", "SD", "WI"},
    "West": {"AK", "AZ", "CA", "CO", "HI", "ID", "MT", "NV", "NM", "OR", "UT", "WA", "WY"},
}
STATE_REGION = {s: r for r, states in REGIONS.items() for s in states}
