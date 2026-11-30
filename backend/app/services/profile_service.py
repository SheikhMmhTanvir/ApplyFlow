"""Candidate profile service.

The profile starts empty. ApplyFlow never fills it with invented data; values come
only from the user or from a resume the user explicitly applies to the profile.
"""

from __future__ import annotations

import re
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CandidateProfile, CandidateSkill
from app.schemas.profile import ProfileOut, ProfileUpdate
from app.services.skill_service import get_or_create_skills

_COMPLETENESS_FIELDS = (
    "full_name",
    "email",
    "phone",
    "location",
    "university",
    "degree",
    "graduation_year",
    "preferred_job_titles",
    "preferred_locations",
    "experience",
    "projects",
)


def get_profile(db: Session) -> CandidateProfile:
    """Return the single candidate profile, creating an empty one on first use."""
    profile = db.scalars(select(CandidateProfile).order_by(CandidateProfile.created_at).limit(1)).first()
    if profile is None:
        profile = CandidateProfile()
        db.add(profile)
        db.flush()
    return profile


def profile_skill_names(profile: CandidateProfile) -> list[str]:
    return [cs.skill.name for cs in profile.skills]


def set_profile_skills(db: Session, profile: CandidateProfile, names: list[str], source: str = "manual") -> None:
    skills = get_or_create_skills(db, names)
    wanted = {s.id for s in skills}
    for cs in list(profile.skills):
        if cs.skill_id not in wanted:
            profile.skills.remove(cs)
    existing = {cs.skill_id for cs in profile.skills}
    for skill in skills:
        if skill.id not in existing:
            profile.skills.append(CandidateSkill(skill=skill, skill_id=skill.id, source=source))
    db.flush()


def add_profile_skills(db: Session, profile: CandidateProfile, names: list[str], source: str) -> list[str]:
    current = profile_skill_names(profile)
    lowered = {c.lower() for c in current}
    added = [n for n in names if n.lower() not in lowered]
    if added:
        set_profile_skills(db, profile, current + added, source=source)
    return added


def update_profile(db: Session, data: ProfileUpdate) -> CandidateProfile:
    profile = get_profile(db)
    payload = data.model_dump(exclude_unset=True)
    skills = payload.pop("skills", None)
    for key, value in payload.items():
        if value is None and key not in {"graduation_year", "min_salary"}:
            continue
        setattr(profile, key, value)
    if skills is not None:
        set_profile_skills(db, profile, skills)
    db.flush()
    db.commit()
    db.refresh(profile)
    return profile


def completeness(profile: CandidateProfile) -> int:
    filled = sum(1 for f in _COMPLETENESS_FIELDS if getattr(profile, f))
    filled += 1 if profile.skills else 0
    return round(100 * filled / (len(_COMPLETENESS_FIELDS) + 1))


def to_profile_out(profile: CandidateProfile) -> ProfileOut:
    data: dict[str, Any] = {c.name: getattr(profile, c.name) for c in CandidateProfile.__table__.columns}
    data["skills"] = profile_skill_names(profile)
    data["completeness"] = completeness(profile)
    return ProfileOut.model_validate(data)


def _parse_ym(value: str) -> tuple[int, int] | None:
    m = re.match(r"^(\d{4})(?:-(\d{2}))?$", value or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2) or 1)


def candidate_experience_years(profile: CandidateProfile, now: datetime | None = None) -> float:
    """Total professional experience in years, computed only from dated experience entries."""
    now = now or datetime.now(UTC)
    months = 0
    for item in profile.experience or []:
        start = _parse_ym(item.get("start_date", ""))
        if not start:
            continue
        end = _parse_ym(item.get("end_date", "")) if not item.get("current") else None
        end = end or (now.year, now.month)
        months += max(0, (end[0] - start[0]) * 12 + (end[1] - start[1]))
    return round(months / 12, 1)


def candidate_facts(profile: CandidateProfile) -> dict[str, Any]:
    """The verified fact sheet passed to AI prompts and used to validate AI output."""
    return {
        "full_name": profile.full_name,
        "email": profile.email,
        "phone": profile.phone,
        "location": profile.location,
        "linkedin_url": profile.linkedin_url,
        "github_url": profile.github_url,
        "portfolio_url": profile.portfolio_url,
        "summary": profile.summary,
        "university": profile.university,
        "degree": profile.degree,
        "graduation_year": profile.graduation_year,
        "cgpa": profile.cgpa,
        "education": profile.education or [],
        "experience": profile.experience or [],
        "projects": profile.projects or [],
        "certifications": profile.certifications or [],
        "skills": profile_skill_names(profile),
        "experience_years": candidate_experience_years(profile),
        "availability": profile.availability,
        "min_salary": profile.min_salary,
        "salary_currency": profile.salary_currency,
    }
