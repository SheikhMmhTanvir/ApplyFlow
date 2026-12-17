"""Resume upload, storage, parsing, correction and profile import."""

from __future__ import annotations

import hashlib
import os
import tempfile
import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from fastapi import UploadFile
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, PayloadTooLargeError, ValidationAppError
from app.core.logging import get_logger
from app.models import Resume
from app.models.enums import ParseStatus
from app.services.profile_service import add_profile_skills, get_profile
from app.services.resume_parser import (
    MIN_TEXT_CHARS,
    ResumeExtractionError,
    docx_is_valid,
    extract_text,
    parse_resume_text,
    sniff_file_type,
)
from app.services.storage import get_storage, resume_key

logger = get_logger(__name__)
CHUNK = 1024 * 256
CONTENT_TYPES = {"pdf": "application/pdf", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}


def safe_display_name(filename: str) -> str:
    """Keep only a harmless basename for display. Stored files use random UUID names."""
    name = os.path.basename((filename or "").replace("\\", "/"))
    name = "".join(ch for ch in name if ch.isalnum() or ch in " ._-()")[:200].strip()
    return name or "resume"


def resume_storage_key(resume: Resume) -> str:
    return resume_key(resume.stored_filename)


def read_resume_bytes(resume: Resume) -> bytes:
    return get_storage().get(resume_storage_key(resume))


@contextmanager
def resume_path(resume: Resume) -> Iterator[Path]:
    """A local file path for the stored CV (a temporary copy when files live in S3/R2)."""
    with get_storage().local_path(resume_storage_key(resume)) as path:
        yield path


async def store_upload(db: Session, upload: UploadFile, label: str = "") -> Resume:
    settings = get_settings()
    original = safe_display_name(upload.filename or "")
    head = await upload.read(8)
    file_type = sniff_file_type(head, original)
    if file_type is None:
        raise ValidationAppError("Only PDF (.pdf) and Word (.docx) files are accepted, and the content must match the extension.")
    stored_filename = f"{uuid.uuid4().hex}.{file_type}"
    buf = bytearray(head)
    while chunk := await upload.read(CHUNK):
        buf.extend(chunk)
        if len(buf) > settings.max_resume_bytes:
            raise PayloadTooLargeError(f"File exceeds the {settings.MAX_RESUME_SIZE_MB} MB limit")
    data = bytes(buf)
    size = len(data)
    if file_type == "docx":
        fd, tmp = tempfile.mkstemp(suffix=".docx")
        try:
            with os.fdopen(fd, "wb") as fh:
                fh.write(data)
            if not docx_is_valid(Path(tmp)):
                raise ValidationAppError("The DOCX file is not a valid Word document.")
        finally:
            Path(tmp).unlink(missing_ok=True)
    digest = hashlib.sha256(data)

    profile = get_profile(db)
    sha = digest.hexdigest()
    duplicate = db.scalars(select(Resume).where(Resume.profile_id == profile.id, Resume.sha256 == sha)).first()
    if duplicate:
        raise ConflictError("This exact file has already been uploaded.", details={"resume_id": str(duplicate.id)})

    has_any = db.scalars(select(Resume.id).where(Resume.profile_id == profile.id).limit(1)).first() is not None
    resume = Resume(
        profile_id=profile.id,
        label=(label or original)[:200],
        original_filename=original,
        stored_filename=stored_filename,
        file_type=file_type,
        size_bytes=size,
        sha256=sha,
        is_default=not has_any,
    )
    storage = get_storage()
    storage.put(resume_key(stored_filename), data, CONTENT_TYPES[file_type])
    try:
        db.add(resume)
        db.flush()
        parse_resume(db, resume)
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(resume_key(stored_filename))
        raise
    db.refresh(resume)
    logger.info("Resume uploaded", extra={"resume_id": str(resume.id), "size": size, "type": file_type})
    return resume


def parse_resume(db: Session, resume: Resume) -> Resume:
    """(Re)extract text and parse sections. Never overwrites user corrections unless re-parse is explicit."""
    try:
        with resume_path(resume) as path:
            extraction = extract_text(path, resume.file_type)
    except (ResumeExtractionError, NotFoundError) as exc:
        resume.parse_status = ParseStatus.FAILED
        resume.parse_error = str(exc)
        resume.extracted_text = ""
        resume.parsed_data = {}
    else:
        resume.extracted_text = extraction.text
        if len(extraction.text) < MIN_TEXT_CHARS:
            resume.parse_status = ParseStatus.NO_TEXT
            resume.parse_error = " ".join(extraction.warnings) or (
                "No extractable text was found. Text extraction is unavailable for this file (OCR is not implemented)."
            )
            resume.parsed_data = {}
        else:
            resume.parsed_data = parse_resume_text(extraction.text)
            resume.parse_status = ParseStatus.PARSED
            resume.parse_error = " ".join(extraction.warnings)
            resume.corrected_by_user = False
    resume.parsed_at = datetime.now(UTC)
    db.flush()
    return resume


def get_resume(db: Session, resume_id: uuid.UUID) -> Resume:
    resume = db.get(Resume, resume_id)
    if resume is None:
        raise NotFoundError("Resume not found")
    return resume


def list_resumes(db: Session) -> list[Resume]:
    profile = get_profile(db)
    return list(db.scalars(select(Resume).where(Resume.profile_id == profile.id).order_by(Resume.created_at.desc())).all())


def get_default_resume(db: Session) -> Resume | None:
    profile = get_profile(db)
    stmt = select(Resume).where(Resume.profile_id == profile.id)
    return db.scalars(stmt.where(Resume.is_default.is_(True))).first() or db.scalars(stmt.order_by(Resume.created_at.desc())).first()


def update_resume(db: Session, resume: Resume, *, label: str | None, parsed_data: dict[str, Any] | None, is_default: bool | None) -> Resume:
    if label is not None:
        resume.label = label[:200]
    if parsed_data is not None:
        resume.parsed_data = parsed_data
        resume.corrected_by_user = True
    if is_default:
        for other in list_resumes(db):
            other.is_default = other.id == resume.id
    db.commit()
    db.refresh(resume)
    return resume


def delete_resume(db: Session, resume: Resume) -> None:
    key = resume_storage_key(resume)
    was_default = resume.is_default
    db.delete(resume)
    db.flush()
    if was_default:
        nxt = get_default_resume(db)
        if nxt:
            nxt.is_default = True
    db.commit()
    get_storage().delete(key)


def apply_resume_to_profile(db: Session, resume: Resume, *, overwrite: bool = False) -> dict[str, Any]:
    """Copy parsed (and user-reviewed) resume data into the profile.

    By default only empty profile fields are filled and skills are merged; nothing the
    user already entered is overwritten unless ``overwrite`` is true.
    """
    if resume.parse_status != ParseStatus.PARSED or not resume.parsed_data:
        raise ValidationAppError("This resume has no parsed data to import.")
    data = resume.parsed_data
    profile = get_profile(db)
    changed: list[str] = []
    contact = data.get("contact", {}) or {}
    scalar_map = {
        "full_name": contact.get("name", ""),
        "email": contact.get("email", ""),
        "phone": contact.get("phone", ""),
        "linkedin_url": contact.get("linkedin_url", ""),
        "github_url": contact.get("github_url", ""),
        "summary": data.get("summary", ""),
        "cgpa": data.get("cgpa", ""),
    }
    edu = data.get("education") or []
    if edu:
        scalar_map["university"] = edu[0].get("institution", "")
        scalar_map["degree"] = edu[0].get("degree", "")
    for key, value in scalar_map.items():
        if value and (overwrite or not getattr(profile, key)):
            setattr(profile, key, value)
            changed.append(key)
    if edu and (overwrite or not profile.graduation_year) and edu[0].get("end_year"):
        profile.graduation_year = edu[0]["end_year"]
        changed.append("graduation_year")
    for key in ("education", "experience", "projects", "certifications"):
        value = data.get(key) or []
        if value and (overwrite or not getattr(profile, key)):
            setattr(profile, key, value)
            changed.append(key)
    skills = list(dict.fromkeys(data.get("skills") or []))
    added = add_profile_skills(db, profile, skills, source="resume")
    db.commit()
    return {"updated_fields": changed, "added_skills": added}
