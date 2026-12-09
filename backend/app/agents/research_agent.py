"""Research Agent: searches, extracts, summarizes, and verifies claims."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.agents.schemas import ResearchInput, ResearchOutput
from app.agents.tools import AgentRole


class ResearchAgent(BaseAgent):
    role = AgentRole.RESEARCH

    def execute(self, payload: ResearchInput) -> ResearchOutput:  # type: ignore[override]
        system_prompt = (
            "You are a factual research agent. Summarize the topic and classify each "
            "material claim against the provided source excerpts. Mark claims without "
            "direct support as 'unverified'."
        )
        excerpts_text = "\n".join(
            f"- [{s.get('title', 'source')}]({s.get('url', '')}): {s.get('excerpt', '')}"
            for s in payload.source_excerpts[:15]
        )
        user_prompt = f"Topic: {payload.topic}\nSources:\n{excerpts_text}"
        result = self.llm.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=ResearchOutput,
        )
        return result.data
