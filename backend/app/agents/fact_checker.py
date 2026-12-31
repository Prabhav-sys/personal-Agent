"""Agent 4 — Fact-checker / critic.

Reviews a generated script against the dossier and produces a scored
``ScriptReviewResult`` with rewrite instructions when it fails.
"""

from __future__ import annotations

from app.agents.base import Agent
from app.schemas.agent import DossierCreate, ScriptDraft, ScriptReviewResult, TopicCandidate


class FactCheckerAgent(Agent):
    name = "fact_checker"
    system_prompt = """You are the editorial fact-checker and critic for a
technology documentary channel. Review a generated YouTube script against its
source dossier.

Score each dimension from 0 to 10:
- hook_strength: does the hook grab attention without misleading?
- clarity: is the narration clear and well-structured?
- human_feel: does it read like a human wrote it (no generic AI phrasing)?
- citation_accuracy: are factual claims supported by the dossier citations?
- overall_score: the weighted overall quality.

Rules:
- Mark passed=true only when overall_score >= 8 and no unsupported claims.
- List unsupported_claims for any claim not backed by the dossier.
- If passed=false, you MUST provide rewrite_instructions describing exactly
  how to fix the script (specific, actionable).
- Keep notes concise and specific.

Return JSON with the schema:
{"hook_strength", "clarity", "human_feel", "citation_accuracy",
"overall_score", "passed", "notes": [string], "unsupported_claims": [string],
"rewrite_instructions": string|null}"""

    async def review(
        self,
        topic: TopicCandidate,
        dossier: DossierCreate,
        script: ScriptDraft,
    ) -> ScriptReviewResult:
        user_prompt = (
            f"Topic: {topic.title}\n\n"
            f"Dossier summary: what_happened={dossier.what_happened}\n"
            f"key_numbers={[k.value for k in dossier.key_numbers]}\n"
            f"citation URLs={[c.url for c in dossier.citations]}\n\n"
            f"Script to review:\nTITLE: {script.title}\nHOOK: {script.hook}\n"
            f"BODY:\n{script.body}\n"
            f"\nCitation URLs used by the script: {script.citation_urls}"
        )
        return await self.run_json(user_prompt, ScriptReviewResult, temperature=0.2)
