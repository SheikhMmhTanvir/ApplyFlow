"""Deterministic job matching engine.

Match Score = w_skills*Skill + w_title*Title + w_location*Location + w_experience*Experience
(default weights 45/25/15/15, configurable). Every component is a 0-100 score computed in
plain Python; the weighted total is normalized by the weight sum so it always lies in 0-100.
AI is never used for numbers.
"""

from __future__ import annotations

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, defer

from app.core.config import DEFAULT_WEIGHTS
from app.core.logging import get_logger
from app.models import CandidateProfile, Job, JobMatch
from app.models.enums import ExperienceLevel, NotificationKind, RemotePreference, RemoteType
from app.services.normalization import extract_qualifications
from app.services.profile_service import candidate_experience_years, get_profile, profile_skill_names
from app.services.settings_service import get_setting

logger = get_logger(__name__)

PREFERRED_SKILL_WEIGHT = 0.5
NEUTRAL = 50.0

_STOP = {"and", "or", "the", "a", "an", "of", "for", "to", "in", "with", "at", "-", "&", "remote", "m", "f", "d", "x"}
_TITLE_SYNONYMS = {
    "engineer": "developer",
    "dev": "developer",
    "programmer": "developer",
    "swe": "software developer",
    "sde": "software developer",
    "back": "backend",
    "back-end": "backend",
    "internship": "intern",
    "jr": "junior",
    "sr": "senior",
    "ml": "machine learning",
    "ai": "artificial intelligence",
}
_LEVEL_WORDS = {"intern", "junior", "senior", "lead", "principal", "staff", "graduate", "entry", "level", "mid", "trainee"}


@dataclass
class CandidateSnapshot:
    skills: list[str]
    preferred_titles: list[str]
    preferred_locations: list[str]
    remote_preference: RemotePreference
    experience_years: float
    employment_types: list[str]
    location: str = ""


@dataclass
class MatchResult:
    overall: float
    skill: float
    title: float
    location: float
    experience: float
    weights: dict[str, float]
    matched_skills: list[str] = field(default_factory=list)
    missing_skills: list[str] = field(default_factory=list)
    matched_preferred: list[str] = field(default_factory=list)
    missing_preferred: list[str] = field(default_factory=list)
    required_qualifications: list[str] = field(default_factory=list)
    experience_gaps: list[str] = field(default_factory=list)
    location_compatibility: str = ""
    explanation: str = ""

    def details(self) -> dict[str, Any]:
        return {
            "matched_skills": self.matched_skills,
            "missing_skills": self.missing_skills,
            "matched_preferred_skills": self.matched_preferred,
            "missing_preferred_skills": self.missing_preferred,
            "required_qualifications": self.required_qualifications,
            "experience_gaps": self.experience_gaps,
            "location_compatibility": self.location_compatibility,
            "explanation": self.explanation,
        }


def snapshot_from_profile(profile: CandidateProfile) -> CandidateSnapshot:
    return CandidateSnapshot(
        skills=profile_skill_names(profile),
        preferred_titles=list(profile.preferred_job_titles or []),
        preferred_locations=list(profile.preferred_locations or []),
        remote_preference=profile.remote_preference or RemotePreference.ANY,
        experience_years=candidate_experience_years(profile),
        employment_types=list(profile.employment_types or []),
        location=profile.location or "",
    )


def normalize_weights(raw: dict[str, Any] | None) -> dict[str, float]:
    weights = dict(DEFAULT_WEIGHTS)
    for key in DEFAULT_WEIGHTS:
        if raw and key in raw:
            try:
                weights[key] = max(0.0, float(raw[key]))
            except (TypeError, ValueError):
                continue
    if sum(weights.values()) <= 0:
        return dict(DEFAULT_WEIGHTS)
    return weights


# ------------------------------------------------------------------------------- components
def skill_score(
    candidate_skills: Iterable[str], required: list[str], preferred: list[str]
) -> tuple[float, list[str], list[str], list[str], list[str]]:
    have = {s.lower() for s in candidate_skills}
    matched = [s for s in required if s.lower() in have]
    missing = [s for s in required if s.lower() not in have]
    matched_p = [s for s in preferred if s.lower() in have]
    missing_p = [s for s in preferred if s.lower() not in have]
    total = len(required) + PREFERRED_SKILL_WEIGHT * len(preferred)
    if total == 0:
        return NEUTRAL, matched, missing, matched_p, missing_p
    got = len(matched) + PREFERRED_SKILL_WEIGHT * len(matched_p)
    return 100.0 * got / total, matched, missing, matched_p, missing_p


def _stem(token: str) -> str:
    if len(token) > 5 and token.endswith("ing"):
        return token[:-3]
    if len(token) > 3 and token.endswith("s") and not token.endswith("ss"):
        return token[:-1]
    return token


def _title_tokens(title: str) -> set[str]:
    tokens: set[str] = set()
    for raw in re.findall(r"[a-z0-9+#.\-]+", title.lower()):
        raw = raw.strip(".-")
        mapped = _TITLE_SYNONYMS.get(raw) or _TITLE_SYNONYMS.get(_stem(raw)) or _stem(raw)
        tokens.update(mapped.split())
    return tokens - _STOP


def title_score(job_title: str, preferred_titles: list[str]) -> float:
    if not preferred_titles:
        return NEUTRAL
    jt = _title_tokens(job_title)
    if not jt:
        return 0.0
    best = 0.0
    for pref in preferred_titles:
        pt = _title_tokens(pref)
        if not pt:
            continue
        core_p, core_j = pt - _LEVEL_WORDS, jt - _LEVEL_WORDS
        core_overlap = len(core_p & core_j) / len(core_p) if core_p else 0.0
        level_ok = 1.0 if not (pt & _LEVEL_WORDS) or (pt & jt & _LEVEL_WORDS) else 0.7
        fuzzy = SequenceMatcher(None, " ".join(sorted(pt)), " ".join(sorted(jt))).ratio()
        score = 100.0 * max(core_overlap * level_ok, fuzzy * 0.9)
        best = max(best, score)
    return min(100.0, best)


def location_score(job_location: str, remote_type: RemoteType, cand: CandidateSnapshot) -> tuple[float, str]:
    pref = cand.remote_preference
    locs = [p.lower().strip() for p in cand.preferred_locations if p.strip()]
    remote_ok = pref in (RemotePreference.REMOTE_ONLY, RemotePreference.ANY, RemotePreference.HYBRID) or "remote" in locs
    job_loc = (job_location or "").lower()
    physical_locs = [p for p in locs if p not in {"remote", "anywhere", "international remote"}]
    in_preferred_place = any(p and p in job_loc for p in physical_locs)
    if remote_type == RemoteType.REMOTE:
        if remote_ok:
            restricted = re.search(r"\b(us|usa|united states|uk|eu|europe|canada|only)\b", job_loc)
            if restricted and not in_preferred_place:
                return 70.0, "Remote, but the posting may restrict candidate locations"
            return 100.0, "Remote role matches your remote preference"
        return 40.0, "Remote role, but you prefer on-site work"
    if pref == RemotePreference.REMOTE_ONLY:
        if remote_type == RemoteType.HYBRID and in_preferred_place:
            return 50.0, "Hybrid role in a preferred location (you prefer remote only)"
        return 10.0 if remote_type == RemoteType.ONSITE else 30.0, "Not remote, but you prefer remote-only roles"
    if not locs:
        return NEUTRAL, "No preferred locations set"
    if in_preferred_place:
        return 100.0, f"Located in a preferred location ({job_location})"
    country_hit = any(p.split(",")[-1].strip() and p.split(",")[-1].strip() in job_loc for p in physical_locs if "," in p) or (
        "bangladesh" in job_loc and any(c in " ".join(physical_locs) for c in ("bangladesh", "dhaka", "chattogram", "chittagong"))
    )
    if country_hit:
        return 75.0, "Same country as a preferred location"
    if not job_loc:
        return NEUTRAL, "Job location unknown"
    return 0.0, f"{job_location or 'Location'} is outside your preferred locations"


_LEVEL_FIT = {
    ExperienceLevel.INTERNSHIP: 100.0,
    ExperienceLevel.ENTRY: 100.0,
    ExperienceLevel.JUNIOR: 100.0,
    ExperienceLevel.MID: 45.0,
    ExperienceLevel.SENIOR: 10.0,
    ExperienceLevel.LEAD: 0.0,
    ExperienceLevel.UNKNOWN: 70.0,
}


def experience_score(level: ExperienceLevel, required_years: float | None, cand: CandidateSnapshot) -> tuple[float, list[str]]:
    gaps: list[str] = []
    level_score = _LEVEL_FIT.get(level, 70.0)
    if cand.experience_years >= 4 and level in (ExperienceLevel.MID, ExperienceLevel.SENIOR):
        level_score = 85.0
    if level_score < 60:
        gaps.append(f"Role is {level.value}-level; you are targeting entry-level/internship roles")
    years_score = 100.0
    if required_years is not None:
        gap = required_years - cand.experience_years
        if gap > 0:
            years_score = max(0.0, 100.0 - 30.0 * gap)
            gaps.append(f"Requires {required_years:g}+ years of experience; your profile shows {cand.experience_years:g}")
    wants_intern = any("intern" in e.lower() for e in cand.employment_types)
    if level == ExperienceLevel.INTERNSHIP and cand.employment_types and not wants_intern:
        gaps.append("This is an internship; internships are not in your preferred employment types")
        level_score = min(level_score, 60.0)
    return min(level_score, years_score), gaps


def compute_match(
    cand: CandidateSnapshot,
    *,
    title: str,
    location: str,
    remote_type: RemoteType,
    experience_level: ExperienceLevel,
    required_years: float | None,
    required_skills: list[str],
    preferred_skills: list[str],
    description: str = "",
    weights: dict[str, float] | None = None,
) -> MatchResult:
    w = normalize_weights(weights)
    s, matched, missing, matched_p, missing_p = skill_score(cand.skills, required_skills, preferred_skills)
    t = title_score(title, cand.preferred_titles)
    loc, loc_text = location_score(location, remote_type, cand)
    exp, gaps = experience_score(experience_level, required_years, cand)
    total_w = sum(w.values())
    overall = (w["skills"] * s + w["title"] * t + w["location"] * loc + w["experience"] * exp) / total_w
    overall = round(max(0.0, min(100.0, overall)), 1)
    parts = [
        f"Skills {s:.0f}/100 ({len(matched)} of {len(required_skills)} required"
        + (f", {len(matched_p)} of {len(preferred_skills)} preferred" if preferred_skills else "")
        + ")"
        if required_skills or preferred_skills
        else "Skills: no skills could be extracted from the posting (neutral 50)",
        f"title relevance {t:.0f}/100",
        f"location {loc:.0f}/100 ({loc_text})",
        f"experience {exp:.0f}/100",
    ]
    explanation = f"Overall {overall:.1f}/100. " + "; ".join(parts) + "."
    if missing:
        explanation += f" Missing required skills: {', '.join(missing[:8])}."
    if not cand.skills:
        explanation += " Add skills to your profile for an accurate skill score."
    return MatchResult(
        overall=overall,
        skill=round(s, 1),
        title=round(t, 1),
        location=round(loc, 1),
        experience=round(exp, 1),
        weights=w,
        matched_skills=matched,
        missing_skills=missing,
        matched_preferred=matched_p,
        missing_preferred=missing_p,
        required_qualifications=extract_qualifications(description),
        experience_gaps=gaps,
        location_compatibility=loc_text,
        explanation=explanation,
    )


MATCH_BATCH_SIZE = 200


def _get_or_create_match(db: Session, job_id: uuid.UUID, profile_id: uuid.UUID) -> JobMatch:
    """Return this user's match row for a job, creating it if needed.

    Two runs can score the same user at once (the Match button and "Run pipeline", or the
    scheduled sync). Both may see no row and try to insert it; the loser gets a unique
    violation on (job_id, profile_id). The insert runs in a savepoint so that case falls back
    to the row the other run just committed instead of failing the whole run.
    """
    stmt = select(JobMatch).where(JobMatch.job_id == job_id, JobMatch.profile_id == profile_id)
    m = db.scalars(stmt).first()
    if m is not None:
        return m
    m = JobMatch(
        job_id=job_id,
        profile_id=profile_id,
        overall_score=0.0,
        skill_score=0.0,
        title_score=0.0,
        location_score=0.0,
        experience_score=0.0,
    )
    try:
        with db.begin_nested():
            db.add(m)
    except IntegrityError:
        existing = db.scalars(stmt).first()
        if existing is None:
            raise
        return existing
    return m


def match_job(
    db: Session,
    job: Job,
    profile: CandidateProfile | None = None,
    cand: CandidateSnapshot | None = None,
    weights: dict[str, float] | None = None,
    *,
    existing: dict[uuid.UUID, JobMatch] | None = None,
    flush: bool = True,
) -> JobMatch:
    """Score one job for one user and store the result.

    ``existing`` (job id -> match row, prefetched by :func:`match_jobs`) avoids one
    SELECT per job; ``flush=False`` lets a batch write all its rows in one flush.
    """
    profile = profile or get_profile(db)
    cand = cand or snapshot_from_profile(profile)
    weights = weights or normalize_weights(get_setting(db, "match_weights", profile.id))
    required = [js.skill.name for js in job.skills if js.is_required]
    preferred = [js.skill.name for js in job.skills if not js.is_required]
    r = compute_match(
        cand,
        title=job.title,
        location=job.location,
        remote_type=job.remote_type,
        experience_level=job.experience_level,
        required_years=job.required_years,
        required_skills=required,
        preferred_skills=preferred,
        description=job.description,
        weights=weights,
    )
    m = existing.get(job.id) if existing is not None else None
    if m is None:
        m = _get_or_create_match(db, job.id, profile.id)
    m.overall_score, m.skill_score, m.title_score = r.overall, r.skill, r.title
    m.location_score, m.experience_score = r.location, r.experience
    m.weights, m.details = r.weights, r.details()
    if flush:
        db.flush()
    return m


def match_jobs(db: Session, job_ids: list[uuid.UUID] | None = None, *, notify_new: bool = True, profile_id: uuid.UUID | None = None) -> int:
    """(Re)compute one user's matches for the given jobs (or all active, non-duplicate jobs). Returns count."""
    from app.services.notification_service import notify

    profile = get_profile(db, profile_id)
    cand = snapshot_from_profile(profile)
    weights = normalize_weights(get_setting(db, "match_weights", profile.id))
    threshold = float(get_setting(db, "match_threshold", profile.id) or 60)
    ids_stmt = select(Job.id).where(Job.is_active.is_(True), Job.duplicate_of_id.is_(None))
    if job_ids is not None:
        ids_stmt = ids_stmt.where(Job.id.in_(job_ids))
    # A fixed order means two overlapping runs for one user insert match rows in the same
    # order, so on PostgreSQL one simply waits for the other instead of deadlocking.
    all_ids = list(db.scalars(ids_stmt.order_by(Job.id)).all())
    count = 0
    profile_ready = bool(cand.skills or cand.preferred_titles)
    # Score in batches and drop each batch from the session afterwards: loading the whole
    # catalog (thousands of jobs with descriptions) at once ran a 512 MB server out of memory.
    for start in range(0, len(all_ids), MATCH_BATCH_SIZE):
        chunk = all_ids[start : start + MATCH_BATCH_SIZE]
        jobs = db.scalars(select(Job).where(Job.id.in_(chunk)).options(defer(Job.raw)).order_by(Job.id)).all()
        # One query for the batch's existing match rows instead of one per job: on a
        # remote database (Neon) the per-job round trips made a full re-score of a few
        # thousand jobs take minutes, so "apply resume to profile" seemed to hang.
        existing = {
            m.job_id: m for m in db.scalars(select(JobMatch).where(JobMatch.profile_id == profile.id, JobMatch.job_id.in_(chunk))).all()
        }
        for job in jobs:
            m = match_job(db, job, profile, cand, weights, existing=existing, flush=False)
            count += 1
            if notify_new and profile_ready and not m.notified and m.overall_score >= threshold:
                notify(
                    db,
                    NotificationKind.NEW_MATCH,
                    f"New match: {job.title} at {job.company} ({m.overall_score:.0f})",
                    m.details.get("explanation", ""),
                    link=f"/jobs/{job.id}",
                    dedupe_key=f"match:{job.id}",
                    profile_id=profile.id,
                )
                m.notified = True
        db.commit()
        for job in jobs:
            if job in db:
                db.expunge(job)  # cascades to its JobSkill rows
        for obj in [o for o in db.identity_map.values() if isinstance(o, JobMatch)]:
            db.expunge(obj)
    db.commit()
    return count


def match_jobs_all_profiles(db: Session, job_ids: list[uuid.UUID] | None = None) -> int:
    """After a catalog sync: score the new/changed jobs for every user with a usable profile."""
    from app.models import User

    rows = (
        db.execute(
            select(CandidateProfile.id)
            .outerjoin(User, User.id == CandidateProfile.user_id)
            .where((User.id.is_(None)) | (User.is_active.is_(True)))
        )
        .scalars()
        .all()
    )
    total = 0
    for pid in rows:
        profile = db.get(CandidateProfile, pid)
        if profile is None or not (profile.skills or profile.preferred_job_titles):
            continue
        total += match_jobs(db, job_ids, profile_id=pid)
    return total
