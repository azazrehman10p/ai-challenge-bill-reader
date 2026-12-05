import json
from typing import Any

from google import genai
from google.genai import errors, types

from ..config import Settings
from ..errors import LLMError
from .base import LLMAnswer, RunTool, ToolCall, ToolSpec, ensure_served

_MAX_TOOL_ROUNDS = 6


class GeminiClient:
    provider = "gemini"

    def __init__(self, model: str, settings: Settings):
        self.model = model
        self._client = genai.Client(
            api_key=settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=int(settings.llm_timeout_s * 1000)),
        )

    async def _generate(self, contents: list[Any], config: types.GenerateContentConfig) -> types.GenerateContentResponse:
        try:
            response = await self._client.aio.models.generate_content(model=self.model, contents=contents, config=config)
        except errors.ClientError as e:
            if e.code in (401, 403):
                raise LLMError("The Gemini API key was rejected.") from e
            if e.code == 404:
                raise LLMError(f"Model '{self.model}' was not found on the Gemini API.") from e
            if e.code == 429:
                raise LLMError("Gemini rate limit reached. Please retry shortly.") from e
            raise LLMError(f"Gemini API error ({e.code}).") from e
        except errors.APIError as e:
            raise LLMError(f"Gemini API error ({e.code}).") from e
        ensure_served(self.provider, response.model_version)
        return response

    @staticmethod
    def _usage(response: Any) -> dict[str, float]:
        m = response.usage_metadata
        if not m:
            return {}
        cached = m.cached_content_token_count or 0
        return {
            "input_tokens": (m.prompt_token_count or 0) - cached,
            "output_tokens": (m.candidates_token_count or 0) + (m.thoughts_token_count or 0),
            "cache_read_tokens": cached,
        }

    async def generate_json(self, system: str, prompt: str, schema: dict[str, Any]) -> LLMJson:
        config = types.GenerateContentConfig(
            system_instruction=system, response_mime_type="application/json", response_json_schema=schema
        )
        response = await self._generate([prompt], config)
        try:
            return LLMJson(json.loads(response.text or ""), self._usage(response))
        except json.JSONDecodeError as e:
            raise LLMError("The model returned invalid JSON.") from e

    async def answer(self, system: str, prompt: str, tools: list[ToolSpec], run_tool: RunTool) -> LLMAnswer:
        config = types.GenerateContentConfig(
            system_instruction=system,
            tools=[
                types.Tool(
                    function_declarations=[
                        types.FunctionDeclaration(name=t.name, description=t.description, parameters_json_schema=t.parameters)
                        for t in tools
                    ]
                )
            ],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
        )
        contents: list[Any] = [types.Content(role="user", parts=[types.Part.from_text(text=prompt)])]
        calls: list[ToolCall] = []
        usage: dict[str, float] = {}
        for _ in range(_MAX_TOOL_ROUNDS):
            response = await self._generate(contents, config)
            add_usage(usage, self._usage(response))
            if not response.function_calls:
                if not response.text:
                    raise LLMError("The model returned an empty answer.")
                return LLMAnswer(response.text.strip(), calls, usage)
            contents.append(response.candidates[0].content)
            parts = []
            for fc in response.function_calls:
                args = dict(fc.args or {})
                output = await run_tool(fc.name, args)
                calls.append(ToolCall(fc.name, args, output))
                parts.append(types.Part.from_function_response(name=fc.name, response={"result": output}, id=fc.id))
            contents.append(types.Content(role="user", parts=parts))
        raise LLMError("The model used too many calculation steps.")
