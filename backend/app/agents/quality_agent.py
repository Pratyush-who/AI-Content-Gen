"""Quality Agent: evaluates draft quality, detects unsupported claims, and checks hard gates."""

from __future__ import annotations

from app.agents.base import BaseAgent
from app.agents.schemas import QualityInput, QualityOutput
from app.agents.tools import AgentRole


class QualityAgent(BaseAgent):
    role = AgentRole.QUALITY

    def execute(self, payload: QualityInput) -> QualityOutput:  # type: ignore[override]
        system_prompt = (
            "You evaluate a draft post against verified claims and platform limits. "
            "Flag any unsupported claims and fail hard_gate_passed if material claims "
            "lack evidence or length exceeds max_characters."
        )
        claims_text = "\n".join(
            f"- [{c.verification_status}] {c.claim}" for c in payload.verified_claims
        )
        user_prompt = (
            f"Draft ({len(payload.draft_content)}/{payload.max_characters} chars):\n"
            f"{payload.draft_content}\n\n"
            f"Verified claims:\n{claims_text}"
        )
        result = self.llm.generate_structured(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            schema=QualityOutput,
        )
        output = result.data

        # Enforce deterministic platform length hard gate regardless of LLM output.
        if len(payload.draft_content) > payload.max_characters:
            reasons = list(output.hard_gate_reasons)
            reasons.append(
                f"Draft exceeds {payload.max_characters} character limit."
            )
            output = output.model_copy(
                update={"hard_gate_passed": False, "hard_gate_reasons": reasons}
            )
        return output
