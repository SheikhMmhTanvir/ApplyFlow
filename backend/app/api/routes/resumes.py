from __future__ import annotations

import uuid

from fastapi import APIRouter, File, Form, UploadFile, status
from fastapi.responses import FileResponse

from app.api.dependencies import DbSession
from app.schemas.application import ApplyToProfileRequest, ResumeDetail, ResumeOut, ResumeUpdate
from app.services import resume_service as svc

router = APIRouter(prefix="/resumes", tags=["resumes"])


@router.post("/upload", response_model=ResumeDetail, status_code=status.HTTP_201_CREATED)
async def upload_resume(db: DbSession, file: UploadFile = File(...), label: str = Form("", max_length=200)) -> ResumeDetail:
    resume = await svc.store_upload(db, file, label)
    return ResumeDetail.model_validate(resume)


@router.get("", response_model=list[ResumeOut])
def list_resumes(db: DbSession) -> list[ResumeOut]:
    return [ResumeOut.model_validate(r) for r in svc.list_resumes(db)]


@router.get("/{resume_id}", response_model=ResumeDetail)
def get_resume(resume_id: uuid.UUID, db: DbSession) -> ResumeDetail:
    return ResumeDetail.model_validate(svc.get_resume(db, resume_id))


@router.get("/{resume_id}/file")
def download_original(resume_id: uuid.UUID, db: DbSession) -> FileResponse:
    resume = svc.get_resume(db, resume_id)
    media = "application/pdf" if resume.file_type == "pdf" else ("application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    return FileResponse(svc.resume_path(resume), media_type=media, filename=resume.original_filename)


@router.post("/{resume_id}/parse", response_model=ResumeDetail)
def reparse_resume(resume_id: uuid.UUID, db: DbSession) -> ResumeDetail:
    resume = svc.parse_resume(db, svc.get_resume(db, resume_id))
    db.commit()
    db.refresh(resume)
    return ResumeDetail.model_validate(resume)


@router.patch("/{resume_id}", response_model=ResumeDetail)
def update_resume(resume_id: uuid.UUID, payload: ResumeUpdate, db: DbSession) -> ResumeDetail:
    resume = svc.update_resume(
        db, svc.get_resume(db, resume_id), label=payload.label, parsed_data=payload.parsed_data, is_default=payload.is_default
    )
    return ResumeDetail.model_validate(resume)


@router.post("/{resume_id}/apply-to-profile")
def apply_to_profile(resume_id: uuid.UUID, payload: ApplyToProfileRequest, db: DbSession) -> dict[str, list[str]]:
    return svc.apply_resume_to_profile(db, svc.get_resume(db, resume_id), overwrite=payload.overwrite)


@router.delete("/{resume_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_resume(resume_id: uuid.UUID, db: DbSession) -> None:
    svc.delete_resume(db, svc.get_resume(db, resume_id))
