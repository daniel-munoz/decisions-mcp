import pytest

from decisions_mcp.models import DecideRequest
from decisions_mcp.providers import ResponseShapeError, get_provider
from decisions_mcp.providers import openai
from fixtures import CURL_EVIDENCE, CURL_QS, OPENAI_RESP as RESP

REQ = DecideRequest(evidence=CURL_EVIDENCE, questions=CURL_QS)


def test_get_provider():
    assert get_provider("openai") is openai


def test_build_request_string_evidence_matches_curl():
    body = openai.build_request(REQ, "gpt-6-luna")
    assert body == {"model": "gpt-6-luna", "input": CURL_EVIDENCE, "questions": CURL_QS}


def test_build_request_object_evidence_sent_as_json_text():
    # The internal LiteLLM gateway rejects `input_json` parts, so objects go as JSON text.
    r = DecideRequest(evidence={"a": 1, "facts": ["x"]}, questions=CURL_QS[:1])
    assert openai.build_request(r, "m")["input"] == '{"a": 1, "facts": ["x"]}'


def test_parse_response():
    out = openai.parse_response(RESP, REQ)
    assert out["answers"]["is_complaint"] == {"type": "predicate", "probability": 0.97}
    assert out["answers"]["topic"] == {"type": "choice", "choice": "billing", "confidence": 0.9,
                                       "probabilities": {"billing": 0.93, "delivery": 0.02, "account": 0.05}}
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
