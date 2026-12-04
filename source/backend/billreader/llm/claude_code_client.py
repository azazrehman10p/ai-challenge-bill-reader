import json
import tempfile
from collections.abc import AsyncIterator
from typing import Any

from claude_agent_sdk import (
    ClaudeAgentOptions,
    ClaudeSDKError,
    CLINotFoundError,
    ResultMessage,
    create_sdk_mcp_server,
    query,
    tool,
)

from ..config import Settings
from ..errors import LLMError, LLMNotConfiguredError
from .base import LLMAnswer, RunTool, ToolCall, ToolSpec

_SERVER = "bill"


async def _prompt_stream(prompt: str) -> AsyncIterator[dict[str, Any]]:
    yield {"type": "user", "message": {"role": "user", "content": prompt}}


class ClaudeCodeClient:
    provider = "claude_code"

    def __init__(self, model: str, effort: str, settings: Settings):
        self.model = model
        self.effort = effort
        self._workdir = tempfile.gettempdir()

    def _options(self, system: str, **kwargs: Any) -> ClaudeAgentOptions:
        return ClaudeAgentOptions(
            system_prompt=system,
            model=self.model,
            effort=self.effort,
            tools=[],
            setting_sources=[],
            permission_mode="dontAsk",
            cwd=self._workdir,
            **kwargs,
        )

    async def _run(self, prompt: str, options: ClaudeAgentOptions) -> ResultMessage:
        result: ResultMessage | None = None
        try:
            async for message in query(prompt=_prompt_stream(prompt), options=options):
                if isinstance(message, ResultMessage):
                    result = message
        except CLINotFoundError as e:
            raise LLMNotConfiguredError("Claude Code is not installed or not on PATH.") from e
        except ClaudeSDKError as e:
            raise LLMError(f"Claude Code failed: {e}") from e
        if result is None or result.is_error:
            raise LLMError("Claude Code returned an error. Check that you are signed in (`claude` → /login).")
        return result

    async def generate_json(self, system: str, prompt: str, schema: dict[str, Any]) -> dict[str, Any]:
        result = await self._run(
            prompt, self._options(system, max_turns=2, output_format={"type": "json_schema", "schema": schema})
        )
        if isinstance(result.structured_output, dict):
            return result.structured_output
        try:
            return json.loads(result.result or "")
        except json.JSONDecodeError as e:
            raise LLMError("The model returned invalid JSON.") from e

    async def answer(self, system: str, prompt: str, tools: list[ToolSpec], run_tool: RunTool) -> LLMAnswer:
        calls: list[ToolCall] = []

        def make(spec: ToolSpec):
            @tool(spec.name, spec.description, spec.parameters)
            async def handler(args: dict[str, Any]) -> dict[str, Any]:
                output = await run_tool(spec.name, args)
                calls.append(ToolCall(spec.name, args, output))
                return {"content": [{"type": "text", "text": output}]}

            return handler

        server = create_sdk_mcp_server(_SERVER, tools=[make(t) for t in tools])
        options = self._options(
            system,
            max_turns=8,
            mcp_servers={_SERVER: server},
            allowed_tools=[f"mcp__{_SERVER}__{t.name}" for t in tools],
        )
        result = await self._run(prompt, options)
        usage = result.usage or {}
        return LLMAnswer(
            (result.result or "").strip(),
            calls,
            {"input_tokens": usage.get("input_tokens", 0), "output_tokens": usage.get("output_tokens", 0)},
        )
