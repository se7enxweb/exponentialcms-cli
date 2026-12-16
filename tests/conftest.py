"""Every test runs against the stand-in site, with its own configuration, state and cache directories."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from typing import Iterator, List, Optional, Tuple

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from mockserver import TOKEN, State, serve  # noqa: E402

from exponentialcms_cli import cli  # noqa: E402

Result = Tuple[int, str, str]


@pytest.fixture()
def site(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Tuple[str, State]]:
    server, state = serve(0)
    url = f"http://127.0.0.1:{server.server_address[1]}"
    for name in ("CONFIG", "STATE", "CACHE"):
        monkeypatch.setenv(f"EXP_{name}_DIR", str(tmp_path / name.lower()))
    monkeypatch.setenv("EXP_NO_KEYRING", "1")
    for name in ("EXP_PROFILE", "EXP_URL", "EXP_TOKEN", "EXPONENTIAL_API_KEY", "NO_COLOR", "FORCE_COLOR", "PAGER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("EXP_PAGER", "cat")
    from exponentialcms_cli import classes_cache

    classes_cache._memory.clear()
    assert run("site", "add", "mock", url, "--use")[0] == 0
    yield url, state
    server.shutdown()


def run(*args: str, stdin: Optional[str] = None) -> Result:
    """Run `exp ARGS` in-process; answer (exit code, standard output, standard error)."""
    out, err = io.StringIO(), io.StringIO()
    old = sys.stdout, sys.stderr, sys.stdin
    sys.stdout, sys.stderr = out, err
    if stdin is not None:
        sys.stdin = io.StringIO(stdin)
    try:
        code = cli.main(list(args))
    finally:
        sys.stdout, sys.stderr, sys.stdin = old
    return code, out.getvalue(), err.getvalue()


def lines(text: str) -> List[str]:
    return [line for line in text.splitlines() if line.strip()]


@pytest.fixture()
def signed_in(site: Tuple[str, State], monkeypatch: pytest.MonkeyPatch) -> Tuple[str, State]:
    monkeypatch.setenv("EXP_TOKEN", TOKEN)
    return site
