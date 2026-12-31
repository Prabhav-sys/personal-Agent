"""Topic listing and detail endpoints."""

from __future__ import annotations

import uuid
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.models import Citation, Dossier, Script, Topic
from app.schemas.enums import TopicStatus
from app.schemas.pipeline import TopicRead
from app.schemas.research import DossierRead
from app.schemas.scripts import ScriptRead

router = APIRouter(prefix="/topics", tags=["topics"])


@router.get("", response_model=list[TopicRead])
async def list_topics(
    run_id: uuid.UUID | None = None,
    status: Literal["new", "scripted", "dismissed"] | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    session: AsyncSession = Depends(get_db),
) -> list[TopicRead]:
    stmt = select(Topic).options(selectinload(Topic.sources))
    if run_id is not None:
        stmt = stmt.where(Topic.run_id == run_id)
    if status is not None:
        stmt = stmt.where(Topic.status == TopicStatus(status))
    stmt = stmt.order_by(Topic.rank).limit(limit)
    result = await session.execute(stmt)
    return [TopicRead.model_validate(topic) for topic in result.scalars().all()]


@router.get("/{topic_id}", response_model=dict)
async def get_topic(
    topic_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
) -> dict:
    topic_result = await session.execute(
        select(Topic)
        .options(selectinload(Topic.sources))
        .where(Topic.id == topic_id)
    )
    topic = topic_result.scalars().first()
    if topic is None:
        raise HTTPException(status_code=404, detail="Topic not found")

    dossier_result = await session.execute(
        select(Dossier)
        .options(selectinload(Dossier.citations))
        .where(Dossier.topic_id == topic_id)
    )
    dossier = dossier_result.scalars().first()

    scripts_result = await session.execute(
        select(Script)
        .options(selectinload(Script.reviews))
        .where(Script.topic_id == topic_id)
        .order_by(Script.version.desc())
    )
    scripts = scripts_result.scalars().all()

    return {
        "topic": TopicRead.model_validate(topic),
        "dossier": DossierRead.model_validate(dossier) if dossier else None,
        "scripts": [ScriptRead.model_validate(script) for script in scripts],
    }
