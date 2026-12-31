"""Agent 5 — Pipeline orchestrator.

Runs the full editorial flow:

1. Discover news for the configured niches.
2. Select the top N trending topics.
3. Deep-research each topic into a source-backed dossier.
4. Write a documentary-style script in the target language.
5. Fact-check the script and rewrite until it passes (bounded loops).
6. Email the daily briefing when enabled.

All artifacts are persisted through an async SQLAlchemy session.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.agents.fact_checker import FactCheckerAgent
from app.agents.researcher import ResearcherAgent
from app.agents.scriptwriter import ScriptwriterAgent
from app.agents.topic_selector import TopicSelectorAgent
from app.core.config import Settings, settings
from app.models import (
    Citation,
    Dossier,
    EmailDelivery,
    PipelineRun,
    SampleScript,
    Script,
    ScriptReview,
    Setting,
    Source,
    Topic,
)
from app.schemas.agent import DossierCreate, SourceCandidate, TopicCandidate
from app.schemas.enums import (
    DeliveryStatus,
    DossierStatus,
    PipelineStatus,
    RunTrigger,
    ScriptStatus,
    TopicStatus,
)
from app.services.email_service import EmailError, EmailService
from app.services.llm_service import LLMService
from app.services.research_service import ResearchService

logger = logging.getLogger(__name__)

PROMPT_VERSION = "editorial-v1"
WORDS_PER_SECOND = 2.5


class PipelineOrchestrator:
    """End-to-end editorial pipeline used by the scheduler and the API."""

    name = "orchestrator"

    def __init__(
        self,
        llm: LLMService | None = None,
        research: ResearchService | None = None,
        email: EmailService | None = None,
        config: Settings = settings,
    ) -> None:
        self.config = config
        self.llm = llm or LLMService(config)
        self.research = research or ResearchService(config)
        self.email = email or EmailService(config)

        self.topic_selector = TopicSelectorAgent(llm=self.llm)
        self.researcher = ResearcherAgent(llm=self.llm)
        self.scriptwriter = ScriptwriterAgent(llm=self.llm)
        self.fact_checker = FactCheckerAgent(llm=self.llm)

    async def run(
        self,
        session: AsyncSession,
        trigger: RunTrigger = RunTrigger.MANUAL,
        window_hours: int | None = None,
        top_n_topics: int | None = None,
        niches: list[str] | None = None,
        language: str | None = None,
    ) -> PipelineRun:
        window_hours = window_hours or self.config.topic_lookback_hours
        top_n = top_n_topics or self.config.top_n_topics
        niche_enums = _resolve_niches(niches)
        language_enum = _resolve_language(language, session)

        now = datetime.now(UTC)
        run = PipelineRun(
            status=PipelineStatus.RUNNING,
            trigger=trigger,
            window_start=now - timedelta(hours=window_hours),
            window_end=now,
            started_at=now,
            stats={},
        )
        session.add(run)
        await session.flush()

        try:
            active_setting = await self._active_setting(session)
            sample_scripts = await self._sample_scripts(session, active_setting)

            # 1-2. Discovery and topic selection.
            candidates = await self.research.search_niches(
                niche_enums, lookback_hours=window_hours
            )
            selected = await self.topic_selector.select(
                candidates, top_n=top_n, niches=niches
            )
            topics = await self._persist_topics(session, run.id, selected.topics)

            # 3-5. Research, script, and fact-check per topic.
            stats = {"topics_selected": len(topics), "topics_scripted": 0}
            for topic in topics:
                try:
                    dossier, script = await self._process_topic(
                        session,
                        topic,
                        language_enum,
                        sample_scripts,
                    )
                    if script is not None:
                        stats["topics_scripted"] += 1
                except Exception as error:
                    logger.exception("Topic %s failed: %s", topic.title, error)
                    topic.status = TopicStatus.DISMISSED

            run.status = PipelineStatus.COMPLETED
            run.completed_at = datetime.now(UTC)
            run.stats = stats

            # 6. Email the daily briefing.
            await self._deliver_briefing(session, run, topics)
        except Exception as error:
            run.status = PipelineStatus.FAILED
            run.error_message = str(error)
            run.completed_at = datetime.now(UTC)
            logger.exception("Pipeline run %s failed", run.id)

        await session.commit()
        return run

    # ------------------------------------------------------------------ steps

    async def _process_topic(
        self,
        session: AsyncSession,
        topic: Topic,
        language: str,
        sample_scripts: list[str],
    ) -> tuple[Dossier | None, Script | None]:
        sources = await self._topic_sources(session, topic.id)
        topic_candidate = _topic_candidate(topic, sources)

        dossier_draft = await self.researcher.research(topic_candidate, sources)
        dossier = await self._persist_dossier(session, topic.id, dossier_draft)
        topic.status = TopicStatus.SCRIPTED

        script_draft = await self.scriptwriter.write(
            topic_candidate, dossier_draft, language, sample_scripts
        )
        script = await self._persist_script(
            session, topic.id, dossier.id, script_draft, language, version=1
        )

        loops = 0
        while True:
            review = await self.fact_checker.review(
                topic_candidate, dossier_draft, script_draft
            )
            await self._persist_review(session, script.id, loops, review)
            if review.passed or loops >= self.config.max_rewrite_loops:
                break
            loops += 1
            script_draft = await self._rewrite(
                script_draft, review.rewrite_instructions or "", language
            )
            script = await self._persist_script(
                session, topic.id, dossier.id, script_draft, language, version=loops + 1
            )

        script.status = ScriptStatus.APPROVED if review.passed else ScriptStatus.IN_REVIEW
        return dossier, script

    async def _rewrite(
        self,
        previous: object,
        instructions: str,
        language: str,
    ):
        from app.schemas.agent import ScriptDraft

        user_prompt = (
            f"Rewrite the following script following these instructions exactly:\n"
            f"{instructions}\n\n"
            f"Previous script:\nTITLE: {previous.title}\nHOOK: {previous.hook}\n"
            f"BODY:\n{previous.body}\n\n"
            f"Return the improved script as JSON: "
            f"{{\"title\", \"hook\", \"body\", \"citation_urls\"}}"
        )
        return await self.llm.complete_json(
            system_prompt=self.scriptwriter.system_prompt,
            user_prompt=user_prompt,
            schema_cls=ScriptDraft,
            temperature=0.5,
        )

    # -------------------------------------------------------------- persistence

    async def _persist_topics(
        self,
        session: AsyncSession,
        run_id: UUID,
        topics: list[TopicCandidate],
    ) -> list[Topic]:
        persisted: list[Topic] = []
        for rank, candidate in enumerate(topics, start=1):
            topic = Topic(
                run_id=run_id,
                rank=rank,
                niche=candidate.niche.value,
                title=candidate.title,
                summary=candidate.summary,
                primary_url=candidate.primary_url,
                canonical_url=candidate.primary_url,
                status=TopicStatus.NEW,
                trend_score=candidate.trend_score,
                virality_score=candidate.virality_score,
                enterprise_relevance_score=candidate.enterprise_relevance_score,
                freshness_score=candidate.freshness_score,
                source_count=len(candidate.sources),
                deduplication_similarity=candidate.deduplication_similarity,
                metadata_={},
            )
            session.add(topic)
            await session.flush()
            for source in candidate.sources:
                session.add(
                    Source(
                        topic_id=topic.id,
                        url=source.url,
                        title=source.title,
                        publisher=source.publisher,
                        source_type=source.source_type.value,
                        published_at=_parse_datetime(source.published_at),
                        fetched_at=datetime.now(UTC),
                        excerpt=source.excerpt,
                        community_score=source.community_score,
                        metadata_={},
                    )
                )
            persisted.append(topic)
        await session.flush()
        return persisted

    async def _topic_sources(self, session: AsyncSession, topic_id: UUID) -> list[SourceCandidate]:
        result = await session.execute(
            select(Source).where(Source.topic_id == topic_id).order_by(Source.fetched_at)
        )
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

    async def _persist_dossier(
        self, session: AsyncSession, topic_id: UUID, draft: DossierCreate
    ) -> Dossier:
        dossier = Dossier(
            topic_id=topic_id,
            status=DossierStatus.READY,
            what_happened=draft.what_happened,
            why_now=draft.why_now,
            technical_breakdown=draft.technical_breakdown,
            future_impact=draft.future_impact,
            timeline=[event.model_dump() for event in draft.timeline],
            key_numbers=[number.model_dump() for number in draft.key_numbers],
            affected_entities=[entity.model_dump() for entity in draft.affected_entities],
            open_questions=draft.open_questions,
        )
        session.add(dossier)
        await session.flush()

        source_urls = await self._topic_source_urls(session, topic_id)
        for citation in draft.citations:
            session.add(
                Citation(
                    dossier_id=dossier.id,
                    source_id=_match_source_id(source_urls, citation.url),
                    claim=citation.claim,
                    url=citation.url,
                    quote=citation.quote,
                    locator=citation.locator,
                    verified=citation.verified,
                )
            )
        await session.flush()
        return dossier

    async def _topic_source_urls(self, session: AsyncSession, topic_id: UUID) -> dict[str, UUID]:
        result = await session.execute(select(Source).where(Source.topic_id == topic_id))
        return {
            source.url.rstrip("/").lower(): source.id
            for source in result.scalars().all()
        }

    async def _persist_script(
        self,
        session: AsyncSession,
        topic_id: UUID,
        dossier_id: UUID,
        draft: object,
        language: str,
        version: int,
    ) -> Script:
        body = draft.body
        word_count = len(body.split())
        script = Script(
            topic_id=topic_id,
            dossier_id=dossier_id,
            version=version,
            language=language,
            title=draft.title,
            hook=draft.hook,
            body=body,
            word_count=word_count,
            estimated_duration_seconds=round(word_count / WORDS_PER_SECOND, 1),
            status=ScriptStatus.DRAFT,
            model_name=self.config.llm_model,
            prompt_version=PROMPT_VERSION,
        )
        session.add(script)
        await session.flush()
        return script

    async def _persist_review(
        self, session: AsyncSession, script_id: UUID, loop_number: int, review: object
    ) -> ScriptReview:
        review_row = ScriptReview(
            script_id=script_id,
            loop_number=loop_number,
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
        await session.flush()
        return review_row

    # ----------------------------------------------------------------- helpers

    async def _active_setting(self, session: AsyncSession) -> Setting | None:
        result = await session.execute(
            select(Setting).where(Setting.is_active.is_(True)).order_by(Setting.created_at)
        )
        setting = result.scalars().first()
        if setting is None:
            setting = Setting(
                niches=[niche.value for niche in _all_niches()],
                blocked_keywords=[],
                email_recipients=[self.config.recipient_email],
                brand_voice={},
                is_active=True,
            )
            session.add(setting)
            await session.flush()
        return setting

    async def _sample_scripts(
        self, session: AsyncSession, setting: Setting | None
    ) -> list[str]:
        if setting is None:
            return []
        result = await session.execute(
            select(SampleScript).where(SampleScript.setting_id == setting.id)
        )
        return [sample.content for sample in result.scalars().all()]

    async def _deliver_briefing(
        self, session: AsyncSession, run: PipelineRun, topics: list[Topic]
    ) -> None:
        recipients = await self._recipients(session)
        if not recipients:
            return

        if not self.email.is_enabled:
            logger.info("Email disabled; skipping briefing for run %s", run.id)
            return

        lines = [
            f"<h2>PrabhavAI Daily Briefing — {run.window_end.date()}</h2>",
            f"<p>Today's pipeline run produced {len(topics)} topic(s):</p>",
        ]
        for topic in topics:
            lines.append(
                f"<h3>{topic.rank}. {topic.title}</h3>"
                f"<p>{topic.summary}</p>"
                f"<p><a href=\"{topic.primary_url}\">Read more</a></p>"
            )
        html_body = "\n".join(lines)

        subject = f"PrabhavAI Daily Briefing — {len(topics)} topics for {run.window_end.date()}"
        try:
            result = await self.email.send_briefing(
                recipients, subject, html_body, text_body=subject
            )
        except EmailError as error:
            for recipient in recipients:
                session.add(
                    EmailDelivery(
                        run_id=run.id,
                        recipient_email=recipient,
                        subject=subject,
                        status=DeliveryStatus.FAILED,
                        error_message=str(error),
                    )
                )
            await session.flush()
            return

        for recipient in recipients:
            session.add(
                EmailDelivery(
                    run_id=run.id,
                    recipient_email=recipient,
                    subject=subject,
                    status=DeliveryStatus.SENT,
                    provider_message_id=str(result.get("provider_message_id") or ""),
                    sent_at=datetime.now(UTC),
                )
            )
        await session.flush()

    async def _recipients(self, session: AsyncSession) -> list[str]:
        setting = await self._active_setting(session)
        if setting and setting.email_recipients:
            return setting.email_recipients
        return [self.config.recipient_email] if self.config.recipient_email else []


# ---------------------------------------------------------------------- utils


def _all_niches() -> list:
    from app.schemas.enums import Niche

    return list(Niche)


def _resolve_niches(niches: list[str] | None):
    from app.schemas.enums import Niche

    if not niches:
        return list(Niche)
    valid = {niche.value: niche for niche in Niche}
    return [valid[value] for value in niches if value in valid]


def _resolve_language(language: str | None, session: AsyncSession):
    from app.schemas.enums import ContentLanguage

    if language and language in {item.value for item in ContentLanguage}:
        return ContentLanguage(language)
    return ContentLanguage.HINGLISH


def _topic_candidate(topic: Topic, sources: list[SourceCandidate]) -> TopicCandidate:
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


def _match_source_id(source_urls: dict[str, UUID], url: str) -> UUID | None:
    return source_urls.get(url.rstrip("/").lower())


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=UTC)
        return parsed
    except ValueError:
        return None
