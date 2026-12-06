"""Moat Score v0 — a provisional, rule-based score of how resistant a job is to AI disruption.

0-100, higher = better protected. This version matches the job title to an occupation
family and applies a few adjustments. Base scores are hand-set starting points, NOT
research findings. The O*NET task-level JobsMoat Index (see the business plan) replaces
this module; keep the score_job() signature so the rest of the pipeline doesn't change.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from ..models import Job

MODEL_VERSION = "v0-rules-2026-12"


@dataclass(frozen=True)
class Family:
    key: str
    label: str
    base: int
    reason: str
    patterns: tuple[str, ...]


# ORDER MATTERS: the first family whose pattern matches the title wins,
# so specific / exposed roles come before broad ones.
FAMILIES: tuple[Family, ...] = (
    # --- Exposed specifics first (would otherwise match broader patterns) ---
    Family("telemarketing", "Telemarketing & appointment setting", 10,
           "AI now handles most scripted calls and outreach",
           ("telemarketer", "telemarketing", "appointment setter", "cold caller")),
    Family("transcription", "Transcription & data entry", 10,
           "AI turns speech and documents into text in seconds",
           ("transcriptionist", "transcription", "data entry", "data-entry", "typist")),
    Family("medical_admin", "Medical coding & billing", 18,
           "Rules-based coding and billing is shifting to AI tools",
           ("medical coder", "medical coding", "medical billing", "medical biller", "coding specialist",
            "billing specialist", "revenue cycle", "prior authorization", "insurance verification")),
    Family("customer_service", "Customer service & support", 22,
           "AI assistants now handle many routine support requests",
           ("customer service", "customer support", "call center", "contact center", "customer care",
            "support specialist", "help desk", "helpdesk", "chat agent", "client services representative")),
    Family("clerical", "Clerical & administrative", 22,
           "AI tools are taking on scheduling, filing and correspondence",
           ("receptionist", "administrative assistant", "admin assistant", "office assistant", "secretary",
            "clerk", "front desk coordinator", "scheduler", "office coordinator", "administrative coordinator",
            "executive assistant", "virtual assistant")),
    Family("back_office_finance", "Finance & insurance back office", 25,
           "AI speeds up document-heavy claims, invoice and loan work",
           ("bookkeeper", "bookkeeping", "accounts payable", "accounts receivable", "claims adjuster",
            "claims examiner", "claims processor", "claims specialist", "underwriter", "loan processor",
            "loan officer", "mortgage processor", "tax preparer", "payroll", "billing", "collections specialist")),
    Family("legal_support", "Legal support", 28,
           "AI tools are taking on document review and first drafts",
           ("paralegal", "legal assistant", "legal secretary", "document review", "litigation support")),
    Family("content", "Writing, translation & design", 30,
           "AI drafts text, translations and images; human taste and editing still matter",
           ("copywriter", "content writer", "content creator", "writer", "editor", "proofreader",
            "translator", "interpreter", "graphic designer", "social media", "seo specialist")),
    Family("pharmacy_tech", "Pharmacy technician", 45,
           "Dispensing is automating, while patient contact stays human",
           ("pharmacy technician", "pharmacy tech")),

    Family("software_it", "Software & IT", 40,
           "AI assistants are reshaping coding and IT support; people who use them well gain leverage",
           ("software engineer", "software developer", "developer", "programmer", "web developer",
            "qa tester", "quality assurance analyst", "it support", "desktop support",
            "systems administrator", "devops", "data engineer")),
    Family("analysis", "Analysis & research", 35,
           "AI speeds up analysis and reporting; interpretation and judgment stay human",
           ("data analyst", "business analyst", "financial analyst", "research analyst", "analyst",
            "accountant", "auditor", "researcher")),

    # --- Strong moats ---
    Family("patient_care", "Hands-on patient care", 87,
           "AI can help with charting; hands-on care and patient trust stay human",
           ("registered nurse", r"\brn\b", r"\blpn\b", r"\blvn\b", r"\bcna\b", "nurse", "nursing assistant",
            "nurse practitioner", "physician assistant", "physician", "surgeon", "anesthesiologist",
            "paramedic", r"\bemt\b", "respiratory therapist", "physical therapist", "occupational therapist",
            "speech language pathologist", "speech-language pathologist", "dental hygienist", "dentist",
            "surgical technologist", "surgical tech", "midwife", "home health aide", "caregiver",
            "personal care aide", "patient care technician", "direct support professional")),
    Family("skilled_trades", "Skilled trades", 88,
           "AI can help with estimates and scheduling; the hands-on craft stays yours",
           ("electrician", "plumber", "pipefitter", "steamfitter", r"\bhvac\b", "refrigeration", "welder",
            "welding", "carpenter", "millwright", "lineman", "line worker", "lineworker", "elevator",
            "boilermaker", "sheet metal", "roofer", "mason", "bricklayer", "ironworker", "glazier",
            "insulation", "journeyman", "apprentice", "drywall", "painter", "solar installer",
            "fire sprinkler", "low voltage technician")),
    Family("public_safety", "Public safety & emergency response", 86,
           "Emergency response needs people on the scene making judgment calls",
           ("firefighter", "fire fighter", "police officer", "sheriff", "deputy sheriff", "corrections officer",
            "correctional officer", "dispatcher", "lifeguard", "park ranger", "game warden")),
    Family("maintenance_repair", "Installation, maintenance & repair", 84,
           "AI can help diagnose problems; fixing them still takes skilled hands",
           ("maintenance technician", "maintenance mechanic", "diesel mechanic", "diesel technician",
            "automotive technician", "auto technician", "mechanic", "aircraft", r"\ba&p\b",
            "field service", "service technician", "wind turbine", "facilities technician",
            "installer", "repair technician", "equipment technician", "locksmith")),
    Family("construction_field", "Construction & field supervision", 82,
           "AI helps with planning; running a job site takes people on the ground",
           ("construction manager", "superintendent", "foreman", "site supervisor", "heavy equipment",
            "equipment operator", "crane operator", "excavator", "laborer", "construction")),
    Family("personal_services", "Personal & animal care services", 80,
           "In-person service built on touch and relationships",
           ("hairstylist", "hair stylist", "barber", "cosmetologist", "esthetician", "massage therapist",
            "personal trainer", "veterinarian", "veterinary", "vet tech", "groomer", "dog trainer")),
    Family("behavioral_health", "Counseling & social services", 80,
           "AI can help with notes; the therapeutic relationship stays human",
           ("social worker", "counselor", "therapist", "psychologist", r"\blcsw\b", r"\blmft\b",
            "case manager", "behavior technician", r"\brbt\b", "peer support", "youth worker")),
    Family("education_childcare", "Teaching & childcare", 76,
           "AI can help with lesson prep; teaching and care are about people",
           ("teacher", "special education", "paraprofessional", "teaching assistant", "childcare",
            "child care", "daycare", "preschool", "nanny", "coach", "instructor")),
    Family("allied_health", "Allied health & diagnostics", 72,
           "AI assists with analysis; patient-facing work stays human",
           ("phlebotomist", "phlebotomy", "sonographer", "radiologic", "x-ray", "mri technologist",
            "medical assistant", "lab technician", "laboratory technician", "optician", "dietitian")),
    Family("agriculture_grounds", "Agriculture, grounds & outdoor work", 74,
           "Outdoor physical work in changing conditions stays hands-on",
           ("arborist", "tree trimmer", "landscaper", "landscaping", "groundskeeper", "farm",
            "agricultural", "nursery worker", "pest control", "exterminator")),
    Family("hospitality", "Food service & hospitality", 66,
           "AI streamlines ordering and checkout; cooking and hospitality stay personal",
           ("chef", "cook", "line cook", "sous chef", "bartender", "server", "housekeeper",
            "housekeeping", "dishwasher", "barista", "host", "banquet")),
    Family("engineering_physical", "Engineering & inspection (physical systems)", 66,
           "AI speeds up design work; field checks and sign-off stay with people",
           ("civil engineer", "mechanical engineer", "electrical engineer", "field engineer",
            "building inspector", "inspector", "surveyor", "safety manager", "safety specialist")),
    Family("retail_cashier", "Retail checkout", 25,
           "Checkout is moving to self-service",
           ("cashier", "checkout", "retail associate", "sales associate", "stocker")),
    Family("management", "Operations & people management", 62,
           "AI handles reporting; leading people takes judgment",
           ("general manager", "store manager", "operations manager", "plant manager", "branch manager",
            "restaurant manager", "director", "manager")),
    Family("sales", "Sales & account management", 56,
           "AI helps with prospecting; trust and closing stay human",
           ("account executive", "sales representative", "outside sales", "sales manager",
            "account manager", "real estate agent", "realtor", "business development", "sales")),
    Family("transportation", "Driving & transportation", 52,
           "Driving is hands-on today, though autonomous vehicles may change it over time",
           ("truck driver", r"\bcdl\b", "delivery driver", "driver", "courier", "bus operator",
            "pilot", "flight attendant", "dispatcher")),
    Family("production", "Production, warehouse & assembly", 45,
           "Robotics is taking on repetitive production and warehouse tasks",
           ("assembler", "production worker", "production associate", "machine operator", r"\bcnc\b",
            "machinist", "warehouse", "picker", "packer", "forklift", "material handler", "fulfillment")),
)

def _family_pattern(fam: Family) -> str:
    return "|".join(p if p.startswith(r"\b") else r"\b" + re.escape(p) + r"\b" for p in fam.patterns)


_COMPILED = tuple((fam, re.compile(_family_pattern(fam), re.I)) for fam in FAMILIES)

DEFAULT_SCORE = 50
MIN_SCORE, MAX_SCORE = 5, 95
UNKNOWN_REASON = "Not yet in the JobsMoat Index, so it gets a neutral score for now"

# (key, pattern, points, reason). "leadership" only applies to a matched, non-management family.
MODIFIERS = (
    ("licensed", r"\b(licensed|license|journeyman|master|certified|certification|board certified)\b", 4,
     "A license or certification adds to your edge"),
    ("leadership", r"\b(senior|sr\.?|lead|supervisor|head|principal|chief|foreman)\b", 4,
     "Senior roles lean on judgment that AI supports, not replaces"),
    ("entry", r"\b(entry[- ]level|junior|jr\.?|trainee|intern|internship)\b", -4,
     "Entry-level tasks are the first to shift to AI"),
)
REMOTE_POINTS = -5
REMOTE_REASON = "Fully remote tasks are easier to hand to AI or offshore"
_MODS = tuple((key, re.compile(pattern, re.I), points, reason) for key, pattern, points, reason in MODIFIERS)
BANDS = (("strong", 75), ("moderate", 55), ("exposed", 0))


def band_for(score: int) -> str:
    return next(name for name, floor in BANDS if score >= floor)


def score_job(job: Job) -> Job:
    """Fill the moat_* fields on a job in place and return it.
    web/lib/moat.ts mirrors this logic using the exported rules (jobsmoat-collect export-rules)."""
    title = job.title or ""
    family = next((fam for fam, rx in _COMPILED if rx.search(title)), None)

    reasons: list[str] = []
    if family is None:
        score = DEFAULT_SCORE
        job.moat_family = None
        job.moat_confidence = "low"
        reasons.append(UNKNOWN_REASON)
    else:
        score = family.base
        job.moat_family = family.key
        job.moat_confidence = "high"
        reasons.append(family.reason)

    for key, rx, points, reason in _MODS:
        if key == "leadership" and (family is None or family.key == "management"):
            continue
        if rx.search(title):
            score += points
            reasons.append(reason)
    if job.workplace_type == "remote":
        score += REMOTE_POINTS
        reasons.append(REMOTE_REASON)

    score = max(MIN_SCORE, min(MAX_SCORE, score))
    job.moat_score = score
    job.moat_band = band_for(score)
    job.moat_reasons = reasons
    job.moat_model_version = MODEL_VERSION
    return job


def export_rules() -> dict:
    """Everything the website needs to score a typed job title exactly like the collector."""
    from .moves import MOVES

    return {
        "model_version": MODEL_VERSION,
        "default_score": DEFAULT_SCORE,
        "min_score": MIN_SCORE,
        "max_score": MAX_SCORE,
        "unknown_reason": UNKNOWN_REASON,
        "bands": [{"name": n, "floor": f} for n, f in BANDS],
        "families": [
            {"key": f.key, "label": f.label, "base": f.base, "reason": f.reason, "pattern": _family_pattern(f)}
            for f in FAMILIES
        ],
        "modifiers": [{"key": k, "pattern": p, "points": pts, "reason": r} for k, p, pts, r in MODIFIERS],
        "moves": MOVES,
    }
