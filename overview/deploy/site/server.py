"""Read-only static server for the live preview.

Serves the files in SITE_DIR only under /<token>/, where the token is read
from TOKEN_FILE. /robots.txt refuses all crawlers. Every other path is 404,
and directories are never listed. Only GET and HEAD are answered.

Runs inside the site container (Python 3.11, standard library only).
"""

from __future__ import annotations

import hmac
import os
import re
import sys
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

SITE_DIR = Path(os.environ.get("SITE_DIR", "/export/site"))
TOKEN_FILE = Path(os.environ.get("TOKEN_FILE", "/run/secrets/preview_token"))
PORT = int(os.environ.get("PORT", "8080"))
BIND = os.environ.get("BIND", "0.0.0.0")  # inside the container network only

TOKEN = TOKEN_FILE.read_text(encoding="ascii").strip()
if not re.fullmatch(r"[0-9a-f]{32,}", TOKEN):
    sys.exit("the token must be at least 32 lowercase hexadecimal characters")

HEX_RUN = re.compile(r"[0-9a-fA-F]{16,}")
ROBOTS = b"User-agent: *\nDisallow: /\n"
NOT_FOUND = b"Not found\n"
CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".svg": "image/svg+xml",
    ".css": "text/css; charset=utf-8",
    ".js": "text/javascript; charset=utf-8",
    ".json": "application/json",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".txt": "text/plain; charset=utf-8",
}
COMMON_HEADERS = {
    "X-Robots-Tag": "noindex, nofollow, noarchive",
    "Referrer-Policy": "no-referrer",
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Cache-Control": "no-store",
}


def resolve(raw_path: str):
    """Return 'robots', 'redirect', a file Path, or None for 404."""
    path = urllib.parse.urlsplit(raw_path).path
    if path == "/robots.txt":
        return "robots"
    parts = path.split("/")
    if len(parts) < 2 or not hmac.compare_digest(parts[1].encode(), TOKEN.encode()):
        return None
    if len(parts) == 2:
        return "redirect"
    segments = [urllib.parse.unquote(part) for part in parts[2:]]
    if segments[-1] == "":
        segments[-1] = "index.html"
    for segment in segments:
        if (
            segment in ("", ".", "..")
            or segment.startswith(".")
            or any(c in segment for c in "/\\\x00")
        ):
            return None
    try:
        root = SITE_DIR.resolve(strict=True)
        target = root.joinpath(*segments).resolve(strict=True)
    except OSError:
        return None
    if not target.is_relative_to(root) or not target.is_file():
        return None
    return target


class Handler(BaseHTTPRequestHandler):
    server_version = "preview"
    sys_version = ""
    timeout = 20

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        # Mask the token and anything that looks like a guess at it.
        message = HEX_RUN.sub("<hex>", (format % args).replace(TOKEN, "<token>"))
        sys.stderr.write(f"{self.log_date_time_string()} {message}\n")

    def _reply(self, status: int, body: bytes, content_type: str, extra=None) -> None:
        self.send_response(status)
        for name, value in COMMON_HEADERS.items():
            self.send_header(name, value)
        for name, value in (extra or {}).items():
            self.send_header(name, value)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def do_GET(self) -> None:  # noqa: N802
        target = resolve(self.path)
        if target == "robots":
            self._reply(200, ROBOTS, "text/plain; charset=utf-8")
        elif target == "redirect":
            self._reply(301, b"", "text/plain; charset=utf-8", {"Location": f"/{TOKEN}/"})
        elif target is None:
            self._reply(404, NOT_FOUND, "text/plain; charset=utf-8")
        else:
            content_type = CONTENT_TYPES.get(target.suffix.lower(), "application/octet-stream")
            self._reply(200, target.read_bytes(), content_type)

    do_HEAD = do_GET  # noqa: N815


if __name__ == "__main__":
    server = ThreadingHTTPServer((BIND, PORT), Handler)
    server.daemon_threads = True
    print(f"serving {SITE_DIR} on port {PORT}", file=sys.stderr, flush=True)
    server.serve_forever()
