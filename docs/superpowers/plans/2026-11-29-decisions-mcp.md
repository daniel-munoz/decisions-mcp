# Decisions MCP Server Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A stdio MCP server exposing one `decide` tool that sends typed decision questions to either the OpenAI Decisions API format or TypeSafe Jev (via OpenRouter), configured entirely by env vars.

**Architecture:** A provider-neutral pydantic request model (OpenAI vocabulary) is validated, translated by a per-provider module (`openai.py` / `jev.py`) into that provider's wire format, POSTed with httpx, and the response translated back into one neutral output shape keyed by question name. FastMCP wires the tool, its description, and server instructions.

**Tech Stack:** Python ≥ 3.11, uv, `mcp` (FastMCP), `httpx`, `pydantic` v2, `pytest`, `pytest-asyncio`, `respx`.

**Spec:** `docs/superpowers/specs/2026-11-29-decisions-mcp-design.md`

## Global Constraints

- Python ≥ 3.11; package managed with `uv`; console entry point `decisions-mcp`; stdio transport.
- Env vars: `DECISIONS_PROVIDER` (required, `openai`|`jev`), `DECISIONS_API_KEY` (required), `DECISIONS_BASE_URL` (required, **no default ever**), `DECISIONS_MODEL` (default `gpt-6-luna` for openai, `typesafe/jev-1.14` for jev), `DECISIONS_TIMEOUT_SECONDS` (default 30).
- Endpoints: openai `{base}/decisions`; jev `{base}/alpha/decisions`. Auth `Authorization: Bearer <key>`.
- Never fall back to another provider or URL. Never log or put into error messages: evidence, questions, request body, headers, API key.
- Question limits: 1–400 questions; names unique, `^[A-Za-z0-9_-]{1,64}$`; choice ≥ 2 unique values; score 2–10 unique labels ordered low→high.
- Out of scope: images, Jev `box`, prompt caching, multi-turn input, streaming.
- No network in tests.

## Review Focus

1. **Base URL pasted with the endpoint path** (e.g. `https://llm-gateway.internal.example/v1/decisions` copied from the curl example) → use it as-is instead of producing `/decisions/decisions`. Test in Task 1.
2. **Non-JSON error body** (HTML 502 from a proxy/VPN gateway) → error says `"<provider> returned 502: Bad Gateway"`, no body dump. Test in Task 5.
3. **Provider response missing an answer for a question asked** → tool error naming the missing question, not a silently partial result. Test in Task 3.
4. **Provider value with stray case/whitespace** (`"OpenAI "`) → accepted as `openai`. Test in Task 1.
5. **Evidence given as a JSON array instead of object/string** → clear validation error before any HTTP call. Test in Task 2.

---

## File Structure

```
pyproject.toml
README.md
scripts/smoke.py
src/decisions_mcp/__init__.py
src/decisions_mcp/config.py          # env → Config, ConfigError
src/decisions_mcp/models.py          # neutral input models + validation
src/decisions_mcp/providers/__init__.py   # get_provider(name) -> module
src/decisions_mcp/providers/openai.py     # endpoint/build_request/parse_response
src/decisions_mcp/providers/jev.py        # same interface
src/decisions_mcp/client.py          # async decide(): HTTP + errors
src/decisions_mcp/server.py          # FastMCP app, instructions, tool, main()
tests/fixtures.py                    # shared BASE, CURL_QS, REQ, RESP, JEV_RESP constants (each task adds its own)
tests/test_config.py
tests/test_models.py
tests/test_openai_provider.py
tests/test_jev_provider.py
tests/test_client.py
tests/test_server.py
```

---

### Task 1: Project scaffold and config

**Files:**
- Create: `pyproject.toml`, `.gitignore`, `src/decisions_mcp/__init__.py`, `src/decisions_mcp/config.py`
- Test: `tests/test_config.py`

**Interfaces:**
- Produces:
  - `class ConfigError(Exception)`
  - `@dataclass(frozen=True) class Config: provider: Literal["openai","jev"]; base_url: str; api_key: str; model: str; timeout: float` with `def endpoint(self) -> str`
  - `def load_config(env: Mapping[str, str]) -> Config` (raises `ConfigError`)
  - `DEFAULT_MODELS = {"openai": "gpt-6-luna", "jev": "typesafe/jev-1.14"}`
  - `ENDPOINT_PATHS = {"openai": "/decisions", "jev": "/alpha/decisions"}`

- [ ] **Step 1: Scaffold.** `uv init --lib --name decisions-mcp` (or hand-write) so that `pyproject.toml` has `requires-python = ">=3.11"`, deps `mcp`, `httpx`, `pydantic>=2`, dev group `pytest`, `pytest-asyncio`, `respx`, `[project.scripts] decisions-mcp = "decisions_mcp.server:main"`, `[tool.pytest.ini_options] asyncio_mode = "auto"`. `.gitignore`: `.venv/`, `__pycache__/`, `.claude-checkpoints/`. Run `uv sync`. Expected: succeeds.

- [ ] **Step 2: Write failing tests** in `tests/test_config.py`:

```python
BASE = {"DECISIONS_PROVIDER": "openai", "DECISIONS_API_KEY": "sk-x",
        "DECISIONS_BASE_URL": "https://llm-gateway.internal.example/v1"}

def test_openai_defaults():
    c = load_config(BASE)
    assert c.model == "gpt-6-luna" and c.timeout == 30
    assert c.endpoint() == "https://llm-gateway.internal.example/v1/decisions"

def test_jev_defaults_and_endpoint():
    c = load_config({**BASE, "DECISIONS_PROVIDER": "jev", "DECISIONS_BASE_URL": "https://openrouter.ai/api/"})
    assert c.model == "typesafe/jev-1.14"
    assert c.endpoint() == "https://openrouter.ai/api/alpha/decisions"

def test_endpoint_path_already_in_base_url_is_not_doubled():
    c = load_config({**BASE, "DECISIONS_BASE_URL": "https://llm-gateway.internal.example/v1/decisions"})
    assert c.endpoint() == "https://llm-gateway.internal.example/v1/decisions"

def test_provider_normalized():
    assert load_config({**BASE, "DECISIONS_PROVIDER": " OpenAI "}).provider == "openai"

@pytest.mark.parametrize("missing", ["DECISIONS_PROVIDER", "DECISIONS_API_KEY", "DECISIONS_BASE_URL"])
def test_required_vars(missing):
    env = {k: v for k, v in BASE.items() if k != missing}
    with pytest.raises(ConfigError, match=missing):
        load_config(env)

def test_blank_base_url_rejected():
    with pytest.raises(ConfigError, match="DECISIONS_BASE_URL"):
        load_config({**BASE, "DECISIONS_BASE_URL": "  "})

def test_non_http_base_url_rejected():
    with pytest.raises(ConfigError, match="http"):
        load_config({**BASE, "DECISIONS_BASE_URL": "llm-gateway/v1"})

def test_unknown_provider():
    with pytest.raises(ConfigError, match="openai, jev"):
        load_config({**BASE, "DECISIONS_PROVIDER": "anthropic"})

def test_model_and_timeout_override():
    c = load_config({**BASE, "DECISIONS_MODEL": "m", "DECISIONS_TIMEOUT_SECONDS": "5"})
    assert (c.model, c.timeout) == ("m", 5.0)

def test_bad_timeout():
    with pytest.raises(ConfigError, match="DECISIONS_TIMEOUT_SECONDS"):
        load_config({**BASE, "DECISIONS_TIMEOUT_SECONDS": "-1"})

def test_error_never_contains_key():
    with pytest.raises(ConfigError) as e:
        load_config({**BASE, "DECISIONS_PROVIDER": "nope", "DECISIONS_API_KEY": "sk-secret"})
    assert "sk-secret" not in str(e.value)
```

- [ ] **Step 3: Run** `uv run pytest tests/test_config.py -v`. Expected: FAIL (import error).
- [ ] **Step 4: Implement `load_config` / `Config.endpoint`** in `config.py`. Strip trailing `/` from base URL; `endpoint()` returns base unchanged if it already ends with the provider's path, else base + path. Base URL must start with `http://` or `https://`. Timeout must parse as float > 0.
- [ ] **Step 5: Run** `uv run pytest tests/test_config.py -v`. Expected: all PASS.
- [ ] **Step 6: Commit** `git add -A && git commit -m "feat: project scaffold and env config"`

---

### Task 2: Neutral request models

**Files:**
- Create: `src/decisions_mcp/models.py`
- Test: `tests/test_models.py`

**Interfaces:**
- Produces (pydantic v2, `extra="forbid"` on all):
  - `class Choice(BaseModel): value: str; description: str | None = None`
  - `class Level(BaseModel): label: str; description: str | None = None`
  - `class PredicateQuestion(BaseModel): type: Literal["predicate"]; name: str; instructions: str`
  - `class ChoiceQuestion(BaseModel): type: Literal["choice"]; name: str; instructions: str; choices: list[Choice]`
  - `class ScoreQuestion(BaseModel): type: Literal["score"]; name: str; instructions: str; levels: list[Level]`
  - `Question = Annotated[PredicateQuestion | ChoiceQuestion | ScoreQuestion, Field(discriminator="type")]`
  - `class DecideRequest(BaseModel): evidence: str | dict[str, Any]; questions: list[Question]`
  - Each model and field carries a short `Field(description=...)` — these become the tool's JSON schema in Task 6.

- [ ] **Step 1: Write failing tests** in `tests/test_models.py`:

```python
CURL_QS = [
  {"name": "is_complaint", "type": "predicate", "instructions": "Is this a customer complaint?"},
  {"name": "topic", "type": "choice", "instructions": "What is it about?",
   "choices": [{"value": "billing"}, {"value": "delivery"}, {"value": "account"}]},
  {"name": "urgency", "type": "score", "instructions": "How urgent is it?",
   "levels": [{"label": "low"}, {"label": "medium"}, {"label": "high"}]},
]

def test_curl_example_parses():
    r = DecideRequest(evidence="My card was charged twice", questions=CURL_QS)
    assert [q.type for q in r.questions] == ["predicate", "choice", "score"]

def test_object_evidence_ok():
    DecideRequest(evidence={"state": "pending", "facts": [1, 2]}, questions=CURL_QS[:1])

def test_array_evidence_rejected():
    with pytest.raises(ValidationError):
        DecideRequest(evidence=[1, 2], questions=CURL_QS[:1])

@pytest.mark.parametrize("qs, msg", [
    ([], "at least 1"),
    ([CURL_QS[0]] * 2, "unique"),
    ([{**CURL_QS[0], "name": "has space"}], "name"),
    ([{**CURL_QS[1], "choices": [{"value": "a"}]}], "at least 2"),
    ([{**CURL_QS[1], "choices": [{"value": "a"}, {"value": "a"}]}], "unique"),
    ([{**CURL_QS[2], "levels": [{"label": "x"}]}], "at least 2"),
    ([{**CURL_QS[2], "levels": [{"label": str(i)} for i in range(11)]}], "at most 10"),
    ([{**CURL_QS[0], "choices": [{"value": "a"}, {"value": "b"}]}], "Extra"),
])
def test_validation(qs, msg):
    with pytest.raises(ValidationError, match=msg):
        DecideRequest(evidence="x", questions=qs)

def test_max_400_questions():
    qs = [{**CURL_QS[0], "name": f"q{i}"} for i in range(401)]
    with pytest.raises(ValidationError, match="at most 400"):
        DecideRequest(evidence="x", questions=qs)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_models.py -v`. Expected: FAIL (import error).
- [ ] **Step 3: Implement models** using `Field(min_length=…, max_length=…, pattern=…)` and `field_validator`s for uniqueness (messages must contain "unique"). `evidence` must reject lists (use `StrictStr | dict[str, Any]`).
- [ ] **Step 4: Run** tests. Expected: all PASS.
- [ ] **Step 5: Commit** `git commit -am "feat: neutral decide request models"` (add new files first).

---

### Task 3: OpenAI provider translator

**Files:**
- Create: `src/decisions_mcp/providers/__init__.py`, `src/decisions_mcp/providers/openai.py`
- Test: `tests/test_openai_provider.py`

**Interfaces:**
- Consumes: `DecideRequest`, question models (Task 2).
- Produces:
  - `class ResponseShapeError(Exception)` in `providers/__init__.py` (message must not include body).
  - In each provider module: `def build_request(req: DecideRequest, model: str) -> dict` and `def parse_response(body: dict, req: DecideRequest) -> dict` returning `{"answers": {name: answer}, "usage": {...}}`.
  - `def get_provider(name: str) -> ModuleType` in `providers/__init__.py`.
  - Neutral answer shapes (both providers):
    - `{"type": "predicate", "probability": float}`
    - `{"type": "choice", "choice": str, "probabilities": {value: float}, "confidence"?: float}`
    - `{"type": "score", "score"?: float, "label"?: str, "probabilities": {label: float}, "confidence"?: float}` — `label` = argmax of probabilities; omit `score`/`confidence`/`label` when unavailable.
    - `{"type": "refusal"}`
  - `usage`: `{"input_tokens": int}` plus any other numeric usage keys the provider returns (e.g. `cost`).

- [ ] **Step 1: Write failing tests:**

```python
REQ = DecideRequest(evidence="My card was charged twice for one transfer and nobody answers.", questions=CURL_QS)

def test_build_request_string_evidence_matches_curl():
    body = openai.build_request(REQ, "gpt-6-luna")
    assert body == {"model": "gpt-6-luna",
                    "input": "My card was charged twice for one transfer and nobody answers.",
                    "questions": CURL_QS}   # None descriptions dropped (exclude_none)

def test_build_request_object_evidence():
    r = DecideRequest(evidence={"a": 1}, questions=CURL_QS[:1])
    assert openai.build_request(r, "m")["input"] == [
        {"role": "user", "content": [{"type": "input_json", "data": {"a": 1}}]}]

RESP = {"answers": [
  {"type": "predicate", "name": "is_complaint", "probability": 0.97},
  {"type": "choice", "name": "topic", "choice": "billing", "confidence": 0.9,
   "probabilities": [{"value": "billing", "probability": 0.93}, {"value": "delivery", "probability": 0.02},
                     {"value": "account", "probability": 0.05}]},
  {"type": "score", "name": "urgency", "score": 1.7, "confidence": 0.6,
   "probabilities": [{"value": 0, "label": "low", "probability": 0.05},
                     {"value": 1, "label": "medium", "probability": 0.2},
                     {"value": 2, "label": "high", "probability": 0.75}]}],
  "usage": {"input_tokens": 162, "input_tokens_details": {"cached_tokens": 0}}}

def test_parse_response():
    out = openai.parse_response(RESP, REQ)
    assert out["answers"]["is_complaint"] == {"type": "predicate", "probability": 0.97}
    assert out["answers"]["topic"]["probabilities"] == {"billing": 0.93, "delivery": 0.02, "account": 0.05}
    assert out["answers"]["urgency"] == {"type": "score", "score": 1.7, "label": "high", "confidence": 0.6,
                                         "probabilities": {"low": 0.05, "medium": 0.2, "high": 0.75}}
    assert out["usage"]["input_tokens"] == 162

def test_refusal():
    body = {**RESP, "answers": RESP["answers"][:2] + [{"type": "refusal", "name": "urgency"}]}
    assert openai.parse_response(body, REQ)["answers"]["urgency"] == {"type": "refusal"}

def test_missing_answer_names_question():
    body = {**RESP, "answers": RESP["answers"][:2]}
    with pytest.raises(ResponseShapeError, match="urgency"):
        openai.parse_response(body, REQ)

def test_garbage_shape():
    with pytest.raises(ResponseShapeError):
        openai.parse_response({"foo": 1}, REQ)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_openai_provider.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `providers/openai.py` (`ENDPOINT` path lives in config; module only translates) and `providers/__init__.py`. Serialize questions with `model_dump(exclude_none=True)`. Wrap `KeyError`/`TypeError` during parsing in `ResponseShapeError("unexpected response shape")`.
- [ ] **Step 4: Run** tests. Expected: PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "feat: OpenAI decisions translator"`

---

### Task 4: Jev provider translator

**Files:**
- Create: `src/decisions_mcp/providers/jev.py`
- Test: `tests/test_jev_provider.py`

**Interfaces:**
- Consumes: as Task 3; produces the same `build_request` / `parse_response` interface and neutral answer shapes.

- [ ] **Step 1: Verify the wire format.** Read https://openrouter.ai/docs/api/api-reference/alphadecisions/submit-a-decisions-request.md. Confirm or correct: `state` accepts a bare string (if yes, send string evidence as-is; else `{"text": s}`); `noul` takes no criteria; score `criteria` accepts `{label, description}` objects. Record the findings as a comment at the top of `jev.py` and adjust the tests below to match before writing them.

- [ ] **Step 2: Write failing tests** (adjust per Step 1):

```python
def test_build_request():
    body = jev.build_request(REQ, "typesafe/jev-1.14")
    assert body["model"] == "typesafe/jev-1.14"
    assert body["state"] in (REQ.evidence, {"text": REQ.evidence})
    assert body["questions"]["is_complaint"] == {"type": "noul", "instructions": "Is this a customer complaint?"}
    assert body["questions"]["topic"] == {"type": "choice", "instructions": "What is it about?",
                                          "criteria": {"billing": "", "delivery": "", "account": ""}}
    assert body["questions"]["urgency"]["criteria"] == ["low", "medium", "high"]

def test_score_level_descriptions_preserved():
    q = {**CURL_QS[2], "levels": [{"label": "low", "description": "can wait"}, {"label": "high"}]}
    body = jev.build_request(DecideRequest(evidence="x", questions=[q]), "m")
    assert "can wait" in json.dumps(body["questions"]["urgency"])

def test_object_evidence_is_state():
    assert jev.build_request(DecideRequest(evidence={"a": 1}, questions=CURL_QS[:1]), "m")["state"] == {"a": 1}

JEV_RESP = {"model": "typesafe/jev-1.14-20261101", "answers": {
  "is_complaint": {"type": "noul", "noul": 0.95},
  "topic": {"type": "choice", "choice": "billing", "confidence": 0.9,
            "probabilities": {"billing": 0.93, "delivery": 0.02, "account": 0.05}},
  "urgency": {"type": "score", "score": 1.1, "confidence": 0.55,
              "probabilities": {"0": 0.1, "1": 0.7, "2": 0.2},
              "legend": {"0": "low", "1": "medium", "2": "high"}}},
  "usage": {"input_tokens": 162, "output_tokens": 0, "cost": 0.00002}}

def test_parse_response():
    out = jev.parse_response(JEV_RESP, REQ)
    assert out["answers"]["is_complaint"] == {"type": "predicate", "probability": 0.95}
    assert out["answers"]["urgency"] == {"type": "score", "score": 1.1, "label": "medium", "confidence": 0.55,
                                         "probabilities": {"low": 0.1, "medium": 0.7, "high": 0.2}}
    assert out["usage"] == {"input_tokens": 162, "output_tokens": 0, "cost": 0.00002}

def test_score_without_legend_uses_request_levels():
    resp = json.loads(json.dumps(JEV_RESP)); del resp["answers"]["urgency"]["legend"]
    assert jev.parse_response(resp, REQ)["answers"]["urgency"]["probabilities"]["medium"] == 0.7

def test_unknown_type_becomes_refusal():
    resp = json.loads(json.dumps(JEV_RESP)); resp["answers"]["topic"] = {"type": "refusal"}
    assert jev.parse_response(resp, REQ)["answers"]["topic"] == {"type": "refusal"}

def test_missing_answer_names_question():
    resp = json.loads(json.dumps(JEV_RESP)); del resp["answers"]["topic"]
    with pytest.raises(ResponseShapeError, match="topic"):
        jev.parse_response(resp, REQ)
```

- [ ] **Step 3: Run** `uv run pytest tests/test_jev_provider.py -v`. Expected: FAIL.
- [ ] **Step 4: Implement** `jev.py`. Choice criteria value = description or `""`. Any answer type other than noul/choice/score → `{"type": "refusal"}`. Score index→label uses `legend` if present, else request level order.
- [ ] **Step 5: Run** tests. Expected: PASS.
- [ ] **Step 6: Commit** `git add -A && git commit -m "feat: Jev decisions translator"`

---

### Task 5: HTTP client and errors

**Files:**
- Create: `src/decisions_mcp/client.py`
- Test: `tests/test_client.py`

**Interfaces:**
- Consumes: `Config` (Task 1), `DecideRequest` (Task 2), `get_provider`, `ResponseShapeError` (Task 3).
- Produces:
  - `class DecisionError(Exception)`
  - `async def decide(config: Config, req: DecideRequest, *, client: httpx.AsyncClient | None = None) -> dict` returning `{"provider": config.provider, "model": <response "model" or config.model>, "answers": …, "usage": …}`.

- [ ] **Step 1: Write failing tests** with `respx` (mock `config.endpoint()`), `CFG = load_config(BASE)`:

```python
async def test_success_sends_auth_and_body(respx_mock):
    route = respx_mock.post(CFG.endpoint()).respond(200, json=RESP)
    out = await decide(CFG, REQ)
    sent = route.calls.last.request
    assert sent.headers["authorization"] == "Bearer sk-x"
    assert json.loads(sent.content)["model"] == "gpt-6-luna"
    assert out["provider"] == "openai" and out["answers"]["topic"]["choice"] == "billing"

async def test_http_error_uses_provider_message(respx_mock):
    respx_mock.post(CFG.endpoint()).respond(401, json={"error": {"message": "invalid api key"}})
    with pytest.raises(DecisionError, match="openai returned 401: invalid api key"):
        await decide(CFG, REQ)

async def test_html_error_body_not_dumped(respx_mock):
    respx_mock.post(CFG.endpoint()).respond(502, text="<html>proxy secret page</html>")
    with pytest.raises(DecisionError) as e:
        await decide(CFG, REQ)
    assert str(e.value) == "openai returned 502: Bad Gateway"

async def test_timeout_names_host_only(respx_mock):
    respx_mock.post(CFG.endpoint()).mock(side_effect=httpx.ReadTimeout("t"))
    with pytest.raises(DecisionError, match="llm-gateway.internal.example") as e:
        await decide(CFG, REQ)
    assert "/v1/decisions" not in str(e.value)

async def test_bad_shape(respx_mock):
    respx_mock.post(CFG.endpoint()).respond(200, json={"nope": 1})
    with pytest.raises(DecisionError, match="unexpected response shape"):
        await decide(CFG, REQ)

async def test_errors_never_leak_key_or_evidence(respx_mock):
    respx_mock.post(CFG.endpoint()).respond(400, json={"error": {"message": "bad"}})
    with pytest.raises(DecisionError) as e:
        await decide(CFG, REQ)
    assert "sk-x" not in str(e.value) and "charged twice" not in str(e.value)
```

- [ ] **Step 2: Run** `uv run pytest tests/test_client.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `decide`. Use `config.timeout`; create/close an `httpx.AsyncClient` when none passed. Provider message = `body["error"]["message"]` if JSON with that shape (truncate to 300 chars), else `response.reason_phrase`. Connection/timeout errors → `f"could not reach {host}: {type(exc).__name__}"`. No logging of request/response.
- [ ] **Step 4: Run** `uv run pytest -v`. Expected: all PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "feat: decisions HTTP client"`

---

### Task 6: MCP server, tool and guidance

**Files:**
- Create: `src/decisions_mcp/server.py`
- Test: `tests/test_server.py`

**Interfaces:**
- Consumes: `load_config`, `ConfigError`, `DecideRequest`, `Question`, `decide`, `DecisionError`.
- Produces: `mcp = FastMCP("decisions", instructions=INSTRUCTIONS)`; tool `decide(evidence: str | dict[str, Any], questions: list[Question]) -> dict`; `def main() -> None` (loads config once at import/startup into a module-level `Config | ConfigError`, then `mcp.run()`).

- [ ] **Step 1: Write failing tests** using `mcp.shared.memory.create_connected_server_and_client_session(server._mcp_server)` and monkeypatching the server's config + `respx`:

```python
async def test_tool_listed_with_schema():
    tools = (await session.list_tools()).tools
    assert [t.name for t in tools] == ["decide"]
    schema = json.dumps(tools[0].inputSchema)
    assert "predicate" in schema and "choices" in schema and "levels" in schema

async def test_instructions_present():
    # initialize result carries instructions
    assert "decide" in init_result.instructions and "evidence" in init_result.instructions

async def test_call_success(respx_mock):  # config = openai BASE
    respx_mock.post(CFG.endpoint()).respond(200, json=RESP)
    r = await session.call_tool("decide", {"evidence": "x", "questions": CURL_QS})
    assert not r.isError and r.structuredContent["answers"]["is_complaint"]["probability"] == 0.97

async def test_config_error_is_tool_error():  # config = ConfigError("DECISIONS_BASE_URL is required")
    r = await session.call_tool("decide", {"evidence": "x", "questions": CURL_QS[:1]})
    assert r.isError and "DECISIONS_BASE_URL" in r.content[0].text

async def test_validation_error_is_tool_error_and_no_http(respx_mock):
    route = respx_mock.post(CFG.endpoint())
    r = await session.call_tool("decide", {"evidence": "x", "questions": [CURL_QS[0], CURL_QS[0]]})
    assert r.isError and not route.called
```

- [ ] **Step 2: Run** `uv run pytest tests/test_server.py -v`. Expected: FAIL.
- [ ] **Step 3: Implement** `server.py`. `INSTRUCTIONS` = the spec's "Server instructions" block (copy its meaning; the thresholds 0.6 and 0.35–0.65 verbatim). Tool docstring = spec's "Tool description" guidance: the three types each with one example (workflow next-state choice; fact-likelihood predicate; urgency score), options mutually exclusive and covering the space (add "other"/"none" when the set may be incomplete), one-line descriptions, levels low→high, one specific question per `instructions`, batch all questions about the same evidence. Convert `ConfigError`, pydantic `ValidationError`, `DecisionError` to `ToolError` (from `mcp.server.fastmcp.exceptions`). Return the dict (FastMCP emits it as structured content).
- [ ] **Step 4: Run** `uv run pytest -v`. Expected: all PASS.
- [ ] **Step 5: Smoke the stdio entry point:** `DECISIONS_PROVIDER=openai DECISIONS_API_KEY=x DECISIONS_BASE_URL=http://127.0.0.1:9 uv run decisions-mcp < /dev/null` — Expected: exits cleanly with no traceback.
- [ ] **Step 6: Commit** `git add -A && git commit -m "feat: MCP server with decide tool and guidance"`

---

### Task 7: README and smoke script

**Files:**
- Create: `README.md`, `scripts/smoke.py`

**Interfaces:**
- Consumes: `load_config`, `DecideRequest`, `decide`.

- [ ] **Step 1: Write `scripts/smoke.py`:** loads config from `os.environ`, runs the curl-example evidence and `CURL_QS` through `decide`, prints the JSON result; exits 1 with the error message on `ConfigError`/`DecisionError`.
- [ ] **Step 2: Verify** `uv run python scripts/smoke.py` with no env set → prints a `DECISIONS_PROVIDER` config error, exit code 1.
- [ ] **Step 3: Write `README.md`:** what it is and when it helps (spec Intent, 3–4 lines); install with uv; env var table from Global Constraints (base URL required, no default); `claude mcp add decisions --scope user -e … -- uv run --directory /path/to/decisions decisions-mcp` examples for (a) internal gateway, (b) OpenAI, (c) Jev via OpenRouter; data goes only to the configured base URL; running tests and the smoke script.
- [ ] **Step 4: Run** `uv run pytest -v`. Expected: all PASS.
- [ ] **Step 5: Commit** `git add -A && git commit -m "docs: README and smoke script"`
