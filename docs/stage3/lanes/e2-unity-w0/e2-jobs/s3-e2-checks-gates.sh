#!/usr/bin/env bash
# CONTRIBUTING.md's standing checks on the follow-up PR head (run alone). Head: ba9b73f (ws-b/apartment-gates, S3-B28 slice 2 PR head, main 8893907 contained)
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
