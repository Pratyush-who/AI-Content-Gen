"""Trend Discovery Agent: surfaces emerging topics from permitted sources."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.agents.schemas import TrendInput, TrendOutput
from app.agents.tools import AgentRole


class TrendDiscoveryAgent(BaseAgent):
    role = AgentRole.TREND

    def execute(self, payload: TrendInput) -> TrendOutput:  # type: ignore[override]
        system_prompt = (
            "You identify emerging technical topics strictly from the supplied "
            "permitted feed snippets. Return structured TrendOutput."
        )
        user_prompt = (
            f"Focus domains: {', '.join(payload.focus_domains)}\n"
            f"Permitted snippets:\n" + "\n".join(f"- {s}" for s in payload.feed_snippets[:20])
        )
        result = self.llm.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=TrendOutput,
        )
        return result.data
