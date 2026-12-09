#!/usr/bin/env bash
# CONTRIBUTING.md standing checks on the A02-build PR final head (run alone). Head: c4700b8 (ws-a/a02-build, main 11872b7 contained)
set -u
cd /home/user/Dev/projects/SceneLab-runs/e2-checks-b28 || exit 2
uv sync --frozen
run() { echo "== $*"; "$@"; echo "rc=$? :: $*"; }
run uv run --frozen ruff check src tests scripts migrations
run uv run --frozen ruff format --check src tests scripts migrations
run uv run --frozen mypy --platform win32 src
run uv run --frozen mypy --platform linux src
run uv run --frozen mypy --platform darwin src
run uv run --frozen scenelab export-schemas --check
GITHUB_TOKEN=$(gh auth token) run uv run --frozen scenelab verify-release --fetch-assets
run uv run --frozen pytest tests -q -p no:cacheprovider
echo "== done $(date -Is)"
