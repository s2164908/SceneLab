#!/usr/bin/env bash
# Build interactive-diagrams.zip: the three current interactive diagrams and a
# small index.html that links to them. The zip is attached to a release of
# this private repository, so only collaborators can download it.
#
# Usage: scripts/build_diagram_bundle.sh [output.zip]
# Default output: dist/interactive-diagrams.zip (ignored by git).
#
# Run it from a clean checkout of the commit the release will name: the
# script refuses to run if the diagrams differ from the committed ones, and
# it stamps every file in the zip with that commit's time, so the same
# commit always gives the same zip.

set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$ROOT/dist/interactive-diagrams.zip}"
DIAGRAMS=(project-structure verification-pipeline study-design)

cd "$ROOT"
command -v zip >/dev/null || { echo "zip is required" >&2; exit 1; }

for name in "${DIAGRAMS[@]}"; do
  [ -f "docs/diagrams/$name.html" ] || { echo "missing docs/diagrams/$name.html" >&2; exit 1; }
done
if ! git diff --quiet HEAD -- docs/diagrams; then
  echo "docs/diagrams has uncommitted changes; commit them first" >&2
  exit 1
fi

STAMP="$(TZ=UTC git log -1 --format=%cd --date=format-local:%Y%m%d%H%M.%S HEAD)"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
mkdir "$STAGE/interactive-diagrams"
DIR="$STAGE/interactive-diagrams"

for name in "${DIAGRAMS[@]}"; do
  cp "docs/diagrams/$name.html" "$DIR/$name.html"
done

cat > "$DIR/index.html" <<'HTML'
<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>SceneLab interactive diagrams</title>
  <style>
    body { margin: 0 auto; max-width: 40rem; padding: 2rem 1.25rem; font: 16px/1.5 system-ui, sans-serif; color: #1f2328; }
    h1 { font-size: 1.6rem; margin: 0 0 0.5rem; }
    li { margin: 0.6rem 0; }
    a { font-weight: 600; }
    p.note { color: #57606a; font-size: 0.9rem; }
  </style>
</head>
<body>
  <h1>SceneLab interactive diagrams</h1>
  <p>Open a diagram below. Each one is a single file that works offline and supports search, theme switching, and route tracing.</p>
  <ul>
    <li><a href="project-structure.html">How the project is organised</a> — where things live and the path every paper number takes</li>
    <li><a href="verification-pipeline.html">From specification to a verdict</a> — how a scene is checked, and how seeded faults, a census, and rebuilds test the checker</li>
    <li><a href="study-design.html">How the study is set up</a> — which part of the study answers which research question</li>
  </ul>
  <p class="note">These diagrams are for project collaborators and are not published. Keep the files in this folder together.</p>
</body>
</html>
HTML

find "$DIR" -exec env TZ=UTC touch -t "$STAMP" {} +
mkdir -p "$(dirname "$OUT")"
OUT="$(cd "$(dirname "$OUT")" && pwd)/$(basename "$OUT")"
rm -f "$OUT"
(cd "$STAGE" && TZ=UTC zip -q -X -r -D "$OUT" interactive-diagrams)

echo "wrote $(basename "$OUT") ($(du -h "$OUT" | cut -f1))"
if command -v sha256sum >/dev/null; then
  sha256sum "$OUT" | cut -d' ' -f1
fi
