"""Pipeline run endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.orchestrator import PipelineOrchestrator
from app.db.session import get_db
from app.models import PipelineRun, Topic
from app.schemas.operations import PipelineRunCreate
from app.schemas.pipeline import PipelineRunRead

router = APIRouter(prefix="/pipeline", tags=["pipeline"])


async def _run_pipeline_background(
    run_id: uuid.UUID,
    payload: PipelineRunCreate,
) -> None:
    """Execute the pipeline after the API response has been returned."""

    from app.db.session import SessionLocal
    from app.schemas.enums import RunTrigger

    orchestrator = PipelineOrchestrator()
    async with SessionLocal() as session:
        run = await session.get(PipelineRun, run_id)
        if run is None:
            return
        await orchestrator.run(
            session,
            trigger=RunTrigger.MANUAL,
            window_hours=payload.window_hours,
            top_n_topics=payload.top_n_topics,
            niches=[niche.value for niche in payload.niches] if payload.niches else None,
            language=payload.language.value if payload.language else None,
        )


@router.post("/runs", response_model=PipelineRunRead, status_code=status.HTTP_202_ACCEPTED)
async def create_pipeline_run(
    payload: PipelineRunCreate,
    background_tasks: BackgroundTasks,
    session: AsyncSession = Depends(get_db),
) -> PipelineRunRead:
    from datetime import UTC, datetime, timedelta

    from app.schemas.enums import PipelineStatus, RunTrigger

    now = datetime.now(UTC)
    run = PipelineRun(
        status=PipelineStatus.RUNNING,
        trigger=RunTrigger.MANUAL,
        window_start=now - timedelta(hours=payload.window_hours),
        window_end=now,
        started_at=now,
        stats={},
    )
    session.add(run)
    await session.commit()
    await session.refresh(run)

    background_tasks.add_task(_run_pipeline_background, run.id, payload)
    return PipelineRunRead(
        id=run.id,
        created_at=run.created_at,
        updated_at=run.updated_at,
        status=run.status,
        trigger=run.trigger,
        window_start=run.window_start,
        window_end=run.window_end,
        started_at=run.started_at,
        completed_at=run.completed_at,
        error_message=run.error_message,
        stats=run.stats,
        topics=[],
    )


@router.get("/runs", response_model=list[PipelineRunRead])
async def list_pipeline_runs(
    limit: int = 20,
    session: AsyncSession = Depends(get_db),
) -> list[PipelineRunRead]:
    result = await session.execute(
        select(PipelineRun)
        .options(selectinload(PipelineRun.topics))
        .order_by(PipelineRun.created_at.desc())
        .limit(min(max(limit, 1), 100))
    )
    runs = result.scalars().all()
    return [PipelineRunRead.model_validate(run) for run in runs]


@router.get("/runs/{run_id}", response_model=PipelineRunRead)
async def get_pipeline_run(
    run_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
) -> PipelineRunRead:
    result = await session.execute(
        select(PipelineRun)
        .options(selectinload(PipelineRun.topics).selectinload(Topic.sources))
        .where(PipelineRun.id == run_id)
    )
    run = result.scalars().first()
    if run is None:
        raise HTTPException(status_code=404, detail="Pipeline run not found")
    return PipelineRunRead.model_validate(run)
