"""Shared LLM provider and model choices for forms and admin."""

from apps.agents.openai_catalog import OPENAI_MODELS

OLLAMA_MODELS = [
    ("gpt-oss:20b", "gpt-oss:20b"),
    ("qwen3", "qwen3"),
    ("mistral-small3.2", "mistral-small3.2"),
    ("qwen3-coder", "qwen3-coder"),
]

ASSISTANT_PROVIDER_INHERIT = ("", "Same as default provider")
