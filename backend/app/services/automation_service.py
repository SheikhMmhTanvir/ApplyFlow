"""Automation orchestration (levels 1-4), autofill and approved browser submission."""

from __future__ import annotations

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session
from starlette.concurrency import run_in_threadpool

from app.automation.browser_assistant import run_autofill
from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, PermissionDeniedError
from app.core.logging import get_logger
from app.database.session import SessionLocal
from app.models import Application, ApplicationDocument, Job, JobMatch
from app.models.enums import (
    ApplicationStatus,
    AutomationKind,
    AutomationStatus,
    DocumentType,
    EventType,
)
from app.services import application_service as apps
from app.services.ai_service import AIService
from app.services.document_generator import document_text, render_pdf
from app.services.job_discovery import sync_sources
from app.services.job_matching import match_jobs
from app.services.profile_service import candidate_facts, get_profile
from app.services.resume_service import read_resume_bytes
from app.services.settings_service import get_setting

logger = get_logger(__name__)


def _latest_doc(app: Application, doc_type: DocumentType) -> ApplicationDocument | None:
    docs = [d for d in app.documents if d.doc_type == doc_type]
    return max(docs, key=lambda d: d.version) if docs else None


def _resume_file_for(db: Session, app: Application) -> Any:
    """Prefer an approved tailored resume (rendered to PDF); fall back to the original upload."""
    settings = get_settings()
    tailored = _latest_doc(app, DocumentType.TAILORED_RESUME)
    if tailored is not None and tailored.status.value == "approved":
        settings.ensure_storage()
        path = settings.documents_dir / f"{tailored.id}.pdf"
        path.write_bytes(render_pdf(document_text(tailored.doc_type.value, tailored.content), "resume"))
        return path
    if app.resume_id:
        from app.models import Resume

        resume = db.get(Resume, app.resume_id)
        if resume:
            # Browser automation runs on the same machine, so copy the stored CV to a local file.
            settings.ensure_storage()
            path = settings.documents_dir / f"resume-{resume.id}.{resume.file_type}"
            path.write_bytes(read_resume_bytes(resume))
            return path
    return None


async def autofill_application(db: Session, app: Application, *, submit: bool = False, confirm: bool = False) -> dict[str, Any]:
    settings = get_settings()
    if submit:
        apps.assert_browser_submission_allowed(app, confirm)
    elif not settings.ENABLE_BROWSER_AUTOMATION:
        raise PermissionDeniedError(
            "Browser automation is disabled (set ENABLE_BROWSER_AUTOMATION=true to enable autofill).",
            details={"apply_url": app.job.apply_url, "fallback": "manual"},
        )
    run = apps.start_automation_run(db, AutomationKind.SUBMIT if submit else AutomationKind.AUTOFILL, app)
    db.commit()
    facts = candidate_facts(get_profile(db))
    letter = _latest_doc(app, DocumentType.COVER_LETTER)
    cover = letter.content.get("text", "") if letter and letter.status.value == "approved" else ""
    result = await run_autofill(
        url=app.job.apply_url, facts=facts, resume_path=_resume_file_for(db, app), cover_letter=cover, submit=submit
    )
    status_map = {
        "filled": AutomationStatus.SUCCESS,
        "submitted_confirmed": AutomationStatus.SUCCESS,
        "submitted_unverified": AutomationStatus.FAILED,
        "blocked": AutomationStatus.BLOCKED,
        "failed": AutomationStatus.FAILED,
    }
    payload = {
        "status": result.status,
        "filled": result.filled,
        "needs_manual": result.needs_manual,
        "skipped_optional": result.skipped_optional,
        "reason": result.reason,
        "screenshot": result.screenshot,
        "apply_url": app.job.apply_url,
        "confirmation_text": result.confirmation_text,
    }
    apps.add_event(
        db,
        app,
        EventType.SUBMISSION_ATTEMPT if submit else EventType.AUTOFILL_RUN,
        f"{'Submission' if submit else 'Autofill'}: {result.status}" + (f" ({result.reason})" if result.reason else ""),
        data={"run_id": str(run.id), "filled": len(result.filled)},
    )
    if submit and result.status == "submitted_confirmed":
        apps.change_status(
            db,
            app,
            ApplicationStatus.APPLIED,
            reason="Submitted via approved browser automation; confirmation detected",
            method="browser",
            confirmed=True,
            reference=result.confirmation_text,
        )
        apps.add_event(
            db,
            app,
            EventType.SUBMISSION_CONFIRMED,
            "Confirmation page detected after approved submission",
            data={"evidence": result.screenshot},
        )
    apps.finish_automation_run(
        db,
        run,
        status_map[result.status],
        log=result.log,
        result=payload,
        error=result.reason if status_map[result.status] != AutomationStatus.SUCCESS else "",
        evidence=result.screenshot,
    )
    payload["run_id"] = str(run.id)
    return payload


async def execute_pipeline(
    level: int | None = None, trigger: str = "manual", ai: AIService | None = None, *, sync: bool = True
) -> dict[str, Any]:
    """Run the automation pipeline up to *level*.

    1: discover + match + save high-scoring jobs; 2: + generate documents for saved jobs;
    3: + autofill supported forms (if browser automation is enabled). Level 4 (submission) is
    never performed by the pipeline: it requires an explicit per-application user approval.
    """

    def _start() -> tuple[uuid.UUID, int, float]:
        with SessionLocal() as db:
            lvl = int(level or get_setting(db, "automation_level") or 1)
            threshold = float(get_setting(db, "auto_save_threshold") or 70)
            run = apps.start_automation_run(db, AutomationKind.EXECUTE, None, trigger)
            run.log = [{"msg": f"Pipeline started at level {lvl}"}]
            db.commit()
            return run.id, lvl, threshold

    run_id, lvl, threshold = await run_in_threadpool(_start)
    log: list[dict[str, Any]] = []
    summary: dict[str, Any] = {"level": lvl}
    try:
        if sync:
            syncs = await sync_sources(trigger=trigger)
            summary["sync"] = [{k: s.get(k) for k in ("source", "status", "created", "updated", "duplicates")} for s in syncs]
            log.append({"msg": "Discovery finished", "sources": len(syncs)})
        else:
            log.append({"msg": "Using the shared job catalog (synced by the site's scheduler)"})

        def _match_and_save() -> list[uuid.UUID]:
            with SessionLocal() as db:
                summary["matched"] = match_jobs(db)
                profile = get_profile(db)
                if not (profile.skills or profile.preferred_job_titles):
                    log.append({"msg": "Profile has no skills or preferred titles; auto-save skipped"})
                    return []
                rows = (
                    db.execute(
                        select(Job.id)
                        .join(JobMatch, JobMatch.job_id == Job.id)
                        .outerjoin(Application, Application.job_id == Job.id)
                        .where(
                            JobMatch.overall_score >= threshold,
                            Application.id.is_(None),
                            Job.is_active.is_(True),
                            Job.duplicate_of_id.is_(None),
                        )
                    )
                    .scalars()
                    .all()
                )
                saved = []
                for job_id in rows:
                    try:
                        app = apps.create_application(db, job_id, source="automation")
                    except ConflictError:
                        continue  # saved meanwhile (another run, or by hand): nothing to do
                    saved.append(app.id)
                log.append({"msg": f"Saved {len(saved)} jobs scoring >= {threshold:g}"})
                return saved

        saved_ids = await run_in_threadpool(_match_and_save)
        summary["saved"] = len(saved_ids)
        if lvl >= 2 and saved_ids:
            ai = ai or AIService(None)
            prepared = 0
            with SessionLocal() as db:
                for app_id in saved_ids:
                    app = db.get(Application, app_id)
                    if app is None:
                        continue
                    try:
                        await apps.prepare_application(db, app, ai)
                        prepared += 1
                    except Exception as exc:  # noqa: BLE001 - keep going, log per application
                        db.rollback()
                        log.append({"msg": "Preparation failed", "application_id": str(app_id), "error": str(exc)[:200]})
            summary["prepared"] = prepared
            log.append({"msg": f"Prepared documents for {prepared} applications (drafts await your review)"})
        if lvl >= 3:
            if get_settings().ENABLE_BROWSER_AUTOMATION:
                log.append({"msg": "Autofill runs only for applications whose documents you approved; start it per application."})
            else:
                log.append({"msg": "Level 3 skipped: browser automation is disabled"})
        if lvl >= 4:
            log.append({"msg": "Level 4: submissions always need your explicit approval per application; none were sent."})
        status = AutomationStatus.SUCCESS
        error = ""
    except Exception as exc:  # noqa: BLE001
        logger.exception("Automation pipeline failed")
        status = AutomationStatus.FAILED
        # Known app errors carry a message meant for users; anything else (database errors,
        # bugs) is logged above and shown as a plain sentence instead of internals.
        error = exc.message if isinstance(exc, AppError) else apps.GENERIC_RUN_ERROR
        log.append({"msg": "Pipeline failed", "error": error})

    def _finish() -> None:
        with SessionLocal() as db:
            from app.models import AutomationRun

            run = db.get(AutomationRun, run_id)
            assert run is not None
            apps.finish_automation_run(db, run, status, log=log, result=summary, error=error)

    await run_in_threadpool(_finish)
    summary["run_id"] = str(run_id)
    summary["status"] = status.value
    return summary
