import pytest

from billreader import settings as runtime_settings
from billreader.config import Settings
from billreader.errors import InvalidSettingsError, LLMError
from billreader.llm.base import PROVIDERS, ensure_served, validate_choice
from billreader.storage import Store

ALLOWED = {"claude-haiku-4-5", "gemini-3.5-flash-lite", "gemini-3.1-flash-lite"}


def test_only_allowed_models_are_offered():
    assert {m for p in PROVIDERS.values() for m in p.models} <= ALLOWED


@pytest.mark.parametrize(
    ("provider", "model"),
    [("anthropic", "claude-opus-5-5"), ("anthropic", "claude-haiku-5-5"), ("claude_code", "opus"), ("gemini", "gemini-2.5-pro"), ("gemini", "gemini-3.6-flash")],
)
def test_disallowed_models_are_refused(provider, model):
    with pytest.raises(InvalidSettingsError, match="not allowed"):
        validate_choice(provider, model, "medium")


def test_answers_from_a_rerouted_model_are_discarded():
    ensure_served("anthropic", "claude-haiku-4-5-20251001")
    ensure_served("gemini", "gemini-3.1-flash-lite")
    with pytest.raises(LLMError, match="not an allowed model"):
        ensure_served("gemini", "gemini-3.6-flash")
    with pytest.raises(LLMError):
        ensure_served("claude_code", "claude-haiku-5-5")


def test_stored_disallowed_model_falls_back_to_an_allowed_one(tmp_path):
    store = Store(tmp_path / "db.sqlite", tmp_path / "uploads")
    store.put_settings({"provider": "claude_code", "model": "opus", "effort": "medium", "extraction_mode": "local"})
    env = Settings(_env_file=None, model_provider="claude_code", model_name="sonnet")
    current = runtime_settings.load(store, env)
    assert current.provider == "claude_code" and current.model == "claude-haiku-4-5"
