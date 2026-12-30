# Changelog

All notable changes to this project are documented here. The format is based on
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project
follows [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - Unreleased

First release.

### Added

- `decide` MCP tool: answers typed questions about some evidence (plain text or
  a JSON object) using a decision-model API. Question types: `predicate`
  (yes/no probability), `choice` (pick one option, with per-option
  probabilities and confidence) and `score` (2–10 ordered levels, with the most
  likely label, a weighted score and per-level probabilities). Up to 400
  questions per call; answers are keyed by question name.
- Server instructions and a tool description that tell the agent when a
  decision fits, how to write good questions and options, and to fall back to
  its own judgment when answers are uncertain.
- Two request formats behind the same tool:
  - `openai`: the OpenAI Decisions API (`/v1/decisions`) or any compatible
    gateway, including LiteLLM-based ones.
  - `jev`: TypeSafe Jev, through TypeSafe's native API (`/v1/systemone`) or
    OpenRouter (`/alpha/decisions`).
- Configuration through environment variables only: `DECISIONS_PROVIDER`,
  `DECISIONS_BASE_URL` (required, no default), `DECISIONS_API_KEY`,
  `DECISIONS_MODEL` and `DECISIONS_TIMEOUT_SECONDS`.
- Data-handling guarantees: requests only go to the configured base URL, with
  no fallback provider and no redirects followed. Evidence, questions, answers
  and the API key are never logged or echoed in error messages.
- Readable errors for provider failures (`<provider> returned <status>:
  <message>`), timeouts, bad configuration and invalid questions.
- `scripts/smoke.py` for a one-off live call against the configured provider.
- Release workflow that publishes to PyPI as `decisions-mcp` and to the MCP
  registry as `io.github.daniel-munoz/decisions-mcp`.

[1.0.0]: https://github.com/daniel-munoz/decisions-mcp/commits/main
