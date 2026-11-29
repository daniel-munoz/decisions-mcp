import pytest

from decisions_mcp.config import ConfigError, load_config
from fixtures import BASE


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


def test_jev_native_typesafe_endpoint_used_as_is():
    c = load_config({**BASE, "DECISIONS_PROVIDER": "jev", "DECISIONS_BASE_URL": "https://api.typesafe.ai/v1/systemone"})
    assert c.endpoint() == "https://api.typesafe.ai/v1/systemone"
