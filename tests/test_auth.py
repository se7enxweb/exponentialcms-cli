from __future__ import annotations

import json
import os
import stat
import sys
import threading
import urllib.request

from conftest import run
from mockserver import TOKEN


def test_api_key_login_status_logout(site, tmp_path):
    code, out, _ = run("auth", "login", "--api-key", "-", stdin=TOKEN + "\n")
    assert code == 0 and "as admin" in out
    cred_file = tmp_path / "config" / "credentials.json"
    assert json.loads(cred_file.read_text())["mock"]["token"] == TOKEN
    if os.name == "posix":
        assert stat.S_IMODE(cred_file.stat().st_mode) == 0o600
    code, out, _ = run("auth", "status")
    assert code == 0 and "admin" in out
    assert "anonymous" not in run("info")[1]
    assert run("auth", "logout")[0] == 0
    assert run("auth", "status")[0] == 4


def test_refused_key_is_not_kept(site):
    code, _, err = run("auth", "login", "--api-key", "expk_wrong")
    assert code == 4
    assert run("auth", "status")[0] == 4


def test_device_flow_is_unsupported(site):
    code, _, err = run("auth", "login", "--device")
    assert code == 6 and "G2" in err


def test_oauth_loopback(site, monkeypatch):
    url, _ = site

    def browser(address: str) -> bool:
        threading.Thread(target=lambda: urllib.request.urlopen(address, timeout=10).read(), daemon=True).start()
        return True

    monkeypatch.setattr("webbrowser.open", browser)
    code, out, err = run("auth", "login", "--oauth", "--client-id", "exp-cli")
    assert code == 0, err
    creds = json.loads((open(os.environ["EXP_CONFIG_DIR"] + "/credentials.json")).read())
    assert creds["mock"]["type"] == "oauth" and creds["mock"]["access_token"] == "oauth-access-1"
    _, out, _ = run("site", "list", "--json")
    assert json.loads(out)["mock"]["client_id"] == "exp-cli"


def test_oauth_refresh_after_401(site):
    from exponentialcms_cli import secrets

    secrets.put("mock", {"type": "oauth", "access_token": "expired", "refresh_token": "oauth-refresh",
                         "client_id": "exp-cli"})
    code, out, err = run("ls", "/")
    assert code == 0, err
    assert secrets.get("mock")["access_token"] == "oauth-access-2"


def test_profiles(site):
    url, _ = site
    assert run("site", "add", "other", url, "--no-check")[0] == 0
    _, out, _ = run("site", "list")
    assert "* " in out and "other" in out
    assert run("site", "use", "other")[0] == 0
    assert run("-P", "mock", "pwd")[0] == 0
    assert run("site", "remove", "other")[0] == 0
    assert run("site", "use", "other")[0] == 3
    assert run("site", "add", "mock", url)[0] == 2


def test_env_profile(site, monkeypatch, tmp_path):
    url, _ = site
    monkeypatch.setenv("EXP_CONFIG_DIR", str(tmp_path / "empty"))
    assert run("ls")[0] == 2
    monkeypatch.setenv("EXP_URL", url)
    assert run("ls")[0] == 0
    _ = sys
