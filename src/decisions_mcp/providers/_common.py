"""Helpers shared by provider translators."""

from __future__ import annotations

from typing import Any

from . import ResponseShapeError
from ..models import DecideRequest


def score_answer(score: Any, confidence: Any, probabilities: dict[str, float]) -> dict[str, Any]:
    answer: dict[str, Any] = {"type": "score"}
    if score is not None:
        answer["score"] = score
    if probabilities:
        answer["label"] = max(probabilities, key=lambda k: probabilities[k])
    if confidence is not None:
        answer["confidence"] = confidence
    answer["probabilities"] = probabilities
    return answer


def choice_answer(choice: Any, confidence: Any, probabilities: dict[str, float]) -> dict[str, Any]:
    answer: dict[str, Any] = {"type": "choice", "choice": choice}
    if confidence is not None:
        answer["confidence"] = confidence
    answer["probabilities"] = probabilities
    return answer


def numeric_usage(usage: Any) -> dict[str, Any]:
    if not isinstance(usage, dict):
        return {}
    return {k: v for k, v in usage.items() if isinstance(v, (int, float)) and not isinstance(v, bool)}


def require_all_answered(answers: dict[str, Any], req: DecideRequest) -> None:
    missing = [q.name for q in req.questions if q.name not in answers]
    if missing:
        raise ResponseShapeError(f"provider returned no answer for: {', '.join(missing)}")
