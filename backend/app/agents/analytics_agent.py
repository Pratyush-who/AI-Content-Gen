"""Analytics Agent: evaluates available post performance snapshots."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.agents.schemas import AnalyticsInput, AnalyticsOutput
from app.agents.tools import AgentRole


class AnalyticsAgent(BaseAgent):
    role = AgentRole.ANALYTICS

    def execute(self, payload: AnalyticsInput) -> AnalyticsOutput:  # type: ignore[override]
        system_prompt = (
            "You evaluate post performance snapshots. Treat null metrics as "
            "unavailable rather than zero. Return structured AnalyticsOutput."
        )
        user_prompt = f"Snapshots ({len(payload.snapshots)}): {payload.snapshots[:20]}"
        result = self.llm.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=AnalyticsOutput,
        )
        return result.data
