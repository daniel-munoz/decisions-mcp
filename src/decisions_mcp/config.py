"""Configuration loaded from environment variables.

There is deliberately no default base URL: data must only go where the user
explicitly configured it.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

Provider = Literal["openai", "jev"]

DEFAULT_MODELS: dict[str, str] = {"openai": "gpt-6-luna", "jev": "typesafe/jev-1.14"}
ENDPOINT_PATHS: dict[str, str] = {"openai": "/decisions", "jev": "/alpha/decisions"}
# Full endpoint suffixes accepted as-is in DECISIONS_BASE_URL (e.g. TypeSafe's native API).
FULL_ENDPOINT_SUFFIXES: dict[str, tuple[str, ...]] = {
    "openai": ("/decisions",),
    "jev": ("/alpha/decisions", "/v1/systemone"),
}
DEFAULT_TIMEOUT = 30.0


class ConfigError(Exception):
    """Invalid or missing configuration."""


@dataclass(frozen=True)
class Config:
    provider: Provider
    base_url: str
    api_key: str
    model: str
    timeout: float

    def endpoint(self) -> str:
        if self.base_url.endswith(FULL_ENDPOINT_SUFFIXES[self.provider]):
            return self.base_url
        return self.base_url + ENDPOINT_PATHS[self.provider]


def _required(env: Mapping[str, str], name: str) -> str:
    value = (env.get(name) or "").strip()
    if not value:
        raise ConfigError(f"{name} is required")
    return value


def load_config(env: Mapping[str, str]) -> Config:
    provider = _required(env, "DECISIONS_PROVIDER").lower()
    if provider not in ENDPOINT_PATHS:
        raise ConfigError(f"DECISIONS_PROVIDER must be one of: openai, jev (got {provider!r})")

    api_key = _required(env, "DECISIONS_API_KEY")

    base_url = _required(env, "DECISIONS_BASE_URL").rstrip("/")
    if not base_url.startswith(("http://", "https://")):
        raise ConfigError("DECISIONS_BASE_URL must start with http:// or https://")

    model = (env.get("DECISIONS_MODEL") or "").strip() or DEFAULT_MODELS[provider]

    raw_timeout = (env.get("DECISIONS_TIMEOUT_SECONDS") or "").strip()
    timeout = DEFAULT_TIMEOUT
    if raw_timeout:
        try:
            timeout = float(raw_timeout)
        except ValueError:
            timeout = -1.0
        if timeout <= 0:
            raise ConfigError("DECISIONS_TIMEOUT_SECONDS must be a positive number")

    return Config(provider=provider, base_url=base_url, api_key=api_key, model=model, timeout=timeout)  # type: ignore[arg-type]
