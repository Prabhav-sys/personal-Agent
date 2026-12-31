"""Tests for the service layer: LLM, embeddings, research, and email."""

import os
import unittest
from unittest.mock import AsyncMock, patch

# Use the fast token-similarity fallback instead of downloading the FastEmbed model.
os.environ.setdefault("EMBEDDING_ENABLED", "false")

from app.services.embedding_service import EmbeddingService
from app.services.email_service import EmailError, EmailService
from app.services.llm_service import LLMError, LLMService, _extract_json_object
from app.services.research_service import ResearchService
from app.schemas.agent import SourceCandidate


class ExtractJsonTests(unittest.TestCase):
    def test_extracts_plain_object(self) -> None:
        self.assertEqual(_extract_json_object('{"a": 1}'), {"a": 1})

    def test_extracts_object_from_code_fence(self) -> None:
        text = 'Here is the output:\n```json\n{"a": 1, "b": {"c": 2}}\n```'
        self.assertEqual(_extract_json_object(text), {"a": 1, "b": {"c": 2}})

    def test_extracts_object_from_prose(self) -> None:
        text = 'Result: {"a": "with } inside"} done'
        self.assertEqual(_extract_json_object(text), {"a": "with } inside"})

    def test_rejects_unbalanced(self) -> None:
        with self.assertRaises(LLMError):
            _extract_json_object('{"a": 1')


class EmbeddingServiceTests(unittest.TestCase):
    def test_fallback_embedding_is_normalized(self) -> None:
        service = EmbeddingService()
        vector = service.embed_text("hello world")
        self.assertEqual(len(vector), service.config.embedding_dimension)

    def test_identical_text_has_full_similarity(self) -> None:
        service = EmbeddingService()
        self.assertAlmostEqual(service.similarity("same text", "same text"), 1.0, places=5)


class ResearchServiceTests(unittest.TestCase):
    def test_dedupe_by_url(self) -> None:
        service = ResearchService()
        candidates = [
            SourceCandidate(title="First", url="https://example.com/a"),
            SourceCandidate(title="First again", url="https://example.com/a/"),
            SourceCandidate(title="Second", url="https://example.com/b"),
        ]
        result = service.dedupe(candidates)
        self.assertEqual(len(result), 2)
        self.assertEqual({c.url for c in result}, {"https://example.com/a", "https://example.com/b"})

    def test_dedupe_by_identical_title(self) -> None:
        service = ResearchService()
        candidates = [
            SourceCandidate(title="Same story", url="https://example.com/a"),
            SourceCandidate(title="Same story", url="https://example.com/b"),
        ]
        result = service.dedupe(candidates)
        self.assertEqual(len(result), 1)


class EmailServiceTests(unittest.TestCase):
    def test_disabled_service_rejects_send(self) -> None:
        service = EmailService()
        service.config.email_enabled = False
        self.assertFalse(service.is_enabled)
        with self.assertRaises(EmailError):
            self.run_async(service.send_briefing(["a@b.com"], "s", "html"))

    def test_enabled_service_sends_via_resend(self) -> None:
        service = EmailService()
        service.config.email_enabled = True
        service.config.resend_api_key = type("K", (), {"get_secret_value": lambda self: "test-key"})()
        self.assertTrue(service.is_enabled)

        fake_response = type(
            "R",
            (),
            {
                "status_code": 200,
                "raise_for_status": lambda self: None,
                "json": lambda self: {"id": "msg-123"},
            },
        )()

        class FakeClient:
            def __init__(self) -> None:
                self.post = AsyncMock(return_value=fake_response)

            async def __aenter__(self) -> "FakeClient":
                return self

            async def __aexit__(self, *args: object) -> None:
                return None

        with patch("app.services.email_service.httpx.AsyncClient", return_value=FakeClient()):
            result = self.run_async(
                service.send_briefing(["a@b.com"], "subject", "<p>hi</p>")
            )
        self.assertEqual(result["provider_message_id"], "msg-123")

    def run_async(self, coro):
        import asyncio

        loop = asyncio.new_event_loop()
        try:
            return loop.run_until_complete(coro)
        finally:
            loop.close()


if __name__ == "__main__":
    unittest.main()
