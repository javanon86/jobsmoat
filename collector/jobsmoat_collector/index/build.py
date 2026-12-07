"""Build the JobsMoat Index (v1) from O*NET + task-level AI-exposure research.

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
     hazardous settings), from O*NET Work Context and Work Activities, scaled 0-1.
  3. Composite C = 0.6 * (1 - X) + 0.4 * H, converted to a percentile across all occupations and
     mapped to 5-95. So a Moat Score of 80 means more protected than about 80% of occupations.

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

MODEL_VERSION = "v1-onet-2026-12"
PKG_INDEX_DIR = Path(__file__).resolve().parents[1] / "data" / "index"
WEB_INDEX_DIR = Path(__file__).resolve().parents[3] / "web" / "data" / "index"

EXPOSURE_VALUE = {"E0": 0.0, "E1": 1.0, "E2": 0.5}

# name substring -> (source file, phrase used in explanations)
ANCHORS = {
    "Using Your Hands to Handle": ("context", "hands-on work with tools and equipment"),
    "Physical Proximity": ("context", "working in close contact with people"),
    "Responsible for Others' Health and Safety": ("context", "responsibility for people's health and safety"),
    "Outdoors, Exposed to Weather": ("context", "work outdoors in changing conditions"),
    "Exposed to Hazardous Equipment": ("context", "work around hazardous equipment"),
    "Spend Time Standing": ("context", "being on your feet on site"),
    "Assisting and Caring for Others": ("activities", "caring for and assisting people"),
    "Performing General Physical Activities": ("activities", "physical work"),
    "Repairing and Maintaining Mechanical Equipment": ("activities", "repairing and maintaining equipment"),
    "Repairing and Maintaining Electronic Equipment": ("activities", "repairing electronic systems"),
    "Operating Vehicles, Mechanized Devices, or Equipment": ("activities", "operating vehicles and machinery"),
    "Inspecting Equipment, Structures, or Materials": ("activities", "inspecting equipment and structures on site"),
    "Handling and Moving Objects": ("activities", "handling and moving materials"),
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
        "skills": _num(_read(_find(onet_dir, "Skills.txt"))),
        "knowledge": _num(_read(_find(onet_dir, "Knowledge.txt"))),
        "abilities": _num(_read(_find(onet_dir, "Abilities.txt"))),
        "job_zones": _read(_find(onet_dir, "Job Zones.txt")),
        "alt_titles": _read(_find(onet_dir, "Alternate Titles.txt", "Job Titles.txt")),
        "reported": _read(_find(onet_dir, "Sample of Reported Titles.txt", "Reported Titles.txt")),
    }
    return d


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


def explain(phrases: list[str], exposure: float, exposed_task: str | None) -> list[str]:
    reasons = []
    if len(phrases) >= 2:
        reasons.append(f"Stays human: {phrases[0]} and {phrases[1]}")
    elif phrases:
        reasons.append(f"Stays human: {phrases[0]}")
    pct = int(round(exposure * 100 / 5) * 5)
    if exposed_task and exposure >= 0.15:
        task = exposed_task.rstrip(".")
        task = task[0].lower() + task[1:]
        if len(task) > 90:
            task = task[:87].rsplit(" ", 1)[0] + "…"
        reasons.append(f"AI can help with tasks like: {task}")
    reasons.append(f"AI tools can speed up about {pct}% of this job's tasks today" if pct > 0
                   else "Very few of this job's tasks can be done by AI tools today")
    return reasons


# ----------------------------------------------------------------------------- titles



def display_titles(d: dict[str, pd.DataFrame]) -> dict[str, str]:
    """A friendly singular title per occupation: the first reported title shown in My Next Move."""
    out: dict[str, str] = {}
    rep = d["reported"]
    col = "Reported Job Title" if "Reported Job Title" in rep.columns else rep.columns[1]
    shown_col = next((c for c in rep.columns if "Shown" in c), None)
    pref = rep[rep[shown_col] == "Y"] if shown_col else rep
    for code, g in pref.groupby("O*NET-SOC Code"):
        out[code] = str(g[col].iloc[0]).strip()
    return out


def build_titles(d: dict[str, pd.DataFrame], valid: set[str]) -> list[list[str]]:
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
    alt_col = next(c for c in alt.columns if c in ("Alternate Title", "Job Title", "Title"))
    for code, title in zip(alt["O*NET-SOC Code"], alt[alt_col]):
        add(title, code, 1)
    if "Short Title" in alt.columns:
        for code, title in zip(alt["O*NET-SOC Code"], alt["Short Title"]):
            add(title, code, 1)
    # each title goes to the occupation that claims it most strongly (ties: lowest code)
    return sorted([key, sorted(codes.items(), key=lambda kv: (-kv[1], kv[0]))[0][0]] for key, codes in counts.items())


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


def build_transitions(occ: pd.DataFrame, vectors: np.ndarray, skills: pd.DataFrame, per_occ: int = 8) -> dict:
    sims = vectors @ vectors.T
    codes = occ["code"].tolist()
    scores = occ["score"].to_numpy()
    zones = occ["job_zone"].fillna(3).to_numpy()
    out = {}
    for i, code in enumerate(codes):
        floor = move_threshold(int(scores[i]))
        cand = np.where((scores >= floor) & (np.arange(len(codes)) != i))[0]
        if len(cand) == 0:
            continue
        gain = (scores[cand] - scores[i]) / 100
        zone_up = np.clip(zones[cand] - zones[i], 0, None)
        rank = 0.6 * sims[i, cand] + 0.3 * gain - 0.08 * zone_up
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
    occ["H"] = occ["H"].fillna(occ["H"].median())
    occ["composite"] = 0.6 * (1 - occ["exposure"]) + 0.4 * occ["H"]
    occ["score"] = (5 + 90 * occ["composite"].rank(pct=True, method="average")).round().astype(int)
    occ["band"] = occ["score"].map(band_for)
    occ["confidence"] = np.where((occ["n_tasks"] >= 8) & occ["code"].isin(anchors.index), "high", "medium")

    display = display_titles(d)
    records = []
    for r in occ.itertuples():
        phrases = []
        if r.code in anchors.index:
            row = anchors.loc[r.code].drop("H").dropna().sort_values(ascending=False)
            phrases = [p for p, v in row.items() if v >= 0.55][:2]
        title = display.get(r.code) or re.sub(r"s$", "", r.title.split(",")[0])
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
            "reasons": explain(phrases, float(r.exposure), r.exposed_task),
        })
    occ_out = pd.DataFrame(records).sort_values("code")

    vectors, skills = skill_profiles(d, occ_out["code"].tolist())
    transitions = build_transitions(occ_out.reset_index(drop=True), vectors, skills)
    titles = build_titles(d, set(occ_out["code"]))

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
