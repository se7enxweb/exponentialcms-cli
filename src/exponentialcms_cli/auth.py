"""Signing in: a personal API key, or OAuth 2 with PKCE through a loopback redirect.

The loopback flow (RFC 8252): the CLI listens on ``http://127.0.0.1:<port>/callback``, opens the site's
``/oauth/authorize`` with an S256 code challenge in the browser, and exchanges the code at
``/api/auth/v1/oauth/token``. The site's administrator registers the CLI as an application (Setup > oAuth admin >
Applications) with that redirect address; ``--port`` fixes the port for sites that compare it exactly.
The device flow (RFC 8628, for machines without a browser) needs the kernel's G2 work; `--device` says so.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import json
import secrets as pysecrets
import time
import webbrowser
from typing import TYPE_CHECKING, Any, Dict, Tuple
from urllib.parse import parse_qs, urlencode, urlparse

import urllib3

from exponentialcms_cli.errors import AUTH, NETWORK, USAGE, CLIError

if TYPE_CHECKING:
    from exponentialcms_cli.api import Site

AUTHORIZE = "/oauth/authorize"
TOKEN = "/api/auth/v1/oauth/token"


def pkce_pair() -> Tuple[str, str]:
    verifier = base64.urlsafe_b64encode(pysecrets.token_bytes(48)).rstrip(b"=").decode("ascii")
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode("ascii")).digest()).rstrip(b"=")
    return verifier, challenge.decode("ascii")


def _post_token(site_url: str, fields: Dict[str, str], insecure: bool = False) -> Dict[str, Any]:
    pool = urllib3.PoolManager(cert_reqs="CERT_NONE" if insecure else "CERT_REQUIRED")
    try:
        resp = pool.request("POST", site_url.rstrip("/") + TOKEN, fields=fields, encode_multipart=False,
                            headers={"Accept": "application/json"}, timeout=30.0)  # fmt: skip
    except urllib3.exceptions.HTTPError as exc:
        raise CLIError(f"cannot reach {site_url}: {exc}", NETWORK) from exc
    try:
        body = json.loads(resp.data.decode("utf-8"))
    except ValueError:
        body = {}
    if resp.status != 200 or not isinstance(body, dict) or not body.get("access_token"):
        detail = body.get("error_description") or body.get("error") if isinstance(body, dict) else None
        raise CLIError(f"the token was refused: {detail or 'HTTP ' + str(resp.status)}", AUTH)
    return body


def _credential(body: Dict[str, Any], client_id: str) -> Dict[str, Any]:
    expires = body.get("expires_in")
    return {
        "type": "oauth",
        "client_id": client_id,
        "access_token": body["access_token"],
        "refresh_token": body.get("refresh_token"),
        "expires_at": int(time.time() + int(expires)) if expires else None,
    }


def refresh(site: Site, cred: Dict[str, Any]) -> Dict[str, Any]:
    body = _post_token(
        site.profile.url,
        {
            "grant_type": "refresh_token",
            "refresh_token": str(cred["refresh_token"]),
            "client_id": str(cred.get("client_id") or site.profile.client_id or ""),
        },  # fmt: skip
        site.profile.insecure,
    )
    new = _credential(body, str(cred.get("client_id") or ""))
    if not new.get("refresh_token"):
        new["refresh_token"] = cred.get("refresh_token")
    return new


class _Catcher(http.server.BaseHTTPRequestHandler):
    result: Dict[str, str] = {}

    def do_GET(self) -> None:  # noqa: N802 (the standard library's name)
        query = parse_qs(urlparse(self.path).query)
        if urlparse(self.path).path != "/callback":
            self.send_response(404)
            self.end_headers()
            return
        type(self).result = {k: v[0] for k, v in query.items()}
        ok = "code" in query
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        text = "Signed in. You can close this tab and go back to the terminal." if ok else "Sign-in failed."
        self.wfile.write(f"<!doctype html><title>exp</title><p>{text}</p>".encode())

    def log_message(self, format: str, *args: Any) -> None:
        pass


def oauth_loopback(site_url: str, client_id: str, port: int = 0, open_browser: bool = True,
                   insecure: bool = False, timeout: float = 300.0) -> Dict[str, Any]:  # fmt: skip
    if not client_id:
        raise CLIError("OAuth needs the application's client id", USAGE,
                       "register the CLI at Setup > oAuth admin > Applications, then --client-id ID")  # fmt: skip
    _Catcher.result = {}
    try:
        server = http.server.HTTPServer(("127.0.0.1", port), _Catcher)
    except OSError as exc:
        raise CLIError(f"cannot listen on 127.0.0.1:{port}: {exc}", USAGE) from exc
    redirect = f"http://127.0.0.1:{server.server_address[1]}/callback"
    verifier, challenge = pkce_pair()
    state = pysecrets.token_urlsafe(24)
    url = site_url.rstrip("/") + AUTHORIZE + "?" + urlencode({
        "client_id": client_id, "redirect_uri": redirect, "response_type": "code", "state": state,
        "code_challenge": challenge, "code_challenge_method": "S256",
    })  # fmt: skip
    print(f"exp: sign in in the browser; redirect address {redirect}")
    if not (open_browser and webbrowser.open(url)):
        print(f"exp: open this address: {url}")
    server.timeout = 1.0
    deadline = time.time() + timeout
    try:
        while not _Catcher.result and time.time() < deadline:
            server.handle_request()
    finally:
        server.server_close()
    result = _Catcher.result
    if not result:
        raise CLIError("no answer from the browser in time", AUTH)
    if result.get("state") != state:
        raise CLIError("the answer's state does not match: refused", AUTH)
    if "code" not in result:
        raise CLIError(f"sign-in refused: {result.get('error_description') or result.get('error')}", AUTH)
    body = _post_token(site_url, {"grant_type": "authorization_code", "client_id": client_id, "code": result["code"],
                                  "redirect_uri": redirect, "code_verifier": verifier}, insecure)  # fmt: skip
    return _credential(body, client_id)
