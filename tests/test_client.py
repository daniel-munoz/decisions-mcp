import json

import httpx
import pytest

from decisions_mcp.client import DecisionError, decide
from decisions_mcp.config import load_config
from decisions_mcp.models import DecideRequest
from fixtures import BASE, CURL_EVIDENCE, CURL_QS, JEV_RESP, OPENAI_RESP

CFG = load_config(BASE)
REQ = DecideRequest(evidence=CURL_EVIDENCE, questions=CURL_QS)


async def test_success_sends_auth_and_body(respx_mock):
    route = respx_mock.post(CFG.endpoint()).respond(200, json=OPENAI_RESP)
    out = await decide(CFG, REQ)
    sent = route.calls.last.request
    assert sent.headers["authorization"] == "Bearer sk-x"
    assert json.loads(sent.content)["model"] == "gpt-6-luna"
    assert out["provider"] == "openai" and out["model"] == "gpt-6-luna"
    assert out["answers"]["topic"]["choice"] == "billing"


async def test_jev_uses_jev_endpoint_and_reports_response_model(respx_mock):
    cfg = load_config({**BASE, "DECISIONS_PROVIDER": "jev", "DECISIONS_BASE_URL": "https://openrouter.ai/api"})
    route = respx_mock.post("https://openrouter.ai/api/alpha/decisions").respond(200, json=JEV_RESP)
    out = await decide(cfg, REQ)
    assert route.called and "state" in json.loads(route.calls.last.request.content)
    assert out["model"] == "typesafe/jev-1.14-20261101"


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


async def test_non_json_success_body(respx_mock):
    respx_mock.post(CFG.endpoint()).respond(200, text="not json")
    with pytest.raises(DecisionError, match="unexpected response shape"):
        await decide(CFG, REQ)


async def test_bad_shape(respx_mock):
    respx_mock.post(CFG.endpoint()).respond(200, json={"nope": 1})
    with pytest.raises(DecisionError, match="unexpected response shape"):
        await decide(CFG, REQ)


async def test_errors_never_leak_key_or_evidence(respx_mock):
    respx_mock.post(CFG.endpoint()).respond(400, json={"error": {"message": "bad"}})
    with pytest.raises(DecisionError) as e:
        await decide(CFG, REQ)
    assert "sk-x" not in str(e.value) and "charged twice" not in str(e.value)


async def test_redirect_is_reported_not_followed(respx_mock):
    respx_mock.post(CFG.endpoint()).respond(302, headers={"Location": "https://elsewhere.example/v1/decisions"})
    other = respx_mock.post("https://elsewhere.example/v1/decisions")
    with pytest.raises(DecisionError, match="openai returned 302: Found"):
        await decide(CFG, REQ)
    assert not other.called


async def test_detail_string_error_message(respx_mock):
    respx_mock.post(CFG.endpoint()).respond(400, json={"detail": "unknown model"})
    with pytest.raises(DecisionError, match="openai returned 400: unknown model"):
        await decide(CFG, REQ)


async def test_detail_validation_list_uses_loc_and_msg_only(respx_mock):
    respx_mock.post(CFG.endpoint()).respond(422, json={"detail": [
        {"loc": ["body", "questions", "urgency", "score", "criteria"], "msg": "List should have at least 1 item",
         "type": "too_short", "input": "SECRET-EVIDENCE"}]})
    with pytest.raises(DecisionError) as e:
        await decide(CFG, REQ)
    assert str(e.value) == "openai returned 422: body.questions.urgency.score.criteria: List should have at least 1 item"


async def test_detail_object_error_message(respx_mock):
    respx_mock.post(CFG.endpoint()).respond(400, json={"detail": {"error_type": "api_usage_error",
                                                                  "message": "Unknown model: no-such-model"}})
    with pytest.raises(DecisionError, match="openai returned 400: Unknown model: no-such-model"):
        await decide(CFG, REQ)
