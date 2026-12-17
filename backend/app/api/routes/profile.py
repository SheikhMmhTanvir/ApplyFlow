from __future__ import annotations

from fastapi import APIRouter

from app.api.dependencies import DbSession
from app.schemas.profile import ProfileOut, ProfileUpdate
from app.services.job_matching import match_jobs
from app.services.profile_service import get_profile, to_profile_out, update_profile

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=ProfileOut)
def read_profile(db: DbSession) -> ProfileOut:
    profile = get_profile(db)
    db.commit()
    return to_profile_out(profile)


@router.put("", response_model=ProfileOut)
def put_profile(payload: ProfileUpdate, db: DbSession) -> ProfileOut:
    profile = update_profile(db, payload)
    rescore_if_ready(db, profile)
    return to_profile_out(profile)


def rescore_if_ready(db: DbSession, profile) -> None:  # type: ignore[no-untyped-def]
    """Re-score the catalog after a profile change, so match scores never sit at "n/a".

    Skipped until the profile has skills or preferred titles (scores would be meaningless).
    """
    if profile.skills or profile.preferred_job_titles:
        match_jobs(db, profile_id=profile.id, notify_new=False)
        db.commit()
