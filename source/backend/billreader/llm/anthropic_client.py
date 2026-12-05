import json
from typing import Any

import anthropic

from ..config import Settings
from ..errors import LLMError
from .base import LLMAnswer, LLMJson, RunTool, ToolCall, ToolSpec, add_usage

_FALLBACK_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5", "claude-fable-5")
_MAX_TOOL_ROUNDS = 6


class AnthropicClient:
    provider = "anthropic"

    def __init__(self, model: str, effort: str, settings: Settings):
        self.model = model
        self.effort = effort
        self._client = anthropic.AsyncAnthropic(
            api_key=settings.anthropic_api_key, timeout=settings.llm_timeout_s, max_retries=2
        )

    async def _create(self, output_format: dict[str, Any] | None = None, **kwargs: Any) -> Any:
        config: dict[str, Any] = {"effort": self.effort}
        if output_format:
            config["format"] = output_format
        params = dict(model=self.model, max_tokens=4096, output_config=config, **kwargs)
        try:
            if self.model.startswith(_FALLBACK_MODELS):
                return await self._client.beta.messages.create(
                    betas=["server-side-fallback-2026-07-01"], fallbacks="default", **params
                )
            return await self._client.messages.create(**params)
        except anthropic.AuthenticationError as e:
            raise LLMError("The Anthropic API key was rejected.") from e
        except anthropic.NotFoundError as e:
            raise LLMError(f"Model '{self.model}' was not found on the Anthropic API.") from e
        except anthropic.RateLimitError as e:
            raise LLMError("Anthropic rate limit reached. Please retry shortly.") from e
        except anthropic.APIStatusError as e:
            raise LLMError(f"Anthropic API error ({e.status_code}).") from e
        except anthropic.APIConnectionError as e:
            raise LLMError("Could not reach the Anthropic API.") from e

    @staticmethod
    def _usage(message: Any) -> dict[str, float]:
        u = message.usage
        return {
            "input_tokens": u.input_tokens or 0,
            "output_tokens": u.output_tokens or 0,
            "cache_read_tokens": getattr(u, "cache_read_input_tokens", 0) or 0,
            "cache_write_tokens": getattr(u, "cache_creation_input_tokens", 0) or 0,
        }

    @staticmethod
    def _text(message: Any) -> str:
        if message.stop_reason == "refusal":
            raise LLMError("The model declined to answer this request.")
        return "".join(b.text for b in message.content if b.type == "text").strip()

    async def generate_json(self, system: str, prompt: str, schema: dict[str, Any]) -> LLMJson:
        message = await self._create(
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_format={"type": "json_schema", "schema": schema},
        )
        try:
            return LLMJson(json.loads(self._text(message)), self._usage(message))
        except json.JSONDecodeError as e:
            raise LLMError("The model returned invalid JSON.") from e

    async def answer(self, system: str, prompt: str, tools: list[ToolSpec], run_tool: RunTool) -> LLMAnswer:
        tool_defs = [{"name": t.name, "description": t.description, "input_schema": t.parameters} for t in tools]
        messages: list[dict[str, Any]] = [{"role": "user", "content": prompt}]
        calls: list[ToolCall] = []
        usage: dict[str, float] = {}
        system_blocks = [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]
        for _ in range(_MAX_TOOL_ROUNDS):
            message = await self._create(system=system_blocks, messages=messages, tools=tool_defs)
            add_usage(usage, self._usage(message))
            if message.stop_reason != "tool_use":
                return LLMAnswer(self._text(message), calls, usage)
            messages.append({"role": "assistant", "content": message.content})
            results = []
            for block in message.content:
                if block.type == "tool_use":
                    output = await run_tool(block.name, dict(block.input))
                    calls.append(ToolCall(block.name, dict(block.input), output))
                    results.append({"type": "tool_result", "tool_use_id": block.id, "content": output})
            messages.append({"role": "user", "content": results})
        raise LLMError("The model used too many calculation steps.")
