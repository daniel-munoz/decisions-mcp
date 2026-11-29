"""Release metadata must agree, or the publish workflow and MCP registry reject the release."""

import json
import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PYPROJECT = tomllib.loads((ROOT / "pyproject.toml").read_text())
SERVER = json.loads((ROOT / "server.json").read_text())


def test_server_json_versions_match_pyproject():
    version = PYPROJECT["project"]["version"]
    assert SERVER["version"] == version
    assert [p["version"] for p in SERVER["packages"]] == [version]


def test_server_json_package_is_this_pypi_project():
    (package,) = SERVER["packages"]
    assert package["registryType"] == "pypi"
    assert package["identifier"] == PYPROJECT["project"]["name"]


def test_readme_carries_mcp_name_for_registry_verification():
    readme = (ROOT / "README.md").read_text()
    assert re.search(rf"mcp-name: {re.escape(SERVER['name'])}(\s|-->)", readme)


def test_server_json_lists_every_config_variable():
    names = {v["name"] for v in SERVER["packages"][0]["environmentVariables"]}
    config = (ROOT / "src/decisions_mcp/config.py").read_text()
    assert names == set(re.findall(r'"(DECISIONS_[A-Z_]+)"', config))
