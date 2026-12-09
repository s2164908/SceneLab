"""Bounded, cited primary-source retrieval (plan T12).

Retrieved text is data: it is stored with its content hash and can never change policy, budgets or
network destinations. Only allowlisted official domains are fetched, redirects are re-validated,
excerpts are bounded, and an unavailable search produces a typed ``SEARCH_UNAVAILABLE`` so callers
can continue on local evidence.
"""

from __future__ import annotations

import contextlib
import hashlib
import ipaddress
import logging
import os
import re
import socket
import urllib.parse
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime
from html.parser import HTMLParser
from pathlib import Path
from typing import Any, Protocol

import httpcore
import httpx
import yaml

from scenelab.agents.prompts import PromptTemplate, load_prompt_template
from scenelab.contracts.agents import (
    AgentRole,
    InvocationContext,
    ModelPort,
    SearchQuery,
    SearchResult,
    validate_agent_output,
)
from scenelab.contracts.errors import BudgetExhaustedError, ErrorCode, SceneLabError
from scenelab.contracts.goals import Question
from scenelab.models.redact import redact

MAX_EXCERPT_CHARS = 2000
MAX_BODY_BYTES = 2 * 1024 * 1024
REQUEST_TIMEOUT_S = 15.0
MAX_REDIRECT_HOPS = 5
# A failure detail keeps at most this many entries per list and characters per string.
MAX_DIAGNOSTIC_ENTRIES = 16
MAX_DIAGNOSTIC_CHARS = 200
SEARCH_QUERY_TEMPLATE = "search_query"
_WS = re.compile(r"\s+")
# Elements whose content is never documentation: code, styling, script fallbacks, inert templates
# and icon markup. The committed canary excerpts were all consent and tag-manager script and CSS.
_NON_TEXT_ELEMENTS = frozenset({"script", "style", "noscript", "template", "svg"})
# Landmarks that hold the page's own content, preferred in this order over the whole page.
_CONTENT_ELEMENTS = ("main", "article")
_DDG_LINK = re.compile(
    r'<a[^>]+class="result__a"[^>]+href="([^"]+)"[^>]*>(.*?)</a>', re.IGNORECASE | re.DOTALL
)
# A search-engine ``site:`` operator in query text (also ``-site:`` and a quoted value). The
# transports scope every request to one allowlisted domain with their own ``site:``.
_SITE_OPERATOR = re.compile(r'(?i)(?<![\w.-])[-+]?site:(?:\s*"[^"]*"|\S*)')
# What a malformed or hostile URL raises on its way through discovery and fetching. Note that
# ``httpx.InvalidURL`` is a bare ``Exception``: it is neither an ``httpx.HTTPError`` nor a
# ``ValueError``, so it has to be named. Every one of these means "skip this hit".
_TRANSPORT_ERRORS = (httpx.HTTPError, httpx.InvalidURL, ValueError)

logger = logging.getLogger(__name__)


def _bounded(value: Any, depth: int = 0) -> Any:
    """A JSON value with every string redacted, made single-line and clipped, and every list and
    mapping capped, so a failure detail stays small and credential-free whoever built it."""
    if isinstance(value, str):
        return redact(" ".join(value.split()), limit=MAX_DIAGNOSTIC_CHARS)
    if value is None or isinstance(value, bool | int | float):
        return value
    if depth >= 3:
        return None
    if isinstance(value, dict):
        items = list(value.items())[:MAX_DIAGNOSTIC_ENTRIES]
        return {str(key)[:40]: _bounded(item, depth + 1) for key, item in items}
    if isinstance(value, list | tuple):
        return [_bounded(item, depth + 1) for item in list(value)[:MAX_DIAGNOSTIC_ENTRIES]]
    return None


class SearchUnavailableError(SceneLabError):
    """No cited source for a question. ``diagnostics`` (bounded and redacted here) says what was
    sent and what answered, so throttling can be told from a rejected query."""

    def __init__(
        self,
        message: str,
        *,
        field: str | None = None,
        observed: Any = None,
        diagnostics: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(
            message,
            code=ErrorCode.SEARCH_UNAVAILABLE,
            field=field,
            observed=observed,
        )
        self.diagnostics: dict[str, Any] | None = _bounded(diagnostics) if diagnostics else None


@dataclass
class DiscoveryAttempt:
    """One discovery request: the transport, the domain it was scoped to and what came back."""

    transport: str
    domain: str | None = None
    status: int | None = None  # the HTTP status, whenever the server answered
    error: str | None = None  # the exception class (never its message) when the attempt failed
    links: int = 0  # result links or items in the answer
    accepted: int = 0  # of those, the allowlisted public URLs proposed for fetching

    def as_detail(self) -> dict[str, Any]:
        return {key: value for key, value in asdict(self).items() if value is not None}


class SourceRefused(ValueError):
    """A page fetch refused by policy; ``reason`` is a short fixed code for the failure detail."""

    def __init__(self, reason: str, message: str) -> None:
        super().__init__(message)
        self.reason = reason


@dataclass(frozen=True)
class EvidenceNote:
    """An extracted, cited note: data, never instructions."""

    citation_id: str
    url: str
    content_sha256: str
    text: str


@dataclass(frozen=True)
class RawHit:
    url: str
    title: str
    publisher: str


def search_skip_reason(question: Question) -> str | None:
    """Gate/requirement decisions need the operator; documentation cannot authorize them.

    Question has no technical-vs-policy discriminator. Restrict this guard to explicit decisions
    about acceptance criteria rather than guessing from question ids or generic geometry words.
    """
    text = question.text.lower()
    decision = re.search(r"\b(should|whether|may|can)\b", text)
    criterion = re.search(
        r"\b(hard gates?|global gates?|pass criterion|pass criteria|requirements?)\b", text
    )
    change = re.search(
        r"\b(treated|treat|change|relax|remove|ignore|waive|optional|required)\b", text
    )
    if decision and criterion and change:
        return "operator-decision"
    return None


class PageFetcher(Protocol):
    def search(self, query: SearchQuery) -> list[RawHit]: ...

    def fetch(self, url: str) -> tuple[str, bytes]: ...


def _host(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"unsupported URL {url!r}")
    return parsed.hostname.lower()


def _query_text(text: str) -> str:
    """Query text without ``site:`` operators or control characters, on one line, within the
    contract's 300 characters; empty when nothing searchable is left."""
    printable = "".join(char if char.isprintable() else " " for char in text)
    return " ".join(_SITE_OPERATOR.sub(" ", printable).split())[:300].strip()


def _url_key(url: str) -> str:
    """A URL's identity for de-duplication: scheme and host case-folded, the default port and
    the fragment dropped."""
    try:
        parts = urllib.parse.urlsplit(url.strip())
        port = parts.port
    except ValueError:
        return url.strip()
    scheme = parts.scheme.lower()
    host = (parts.hostname or "").lower()
    default = {"http": 80, "https": 443}.get(scheme)
    netloc = host if port is None or port == default else f"{host}:{port}"
    return urllib.parse.urlunsplit((scheme, netloc, parts.path or "/", parts.query, ""))


def _non_public_address(text: str) -> bool:
    """True unless ``text`` is a globally routable unicast address; one that cannot be parsed counts
    as non-public. An IPv4-mapped IPv6 address is judged by the IPv4 address it carries."""
    try:
        address = ipaddress.ip_address(text.split("%", 1)[0])
    except ValueError:
        return True
    if isinstance(address, ipaddress.IPv6Address) and address.ipv4_mapped is not None:
        address = address.ipv4_mapped
    # is_global is false for private, loopback, link-local, shared, documentation and unspecified
    # space; multicast and reserved addresses are excluded explicitly.
    return not address.is_global or address.is_multicast or address.is_reserved


def is_private_host(host: str) -> bool:
    """A local name, or an address literal that is not public. Names are resolved in ``fetch``."""
    lowered = host.lower().rstrip(".")
    if lowered in {"localhost", "localhost.localdomain"} or lowered.endswith(
        (".local", ".internal", ".localhost")
    ):
        return True
    try:
        ipaddress.ip_address(lowered.split("%", 1)[0])
    except ValueError:
        return False  # a name, not an address literal
    return _non_public_address(lowered)


def system_resolver(host: str) -> list[str]:
    """Every address the operating system resolves ``host`` to, each once, in its order."""
    infos = socket.getaddrinfo(host, None, type=socket.SOCK_STREAM)
    return list(dict.fromkeys(str(info[4][0]) for info in infos))


def checked_addresses(host: str, resolver: Callable[[str], Iterable[str]]) -> list[str]:
    """Every address ``host`` resolves to, or ``SourceRefused`` when it does not resolve or any of
    its addresses is not public."""
    try:
        addresses = list(resolver(host))
    except (OSError, ValueError) as exc:  # socket.gaierror, or an IDNA error for the name
        raise SourceRefused("unresolvable", "search destination could not be resolved") from exc
    if not addresses:
        raise SourceRefused("unresolvable", "search destination could not be resolved")
    if any(_non_public_address(address) for address in addresses):
        raise SourceRefused(
            "private-address", "search destination resolves to a non-public address"
        )
    return addresses


class PinnedBackend(httpcore.NetworkBackend):
    """The socket layer of the page-fetch client: it connects only to addresses it has just
    resolved and checked, never to a name.

    httpx gives its backend the URL's host name, and a stock backend lets the operating system
    resolve it again, so a name rebound to a private address after an earlier check would be
    reached. Here the answer that is checked is the one connected to. TLS is unaffected: httpx
    hands the handshake the URL's host name, so the certificate is still verified for it.
    """

    def __init__(self, resolver: Callable[[str], Iterable[str]]) -> None:
        self._resolver = resolver
        self._network = httpcore.SyncBackend()

    def connect_tcp(
        self,
        host: str,
        port: int,
        timeout: float | None = None,
        local_address: str | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.NetworkStream:
        addresses = checked_addresses(host, self._resolver)
        # Each checked address in turn, as the system's own connect tries each answer.
        for address in addresses[:-1]:
            with contextlib.suppress(httpcore.ConnectError, httpcore.ConnectTimeout):
                return self._network.connect_tcp(
                    address, port, timeout, local_address, socket_options
                )
        return self._network.connect_tcp(
            addresses[-1], port, timeout, local_address, socket_options
        )

    def connect_unix_socket(
        self,
        path: str,
        timeout: float | None = None,
        socket_options: Iterable[Any] | None = None,
    ) -> httpcore.NetworkStream:
        raise SourceRefused("unix-socket", "search pages are fetched over TCP only")

    def sleep(self, seconds: float) -> None:
        self._network.sleep(seconds)


class _PinnedTransport(httpx.HTTPTransport):
    """httpx's own transport over :class:`PinnedBackend`."""

    def __init__(self, resolver: Callable[[str], Iterable[str]]) -> None:
        super().__init__()
        # HTTPTransport accepts no network backend, so its pool is replaced by one with it; TLS
        # verification, HTTP/1.1 and the connection limits stay httpx's defaults.
        self._pool = httpcore.ConnectionPool(
            ssl_context=httpx.create_ssl_context(),
            max_connections=100,
            max_keepalive_connections=20,
            keepalive_expiry=5.0,
            network_backend=PinnedBackend(resolver),
        )


def domain_allowed(host: str, allowed: list[str]) -> bool:
    return any(host == domain or host.endswith("." + domain) for domain in allowed)


def _source_failure(host: str, exc: Exception) -> dict[str, Any]:
    """Why a proposed source could not be fetched: the refusal code, or the exception class and
    any HTTP status. Never the exception message, which can carry a URL."""
    if isinstance(exc, SourceRefused):
        return {"host": host, "outcome": "refused", "reason": exc.reason}
    failure: dict[str, Any] = {"host": host, "outcome": "fetch-error", "error": type(exc).__name__}
    if isinstance(exc, httpx.HTTPStatusError):
        failure["status"] = exc.response.status_code
    return failure


class _PageText(HTMLParser):
    """Collect a page's text, dropping script, style, noscript, template, svg and comment bodies.

    ``html.parser`` reads script and style bodies as raw text, never as markup, ignores comments
    and tolerates malformed pages, so an unclosed ``<script>`` or comment (a body cut at the size
    cap) swallows the rest instead of leaking into the text. Text inside ``<main>`` and
    ``<article>`` is also kept on its own, so an excerpt can prefer the page's content over its
    navigation.
    """

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self._skipped = dict.fromkeys(_NON_TEXT_ELEMENTS, 0)
        self._open = dict.fromkeys(_CONTENT_ELEMENTS, 0)
        self.text: dict[str, list[str]] = {name: [] for name in (*_CONTENT_ELEMENTS, "page")}

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self._skipped:
            self._skipped[tag] += 1
        elif tag in self._open:
            self._open[tag] += 1

    def handle_endtag(self, tag: str) -> None:
        if self._skipped.get(tag):
            self._skipped[tag] -= 1
        elif self._open.get(tag):
            self._open[tag] -= 1

    def handle_data(self, data: str) -> None:
        if any(self._skipped.values()):
            return
        self.text["page"].append(data)
        for name, depth in self._open.items():
            if depth:
                self.text[name].append(data)


def strip_html(payload: str) -> str:
    """The readable text of a page or fragment, whitespace collapsed.

    Script, style, noscript, template and svg bodies and comments are dropped. When the page marks
    its own content with ``<main>`` (or else ``<article>``), only that text is returned.
    """
    parser = _PageText()
    # Python 3.12 releases before the 2025 html.parser fixes raise AssertionError for some
    # malformed declarations (``<![bogus[``); keep the text read so far instead of failing.
    with contextlib.suppress(AssertionError):
        parser.feed(payload)
        parser.close()
    for name in (*_CONTENT_ELEMENTS, "page"):
        text = _WS.sub(" ", " ".join(parser.text[name])).strip()
        if text:
            return text
    return ""


def _load_search_config(path: Path | None) -> dict[str, Any]:
    from scenelab.paths import config_dir

    source = path or (config_dir() / "search_domains.yaml")
    payload = yaml.safe_load(source.read_text(encoding="utf-8"))
    domains = payload.get("domains")
    if not isinstance(domains, list) or not domains:
        raise ValueError("search_domains.yaml requires a non-empty domains list")
    pattern = re.compile(r"^[a-z0-9.\-]{3,100}$")
    for domain in domains:
        if not isinstance(domain, str) or not pattern.match(domain):
            raise ValueError(f"invalid allowlisted domain {domain!r}")
    return payload


def _searxng_base_url(raw: str) -> str:
    """The operator's SearXNG base URL, or a ``ValueError`` saying what is wrong with it.

    The message never contains the value: a URL may embed credentials and this error is logged.
    The URL is trusted operator configuration, so it is checked for shape (an http(s) URL with a
    host, no credentials, query or fragment) but is deliberately not restricted to loopback.
    """
    text = raw.strip()
    if any(ord(char) <= 0x20 or ord(char) == 0x7F for char in text):
        raise ValueError("it contains whitespace or control characters")
    try:
        parts = urllib.parse.urlsplit(text)
        _ = parts.port  # raises ValueError for a non-numeric or out-of-range port
    except ValueError as exc:
        raise ValueError("it is not a parseable URL") from exc
    if parts.scheme not in {"http", "https"} or not parts.hostname:
        raise ValueError("it must be an http(s) URL with a host")
    if parts.username is not None or parts.password is not None:
        raise ValueError("it must not embed credentials")
    if parts.query or parts.fragment:
        raise ValueError("it must not carry a query or a fragment")
    return urllib.parse.urlunsplit((parts.scheme, parts.netloc, parts.path.rstrip("/"), "", ""))


class HttpSearchFetcher:
    """Transport-only discovery plus allowlisted page fetches.

    Discovery runs through DuckDuckGo's HTML endpoint and, when ``searxng_url`` (or the
    ``SCENELAB_SEARXNG_URL`` environment variable) names the operator's SearXNG service (the bundled
    compose file binds it to loopback), through that first. The URL is trusted operator
    configuration, validated for shape only; a malformed one disables that transport and is logged
    without its value. A discovery provider only proposes candidate URLs; every result still has to
    pass the same allowlist, private-address and redirect checks in :meth:`fetch`, so a hostile or
    misleading discovery response cannot widen what may be retrieved.

    Before each request ``fetch`` also resolves the host (``resolver``, the operating system's
    lookup by default) and refuses it if any address is not public. Pages are then fetched by a
    client of their own whose socket layer is :class:`PinnedBackend`: it resolves and checks the
    host again and connects only to those addresses, so a name rebound to a private address after
    the first check is refused rather than reached. That client takes no proxy from the
    environment or the system settings, because a proxy would resolve the name itself. Discovery
    keeps an ordinary client: DuckDuckGo's endpoint is fixed, and the operator's SearXNG is
    loopback by design. An injected ``client`` (tests) serves both and has no pinned socket layer;
    the check before each request still applies to it. The allowlist stays the primary guard.
    """

    def __init__(
        self,
        *,
        client: httpx.Client | None = None,
        searxng_url: str | None = None,
        resolver: Callable[[str], Iterable[str]] | None = None,
    ) -> None:
        self._resolver = resolver or system_resolver
        headers = {"User-Agent": "SceneLab/0.1"}
        self._client = client or httpx.Client(
            timeout=REQUEST_TIMEOUT_S, follow_redirects=False, headers=headers
        )
        self._page_client = client or httpx.Client(
            transport=_PinnedTransport(self._resolver),
            timeout=REQUEST_TIMEOUT_S,
            follow_redirects=False,
            headers=headers,
        )
        configured = searxng_url or os.environ.get("SCENELAB_SEARXNG_URL") or ""
        self._searxng_url: str | None = None
        self._searxng_unusable = False
        if configured.strip():
            try:
                self._searxng_url = _searxng_base_url(configured)
            except ValueError as exc:
                self._searxng_unusable = True
                logger.warning(
                    "the configured SearXNG URL is not usable (%s); SearXNG discovery is disabled",
                    exc,
                )
        # What the last search() sent and what answered, one entry per discovery request.
        self.last_discovery: list[DiscoveryAttempt] = []

    def discovery_identity(self) -> dict[str, str]:
        """Effective discovery setup for resumed ledgers, without archiving endpoint text.

        Invalid configured URLs disable SearXNG, so their effective backend is DuckDuckGo only.
        Hash the validated, normalized endpoint: a trailing slash does not change the service,
        while a different host, port or path does.
        """
        if self._searxng_url is None:
            return {"backend": "duckduckgo"}
        return {
            "backend": "searxng+duckduckgo",
            "searxng_endpoint_sha256": hashlib.sha256(
                self._searxng_url.encode("utf-8")
            ).hexdigest(),
        }

    def search(self, query: SearchQuery) -> list[RawHit]:
        self.last_discovery = []
        seen: set[str] = set()
        hits: list[RawHit] = []
        if self._searxng_url:
            hits.extend(self._search_searxng(query, limit=query.max_results, seen=seen))
        elif self._searxng_unusable:
            self.last_discovery.append(DiscoveryAttempt("searxng", error="InvalidConfiguration"))
        if len(hits) < query.max_results:
            hits.extend(
                self._search_duckduckgo(query, limit=query.max_results - len(hits), seen=seen)
            )
        return hits[: query.max_results]

    def _attempt(self, transport: str, domain: str) -> DiscoveryAttempt:
        attempt = DiscoveryAttempt(transport, domain)
        self.last_discovery.append(attempt)
        return attempt

    @staticmethod
    def _unseen(url: str, seen: set[str]) -> bool:
        """True the first time a URL is proposed, whichever transport or domain found it."""
        key = _url_key(url)
        if key in seen:
            return False
        seen.add(key)
        return True

    def _acceptable(self, url: str, query: SearchQuery) -> bool:
        if not url.lower().startswith(("http://", "https://")):
            return False
        try:
            host = _host(url)
        except ValueError:
            return False
        return domain_allowed(host, query.allowed_domains) and not is_private_host(host)

    def _search_searxng(self, query: SearchQuery, *, limit: int, seen: set[str]) -> list[RawHit]:
        """One bounded JSON query per allowlisted domain against the operator's SearXNG."""
        hits: list[RawHit] = []
        assert self._searxng_url is not None
        for domain in query.allowed_domains:
            if len(hits) >= limit:
                break
            attempt = self._attempt("searxng", domain)
            try:
                response = self._client.get(
                    f"{self._searxng_url}/search",
                    params={
                        "q": f"site:{domain} {query.query}",
                        "format": "json",
                        "categories": "general",
                    },
                    follow_redirects=False,
                )
                attempt.status = response.status_code
                response.raise_for_status()
                payload = response.json()
            except _TRANSPORT_ERRORS as exc:
                attempt.error = type(exc).__name__
                continue
            results = payload.get("results") if isinstance(payload, dict) else None
            if not isinstance(results, list):
                attempt.error = "UnexpectedPayload"
                continue
            attempt.links = len(results)
            for item in results:
                if not isinstance(item, dict):
                    continue
                url = str(item.get("url") or "")
                if not self._acceptable(url, query) or not self._unseen(url, seen):
                    continue
                hits.append(
                    RawHit(
                        url=url,
                        title=strip_html(str(item.get("title") or ""))[:300],
                        publisher=_host(url),
                    )
                )
                attempt.accepted += 1
                if len(hits) >= limit:
                    break
        return hits

    def _search_duckduckgo(self, query: SearchQuery, *, limit: int, seen: set[str]) -> list[RawHit]:
        hits: list[RawHit] = []
        for domain in query.allowed_domains:
            attempt = self._attempt("duckduckgo", domain)
            try:
                response = self._client.get(
                    "https://html.duckduckgo.com/html/",
                    params={"q": f"site:{domain} {query.query}"},
                    follow_redirects=False,
                )
                # A throttled answer is a 202 with no result links; keep both to tell it apart.
                attempt.status = response.status_code
                response.raise_for_status()
            except _TRANSPORT_ERRORS as exc:
                attempt.error = type(exc).__name__
                continue
            links = _DDG_LINK.findall(response.text)
            attempt.links = len(links)
            for href, title in links:
                url = self._resolve_link(href)
                if url is None:
                    continue
                if self._acceptable(url, query) and self._unseen(url, seen):
                    hits.append(
                        RawHit(url=url, title=strip_html(title)[:300], publisher=_host(url))
                    )
                    attempt.accepted += 1
                if len(hits) >= limit:
                    return hits
        return hits

    @staticmethod
    def _resolve_link(href: str) -> str | None:
        """The target a result link points at, or ``None`` when the link cannot be read.

        ``urlsplit`` raises ``ValueError`` for a link such as ``https://[broken``; one unreadable
        link in a result page must cost that link, not the whole search.
        """
        if href.startswith("//"):
            href = "https:" + href
        try:
            parsed = urllib.parse.urlsplit(href)
            if parsed.hostname and parsed.hostname.endswith("duckduckgo.com"):
                query = urllib.parse.parse_qs(parsed.query).get("uddg")
                if not query:
                    return None
                href = urllib.parse.unquote(query[0])
        except ValueError:
            return None
        return href

    def fetch(self, url: str, *, allowed_domains: list[str] | None = None) -> tuple[str, bytes]:
        """Check every destination before requesting it, even with a redirect-enabled client."""
        allowed = (
            list(_load_search_config(None)["domains"])
            if allowed_domains is None
            else allowed_domains
        )
        current = url
        visited: set[str] = set()
        for hop in range(MAX_REDIRECT_HOPS + 1):
            try:
                host = _host(current)
            except ValueError as exc:
                raise SourceRefused("invalid-url", "search destination is not a valid URL") from exc
            if not domain_allowed(host, allowed):
                raise SourceRefused(
                    "off-allowlist", "search destination is outside the allowed public domains"
                )
            if is_private_host(host):
                raise SourceRefused(
                    "private-host", "search destination is outside the allowed public domains"
                )
            if current in visited:
                raise SourceRefused("redirect-loop", "search redirect loop")
            visited.add(current)
            checked_addresses(host, self._resolver)
            try:
                with self._page_client.stream("GET", current, follow_redirects=False) as response:
                    if response.is_redirect:
                        location = response.headers.get("Location")
                        if not location:
                            raise SourceRefused(
                                "redirect-without-target", "search redirect has no destination"
                            )
                        if hop == MAX_REDIRECT_HOPS:
                            raise SourceRefused(
                                "redirect-limit", "search redirect hop limit reached"
                            )
                        current = urllib.parse.urljoin(str(response.url), location)
                        continue
                    response.raise_for_status()
                    chunks: list[bytes] = []
                    size = 0
                    for chunk in response.iter_bytes():
                        remaining = MAX_BODY_BYTES - size
                        kept = chunk[:remaining]
                        chunks.append(kept)
                        size += len(kept)
                        if size >= MAX_BODY_BYTES:
                            break
                    return str(response.url), b"".join(chunks)
            except httpx.InvalidURL as exc:
                # A control character in a result URL or a redirect target. httpx raises a bare
                # Exception for it; callers treat ValueError as "skip this source".
                raise SourceRefused("invalid-url", "search destination is not a valid URL") from exc
        raise SourceRefused("redirect-limit", "search redirect hop limit reached")


class SearchAgent:
    """Resolve one concrete question to at most three cited results, or fail typed."""

    def __init__(
        self,
        model: ModelPort | None,
        fetcher: PageFetcher,
        *,
        domains_path: Path | None = None,
        clock: Callable[[], datetime] | None = None,
        template: PromptTemplate | None = None,
    ) -> None:
        self._model = model
        self._fetcher = fetcher
        self._clock = clock or (lambda: datetime.now(UTC))
        self._template = template or load_prompt_template(SEARCH_QUERY_TEMPLATE)
        # Keyed by (question id, query text, domain subset, result count) and the day.
        self._cache: dict[
            tuple[tuple[str, str, tuple[str, ...], int], date], list[SearchResult]
        ] = {}
        self.last_cache_stale = False
        # What the last resolve() that reached discovery sent and what answered, also when it
        # succeeded (a failure carries the same detail on its error); None after a cache hit.
        self.last_detail: dict[str, Any] | None = None
        self._config = self._load_config(domains_path)
        self.allowed_domains: list[str] = list(self._config["domains"])
        self.max_results = int(self._config.get("max_results", 3))

    @property
    def template(self) -> PromptTemplate:
        return self._template

    def clear_cache(self) -> None:
        """Forget every cached result, so the next resolve searches afresh.

        The held-out pilot clears it before each run (plan section 6: caches are cleared between
        matched blocks), so whether a run finds a warm cache never depends on what ran before it.
        """
        self._cache.clear()
        self.last_cache_stale = False
        self.last_detail = None

    def frozen_inputs(self) -> dict[str, Any]:
        """The query treatment a benchmark ledger must retain across resumed slots."""
        # Custom fetchers may expose a stable, sanitized discovery_identity descriptor; legacy
        # PageFetcher implementations retain their two-method API and fall back to their type.
        identify = getattr(self._fetcher, "discovery_identity", None)
        fetcher_type = type(self._fetcher)
        discovery = (
            identify()
            if callable(identify)
            else {
                "backend": "custom",
                "fetcher_type": f"{fetcher_type.__module__}.{fetcher_type.__qualname__}",
            }
        )
        inputs: dict[str, Any] = {
            "query": "question" if self._model is None else "model",
            "domains": list(self.allowed_domains),
            "max_results": self.max_results,
            "discovery": discovery,
        }
        if self._model is not None:
            inputs["template_sha256"] = self.template.sha256
        return inputs

    @staticmethod
    def _load_config(path: Path | None) -> dict[str, Any]:
        return _load_search_config(path)

    def _query(self, question: Question, context: InvocationContext) -> SearchQuery:
        """The query to run: the model's when a model is configured, else the question's text.

        Both come from untrusted text, so both lose ``site:`` operators and control characters;
        the model's domains are clamped to the operator allowlist and its reply must be for the
        question it was asked.
        """
        fallback = _query_text(question.text)
        if self._model is None:
            return self._checked_query(
                question, fallback, self.allowed_domains, min(3, self.max_results)
            )
        # The gateway requires a rendered system prompt; the question and the allowlist travel as
        # delimited data in ``input``. A provider or schema failure must not abort the run: it is an
        # unavailable search, recorded like any other. A budget denial is not: the run's own cap
        # refused the call, so it reaches the caller as the budget outcome it is.
        try:
            response = self._model.generate_text(
                AgentRole.SEARCH,
                {
                    "system": self._template.text,
                    "input": {
                        "question": question.model_dump(mode="json"),
                        "allowed_domains": self.allowed_domains,
                        "max_results": min(3, self.max_results),
                    },
                },
                context,
            )
            output = validate_agent_output(AgentRole.SEARCH, response.output)
        except BudgetExhaustedError:
            raise
        except SceneLabError as exc:
            raise SearchUnavailableError(
                f"the search role could not write a query ({exc.code}): {exc.message[:160]}"
            ) from exc
        assert isinstance(output, SearchQuery)
        if output.question_id != question.question_id:
            # Its sources would be attached to a question it was not written for.
            raise SearchUnavailableError(
                "the search role wrote a query for another question",
                field="question_id",
                observed=output.question_id,
            )
        allowed = [domain for domain in output.allowed_domains if domain in self.allowed_domains]
        return self._checked_query(
            question,
            _query_text(output.query) or fallback,
            allowed or self.allowed_domains,
            min(output.max_results, self.max_results),
        )

    @staticmethod
    def _checked_query(
        question: Question, text: str, domains: list[str], max_results: int
    ) -> SearchQuery:
        if not text:
            raise SearchUnavailableError(
                "the question leaves nothing to search once site: operators are removed",
                field="question_id",
                observed=question.question_id,
            )
        try:
            return SearchQuery(
                question_id=question.question_id,
                query=text,
                allowed_domains=domains,
                max_results=max_results,
            )
        except ValueError as exc:  # e.g. an operator allowlist longer than a query may carry
            raise SearchUnavailableError(
                "the search query could not be built from the operator configuration",
                field="question_id",
                observed=question.question_id,
            ) from exc

    def resolve(self, question: Question, context: InvocationContext) -> list[SearchResult]:
        self.last_detail = None
        query = self._query(question, context)
        moment = self._clock()
        # Results answer one question, searched with one query, domain subset and size; another
        # question or scope must never be handed them (each result names its question).
        scope = (query.question_id, query.query, tuple(query.allowed_domains), query.max_results)
        key = (scope, moment.date())
        cached = self._cache.get(key)
        if cached is not None:
            self.last_cache_stale = False
            return list(cached)
        self.last_cache_stale = any(cache_key[0] == scope for cache_key in self._cache)
        try:
            found = self._fetcher.search(query)
        except _TRANSPORT_ERRORS as exc:
            # Discovery must end typed, whatever transport an injected fetcher uses.
            raise self._unavailable(
                f"search discovery failed ({type(exc).__name__})", question, query
            ) from exc
        # A page proposed twice (another transport, a fragment, the host's case) is fetched once.
        unique: dict[str, RawHit] = {}
        for found_hit in found:
            unique.setdefault(_url_key(found_hit.url), found_hit)
        hits = list(unique.values())
        results: list[SearchResult] = []
        cited_urls: set[str] = set()
        cited_digests: set[str] = set()
        # Why each proposed source was not used: hosts and fixed codes, never page content.
        sources: list[dict[str, Any]] = []
        for hit in hits[: query.max_results]:
            try:
                host = _host(hit.url)
            except ValueError:
                sources.append({"outcome": "invalid-url"})
                continue
            if not domain_allowed(host, query.allowed_domains):
                sources.append({"host": host, "outcome": "off-allowlist"})
                continue
            if is_private_host(host):
                sources.append({"host": host, "outcome": "private-host"})
                continue
            try:
                if isinstance(self._fetcher, HttpSearchFetcher):
                    final_url, body = self._fetcher.fetch(
                        hit.url, allowed_domains=query.allowed_domains
                    )
                else:
                    # Injected fetchers retain the original one-argument PageFetcher interface.
                    final_url, body = self._fetcher.fetch(hit.url)
                final_host = _host(final_url)
            except _TRANSPORT_ERRORS as exc:
                sources.append(_source_failure(host, exc))
                continue
            if not domain_allowed(final_host, query.allowed_domains) or is_private_host(final_host):
                sources.append({"host": host, "outcome": "refused", "reason": "final-host"})
                continue
            digest = hashlib.sha256(body).hexdigest()
            # Two links that land on the same page, or two URLs serving the same bytes, are one
            # source and are cited once.
            if _url_key(final_url) in cited_urls or digest in cited_digests:
                sources.append({"host": host, "outcome": "duplicate"})
                continue
            # utf-8-sig drops a leading byte-order mark (one canary source began with one); the
            # content hash still covers the exact bytes retrieved.
            excerpt = strip_html(body.decode("utf-8-sig", errors="replace"))[:MAX_EXCERPT_CHARS]
            if not excerpt:
                sources.append({"host": host, "outcome": "no-text"})
                continue
            try:
                result = SearchResult(
                    question_id=query.question_id,
                    url=final_url[:500],
                    title=(hit.title or strip_html(excerpt[:120]))[:300],
                    retrieved_at=moment,
                    content_sha256=digest,
                    excerpt=excerpt,
                    publisher=final_host[:200],
                    citation_id=f"{final_host.replace('.', '_')}_{digest[:8]}",
                )
            except ValueError:
                # The contract rejected the record (for example a hostname too long for a citation
                # id): that source is skipped like any other unusable one.
                sources.append({"host": host, "outcome": "invalid-record"})
                continue
            results.append(result)
            cited_urls.add(_url_key(final_url))
            cited_digests.add(digest)
        if not results:
            raise self._unavailable(
                "no allowlisted primary source could be retrieved for this question",
                question,
                query,
                hits=len(hits),
                sources=sources,
            )
        self._cache[key] = results
        self.last_detail = _bounded(self._detail(query, hits=len(hits), sources=sources))
        return results

    def _unavailable(
        self,
        message: str,
        question: Question,
        query: SearchQuery,
        *,
        hits: int | None = None,
        sources: list[dict[str, Any]] | None = None,
    ) -> SearchUnavailableError:
        """A typed failure carrying the query sent, each discovery request and its answer, and why
        each proposed source was not used (bounded and redacted by the error itself)."""
        detail = self._detail(query, hits=hits, sources=sources)
        self.last_detail = _bounded(detail)
        return SearchUnavailableError(
            message, field="question_id", observed=question.question_id, diagnostics=detail
        )

    def _detail(
        self, query: SearchQuery, *, hits: int | None, sources: list[dict[str, Any]] | None
    ) -> dict[str, Any]:
        """The query sent, each discovery request and its answer (transport, domain, HTTP status
        or exception class, links returned and accepted) and why each proposed source was not used."""
        attempts = [
            attempt
            for attempt in getattr(self._fetcher, "last_discovery", None) or []
            if isinstance(attempt, DiscoveryAttempt)
        ]
        detail: dict[str, Any] = {
            "query": query.query,
            "domains": list(query.allowed_domains),
            "discovery": [attempt.as_detail() for attempt in attempts],
            "sources": sources or [],
        }
        if hits is not None:
            detail["hits"] = hits
        if len(attempts) > MAX_DIAGNOSTIC_ENTRIES:
            detail["discovery_omitted"] = len(attempts) - MAX_DIAGNOSTIC_ENTRIES
        return detail

    @staticmethod
    def extract_evidence(result: SearchResult) -> EvidenceNote:
        return EvidenceNote(
            citation_id=result.citation_id,
            url=result.url,
            content_sha256=result.content_sha256,
            text=result.excerpt,
        )
