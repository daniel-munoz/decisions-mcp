"""OpenAI Decisions API format (POST {base}/decisions).

Reference: https://developers.openai.com/api/docs/guides/decisions

Object evidence is sent as JSON text, not an `input_json` part: LiteLLM-based
gateways (verified 2026-11-29 against the internal gateway) only accept
`input_text`/`input_image` parts, and a plain string works everywhere.
"""

from __future__ import annotations

import json
from typing import Any

from . import ResponseShapeError
from ._common import choice_answer, numeric_usage, require_all_answered, score_answer
from ..models import DecideRequest


def build_request(req: DecideRequest, model: str) -> dict[str, Any]:
    input_ = req.evidence if isinstance(req.evidence, str) else json.dumps(req.evidence, ensure_ascii=False)
    return {
        "model": model,
        "input": input_,
        "questions": [q.model_dump(exclude_none=True) for q in req.questions],
    }


def _answer(raw: dict[str, Any]) -> dict[str, Any]:
    kind = raw["type"]
    if kind == "predicate":
        return {"type": "predicate", "probability": raw["probability"]}
    if kind == "choice":
        probs = {p["value"]: p["probability"] for p in raw.get("probabilities") or []}
        return choice_answer(raw["choice"], raw.get("confidence"), probs)
    if kind == "score":
        probs = {p["label"]: p["probability"] for p in raw.get("probabilities") or []}
        return score_answer(raw.get("score"), raw.get("confidence"), probs)
    return {"type": "refusal"}


def parse_response(body: dict[str, Any], req: DecideRequest) -> dict[str, Any]:
    try:
        answers = {raw["name"]: _answer(raw) for raw in body["answers"]}
    except (KeyError, TypeError, AttributeError) as exc:
        raise ResponseShapeError("unexpected response shape") from exc
    require_all_answered(answers, req)
    return {"answers": answers, "usage": numeric_usage(body.get("usage"))}
