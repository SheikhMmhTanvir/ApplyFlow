"""Application lifecycle: records, status history, documents, submission safety."""

from __future__ import annotations

import re
import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError, PermissionDeniedError, ValidationAppError
from app.core.logging import get_logger
from app.models import Application, ApplicationDocument, ApplicationEvent, AutomationRun, Job
from app.models.enums import (
    PRE_SUBMISSION_STATUSES,
    ApplicationStatus,
    AutomationKind,
    AutomationStatus,
    DocumentStatus,
    DocumentType,
    EventType,
)
from app.services import document_generator as gen
from app.services.ai_service import AIService
from app.services.profile_service import candidate_facts, get_profile
from app.services.resume_service import get_default_resume

logger = get_logger(__name__)


# ------------------------------------------------------------------------------- basics
def add_event(
    db: Session,
    app: Application,
    event_type: EventType,
    message: str = "",
    *,
    from_status: str = "",
    to_status: str = "",
    data: dict[str, Any] | None = None,
) -> ApplicationEvent:
    ev = ApplicationEvent(
        profile_id=app.profile_id,
        application_id=app.id,
        event_type=event_type,
        message=message[:4000],
        from_status=from_status,
        to_status=to_status,
        data=data or {},
    )
    db.add(ev)
    db.flush()
    return ev


def get_application(db: Session, app_id: uuid.UUID) -> Application:
    app = db.get(Application, app_id)
    if app is None:
        raise NotFoundError("Application not found")
    return app


def find_by_job(db: Session, job_id: uuid.UUID) -> Application | None:
    return db.scalars(select(Application).where(Application.job_id == job_id)).first()


def create_application(
    db: Session, job_id: uuid.UUID, *, status: ApplicationStatus = ApplicationStatus.SAVED, notes: str = "", source: str = "manual"
) -> Application:
    job = db.get(Job, job_id)
    if job is None:
        raise NotFoundError("Job not found")
    target_id = job.duplicate_of_id or job.id  # a cross-source duplicate maps to the original posting
    existing = find_by_job(db, target_id)
    if existing:
        raise ConflictError("An application for this job already exists", details={"application_id": str(existing.id)})
    if status not in PRE_SUBMISSION_STATUSES:
        raise ValidationAppError("New applications must start in a pre-submission status")
    profile = get_profile(db)
    target = db.get(Job, target_id)
    assert target is not None
    resume = get_default_resume(db)
    app = Application(
        job_id=target.id,
        profile_id=profile.id,
        status=status,
        notes=notes,
        match_score=target.match.overall_score if target.match else None,
        deadline=target.deadline,
        resume_id=resume.id if resume else None,
    )
    db.add(app)
    try:
        db.flush()
    except IntegrityError as exc:
        db.rollback()
        raise ConflictError("An application for this job already exists") from exc
    add_event(db, app, EventType.CREATED, f"Application created ({source})", to_status=status.value)
    from app.services.notification_service import sync_application_reminders

    sync_application_reminders(db, app)
    db.commit()
    db.refresh(app)
    return app


def delete_application(db: Session, app: Application) -> None:
    """Remove a saved (not yet submitted) application, i.e. unsave the job.

    Its events, documents and reminders go with it; automation run history is
    kept with the link cleared. A submitted application is kept so ApplyFlow can
    keep refusing to apply to the same job twice: mark it "withdrawn" instead.
    """
    if app.applied_at is not None or app.status not in PRE_SUBMISSION_STATUSES:
        raise ConflictError(
            "This application has already been submitted, so it is kept to stop duplicate applications. "
            "Set its status to Withdrawn instead."
        )
    db.delete(app)
    db.commit()


def list_applications(
    db: Session, *, status: list[ApplicationStatus] | None = None, q: str | None = None, offset: int = 0, limit: int = 50
) -> tuple[list[Application], int]:
    stmt = select(Application).join(Job, Application.job_id == Job.id)
    if status:
        stmt = stmt.where(Application.status.in_(status))
    if q:
        like = f"%{q.strip()}%"
        stmt = stmt.where(or_(Job.title.ilike(like), Job.company.ilike(like), Application.notes.ilike(like)))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(Application.board_position, Application.updated_at.desc()).offset(offset).limit(limit)).unique().all()
    return list(rows), total


def change_status(
    db: Session,
    app: Application,
    new: ApplicationStatus,
    *,
    reason: str = "",
    method: str = "manual",
    confirmed: bool = True,
    reference: str = "",
) -> None:
    old = app.status
    if new == old:
        return
    if app.applied_at is not None and new in PRE_SUBMISSION_STATUSES:
        raise ValidationAppError(f"Cannot move an application from '{old.value}' back to '{new.value}': it has already been submitted.")
    if new == ApplicationStatus.APPLIED or (
        new not in PRE_SUBMISSION_STATUSES and app.applied_at is None and new != ApplicationStatus.WITHDRAWN
    ):
        app.applied_at = app.applied_at or datetime.now(UTC)
        app.submission_method = app.submission_method or method
        app.submission_confirmed = app.submission_confirmed or confirmed
        if reference:
            app.submission_reference = reference[:500]
    app.status = new
    add_event(db, app, EventType.STATUS_CHANGED, reason or f"Status changed to {new.value}", from_status=old.value, to_status=new.value)


def update_application(db: Session, app: Application, data: dict[str, Any]) -> Application:
    from app.services.notification_service import sync_application_reminders

    if "status" in data and data["status"] is not None:
        change_status(db, app, ApplicationStatus(data["status"]), reason=data.get("status_reason") or "")
    if data.get("note"):
        app.notes = (app.notes + ("\n\n" if app.notes else "") + f"[{datetime.now(UTC):%Y-%m-%d %H:%M} UTC] {data['note']}")[:20000]
        add_event(db, app, EventType.NOTE_ADDED, data["note"])
    if "notes" in data and data["notes"] is not None:
        app.notes = data["notes"][:20000]
        add_event(db, app, EventType.UPDATED, "Notes edited")
    changed = []
    for key in ("deadline", "next_follow_up_at", "applied_at", "resume_id", "board_position"):
        if key in data and getattr(app, key) != data[key]:
            setattr(app, key, data[key])
            changed.append(key)
    if "interview_dates" in data and data["interview_dates"] is not None:
        new_dates = [d.isoformat() if isinstance(d, datetime) else str(d) for d in data["interview_dates"]]
        added = [d for d in new_dates if d not in (app.interview_dates or [])]
        app.interview_dates = new_dates
        for d in added:
            add_event(db, app, EventType.INTERVIEW_SCHEDULED, f"Interview scheduled for {d}", data={"at": d})
    if changed:
        add_event(db, app, EventType.UPDATED, "Updated " + ", ".join(changed))
    sync_application_reminders(db, app)
    db.commit()
    db.refresh(app)
    return app


# ------------------------------------------------------------------------------ documents
def job_context(job: Job) -> dict[str, Any]:
    return {
        "title": job.title,
        "company": job.company,
        "required_skills": [js.skill.name for js in job.skills if js.is_required],
        "preferred_skills": [js.skill.name for js in job.skills if not js.is_required],
        "description": job.description,
        "location": job.location,
    }


def _next_version(db: Session, app: Application, doc_type: DocumentType) -> int:
    current = db.scalar(
        select(func.max(ApplicationDocument.version)).where(
            ApplicationDocument.application_id == app.id, ApplicationDocument.doc_type == doc_type
        )
    )
    return (current or 0) + 1


def _require_profile_facts(facts: dict[str, Any]) -> None:
    if not (facts.get("full_name") and (facts.get("skills") or facts.get("experience") or facts.get("projects"))):
        raise ValidationAppError(
            "Complete your profile first (name plus skills, experience or projects). "
            "ApplyFlow only writes documents from your verified information."
        )


def _store_doc(
    db: Session,
    app: Application,
    doc_type: DocumentType,
    content: dict[str, Any],
    *,
    title: str,
    tone: str = "",
    generated_by: str,
    warnings: list[str],
) -> ApplicationDocument:
    doc = ApplicationDocument(
        profile_id=app.profile_id,
        application_id=app.id,
        doc_type=doc_type,
        version=_next_version(db, app, doc_type),
        title=title[:300],
        tone=tone,
        content=content,
        generated_by=generated_by,
        warnings=warnings,
        source_resume_id=app.resume_id,
    )
    db.add(doc)
    db.flush()
    add_event(
        db,
        app,
        EventType.DOCUMENT_GENERATED,
        f"Generated {doc_type.value.replace('_', ' ')} v{doc.version}",
        data={"document_id": str(doc.id), "generated_by": generated_by},
    )
    if app.status in (ApplicationStatus.SAVED, ApplicationStatus.INTERESTED):
        change_status(db, app, ApplicationStatus.PREPARING, reason="Documents are being prepared")
    db.commit()
    db.refresh(doc)
    return doc


async def generate_tailored_resume(db: Session, app: Application, ai: AIService) -> ApplicationDocument:
    facts = candidate_facts(get_profile(db))
    _require_profile_facts(facts)
    job = job_context(app.job)
    content = gen.build_tailored_resume(facts, job)
    warnings: list[str] = []
    generated_by = "template"
    if content["summary"]:
        text, generated_by, warnings = await ai.polish(
            task="Rewrite this resume summary in 1-2 sentences for the target job.",
            draft=content["summary"],
            facts=facts,
            context=f"{job['title']} at {job['company']}. Required skills: {', '.join(job['required_skills'])}",
            max_tokens=200,
        )
        content["summary"] = text
    content["original_resume_id"] = str(app.resume_id) if app.resume_id else None
    return _store_doc(
        db,
        app,
        DocumentType.TAILORED_RESUME,
        content,
        title=f"Resume - {job['title']} - {job['company']}",
        generated_by=generated_by,
        warnings=warnings,
    )


async def generate_cover_letter(db: Session, app: Application, ai: AIService, tone: str) -> ApplicationDocument:
    if tone not in gen.TONES:
        raise ValidationAppError(f"tone must be one of {', '.join(gen.TONES)}")
    facts = candidate_facts(get_profile(db))
    _require_profile_facts(facts)
    job = job_context(app.job)
    draft = gen.build_cover_letter(facts, job, tone)
    text, generated_by, warnings = await ai.polish(
        task=f"Polish this {tone} cover letter. Keep the same facts and structure.",
        draft=draft,
        facts=facts,
        context=f"{job['title']} at {job['company']}\n{job['description'][:3000]}",
    )
    return _store_doc(
        db,
        app,
        DocumentType.COVER_LETTER,
        {"text": text},
        title=f"Cover letter - {job['company']}",
        tone=tone,
        generated_by=generated_by,
        warnings=warnings,
    )


async def generate_answers(db: Session, app: Application, ai: AIService, questions: list[str] | None) -> ApplicationDocument:
    facts = candidate_facts(get_profile(db))
    _require_profile_facts(facts)
    job = job_context(app.job)
    items = gen.build_answers(facts, job, questions or list(gen.DEFAULT_QUESTIONS))
    warnings: list[str] = []
    generated_by = "template"
    for item in items:
        if item["answer"]:
            text, by, w = await ai.polish(
                task=f"Polish this answer to the application question: {item['question']}",
                draft=item["answer"],
                facts=facts,
                context=f"{job['title']} at {job['company']}",
                max_tokens=300,
            )
            item["answer"] = text
            generated_by = by if by != "template" else generated_by
            warnings += w
    return _store_doc(
        db,
        app,
        DocumentType.ANSWERS,
        {"items": items},
        title=f"Application answers - {job['company']}",
        generated_by=generated_by,
        warnings=list(dict.fromkeys(warnings)),
    )


def get_document(db: Session, doc_id: uuid.UUID) -> ApplicationDocument:
    doc = db.get(ApplicationDocument, doc_id)
    if doc is None:
        raise NotFoundError("Document not found")
    return doc


def update_document(db: Session, doc: ApplicationDocument, *, content: dict[str, Any] | None, approve: bool | None) -> ApplicationDocument:
    app = get_application(db, doc.application_id)
    if content is not None:
        if doc.doc_type == DocumentType.COVER_LETTER and not isinstance(content.get("text"), str):
            raise ValidationAppError("Cover letter content must contain 'text'")
        if doc.doc_type == DocumentType.ANSWERS and not isinstance(content.get("items"), list):
            raise ValidationAppError("Answers content must contain 'items'")
        doc.content = content
        doc.edited_by_user = True
        doc.status = DocumentStatus.DRAFT
    if approve is not None:
        doc.status = DocumentStatus.APPROVED if approve else DocumentStatus.DRAFT
        if approve:
            add_event(
                db,
                app,
                EventType.DOCUMENT_APPROVED,
                f"Approved {doc.doc_type.value.replace('_', ' ')} v{doc.version}",
                data={"document_id": str(doc.id)},
            )
            _maybe_ready(db, app)
    db.commit()
    db.refresh(doc)
    return doc


def _maybe_ready(db: Session, app: Application) -> None:
    approved = {d.doc_type for d in app.documents if d.status == DocumentStatus.APPROVED}
    if {DocumentType.TAILORED_RESUME, DocumentType.COVER_LETTER} <= approved and app.status in (
        ApplicationStatus.SAVED,
        ApplicationStatus.INTERESTED,
        ApplicationStatus.PREPARING,
    ):
        change_status(db, app, ApplicationStatus.READY_TO_APPLY, reason="Resume and cover letter approved")


def render_document(doc: ApplicationDocument, fmt: str) -> tuple[bytes, str, str]:
    text = gen.document_text(doc.doc_type.value, doc.content)
    kind = "resume" if doc.doc_type == DocumentType.TAILORED_RESUME else ""
    base = f"applyflow-{doc.doc_type.value}-v{doc.version}"
    if fmt == "txt":
        return text.encode("utf-8"), "text/plain; charset=utf-8", f"{base}.txt"
    if fmt == "docx":
        return gen.render_docx(text, kind), "application/vnd.openxmlformats-officedocument.wordprocessingml.document", f"{base}.docx"
    if fmt == "pdf":
        return gen.render_pdf(text, kind), "application/pdf", f"{base}.pdf"
    raise ValidationAppError("format must be pdf, docx or txt")


async def prepare_application(db: Session, app: Application, ai: AIService, tone: str = "professional") -> dict[str, Any]:
    resume = await generate_tailored_resume(db, app, ai)
    letter = await generate_cover_letter(db, app, ai, tone)
    answers = await generate_answers(db, app, ai, None)
    return {"tailored_resume_id": str(resume.id), "cover_letter_id": str(letter.id), "answers_id": str(answers.id)}


# ---------------------------------------------------------------------------- submission
def ensure_not_submitted(app: Application) -> None:
    if app.applied_at is not None or app.status not in PRE_SUBMISSION_STATUSES:
        raise ConflictError("This application has already been submitted. ApplyFlow never applies twice to the same job.")


def start_automation_run(
    db: Session, kind: AutomationKind, app: Application | None = None, trigger: str = "manual", profile_id: uuid.UUID | None = None
) -> AutomationRun:
    pid = app.profile_id if app else (profile_id or get_profile(db).id)
    run = AutomationRun(profile_id=pid, kind=kind, application_id=app.id if app else None, trigger=trigger)
    db.add(run)
    db.flush()
    return run


GENERIC_RUN_ERROR = "Something went wrong on our side. Please try again in a few minutes."
_TECHNICAL = re.compile(r"psycopg|sqlalchemy|\[SQL:|Traceback|^\w*(Error|Exception)\b\s*:", re.IGNORECASE)


def user_facing_error(message: str) -> str:
    """Hide internal errors (database, stack traces, exception class names) from users.

    The full text stays in the server logs; users see a plain sentence instead."""
    if not message:
        return message
    return GENERIC_RUN_ERROR if _TECHNICAL.search(message) else message


def finish_automation_run(
    db: Session,
    run: AutomationRun,
    status: AutomationStatus,
    *,
    log: list[dict[str, Any]] | None = None,
    result: dict[str, Any] | None = None,
    error: str = "",
    evidence: str = "",
) -> None:
    from app.models.enums import NotificationKind
    from app.services.notification_service import notify

    run.status = status
    run.finished_at = datetime.now(UTC)
    run.log = (run.log or []) + (log or [])
    run.result = result or {}
    run.error_message = error[:4000]
    run.evidence_path = evidence
    if status == AutomationStatus.FAILED:
        notify(
            db,
            NotificationKind.AUTOMATION_FAILED,
            f"Automation failed: {run.kind.value}",
            user_facing_error(error)[:500],
            link="/automation",
            dedupe_key=f"autofail:{run.id}",
            profile_id=run.profile_id,
        )
    db.commit()


def submit_manual_confirmation(db: Session, app: Application, *, confirm: bool, reference: str = "") -> Application:
    """The user states they submitted the application themselves (e.g. on the employer site)."""
    ensure_not_submitted(app)
    if not confirm:
        raise PermissionDeniedError("Explicit confirmation is required to record a submission.")
    run = start_automation_run(db, AutomationKind.SUBMIT, app)
    change_status(
        db, app, ApplicationStatus.APPLIED, reason="Submission confirmed by the user", method="manual", confirmed=True, reference=reference
    )
    add_event(
        db,
        app,
        EventType.SUBMISSION_CONFIRMED,
        "User confirmed they submitted the application",
        data={"method": "manual", "reference": reference},
    )
    finish_automation_run(db, run, AutomationStatus.SUCCESS, log=[{"msg": "User-confirmed manual submission"}], result={"method": "manual"})
    db.refresh(app)
    return app


def assert_api_submission_supported(app: Application) -> None:
    """No job source in ApplyFlow offers a candidate-side, officially authorized submission API.

    (Greenhouse/Lever application endpoints require the *employer's* API key.) Therefore API
    submission is always refused with a manual fallback rather than pretending it worked.
    """
    raise PermissionDeniedError(
        "This job source has no officially authorized submission API available to candidates. "
        "Apply on the employer's page and then confirm the submission in ApplyFlow.",
        details={"apply_url": app.job.apply_url, "fallback": "manual"},
    )


def assert_browser_submission_allowed(app: Application, confirm: bool) -> None:
    s = get_settings()
    ensure_not_submitted(app)
    if not confirm:
        raise PermissionDeniedError("Explicit confirmation is required before ApplyFlow submits anything.")
    if not s.ENABLE_BROWSER_AUTOMATION:
        raise PermissionDeniedError(
            "Browser automation is disabled (ENABLE_BROWSER_AUTOMATION=false).",
            details={"apply_url": app.job.apply_url, "fallback": "manual"},
        )
    if not s.ENABLE_AUTO_SUBMISSION:
        raise PermissionDeniedError(
            "Automatic submission is disabled (ENABLE_AUTO_SUBMISSION=false).",
            details={"apply_url": app.job.apply_url, "fallback": "manual"},
        )
