"""API smoke tests using an in-memory database and patched pipeline."""

import asyncio
import os
import unittest
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.db.base import Base
from app.db.session import get_db
from app.main import app


class APITests(unittest.TestCase):
    def setUp(self) -> None:
        # The background pipeline worker opens the default file DB.
        os.makedirs(Path.cwd() / "data", exist_ok=True)
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        self.engine = create_async_engine("sqlite+aiosqlite:///:memory:")
        self.loop.run_until_complete(self._create_schema())
        session_maker = async_sessionmaker(self.engine, expire_on_commit=False)

        async def _test_db() -> AsyncIterator:
            async with session_maker() as session:
                yield session

        app.dependency_overrides[get_db] = _test_db
        self._client_ctx = TestClient(app)
        self.client = self._client_ctx.__enter__()

    async def _create_schema(self) -> None:
        async with self.engine.begin() as connection:
            await connection.run_sync(Base.metadata.create_all)

    def tearDown(self) -> None:
        app.dependency_overrides.clear()
        self._client_ctx.__exit__(None, None, None)
        self.loop.run_until_complete(self.engine.dispose())
        self.loop.close()

    def test_health(self) -> None:
        response = self.client.get("/api/v1/health")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["status"], "ok")

    def test_settings_default_and_update(self) -> None:
        response = self.client.get("/api/v1/settings")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertTrue(body["is_active"])

        update = self.client.put(
            "/api/v1/settings",
            json={"niches": ["ai_agents", "cybersecurity"], "blocked_keywords": ["spam"]},
        )
        self.assertEqual(update.status_code, 200)
        self.assertEqual(update.json()["niches"], ["ai_agents", "cybersecurity"])

    def test_sample_script_creation(self) -> None:
        response = self.client.post(
            "/api/v1/settings/sample-scripts",
            json={"title": "Brand sample", "content": "A sample brand voice script."},
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["title"], "Brand sample")

    def test_topics_empty_list(self) -> None:
        response = self.client.get("/api/v1/topics")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), [])

    def test_pipeline_run_creation_with_patched_orchestrator(self) -> None:
        import app.api.routers.pipeline as pipeline_router

        async def _fake_run(*args, **kwargs):
            return None

        pipeline_router.PipelineOrchestrator = type(
            "FakeOrchestrator", (), {"run": staticmethod(_fake_run)}
        )
        try:
            response = self.client.post(
                "/api/v1/pipeline/runs",
                json={"window_hours": 48, "top_n_topics": 5},
            )
            self.assertEqual(response.status_code, 202)
            run = response.json()
            run_id = run["id"]

            listing = self.client.get("/api/v1/pipeline/runs")
            self.assertEqual(listing.status_code, 200)
            self.assertEqual(len(listing.json()), 1)

            detail = self.client.get(f"/api/v1/pipeline/runs/{run_id}")
            self.assertEqual(detail.status_code, 200)
            self.assertEqual(detail.json()["id"], run_id)
        finally:
            del pipeline_router.PipelineOrchestrator

    def test_chat_returns_fallback_without_llm(self) -> None:
        response = self.client.post(
            "/api/v1/chat",
            json={"message": "Hello copilot", "include_tts": False},
        )
        self.assertEqual(response.status_code, 200)
        self.assertIn("message", response.json())

    def test_chat_messages_persisted(self) -> None:
        self.client.post(
            "/api/v1/chat",
            json={"message": "Persist me", "include_tts": False},
        )
        response = self.client.get("/api/v1/chat/messages")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json()), 2)


if __name__ == "__main__":
    unittest.main()
