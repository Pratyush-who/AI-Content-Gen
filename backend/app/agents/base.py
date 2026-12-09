"""Base agent abstraction with structured outputs and PostgreSQL execution tracing."""

from __future__ import annotations

import threading
import time
import uuid
from abc import ABC, abstractmethod
from typing import Any, TypeVar

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.agents.tools import AgentRole, ToolRegistry
from app.ai.llm_service import LLMService
from app.repositories.job_repository import JobRepository

InputT = TypeVar("InputT", bound=BaseModel)
OutputT = TypeVar("OutputT", bound=BaseModel)
_DB_RECORD_LOCK = threading.Lock()


class BaseAgent(ABC):
    """Abstract base for all Echo agents with role-scoped tools and DB execution logging."""

    role: AgentRole

    def __init__(
        self,
        *,
        llm: LLMService,
        tools: ToolRegistry | None = None,
    ) -> None:
        self.llm = llm
        self.tools = tools or ToolRegistry()

    def call_tool(self, tool_name: str, **kwargs: Any) -> Any:
        return self.tools.invoke(self.role, tool_name, **kwargs)

    @abstractmethod
    def execute(self, payload: BaseModel) -> BaseModel:
        """Execute agent logic and return a validated Pydantic output model."""

    def run_and_record(
        self,
        *,
        payload: BaseModel,
        workflow_node: str,
        db: Session | None = None,
        job_id: uuid.UUID | None = None,
    ) -> BaseModel:
        start = time.monotonic()
        try:
            output = self.execute(payload)
            duration_ms = int((time.monotonic() - start) * 1000)
            if db is not None and job_id is not None:
                with _DB_RECORD_LOCK:
                    JobRepository(db).record_execution(
                        job_id=job_id,
                        agent_name=self.role.value,
                        workflow_node=workflow_node,
                        status="completed",
                        input_json=payload.model_dump(mode="json"),
                        output_json=output.model_dump(mode="json"),
                        duration_ms=duration_ms,
                    )
                    db.flush()
            return output
        except Exception as exc:
            duration_ms = int((time.monotonic() - start) * 1000)
            if db is not None and job_id is not None:
                with _DB_RECORD_LOCK:
                    JobRepository(db).record_execution(
                        job_id=job_id,
                        agent_name=self.role.value,
                        workflow_node=workflow_node,
                        status="failed",
                        input_json=payload.model_dump(mode="json"),
                        error_message=str(exc),
                        duration_ms=duration_ms,
                    )
                    db.flush()
            raise
