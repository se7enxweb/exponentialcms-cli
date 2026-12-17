"""A stand-in Exponential site for the tests: the content REST API, GraphQL (queries and the mutations the CLI
sends) and the OAuth endpoints, over a small fixed tree. Standard library only.

    python tests/mockserver.py 8765      serve on 127.0.0.1:8765 (the shell tests in containers use it)
"""

from __future__ import annotations

import base64
import copy
import hashlib
import json
import re
import sys
import threading
from email.parser import BytesParser
from email.policy import HTTP
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import parse_qs, urlencode, urlparse

TOKEN = "expk_testtesttest_0123456789012345678901234567890123456789"
HTML_BODY = (
    "<h3>Ingredients</h3><ul><li>Spinach</li><li>Oranges</li></ul>"
    '<p>Blend <strong>well</strong>, see <a href="https://example.com/x">the source</a>.</p>'
    "<table><tr><th>Item</th><th>Grams</th></tr><tr><td>Spinach</td><td>85</td></tr></table>"
)


def _item(loc_id: int, content_id: int, parent: int, alias: str, cls: str, name: str, depth: int,
          fields: Dict[str, Any], modified: str = "2024-05-01T10:00:00+00:00", hidden: bool = False,
          priority: int = 0) -> Dict[str, Any]:  # fmt: skip
    return {
        "id": content_id,
        "remoteId": f"r{content_id}",
        "classIdentifier": cls,
        "className": cls.replace("_", " ").title(),
        "name": name,
        "language": "eng-GB",
        "languages": ["eng-GB"],
        "mainLanguage": "eng-GB",
        "published": "2020-01-01T10:00:00+00:00",
        "modified": modified,
        "ownerId": 14,
        "sectionId": 1,
        "mainLocationId": loc_id,
        "url": f"http://site.test/{alias}",
        "location": {
            "id": loc_id,
            "remoteId": f"n{loc_id}",
            "parentId": parent,
            "contentId": content_id,
            "depth": depth,
            "pathString": "",
            "priority": priority,
            "hidden": hidden,
            "invisible": hidden,
            "urlAlias": alias,
            "href": f"http://site.test/api/content/v1/locations/{loc_id}",
            "childrenHref": f"http://site.test/api/content/v1/locations/{loc_id}/children",
        },  # fmt: skip
        "href": f"http://site.test/api/content/v1/content/{content_id}",
        "fields": fields,
    }


def tree() -> Dict[int, Dict[str, Any]]:
    img = lambda name, ext: {"alt": name, "url": f"http://site.test/var/storage/{name}.{ext}", "width": 640,  # noqa: E731
                             "height": 480, "mimeType": f"image/{ext}", "fileName": f"{name}.{ext}"}  # fmt: skip
    items = [
        _item(2, 1, 1, "", "folder", "Home", 1, {"name": "Home"}),
        _item(10, 100, 2, "recipes", "ng_category", "Recipes", 2, {"name": "Recipes"}, priority=1),
        _item(11, 101, 10, "recipes/power-up-smoothie", "ng_recipe", "Power-up Smoothie", 3,
              {"title": "Power-up Smoothie", "body": {"html": HTML_BODY}, "image": img("smoothie", "jpg"),
               "servings": 2}, modified="2026-12-01T10:00:00+00:00"),
        _item(12, 102, 10, "recipes/overnight-oatmeal", "ng_recipe", "Overnight Oatmeal", 3,
              {"title": "Overnight Oatmeal", "body": {"html": "<p>Oats.</p>"}, "image": None, "servings": 1}),
        _item(20, 200, 2, "blog", "folder", "Blog", 2, {"name": "Blog"}, priority=2),
        _item(21, 201, 20, "blog/hello-world", "article", "Hello World", 3,
              {"title": "Hello World", "author": "Jane Doe", "body": {"html": "<p>Hi.</p>"}}),
        _item(22, 202, 20, "blog/secret", "article", "Secret", 3,
              {"title": "Secret", "author": "Bob", "body": {"html": "<p>Psst.</p>"}}, hidden=True),
        _item(30, 300, 2, "media", "folder", "Media", 2, {"name": "Media"}, priority=3),
        _item(31, 301, 30, "media/images", "folder", "Images", 3, {"name": "Images"}),
        _item(32, 302, 31, "media/images/sunset", "image", "Sunset", 4, {"name": "Sunset", "image": img("sunset", "jpg")}),
        _item(33, 303, 31, "media/images/logo", "image", "Logo", 4, {"name": "Logo", "image": img("logo", "png")}),
        _item(40, 400, 2, "about", "article", "About us", 2,
              {"title": "About us", "author": "Team", "body": {"html": "<p>We are <em>small</em>.</p>"}}, priority=4),
    ]  # fmt: skip
    return {i["location"]["id"]: i for i in items}


CLASSES = [
    {"identifier": "folder", "name": "Folder", "container": True,
     "fields": [{"identifier": "name", "name": "Name", "datatype": "ezstring", "required": True}]},
    {"identifier": "ng_category", "name": "Category", "container": True,
     "fields": [{"identifier": "name", "name": "Name", "datatype": "ezstring", "required": True}]},
    {"identifier": "ng_recipe", "name": "Recipe", "container": False,
     "fields": [{"identifier": "title", "name": "Title", "datatype": "ezstring", "required": True},
                {"identifier": "body", "name": "Body", "datatype": "ezrichtext", "required": False},
                {"identifier": "image", "name": "Image", "datatype": "ezimage", "required": False},
                {"identifier": "servings", "name": "Servings", "datatype": "ezinteger", "required": False}]},
    {"identifier": "article", "name": "Article", "container": False,
     "fields": [{"identifier": "title", "name": "Title", "datatype": "ezstring", "required": True},
                {"identifier": "author", "name": "Author", "datatype": "ezstring", "required": False},
                {"identifier": "body", "name": "Body", "datatype": "ezrichtext", "required": False}]},
    {"identifier": "image", "name": "Image", "container": False,
     "fields": [{"identifier": "name", "name": "Name", "datatype": "ezstring", "required": True},
                {"identifier": "image", "name": "Image", "datatype": "ezimage", "required": True}]},
]  # fmt: skip


class State:
    def __init__(self) -> None:
        self.items = tree()
        self.graphql = True
        self.page_size: Optional[int] = None  # force small pages
        self.requests: List[Tuple[str, str]] = []
        self.mutations: List[Dict[str, Any]] = []
        self.uploads: List[Dict[str, Any]] = []
        self.challenges: Dict[str, str] = {}
        self.access_tokens = {TOKEN}
        self.lock = threading.Lock()

    def by_alias(self, alias: str) -> Optional[Dict[str, Any]]:
        for item in self.items.values():
            if item["location"]["urlAlias"] == alias:
                return item
        return None

    def children(self, parent: int, depth: int = 1) -> List[Dict[str, Any]]:
        out = []
        base = self.items[parent]["location"]["depth"]
        for item in sorted(self.items.values(), key=lambda i: (i["location"]["urlAlias"])):
            d = item["location"]["depth"] - base
            if 1 <= d <= depth and self._below(item, parent):
                out.append(item)
        return out

    def _below(self, item: Dict[str, Any], parent: int) -> bool:
        p = item["location"]["parentId"]
        while p in self.items:
            if p == parent:
                return True
            p = self.items[p]["location"]["parentId"]
        return False


class Handler(BaseHTTPRequestHandler):
    state: State

    def log_message(self, format: str, *args: Any) -> None:
        pass

    def _json(self, status: int, body: Any, headers: Optional[Dict[str, str]] = None) -> None:
        data = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("X-Exponential-Schema", "mock00000000")
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(data)

    def _problem(self, status: int, detail: str) -> None:
        self._json(status, {"type": "urn:exponential:problem", "title": "x", "status": status, "detail": detail})

    def _signed_in(self) -> bool:
        auth = self.headers.get("Authorization", "")
        return auth.startswith("Bearer ") and auth[7:] in self.state.access_tokens

    def do_GET(self) -> None:
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        self.state.requests.append(("GET", self.path))
        if self.headers.get("Authorization") and not self._signed_in():
            self._json(401, {"error": "invalid_token"})
            return
        path = url.path
        api = "/api/content/v1"
        if path == "/oauth/authorize":
            self.state.challenges[q["redirect_uri"]] = q.get("code_challenge", "")
            target = q["redirect_uri"] + "?" + urlencode({"code": "testcode", "state": q.get("state", "")})
            self.send_response(302)
            self.send_header("Location", target)
            self.end_headers()
            return
        if path == "/api/openapi.json":
            self._json(200, {"openapi": "3.1.0", "paths": {"/version": {"get": {"operationId": "getVersion"}}}})
            return
        if path == api + "/version":
            self._json(200, {"api": 1, "schemaHash": "mock00000000", "kernel": "6.0.15mock", "siteaccess": "site",
                             "classes": len(CLASSES), "graphql": {"enabled": self.state.graphql,
                             "url": "http://site.test/api/graphql", "schemaHash": "gql000000000"}})  # fmt: skip
            return
        if path == api + "/resolve":
            # urlAlias, as the kernel takes it; path is its deprecated name
            alias = (q.get("urlAlias") or q.get("path") or "").strip("/")
            item = self.state.by_alias(alias)
            if item is None:
                self._problem(404, f"No location at /{alias}.")
            else:
                self._json(200, item)
            return
        m = re.fullmatch(api + r"/locations/(\d+)(/children)?", path)
        if m:
            lid = int(m.group(1))
            if lid not in self.state.items:
                self._problem(404, f"No location {lid}.")
                return
            if not m.group(2):
                self._json(200, self.state.items[lid])
                return
            items = self.state.children(lid, int(q.get("depth", "1")))
            if q.get("class"):
                items = [i for i in items if i["classIdentifier"] in q["class"].split(",")]
            if q.get("sort") == "NAME":
                items.sort(key=lambda i: i["name"])
            elif q.get("sort") == "MODIFIED":
                items.sort(key=lambda i: i["modified"])
            elif q.get("sort") == "PATH":
                items.sort(key=lambda i: (i["location"]["depth"], i["location"]["urlAlias"]))
            else:
                items.sort(key=lambda i: (i["location"]["priority"], i["location"]["urlAlias"]))
            if q.get("order") == "DESC":
                items.reverse()
            self._page(items, q)
            return
        m = re.fullmatch(api + r"/content/(\d+)", path)
        if m:
            found = [i for i in self.state.items.values() if i["id"] == int(m.group(1))]
            self._json(200, found[0]) if found else self._problem(404, "No content.")
            return
        if path == api + "/classes":
            if not self._signed_in():
                self._problem(403, "The schema is readable for signed-in requests only.")
                return
            self._json(200, {"items": CLASSES, "schemaHash": "mock00000000"})
            return
        m = re.fullmatch(api + r"/classes/(\w+)", path)
        if m:
            found = [c for c in CLASSES if c["identifier"] == m.group(1)]
            if not self._signed_in():
                self._problem(403, "The schema is readable for signed-in requests only.")
            elif not found:
                self._problem(404, "No class.")
            else:
                self._json(200, found[0])
            return
        if path == api + "/search":
            words = q.get("q", "").lower().split()
            items = [i for i in self.state.items.values()
                     if all(w in json.dumps(i).lower() for w in words) and not i["location"]["hidden"]]  # fmt: skip
            if q.get("parentLocationId"):
                parent = int(q["parentLocationId"])
                items = [i for i in items if self.state._below(i, parent)]
            if q.get("class"):
                items = [i for i in items if i["classIdentifier"] in q["class"].split(",")]
            items.sort(key=lambda i: i["location"]["id"])
            self._page(items, q)
            return
        self._problem(404, "No route.")

    def _page(self, items: List[Dict[str, Any]], q: Dict[str, str]) -> None:
        limit = int(q.get("limit", "25"))
        if self.state.page_size:
            limit = min(limit, self.state.page_size)
        offset = int(q["cursor"]) if q.get("cursor") else int(q.get("offset", "0"))
        page = items[offset : offset + limit]
        nxt = str(offset + limit) if offset + limit < len(items) else None
        self._json(200, {"items": page, "total": len(items), "limit": limit, "offset": offset, "nextCursor": nxt,
                         "links": {"self": "", "next": None, "prev": None}})  # fmt: skip

    def do_POST(self) -> None:
        url = urlparse(self.path)
        length = int(self.headers.get("Content-Length", "0"))
        raw = self.rfile.read(length)
        self.state.requests.append(("POST", self.path))
        if url.path == "/api/auth/v1/oauth/token":
            form = {k: v[0] for k, v in parse_qs(raw.decode()).items()}
            if form.get("grant_type") == "authorization_code":
                challenge = self.state.challenges.get(form.get("redirect_uri", ""))
                digest = hashlib.sha256(form.get("code_verifier", "").encode()).digest()
                expected = base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
                if form.get("code") != "testcode" or challenge != expected:
                    self._json(400, {"error": "invalid_grant", "error_description": "bad code or verifier"})
                    return
                token = "oauth-access-1"
            elif form.get("grant_type") == "refresh_token" and form.get("refresh_token") == "oauth-refresh":
                token = "oauth-access-2"
            else:
                self._json(400, {"error": "unsupported_grant_type"})
                return
            self.state.access_tokens.add(token)
            self._json(200, {"access_token": token, "refresh_token": "oauth-refresh", "expires_in": 3600})
            return
        if url.path != "/api/graphql":
            self._problem(404, "No route.")
            return
        if self.headers.get("Authorization") and not self._signed_in():
            self._json(401, {"error": "invalid_token"})
            return
        ctype = self.headers.get("Content-Type", "")
        files: Dict[str, Tuple[str, bytes]] = {}
        if ctype.startswith("multipart/form-data"):
            msg = BytesParser(policy=HTTP).parsebytes(b"Content-Type: " + ctype.encode() + b"\r\n\r\n" + raw)
            fields: Dict[str, Any] = {}
            for part in msg.iter_parts():
                name = part.get_param("name", header="content-disposition")
                if part.get_filename():
                    files[str(name)] = (part.get_filename(), part.get_payload(decode=True))
                else:
                    fields[str(name)] = part.get_content()
            body = json.loads(fields["operations"])
            file_map = json.loads(fields["map"])
            for key, paths in file_map.items():
                for p in paths:
                    body["variables"][p.split(".", 1)[1]] = {"upload": key}
        else:
            body = json.loads(raw.decode())
        query: str = body.get("query", "")
        variables: Dict[str, Any] = body.get("variables") or {}
        if not self.state.graphql:
            self._json(404, {"errors": [{"message": "The API is switched off.", "extensions": {"code": "DISABLED"}}]})
            return
        if query.lstrip().startswith("mutation"):
            if not self._signed_in():
                self._json(200, {"errors": [{"message": "Sign in to change content.",
                                             "extensions": {"code": "FORBIDDEN"}}]})  # fmt: skip
                return
            self._mutation(query, variables, files)
            return
        data: Dict[str, Any] = {}
        if "currentUser" in query:
            data["currentUser"] = ({"id": 14, "login": "admin", "name": "Administrator", "anonymous": False,
                                    "signedInBy": "apikey"} if self._signed_in() else
                                   {"id": 10, "login": "anonymous", "name": "Anonymous User", "anonymous": True,
                                    "signedInBy": "anonymous"})  # fmt: skip
        if "translations" in query:
            data["translations"] = [{"code": "eng-GB", "name": "English (UK)"}, {"code": "ger-DE", "name": "German"}]
        self._json(200, {"data": data})

    def _mutation(self, query: str, variables: Dict[str, Any], files: Dict[str, Tuple[str, bytes]]) -> None:
        m = re.search(r"\{\s*(\w+)\(", query)
        name = m.group(1) if m else "?"
        record = {"name": name, "variables": copy.deepcopy(variables), "query": query}
        self.state.mutations.append(record)
        if name in ("uploadImage",):
            upload = variables.get("file") or {}
            fname, data = files.get(str(upload.get("upload")), ("", b""))
            self.state.uploads.append({"filename": fname, "size": len(data), "variables": variables})
        if name == "publishDraft" and variables.get("expected") not in (None, 1):
            self._json(200, {"errors": [{"message": "Another version was published.",
                                         "extensions": {"code": "CONFLICT"}}]})  # fmt: skip
            return
        if name in ("updateContent", "publishDraft", "moveContent", "hideContent", "revealContent", "deleteContent"):
            target = variables.get("id") or variables.get("node")
            if target is not None and not any(i["id"] == target or i["location"]["id"] == target
                                              for i in self.state.items.values()):  # fmt: skip
                self._json(200, {"errors": [{"message": "Not found.", "extensions": {"code": "NOT_FOUND"}}]})
                return
        status = {"createContent": "PUBLISHED", "updateContent": "PUBLISHED", "publishDraft": "PUBLISHED",
                  "discardDraft": "DELETED", "uploadImage": "PUBLISHED", "uploadFromUrl": "PUBLISHED",
                  "moveContent": "DONE", "hideContent": "DONE", "revealContent": "DONE",
                  "deleteContent": "TRASHED"}.get(name, "DONE")  # fmt: skip
        if variables.get("publish") is False:
            status = "DRAFT"
        payload = {"status": status, "contentId": 999, "nodeId": 9999, "version": 2,
                   "content": {"name": "New", "url": "http://site.test/new"}}  # fmt: skip
        self._json(200, {"data": {name: payload}})


def serve(port: int = 0) -> Tuple[ThreadingHTTPServer, State]:
    state = State()
    handler = type("BoundHandler", (Handler,), {"state": state})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server, state


if __name__ == "__main__":
    srv, _ = serve(int(sys.argv[1]) if len(sys.argv) > 1 else 8765)
    print(f"mock site on http://127.0.0.1:{srv.server_address[1]}", flush=True)
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        pass
