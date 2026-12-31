"""Dashboard copilot: chat via REST and WebSocket, with optional TTS."""

from __future__ import annotations

import logging
import uuid

from fastapi import APIRouter, Depends, WebSocket, WebSocketDisconnect
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.core.config import settings
from app.db.session import get_db, SessionLocal
from app.models import ChatMessage, Dossier, Script, Topic
from app.schemas.chat import ChatRequest, ChatResponse, ChatMessageRead
from app.services.llm_service import LLMError, LLMService
from app.services.speech_service import SpeechService

logger = logging.getLogger(__name__)

router = APIRouter(tags=["chat"])

COPILOT_SYSTEM_PROMPT = """You are the editorial copilot inside the PrabhavAI
dashboard. You help users understand their topics, research dossiers, and
scripts, and answer questions about the editorial pipeline.

Guidelines:
- Be concise, factual, and grounded in the provided context.
- When the user asks about a script, reference its actual content.
- When the user asks about citations, use the provided citation URLs.
- If the context is missing, say so plainly instead of inventing facts."""


async def _build_context(
    session: AsyncSession,
    topic_id: uuid.UUID | None,
    script_id: uuid.UUID | None,
) -> str:
    parts: list[str] = []

    if topic_id is not None:
        topic_result = await session.execute(
            select(Topic).where(Topic.id == topic_id)
        )
        topic = topic_result.scalars().first()
        if topic is not None:
            parts.append(f"Topic: {topic.title}\nSummary: {topic.summary}")

            dossier_result = await session.execute(
                select(Dossier)
                .options(selectinload(Dossier.citations))
                .where(Dossier.topic_id == topic_id)
            )
            dossier = dossier_result.scalars().first()
            if dossier is not None:
                parts.append(
                    f"Dossier:\n- what happened: {dossier.what_happened}\n"
                    f"- why now: {dossier.why_now}\n"
                    f"- technical breakdown: {dossier.technical_breakdown}\n"
                    f"- citations: {[(c.claim, c.url) for c in dossier.citations]}"
                )

    if script_id is not None:
        script_result = await session.execute(
            select(Script).where(Script.id == script_id)
        )
        script = script_result.scalars().first()
        if script is not None:
            parts.append(
                f"Script v{script.version}:\nTITLE: {script.title}\n"
                f"HOOK: {script.hook}\nBODY:\n{script.body}"
            )

    return "\n\n".join(parts) if parts else "No topic or script context provided."


async def _reply(
    session: AsyncSession,
    llm: LLMService,
    speech: SpeechService,
    message: str,
    topic_id: uuid.UUID | None,
    script_id: uuid.UUID | None,
    include_tts: bool,
) -> ChatResponse:
    context = await _build_context(session, topic_id, script_id)
    try:
        reply_text = await llm.chat(
            [
                {"role": "system", "content": COPILOT_SYSTEM_PROMPT},
                {"role": "user", "content": f"Context:\n{context}\n\nUser: {message}"},
            ],
            temperature=0.5,
        )
    except LLMError as error:
        logger.warning("Copilot reply failed: %s", error)
        reply_text = (
            "I couldn't reach the language model right now. "
            f"({error})"
        )

    audio_url: str | None = None
    if include_tts and speech.is_configured:
        try:
            audio_bytes = await speech.synthesize(reply_text[:800])
            audio_url = speech.to_data_url(audio_bytes)
        except RuntimeError as error:
            logger.warning("TTS failed: %s", error)

    return ChatResponse(message=reply_text, audio_url=audio_url)


@router.post("/chat", response_model=ChatResponse)
async def chat(
    payload: ChatRequest,
    session: AsyncSession = Depends(get_db),
) -> ChatResponse:
    llm = LLMService(settings)
    speech = SpeechService(settings, llm)

    session.add(
        ChatMessage(
            run_id=None,
            topic_id=payload.topic_id,
            script_id=payload.script_id,
            role="user",
            content=payload.message,
        )
    )
    response = await _reply(
        session, llm, speech, payload.message, payload.topic_id, payload.script_id, payload.include_tts
    )
    session.add(
        ChatMessage(
            run_id=None,
            topic_id=payload.topic_id,
            script_id=payload.script_id,
            role="assistant",
            content=response.message,
            audio_url=response.audio_url,
        )
    )
    await session.commit()
    return response


@router.get("/chat/messages", response_model=list[ChatMessageRead])
async def list_chat_messages(
    topic_id: uuid.UUID | None = None,
    limit: int = 50,
    session: AsyncSession = Depends(get_db),
) -> list[ChatMessageRead]:
    stmt = select(ChatMessage).order_by(ChatMessage.created_at.desc()).limit(
        min(max(limit, 1), 200)
    )
    if topic_id is not None:
        stmt = stmt.where(ChatMessage.topic_id == topic_id)
    result = await session.execute(stmt)
    return [ChatMessageRead.model_validate(msg) for msg in result.scalars().all()]


@router.websocket("/ws/chat")
async def chat_websocket(websocket: WebSocket) -> None:
    await websocket.accept()
    try:
        async with SessionLocal() as session:
            llm = LLMService(settings)
            speech = SpeechService(settings, llm)
            while True:
                data = await websocket.receive_json()
                message = str(data.get("message", ""))
                if not message:
                    continue
                topic_id = data.get("topic_id")
                script_id = data.get("script_id")
                include_tts = bool(data.get("include_tts", False))

                response = await _reply(
                    session,
                    llm,
                    speech,
                    message,
                    uuid.UUID(topic_id) if topic_id else None,
                    uuid.UUID(script_id) if script_id else None,
                    include_tts,
                )
                session.add(
                    ChatMessage(
                        topic_id=uuid.UUID(topic_id) if topic_id else None,
                        script_id=uuid.UUID(script_id) if script_id else None,
                        role="user",
                        content=message,
                    )
                )
                session.add(
                    ChatMessage(
                        topic_id=uuid.UUID(topic_id) if topic_id else None,
                        script_id=uuid.UUID(script_id) if script_id else None,
                        role="assistant",
                        content=response.message,
                        audio_url=response.audio_url,
                    )
                )
                await session.commit()
                await websocket.send_json(response.model_dump())
    except WebSocketDisconnect:
        return
    except Exception as error:  # pragma: no cover - websocket errors
        logger.exception("Chat websocket error: %s", error)
        await websocket.close()
