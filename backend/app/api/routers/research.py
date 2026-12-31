"""Dossier endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.session import get_db
from app.models import Dossier
from app.schemas.research import DossierRead

router = APIRouter(prefix="/research", tags=["research"])


@router.get("/dossiers/{dossier_id}", response_model=DossierRead)
async def get_dossier(
    dossier_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
) -> DossierRead:
    result = await session.execute(
        select(Dossier)
        .options(selectinload(Dossier.citations))
        .where(Dossier.id == dossier_id)
    )
    dossier = result.scalars().first()
    if dossier is None:
        raise HTTPException(status_code=404, detail="Dossier not found")
    return DossierRead.model_validate(dossier)
