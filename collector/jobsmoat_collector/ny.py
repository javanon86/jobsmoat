"""New York State geography: counties and the state's 10 economic development regions.

Regions are the Regional Economic Development Council regions, which the NYS Department of
Labor also uses for its labor market regions. City -> county comes from data/ny_places.json.
"""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path
from typing import Optional

REGIONS: dict[str, list[str]] = {
    "New York City": ["Bronx", "Kings", "New York", "Queens", "Richmond"],
    "Long Island": ["Nassau", "Suffolk"],
    "Mid-Hudson": ["Dutchess", "Orange", "Putnam", "Rockland", "Sullivan", "Ulster", "Westchester"],
    "Capital Region": ["Albany", "Columbia", "Greene", "Rensselaer", "Saratoga", "Schenectady", "Warren", "Washington"],
    "Central New York": ["Cayuga", "Cortland", "Madison", "Onondaga", "Oswego"],
    "Finger Lakes": ["Genesee", "Livingston", "Monroe", "Ontario", "Orleans", "Seneca", "Wayne", "Wyoming", "Yates"],
    "Mohawk Valley": ["Fulton", "Herkimer", "Montgomery", "Oneida", "Otsego", "Schoharie"],
    "North Country": ["Clinton", "Essex", "Franklin", "Hamilton", "Jefferson", "Lewis", "St. Lawrence"],
    "Southern Tier": ["Broome", "Chemung", "Chenango", "Delaware", "Schuyler", "Steuben", "Tioga", "Tompkins"],
    "Western New York": ["Allegany", "Cattaraugus", "Chautauqua", "Erie", "Niagara"],
}
COUNTY_REGION = {c.lower(): region for region, counties in REGIONS.items() for c in counties}
# words people use for a region rather than a city
REGION_ALIASES = {
    "long island": "Long Island", "hudson valley": "Mid-Hudson", "mid-hudson": "Mid-Hudson",
    "capital region": "Capital Region", "capital district": "Capital Region", "central new york": "Central New York",
    "finger lakes": "Finger Lakes", "mohawk valley": "Mohawk Valley", "north country": "North Country",
    "southern tier": "Southern Tier", "western new york": "Western New York", "wny": "Western New York",
    "new york city": "New York City", "nyc": "New York City",
}
DATA = Path(__file__).resolve().parent / "data" / "ny_places.json"


@lru_cache(maxsize=1)
def _places() -> dict[str, str]:
    return json.loads(DATA.read_text())["places"]


def clean_county(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    c = name.strip()
    for suffix in (" County", " county"):
        if c.endswith(suffix):
            c = c[: -len(suffix)]
    c = c.replace("Saint Lawrence", "St. Lawrence")
    return c if c.lower() in COUNTY_REGION else None


def locate(city: Optional[str], county: Optional[str] = None,
           location_text: Optional[str] = None) -> tuple[Optional[str], Optional[str]]:
    """(county, region) for a New York place, or (None, None) when it can't be placed."""
    c = clean_county(county)
    if c is None and city:
        c = clean_county(_places().get(city.strip().lower()))
    if c:
        return c, COUNTY_REGION[c.lower()]
    for text in (city, county, location_text):
        if text:
            low = text.lower()
            for alias, region in REGION_ALIASES.items():
                if alias in low:
                    return None, region
    return None, None
