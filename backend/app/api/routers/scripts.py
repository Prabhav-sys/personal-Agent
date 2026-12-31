"""Script editing, review, and rewrite endpoints."""

from __future__ import annotations

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.fact_checker import FactCheckerAgent
from app.agents.scriptwriter import ScriptwriterAgent
from app.db.session import get_db
from app.models import Dossier, Script, ScriptReview, Topic
from app.schemas.agent import DossierCreate, ScriptDraft, ScriptReviewResult
from app.schemas.scripts import ScriptRead, ScriptReviewRead, ScriptUpdate

router = APIRouter(prefix="/scripts", tags=["scripts"])


async def _load_script(session: AsyncSession, script_id: uuid.UUID) -> Script:
    result = await session.execute(
        select(Script)
        .options(selectinload(Script.reviews))
        .where(Script.id == script_id)
    )
    script = result.scalars().first()
    if script is None:
        raise HTTPException(status_code=404, detail="Script not found")
    return script


@router.get("", response_model=list[ScriptRead])
async def list_scripts(
    topic_id: uuid.UUID | None = None,
    limit: int = 50,
    session: AsyncSession = Depends(get_db),
) -> list[ScriptRead]:
    stmt = select(Script).options(selectinload(Script.reviews))
    if topic_id is not None:
        stmt = stmt.where(Script.topic_id == topic_id)
    stmt = stmt.order_by(Script.created_at.desc()).limit(min(max(limit, 1), 200))
    result = await session.execute(stmt)
    return [ScriptRead.model_validate(script) for script in result.scalars().all()]


@router.get("/{script_id}", response_model=ScriptRead)
async def get_script(
    script_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
) -> ScriptRead:
    script = await _load_script(session, script_id)
    return ScriptRead.model_validate(script)


@router.patch("/{script_id}", response_model=ScriptRead)
async def update_script(
    script_id: uuid.UUID,
    payload: ScriptUpdate,
    session: AsyncSession = Depends(get_db),
) -> ScriptRead:
    script = await _load_script(session, script_id)
    update_data = payload.model_dump(exclude_unset=True)
    if "body" in update_data and update_data["body"] is not None:
        # Re-validate production cues and banned phrasing on manual edits.
        ScriptDraft(
            title=script.title,
            hook=script.hook,
            body=update_data["body"],
        )
    for field, value in update_data.items():
        setattr(script, field, value)
    await session.commit()
    await session.refresh(script)
    return ScriptRead.model_validate(script)


@router.post("/{script_id}/review", response_model=ScriptReviewRead)
async def review_script(
    script_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
) -> ScriptReview:
    script = await _load_script(session, script_id)
    topic_result = await session.execute(
        select(Topic).where(Topic.id == script.topic_id)
    )
    topic = topic_result.scalars().first()
    if topic is None:
        raise HTTPException(status_code=404, detail="Topic for script not found")

    dossier_result = await session.execute(
        select(Dossier).where(Dossier.topic_id == script.topic_id)
    )
    dossier = dossier_result.scalars().first()
    if dossier is None:
        raise HTTPException(status_code=404, detail="Dossier for script not found")

    from app.schemas.agent import SourceCandidate

    sources = await ScriptReviewSupport.sources(session, topic.id)
    topic_candidate = ScriptReviewSupport.topic_candidate_with_sources(topic, sources)

    dossier_draft = DossierCreate(
        what_happened=dossier.what_happened,
        why_now=dossier.why_now,
        technical_breakdown=dossier.technical_breakdown,
        future_impact=dossier.future_impact,
        citations=[
            {
                "claim": citation.claim,
                "url": citation.url,
                "quote": citation.quote,
                "locator": citation.locator,
                "verified": citation.verified,
            }
            for citation in dossier.citations
        ],
    )

    agent = FactCheckerAgent()
    script_draft = ScriptDraft(
        title=script.title,
        hook=script.hook,
        body=script.body,
    )
    review: ScriptReviewResult = await agent.review(topic_candidate, dossier_draft, script_draft)

    review_row = ScriptReview(
        script_id=script.id,
        loop_number=len(script.reviews),
        hook_strength=review.hook_strength,
        clarity=review.clarity,
        human_feel=review.human_feel,
        citation_accuracy=review.citation_accuracy,
        overall_score=review.overall_score,
        passed=review.passed,
        notes=review.notes,
        rewrite_instructions=review.rewrite_instructions,
    )
    session.add(review_row)
    await session.commit()
    await session.refresh(review_row)
    return review_row


@router.post("/{script_id}/rewrite", response_model=ScriptRead)
async def rewrite_script(
    script_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
) -> ScriptRead:
    script = await _load_script(session, script_id)
    topic_result = await session.execute(
        select(Topic).where(Topic.id == script.topic_id)
    )
    topic = topic_result.scalars().first()
    dossier_result = await session.execute(
        select(Dossier).where(Dossier.topic_id == script.topic_id)
    )
    dossier = dossier_result.scalars().first()
    if topic is None or dossier is None:
        raise HTTPException(status_code=404, detail="Topic or dossier not found")

    sources = await ScriptReviewSupport.sources(session, topic.id)
    topic_candidate = ScriptReviewSupport.topic_candidate_with_sources(topic, sources)
    dossier_draft = DossierCreate(
        what_happened=dossier.what_happened,
        why_now=dossier.why_now,
        technical_breakdown=dossier.technical_breakdown,
        future_impact=dossier.future_impact,
        citations=[
            {
                "claim": citation.claim,
                "url": citation.url,
                "quote": citation.quote,
                "locator": citation.locator,
                "verified": citation.verified,
            }
            for citation in dossier.citations
        ],
    )

    previous = ScriptDraft(title=script.title, hook=script.hook, body=script.body)
    instructions = ""
    if script.reviews:
        latest = script.reviews[-1]
        if latest.rewrite_instructions:
            instructions = latest.rewrite_instructions

    agent = ScriptwriterAgent()
    new_draft = await ScriptReviewSupport.rewrite(
        agent, previous, instructions, script.language
    )

    version = script.version + 1
    script.title = new_draft.title
    script.hook = new_draft.hook
    script.body = new_draft.body
    script.word_count = len(new_draft.body.split())
    script.estimated_duration_seconds = round(script.word_count / 2.5, 1)
    script.version = version
    await session.commit()
    await session.refresh(script)
    return ScriptRead.model_validate(script)


class ScriptReviewSupport:
    """Shared helpers for building review/rewrite inputs."""

    @staticmethod
    async def sources(session: AsyncSession, topic_id: uuid.UUID) -> list[SourceCandidate]:
        from app.models import Source

        result = await session.execute(select(Source).where(Source.topic_id == topic_id))
        return [
            SourceCandidate(
                title=source.title,
                url=source.url,
                publisher=source.publisher,
                source_type=source.source_type,
                published_at=source.published_at.isoformat() if source.published_at else None,
                excerpt=source.excerpt,
                community_score=source.community_score,
            )
            for source in result.scalars().all()
        ]

    @staticmethod
    def topic_candidate(topic: Topic, sources: list[SourceCandidate]) -> object:
        from app.schemas.agent import TopicCandidate
        from app.schemas.enums import Niche

        return TopicCandidate(
            title=topic.title,
            summary=topic.summary,
            niche=Niche(topic.niche),
            primary_url=topic.primary_url,
            virality_score=topic.virality_score,
            enterprise_relevance_score=topic.enterprise_relevance_score,
            freshness_score=topic.freshness_score,
            trend_score=topic.trend_score,
            sources=sources,
        )

    @staticmethod
    def topic_candidate_with_sources(topic: Topic, sources: list[SourceCandidate]) -> object:
        return ScriptReviewSupport.topic_candidate(topic, sources)

    @staticmethod
    async def rewrite(agent: ScriptwriterAgent, previous: ScriptDraft, instructions: str, language: str):
        return await agent.llm.complete_json(
            system_prompt=agent.system_prompt,
            user_prompt=(
                f"Rewrite the following script following these instructions exactly:\n"
                f"{instructions}\n\n"
                f"Previous script:\nTITLE: {previous.title}\nHOOK: {previous.hook}\n"
                f"BODY:\n{previous.body}\n\n"
                f"Return the improved script as JSON: "
                f'{{"title", "hook", "body", "citation_urls"}}'
            ),
            schema_cls=ScriptDraft,
            temperature=0.5,
        )
