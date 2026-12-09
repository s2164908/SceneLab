"""The grounded Study 3a arm's source tools: programmatic, read-only, allowlisted (03 §11.3 step 2; S3-B37).

The Asset Scout and the Asset Surveyor reach asset sources only through these tools: Poly Haven's API
(CC0 props and textures, metric dimensions, polycounts), Kenney's kit pages (CC0; the operator
downloads by hand), GitHub's search and licence APIs and raw files (URDFs, LICENSE texts), the OpenUPM
registry, and the Creative Commons legal code.  Every tool is an HTTP GET to a host on
:data:`ALLOWED_HOSTS`; any other URL is refused before a request is made, and the Unity Asset Store is
named in the refusal: agents never query it by any route (03 §11.1; the Store terms ban automated
access).  Nothing fetched is executed: a body is decoded as text or JSON and trimmed for the model.

Each fetch leaves a :class:`Retrieval` (URL, status, time, SHA-256 of the bytes), numbered ``r001``...
in the order made; a draft cites retrieval ids, and the Surveyor's report has every cited retrieval
fetched again by code (:meth:`SourceTools.recheck`).  Within one need, a URL is fetched once and served
from memory after that (the retrieval is the same), so a model cannot inflate its evidence by
re-asking.  The fetcher is injected, so every test runs offline.
"""

from __future__ import annotations

import base64
import html
import json
import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Final
from urllib.parse import quote, urlencode, urlsplit

from scenelab.contracts.common import sha256_hex
from scenelab.contracts.v2.study3 import Recheck, Retrieval

ALLOWED_HOSTS: Final = frozenset(
    {
        "api.polyhaven.com",
        "polyhaven.com",
        "kenney.nl",
        "api.github.com",
        "raw.githubusercontent.com",
        "package.openupm.com",
        "creativecommons.org",
    }
)
STORE_HOSTS: Final = ("assetstore.unity.com", "unity.com", "u3d.as")
MAX_BYTES: Final = 4 * 1024 * 1024  # a larger body is cut here (and its hash is of what was read)
TOOL_CHARS: Final = 6000  # what one tool result shows the model
MAX_RESULTS: Final = 10
USER_AGENT: Final = "SceneLab-Study3-scout/1.0 (research prototype; read-only)"

Fetcher = Callable[[str], tuple[int, bytes]]  # url -> (HTTP status, body)


class RefusedUrl(ValueError):
    """A URL outside the allowlist: no request was made."""


def check_url(url: str) -> str:
    parts = urlsplit(url)
    host = (parts.hostname or "").lower()
    if any(host == s or host.endswith("." + s) for s in STORE_HOSTS):
        raise RefusedUrl(
            "the Unity Asset Store is never queried by an agent; write a search string for a human"
        )
    if parts.scheme != "https" or host not in ALLOWED_HOSTS:
        raise RefusedUrl(
            f"host {host or '?'} is not an allowed source ({', '.join(sorted(ALLOWED_HOSTS))})"
        )
    return url


def httpx_fetcher(timeout_s: float = 30.0) -> Fetcher:
    """A real fetcher: one GET, redirects followed only within the allowlist, the body cut at
    :data:`MAX_BYTES`."""
    import httpx

    def fetch(url: str) -> tuple[int, bytes]:
        current = check_url(url)
        with httpx.Client(timeout=timeout_s, headers={"User-Agent": USER_AGENT}) as client:
            for _ in range(4):
                with client.stream("GET", current) as resp:
                    if resp.is_redirect and resp.headers.get("location"):
                        current = check_url(str(resp.url.join(resp.headers["location"])))
                        continue
                    body = bytearray()
                    for chunk in resp.iter_bytes():
                        body.extend(chunk)
                        if len(body) >= MAX_BYTES:
                            break
                    return resp.status_code, bytes(body[:MAX_BYTES])
        raise RefusedUrl("too many redirects")

    return fetch


def _now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _trim(text: str, limit: int = TOOL_CHARS) -> str:
    return text if len(text) <= limit else text[:limit] + f"\n[... cut at {limit} characters]"


def html_text(body: bytes) -> str:
    """A page's visible text: scripts and styles removed, tags dropped, whitespace collapsed."""
    raw = body.decode("utf-8", errors="replace")
    raw = re.sub(r"(?is)<(script|style|noscript)\b.*?</\1>", " ", raw)
    return re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", raw))).strip()


def _json(body: bytes) -> Any:
    return json.loads(body.decode("utf-8", errors="replace"))


def polyhaven_dimensions(value: Any) -> dict[str, float] | None:
    """Poly Haven's ``dimensions`` (millimetres, Blender's z-up axes) as width, depth and height.
    Checked against the admitted Poly Haven assets' measured boxes (``catalogue/apartment_v1``:
    ``ArmChair_01`` lists 848, 766, 1065 and is 1.065 m tall)."""
    if not isinstance(value, list) or len(value) != 3:
        return None
    try:
        x, y, z = (float(v) for v in value)
    except (TypeError, ValueError):
        return None
    return {"width": round(x, 1), "depth": round(y, 1), "height": round(z, 1)}


def _tokens(query: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", query.lower()) if t]


TOOLS: Final[list[dict[str, Any]]] = [
    {
        "name": "polyhaven_search",
        "description": (
            "Search Poly Haven's catalogue (CC0) by words matched against asset ids, names, tags and"
            " categories. Returns matching assets with categories, polycount and dimensions in"
            " millimetres labelled width, depth and height (the API lists them in Blender's z-up"
            " order: x is width, y is depth, z is height)."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "words to match"},
                "asset_type": {"type": "string", "enum": ["models", "textures"]},
            },
            "required": ["query", "asset_type"],
        },
    },
    {
        "name": "polyhaven_info",
        "description": (
            "Poly Haven's full record of one asset by its id (the API's /info/{id}). Its"
            " dimensions list is millimetres in Blender's z-up order: width, depth, height."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"asset_id": {"type": "string"}},
            "required": ["asset_id"],
        },
    },
    {
        "name": "polyhaven_files",
        "description": (
            "The file formats and resolutions Poly Haven serves for one asset (the API's"
            " /files/{id}), summarised: format, resolution, file size."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"asset_id": {"type": "string"}},
            "required": ["asset_id"],
        },
    },
    {
        "name": "kenney_page",
        "description": (
            "The text of one Kenney asset page, https://kenney.nl/assets/<slug> (tags, file count,"
            " licence line). Kenney has no API; pages list kits, not single models."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"slug": {"type": "string"}},
            "required": ["slug"],
        },
    },
    {
        "name": "github_search",
        "description": (
            "Search GitHub repositories (the search API). Returns full names, descriptions, the"
            " licence GitHub detected, stars and the default branch."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "github_license",
        "description": (
            "The licence GitHub detects for a repository (owner/name): its SPDX id, the licence"
            " file's path and its text."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"repo": {"type": "string", "description": "owner/name"}},
            "required": ["repo"],
        },
    },
    {
        "name": "github_file",
        "description": (
            "A raw file from a GitHub repository (owner/name, a path, a branch, tag or commit;"
            " the default branch when ref is omitted), as text."
        ),
        "input_schema": {
            "type": "object",
            "properties": {
                "repo": {"type": "string"},
                "path": {"type": "string"},
                "ref": {"type": "string"},
            },
            "required": ["repo", "path"],
        },
    },
    {
        "name": "openupm_search",
        "description": "Search the OpenUPM package registry by text: package names, versions, descriptions.",
        "input_schema": {
            "type": "object",
            "properties": {"query": {"type": "string"}},
            "required": ["query"],
        },
    },
    {
        "name": "fetch_url",
        "description": (
            "GET one page or file on an allowed source host (api.polyhaven.com, polyhaven.com,"
            " kenney.nl, api.github.com, raw.githubusercontent.com, package.openupm.com,"
            " creativecommons.org) as text. Any other host is refused."
        ),
        "input_schema": {
            "type": "object",
            "properties": {"url": {"type": "string"}},
            "required": ["url"],
        },
    },
]
TOOL_NAMES: Final = frozenset(t["name"] for t in TOOLS)


@dataclass
class SourceTools:
    """The source tools of one need's grounded answer (Scout and Surveyor share one numbering)."""

    fetch: Fetcher
    clock: Callable[[], str] = _now
    retrievals: list[Retrieval] = field(default_factory=list)
    bodies: dict[str, bytes] = field(default_factory=dict)  # retrieval id -> the bytes read
    _by_url: dict[str, str] = field(default_factory=dict)

    # -- fetching ----------------------------------------------------------------------------------
    def get(self, tool: str, url: str) -> tuple[Retrieval, bytes]:
        if url in self._by_url:
            rid = self._by_url[url]
            return next(r for r in self.retrievals if r.retrieval_id == rid), self.bodies[rid]
        check_url(url)
        rid = f"r{len(self.retrievals) + 1:03d}"
        try:
            status, body = self.fetch(url)
            error = None
        except RefusedUrl:
            raise
        except Exception as exc:  # a failed fetch is a recorded retrieval, not a crash
            status, body, error = 0, b"", f"{type(exc).__name__}: {str(exc)[:200]}"
        body = body[:MAX_BYTES]
        rec = Retrieval(
            retrieval_id=rid,
            tool=tool,
            url=url,
            status=status,
            fetched_at=self.clock(),
            body_sha256=sha256_hex(body) if body else None,
            bytes=len(body),
            error=error,
        )
        self.retrievals.append(rec)
        self.bodies[rid] = body
        self._by_url[url] = rid
        return rec, body

    def recheck(self, rid: str) -> Recheck | None:
        """Fetch a cited retrieval's URL again, bypassing the memory (the Surveyor's re-check)."""
        rec = next((r for r in self.retrievals if r.retrieval_id == rid), None)
        if rec is None:
            return None
        try:
            status, body = self.fetch(rec.url)
        except Exception:  # a failed re-fetch is a recheck that does not hold
            status, body = 0, b""
        digest = sha256_hex(body[:MAX_BYTES]) if body else None
        return Recheck(
            retrieval_id=rid,
            url=rec.url,
            first_sha256=rec.body_sha256,
            recheck_sha256=digest,
            status=status,
            same=digest is not None and digest == rec.body_sha256,
        )

    def known(self, rid: str) -> bool:
        return any(r.retrieval_id == rid for r in self.retrievals)

    def text_of(self, rid: str) -> str:
        return self.bodies.get(rid, b"").decode("utf-8", errors="replace")

    def urls_seen(self) -> set[str]:
        return {r.url for r in self.retrievals}

    # -- the tools ---------------------------------------------------------------------------------
    def run(self, name: str, args: Mapping[str, Any]) -> str:
        """Run one tool; the result text starts with the retrieval id(s) it made or reused."""
        try:
            if name not in TOOL_NAMES:
                return f"error: unknown tool {name!r}"
            handler = getattr(self, f"_t_{name}")
            result: str = handler(**{k: str(v) for k, v in args.items()})
            return result
        except RefusedUrl as exc:
            return f"refused: {exc}"
        except TypeError as exc:
            return f"error: bad arguments ({exc})"
        except (ValueError, KeyError) as exc:
            return f"error: {type(exc).__name__}: {str(exc)[:200]}"

    def _head(self, rec: Retrieval) -> str:
        status = f"HTTP {rec.status}" if rec.status else f"failed ({rec.error})"
        return f"retrieval {rec.retrieval_id} {rec.url} {status}\n"

    def _t_polyhaven_search(self, query: str, asset_type: str = "models") -> str:
        if asset_type not in ("models", "textures"):
            raise ValueError("asset_type is models or textures")
        rec, body = self.get(
            "polyhaven_search", f"https://api.polyhaven.com/assets?type={asset_type}"
        )
        if rec.status != 200:
            return self._head(rec)
        words = _tokens(query)
        hits = []
        for aid, a in sorted(_json(body).items()):
            hay = " ".join(
                [
                    aid,
                    str(a.get("name", "")),
                    *map(str, a.get("tags", [])),
                    *map(str, a.get("categories", [])),
                ]
            ).lower()
            score = sum(1 for w in words if w in hay)
            if score:
                hits.append((-score, aid, a))
        hits.sort(key=lambda h: (h[0], h[1]))
        rows = [
            {
                "id": aid,
                "name": a.get("name"),
                "categories": a.get("categories"),
                "polycount": a.get("polycount"),
                "dimensions_mm": polyhaven_dimensions(a.get("dimensions")),
            }
            for _, aid, a in hits[:MAX_RESULTS]
        ]
        return self._head(rec) + _trim(json.dumps({"matches": rows, "total": len(hits)}))

    def _t_polyhaven_info(self, asset_id: str) -> str:
        rec, body = self.get(
            "polyhaven_info", f"https://api.polyhaven.com/info/{quote(asset_id, safe='')}"
        )
        text = body.decode("utf-8", errors="replace")
        if rec.status == 200:
            try:
                dims = polyhaven_dimensions(_json(body).get("dimensions"))
            except (ValueError, AttributeError):
                dims = None
            if dims is not None:
                text = "dimensions_mm " + json.dumps(dims) + "\n" + text
        return self._head(rec) + _trim(text)

    def _t_polyhaven_files(self, asset_id: str) -> str:
        rec, body = self.get(
            "polyhaven_files", f"https://api.polyhaven.com/files/{quote(asset_id, safe='')}"
        )
        if rec.status != 200:
            return self._head(rec)
        rows: list[dict[str, Any]] = []

        def walk(node: Any, path: list[str]) -> None:
            if isinstance(node, dict) and "url" in node and "size" in node:
                rows.append({"file": "/".join(path), "size": node.get("size")})
                return
            if isinstance(node, dict):
                for k, v in sorted(node.items()):
                    if k != "include":
                        walk(v, [*path, k])

        walk(_json(body), [])
        return self._head(rec) + _trim(json.dumps({"files": rows[:60], "total": len(rows)}))

    def _t_kenney_page(self, slug: str) -> str:
        if not re.fullmatch(r"[a-z0-9\-]{1,80}", slug):
            raise ValueError("a Kenney slug is lower-case letters, digits and hyphens")
        rec, body = self.get("kenney_page", f"https://kenney.nl/assets/{slug}")
        return self._head(rec) + _trim(html_text(body))

    def _t_github_search(self, query: str) -> str:
        url = "https://api.github.com/search/repositories?" + urlencode({"q": query, "per_page": 8})
        rec, body = self.get("github_search", url)
        if rec.status != 200:
            return self._head(rec) + _trim(body.decode("utf-8", errors="replace"), 400)
        rows = [
            {
                "repo": item.get("full_name"),
                "description": item.get("description"),
                "licence": (item.get("license") or {}).get("spdx_id"),
                "stars": item.get("stargazers_count"),
                "default_branch": item.get("default_branch"),
                "pushed_at": item.get("pushed_at"),
            }
            for item in _json(body).get("items", [])
        ]
        return self._head(rec) + _trim(json.dumps({"repositories": rows}))

    def _t_github_license(self, repo: str) -> str:
        if not re.fullmatch(r"[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+", repo):
            raise ValueError("repo is owner/name")
        rec, body = self.get("github_license", f"https://api.github.com/repos/{repo}/license")
        if rec.status != 200:
            return self._head(rec)
        data = _json(body)
        text = ""
        if data.get("encoding") == "base64":
            text = base64.b64decode(data.get("content", "")).decode("utf-8", errors="replace")
        out = {
            "spdx_id": (data.get("license") or {}).get("spdx_id"),
            "path": data.get("path"),
            "download_url": data.get("download_url"),
            "text": text,
        }
        return self._head(rec) + _trim(json.dumps(out))

    def _t_github_file(self, repo: str, path: str, ref: str = "HEAD") -> str:
        if not re.fullmatch(r"[A-Za-z0-9_.\-]+/[A-Za-z0-9_.\-]+", repo):
            raise ValueError("repo is owner/name")
        url = f"https://raw.githubusercontent.com/{repo}/{quote(ref, safe='')}/{quote(path.lstrip('/'))}"
        rec, body = self.get("github_file", url)
        return self._head(rec) + _trim(body.decode("utf-8", errors="replace"))

    def _t_openupm_search(self, query: str) -> str:
        url = "https://package.openupm.com/-/v1/search?" + urlencode({"text": query, "size": 8})
        rec, body = self.get("openupm_search", url)
        if rec.status != 200:
            return self._head(rec)
        rows = [
            {
                "name": o["package"].get("name"),
                "version": o["package"].get("version"),
                "description": o["package"].get("description"),
            }
            for o in _json(body).get("objects", [])
        ]
        return self._head(rec) + _trim(json.dumps({"packages": rows}))

    def _t_fetch_url(self, url: str) -> str:
        rec, body = self.get("fetch_url", check_url(url))
        text = (
            html_text(body)
            if b"<html" in body[:2000].lower()
            else body.decode("utf-8", errors="replace")
        )
        return self._head(rec) + _trim(text)
