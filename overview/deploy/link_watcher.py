#!/usr/bin/env python3
"""Publish the current live-preview link to collaborators.

Runs on the host, never in a container: it is the only part of the preview
that uses GitHub credentials (through the gh command). Every POLL seconds it
reads the quick-tunnel address from the tunnel container's log since that
container last started. When the address changes and the site answers through
it, the watcher:

1. writes the full link to <home>/current-url (mode 600), and
2. rewrites the body of the pinned issue named in <home>/issue, if that file
   exists, with `gh issue edit`. A failed edit is retried on the next poll.

The token and the full link are never written to the log.

Usage: link_watcher.py --name <prefix> --home <dir> --repo <owner/name>
"""

from __future__ import annotations

import argparse
import datetime as dt
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from pathlib import Path

POLL = 15
REACH_TRIES = 24
HOST_PATTERN = re.compile(r"https://([a-z0-9-]+\.trycloudflare\.com)")

ISSUE_TEMPLATE = """\
<!-- Rewritten automatically each time the preview tunnel restarts. Do not edit by hand. -->
## Live preview link

**{url}**

Updated {updated} UTC.

- Open the link in a browser. It shows the interactive diagrams, with search, theme switching, and route tracing.
- The link changes whenever the preview restarts. This issue always holds the current one.
- Anyone who has the link can open it without signing in. Please do not forward it.
- If the link does not open (the host computer is off or offline), download `interactive-diagrams.zip` from the [latest release](https://github.com/{repo}/releases/latest), unzip it, and open `index.html`.
"""


def log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def masked(host: str) -> str:
    return "…" + host.split(".")[0][-6:]


def run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(args, capture_output=True, text=True, timeout=60)


def tunnel_host(container: str) -> str | None:
    started = run("docker", "inspect", "-f", "{{.State.Running}} {{.State.StartedAt}}", container)
    if started.returncode != 0:
        return None
    running, since = started.stdout.split()
    if running != "true":
        return None
    logs = run("docker", "logs", "--since", since, container)
    hosts = HOST_PATTERN.findall(logs.stdout + logs.stderr)
    return hosts[-1] if hosts else None


def answers(url: str) -> bool:
    request = urllib.request.Request(url, method="HEAD", headers={"User-Agent": "preview-link-check"})
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status == 200
    except (urllib.error.URLError, OSError):
        return False


def write_private(path: Path, text: str) -> None:
    temporary = path.with_name(path.name + ".tmp")
    fd = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(temporary, 0o600)
    os.replace(temporary, path)


def update_issue(repo: str, issue: str, url: str) -> bool:
    body = ISSUE_TEMPLATE.format(
        url=url,
        updated=dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"),
        repo=repo,
    )
    result = subprocess.run(
        ["gh", "issue", "edit", issue, "--repo", repo, "--body-file", "-"],
        input=body, capture_output=True, text=True, timeout=60,
    )
    if result.returncode != 0:
        log(f"issue #{issue} not updated (gh exit {result.returncode}); will retry")
        return False
    log(f"issue #{issue} updated")
    return True


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--name", required=True)
    parser.add_argument("--home", required=True, type=Path)
    parser.add_argument("--repo", required=True)
    args = parser.parse_args()

    token = (args.home / "token").read_text(encoding="ascii").strip()
    current_file = args.home / "current-url"
    issue_file = args.home / "issue"
    issue_state = args.home / "issue-host"
    container = f"{args.name}-tunnel"

    published = None
    if current_file.exists():
        match = HOST_PATTERN.search(current_file.read_text(encoding="utf-8"))
        published = match.group(1) if match else None
    issue_host = issue_state.read_text().strip() if issue_state.exists() else None

    while True:
        host = tunnel_host(container)
        if host and host != published:
            url = f"https://{host}/{token}/"
            log(f"new tunnel address {masked(host)}; waiting for it to answer")
            for _ in range(REACH_TRIES):
                if answers(url):
                    break
                time.sleep(5)
            else:
                log(f"tunnel address {masked(host)} does not answer yet; will retry")
                time.sleep(POLL)
                continue
            write_private(current_file, url + "\n")
            published = host
            log(f"current-url written for {masked(host)}")
        if published and published != issue_host and issue_file.exists():
            issue = issue_file.read_text().strip()
            if update_issue(args.repo, issue, f"https://{published}/{token}/"):
                issue_host = published
                write_private(issue_state, published + "\n")
        time.sleep(POLL)


if __name__ == "__main__":
    raise SystemExit(main())
