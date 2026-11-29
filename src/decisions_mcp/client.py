"""Send a decide request to the configured provider.

Nothing here logs the request or response. Error messages carry only the
provider name, HTTP status, the provider's own short error message, or the
host name; never the body, headers, evidence or API key.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

import httpx

from .config import Config
from .models import DecideRequest
from .providers import ResponseShapeError, get_provider

MAX_PROVIDER_MESSAGE = 300


class DecisionError(Exception):
    """The decision call failed."""


def _provider_message(response: httpx.Response) -> str:
    """The provider's own short error text: OpenAI-style `error.message` or FastAPI-style `detail`.

    For `detail` lists only location and message are used; their `input` echoes our request.
    """
    try:
        data = response.json()
    except ValueError:
        data = None
    message: Any = None
    if isinstance(data, dict):
        error, detail = data.get("error"), data.get("detail")
        if isinstance(error, dict):
            message = error.get("message")
        elif isinstance(detail, str):
            message = detail
        elif isinstance(detail, dict):
            message = detail.get("message")
        elif isinstance(detail, list):
            message = "; ".join(
                f"{'.'.join(str(x) for x in d.get('loc', []))}: {d.get('msg', '')}".lstrip(": ")
                for d in detail if isinstance(d, dict)
            )
    if isinstance(message, str) and message.strip():
        return message.strip()[:MAX_PROVIDER_MESSAGE]
    return response.reason_phrase or "error"


async def decide(config: Config, req: DecideRequest, *, client: httpx.AsyncClient | None = None) -> dict[str, Any]:
    provider = get_provider(config.provider)
    body = provider.build_request(req, config.model)
    headers = {"Authorization": f"Bearer {config.api_key}", "Content-Type": "application/json"}

    owns_client = client is None
    http = client or httpx.AsyncClient(timeout=config.timeout)
    try:
        response = await http.post(config.endpoint(), json=body, headers=headers)
    except httpx.HTTPError as exc:
        host = urlsplit(config.endpoint()).hostname
        raise DecisionError(f"could not reach {host}: {type(exc).__name__}") from None
    finally:
        if owns_client:
            await http.aclose()

    if not response.is_success:
        raise DecisionError(f"{config.provider} returned {response.status_code}: {_provider_message(response)}")

    try:
        data = response.json()
        if not isinstance(data, dict):
            raise ResponseShapeError("unexpected response shape")
        parsed = provider.parse_response(data, req)
    except ValueError:
        raise DecisionError(f"{config.provider}: unexpected response shape") from None
    except ResponseShapeError as exc:
        raise DecisionError(f"{config.provider}: {exc}") from None

    model = data.get("model") if isinstance(data.get("model"), str) else config.model
    return {"provider": config.provider, "model": model, **parsed}
