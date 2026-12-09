"""Writer Agent: drafts posts using user voice preferences and verified research."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.agents.schemas import WriterInput, WriterOutput
from app.agents.tools import AgentRole


class WriterAgent(BaseAgent):
    role = AgentRole.WRITER

    def execute(self, payload: WriterInput) -> WriterOutput:  # type: ignore[override]
        system_prompt = (
            "You draft concise, high-signal X posts in the user's voice. "
            "Never invent personal experiences, statistics, or unverified claims."
        )
        claims_text = "\n".join(
            f"- [{c.verification_status}] {c.claim}" for c in payload.verified_claims
        )
        prefs_text = "\n".join(f"- {p}" for p in payload.voice_preferences)
        revision = f"\nRevision notes: {payload.revision_notes}" if payload.revision_notes else ""
        user_prompt = (
            f"Topic: {payload.topic}\n"
            f"Research summary: {payload.research_summary}\n"
            f"Claims:\n{claims_text}\n"
            f"Voice preferences:\n{prefs_text}"
            f"{revision}"
        )
        result = self.llm.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=WriterOutput,
        )
        return result.data
