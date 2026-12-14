"""Request-boundary regressions; no listening server or real mutations."""

import io
import json
import sys
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from webapp.handler import Handler
from webapp.request_security import request_error


def request(method, path, headers, body=None):
    handler = object.__new__(Handler)
    raw = json.dumps(body or {}).encode()
    handler.path = path
    handler.headers = {"Host": "127.0.0.1:8765", "Content-Length": str(len(raw)), **headers}
    handler.server = SimpleNamespace(server_address=("127.0.0.1", 8765))
    handler.rfile = io.BytesIO(raw)
    responses = []
    handler._send = lambda status, data, *args: responses.append((status, data))
    getattr(handler, "do_" + method)()
    return responses[0]


def test_foreign_origin_cannot_delete_reports():
    with patch("webapp.handler.delete_report") as delete:
        status, body = request("POST", "/api/delete", {
            "Origin": "https://foreign.example", "Content-Type": "text/plain"}, {"rel": "demo"})
    assert status == 403
    assert "Cross-origin" in json.loads(body)["error"]
    delete.assert_not_called()


def test_same_origin_and_cli_can_delete_selected_report():
    for headers in ({"Origin": "http://127.0.0.1:8765"}, {}):
        with patch("webapp.handler.delete_report", return_value=(True, None)) as delete:
            status, _ = request("POST", "/api/delete", headers, {"rel": "fixture"})
        assert status == 200
        delete.assert_called_once_with("fixture")


def test_rebound_host_cannot_read_or_mutate():
    for method in ("GET", "POST"):
        status, _ = request(method, "/api/delete", {"Host": "foreign.example:8765"})
        assert status == 403


def test_null_origin_wrong_port_and_malformed_authorities_are_refused():
    for headers in (
        {"Origin": "null"}, {"Origin": "http://127.0.0.1:9999"},
        {"Origin": "http://user@127.0.0.1:8765"},
        {"Host": "127.0.0.1:8765/path"}, {"Host": "127.0.0.1:invalid"},
        {"Sec-Fetch-Site": "cross-site"},
    ):
        assert request("POST", "/api/prompt", headers)[0] == 403


def test_localhost_alias_is_supported_and_missing_host_refused():
    assert request_error({"Host": "localhost:8765", "Origin": "http://localhost:8765"},
                         ("127.0.0.1", 8765), mutation=True) is None
    assert request_error({}, ("127.0.0.1", 8765)) is not None


def test_safe_api_get_still_works():
    with patch("webapp.handler.list_reports", return_value=[]):
        status, body = request("GET", "/api/reports", {})
    assert status == 200
    assert json.loads(body) == {"reports": []}


def test_account_changes_survive_analysis_and_keep_secrets_local(tmp_path, monkeypatch):
    import shlex
    import appconfig
    import pipeline

    path = tmp_path / "config.json"
    monkeypatch.setattr(appconfig, "REAL_PATH", str(path))
    path.write_text(json.dumps({
        "ikatago_command": "'/test path/ikatago' --platform all --username old --password 'old secret'",
        "deepseek_api_key": "${TEST_KEY}",
    }))
    monkeypatch.setenv("TEST_KEY", "private key")
    username = "user's <name>"
    password = "a 'secret' $TEST_KEY & \"b\""
    for name, new_password, expected in [(username, password, password), ("next", "", password)]:
        status, body = request("POST", "/api/ikatago", {}, {
            "username": name, "password": new_password})
        assert status == 200 and json.loads(body) == {"ok": True}
        cfg = pipeline.update_config(num_games=3)
        assert shlex.split(cfg["ikatago_command"]) == [
            "/test path/ikatago", "--platform", "all", "--username", name, "--password", expected]
        assert json.loads(path.read_text())["deepseek_api_key"] == "${TEST_KEY}"
        with patch("webapp.pages_misc.list_reports", return_value=[]):
            status, page = request("GET", "/prompt?embed=1", {})
        assert status == 200 and "secret" not in page and "private key" not in page
        assert "type='password'" in page and "Save prompt" in page
        assert ("user&#x27;s &lt;name&gt;" if name == username else "value='next'") in page


def test_account_default_config_and_environment(tmp_path, monkeypatch):
    import appconfig
    import shlex

    path = tmp_path / "config.json"
    monkeypatch.setattr(appconfig, "REAL_PATH", str(path))
    monkeypatch.delenv("IKATAGO_PASSWORD", raising=False)
    assert request("POST", "/api/ikatago", {}, {"username": "new"})[0] == 400
    assert not path.exists()
    monkeypatch.setenv("IKATAGO_PASSWORD", "from env 'with spaces'")
    assert request("POST", "/api/ikatago", {}, {"username": "new"})[0] == 200
    assert "from env" not in path.read_text()
    assert shlex.split(appconfig.load_config()["ikatago_command"])[-1] == "from env 'with spaces'"
