"""News discovery for the editorial pipeline.

Searches AI, cybersecurity, and tech sources using whichever providers are
configured (Tavily by default, then Serper, Reddit JSON, and RSS feeds).
Every provider degrades gracefully: a missing key or a failed request is
logged and the next provider is tried.
"""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable, Sequence
from datetime import datetime, timedelta, timezone

import feedparser
import httpx

from app.core.config import Settings, settings
from app.schemas.agent import SourceCandidate
from app.schemas.enums import Niche
from app.services.embedding_service import EmbeddingService, default_embedding_service

logger = logging.getLogger(__name__)

NICHE_SEARCH_QUERIES: dict[Niche, list[str]] = {
    Niche.AI_AGENTS: [
        "AI agents news",
        "AI agents breakthrough",
        "artificial intelligence agent launch",
    ],
    Niche.CYBERSECURITY: [
        "cybersecurity news",
        "data breach cybersecurity",
        "cybersecurity advisory",
    ],
    Niche.SOFTWARE_ENGINEERING: [
        "software engineering news",
        "developer tools launch",
        "programming technology update",
    ],
    Niche.DATA_SCIENCE: [
        "data science news",
        "machine learning research",
        "AI model release",
    ],
}

NICHE_REDDIT_SUBREDDITS: dict[Niche, list[str]] = {
    Niche.AI_AGENTS: ["artificial", "MachineLearning", "ChatGPT"],
    Niche.CYBERSECURITY: ["cybersecurity", "netsec"],
    Niche.SOFTWARE_ENGINEERING: ["programming", "programminglanguages"],
    Niche.DATA_SCIENCE: ["datascience", "MachineLearning"],
}

RSS_FEEDS = [
    "https://feeds.bbci.co.uk/news/technology/rss.xml",
    "https://www.theverge.com/rss/index.xml",
    "https://techcrunch.com/feed/",
    "https://feeds.arstechnica.com/arstechnica/technology-lab",
]

SearchProvider = Callable[[], Awaitable[list[SourceCandidate]]]


class ResearchService:
    """Provider-backed web and news search with semantic deduplication."""

    def __init__(
        self,
        config: Settings = settings,
        embedding_service: EmbeddingService | None = None,
    ) -> None:
        self.config = config
        self.embeddings = embedding_service or default_embedding_service()

    # ------------------------------------------------------------------ search

    async def search(
        self,
        queries: Sequence[str],
        lookback_hours: int | None = None,
        max_per_query: int = 6,
    ) -> list[SourceCandidate]:
        """Run every provider for every query and return deduped candidates."""

        lookback = lookback_hours or self.config.topic_lookback_hours
        cutoff = datetime.now(timezone.utc) - timedelta(hours=lookback)

        collected: list[SourceCandidate] = []
        for query in queries:
            for provider in self._providers(query):
                try:
                    results = await provider()
                except Exception as error:  # pragma: no cover - provider failures
                    logger.warning("Search provider failed (%s): %s", type(error).__name__, error)
                    continue
                for candidate in results[:max_per_query]:
                    published = _parse_date(candidate.published_at)
                    if published is not None and published < cutoff:
                        continue
                    collected.append(candidate)

        unique = self.dedupe(collected)
        if len(unique) > 60:
            unique = unique[:60]
        return unique

    async def search_niches(
        self,
        niches: Iterable[Niche],
        lookback_hours: int | None = None,
        max_per_query: int = 6,
    ) -> list[SourceCandidate]:
        queries: list[str] = []
        for niche in niches:
            queries.extend(NICHE_SEARCH_QUERIES.get(niche, []))
        return await self.search(
            queries, lookback_hours=lookback_hours, max_per_query=max_per_query
        )

    def _providers(self, query: str) -> list[SearchProvider]:
        providers: list[SearchProvider] = []
        if self.config.tavily_api_key.get_secret_value():
            providers.append(lambda: self._tavily(query))
        if self.config.serper_api_key.get_secret_value():
            providers.append(lambda: self._serper(query))
        providers.extend(self._reddit_providers(query))
        providers.append(self._rss)
        return providers

    async def _tavily(self, query: str) -> list[SourceCandidate]:
        from tavily import AsyncTavilyClient  # type: ignore[import-untyped]

        client = AsyncTavilyClient(
            api_key=self.config.tavily_api_key.get_secret_value()
        )
        response = await client.search(query, max_results=6, topic="news")
        out: list[SourceCandidate] = []
        for item in response.get("results", []):
            url = item.get("url") or ""
            if not url:
                continue
            out.append(
                SourceCandidate(
                    title=item.get("title") or query,
                    url=url,
                    publisher=item.get("site_name") or item.get("publisher"),
                    source_type="news",
                    published_at=item.get("published_date"),
                    excerpt=(item.get("content") or "")[:4000] or None,
                )
            )
        return out

    async def _serper(self, query: str) -> list[SourceCandidate]:
        async with httpx.AsyncClient(timeout=30) as client:
            response = await client.post(
                "https://google.serper.dev/search",
                headers={"X-API-KEY": self.config.serper_api_key.get_secret_value()},
                json={"q": query, "num": 6, "tbs": "qdr:w"},
            )
            response.raise_for_status()
            data = response.json()
        out: list[SourceCandidate] = []
        for item in data.get("organic", []):
            url = item.get("link") or ""
            if not url:
                continue
            out.append(
                SourceCandidate(
                    title=item.get("title", query),
                    url=url,
                    publisher=item.get("source"),
                    source_type="news",
                    published_at=item.get("date"),
                    excerpt=(item.get("snippet") or "")[:4000] or None,
                )
            )
        return out

    def _reddit_providers(self, query: str) -> list[SearchProvider]:
        results: list[SearchProvider] = []
        words = [word for word in query.split() if len(word) > 3]
        subreddits = [
            sub
            for subs in NICHE_REDDIT_SUBREDDITS.values()
            for sub in subs
            if not words or any(word.casefold() in sub.casefold() for word in words)
        ]
        for subreddit in subreddits[:3]:
            results.append(lambda sub=subreddit: self._reddit_subreddit(sub))
        return results

    async def _reddit_subreddit(self, subreddit: str) -> list[SourceCandidate]:
        headers = {"User-Agent": self.config.reddit_user_agent}
        async with httpx.AsyncClient(timeout=30, headers=headers) as client:
            response = await client.get(
                f"https://www.reddit.com/r/{subreddit}/new.json",
                params={"limit": 20},
            )
            if response.status_code != 200:
                return []
            data = response.json()
        out: list[SourceCandidate] = []
        for item in data.get("data", {}).get("children", []):
            post = item.get("data", {})
            url = post.get("url") or ""
            if not url.startswith("http"):
                continue
            out.append(
                SourceCandidate(
                    title=post.get("title", "Reddit post"),
                    url=url,
                    publisher=f"r/{subreddit}",
                    source_type="community",
                    published_at=_iso_from_epoch(post.get("created_utc")),
                    excerpt=(post.get("selftext") or "")[:4000] or None,
                    community_score=int(post.get("ups", 0) or 0),
                )
            )
        return out

    async def _rss(self) -> list[SourceCandidate]:
        out: list[SourceCandidate] = []
        for feed_url in RSS_FEEDS:
            try:
                entries = feedparser.parse(feed_url)
            except Exception as error:  # pragma: no cover - network errors
                logger.debug("RSS parse failed for %s: %s", feed_url, error)
                continue
            for entry in entries.entries[:10]:
                url = entry.get("link")
                if not url:
                    continue
                out.append(
                    SourceCandidate(
                        title=entry.get("title", "Untitled"),
                        url=url,
                        publisher=_entry_publisher(entry),
                        source_type="rss",
                        published_at=_entry_date(entry),
                        excerpt=(entry.get("summary") or "")[:4000] or None,
                    )
                )
        return out

    # ---------------------------------------------------------------- dedupe

    def dedupe(
        self,
        candidates: Sequence[SourceCandidate],
        threshold: float | None = None,
    ) -> list[SourceCandidate]:
        """Drop duplicates by URL and by title similarity.

        Semantic similarity is used when FastEmbed is available; otherwise the
        fallback embedding still gives reasonable title-level dedup.
        """

        threshold = threshold or self.config.deduplication_threshold
        seen_urls: set[str] = set()
        kept: list[SourceCandidate] = []
        kept_embeddings: list[list[float]] = []

        for candidate in candidates:
            url_key = candidate.url.rstrip("/").lower()
            if url_key in seen_urls:
                continue

            candidate_embedding = self.embeddings.embed_text(
                f"{candidate.title} {candidate.excerpt or ''}"
            )
            duplicate = False
            for kept_embedding, kept_candidate in zip(kept_embeddings, kept):
                similarity = self.embeddings.cosine_similarity(
                    candidate_embedding, kept_embedding
                )
                if similarity >= threshold:
                    logger.debug(
                        "Deduped %r against %r (%.3f)",
                        candidate.title,
                        kept_candidate.title,
                        similarity,
                    )
                    duplicate = True
                    break
            if duplicate:
                continue

            seen_urls.add(url_key)
            kept.append(candidate)
            kept_embeddings.append(candidate_embedding)

        return kept


def _parse_date(value: str | None) -> datetime | None:
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return parsed
    except ValueError:
        return None


def _iso_from_epoch(epoch: float | None) -> str | None:
    if not epoch:
        return None
    return datetime.fromtimestamp(float(epoch), tz=timezone.utc).isoformat()


def _entry_publisher(entry: object) -> str | None:
    for key in ("source", "author", "site"):
        value = getattr(entry, key, None)
        if value:
            name = getattr(value, "title", value)
            if name:
                return str(name)
    return None


def _entry_date(entry: object) -> str | None:
    for key in ("published", "updated", "created"):
        value = getattr(entry, key, None)
        if value:
            parsed = _parse_date(str(value))
            if parsed:
                return parsed.isoformat()
    return None


def default_research_service() -> ResearchService:
    return ResearchService()
