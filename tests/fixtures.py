"""Shared test constants."""

BASE = {
    "DECISIONS_PROVIDER": "openai",
    "DECISIONS_API_KEY": "sk-x",
    "DECISIONS_BASE_URL": "https://llm-gateway.internal.example/v1",
}

CURL_EVIDENCE = "My card was charged twice for one transfer and nobody answers."

CURL_QS = [
    {"name": "is_complaint", "type": "predicate", "instructions": "Is this a customer complaint?"},
    {"name": "topic", "type": "choice", "instructions": "What is it about?",
     "choices": [{"value": "billing"}, {"value": "delivery"}, {"value": "account"}]},
    {"name": "urgency", "type": "score", "instructions": "How urgent is it?",
     "levels": [{"label": "low"}, {"label": "medium"}, {"label": "high"}]},
]
