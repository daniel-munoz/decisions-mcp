"""OpenAI Decisions API format (POST {base}/decisions).

Reference: https://developers.openai.com/api/docs/guides/decisions
"""

from __future__ import annotations

from typing import Any

from . import ResponseShapeError
from ._common import choice_answer, numeric_usage, require_all_answered, score_answer
from ..models import DecideRequest


def build_request(req: DecideRequest, model: str) -> dict[str, Any]:
    if isinstance(req.evidence, str):
        input_: Any = req.evidence
    else:
        input_ = [{"role": "user", "content": [{"type": "input_json", "data": req.evidence}]}]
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
