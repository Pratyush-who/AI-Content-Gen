"""Memory Agent: extracts candidate preferences and facts for user review."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.agents.schemas import MemoryInput, MemoryOutput
from app.agents.tools import AgentRole


class MemoryAgent(BaseAgent):
    role = AgentRole.MEMORY

    def execute(self, payload: MemoryInput) -> MemoryOutput:  # type: ignore[override]
        system_prompt = (
            "You propose candidate writing preferences, approved facts, or project "
            "interests for explicit user review. Do not duplicate existing memory titles."
        )
        user_prompt = (
            f"Existing titles: {payload.existing_memory_titles}\n"
            f"Recent posts:\n" + "\n".join(f"- {p}" for p in payload.recent_posts[:15])
        )
        result = self.llm.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=MemoryOutput,
        )
        return result.data
