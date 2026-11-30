"""Persistence helpers for the canonical skill vocabulary."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Skill
from app.services.skill_taxonomy import canonicalize, normalize_skill_name, skill_category


def get_or_create_skills(db: Session, names: Iterable[str]) -> list[Skill]:
    """Return Skill rows for *names* (canonicalized, de-duplicated, order preserved)."""
    canonical: dict[str, str] = {}
    for name in names:
        if not name or not name.strip():
            continue
        c = canonicalize(name)[:100]
        canonical.setdefault(normalize_skill_name(c), c)
    if not canonical:
        return []
    existing = {s.normalized_name: s for s in db.scalars(select(Skill).where(Skill.normalized_name.in_(list(canonical)))).all()}
    result: list[Skill] = []
    for norm, display in canonical.items():
        skill = existing.get(norm)
        if skill is None:
            skill = Skill(name=display, normalized_name=norm, category=skill_category(display))
            db.add(skill)
            existing[norm] = skill
        result.append(skill)
    db.flush()
    return result
