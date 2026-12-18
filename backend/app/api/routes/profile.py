from __future__ import annotations

from fastapi import APIRouter, BackgroundTasks

from app.api.dependencies import DbSession
from app.schemas.profile import ProfileOut, ProfileUpdate
from app.services.profile_service import get_profile, to_profile_out, update_profile

router = APIRouter(prefix="/profile", tags=["profile"])


@router.get("", response_model=ProfileOut)
def read_profile(db: DbSession) -> ProfileOut:
    profile = get_profile(db)
    db.commit()
    return to_profile_out(profile)


@router.put("", response_model=ProfileOut)
def put_profile(payload: ProfileUpdate, db: DbSession, background: BackgroundTasks) -> ProfileOut:
    profile = update_profile(db, payload)
    rescore_if_ready(db, profile, background)
    return to_profile_out(profile)


def rescore_if_ready(db: DbSession, profile, background: BackgroundTasks) -> bool:  # type: ignore[no-untyped-def]
    """Re-score the catalog after a profile change, so match scores never sit at "n/a".

    The profile is committed first and the re-score runs after the response is sent:
    scoring thousands of jobs inside the request made the page spin until it timed out.
    Skipped until the profile has skills or preferred titles (scores would be meaningless).
    Returns whether a re-score was scheduled.
    """
    from app.services.rescore import mark_pending, profile_is_ready, rescore_profile

    db.commit()
    if not profile_is_ready(profile):
        return False
    mark_pending(profile.id)
    background.add_task(rescore_profile, profile.id)
    return True
