"""Pipeline execution worker."""

from __future__ import annotations

import logging

from app.agents.orchestrator import PipelineOrchestrator
from app.db.session import SessionLocal
from app.schemas.enums import RunTrigger

logger = logging.getLogger(__name__)


async def run_pipeline_job(
    trigger: RunTrigger = RunTrigger.SCHEDULED,
    window_hours: int | None = None,
    top_n_topics: int | None = None,
) -> str:
    """Run the full editorial pipeline and return the pipeline run id."""

    orchestrator = PipelineOrchestrator()
    async with SessionLocal() as session:
        run = await orchestrator.run(
            session,
            trigger=trigger,
            window_hours=window_hours,
            top_n_topics=top_n_topics,
        )
        logger.info("Pipeline run %s finished with status %s", run.id, run.status)
        return str(run.id)


__all__ = ["run_pipeline_job"]
