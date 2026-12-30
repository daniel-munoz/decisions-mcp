# decisions-mcp

<!-- mcp-name: io.github.daniel-munoz/decisions-mcp -->

**Give Claude Code a fast, cheap way to make small decisions, with probabilities instead of prose.**

[![CI](https://github.com/daniel-munoz/decisions-mcp/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/daniel-munoz/decisions-mcp/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](https://github.com/daniel-munoz/decisions-mcp/blob/main/LICENSE)
[![Python ≥ 3.11](https://img.shields.io/badge/python-%E2%89%A53.11-3776AB.svg)](https://www.python.org)
[![MCP](https://img.shields.io/badge/MCP-stdio-8A2BE2.svg)](https://modelcontextprotocol.io)
[![M8ven Score](https://m8ven.ai/badge/mcp/daniel-munoz/decisions-mcp)](https://m8ven.ai/mcp/daniel-munoz/decisions-mcp?s=readme)
[![decisions-mcp on Glama](https://glama.ai/mcp/servers/daniel-munoz/decisions-mcp/badges/score.svg)](https://glama.ai/mcp/servers/daniel-munoz/decisions-mcp)

`decisions-mcp` is a [Model Context Protocol](https://modelcontextprotocol.io)
server with one tool, `decide`. Claude hands it some evidence and a few typed
questions, and a *decision model* answers them:

- **Yes or no** (`predicate`): how likely is it that this claim is true?
- **Pick one** (`choice`): which of these options fits best?
- **Rate it** (`score`): where does this fall on an ordered scale?

You bring the API key. It works with the OpenAI Decisions API, TypeSafe's Jev,
or any gateway that speaks the OpenAI `/v1/decisions` format.

---

## Contents

- [Why](#why)
- [Quick start](#quick-start)
- [Configuration](#configuration)
  - [Environment variables](#environment-variables)
  - [Providers and API keys](#providers-and-api-keys)
  - [Claude Code](#claude-code)
  - [Claude Desktop](#claude-desktop)
  - [Other MCP clients](#other-mcp-clients)
- [Usage](#usage)
- [Tool reference](#tool-reference)
- [Security and privacy](#security-and-privacy)
- [Troubleshooting](#troubleshooting)
- [Development](#development)

---

## Why

Agents make many small judgments along the way: which state a workflow moves
to next, whether a message is a complaint, how urgent an issue is. Reasoning
through each one in prose is slow, and it leaves you with a sentence rather
than a number.

A decision model does only this job. It returns typed answers with
probabilities, bills input tokens only, and is much faster than a chat model.
So Claude, or a workflow, can:

- **Use a threshold.** Go ahead at 0.95, ask a person at 0.55.
- **Ask in bulk.** One call takes up to 400 questions about the same evidence.
- **Know when to stop.** The server tells Claude to fall back to its own
  judgment, or to ask you, when an answer is uncertain.

It isn't meant for anything that needs an explanation, generated text,
multi-step reasoning, or facts that aren't in the evidence. The server tells
Claude that too.

---

## Quick start

You need [uv](https://docs.astral.sh/uv/getting-started/installation/), which
fetches Python 3.11 or later if you don't have it, plus git and an
[OpenAI API key](https://platform.openai.com/api-keys). There's nothing to
clone:

```sh
claude mcp add decisions --scope user \
  -e DECISIONS_PROVIDER=openai \
  -e DECISIONS_BASE_URL=https://api.openai.com/v1 \
  -e DECISIONS_API_KEY="$OPENAI_API_KEY" \
  -- uvx --from git+https://github.com/daniel-munoz/decisions-mcp decisions-mcp
```

Start a new Claude Code session, and `/mcp` should show `decisions` as
connected. Then try:

> Use decide on "My card was charged twice and nobody answers." Is it a
> complaint, and how urgent is it: low, medium or high?

---

## Configuration

### Environment variables

Every setting is an environment variable in the MCP server's config. Keep the
API key out of anything you commit.

| Variable | Required | Meaning |
|----------|:--------:|---------|
| `DECISIONS_PROVIDER` | yes | `openai` or `jev`: the request format to use |
| `DECISIONS_BASE_URL` | yes | Where requests go. There is no default; see the table below |
| `DECISIONS_API_KEY` | yes | Your key for that provider, sent as `Authorization: Bearer <key>` |
| `DECISIONS_MODEL` | no | Default `gpt-6-luna` (`openai`) or `typesafe/jev-1.14` (`jev`) |
| `DECISIONS_TIMEOUT_SECONDS` | no | Default `30` |

If the configuration is missing or invalid, the server still starts, and
`decide` returns an error saying what to fix.

### Providers and API keys

`DECISIONS_API_KEY` is a key from whichever service you point the server at.
This project doesn't issue keys, and the provider bills you directly.

| Service | `DECISIONS_PROVIDER` | `DECISIONS_BASE_URL` | `DECISIONS_MODEL` | Key |
|---------|----------|----------|-------|-----|
| [OpenAI Decisions](https://developers.openai.com/api/docs/guides/decisions) | `openai` | `https://api.openai.com/v1` | default | [OpenAI](https://platform.openai.com/api-keys) |
| [TypeSafe Jev](https://docs.typesafe.ai/api) | `jev` | `https://api.typesafe.ai/v1/systemone` | `jev-latest` | TypeSafe |
| [Jev on OpenRouter](https://openrouter.ai/docs/guides/community/jev) (not yet tested live) | `jev` | `https://openrouter.ai/api` | default | [OpenRouter](https://openrouter.ai/settings/keys) |
| Your own gateway | `openai` | `https://llm-gateway.internal.example/v1` | default, or the gateway's name for it | Your gateway |

The server appends `/decisions` (`openai`) or `/alpha/decisions` (`jev`) to the
base URL. A URL that already ends in the full endpoint, like TypeSafe's, is used
as it is.

### Claude Code

The [quick start](#quick-start) sets up OpenAI. For another service, change the
variables. TypeSafe's native API, for example:

```sh
claude mcp add decisions --scope user \
  -e DECISIONS_PROVIDER=jev \
  -e DECISIONS_BASE_URL=https://api.typesafe.ai/v1/systemone \
  -e DECISIONS_MODEL=jev-latest \
  -e DECISIONS_API_KEY="$JEV_API_KEY" \
  -- uvx --from git+https://github.com/daniel-munoz/decisions-mcp decisions-mcp
```

### Claude Desktop

Add this to `claude_desktop_config.json` (**Settings → Developer → Edit
Config**), then restart Claude Desktop:

```json
{
  "mcpServers": {
    "decisions": {
      "command": "uvx",
      "args": [
        "--from",
        "git+https://github.com/daniel-munoz/decisions-mcp",
        "decisions-mcp"
      ],
      "env": {
        "DECISIONS_PROVIDER": "openai",
        "DECISIONS_BASE_URL": "https://api.openai.com/v1",
        "DECISIONS_API_KEY": "your-key"
      }
    }
  }
}
```

If Claude Desktop can't find `uvx`, use its full path (`which uvx`).

### Other MCP clients

Any client that supports the stdio transport can run the same command with the
same environment variables:

```sh
uvx --from git+https://github.com/daniel-munoz/decisions-mcp decisions-mcp
```

---

## Usage

The server's built-in instructions tell Claude when a decision fits, so it can
reach for `decide` by itself. You can also ask for it:

- *"Use decide to pick the next state for this ticket: review, approve or reject."*
- *"How likely is it that this log shows a network failure? Use decide."*
- *"Rate the risk of each of these changes with decide, from low to high."*

---

## Tool reference

### `decide`

| Parameter | Type | Description |
|---|---|---|
| `evidence` | text or a JSON object | Every fact the decision depends on. The decision model sees nothing else. |
| `questions` | list of 1 to 400 | The questions to answer about that evidence. |

Each question has a unique `name` (letters, digits, `_` or `-`, up to 64), a
`type`, and `instructions` holding one specific question. The rest depends on
the type:

| `type` | Also takes | Answer |
|---|---|---|
| `predicate` | nothing | `probability` that it's true |
| `choice` | `choices`: two or more `{value, description?}` | `choice`, `probabilities` per option, `confidence` |
| `score` | `levels`: 2 to 10 `{label, description?}`, from low to high | `label` (most likely level), `score` (weighted position, counting from 0), `probabilities` per level, `confidence` |

If the provider declines a question, its answer is `{"type": "refusal"}`.

**Example call:**

```json
{
  "evidence": "My card was charged twice for one transfer and nobody answers.",
  "questions": [
    {"name": "is_complaint", "type": "predicate",
     "instructions": "Is this a customer complaint?"},
    {"name": "topic", "type": "choice", "instructions": "What is it about?",
     "choices": [{"value": "billing"}, {"value": "delivery"}, {"value": "account"}]},
    {"name": "urgency", "type": "score", "instructions": "How urgent is it?",
     "levels": [{"label": "low"}, {"label": "medium"}, {"label": "high"}]}
  ]
}
```

**Example result** (the numbers are illustrative):

```json
{
  "provider": "openai",
  "model": "gpt-6-luna",
  "answers": {
    "is_complaint": {"type": "predicate", "probability": 0.97},
    "topic": {"type": "choice", "choice": "billing", "confidence": 0.9,
              "probabilities": {"billing": 0.93, "delivery": 0.02, "account": 0.05}},
    "urgency": {"type": "score", "score": 1.7, "label": "high", "confidence": 0.6,
                "probabilities": {"low": 0.05, "medium": 0.2, "high": 0.75}}
  },
  "usage": {"input_tokens": 162}
}
```

---

## Security and privacy

- **Data only goes to the base URL you configure.** There is no default URL, no
  fallback to another provider, and redirects aren't followed.
- **Nothing is logged.** Evidence, questions, answers and the API key never
  appear in logs or error messages.
- **The provider sees your evidence.** Its own data policy applies, so don't put
  secrets in there. The server tells Claude the same.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `decisions` doesn't appear in `/mcp` | Run `claude mcp list`, and check that `uvx --version` works in your terminal. |
| `decisions server is not configured: …` | The message names the variable to fix. Update the server's config and restart the client. |
| `openai returned 401: …` or `jev returned 401: …` | The key doesn't belong to the service in `DECISIONS_BASE_URL`, or it has expired. |
| `openai returned 404: …` | Check the base URL, and that your gateway supports `/v1/decisions`. |
| `could not reach <host>: …` | The host is down, blocked, or needs a VPN. For slow responses, raise `DECISIONS_TIMEOUT_SECONDS`. |
| You want the newest version | Run `uvx --refresh --from git+https://github.com/daniel-munoz/decisions-mcp decisions-mcp` once, then stop it with Ctrl+C. |

---

## Development

```sh
git clone https://github.com/daniel-munoz/decisions-mcp.git && cd decisions-mcp
uv sync
uv run pytest                    # tests (no network)
uv run python scripts/smoke.py   # one real call to the configured provider
```

To use your checkout in a client, make the command
`uv run --directory /absolute/path/to/decisions-mcp decisions-mcp`.

The design and plan are in
[`docs/superpowers`](https://github.com/daniel-munoz/decisions-mcp/tree/main/docs/superpowers),
and changes are in the
[changelog](https://github.com/daniel-munoz/decisions-mcp/blob/main/CHANGELOG.md).

### Releasing

1. **Prepare a pull request.** Bump the version in `pyproject.toml`,
   `server.json` (twice) and `uv.lock`; `tests/test_metadata.py` fails if the
   first two disagree. Date the version's entry in `CHANGELOG.md`.
2. **Merge it, then tag the merge commit** `vX.Y.Z` on `main`.
3. **Check the [Publish workflow](https://github.com/daniel-munoz/decisions-mcp/blob/main/.github/workflows/publish.yml).**
   It publishes to PyPI and then to the MCP registry. If it fails partway, run
   it again from **Actions → Publish → Run workflow** with the tag.

The first release needs two more things: a
[trusted publisher](https://docs.pypi.org/trusted-publishers/creating-a-project-through-oidc/)
on PyPI for this repo, `publish.yml` and the `release` environment, and the
install commands above shortened to `uvx decisions-mcp`.

## License

[MIT](https://github.com/daniel-munoz/decisions-mcp/blob/main/LICENSE)
