"""MCP server exposing the `decide` tool."""

from __future__ import annotations

import logging
import os
from typing import Annotated, Any

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field, ValidationError

from .client import DecisionError
from .client import decide as run_decide
from .config import Config, ConfigError, load_config
from .models import DecideRequest, Question

INSTRUCTIONS = """\
Use `decide` for quick, cheap judgments that need no written output: choosing \
the next step from a known set of options (e.g. a workflow's possible \
transitions), estimating whether a claim is true given evidence, or rating \
something on an ordered scale. Batch every question about the same evidence \
into one call.

Do not use it when the answer needs explanation, generated content, \
multi-step reasoning, or information not present in the evidence. Put all \
facts the decision depends on into `evidence`; the decision model sees \
nothing else.

Treat answers as probabilities. If they are uncertain (the top choice's or \
top level's probability below 0.6, or a predicate between 0.35 and 0.65), \
fall back to your own judgment or ask the user.

Data sent goes to the configured decision provider; don't include secrets.\
"""

TOOL_DESCRIPTION = """\
Answer typed questions about some evidence with a fast decision model. \
Returns probabilities, not text. Batch all questions about the same evidence \
into one call.

Question types:
- predicate: yes/no. Returns `probability` that the condition holds.
  e.g. {"name": "ready_to_merge", "type": "predicate", \
"instructions": "Do the facts show that all required checks passed?"}
- choice: pick one option. Returns `choice`, `probabilities` per option and \
`confidence`.
  e.g. {"name": "next_state", "type": "choice", "instructions": "Which state \
should the workflow move to next?", "choices": [{"value": "review", \
"description": "A human must look at it."}, {"value": "approve"}, \
{"value": "reject"}, {"value": "other", "description": "None of the above fits."}]}
- score: place it on an ordered scale. Returns `label` (most likely level), \
`score` (probability-weighted 0-based level index), `probabilities` per level \
and `confidence`.
  e.g. {"name": "urgency", "type": "score", "instructions": "How urgent is \
this issue?", "levels": [{"label": "low"}, {"label": "medium"}, {"label": "high"}]}

Writing good questions:
- `instructions` is one specific question or condition.
- Choices are mutually exclusive and cover every case; add an "other" or \
"none" choice when the set may be incomplete. Give each a one-line \
description when the value alone is ambiguous.
- Levels are ordered from low to high (2-10 of them).
- `name` is unique per call (letters, digits, _ or -); answers are keyed by it.

`evidence` is plain text or a JSON object with everything the decision \
depends on.\
"""

CONFIG: Config | ConfigError | None = None

# WARNING keeps the SDK from logging tool-error text and httpx from logging every request.
mcp = MCPServer("decisions", instructions=INSTRUCTIONS, log_level="WARNING")
logging.getLogger("httpx").setLevel(logging.WARNING)


def _describe(exc: ValidationError) -> str:
    """Validation problems by location only; never echo the caller's values."""
    parts = [
        f"{'.'.join(str(x) for x in err['loc']) or 'request'}: {err['msg']}"
        for err in exc.errors(include_input=False, include_url=False)
    ]
    return "; ".join(parts)


def current_config() -> Config:
    global CONFIG
    if CONFIG is None:
        try:
            CONFIG = load_config(os.environ)
        except ConfigError as exc:
            CONFIG = exc
    if isinstance(CONFIG, ConfigError):
        raise ToolError(f"decisions server is not configured: {CONFIG}")
    return CONFIG


@mcp.tool(description=TOOL_DESCRIPTION)
async def decide(
    evidence: Annotated[str | dict[str, Any], Field(description="Plain text or a JSON object with every fact the decision depends on.")],
    questions: Annotated[list[Question], Field(description="1-400 questions about the evidence.")],
) -> dict[str, Any]:
    config = current_config()
    try:
        req = DecideRequest(evidence=evidence, questions=questions)
    except ValidationError as exc:
        raise ToolError(f"invalid request: {_describe(exc)}") from exc
    try:
        return await run_decide(config, req)
    except DecisionError as exc:
        raise ToolError(str(exc)) from None


def main() -> None:
    # Load config at startup; a bad config is reported by the tool instead of crashing the server.
    try:
        current_config()
    except ToolError:
        pass
    mcp.run()
