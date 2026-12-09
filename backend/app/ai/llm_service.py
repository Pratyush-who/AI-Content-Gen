"""Provider-independent LLM service with structured output, retries, and usage tracking."""

from __future__ import annotations

import json
import time
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Generic, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.errors import EchoError

SchemaT = TypeVar("SchemaT", bound=BaseModel)


@dataclass(frozen=True)
class LLMUsage:
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    estimated_cost_usd: float | None = None


@dataclass(frozen=True)
class LLMResult(Generic[SchemaT]):
    data: SchemaT
    provider: str
    model: str
    usage: LLMUsage
    latency_ms: int


@dataclass(frozen=True)
class LLMConfig:
    provider: str = "mock"
    model: str = "mock-echo-v1"
    temperature: float = 0.2
    max_tokens: int = 1024
    timeout_seconds: float = 20.0
    max_retries: int = 2
    api_key: str = ""
    base_url: str = ""


class LLMProvider(ABC):
    """Abstract provider interface so agents never depend on one vendor SDK."""

    @property
    @abstractmethod
    def provider_name(self) -> str:
        """Identifier for the LLM provider."""

    @abstractmethod
    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
        config: LLMConfig,
    ) -> tuple[dict[str, Any], LLMUsage]:
        """Return parsed JSON matching json_schema plus token/cost usage."""


class MockLLMProvider(LLMProvider):
    """Deterministic local provider for development and unit testing."""

    def __init__(
        self,
        responder: Callable[[str, str, dict[str, Any]], dict[str, Any]] | None = None,
    ) -> None:
        self._responder = responder

    @property
    def provider_name(self) -> str:
        return "mock"

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
        config: LLMConfig,  # noqa: ARG002
    ) -> tuple[dict[str, Any], LLMUsage]:
        if self._responder is not None:
            payload = self._responder(system_prompt, user_prompt, json_schema)
        else:
            payload = {}
        usage = LLMUsage(
            prompt_tokens=max(1, len(user_prompt.split())),
            completion_tokens=max(1, len(json.dumps(payload).split())),
            total_tokens=max(2, len(user_prompt.split()) + len(json.dumps(payload).split())),
            estimated_cost_usd=None,
        )
        return payload, usage


class OpenAICompatibleProvider(LLMProvider):
    """OpenAI-compatible /v1/chat/completions JSON-schema provider."""

    def __init__(self, transport: httpx.BaseTransport | None = None) -> None:
        self._transport = transport

    @property
    def provider_name(self) -> str:
        return "openai"

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        json_schema: dict[str, Any],
        config: LLMConfig,
    ) -> tuple[dict[str, Any], LLMUsage]:
        if not config.api_key:
            raise EchoError(
                code="LLM_API_KEY_MISSING",
                message="LLM API key is required for OpenAI-compatible provider.",
                status_code=500,
            )
        base_url = (config.base_url or "https://api.openai.com/v1").rstrip("/")
        body = {
            "model": config.model,
            "temperature": config.temperature,
            "max_tokens": config.max_tokens,
            "response_format": {
                "type": "json_schema",
                "json_schema": {
                    "name": "echo_structured_output",
                    "strict": True,
                    "schema": json_schema,
                },
            },
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        with httpx.Client(
            timeout=config.timeout_seconds,
            transport=self._transport,
            headers={"Authorization": f"Bearer {config.api_key}"},
        ) as client:
            resp = client.post(f"{base_url}/chat/completions", json=body)
        if resp.status_code >= 400:
            raise EchoError(
                code="LLM_PROVIDER_ERROR",
                message=f"LLM provider returned HTTP {resp.status_code}.",
                status_code=502,
            )
        data = resp.json()
        raw_content = data["choices"][0]["message"]["content"]
        parsed = json.loads(raw_content)
        usage_raw = data.get("usage") or {}
        usage = LLMUsage(
            prompt_tokens=int(usage_raw.get("prompt_tokens", 0)),
            completion_tokens=int(usage_raw.get("completion_tokens", 0)),
            total_tokens=int(usage_raw.get("total_tokens", 0)),
            estimated_cost_usd=None,
        )
        return parsed, usage


class LLMService:
    """Provider-independent LLM gateway with retries, timeouts, and Pydantic validation."""

    def __init__(self, provider: LLMProvider, config: LLMConfig) -> None:
        self.provider = provider
        self.config = config

    def generate_structured(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: type[SchemaT],
    ) -> LLMResult[SchemaT]:
        json_schema = schema.model_json_schema()
        last_error: Exception | None = None

        for attempt in range(self.config.max_retries + 1):
            start = time.monotonic()
            try:
                raw_json, usage = self.provider.complete_json(
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    json_schema=json_schema,
                    config=self.config,
                )
                validated = schema.model_validate(raw_json)
                elapsed_ms = int((time.monotonic() - start) * 1000)
                return LLMResult(
                    data=validated,
                    provider=self.provider.provider_name,
                    model=self.config.model,
                    usage=usage,
                    latency_ms=elapsed_ms,
                )
            except (httpx.TimeoutException, TimeoutError) as exc:
                last_error = EchoError(
                    code="LLM_TIMEOUT",
                    message=f"LLM call timed out after {self.config.timeout_seconds}s.",
                    status_code=504,
                )
                if attempt >= self.config.max_retries:
                    raise last_error from exc
            except ValidationError as exc:
                last_error = EchoError(
                    code="LLM_INVALID_STRUCTURED_OUTPUT",
                    message="LLM output failed Pydantic schema validation.",
                    status_code=502,
                    details={"errors": str(exc)},
                )
                if attempt >= self.config.max_retries:
                    raise last_error from exc
            except EchoError as exc:
                last_error = exc
                if exc.status_code < 500 or attempt >= self.config.max_retries:
                    raise

        raise last_error or EchoError(
            code="LLM_UNKNOWN_FAILURE",
            message="LLM call failed.",
            status_code=500,
        )
