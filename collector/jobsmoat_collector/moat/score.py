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
           "Scripted phone and chat work is already being automated",
           ("telemarketer", "telemarketing", "appointment setter", "cold caller")),
    Family("transcription", "Transcription & data entry", 10,
           "Converting speech or documents to text is a core AI strength",
           ("transcriptionist", "transcription", "data entry", "data-entry", "typist")),
    Family("medical_admin", "Medical coding & billing", 18,
           "Coding and billing follow rules that software can apply",
           ("medical coder", "medical coding", "medical billing", "medical biller", "coding specialist",
            "billing specialist", "revenue cycle", "prior authorization", "insurance verification")),
    Family("customer_service", "Customer service & support", 22,
           "Routine support conversations are increasingly handled by AI agents",
           ("customer service", "customer support", "call center", "contact center", "customer care",
            "support specialist", "help desk", "helpdesk", "chat agent", "client services representative")),
    Family("clerical", "Clerical & administrative", 22,
           "Scheduling, filing and correspondence are highly automatable",
           ("receptionist", "administrative assistant", "admin assistant", "office assistant", "secretary",
            "clerk", "front desk coordinator", "scheduler", "office coordinator", "administrative coordinator",
            "executive assistant", "virtual assistant")),
    Family("back_office_finance", "Finance & insurance back office", 25,
           "Processing claims, invoices and loans is document-heavy and rules-based",
           ("bookkeeper", "bookkeeping", "accounts payable", "accounts receivable", "claims adjuster",
            "claims examiner", "claims processor", "claims specialist", "underwriter", "loan processor",
            "loan officer", "mortgage processor", "tax preparer", "payroll", "billing", "collections specialist")),
    Family("legal_support", "Legal support", 28,
           "Document review and drafting are areas where AI tools are advancing fast",
           ("paralegal", "legal assistant", "legal secretary", "document review", "litigation support")),
    Family("content", "Writing, translation & design", 30,
           "Generative AI produces first drafts of text, translations and images",
           ("copywriter", "content writer", "content creator", "writer", "editor", "proofreader",
            "translator", "interpreter", "graphic designer", "social media", "seo specialist")),
    Family("pharmacy_tech", "Pharmacy technician", 45,
           "Dispensing is increasingly automated, though patient contact remains",
           ("pharmacy technician", "pharmacy tech")),

    Family("software_it", "Software & IT", 40,
           "Coding and IT support are being reshaped by AI assistants",
           ("software engineer", "software developer", "developer", "programmer", "web developer",
            "qa tester", "quality assurance analyst", "it support", "desktop support",
            "systems administrator", "devops", "data engineer")),
    Family("analysis", "Analysis & research", 35,
           "Analyzing data and writing reports are core AI strengths",
           ("data analyst", "business analyst", "financial analyst", "research analyst", "analyst",
            "accountant", "auditor", "researcher")),

    # --- Strong moats ---
    Family("patient_care", "Hands-on patient care", 87,
           "Physical patient care, licensure and human trust are hard to automate",
           ("registered nurse", r"\brn\b", r"\blpn\b", r"\blvn\b", r"\bcna\b", "nurse", "nursing assistant",
            "nurse practitioner", "physician assistant", "physician", "surgeon", "anesthesiologist",
            "paramedic", r"\bemt\b", "respiratory therapist", "physical therapist", "occupational therapist",
            "speech language pathologist", "speech-language pathologist", "dental hygienist", "dentist",
            "surgical technologist", "surgical tech", "midwife", "home health aide", "caregiver",
            "personal care aide", "patient care technician", "direct support professional")),
    Family("skilled_trades", "Skilled trades", 88,
           "Hands-on work in varied, unpredictable sites is hard for AI and robots",
           ("electrician", "plumber", "pipefitter", "steamfitter", r"\bhvac\b", "refrigeration", "welder",
            "welding", "carpenter", "millwright", "lineman", "line worker", "lineworker", "elevator",
            "boilermaker", "sheet metal", "roofer", "mason", "bricklayer", "ironworker", "glazier",
            "insulation", "journeyman", "apprentice", "drywall", "painter", "solar installer",
            "fire sprinkler", "low voltage technician")),
    Family("public_safety", "Public safety & emergency response", 86,
           "Emergency response needs physical presence and judgment under pressure",
           ("firefighter", "fire fighter", "police officer", "sheriff", "deputy sheriff", "corrections officer",
            "correctional officer", "dispatcher", "lifeguard", "park ranger", "game warden")),
    Family("maintenance_repair", "Installation, maintenance & repair", 84,
           "Diagnosing and fixing physical equipment on site resists automation",
           ("maintenance technician", "maintenance mechanic", "diesel mechanic", "diesel technician",
            "automotive technician", "auto technician", "mechanic", "aircraft", r"\ba&p\b",
            "field service", "service technician", "wind turbine", "facilities technician",
            "installer", "repair technician", "equipment technician", "locksmith")),
    Family("construction_field", "Construction & field supervision", 82,
           "Running physical job sites takes coordination, safety judgment and presence",
           ("construction manager", "superintendent", "foreman", "site supervisor", "heavy equipment",
            "equipment operator", "crane operator", "excavator", "laborer", "construction")),
    Family("personal_services", "Personal & animal care services", 80,
           "Personal, in-person services depend on touch and relationships",
           ("hairstylist", "hair stylist", "barber", "cosmetologist", "esthetician", "massage therapist",
            "personal trainer", "veterinarian", "veterinary", "vet tech", "groomer", "dog trainer")),
    Family("behavioral_health", "Counseling & social services", 80,
           "Therapeutic relationships and complex human situations need people",
           ("social worker", "counselor", "therapist", "psychologist", r"\blcsw\b", r"\blmft\b",
            "case manager", "behavior technician", r"\brbt\b", "peer support", "youth worker")),
    Family("education_childcare", "Teaching & childcare", 76,
           "In-person teaching and childcare center on supervision and relationships",
           ("teacher", "special education", "paraprofessional", "teaching assistant", "childcare",
            "child care", "daycare", "preschool", "nanny", "coach", "instructor")),
    Family("allied_health", "Allied health & diagnostics", 72,
           "Patient-facing technical roles; some analysis tasks are automating",
           ("phlebotomist", "phlebotomy", "sonographer", "radiologic", "x-ray", "mri technologist",
            "medical assistant", "lab technician", "laboratory technician", "optician", "dietitian")),
    Family("agriculture_grounds", "Agriculture, grounds & outdoor work", 74,
           "Outdoor physical work in changing conditions is hard to automate",
           ("arborist", "tree trimmer", "landscaper", "landscaping", "groundskeeper", "farm",
            "agricultural", "nursery worker", "pest control", "exterminator")),
    Family("hospitality", "Food service & hospitality", 66,
           "In-person service and food prep; ordering and checkout are automating",
           ("chef", "cook", "line cook", "sous chef", "bartender", "server", "housekeeper",
            "housekeeping", "dishwasher", "barista", "host", "banquet")),
    Family("engineering_physical", "Engineering & inspection (physical systems)", 66,
           "Field work and accountability for physical systems keep humans in the loop",
           ("civil engineer", "mechanical engineer", "electrical engineer", "field engineer",
            "building inspector", "inspector", "surveyor", "safety manager", "safety specialist")),
    Family("retail_cashier", "Retail checkout", 25,
           "Checkout is moving to self-service and automated stores",
           ("cashier", "checkout", "retail associate", "sales associate", "stocker")),
    Family("management", "Operations & people management", 62,
           "Leading teams and operations relies on judgment, though reporting is automating",
           ("general manager", "store manager", "operations manager", "plant manager", "branch manager",
            "restaurant manager", "director", "manager")),
    Family("sales", "Sales & account management", 56,
           "Relationship selling holds up; prospecting and outreach are automating",
           ("account executive", "sales representative", "outside sales", "sales manager",
            "account manager", "real estate agent", "realtor", "business development", "sales")),
    Family("transportation", "Driving & transportation", 52,
           "Driving jobs are physical, but autonomous vehicles are a long-term threat",
           ("truck driver", r"\bcdl\b", "delivery driver", "driver", "courier", "bus operator",
            "pilot", "flight attendant", "dispatcher")),
    Family("production", "Production, warehouse & assembly", 45,
           "Repetitive production and warehouse tasks are targets for robotics",
           ("assembler", "production worker", "production associate", "machine operator", r"\bcnc\b",
            "machinist", "warehouse", "picker", "packer", "forklift", "material handler", "fulfillment")),
)

_COMPILED = tuple(
    (fam, re.compile("|".join(p if p.startswith(r"\b") else r"\b" + re.escape(p) + r"\b" for p in fam.patterns), re.I))
    for fam in FAMILIES
)

DEFAULT_SCORE = 50

_LICENSED = re.compile(r"\b(licensed|license|journeyman|master|certified|certification|board certified)\b", re.I)
_LEADERSHIP = re.compile(r"\b(senior|sr\.?|lead|supervisor|head|principal|chief|foreman)\b", re.I)
_ENTRY = re.compile(r"\b(entry[- ]level|junior|jr\.?|trainee|intern|internship)\b", re.I)


def band_for(score: int) -> str:
    if score >= 75:
        return "strong"
    if score >= 55:
        return "moderate"
    return "exposed"


def score_job(job: Job) -> Job:
    """Fill the moat_* fields on a job in place and return it."""
    title = job.title or ""
    family = next((fam for fam, rx in _COMPILED if rx.search(title)), None)

    reasons: list[str] = []
    if family is None:
        score = DEFAULT_SCORE
        job.moat_family = None
        job.moat_confidence = "low"
        reasons.append("Role not yet in the JobsMoat Index; neutral score until it is")
    else:
        score = family.base
        job.moat_family = family.key
        job.moat_confidence = "high"
        reasons.append(family.reason)

    if _LICENSED.search(title):
        score += 4
        reasons.append("Requires a license or certification")
    if family is not None and family.key != "management" and _LEADERSHIP.search(title):
        score += 4
        reasons.append("Senior and lead roles depend more on judgment")
    if _ENTRY.search(title):
        score -= 4
        reasons.append("Entry-level tasks are the first to be automated")
    if job.workplace_type == "remote":
        score -= 5
        reasons.append("Fully remote work is easier to automate or offshore")

    score = max(5, min(95, score))
    job.moat_score = score
    job.moat_band = band_for(score)
    job.moat_reasons = reasons
    job.moat_model_version = MODEL_VERSION
    return job
