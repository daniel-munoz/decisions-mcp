"""TypeSafe Jev format: native (POST https://api.typesafe.ai/v1/systemone) or via
OpenRouter (POST {base}/alpha/decisions). Both use the same body; verified live
against the native API on 2026-11-29 (model jev-latest -> jev-1.14.0).

Verified 2026-11-29 against
https://openrouter.ai/docs/api/api-reference/alphadecisions/submit-a-decisions-request.md:
- `model`, `state`, `questions` are required; `state` may be a string, object or array.
- `questions` is a map keyed by question id.
- `noul` (yes/no): `criteria` optional (omitted here).
- `choice`: `criteria` required, map of label -> description.
- `score`: `criteria` required, ordered array (strings used here; level
  descriptions are folded into `instructions` because object items have no
  documented shape).
- Answers are keyed by question id: noul -> `noul`; choice -> `choice`,
  optional `probabilities` and `confidence`; score -> `score`,
  `probabilities` keyed by level index, optional `legend`/`confidence`;
  `refusal` and `box` also exist.
"""

from __future__ import annotations

from typing import Any

from . import ResponseShapeError
from ._common import choice_answer, numeric_usage, require_all_answered, score_answer
from ..models import ChoiceQuestion, DecideRequest, PredicateQuestion, ScoreQuestion


def _question(q: PredicateQuestion | ChoiceQuestion | ScoreQuestion) -> dict[str, Any]:
    if isinstance(q, PredicateQuestion):
        return {"type": "noul", "instructions": q.instructions}
    if isinstance(q, ChoiceQuestion):
        return {"type": "choice", "instructions": q.instructions,
                "criteria": {c.value: c.description or "" for c in q.choices}}
    instructions = q.instructions
    described = [f"{lv.label} = {lv.description}" for lv in q.levels if lv.description]
    if described:
        instructions = f"{instructions}\nLevels: {'; '.join(described)}"
    return {"type": "score", "instructions": instructions, "criteria": [lv.label for lv in q.levels]}


def build_request(req: DecideRequest, model: str) -> dict[str, Any]:
    return {
        "model": model,
        "state": req.evidence,
        "questions": {q.name: _question(q) for q in req.questions},
    }


def _score_probabilities(raw: dict[str, Any], q: ScoreQuestion) -> dict[str, float]:
    """Jev keys score probabilities by 0-based level index, in the order we sent the levels."""
    labels = [lv.label for lv in q.levels]
    out: dict[str, float] = {}
    for key, p in (raw.get("probabilities") or {}).items():
        index = int(key)
        if not 0 <= index < len(labels):
            raise ResponseShapeError("unexpected response shape")
        out[labels[index]] = p
    return out


def _answer(raw: dict[str, Any], q: Any) -> dict[str, Any]:
    kind = raw["type"]
    if kind == "noul" and isinstance(q, PredicateQuestion):
        return {"type": "predicate", "probability": raw["noul"]}
    if kind == "choice" and isinstance(q, ChoiceQuestion):
        return choice_answer(raw["choice"], raw.get("confidence"), dict(raw.get("probabilities") or {}))
    if kind == "score" and isinstance(q, ScoreQuestion):
        return score_answer(raw.get("score"), raw.get("confidence"), _score_probabilities(raw, q))
    return {"type": "refusal"}


def parse_response(body: dict[str, Any], req: DecideRequest) -> dict[str, Any]:
    by_name = {q.name: q for q in req.questions}
    try:
        answers = {name: _answer(raw, by_name.get(name)) for name, raw in body["answers"].items()}
    except (KeyError, TypeError, AttributeError, ValueError, IndexError) as exc:
        raise ResponseShapeError("unexpected response shape") from exc
    require_all_answered(answers, req)
    return {"answers": answers, "usage": numeric_usage(body.get("usage"))}
