#!/usr/bin/env bash
# CONTRIBUTING.md's standing checks on the follow-up PR head (run alone). Head: 486741a2732a16cd486330962cd2944ce6d08902 (ws-b/mover-fixes)
set -u
cd /home/user/Dev/projects/SceneLab-runs/e2-checks-fixes || exit 2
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
