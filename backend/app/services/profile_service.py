"""Candidate profile service.

The profile starts empty. ApplyFlow never fills it with invented data; values come
only from the user or from a resume the user explicitly applies to the profile.
"""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, PermissionDeniedError
from app.core.tenancy import NOBODY, tenant_of
from app.models import CandidateProfile, CandidateSkill
from app.schemas.profile import ProfileOut, ProfileUpdate
from app.services.skill_service import get_or_create_skills


def current_profile_id(db: Session) -> uuid.UUID:
    tenant = tenant_of(db)
    if not isinstance(tenant, uuid.UUID) or tenant == NOBODY:
        raise PermissionDeniedError("Sign in to use this feature")
    return tenant


def get_profile(db: Session, profile_id: uuid.UUID | None = None) -> CandidateProfile:
    """Return the signed-in user's profile (or *profile_id* in background tasks)."""
    pid = profile_id or current_profile_id(db)
    profile = db.get(CandidateProfile, pid)
    if profile is None:
        raise NotFoundError("Profile not found")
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


def _filled(value: str | None) -> bool:
    return bool((value or "").strip())


def _has_entry(items: list[dict[str, Any]] | None, *keys: str) -> bool:
    """True when at least one list entry has a non-blank value in any of *keys*."""
    return any(str(item.get(k) or "").strip() for item in items or [] for k in keys)


def completeness(profile: CandidateProfile) -> int:
    """How much of the profile the user has filled in, 0-100.

    The sign-up email is not counted: it is copied in automatically, so a brand-new
    account starts at 0%. Each check is something matching or the AI documents use.
    """
    checks = (
        _filled(profile.full_name),
        _filled(profile.phone),
        _filled(profile.location),
        _filled(profile.summary),
        bool(_filled(profile.university) or _filled(profile.degree)) or _has_entry(profile.education, "institution", "degree"),
        bool(profile.skills),
        bool(profile.preferred_job_titles),
        bool(profile.preferred_locations),
        _has_entry(profile.experience, "title", "company"),
        _has_entry(profile.projects, "name"),
        bool(_filled(profile.linkedin_url) or _filled(profile.github_url) or _filled(profile.portfolio_url)),
    )
    return round(100 * sum(checks) / len(checks))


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
