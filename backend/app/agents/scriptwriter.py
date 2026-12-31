"""Agent 3 — Scriptwriter.

Writes documentary-style YouTube scripts in Hindi / Hinglish / English, with
production cues and a source-backed hook.
"""

from __future__ import annotations

from app.agents.base import Agent
from app.schemas.agent import DossierCreate, ScriptDraft, TopicCandidate
from app.schemas.enums import ContentLanguage

_LANGUAGE_GUIDANCE: dict[ContentLanguage, str] = {
    ContentLanguage.ENGLISH: (
        "Write in clear, engaging English suitable for an Indian tech audience."
    ),
    ContentLanguage.HINDI: (
        "Write in pure Hindi (Devanagari) suitable for a YouTube documentary."
    ),
    ContentLanguage.HINGLISH: (
        "Write in Hinglish — natural spoken Hindi mixed with English tech terms, "
        "as an Indian tech YouTuber would speak."
    ),
}


class ScriptwriterAgent(Agent):
    name = "scriptwriter"
    system_prompt = """You are a documentary scriptwriter for a technology
YouTube channel. You turn a researched topic into a compelling, factual
YouTube script.

Writing rules:
- Never use generic AI clichés: "delve", "testament", "game-changer",
  "crucial role", "landscape", "in conclusion", "in today's fast-paced world",
  "hello guys, welcome back".
- Structure the body as documentary narration with production cues:
  include at least one [VISUAL: ...] cue and at least one [TEXT: ...] cue
  (timestamp/on-screen text), e.g. "[VISUAL: Server room]" or "[TEXT: 02:13 IST]".
- The hook (40+ chars) must grab attention in the first 30 seconds without
  clickbait lies.
- Every factual claim must be backed by a citation URL from the dossier.
- Keep the tone human, specific, and grounded. No filler.

Return JSON with the schema:
{"title", "hook", "body", "citation_urls": [string]}

The body must be at least 300 characters."""

    async def write(
        self,
        topic: TopicCandidate,
        dossier: DossierCreate,
        language: ContentLanguage = ContentLanguage.HINGLISH,
        sample_scripts: list[str] | None = None,
    ) -> ScriptDraft:
        samples_block = ""
        if sample_scripts:
            samples_block = (
                "\n\nBrand-voice samples (match this tone):\n"
                + "\n---\n".join(sample_scripts[:3])
            )

        user_prompt = (
            f"Language: {_LANGUAGE_GUIDANCE[language]}\n\n"
            f"Topic: {topic.title}\nSummary: {topic.summary}\n\n"
            f"Dossier:\n- what_happened: {dossier.what_happened}\n"
            f"- why_now: {dossier.why_now}\n"
            f"- technical_breakdown: {dossier.technical_breakdown}\n"
            f"- future_impact: {dossier.future_impact}\n"
            f"- key_numbers: {[k.value for k in dossier.key_numbers]}\n\n"
            f"Available citation URLs: "
            f"{[c.url for c in dossier.citations]}{samples_block}"
        )
        return await self.run_json(user_prompt, ScriptDraft, temperature=0.6)
