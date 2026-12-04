from pydantic import BaseModel

from .config import ExtractionMode, Settings
from .errors import InvalidSettingsError
from .llm.base import PROVIDERS, is_configured, validate_choice
from .storage import Store


class RuntimeSettings(BaseModel):
    provider: str
    model: str
    effort: str
    extraction_mode: ExtractionMode


def load(store: Store, env: Settings) -> RuntimeSettings:
    data = store.get_settings()
    if data is None:
        current = RuntimeSettings(
            provider=env.model_provider, model=env.model_name, effort=env.llm_effort, extraction_mode=env.extraction_mode
        )
        store.put_settings(current.model_dump())
        return current
    return RuntimeSettings.model_validate(data)


def save(store: Store, env: Settings, new: RuntimeSettings) -> tuple[RuntimeSettings, str | None]:
    validate_choice(new.provider, new.model, new.effort)
    if new.extraction_mode not in ("local", "hybrid"):
        raise InvalidSettingsError("Extraction mode must be 'local' or 'hybrid'.")
    store.put_settings(new.model_dump())
    warning = None
    if not is_configured(new.provider, env):
        warning = f"{PROVIDERS[new.provider].label} is not configured yet. {PROVIDERS[new.provider].requirement}"
    return new, warning


def describe(store: Store, env: Settings) -> dict:
    current = load(store, env)
    return {
        **current.model_dump(),
        "providers": [
            {
                "id": p.id,
                "label": p.label,
                "configured": is_configured(p.id, env),
                "models": list(p.models),
                "supports_effort": p.supports_effort,
                "requirement": p.requirement,
            }
            for p in PROVIDERS.values()
        ],
        "efforts": ["low", "medium", "high"],
    }
