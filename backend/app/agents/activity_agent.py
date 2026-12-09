"""Activity Agent: analyzes account context and post history."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.agents.schemas import ActivityInput, ActivityOutput
from app.agents.tools import AgentRole


class ActivityAgent(BaseAgent):
    role = AgentRole.ACTIVITY

    def execute(self, payload: ActivityInput) -> ActivityOutput:  # type: ignore[override]
        system_prompt = (
            "You analyze an X creator's historical posts and return structured "
            "observations on cadence, topics, and tone. Never invent missing history."
        )
        user_prompt = (
            f"Account: {payload.account_handle}\n"
            f"Recent posts ({len(payload.recent_posts)}):\n"
            + "\n".join(f"- {p}" for p in payload.recent_posts[:20])
        )
        result = self.llm.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=ActivityOutput,
        )
        return result.data
