"""Agent 2 — Researcher.

Deep-researches a selected topic from its sources and produces a
source-backed dossier (``DossierCreate``) with claim-to-source citations.
"""

from __future__ import annotations

from app.agents.base import Agent
from app.schemas.agent import DossierCreate, SourceCandidate, TopicCandidate


class ResearcherAgent(Agent):
    name = "researcher"
    system_prompt = """You are a rigorous technology researcher writing a
source-backed dossier for a documentary-style YouTube channel.

Given a topic and its collected sources, write a factual dossier:
- what_happened: the core event, in neutral, factual language (50+ words).
- why_now: why this matters right now (30+ words).
- technical_breakdown: the technical details an informed viewer needs
  (50+ words). Prefer concrete facts over speculation.
- future_impact: the likely consequences and open questions (30+ words).
- timeline: dated events with citation_ids referencing the provided citations.
- key_numbers: quantifiable facts with citation_ids.
- affected_entities: people/companies/systems impacted, with citation_ids.
- open_questions: what is still unclear or disputed.
- citations: every claim must map to a provided source URL. Never invent
  URLs. Mark verified=true only when the quote directly supports the claim.

Return JSON with the schema:
{"what_happened", "why_now", "technical_breakdown", "future_impact",
"timeline": [{"label", "occurred_at", "description", "citation_ids"}],
"key_numbers": [{"label", "value", "as_of", "citation_ids"}],
"affected_entities": [{"name", "entity_type", "impact", "citation_ids"}],
"open_questions": [string],
"citations": [{"claim", "url", "quote", "locator", "verified"}]}

occurred_at and as_of are ISO-8601 date-time strings. citation_ids are
integer indexes into the provided citation list."""

    async def research(
        self,
        topic: TopicCandidate,
        sources: list[SourceCandidate],
    ) -> DossierCreate:
        citation_lines = [
            f"[{index}] {source.title}\n  url: {source.url}\n"
            f"  publisher: {source.publisher or 'n/a'}\n  excerpt: {(source.excerpt or '')[:500]}"
            for index, source in enumerate(sources)
        ]
        user_prompt = (
            f"Topic: {topic.title}\nSummary: {topic.summary}\n"
            f"Research this topic using exactly the provided {len(sources)} sources.\n\n"
            + "\n\n".join(citation_lines)
        )
        return await self.run_json(user_prompt, DossierCreate)
