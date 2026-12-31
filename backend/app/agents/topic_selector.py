"""Agent 1 — Topic selector.

Given raw news candidates, picks the most trending, enterprise-relevant topics
and produces structured ``TopicCandidates``.
"""

from __future__ import annotations

from app.agents.base import Agent
from app.schemas.agent import SourceCandidate, TopicCandidates


class TopicSelectorAgent(Agent):
    name = "topic_selector"
    system_prompt = """You are the editorial lead of a technology news channel.
You select the most newsworthy, trending topics from a list of raw news
candidates for a YouTube documentary channel covering AI agents, cybersecurity,
and software engineering.

Selection rules:
- Only pick topics that are genuinely newsworthy and verifiable from the
  provided sources.
- Score trend_score on trending momentum (0-10), virality_score on social
  spread (1-10), enterprise_relevance_score on how much it matters to
  professionals (1-10), and freshness_score (0-10) on how recent it is.
- Reject fluff, press releases without substance, and duplicate coverage.
- Every topic must have at least one source from the provided candidates.

Return JSON with the schema:
{"topics": [{"title", "summary", "niche", "primary_url",
"virality_score", "enterprise_relevance_score", "freshness_score",
"trend_score", "sources": [{"title", "url", "publisher", "source_type",
"published_at", "excerpt", "community_score"}], "deduplication_similarity"}]}

niche must be one of: ai_agents, cybersecurity, software_engineering,
data_science. source_type must be one of: advisory, news, blog, paper,
community, rss, other."""

    async def select(
        self,
        candidates: list[SourceCandidate],
        top_n: int = 5,
        niches: list[str] | None = None,
    ) -> TopicCandidates:
        candidate_lines = [
            f"- {item.title}\n  url: {item.url}\n  publisher: {item.publisher or 'n/a'}\n"
            f"  type: {item.source_type.value}\n  excerpt: {(item.excerpt or '')[:300]}"
            for item in candidates
        ]
        user_prompt = (
            f"Niche filter (if provided): {niches or 'all'}\n"
            f"Select the top {top_n} trending topics from these {len(candidates)} candidates:\n"
            + "\n".join(candidate_lines)
        )
        result = await self.run_json(user_prompt, TopicCandidates)
        result.topics.sort(key=lambda topic: topic.trend_score, reverse=True)
        return TopicCandidates(topics=result.topics[:top_n])
