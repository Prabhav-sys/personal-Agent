"""Service layer: LLM, research, embeddings, email, and speech integrations."""

from app.services.embedding_service import EmbeddingService, default_embedding_service
from app.services.email_service import EmailError, EmailService, default_email_service
from app.services.llm_service import LLMError, LLMService, default_llm
from app.services.research_service import ResearchService, default_research_service
from app.services.speech_service import SpeechService, default_speech_service

__all__ = [
    "EmbeddingService",
    "EmailError",
    "EmailService",
    "LLMError",
    "LLMService",
    "ResearchService",
    "SpeechService",
    "default_embedding_service",
    "default_email_service",
    "default_llm",
    "default_research_service",
    "default_speech_service",
]
