"""Job polling route."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request, Response

from app.auth import require_user
from app.db import database, repo
from app.errors import AppError
from app.jobs import job_error
from app.models import JobResponse

router = APIRouter(prefix="/api", tags=["jobs"])

_STAGE_MESSAGES = {
    "uploaded": "Photos uploaded. Starting analysis…",
    "perceiving": "Reading your photos…",
    "grounding": "Matching Indian foods…",
    "calculating": "Calculating portions and oil…",
    "done": "Analysis complete.",
}


@router.get("/jobs/{job_id}", response_model=JobResponse)
def get_job(
    request: Request,
    response: Response,
    job_id: str,
    user: dict = Depends(require_user),  # noqa: B008
) -> JobResponse:
    del response
    settings = request.app.state.settings
    with database.read_connection(settings) as conn:
        job = repo.get_job_for_user(conn, job_id, user["id"])
    if job is None:
        raise AppError("not_found", "Job not found.", status_code=404)
    error = job_error(job)
    return JobResponse(
        job_id=job["id"],
        meal_id=job["meal_id"],
        status=job["status"],
        stage=job.get("stage"),
        progress=float(job.get("progress") or 0),
        provider=job.get("provider"),
        attempt=int(job.get("attempts") or 0),
        message=_STAGE_MESSAGES.get(str(job.get("stage") or ""), "Working…"),
        error=error,  # type: ignore[arg-type]
    )
