#!/usr/bin/env bash
# CONTRIBUTING.md's standing checks on a PR head (run alone). Head: 9d574973d22b2f5280e80941180eb41e3a4c7b9d
set -u
cd /home/user/Dev/projects/SceneLab-runs/e2-checks-2945932 || exit 2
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
