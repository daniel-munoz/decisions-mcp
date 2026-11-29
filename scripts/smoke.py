"""Run the company curl example through the configured provider.

Usage: DECISIONS_PROVIDER=... DECISIONS_BASE_URL=... DECISIONS_API_KEY=... uv run python scripts/smoke.py
"""

import asyncio
import json
import os
import sys

from decisions_mcp.client import DecisionError, decide
from decisions_mcp.config import ConfigError, load_config
from decisions_mcp.models import DecideRequest

EVIDENCE = "My card was charged twice for one transfer and nobody answers."
QUESTIONS = [
    {"name": "is_complaint", "type": "predicate", "instructions": "Is this a customer complaint?"},
    {"name": "topic", "type": "choice", "instructions": "What is it about?",
     "choices": [{"value": "billing"}, {"value": "delivery"}, {"value": "account"}]},
    {"name": "urgency", "type": "score", "instructions": "How urgent is it?",
     "levels": [{"label": "low"}, {"label": "medium"}, {"label": "high"}]},
]


def main() -> int:
    try:
        config = load_config(os.environ)
        result = asyncio.run(decide(config, DecideRequest(evidence=EVIDENCE, questions=QUESTIONS)))
    except (ConfigError, DecisionError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
