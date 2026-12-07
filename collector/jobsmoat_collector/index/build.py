"""Build the JobsMoat Index (v2) from O*NET + task-level AI-exposure research.

    python -m jobsmoat_collector build-index --onet path/to/db_text_folder --exposure path/to/full_labelset.tsv

Inputs
  * O*NET database (text files), CC BY 4.0, U.S. Department of Labor / ETA.
  * Eloundou, Manning, Mishkin & Rock, "GPTs are GPTs" (2023) task labels, MIT license
    (github.com/openai/GPTs-are-GPTs, data/full_labelset.tsv).

Method (per occupation)
  1. AI exposure X: importance-weighted share of the occupation's tasks that AI tools can speed
     up. Each task's exposure averages the GPT-4 and human annotator labels
     (E0 = 0, E2 = 0.5, E1 = 1: the paper's "beta" measure).
  2. Human anchor H: the occupation's three strongest work traits that keep people essential
     (hands-on work, physical presence, caring for others, safety responsibility, outdoor or
     hazardous settings, handling conflict, leading and coaching people), from O*NET Work
     Context and Work Activities, scaled 0-1.
  3. Automation factors (v2): R, routine physical work in controlled settings with little
     decision-making (where robots advance fastest; hands-on care is exempt), and V, jobs built
     around driving (self-driving vehicles; exempt when people, safety, leadership or repair
     dominate). Each counts only above its typical level, scaled 0-1.
  4. Composite C = 0.5 * (1 - X) + 0.5 * H - 0.25 * R - 0.15 * V, converted to a percentile
     across all occupations and mapped to 5-95. So a Moat Score of 80 means more protected than
     about 80% of occupations.

Outputs (written to collector/jobsmoat_collector/data/index/ and web/data/index/)
  occupations.json  code, title, display title, score, band, exposure, anchors, reasons, job zone
  titles.json       normalized job titles -> occupation code, for the title matcher
  transitions.json  for each occupation, the best higher-moat moves ranked by skill overlap
"""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path

import numpy as np
import pandas as pd

from ..moat.score import band_for
from .titles import normalize

log = logging.getLogger(__name__)

MODEL_VERSION = "v2-onet-2026-12"
PKG_INDEX_DIR = Path(__file__).resolve().parents[1] / "data" / "index"
WEB_INDEX_DIR = Path(__file__).resolve().parents[3] / "web" / "data" / "index"

EXPOSURE_VALUE = {"E0": 0.0, "E1": 1.0, "E2": 0.5}

# name substring -> (source file, phrase used in explanations)
ANCHORS = {
    "Using Your Hands to Handle": ("context", "hands-on work with tools and equipment"),
    "Physical Proximity": ("context", "working in close contact with people"),
    "Health and Safety of Other Workers": ("context", "responsibility for other people's safety"),
    "Outdoors, Exposed to All Weather Conditions": ("context", "work outdoors in changing conditions"),
    "Exposed to Hazardous Equipment": ("context", "work around hazardous equipment"),
    "Spend Time Standing": ("context", "being on your feet on site"),
    "Assisting and Caring for Others": ("activities", "caring for and assisting people"),
    "Performing General Physical Activities": ("activities", "physical work"),
    "Repairing and Maintaining Mechanical Equipment": ("activities", "repairing and maintaining equipment"),
    "Repairing and Maintaining Electronic Equipment": ("activities", "repairing electronic systems"),
    "Operating Vehicles, Mechanized Devices, or Equipment": ("activities", "operating vehicles and machinery"),
    "Inspecting Equipment, Structures, or Materials": ("activities", "inspecting equipment and structures on site"),
    "Handling and Moving Objects": ("activities", "handling and moving materials"),
    # v2: people-centered work that AI supports but doesn't replace
    "Dealing with Violent or Physically Aggressive People": ("context", "handling tense, unpredictable situations"),
    "Conflict Situations": ("context", "handling conflict face to face"),
    "Exposed to Disease or Infections": ("context", "hands-on care around illness"),
    "Coordinate or Lead Others": ("context", "leading and coordinating people"),
    "Resolving Conflicts and Negotiating": ("activities", "resolving conflicts between people"),
    "Coaching and Developing Others": ("activities", "coaching and developing people"),
}

ROBOT_WEIGHT = 0.25
DRIVING_WEIGHT = 0.15
AUTOMATION_REASONS = {
    "robot": "Robots and automated equipment are taking on more of this kind of routine work",
    "driving": "Self-driving technology may change this work over time",
}

JOB_ZONE_TRAINING = {
    1: "Little or no preparation needed",
    2: "Some preparation: a few months of training or an apprenticeship",
    3: "Medium preparation: vocational school, an associate's degree or an apprenticeship",
    4: "Considerable preparation: usually a bachelor's degree",
    5: "Extensive preparation: usually a graduate degree",
}


# ----------------------------------------------------------------------------- loading

def _key(name: str) -> str:
    """'Occupation Data.txt', 'occupation_data.csv' and 'Occupation Data.xlsx' all -> 'occupationdata'."""
    return re.sub(r"[^a-z0-9]", "", name.lower().rsplit(".", 1)[0])


def _find(onet_dir: Path, *names: str) -> Path:
    files = [p for p in onet_dir.rglob("*") if p.suffix.lower() in (".txt", ".csv", ".xlsx") and not p.name.startswith("._")]
    for name in names:
        matches = sorted((p for p in files if _key(p.name) == _key(name)),
                         key=lambda p: (".csv", ".txt", ".xlsx").index(p.suffix.lower()))
        if matches:
            return matches[0]
    raise FileNotFoundError(f"None of {names} found under {onet_dir}")


def _read(path: Path) -> pd.DataFrame:
    """O*NET ships tab-delimited text, CSV and Excel; read whichever we were given as strings."""
    suffix = path.suffix.lower()
    if suffix == ".xlsx":
        return pd.read_excel(path, dtype=str)
    if suffix == ".csv":
        return pd.read_csv(path, dtype=str, encoding="utf-8-sig", on_bad_lines="skip")
    return pd.read_csv(path, sep="\t", dtype=str, encoding="utf-8-sig", on_bad_lines="skip", quoting=3)


def _num(df: pd.DataFrame, col: str = "Data Value") -> pd.DataFrame:
    df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def load_onet(onet_dir: Path) -> dict[str, pd.DataFrame]:
    d = {
        "occupations": _read(_find(onet_dir, "Occupation Data.txt")),
        "task_ratings": _num(_read(_find(onet_dir, "Task Ratings.txt"))),
        "context": _num(_read(_find(onet_dir, "Work Context.txt"))),
        "activities": _num(_read(_find(onet_dir, "Work Activities.txt"))),
        "skills": _num(_read_skills(onet_dir)),
        "knowledge": _num(_read(_find(onet_dir, "Knowledge.txt"))),
        "abilities": _num(_read(_find(onet_dir, "Abilities.txt"))),
        "job_zones": _read(_find(onet_dir, "Job Zones.txt")),
        "alt_titles": _read(_find(onet_dir, "Alternate Titles.txt", "Job Titles.txt")),
        "reported": _read(_find(onet_dir, "Sample of Reported Titles.txt", "Reported Titles.txt")),
    }
    try:
        d["related"] = _read(_find(onet_dir, "Related Occupations.txt"))
    except FileNotFoundError:
        d["related"] = pd.DataFrame(columns=["O*NET-SOC Code", "Related O*NET-SOC Code", "Relatedness Tier"])
    return d


def _read_skills(onet_dir: Path) -> pd.DataFrame:
    """O*NET 31.0 split Skills into Essential Skills + Transferable Skills; older releases have Skills."""
    try:
        return _read(_find(onet_dir, "Skills.txt"))
    except FileNotFoundError:
        return pd.concat([_read(_find(onet_dir, "Essential Skills.txt")), _read(_find(onet_dir, "Transferable Skills.txt"))])


# ----------------------------------------------------------------------------- scoring

def task_exposure(exposure_path: Path, task_ratings: pd.DataFrame) -> pd.DataFrame:
    """Per-occupation importance-weighted AI exposure, plus the most exposed core task."""
    t = pd.read_csv(exposure_path, sep="\t")
    t = t.rename(columns={"O*NET-SOC Code": "code", "Task ID": "task_id"})
    gpt = t["gpt4_exposure"].map(EXPOSURE_VALUE)
    human = t["human_exposure_agg"].map(EXPOSURE_VALUE)
    t["exposure"] = pd.concat([gpt, human], axis=1).mean(axis=1, skipna=True)
    t["task_id"] = pd.to_numeric(t["task_id"], errors="coerce").astype("Int64").astype(str)

    imp = task_ratings[task_ratings["Scale ID"] == "IM"][["O*NET-SOC Code", "Task ID", "Data Value"]]
    imp = imp.rename(columns={"O*NET-SOC Code": "code", "Task ID": "task_id", "Data Value": "importance"})
    imp["task_id"] = pd.to_numeric(imp["task_id"], errors="coerce").astype("Int64").astype(str)
    t = t.merge(imp, on=["code", "task_id"], how="left")
    fallback = np.where(t["Task Type"].eq("Supplemental"), 2.5, 3.5)
    t["weight"] = t["importance"].fillna(pd.Series(fallback, index=t.index))

    rows = []
    for code, g in t.dropna(subset=["exposure"]).groupby("code"):
        x = float(np.average(g["exposure"], weights=g["weight"]))
        exposed = g[(g["exposure"] >= 0.5) & (g["Task Type"] != "Supplemental")]
        example = None
        if len(exposed):
            top = exposed.sort_values(["weight", "exposure"], ascending=False).iloc[0]
            example = str(top["Task"])
        rows.append({"code": code, "exposure": x, "n_tasks": len(g), "exposed_task": example})
    return pd.DataFrame(rows)


def human_anchors(context: pd.DataFrame, activities: pd.DataFrame) -> pd.DataFrame:
    """Per-occupation 0-1 strength on each human anchor, plus H = mean of the top three."""
    frames = []
    for needle, (source, phrase) in ANCHORS.items():
        df = context if source == "context" else activities
        scale = "CX" if source == "context" else "IM"
        sel = df[(df["Scale ID"] == scale) & df["Element Name"].str.contains(needle, regex=False, na=False)]
        if sel.empty:
            log.warning("Anchor not found in O*NET: %s", needle)
            continue
        s = sel.groupby("O*NET-SOC Code")["Data Value"].mean()
        frames.append(((s - 1) / 4).clip(0, 1).rename(phrase))
    a = pd.concat(frames, axis=1)
    top3 = np.sort(a.fillna(0).to_numpy(), axis=1)[:, -3:]
    a["H"] = top3.mean(axis=1)
    a.index.name = "code"
    return a


def _feature(df: pd.DataFrame, scale: str, needle: str) -> pd.Series:
    sel = df[(df["Scale ID"] == scale) & df["Element Name"].str.contains(needle, regex=False, na=False)]
    if sel.empty:
        log.warning("O*NET element not found: %s", needle)
        return pd.Series(dtype=float)
    return ((sel.groupby("O*NET-SOC Code")["Data Value"].mean() - 1) / 4).clip(0, 1)


def _above_typical(s: pd.Series, quantile: float) -> pd.Series:
    """0 up to the given quantile, then rising to 1 at the maximum."""
    q = s.quantile(quantile)
    span = s.max() - q
    return ((s - q).clip(lower=0) / span) if span > 0 else s * 0


def automation_factors(context: pd.DataFrame, activities: pd.DataFrame) -> pd.DataFrame:
    """R: routine physical work in controlled settings (robots); V: driving-centered work (self-driving)."""
    f = {
        "freedom": _feature(context, "CX", "Freedom to Make Decisions"),
        "determine": _feature(context, "CX", "Determine Tasks"),
        "solve": _feature(activities, "IM", "Making Decisions and Solving"),
        "creative": _feature(activities, "IM", "Thinking Creatively"),
        "handle": _feature(activities, "IM", "Handling and Moving"),
        "physical": _feature(activities, "IM", "Performing General Physical"),
        "repetitive": _feature(context, "CX", "Repetitive Motions"),
        "indoor": _feature(context, "CX", "Indoors, Environmentally Controlled"),
        "pace": _feature(context, "CX", "Pace Determined"),
        "repeat": _feature(context, "CX", "Importance of Repeating"),
        "outdoor": _feature(context, "CX", "Outdoors, Exposed"),
        "care": _feature(activities, "IM", "Assisting and Caring"),
        "vehicle": _feature(context, "CX", "In an Enclosed Vehicle"),
        "operate": _feature(activities, "IM", "Operating Vehicles"),
        "violent": _feature(context, "CX", "Violent or Physically"),
        "conflict": _feature(context, "CX", "Conflict Situations"),
        "lead": _feature(context, "CX", "Coordinate or Lead"),
        "repair": _feature(activities, "IM", "Repairing and Maintaining Mechanical"),
    }
    f = pd.DataFrame(f)
    f = f.fillna(f.median(numeric_only=True))
    autonomy = f[["freedom", "determine", "solve", "creative"]].mean(axis=1)
    physical = f[["handle", "physical", "repetitive"]].mean(axis=1)
    structured = (f["indoor"] + f["pace"] + f["repeat"]) / 3 * (1 - f["outdoor"])
    robot = physical * (1 - autonomy) * structured * (1 - f["care"])
    driving = f["vehicle"] * f["operate"] * (1 - f[["violent", "care", "lead", "conflict", "repair"]].max(axis=1))
    out = pd.DataFrame({"R": _above_typical(robot, 0.6), "V": _above_typical(driving, 0.8)})
    out.index.name = "code"
    return out


def explain(phrases: list[str], exposure: float, exposed_task: str | None,
            robot: float = 0.0, driving: float = 0.0) -> list[str]:
    reasons = []
    if len(phrases) >= 2:
        reasons.append(f"Stays human: {phrases[0]} and {phrases[1]}")
    elif phrases:
        reasons.append(f"Stays human: {phrases[0]}")
    pct = int(round(exposure * 100 / 5) * 5)
    if isinstance(exposed_task, str) and exposed_task and exposure >= 0.15:
        task = exposed_task.rstrip(".")
        task = task[0].lower() + task[1:]
        if len(task) > 90:
            task = task[:87].rsplit(" ", 1)[0] + "…"
        reasons.append(f"AI can help with tasks like: {task}")
    reasons.append(f"AI tools can speed up about {pct}% of this job's tasks today" if pct > 0
                   else "Very few of this job's tasks can be done by AI tools today")
    if robot >= 0.3:
        reasons.append(AUTOMATION_REASONS["robot"])
    if driving >= 0.3:
        reasons.append(AUTOMATION_REASONS["driving"])
    return reasons


# ----------------------------------------------------------------------------- titles



# A few occupations whose O*NET names don't read like a job title
DISPLAY_OVERRIDES = {
    "49-9021.00": "HVAC Technician",
    "53-3032.00": "Truck Driver (CDL)",
    "43-4051.00": "Customer Service Representative",
    "43-6014.00": "Administrative Assistant",
    "37-3011.00": "Landscaper",
    "49-3031.00": "Diesel Mechanic",
    "33-3051.00": "Police Officer",
    "49-3023.00": "Automotive Technician",
    "29-2061.00": "Licensed Practical Nurse (LPN)",
    "47-1011.00": "Construction Supervisor",
}


def _singular_word(word: str) -> str:
    low = word.lower()
    if len(low) > 4 and low.endswith("ies"):
        return word[:-3] + "y"
    if low.endswith(("sses", "xes", "ches", "shes", "zes")):
        return word[:-2]
    if low.endswith("s") and not low.endswith(("ss", "us")):
        return word[:-1]
    return word


def _singular_phrase(phrase: str) -> str:
    words = phrase.strip().split(" ")
    words[-1] = _singular_word(words[-1])
    return " ".join(words)


def _clean(title: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"\(.*?\)", "", title)).strip()


def display_titles(d: dict[str, pd.DataFrame]) -> dict[str, str]:
    """A friendly singular job title per occupation.
    'Electricians' -> 'Electrician'; 'Cooks, Restaurant' -> 'Restaurant Cook'; list-style names like
    'Plumbers, Pipefitters, and Steamfitters' -> the best-matching reported title ('Plumber')."""
    occ = d["occupations"].set_index("O*NET-SOC Code")["Title"]
    rep = d["reported"]
    col = "Reported Job Title" if "Reported Job Title" in rep.columns else rep.columns[-2]
    shown_col = next((c for c in rep.columns if "Shown" in c), None)
    out: dict[str, str] = {}
    for code, onet_title in occ.items():
        if code in DISPLAY_OVERRIDES:
            out[code] = DISPLAY_OVERRIDES[code]
            continue
        helper = re.match(r"Helpers--(.+)", onet_title)
        if helper:  # 'Helpers--Carpenters' -> 'Carpenter Helper'
            out[code] = f"{_singular_phrase(helper.group(1).split(',')[0])} Helper"
            continue
        onet_title = re.sub(r"(\w+)/\w+", r"\1", onet_title)  # 'Directors/Managers' -> 'Directors'
        onet_title = re.sub(r",\s*Except\b.*$", "", onet_title)  # drop ', Except Special Education'

        parts = [p.strip() for p in onet_title.split(",")]
        if len(parts) == 1 and " and " not in onet_title:
            out[code] = _singular_phrase(onet_title)
            continue
        if len(parts) == 2 and len(parts[1].split()) <= 2 and " and " not in onet_title:
            out[code] = f"{parts[1]} {_singular_phrase(parts[0])}"
            continue
        target = set(normalize(onet_title).split())
        first = normalize(_singular_word(parts[0].split(" and ")[0].split()[0]))
        best, best_key = None, None
        rows = rep[rep["O*NET-SOC Code"] == code]
        for title, shown in zip(rows[col], rows[shown_col] if shown_col else ["Y"] * len(rows)):
            if not isinstance(title, str):
                continue
            clean = _clean(title)
            words = normalize(clean).split()
            if not words:
                continue
            precision = len(set(words) & target) / len(words)
            key = (first in words, precision, shown == "Y", -len(words), -len(clean))
            if precision >= 0.5 and (best_key is None or key > best_key):
                best, best_key = clean, key
        if best is None and len(parts) > 2:
            # 'Computer, Automated Teller, and Office Machine Repairers' -> 'Computer Repairer'
            head_noun = _singular_word(parts[-1].split(" and ")[-1].split()[-1])
            best = f"{parts[0]} {head_noun}" if not parts[0].endswith(head_noun) else parts[0]
        out[code] = best or _singular_phrase(parts[0].split(" and ")[0])
    return out


# Titles employers use that O*NET lacks or assigns to a less common occupation.
TITLE_OVERRIDES = {
    "Travel Nurse": "29-1141.00", "Travel RN": "29-1141.00", "Staff RN": "29-1141.00",
    "RN Registered Nurse": "29-1141.00", "Travel LPN": "29-2061.00",
    "Travel CNA": "31-1131.00", "Nurse Aide": "31-1131.00", "STNA": "31-1131.00",
    "Automotive Technician": "49-3023.00", "Auto Technician": "49-3023.00",
    "Master Automotive Technician": "49-3023.00", "Automotive Service Technician": "49-3023.00",
    "Surgical Tech": "29-2055.00", "Surgical Technician": "29-2055.00", "Travel Surgical Tech": "29-2055.00",
    "Foreperson": "47-1011.00", "General Foreperson": "47-1011.00", "Construction Foreperson": "47-1011.00",
    "Foreman": "47-1011.00", "General Foreman": "47-1011.00",
    "Mechanical Journeyperson": "47-2152.00", "Journeyperson Electrician": "47-2111.00",
}


def build_titles(d: dict[str, pd.DataFrame], valid: set[str], preferred: frozenset[str] = frozenset()) -> list[list[str]]:
    """normalized title -> code; reported titles first, then occupation titles, then alternates."""
    counts: dict[str, dict[str, int]] = {}

    def add(title, code, weight):
        if code not in valid or not isinstance(title, str):
            return
        key = normalize(title)
        if key:
            counts.setdefault(key, {})
            counts[key][code] = counts[key].get(code, 0) + weight

    rep = d["reported"]
    rep_col = "Reported Job Title" if "Reported Job Title" in rep.columns else rep.columns[1]
    for code, title in zip(rep["O*NET-SOC Code"], rep[rep_col]):
        add(title, code, 5)
    for code, title in zip(d["occupations"]["O*NET-SOC Code"], d["occupations"]["Title"]):
        add(title, code, 4)
    alt = d["alt_titles"]
    alt_col = next(c for c in ("Alternate Title", "Job Title") if c in alt.columns)
    for code, title in zip(alt["O*NET-SOC Code"], alt[alt_col]):
        add(title, code, 1)
    if "Short Title" in alt.columns:
        for code, title in zip(alt["O*NET-SOC Code"], alt["Short Title"]):
            add(title, code, 1)
    # each title goes to the occupation that claims it most strongly;
    # ties go to common destination jobs first, then the lowest code
    chosen = {key: sorted(codes.items(), key=lambda kv: (-kv[1], kv[0] not in preferred, kv[0]))[0][0]
              for key, codes in counts.items()}
    for title, code in TITLE_OVERRIDES.items():
        if code in valid:
            chosen[normalize(title)] = code
    return sorted([key, code] for key, code in chosen.items())


# ----------------------------------------------------------------------------- transitions

def skill_profiles(d: dict[str, pd.DataFrame], codes: list[str]) -> tuple[np.ndarray, pd.DataFrame]:
    parts = []
    for name in ("skills", "knowledge", "abilities", "activities"):
        df = d[name]
        im = df[df["Scale ID"] == "IM"].pivot_table(index="O*NET-SOC Code", columns="Element Name",
                                                    values="Data Value", aggfunc="mean")
        parts.append(im.add_prefix(f"{name}:"))
    m = pd.concat(parts, axis=1).reindex(codes)
    m = m.fillna(m.mean())
    z = (m - m.mean()) / m.std(ddof=0).replace(0, 1)
    v = z.to_numpy()
    v = v / np.linalg.norm(v, axis=1, keepdims=True).clip(min=1e-9)
    skills_only = d["skills"][d["skills"]["Scale ID"] == "IM"].pivot_table(
        index="O*NET-SOC Code", columns="Element Name", values="Data Value", aggfunc="mean").reindex(codes)
    return v, skills_only


def move_threshold(score: int) -> int:
    return 75 if score >= 75 else max(55, score + 10)


RELATED_BONUS = {"Primary-Short": 0.10, "Primary-Long": 0.06, "Supplemental": 0.03}
DESTINATIONS_PATH = Path(__file__).with_name("destinations.txt")


def load_destinations(occupations: pd.DataFrame, path: Path = DESTINATIONS_PATH) -> set[str]:
    by_title = dict(zip(occupations["title"], occupations["code"]))
    codes = set()
    for line in path.read_text().splitlines():
        title = line.split("#", 1)[0].strip()
        if not title:
            continue
        if title in by_title:
            codes.add(by_title[title])
        else:
            log.warning("Destination not in O*NET: %s", title)
    return codes


CURATED_BONUS = 0.4


def curated_moves(occ: pd.DataFrame, titles: list[list[str]]) -> dict[str, set[str]]:
    """Editorial moves (moat/moves.py) mapped onto O*NET codes: each occupation's v0 family gives a
    few hand-picked target jobs, which get a ranking boost."""
    from ..models import Job
    from ..moat.moves import MOVES
    from ..moat.score import score_job as score_rules
    from .titles import TitleMatcher

    matcher = TitleMatcher(titles)
    targets_by_family: dict[str, set[str]] = {}
    for family, moves in MOVES.items():
        codes = set()
        for m in moves:
            hit = matcher.match(m["search"])
            if hit:
                codes.add(hit.code)
        targets_by_family[family] = codes
    out = {}
    for r in occ.itertuples():
        family = None
        for title in (r.display_title, r.title):
            family = score_rules(Job(source="index", source_job_id="0", title=title, url="-")).moat_family
            if family:
                break
        out[r.code] = targets_by_family.get(family, set()) if family else set()
    return out


def build_transitions(occ: pd.DataFrame, vectors: np.ndarray, skills: pd.DataFrame, related: pd.DataFrame,
                      destinations: set[str], curated: dict[str, set[str]] | None = None, per_occ: int = 8) -> dict:
    """For each occupation, rank higher-moat moves among common destination jobs and O*NET's own
    related occupations, by skill overlap, score gain and training gap."""
    sims = vectors @ vectors.T
    bonus: dict[tuple[str, str], float] = {}
    for a, b, tier in zip(related["O*NET-SOC Code"], related["Related O*NET-SOC Code"], related["Relatedness Tier"]):
        bonus[(a, b)] = max(bonus.get((a, b), 0.0), RELATED_BONUS.get(tier, 0.0))
    codes = occ["code"].tolist()
    scores = occ["score"].to_numpy()
    zones = occ["job_zone"].fillna(3).to_numpy()
    out = {}
    for i, code in enumerate(codes):
        floor = move_threshold(int(scores[i]))
        picks = (curated or {}).get(code, set())
        allowed = np.array([c in destinations or c in picks or bonus.get((code, c), 0.0) > 0 for c in codes])
        cand = np.where((scores >= floor) & (np.arange(len(codes)) != i) & allowed)[0]
        if len(cand) == 0:
            continue
        gain = (scores[cand] - scores[i]) / 100
        zone_up = np.clip(zones[cand] - zones[i], 0, None)
        related_bonus = np.array([bonus.get((code, codes[j]), 0.0) + (CURATED_BONUS if codes[j] in picks else 0.0)
                                  for j in cand])
        big_jump = (zone_up >= 2).astype(float)  # e.g. no degree -> a graduate degree
        rank = 0.7 * sims[i, cand] + 0.2 * gain - 0.08 * zone_up - 0.15 * big_jump + related_bonus
        order = cand[np.argsort(-rank)][:per_occ]
        moves = []
        for j in order:
            shared = []
            if code in skills.index and codes[j] in skills.index:
                both = pd.concat([skills.loc[code], skills.loc[codes[j]]], axis=1).min(axis=1)
                shared = [s for s in both.sort_values(ascending=False).index[:3] if both[s] >= 3.0]
            moves.append({
                "code": codes[j],
                "similarity": round(float(sims[i, j]), 3),
                "gain": int(scores[j] - scores[i]),
                "zone_change": int(zones[j] - zones[i]),
                "shared_skills": shared,
                "onet_related": bonus.get((code, codes[j]), 0.0) > 0,
                "curated": codes[j] in picks,
            })
        out[code] = moves
    return out


# ----------------------------------------------------------------------------- main

def build(onet_dir: Path, exposure_path: Path, out_dirs: tuple[Path, ...] = (PKG_INDEX_DIR, WEB_INDEX_DIR)) -> pd.DataFrame:
    d = load_onet(Path(onet_dir))
    base = d["occupations"][["O*NET-SOC Code", "Title"]].rename(columns={"O*NET-SOC Code": "code", "Title": "title"})

    exp = task_exposure(Path(exposure_path), d["task_ratings"])
    anchors = human_anchors(d["context"], d["activities"])
    zones = d["job_zones"][["O*NET-SOC Code", "Job Zone"]].rename(columns={"O*NET-SOC Code": "code", "Job Zone": "job_zone"})
    zones["job_zone"] = pd.to_numeric(zones["job_zone"], errors="coerce")

    occ = base.merge(exp, on="code", how="inner").merge(anchors[["H"]], left_on="code", right_index=True, how="left")
    occ = occ.merge(zones, on="code", how="left")
    occ = occ.merge(automation_factors(d["context"], d["activities"]), left_on="code", right_index=True, how="left")
    occ[["R", "V"]] = occ[["R", "V"]].fillna(0)
    occ["H"] = occ["H"].fillna(occ["H"].median())
    occ["composite"] = (0.5 * (1 - occ["exposure"]) + 0.5 * occ["H"]
                        - ROBOT_WEIGHT * occ["R"] - DRIVING_WEIGHT * occ["V"])
    occ["score"] = (5 + 90 * occ["composite"].rank(pct=True, method="average")).round().astype(int)
    occ["band"] = occ["score"].map(band_for)
    occ["confidence"] = np.where((occ["n_tasks"] >= 8) & occ["code"].isin(anchors.index), "high", "medium")

    display = display_titles(d)
    records = []
    for r in occ.itertuples():
        phrases = []
        if r.code in anchors.index:
            row = anchors.loc[r.code].drop("H").dropna().sort_values(ascending=False)
            physical = max(row.get("physical work", 0), row.get("handling and moving materials", 0))
            # keyboards count as "using your hands" in O*NET; only call it hands-on with real physical work
            phrases = [p for p, v in row.items()
                       if v >= 0.7 and not (p.startswith("hands-on") and physical < 0.5)][:2]
        if r.score < 30:  # "stays human" reads oddly on a job AI is reshaping fast
            phrases = []
        title = display.get(r.code) or _singular_title(r.title)
        records.append({
            "code": r.code,
            "title": r.title,
            "display_title": title,
            "score": int(r.score),
            "band": r.band,
            "exposure": round(float(r.exposure), 3),
            "human_anchor": round(float(r.H), 3),
            "job_zone": None if pd.isna(r.job_zone) else int(r.job_zone),
            "training": JOB_ZONE_TRAINING.get(None if pd.isna(r.job_zone) else int(r.job_zone)),
            "confidence": r.confidence,
            "reasons": explain(phrases, float(r.exposure), r.exposed_task, float(r.R), float(r.V)),
        })
    occ_out = pd.DataFrame(records).sort_values("code")

    vectors, skills = skill_profiles(d, occ_out["code"].tolist())
    destinations = load_destinations(occ_out)
    titles = build_titles(d, set(occ_out["code"]), frozenset(destinations))
    curated = curated_moves(occ_out, titles)
    transitions = build_transitions(occ_out.reset_index(drop=True), vectors, skills, d["related"], destinations, curated)

    meta = {
        "model_version": MODEL_VERSION,
        "sources": [
            "O*NET database (U.S. Department of Labor, Employment and Training Administration), CC BY 4.0",
            "Eloundou, Manning, Mishkin & Rock, 'GPTs are GPTs' (2023) task exposure labels, MIT license",
        ],
    }
    for out in out_dirs:
        out.mkdir(parents=True, exist_ok=True)
        (out / "occupations.json").write_text(json.dumps({**meta, "occupations": occ_out.to_dict("records")}, indent=None))
        (out / "titles.json").write_text(json.dumps({**meta, "titles": titles}, separators=(",", ":")))
        (out / "transitions.json").write_text(json.dumps({**meta, "transitions": transitions}, separators=(",", ":")))
    log.info("Index built: %d occupations, %d titles, %d with moves", len(occ_out), len(titles), len(transitions))
    return occ_out
