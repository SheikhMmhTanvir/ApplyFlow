from __future__ import annotations

import uuid
from typing import Any

from fastapi import APIRouter, Query
from fastapi.responses import FileResponse
from sqlalchemy import select

from app.api.dependencies import AI, AdminUser, CurrentUser, DbSession
from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.models import AutomationRun
from app.models.enums import AutomationKind, AutomationStatus
from app.schemas.application import AutomationRunOut, ExecuteRequest
from app.services.application_service import finish_automation_run, start_automation_run, user_facing_error
from app.services.automation_service import execute_pipeline
from app.services.job_discovery import sync_sources
from app.services.job_matching import match_jobs

router = APIRouter(prefix="/automation", tags=["automation"])


@router.get("/runs", response_model=list[AutomationRunOut])
def list_runs(
    db: DbSession, user: CurrentUser, limit: int = Query(50, ge=1, le=200), kind: AutomationKind | None = None
) -> list[AutomationRunOut]:
    stmt = select(AutomationRun).order_by(AutomationRun.started_at.desc()).limit(limit)
    if kind:
        stmt = stmt.where(AutomationRun.kind == kind)
    runs = [AutomationRunOut.model_validate(r) for r in db.scalars(stmt).all()]
    if not user.is_admin:
        # Older runs stored raw exception text; users only get a plain sentence.
        for r in runs:
            r.error_message = user_facing_error(r.error_message)
            r.log = [{**e, "error": user_facing_error(str(e["error"]))} if e.get("error") else e for e in r.log]
    return runs


@router.get("/runs/{run_id}/evidence")
def evidence(run_id: uuid.UUID, db: DbSession) -> FileResponse:
    run = db.get(AutomationRun, run_id)
    if run is None or not run.evidence_path:
        raise NotFoundError("No evidence for this run")
    base = get_settings().evidence_dir.resolve()
    path = (base / run.evidence_path).resolve()
    if base not in path.parents or not path.exists():
        raise NotFoundError("Evidence file not found")
    return FileResponse(path, media_type="image/png")


@router.post("/discover")
async def discover(_: AdminUser, db: DbSession) -> dict[str, Any]:
    """Admins only: syncs the shared job catalog."""
    run = start_automation_run(db, AutomationKind.DISCOVER)
    db.commit()
    results = await sync_sources(trigger="manual")
    failed = [r for r in results if r.get("status") == "failed"]
    status = AutomationStatus.FAILED if results and len(failed) == len(results) else AutomationStatus.SUCCESS
    db.refresh(run)
    finish_automation_run(
        db,
        run,
        status,
        log=[{"msg": f"Synced {len(results)} sources", "failed": len(failed)}],
        result={"results": results},
        error="; ".join(e for r in failed for e in r.get("errors", [])[:1]),
    )
    return {"run_id": str(run.id), "status": status.value, "results": results}


@router.post("/match")
def match_all(db: DbSession) -> dict[str, Any]:
    run = start_automation_run(db, AutomationKind.MATCH)
    db.commit()
    count = match_jobs(db)
    db.refresh(run)
    finish_automation_run(db, run, AutomationStatus.SUCCESS, log=[{"msg": f"Scored {count} jobs"}], result={"matched": count})
    return {"run_id": str(run.id), "matched": count}


@router.post("/execute")
async def execute(user: CurrentUser, ai: AI, payload: ExecuteRequest | None = None) -> dict[str, Any]:
    # The shared catalog is synced by the admin / cron; a user's run works on the current catalog.
    return await execute_pipeline(payload.level if payload else None, trigger="manual", ai=ai, sync=False)
