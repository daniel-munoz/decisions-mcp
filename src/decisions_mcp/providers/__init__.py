"""Provider translators. Each module exposes `build_request` and `parse_response`."""

from __future__ import annotations

import importlib
from types import ModuleType


class ResponseShapeError(Exception):
    """The provider's response did not match the expected shape. Never carries the body."""


def get_provider(name: str) -> ModuleType:
    if name not in ("openai", "jev"):
        raise ValueError(f"unknown provider {name!r}")
    return importlib.import_module(f"{__name__}.{name}")
