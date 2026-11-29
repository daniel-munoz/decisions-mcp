# Decisions MCP server — design

Date: 2026-11-29

## Intent

Give Claude Code a cheap, fast way to make decisions that need no text
generation, by calling a "decision model" API instead of reasoning in prose.
Typical uses:

- **Workflow transitions:** given the current situation, pick the next state
  from a known set of possible transitions.
- **Fact likelihood:** given some facts, estimate how likely a claim is true.
- **Rating:** place something on an ordered scale (urgency, severity, risk).

Decision APIs return typed answers with calibrated probabilities, bill input
tokens only, and are much faster than chat completions. The value is
calibrated probabilities Claude (or a workflow) can threshold on, many
questions answered in one cheap call, and consistent decisions across runs.

**Why two providers:** the author's company restricts data leaving its
network. Work use must go through the internal LLM gateway
(`https://llm-gateway.internal.example/v1/decisions`, OpenAI Decisions
format, stays inside the VPN). Personal use may go to OpenAI directly or to
TypeSafe's Jev (not yet approved at work). So provider, base URL, API key and
model are all configurable per installation.

## Goals

- One MCP tool, `decide`, that Claude Code can use **on its own judgment**:
  it decides when a decision fits and composes its own questions and options.
- Two backends behind the same tool: OpenAI Decisions format and Jev format.
- Configuration only through environment variables set in the MCP server
  config (`env` block), which the author never commits.
- Clear guidance (server instructions + tool description) so Claude knows
  when the tool fits, how to write good questions/options, and how to treat
  low-confidence answers.

## Non-goals (for now)

- Images, Jev's `box` question type, audio, files.
- Prompt caching controls (`prompt_cache_key`, breakpoints).
- Multi-turn conversation `input` (message arrays with assistant/tool items).
- Streaming (neither API supports it).
- Calling more than one provider per server instance, or comparing providers.
- Reducing Claude's own token usage (the call itself costs Claude tokens).

## Anti-goals (failure even if it "works")

- **Data going anywhere other than the configured base URL.** No fallback to
  another provider or default URL when the configured one fails. If config is
  missing or invalid, the tool returns an error; it never guesses an endpoint
  that could leave the VPN. The base URL is always required and has no
  default (decided by the author), so a config missing it can't silently
  send work data to the public OpenAI API.
- Logging evidence, questions, answers, or the API key (to stderr, files, or
  error messages). Error messages may include HTTP status and the provider's
  error message, never the request body or headers.
- A tool so loosely described that Claude uses it for things needing reasoning
  or generated content.

## Constraints

- Python ≥ 3.11, packaged with `uv` (`pyproject.toml`, console entry point
  `decisions-mcp`), runnable via `uv run` / `uvx --from <path>`.
- Official MCP Python SDK (`mcp`, FastMCP), stdio transport.
- `httpx` (async) for HTTP, `pydantic` v2 for request/response models.
- Tests: `pytest` + `respx` (or `httpx.MockTransport`); no network in tests.

## Approaches considered

1. **One `decide` tool with a mixed list of questions — chosen.** Mirrors both
   APIs, lets Claude batch every question about one situation into one call.
2. Three tools (`is_true`, `choose`, `rate`): simpler per call, but one
   question per call → more round trips and cost.
3. Both: more surface; overlapping tools make Claude hesitate.

Language: TypeScript, Python and Go were considered. **Python chosen** — the
core of the server is translating one question shape into two wire formats,
which pydantic makes short and testable.

## Configuration (env vars)

| Var | Required | Meaning |
|-----|----------|---------|
| `DECISIONS_PROVIDER` | yes | `openai` or `jev` |
| `DECISIONS_API_KEY` | yes | sent as `Authorization: Bearer <key>` |
| `DECISIONS_BASE_URL` | yes | no default, ever (e.g. `https://api.openai.com/v1`, `https://llm-gateway.internal.example/v1`, `https://openrouter.ai/api`) |
| `DECISIONS_MODEL` | no | default `gpt-6-luna` (openai) or `typesafe/jev-1.14` (jev) |
| `DECISIONS_TIMEOUT_SECONDS` | no | default 30 |

Endpoint = base URL (trailing slash stripped) + path:
- openai: `{base}/decisions` → e.g. `https://llm-gateway.internal.example/v1/decisions`
- jev: `{base}/alpha/decisions` → `https://openrouter.ai/api/alpha/decisions`, or TypeSafe's
  native `https://api.typesafe.ai/v1/systemone` given in full (same body; model `jev-latest`;
  errors as `{"detail": ...}`). Added after a live test.

Config is validated at startup; if invalid, the server still starts but
`decide` returns a clear configuration error (so Claude Code shows something
useful instead of a dead server). The tool never runs with a partially
valid config.

Example Claude Code setup (user scope, not committed):

```
claude mcp add decisions --scope user \
  -e DECISIONS_PROVIDER=openai \
  -e DECISIONS_BASE_URL=https://llm-gateway.internal.example/v1 \
  -e DECISIONS_API_KEY=... \
  -- uv run --directory /path/to/decisions decisions-mcp
```

## The `decide` tool

### Input (provider-neutral; uses OpenAI vocabulary)

```jsonc
{
  "evidence": "string" | { /* any JSON object */ },
  "questions": [
    { "name": "is_complaint", "type": "predicate",
      "instructions": "Is this a customer complaint?" },
    { "name": "next_state", "type": "choice",
      "instructions": "Which state should the workflow move to?",
      "choices": [ { "value": "review", "description": "Needs human review." },
                   { "value": "approve" }, { "value": "reject" } ] },
    { "name": "urgency", "type": "score",
      "instructions": "How urgent is it?",
      "levels": [ { "label": "low" }, { "label": "medium" }, { "label": "high" } ] }
  ]
}
```

Validation (before any HTTP call, returned as a tool error):
- 1–400 questions; `name` unique, matching `^[A-Za-z0-9_-]{1,64}$`.
- `choice`: ≥ 2 choices, unique `value`s.
- `score`: 2–10 levels, ordered low → high, unique labels.
- `predicate`: no choices/levels.

### Output (provider-neutral, same for both backends)

```jsonc
{
  "provider": "openai", "model": "gpt-6-luna",
  "answers": {
    "is_complaint": { "type": "predicate", "probability": 0.97 },
    "next_state":   { "type": "choice", "choice": "review", "confidence": 0.81,
                      "probabilities": { "review": 0.86, "approve": 0.09, "reject": 0.05 } },
    "urgency":      { "type": "score", "score": 1.7, "label": "high", "confidence": 0.6,
                      "probabilities": { "low": 0.05, "medium": 0.2, "high": 0.75 } },
    "some_q":       { "type": "refusal" }
  },
  "usage": { "input_tokens": 162 }
}
```

- Answers keyed by question name (easier for Claude than an array).
- `score.label` = the most probable level (builder's call: argmax).
- `score.score` passed through (probability-weighted level index, 0-based).
- Returned as the tool's structured JSON content.

### Field sources

Both backends return `confidence` (choice, score) and `score` (probability-
weighted 0-based level index) themselves; the server passes them through and
does not compute them. If a backend omits one, the field is omitted from that
answer (not null, not computed). Numbers in the output example are
illustrative only.

### Translation: OpenAI Decisions (`POST {base}/decisions`)

Reference: https://developers.openai.com/api/docs/guides/decisions (the
builder should read it; summary: `model`, `input`, `questions[]` with
`name`/`type`/`instructions`/`choices[{value,description}]`/`levels[{label,description}]`;
response `answers[]` with `type`/`name` plus `probability` (predicate),
`choice`/`probabilities[{value,probability}]`/`confidence` (choice),
`score`/`probabilities[{value,label,probability}]`/`confidence` (score), or
`type: "refusal"`; top-level `usage.input_tokens`). Error bodies are assumed
to be the standard OpenAI envelope `{"error": {"message": ...}}`; fall back to
the HTTP status text otherwise.

The internal gateway uses the same format and auth as OpenAI. The author's
company-provided example (used for fixtures and the smoke script):

```
curl https://llm-gateway.internal.example/v1/decisions \
  -H "Authorization: Bearer $LLM_GATEWAY_API_KEY" -H 'Content-Type: application/json' \
  -d '{
    "model": "gpt-6-luna",
    "input": "My card was charged twice for one transfer and nobody answers.",
    "questions": [
      {"name": "is_complaint", "type": "predicate", "instructions": "Is this a customer complaint?"},
      {"name": "topic", "type": "choice", "instructions": "What is it about?",
       "choices": [{"value": "billing"}, {"value": "delivery"}, {"value": "account"}]},
      {"name": "urgency", "type": "score", "instructions": "How urgent is it?",
       "levels": [{"label": "low"}, {"label": "medium"}, {"label": "high"}]}
    ]
  }'
```

- Request: `{ model, input, questions }`. Questions pass through as-is.
  - string evidence → `input: "<string>"`.
  - object evidence → `input: "<JSON text of the object>"`. (Originally an
    `input_json` message part; changed after a live test showed the
    LiteLLM-based internal gateway only accepts `input_text`/`input_image`
    parts. Plain JSON text works on every OpenAI-format endpoint.)
- Response: `answers[]` → keyed by `name`; predicate `probability`;
  choice `probabilities[{value, probability}]` → map; score
  `probabilities[{value, label, probability}]` → map by label; refusal kept.

### Translation: Jev via OpenRouter (`POST {base}/alpha/decisions`)

- Request: `{ model, state, questions: { <name>: {...} } }`.
  - string evidence → `state: { "text": "<string>" }`; object → `state: <obj>`
    (builder: verify against OpenRouter API reference whether a bare string
    `state` is accepted; prefer it if so).
  - `predicate` → `{ type: "noul", instructions }` (no criteria).
  - `choice` → `{ type: "choice", instructions, criteria: { <value>: <description or ""> } }`.
  - `score` → `{ type: "score", instructions, criteria: [<label>, ...] }`; if
    any level has a description, fold descriptions into the label list only if
    the API accepts `{label, description}` objects (verify), else append them
    to `instructions` as "Levels: low = …; medium = …".
- Response: `answers` map; `noul` value → `probability`; choice
  `probabilities` map passes through; score `probabilities` index map +
  `legend` → map by label; unknown answer types → `{ type: "refusal" }`-like
  `{ type: "<type>", raw: … }` passthrough (builder's call).
- `usage.input_tokens` passed through; `cost` included if present.

The Jev wire format was gathered from OpenRouter and Portkey docs, not an
official TypeSafe spec; the builder must check it against
https://openrouter.ai/docs/api/api-reference/alphadecisions/submit-a-decisions-request.md
and adjust the translator. Jev is not usable at work yet, so OpenAI-format
correctness is the priority.

### Errors

- Non-2xx: tool error with `"<provider> returned <status>: <provider error message>"`.
- Timeout / connection error: tool error naming the host (not the full URL query or body).
- Malformed response: tool error "unexpected response shape" (no body dump).

## Guidance for Claude

**Server `instructions`** (shown to Claude Code at startup), roughly:

> Use `decide` for quick, cheap judgments that need no written output:
> choosing the next step from a known set of options, estimating whether a
> claim is true given evidence, or rating something on an ordered scale.
> Batch every question about the same evidence into one call. Do not use it
> when the answer needs explanation, generated content, multi-step reasoning,
> or information not present in the evidence. Put all facts the decision
> depends on into `evidence`; the decision model sees nothing else. Treat
> answers as probabilities: if they are uncertain (the top choice's or top
> level's probability below 0.6, or a predicate between 0.35 and 0.65), fall back to your own judgment or ask the
> user. Data sent goes to the configured provider; don't include secrets.

**Tool description** covers: the three question types with one example each
(drawn from workflow transitions and fact likelihood), how to write options
(mutually exclusive, cover the space — include an "other"/"none" choice when
the set may be incomplete — one-line descriptions), levels ordered low→high,
and that `instructions` should be a single, specific question.

## Testing

- Unit tests for each translator against the documented examples (request
  body built, response parsed), including refusals and validation errors.
- Config tests (missing provider/key, defaults per provider, trailing slash).
- Test that errors never include the API key or evidence.
- A manual smoke script (`scripts/smoke.py`) that runs the curl-example
  questions against the configured provider.

## README

Setup with `uv`, the `claude mcp add` example above, env var table, the two
provider formats, and a note that data goes only to the configured base URL.

## Left to the builder

Module layout, exact pydantic model structure, wording of the tool
description and instructions (within the guidance above), how unknown Jev
answer types are surfaced, and test fixture organisation.
