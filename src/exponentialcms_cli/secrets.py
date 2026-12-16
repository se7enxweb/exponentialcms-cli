"""Credentials: the OS keyring through ``keyring``, else a file only the user may read (0600).

A credential is a JSON object: ``{"type": "apikey", "token": "expk_..."}`` or
``{"type": "oauth", "access_token": ..., "refresh_token": ..., "expires_at": ...}``.
``EXP_NO_KEYRING=1`` uses the file even where a keyring exists. ``EXP_TOKEN`` (or ``EXPONENTIAL_API_KEY``)
overrides the stored credential for one run and is never written anywhere.
"""

from __future__ import annotations

import json
import os
import sys
from typing import Any, Dict, Optional

from exponentialcms_cli.config import config_dir, read_json, write_json

SERVICE = "exponentialcms-cli"


def _keyring() -> Any:
    if os.environ.get("EXP_NO_KEYRING"):
        return None
    try:
        import keyring
        from keyring.backends import fail
    except Exception:  # not installed, or broken on this platform
        return None
    try:
        backend = keyring.get_keyring()
    except Exception:
        return None
    if isinstance(backend, fail.Keyring) or "null" in type(backend).__name__.lower():
        return None
    return keyring


def _file() -> Any:
    return config_dir() / "credentials.json"


def where() -> str:
    """Where credentials are kept now, for `exp auth status`."""
    ring = _keyring()
    if ring is not None:
        return f"keyring ({type(ring.get_keyring()).__name__})"
    return f"file {_file()} (0600)"


def get(profile: str) -> Optional[Dict[str, Any]]:
    token = os.environ.get("EXP_TOKEN") or os.environ.get("EXPONENTIAL_API_KEY")
    if token:
        return {"type": "apikey", "token": token, "source": "environment"}
    ring = _keyring()
    if ring is not None:
        try:
            raw = ring.get_password(SERVICE, profile)
        except Exception:
            raw = None
        if raw:
            try:
                value = json.loads(raw)
            except ValueError:
                value = None
            if isinstance(value, dict):
                return value
    value = read_json(_file()).get(profile)
    return value if isinstance(value, dict) else None


def put(profile: str, credential: Dict[str, Any]) -> str:
    """Store the credential; answer where it went."""
    ring = _keyring()
    if ring is not None:
        try:
            ring.set_password(SERVICE, profile, json.dumps(credential))
            _drop_from_file(profile)
            return "keyring"
        except Exception as exc:  # a locked or refusing keyring: fall back, say so
            print(f"exp: keyring refused ({exc}); using the credentials file", file=sys.stderr)
    data = read_json(_file())
    data[profile] = credential
    write_json(_file(), data, private=True)
    return str(_file())


def delete(profile: str) -> bool:
    removed = False
    ring = _keyring()
    if ring is not None:
        try:
            ring.delete_password(SERVICE, profile)
            removed = True
        except Exception:
            pass
    return _drop_from_file(profile) or removed


def _drop_from_file(profile: str) -> bool:
    data = read_json(_file())
    if profile not in data:
        return False
    del data[profile]
    write_json(_file(), data, private=True)
    return True
