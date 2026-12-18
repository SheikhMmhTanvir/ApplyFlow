"""Persistence helpers for the canonical skill vocabulary."""

from __future__ import annotations

from collections.abc import Iterable

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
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
            skill = _insert_skill(db, display, norm)
            existing[norm] = skill
        result.append(skill)
    db.flush()
    return result


def _insert_skill(db: Session, display: str, norm: str) -> Skill:
    """Insert one new skill. Two job syncs can add the same new skill at the same moment;
    the loser of that race reuses the row the other one committed instead of failing."""
    skill = Skill(name=display, normalized_name=norm, category=skill_category(display))
    try:
        with db.begin_nested():
            db.add(skill)
    except IntegrityError:
        found = db.scalars(select(Skill).where(Skill.normalized_name == norm)).first()
        if found is None:
            raise
        return found
    return skill
