"""The normalized job record every source produces."""

from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import datetime
from typing import Optional

# Higher priority wins when two sources describe the same job.
# Direct employer boards and the government API are the most accurate;
# aggregators next; email alerts last (title/company/location/link only).
SOURCE_PRIORITY = {
    "greenhouse": 3,
    "lever": 3,
    "ashby": 3,
    "workday": 3,
    "usajobs": 3,
    "nycjobs": 3,
    "statejobs": 3,
    "adzuna": 2,
}
EMAIL_PRIORITY = 1


def priority_for(source: str) -> int:
    if source.startswith("email:"):
        return EMAIL_PRIORITY
    return SOURCE_PRIORITY.get(source, 1)


@dataclass
class Job:
    source: str
    source_job_id: str
    title: str
    url: str
    company: Optional[str] = None
    location_text: Optional[str] = None
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = "US"
    county: Optional[str] = None  # New York jobs: county and economic region (ny.py)
    region: Optional[str] = None
    workplace_type: Optional[str] = None  # onsite | remote | hybrid
    employment_type: Optional[str] = None  # full_time | part_time | contract | temporary | internship
    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    salary_period: Optional[str] = None  # hour | day | week | month | year
    salary_currency: Optional[str] = "USD"
    description_snippet: Optional[str] = None
    # Full plain-text description: kept only in the posting archive (archive.py), never in the jobs table
    description_text: Optional[str] = None
    department: Optional[str] = None  # the employer's own department or job class; archive only
    posted_at: Optional[datetime] = None

    # Filled in by the Moat scorer
    moat_score: Optional[int] = None
    moat_band: Optional[str] = None
    moat_family: Optional[str] = None
    moat_confidence: Optional[str] = None
    moat_reasons: list[str] = field(default_factory=list)
    moat_model_version: Optional[str] = None
    soc_code: Optional[str] = None  # O*NET-SOC occupation code from the JobsMoat Index
    occupation_title: Optional[str] = None

    # Filled in by normalize.finalize()
    dedupe_key: Optional[str] = None

    @property
    def source_priority(self) -> int:
        return priority_for(self.source)

    def to_dict(self) -> dict:
        d = asdict(self)
        d["source_priority"] = self.source_priority
        if self.posted_at is not None:
            d["posted_at"] = self.posted_at.isoformat()
        return d
