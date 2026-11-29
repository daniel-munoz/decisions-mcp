import json

import pytest
from mcp import Client

from decisions_mcp import server
from decisions_mcp.config import ConfigError, load_config
from fixtures import BASE, CURL_QS, OPENAI_RESP

CFG = load_config(BASE)


@pytest.fixture
def config(monkeypatch):
    def set_config(value):
        monkeypatch.setattr(server, "CONFIG", value)
    set_config(CFG)
    return set_config


async def test_tool_listed_with_schema(config):
    async with Client(server.mcp) as client:
        tools = (await client.list_tools()).tools
        assert [t.name for t in tools] == ["decide"]
        schema = json.dumps(tools[0].input_schema)
        assert "predicate" in schema and "choices" in schema and "levels" in schema
        assert "batch" in tools[0].description.lower()


async def test_instructions_present(config):
    async with Client(server.mcp) as client:
        assert "decide" in client.instructions and "evidence" in client.instructions
        assert "0.6" in client.instructions and "0.35" in client.instructions


async def test_call_success(config, respx_mock):
    async with Client(server.mcp) as client:
        respx_mock.post(CFG.endpoint()).respond(200, json=OPENAI_RESP)
        r = await client.call_tool("decide", {"evidence": "x", "questions": CURL_QS})
        assert not r.is_error
        assert r.structured_content["answers"]["is_complaint"]["probability"] == 0.97


async def test_config_error_is_tool_error(config):
    config(ConfigError("DECISIONS_BASE_URL is required"))
    async with Client(server.mcp) as client:
        r = await client.call_tool("decide", {"evidence": "x", "questions": CURL_QS[:1]})
        assert r.is_error and "DECISIONS_BASE_URL" in r.content[0].text


async def test_validation_error_is_tool_error_and_no_http(config, respx_mock):
    async with Client(server.mcp) as client:
        route = respx_mock.post(CFG.endpoint())
        r = await client.call_tool("decide", {"evidence": "x", "questions": [CURL_QS[0], CURL_QS[0]]})
        assert r.is_error and "unique" in r.content[0].text and not route.called


async def test_provider_error_is_tool_error(config, respx_mock):
    async with Client(server.mcp) as client:
        respx_mock.post(CFG.endpoint()).respond(401, json={"error": {"message": "invalid api key"}})
        r = await client.call_tool("decide", {"evidence": "x", "questions": CURL_QS[:1]})
        assert r.is_error and "openai returned 401: invalid api key" in r.content[0].text


SECRET_QS = [{"name": "dup", "type": "predicate", "instructions": "SECRET?"}] * 2


async def test_validation_error_does_not_echo_questions(config):
    async with Client(server.mcp) as client:
        r = await client.call_tool("decide", {"evidence": "SECRET-EVIDENCE", "questions": SECRET_QS})
        assert r.is_error and "unique" in r.content[0].text
        assert "SECRET" not in r.content[0].text and "input_value" not in r.content[0].text


async def test_validation_error_not_logged(config, caplog):
    caplog.set_level("DEBUG")
    async with Client(server.mcp) as client:
        await client.call_tool("decide", {"evidence": "SECRET-EVIDENCE", "questions": SECRET_QS})
    assert "SECRET" not in caplog.text and "input_value" not in caplog.text


def test_server_log_level_is_quiet():
    assert server.mcp.settings.log_level == "WARNING"
