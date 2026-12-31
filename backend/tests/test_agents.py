"""Tests for the five editorial agents and the pipeline orchestrator."""

import unittest
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.agents.fact_checker import FactCheckerAgent
from app.agents.orchestrator import PipelineOrchestrator
from app.agents.researcher import ResearcherAgent
from app.agents.scriptwriter import ScriptwriterAgent
from app.agents.topic_selector import TopicSelectorAgent
from app.db.base import Base
from app.models import Citation, Dossier, PipelineRun, Script, ScriptReview, Topic
from app.schemas.agent import (
    DossierCreate,
    ScriptDraft,
    ScriptReviewResult,
    SourceCandidate,
    TopicCandidate,
    TopicCandidates,
)
from app.schemas.enums import ContentLanguage, Niche, PipelineStatus, RunTrigger


class FakeLLM:
    """Returns canned structured output for each agent schema."""

    def __init__(
        self,
        topic_candidates=None,
        dossier=None,
        script=None,
        reviews=None,
    ) -> None:
        self.topic_candidates = topic_candidates
        self.dossier = dossier
        self.script = script
        self.reviews = list(reviews or [])
        self.calls: list[str] = []

    async def complete_json(self, system_prompt, user_prompt, schema_cls, temperature=0.3):
        name = schema_cls.__name__
        self.calls.append(name)
        if name == "TopicCandidates":
            return self.topic_candidates
        if name == "DossierCreate":
            return self.dossier
        if name == "ScriptDraft":
            return self.script
        if name == "ScriptReviewResult":
            if self.reviews:
                return self.reviews.pop(0)
            return self.reviews_last
        raise AssertionError(f"Unexpected schema: {name}")

    async def chat(self, messages, temperature=0.5, max_tokens=None):
        return "fake copilot reply"


def _valid_topic_candidate() -> TopicCandidate:
    return TopicCandidate(
        title="A verified cybersecurity incident in banking",
        summary="A detailed summary of the incident and its impact on banks.",
        niche=Niche.CYBERSECURITY,
        primary_url="https://example.com/advisory",
        virality_score=8,
        enterprise_relevance_score=9,
        freshness_score=9.5,
        trend_score=9.0,
        sources=[
            SourceCandidate(
                title="Banking advisory",
                url="https://example.com/advisory",
                publisher="Example Security",
                source_type="advisory",
            )
        ],
    )


def _valid_dossier() -> DossierCreate:
    return DossierCreate(
        what_happened="A documented incident affected a set of banking systems over several days.",
        why_now="The advisory was published during the research window and affects current controls.",
        technical_breakdown="The technical breakdown covers the vector, detection, and containment steps.",
        future_impact="Future impacts include stronger controls and monitoring across the industry.",
        timeline=[],
        key_numbers=[],
        affected_entities=[],
        open_questions=[],
        citations=[
            {
                "claim": "A banking advisory documented the incident details.",
                "url": "https://example.com/advisory",
                "quote": "The advisory describes the incident.",
                "verified": True,
            }
        ],
    )


def _valid_script() -> ScriptDraft:
    return ScriptDraft(
        title="The 02:13 banking incident",
        hook="The alerts started before the bank knew it was under attack.",
        body=(
            "[VISUAL: Bank operations room]\n[TEXT: 02:13 IST]\n"
            "The documentary narration describes the incident and the response in detail. "
            "Viewers follow the timeline step by step. [VISUAL: Control room] "
            "[TEXT: 04:40 IST] The response and lessons learned close the report. "
            "Sources are cited throughout so the story stays grounded."
        ),
    )


def _passing_review() -> ScriptReviewResult:
    return ScriptReviewResult(
        hook_strength=8.5,
        clarity=8.0,
        human_feel=8.2,
        citation_accuracy=9.0,
        overall_score=8.4,
        passed=True,
    )


def _failing_review() -> ScriptReviewResult:
    return ScriptReviewResult(
        hook_strength=5.0,
        clarity=6.0,
        human_feel=5.5,
        citation_accuracy=7.0,
        overall_score=6.0,
        passed=False,
        rewrite_instructions="Tighten the hook and remove the vague filler.",
    )


class AgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_topic_selector_returns_sorted_topics(self) -> None:
        llm = FakeLLM(topic_candidates=TopicCandidates(topics=[_valid_topic_candidate()]))
        agent = TopicSelectorAgent(llm=llm)
        result = await agent.select([], top_n=5)
        self.assertEqual(len(result.topics), 1)
        self.assertEqual(result.topics[0].niche, Niche.CYBERSECURITY)

    async def test_researcher_returns_dossier(self) -> None:
        llm = FakeLLM(dossier=_valid_dossier())
        agent = ResearcherAgent(llm=llm)
        result = await agent.research(_valid_topic_candidate(), [])
        self.assertIn("banking", result.what_happened)
        self.assertEqual(len(result.citations), 1)

    async def test_scriptwriter_returns_draft(self) -> None:
        llm = FakeLLM(script=_valid_script())
        agent = ScriptwriterAgent(llm=llm)
        result = await agent.write(
            _valid_topic_candidate(), _valid_dossier(), ContentLanguage.ENGLISH
        )
        self.assertIn("[VISUAL:", result.body)

    async def test_fact_checker_reviews_script(self) -> None:
        llm = FakeLLM(reviews=[_passing_review()])
        agent = FactCheckerAgent(llm=llm)
        result = await agent.review(_valid_topic_candidate(), _valid_dossier(), _valid_script())
        self.assertTrue(result.passed)
        self.assertGreaterEqual(result.overall_score, 8.0)


class FakeResearch:
    async def search_niches(self, niches, lookback_hours=None, max_per_query=6):
        return [
            SourceCandidate(
                title="Banking advisory",
                url="https://example.com/advisory",
                publisher="Example Security",
                source_type="advisory",
            )
        ]


class FakeEmail:
    is_enabled = False


class OrchestratorTests(unittest.IsolatedAsyncioTestCase):
    async def _run_pipeline(self, reviews) -> tuple[PipelineRun, Script, list[ScriptReview]]:
        engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        async with engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

        llm = FakeLLM(
            topic_candidates=TopicCandidates(topics=[_valid_topic_candidate()]),
            dossier=_valid_dossier(),
            script=_valid_script(),
            reviews=reviews,
        )
        orchestrator = PipelineOrchestrator(
            llm=llm, research=FakeResearch(), email=FakeEmail()
        )
        async with async_sessionmaker(engine, expire_on_commit=False)() as session:
            run = await orchestrator.run(
                session, trigger=RunTrigger.MANUAL, window_hours=24, top_n_topics=5
            )
            await session.commit()

            # Load persisted artifacts.
            topic = (
                await session.execute(select(Topic).where(Topic.run_id == run.id))
            ).scalars().first()
            script = (
                await session.execute(
                    select(Script)
                    .where(Script.topic_id == topic.id)
                    .order_by(Script.version.desc())
                )
            ).scalars().first()
            reviews_loaded = list(
                (
                    await session.execute(
                        select(ScriptReview).order_by(ScriptReview.loop_number)
                    )
                ).scalars().all()
            )
        await engine.dispose()
        return run, script, reviews_loaded

    async def test_pipeline_completes_and_persists_artifacts(self) -> None:
        run, script, reviews = await self._run_pipeline([_passing_review()])
        self.assertEqual(run.status, PipelineStatus.COMPLETED)
        self.assertEqual(len(reviews), 1)
        self.assertTrue(reviews[0].passed)
        self.assertEqual(script.status, "approved")
        self.assertEqual(script.version, 1)

    async def test_rewrite_loop_creates_new_version_on_failed_review(self) -> None:
        run, script, reviews = await self._run_pipeline(
            [_failing_review(), _passing_review()]
        )
        self.assertEqual(run.status, PipelineStatus.COMPLETED)
        self.assertEqual(len(reviews), 2)
        self.assertFalse(reviews[0].passed)
        self.assertTrue(reviews[1].passed)
        self.assertEqual(script.version, 2)
        self.assertEqual(script.status, "approved")


if __name__ == "__main__":
    unittest.main()
