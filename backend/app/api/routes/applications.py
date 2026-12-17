from __future__ import annotations

import uuid
from typing import Any, Literal

from fastapi import APIRouter, Query, Response, status

from app.api.dependencies import AI, DbSession, Pagination
from app.models.enums import ApplicationStatus
from app.schemas.application import (
    AnswersRequest,
    ApplicationCreate,
    ApplicationDetail,
    ApplicationOut,
    ApplicationUpdate,
    CoverLetterRequest,
    DocumentOut,
    DocumentUpdate,
    EventOut,
    PrepareRequest,
    SubmitRequest,
)
from app.schemas.common import Page, make_page
from app.services import application_service as svc
from app.services.automation_service import autofill_application
from app.services.job_service import application_to_out

router = APIRouter(tags=["applications"])


def _detail(app: Any) -> ApplicationDetail:
    base = application_to_out(app).model_dump()
    return ApplicationDetail(
        **base,
        events=[EventOut.model_validate(e) for e in app.events],
        documents=[DocumentOut.model_validate(d) for d in sorted(app.documents, key=lambda d: (d.doc_type.value, -d.version))],
    )


@router.post("/applications", response_model=ApplicationDetail, status_code=status.HTTP_201_CREATED)
def create_application(payload: ApplicationCreate, db: DbSession) -> ApplicationDetail:
    return _detail(svc.create_application(db, payload.job_id, status=payload.status, notes=payload.notes))


@router.get("/applications", response_model=Page[ApplicationOut])
def list_applications(
    db: DbSession,
    page: Pagination,
    status_: list[ApplicationStatus] | None = Query(None, alias="status"),
    q: str | None = Query(None, max_length=200),
) -> dict[str, Any]:
    rows, total = svc.list_applications(db, status=status_, q=q, offset=page.offset, limit=page.page_size)
    return make_page([application_to_out(a) for a in rows], total, page)


@router.get("/applications/{app_id}", response_model=ApplicationDetail)
def get_application(app_id: uuid.UUID, db: DbSession) -> ApplicationDetail:
    return _detail(svc.get_application(db, app_id))


@router.patch("/applications/{app_id}", response_model=ApplicationDetail)
def update_application(app_id: uuid.UUID, payload: ApplicationUpdate, db: DbSession) -> ApplicationDetail:
    app = svc.get_application(db, app_id)
    return _detail(svc.update_application(db, app, payload.model_dump(exclude_unset=True)))


@router.delete("/applications/{app_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_application(app_id: uuid.UUID, db: DbSession) -> None:
    svc.delete_application(db, svc.get_application(db, app_id))


@router.post("/applications/{app_id}/tailor-resume", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def tailor_resume(app_id: uuid.UUID, db: DbSession, ai: AI) -> DocumentOut:
    return DocumentOut.model_validate(await svc.generate_tailored_resume(db, svc.get_application(db, app_id), ai))


@router.post("/applications/{app_id}/cover-letter", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def cover_letter(app_id: uuid.UUID, db: DbSession, ai: AI, payload: CoverLetterRequest | None = None) -> DocumentOut:
    tone = payload.tone if payload else "professional"
    return DocumentOut.model_validate(await svc.generate_cover_letter(db, svc.get_application(db, app_id), ai, tone))


@router.post("/applications/{app_id}/prepare-answers", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
async def prepare_answers(app_id: uuid.UUID, db: DbSession, ai: AI, payload: AnswersRequest | None = None) -> DocumentOut:
    questions = payload.questions if payload else None
    return DocumentOut.model_validate(await svc.generate_answers(db, svc.get_application(db, app_id), ai, questions))


@router.post("/applications/{app_id}/prepare")
async def prepare(app_id: uuid.UUID, db: DbSession, ai: AI, payload: PrepareRequest | None = None) -> dict[str, Any]:
    return await svc.prepare_application(db, svc.get_application(db, app_id), ai, payload.tone if payload else "professional")


@router.post("/applications/{app_id}/autofill")
async def autofill(app_id: uuid.UUID, db: DbSession) -> dict[str, Any]:
    return await autofill_application(db, svc.get_application(db, app_id), submit=False)


@router.post("/applications/{app_id}/submit")
async def submit(app_id: uuid.UUID, payload: SubmitRequest, db: DbSession) -> dict[str, Any]:
    app = svc.get_application(db, app_id)
    if payload.mode == "manual_confirmation":
        app = svc.submit_manual_confirmation(db, app, confirm=payload.confirm, reference=payload.reference)
        return {"status": "applied", "method": "manual", "application": application_to_out(app).model_dump(mode="json")}
    if payload.mode == "api":
        svc.ensure_not_submitted(app)
        svc.assert_api_submission_supported(app)
    result = await autofill_application(db, app, submit=True, confirm=payload.confirm)
    db.refresh(app)
    result["application"] = application_to_out(app).model_dump(mode="json")
    return result


@router.get("/documents/{doc_id}", response_model=DocumentOut)
def get_document(doc_id: uuid.UUID, db: DbSession) -> DocumentOut:
    return DocumentOut.model_validate(svc.get_document(db, doc_id))


@router.patch("/documents/{doc_id}", response_model=DocumentOut)
def update_document(doc_id: uuid.UUID, payload: DocumentUpdate, db: DbSession) -> DocumentOut:
    doc = svc.update_document(db, svc.get_document(db, doc_id), content=payload.content, approve=payload.approve)
    return DocumentOut.model_validate(doc)


@router.get("/documents/{doc_id}/download")
def download_document(doc_id: uuid.UUID, db: DbSession, format: Literal["pdf", "docx", "txt"] = "pdf") -> Response:
    body, media, filename = svc.render_document(svc.get_document(db, doc_id), format)
    return Response(content=body, media_type=media, headers={"Content-Disposition": f'attachment; filename="{filename}"'})
