"""The site: reads through the content REST API of ``exponentialcms-client``, writes through GraphQL.

Reads use the generated client's ``*_without_preload_content`` calls, so the JSON reaches the user exactly as the
site sent it (``--json`` output is the contract's own shape, field names included). Writes use the GraphQL
mutations of the kernel (``createContent``, ``updateContent``, ``publishDraft``, ``uploadImage`` ...) through the
same connection pool. When the kernel's REST contract grows write operations (G1), ``Capabilities`` sees them in
``/api/openapi.json`` and the write commands can prefer them; nothing is emulated where neither exists.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from typing import Any, Dict, Iterator, List, Optional, Sequence, Set, Tuple

import urllib3
from exponentialcms_client import ApiClient, ClassesApi, Configuration, ContentApi, ContractApi

from exponentialcms_cli import __version__, secrets
from exponentialcms_cli.config import JSON, Profile
from exponentialcms_cli.errors import (
    AUTH,
    CONFLICT,
    FAILURE,
    NETWORK,
    UNSUPPORTED,
    USAGE,
    CLIError,
    CredentialRefused,
    NotFound,
)

USER_AGENT = f"exponentialcms-cli/{__version__}"
PAGE = 100

GRAPHQL_ERROR_CODES = {
    "FORBIDDEN": AUTH,
    "UNAUTHENTICATED": AUTH,
    "NOT_FOUND": 3,
    "CONFLICT": CONFLICT,
    "BAD_USER_INPUT": USAGE,
    "DISABLED": UNSUPPORTED,
    "INTROSPECTION_DISABLED": AUTH,
}


@dataclass
class Capabilities:
    """What the site's contract offers, read from ``/version`` (and ``/api/openapi.json`` for G1)."""

    graphql: bool = False
    graphql_url: Optional[str] = None
    rest_writes: Set[str] = field(default_factory=set)  # operationIds of REST write operations (G1)
    kernel: Optional[str] = None


class Site:
    def __init__(self, profile: Profile, timeout: Optional[float] = None) -> None:
        self.profile = profile
        self.timeout = timeout or float(os.environ.get("EXP_TIMEOUT", "30"))
        self._credential = secrets.get(profile.name)
        conf = Configuration(host=profile.api_base + "/api/content/v1")
        if profile.insecure:
            conf.verify_ssl = False
        conf.access_token = self._token()
        self.client = ApiClient(conf)
        self.client.user_agent = USER_AGENT
        if profile.siteaccess:
            self.client.set_default_header("X-Siteaccess", profile.siteaccess)  # type: ignore[no-untyped-call]
        self.content = ContentApi(self.client)
        self.classes_api = ClassesApi(self.client)
        self.contract = ContractApi(self.client)
        self._version: Optional[JSON] = None
        self._loc_cache: Dict[int, JSON] = {}

    # -- credentials -------------------------------------------------------------------------------------------

    def _token(self) -> Optional[str]:
        cred = self._credential
        if not cred:
            return None
        if cred.get("type") == "oauth":
            return str(cred.get("access_token") or "") or None
        return str(cred.get("token") or "") or None

    @property
    def signed_in(self) -> bool:
        return self._token() is not None

    def _refresh(self) -> bool:
        """Refresh an OAuth access token once after a 401; answer whether it worked."""
        cred = self._credential
        if not cred or cred.get("type") != "oauth" or not cred.get("refresh_token"):
            return False
        from exponentialcms_cli.auth import refresh

        try:
            new = refresh(self, cred)
        except CLIError:
            return False
        self._credential = new
        secrets.put(self.profile.name, new)
        self.client.configuration.access_token = self._token()
        return True

    def headers(self) -> Dict[str, str]:
        out = {"User-Agent": USER_AGENT, "Accept": "application/json"}
        token = self._token()
        if token:
            out["Authorization"] = f"Bearer {token}"
        if self.profile.siteaccess:
            out["X-Siteaccess"] = self.profile.siteaccess
        return out

    # -- REST reads --------------------------------------------------------------------------------------------

    def _call(self, fn: Any, *args: Any, **kwargs: Any) -> Any:
        kwargs = {k: v for k, v in kwargs.items() if v is not None}
        if self.profile.language and "lang" not in kwargs and fn.__name__ != "get_version_without_preload_content":
            kwargs["lang"] = self.profile.language
        for attempt in (1, 2):
            try:
                resp = fn(*args, _request_timeout=self.timeout, **kwargs)
            except urllib3.exceptions.HTTPError as exc:
                raise CLIError(f"cannot reach {self.profile.url}: {exc}", NETWORK) from exc
            except Exception as exc:
                if type(exc).__name__ == "ApiException" and getattr(exc, "status", None) == 0:
                    raise CLIError(f"cannot reach {self.profile.url}: {exc}", NETWORK) from exc
                if type(exc).__name__ in ("ApiException", "ValidationError"):
                    raise CLIError(f"request refused by the client: {exc}", USAGE) from exc
                raise
            if resp.status == 401 and attempt == 1 and self._refresh():
                continue
            return self._decode(resp.status, resp.data, resp.headers.get("Content-Type", ""))
        raise CLIError("unreachable", FAILURE)  # pragma: no cover

    def _decode(self, status: int, data: bytes, ctype: str) -> Any:
        try:
            body = json.loads(data.decode("utf-8")) if data else None
        except ValueError:
            body = None
        if 200 <= status < 300:
            if body is None and data:
                raise CLIError(f"the site answered {status} with something that is not JSON ({ctype})", NETWORK)
            return body
        detail = ""
        if isinstance(body, dict):
            detail = str(
                body.get("detail") or body.get("title") or body.get("error_description") or body.get("error") or ""
            )
        detail = detail or f"HTTP {status}"
        if status == 404:
            raise NotFound(detail)
        if status == 401 and self.signed_in:
            raise CredentialRefused(f"the site refused the credential: {detail}", "sign in again: `exp auth login`")
        if status in (401, 403):
            hint = None if self.signed_in else "sign in: `exp auth login`"
            raise CLIError(detail, AUTH, hint)
        if status == 409:
            raise CLIError(detail, CONFLICT)
        if status == 400:
            raise CLIError(detail, USAGE)
        if status == 429:
            raise CLIError(f"the site's rate limit or request shield refused the request ({detail})", NETWORK,
                           "wait a minute, or sign in for a budget of your own")  # fmt: skip
        raise CLIError(f"the site answered {status}: {detail}", NETWORK)

    def version(self) -> JSON:
        if self._version is None:
            self._version = self._call(self.contract.get_version_without_preload_content)
        return self._version or {}

    def capabilities(self) -> Capabilities:
        v = self.version()
        gql = v.get("graphql") or {}
        caps = Capabilities(
            graphql=bool(gql.get("enabled")),
            graphql_url=gql.get("url"),
            kernel=v.get("kernel"),
        )
        try:
            doc = self._call(self.contract.get_open_api_document_without_preload_content)
        except CLIError:
            doc = None
        if isinstance(doc, dict):
            for ops in (doc.get("paths") or {}).values():
                for method, op in (ops or {}).items():
                    if method in ("post", "put", "patch", "delete") and isinstance(op, dict):
                        caps.rest_writes.add(str(op.get("operationId") or method))
        return caps

    def location(self, location_id: int) -> JSON:
        if location_id not in self._loc_cache:
            data = self._call(self.content.get_location_without_preload_content, location_id)
            self._loc_cache[location_id] = data
        return self._loc_cache[location_id]

    def content_object(self, content_id: int) -> JSON:
        return dict(self._call(self.content.get_content_without_preload_content, content_id))

    def by_remote_id(self, remote_id: str) -> JSON:
        return dict(self._call(self.content.get_content_by_remote_id_without_preload_content, remote_id))

    def resolve(self, path: str) -> JSON:
        data = self._call(self.content.resolve_path_without_preload_content, url_alias=path or "/", path=path or "/")
        loc = data.get("location") or {}
        if isinstance(loc.get("id"), int):
            self._loc_cache.setdefault(loc["id"], data)
        return dict(data)

    def children(
        self,
        location_id: int,
        sort: Optional[str] = None,
        order: Optional[str] = None,
        classes: Optional[Sequence[str]] = None,
        depth: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> Iterator[JSON]:
        """Every item below a location, page after page (``limit`` stops early)."""
        yield from self._pages(
            self.content.list_children_without_preload_content,
            location_id,
            limit,
            sort=sort,
            order=order,
            var_class=",".join(classes) if classes else None,
            depth=depth,
        )

    def search(
        self,
        text: str,
        classes: Optional[Sequence[str]] = None,
        parent: Optional[int] = None,
        limit: Optional[int] = None,
    ) -> Iterator[JSON]:
        yield from self._pages(
            self.content.search_without_preload_content,
            text,
            limit,
            var_class=",".join(classes) if classes else None,
            parent_location_id=parent,
        )

    def _pages(self, fn: Any, first: Any, limit: Optional[int], **kwargs: Any) -> Iterator[JSON]:
        cursor: Optional[str] = None
        seen = 0
        while True:
            size = PAGE if limit is None else max(1, min(PAGE, limit - seen))
            page = self._call(fn, first, limit=size, cursor=cursor, **kwargs)
            items = page.get("items") or []
            for item in items:
                yield item
                seen += 1
                if limit is not None and seen >= limit:
                    return
            cursor = page.get("nextCursor")
            if not cursor or not items:
                return

    def total(self, location_id: int) -> int:
        page = self._call(self.content.list_children_without_preload_content, location_id, limit=1)
        return int(page.get("total") or 0)

    def classes(self) -> List[JSON]:
        data = self._call(self.classes_api.list_classes_without_preload_content)
        items = data.get("items") if isinstance(data, dict) else data
        return list(items or [])

    def content_class(self, identifier: str) -> JSON:
        return dict(self._call(self.classes_api.get_class_without_preload_content, identifier))

    # -- GraphQL -----------------------------------------------------------------------------------------------

    def graphql_url(self) -> str:
        return self.profile.api_base + "/api/graphql"

    def graphql(
        self,
        query: str,
        variables: Optional[JSON] = None,
        files: Optional[List[Tuple[str, str, bytes, str]]] = None,
    ) -> JSON:
        """Run a GraphQL document.

        ``files`` are (variable path, file name, bytes, MIME type), sent as the GraphQL multipart request.
        """
        body: Any = None
        for attempt in (1, 2):
            headers = self.headers()
            try:
                if files:
                    file_map = {str(i): [path] for i, (path, _n, _d, _m) in enumerate(files)}
                    params: List[Tuple[str, Any]] = [
                        ("operations", json.dumps({"query": query, "variables": variables or {}})),
                        ("map", json.dumps(file_map)),
                    ]
                    for i, (_p, name, blob, mime) in enumerate(files):
                        params.append((str(i), (name, blob, mime)))
                    headers["Content-Type"] = "multipart/form-data"
                    resp = self.client.rest_client.request(  # type: ignore[no-untyped-call]
                        "POST", self.graphql_url(), headers=headers, post_params=params, _request_timeout=self.timeout
                    )
                else:
                    headers["Content-Type"] = "application/json"
                    resp = self.client.rest_client.request(  # type: ignore[no-untyped-call]
                        "POST",
                        self.graphql_url(),
                        headers=headers,
                        body={"query": query, "variables": variables or {}},
                        _request_timeout=self.timeout,
                    )
            except urllib3.exceptions.HTTPError as exc:
                raise CLIError(f"cannot reach {self.profile.url}: {exc}", NETWORK) from exc
            raw: bytes = bytes(resp.read() or b"")
            if resp.status == 401 and attempt == 1 and self._refresh():
                continue
            body = self._decode(resp.status, raw, resp.getheader("Content-Type", "") or "")
            break
        if not isinstance(body, dict):
            raise CLIError("the GraphQL answer is not a JSON object", NETWORK)
        errors = body.get("errors") or []
        if errors:
            first = errors[0] if isinstance(errors[0], dict) else {"message": str(errors[0])}
            code = str((first.get("extensions") or {}).get("code") or "")
            message = str(first.get("message") or "GraphQL error")
            exit_code = GRAPHQL_ERROR_CODES.get(code, FAILURE)
            if exit_code == 3:
                raise NotFound(message)
            hint = "sign in: `exp auth login`" if exit_code == AUTH and not self.signed_in else None
            raise CLIError(f"{message}" + (f" ({code})" if code else ""), exit_code, hint)
        data = body.get("data")
        return data if isinstance(data, dict) else {}

    def current_user(self) -> JSON:
        try:
            data = self.graphql("{ currentUser { id login name anonymous signedInBy } }")
        except CredentialRefused:
            raise
        except CLIError as exc:
            if exc.code in (AUTH, UNSUPPORTED, 3):
                return {"anonymous": not self.signed_in, "login": None, "unknown": True}
            raise
        return dict(data.get("currentUser") or {})
