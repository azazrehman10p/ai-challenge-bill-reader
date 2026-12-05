import shutil
from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from typing import Any, Protocol

from ..config import Settings
from ..errors import InvalidSettingsError, LLMError, LLMNotConfiguredError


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
        ("claude-haiku-4-5",),
        False,
        "Set ANTHROPIC_API_KEY in the backend .env file.",
    ),
    "gemini": ProviderInfo(
        "gemini",
        "Google Gemini API",
        ("gemini-3.5-flash-lite", "gemini-3.1-flash-lite"),
        False,
        "Set GEMINI_API_KEY in the backend .env file.",
    ),
    "claude_code": ProviderInfo(
        "claude_code",
        "Claude Code (local login)",
        ("claude-haiku-4-5",),
        False,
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


def available_models(provider: str) -> list[str]:
    if provider not in PROVIDERS:
        raise InvalidSettingsError(f"Unknown provider '{provider}'.")
    return list(PROVIDERS[provider].models)


def is_allowed(provider: str, model: str) -> bool:
    return any(model == m or model.startswith(f"{m}-") for m in PROVIDERS[provider].models)


def ensure_served(provider: str, served: str | None) -> None:
    if served and not is_allowed(provider, served):
        raise LLMError(f"The provider answered with '{served}', which is not an allowed model, so the answer was discarded.")


def validate_choice(provider: str, model: str, effort: str) -> None:
    if provider not in PROVIDERS:
        raise InvalidSettingsError(f"Unknown provider '{provider}'.")
    if not is_allowed(provider, model):
        allowed = ", ".join(PROVIDERS[provider].models)
        raise InvalidSettingsError(f"Model '{model}' is not allowed for {PROVIDERS[provider].label}. Allowed: {allowed}.")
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

            return AnthropicClient(model, settings)
        case "gemini":
            from .gemini_client import GeminiClient

            return GeminiClient(model, settings)
        case _:
            from .claude_code_client import ClaudeCodeClient

            return ClaudeCodeClient(model, settings)
