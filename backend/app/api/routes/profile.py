from __future__ import annotations

from fastapi import APIRouter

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
def put_profile(payload: ProfileUpdate, db: DbSession) -> ProfileOut:
    return to_profile_out(update_profile(db, payload))
