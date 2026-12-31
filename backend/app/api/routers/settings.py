"""Settings and brand-voice sample management."""

from __future__ import annotations

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import get_db
from app.models import SampleScript, Setting
from app.schemas.settings import (
    SampleScriptCreate,
    SampleScriptRead,
    SettingRead,
    SettingUpdate,
)

router = APIRouter(prefix="/settings", tags=["settings"])


async def _get_active_setting(session: AsyncSession) -> Setting:
    result = await session.execute(
        select(Setting).where(Setting.is_active.is_(True)).order_by(Setting.created_at)
    )
    setting = result.scalars().first()
    if setting is None:
        from app.schemas.enums import ContentLanguage, Niche

        setting = Setting(
            niches=[niche.value for niche in Niche],
            blocked_keywords=[],
            email_recipients=[],
            brand_voice={},
            is_active=True,
            language=ContentLanguage.HINGLISH,
        )
        session.add(setting)
        await session.flush()
    return setting


@router.get("", response_model=SettingRead)
async def get_settings(session: AsyncSession = Depends(get_db)) -> SettingRead:
    setting = await _get_active_setting(session)
    return SettingRead.model_validate(setting)


@router.put("", response_model=SettingRead)
async def update_settings(
    payload: SettingUpdate,
    session: AsyncSession = Depends(get_db),
) -> SettingRead:
    setting = await _get_active_setting(session)
    update_data = payload.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(setting, field, value)
    await session.commit()
    await session.refresh(setting)
    return SettingRead.model_validate(setting)


@router.post("/sample-scripts", response_model=SampleScriptRead)
async def add_sample_script(
    payload: SampleScriptCreate,
    session: AsyncSession = Depends(get_db),
) -> SampleScriptRead:
    setting = await _get_active_setting(session)
    sample = SampleScript(
        setting_id=setting.id,
        title=payload.title,
        content=payload.content,
        language=payload.language,
        source_filename=payload.source_filename,
    )
    session.add(sample)
    await session.commit()
    await session.refresh(sample)
    return SampleScriptRead.model_validate(sample)


@router.get("/sample-scripts", response_model=list[SampleScriptRead])
async def list_sample_scripts(
    session: AsyncSession = Depends(get_db),
) -> list[SampleScriptRead]:
    setting = await _get_active_setting(session)
    result = await session.execute(
        select(SampleScript).where(SampleScript.setting_id == setting.id)
    )
    return [SampleScriptRead.model_validate(sample) for sample in result.scalars().all()]
