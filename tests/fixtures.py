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

OPENAI_RESP = {
    "answers": [
        {"type": "predicate", "name": "is_complaint", "probability": 0.97},
        {"type": "choice", "name": "topic", "choice": "billing", "confidence": 0.9,
         "probabilities": [{"value": "billing", "probability": 0.93},
                           {"value": "delivery", "probability": 0.02},
                           {"value": "account", "probability": 0.05}]},
        {"type": "score", "name": "urgency", "score": 1.7, "confidence": 0.6,
         "probabilities": [{"value": 0, "label": "low", "probability": 0.05},
                           {"value": 1, "label": "medium", "probability": 0.2},
                           {"value": 2, "label": "high", "probability": 0.75}]},
    ],
    "usage": {"input_tokens": 162, "input_tokens_details": {"cached_tokens": 0}},
}
