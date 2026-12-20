"""LLM provider abstraction - Ollama and OpenAI."""
from __future__ import annotations

import os
from contextlib import contextmanager
from typing import Iterator, Optional

from strands.models.model import Model

from .llm_settings import (
    LLMSettings,
    PROVIDER_OLLAMA,
    PROVIDER_OPENAI,
    get_llm_settings_for_assistant,
    get_llm_settings_for_idea,
    get_service_llm_settings,
    llm_env,
    normalize_provider,
    validate_llm_settings,
)
from .openai_catalog import openai_chat_params


def get_provider() -> str:
    """Return active service provider (ollama|openai)."""
    return get_service_llm_settings().provider


def get_model(settings: LLMSettings | None = None) -> Model:
    """Return Strands model for given or service-wide settings."""
    cfg = settings or get_service_llm_settings()
    err = validate_llm_settings(cfg)
    if err:
        raise ValueError(err)
    if cfg.provider == PROVIDER_OPENAI:
        return _get_openai_model(cfg.openai_model_id)
    return _get_ollama_model(cfg.ollama_host, cfg.ollama_model_id)


def get_model_for_idea(idea_request, workload: str | None = None) -> Model:
    """Return model configured for a specific idea request, optionally routed by workload."""
    cfg = get_llm_settings_for_idea(idea_request)
    if workload and cfg.provider == PROVIDER_OPENAI:
        from apps.agents.model_router import route_openai_model

        routed = route_openai_model(cfg.openai_model_id, workload)
        cfg = LLMSettings(
            provider=cfg.provider,
            ollama_host=cfg.ollama_host,
            ollama_model_id=cfg.ollama_model_id,
            openai_model_id=routed,
        )
    with llm_env(cfg):
        return get_model(cfg)


def get_model_id_for_idea(idea_request, workload: str | None = None) -> str:
    """Resolved model id after optional OpenAI workload routing."""
    cfg = get_llm_settings_for_idea(idea_request)
    model_id = cfg.model_id_for_provider()
    if workload and cfg.provider == PROVIDER_OPENAI:
        from apps.agents.model_router import route_openai_model

        return route_openai_model(cfg.openai_model_id, workload)
    return model_id


def get_model_for_assistant(idea_request=None) -> Model:
    """Return model for company Assistant (service assistant_* config in admin)."""
    cfg = get_llm_settings_for_assistant(idea_request)
    if cfg.provider == PROVIDER_OPENAI:
        from apps.agents.model_router import route_openai_model

        routed = route_openai_model(cfg.openai_model_id, "assistant")
        cfg = LLMSettings(
            provider=cfg.provider,
            ollama_host=cfg.ollama_host,
            ollama_model_id=cfg.ollama_model_id,
            openai_model_id=routed,
        )
    with llm_env(cfg):
        return get_model(cfg)


@contextmanager
def idea_llm_context(idea_request) -> Iterator[LLMSettings]:
    """Context manager applying per-idea LLM env for a block of agent calls."""
    cfg = get_llm_settings_for_idea(idea_request)
    with llm_env(cfg):
        yield cfg


def validate_provider_config(provider: str | None = None) -> Optional[str]:
    """Validate provider; uses service settings if provider is None."""
    if provider is None:
        cfg = get_service_llm_settings()
    else:
        base = get_service_llm_settings()
        cfg = LLMSettings(
            provider=normalize_provider(provider),
            ollama_host=base.ollama_host,
            ollama_model_id=base.ollama_model_id,
            openai_model_id=base.openai_model_id,
        )
    return validate_llm_settings(cfg)


def _get_ollama_model(host: str, model_id: str) -> Model:
    """Create Ollama model instance."""
    try:
        from strands.models.ollama import OllamaModel
    except ImportError as e:
        raise ImportError(
            "Ollama support requires: pip install 'strands-agents[ollama]'"
        ) from e
    return OllamaModel(host=host, model_id=model_id)


def _ollama_tags_url(host: str) -> Optional[str]:
    """Build the Ollama tags URL, or None when the host is not http(s)."""
    from urllib.parse import urlparse

    parsed = urlparse(host)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    return host.rstrip("/") + "/api/tags"


def list_ollama_models(host: str, timeout_seconds: float = 2.0) -> Optional[list[str]]:
    """Return installed Ollama model names, or None when the host cannot be queried."""
    tags_url = _ollama_tags_url(host)
    if tags_url is None:
        return None
    import json
    from urllib.error import URLError
    from urllib.request import urlopen

    try:
        with urlopen(tags_url, timeout=timeout_seconds) as response:
            if not (200 <= getattr(response, "status", 200) < 300):
                return None
            payload = json.loads(response.read(1_000_000).decode("utf-8"))
    except (URLError, TimeoutError, ValueError, OSError, json.JSONDecodeError, UnicodeDecodeError):
        return None
    models = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        return None
    names: list[str] = []
    for item in models:
        if isinstance(item, dict) and item.get("name"):
            names.append(str(item["name"]))
    return names


def ollama_model_is_installed(model_id: str, installed_names: list[str]) -> bool:
    """True when model_id matches an installed Ollama tag, including :latest."""
    wanted = (model_id or "").strip()
    if not wanted:
        return False
    for name in installed_names:
        if name == wanted or name.startswith(wanted + ":"):
            return True
        if wanted.endswith(":latest") and name == wanted[: -len(":latest")]:
            return True
    return False


def ollama_is_reachable(host: str, timeout_seconds: float = 2.0) -> bool:
    """Return True when the configured Ollama host answers /api/tags."""
    return list_ollama_models(host, timeout_seconds=timeout_seconds) is not None


def get_ollama_fallback_model(idea_request) -> Optional[Model]:
    """Return an Ollama model for quota fallback, or None when Ollama cannot run."""
    cfg = get_llm_settings_for_idea(idea_request)
    fallback = LLMSettings(
        provider=PROVIDER_OLLAMA,
        ollama_host=cfg.ollama_host,
        ollama_model_id=cfg.ollama_model_id,
        openai_model_id=cfg.openai_model_id,
    )
    if validate_llm_settings(fallback):
        return None
    installed = list_ollama_models(fallback.ollama_host)
    if installed is None or not ollama_model_is_installed(fallback.ollama_model_id, installed):
        return None
    with llm_env(fallback):
        return get_model(fallback)


def is_ollama_model(model: Model) -> bool:
    """Return True if model is Ollama (local)."""
    try:
        from strands.models.ollama import OllamaModel

        return isinstance(model, OllamaModel)
    except ImportError:
        return False


def _get_openai_model(model_id: str) -> Model:
    """Create OpenAI model instance."""
    try:
        from strands.models.openai import OpenAIModel
    except ImportError as e:
        raise ImportError(
            "OpenAI support requires: pip install 'strands-agents[openai]'"
        ) from e

    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        raise ValueError(
            "OPENAI_API_KEY must be set when LLM_PROVIDER=openai. "
            "Set it in .env or export OPENAI_API_KEY=sk-..."
        )

    return OpenAIModel(
        client_args={
            "api_key": api_key,
            # Fail fast on 429 — default SDK retries hammer the same RPM window.
            "max_retries": 0,
        },
        model_id=model_id,
        params=openai_chat_params(model_id),
    )
