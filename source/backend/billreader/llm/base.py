import logging
import re
import shutil
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..config import Settings
from ..errors import InvalidSettingsError, LLMNotConfiguredError

log = logging.getLogger(__name__)
_NOT_TEXT_MODELS = re.compile(r"tts|image|embedding|audio|live|robotics|aqa", re.I)


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]


@dataclass
class ToolCall:
    name: str
    arguments: dict[str, Any]
    result: str


USAGE_KEYS = ("input_tokens", "output_tokens", "cache_read_tokens", "cache_write_tokens", "cost_usd")


def add_usage(total: dict[str, float], part: dict[str, float]) -> dict[str, float]:
    for key in USAGE_KEYS:
        if part.get(key):
            total[key] = total.get(key, 0) + part[key]
    return total


@dataclass
class LLMAnswer:
    text: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    usage: dict[str, float] = field(default_factory=dict)


@dataclass
class LLMJson:
    data: dict[str, Any]
    usage: dict[str, float] = field(default_factory=dict)


RunTool = Callable[[str, dict[str, Any]], Awaitable[str]]


class LLMClient(Protocol):
    provider: str
    model: str

    async def generate_json(self, system: str, prompt: str, schema: dict[str, Any]) -> LLMJson: ...

    async def answer(self, system: str, prompt: str, tools: list[ToolSpec], run_tool: RunTool) -> LLMAnswer: ...


@dataclass(frozen=True)
class ProviderInfo:
    id: str
    label: str
    models: tuple[str, ...]
    supports_effort: bool
    requirement: str


PROVIDERS: dict[str, ProviderInfo] = {
    "anthropic": ProviderInfo(
        "anthropic",
        "Claude API (Anthropic)",
        ("claude-opus-5-5", "claude-sonnet-5-5", "claude-haiku-5-5", "claude-fable-5-2"),
        True,
        "Set ANTHROPIC_API_KEY in the backend .env file.",
    ),
    "gemini": ProviderInfo(
        "gemini",
        "Google Gemini API",
        ("gemini-2.5-flash", "gemini-2.5-pro", "gemini-2.5-flash-lite"),
        False,
        "Set GEMINI_API_KEY in the backend .env file.",
    ),
    "claude_code": ProviderInfo(
        "claude_code",
        "Claude Code (local login)",
        ("sonnet", "opus", "haiku"),
        True,
        "Install Claude Code and sign in (the `claude` command must be on PATH).",
    ),
}
EFFORTS = ("low", "medium", "high")


def is_configured(provider: str, settings: Settings) -> bool:
    match provider:
        case "anthropic":
            return bool(settings.anthropic_api_key)
        case "gemini":
            return bool(settings.gemini_api_key)
        case "claude_code":
            return shutil.which("claude") is not None
    return False


async def available_models(provider: str, settings: Settings) -> tuple[list[str], bool]:
    if provider not in PROVIDERS:
        raise InvalidSettingsError(f"Unknown provider '{provider}'.")
    suggested = list(PROVIDERS[provider].models)
    if provider == "claude_code" or not is_configured(provider, settings):
        return suggested, False
    try:
        if provider == "anthropic":
            import anthropic

            client = anthropic.AsyncAnthropic(api_key=settings.anthropic_api_key, timeout=15, max_retries=1)
            models = [m.id async for m in client.models.list(limit=100)]
        else:
            from google import genai

            client = genai.Client(api_key=settings.gemini_api_key)
            models = [
                m.name.removeprefix("models/")
                async for m in await client.aio.models.list()
                if m.name and "generateContent" in (m.supported_actions or []) and "gemini" in m.name
                and not _NOT_TEXT_MODELS.search(m.name)
            ]
    except Exception as e:
        log.warning("Could not list %s models, using suggestions: %s", provider, e)
        return suggested, False
    return (models, True) if models else (suggested, False)


def validate_choice(provider: str, model: str, effort: str) -> None:
    if provider not in PROVIDERS:
        raise InvalidSettingsError(f"Unknown provider '{provider}'.")
    if not model.strip():
        raise InvalidSettingsError("Model name is required.")
    if effort not in EFFORTS:
        raise InvalidSettingsError(f"Effort must be one of {', '.join(EFFORTS)}.")


def get_client(provider: str, model: str, effort: str, settings: Settings) -> LLMClient:
    validate_choice(provider, model, effort)
    if not is_configured(provider, settings):
        raise LLMNotConfiguredError(
            f"The {PROVIDERS[provider].label} provider is not configured. {PROVIDERS[provider].requirement}"
        )
    match provider:
        case "anthropic":
            from .anthropic_client import AnthropicClient

            return AnthropicClient(model, effort, settings)
        case "gemini":
            from .gemini_client import GeminiClient

            return GeminiClient(model, settings)
        case _:
            from .claude_code_client import ClaudeCodeClient

            return ClaudeCodeClient(model, effort, settings)
