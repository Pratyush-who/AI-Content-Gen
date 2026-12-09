"""Role-scoped tool registry enforcing least-privilege access for AI agents."""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from typing import Any

from app.core.errors import EchoError


class AgentRole(StrEnum):
    ACTIVITY = "activity_agent"
    TREND = "trend_agent"
    RESEARCH = "research_agent"
    WRITER = "writer_agent"
    ANALYTICS = "analytics_agent"
    MEMORY = "memory_agent"
    QUALITY = "quality_agent"


# Strict least-privilege tool allowlist.
# Notice `publish_to_x` is NEVER granted to any agent role.
AGENT_TOOL_PERMISSIONS: dict[AgentRole, frozenset[str]] = {
    AgentRole.ACTIVITY: frozenset({"read_posts", "read_account_summary"}),
    AgentRole.TREND: frozenset({"read_permitted_feeds", "read_documents"}),
    AgentRole.RESEARCH: frozenset({"search_sources", "read_documents", "verify_claims"}),
    AgentRole.WRITER: frozenset({"retrieve_voice_examples", "read_memory", "read_research"}),
    AgentRole.ANALYTICS: frozenset({"read_metric_snapshots", "read_posts"}),
    AgentRole.MEMORY: frozenset({"read_posts", "read_memory"}),
    AgentRole.QUALITY: frozenset({"read_research", "read_posts", "check_similarity"}),
}


class ToolPermissionError(EchoError):
    """Raised when an agent attempts to invoke a tool outside its allowlist."""

    def __init__(self, role: AgentRole, tool_name: str) -> None:
        super().__init__(
            code="AGENT_TOOL_PERMISSION_DENIED",
            message=f"Agent '{role.value}' is not permitted to invoke tool '{tool_name}'.",
            status_code=403,
            details={"role": role.value, "tool": tool_name},
        )


class ToolRegistry:
    """Executes registered tools only after verifying agent role permissions."""

    def __init__(self) -> None:
        self._tools: dict[str, Callable[..., Any]] = {}

    def register(self, name: str, fn: Callable[..., Any]) -> None:
        self._tools[name] = fn

    @staticmethod
    def assert_allowed(role: AgentRole, tool_name: str) -> None:
        allowed = AGENT_TOOL_PERMISSIONS.get(role, frozenset())
        if tool_name not in allowed:
            raise ToolPermissionError(role, tool_name)

    def invoke(self, role: AgentRole, tool_name: str, **kwargs: Any) -> Any:
        self.assert_allowed(role, tool_name)
        fn = self._tools.get(tool_name)
        if fn is None:
            raise EchoError(
                code="TOOL_NOT_REGISTERED",
                message=f"Tool '{tool_name}' is not registered.",
                status_code=404,
            )
        return fn(**kwargs)
