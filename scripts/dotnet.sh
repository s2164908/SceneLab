#!/usr/bin/env bash
# Run the repo-local .NET SDK (installed under .tools/dotnet) with every cache kept inside .tools/.
# Works from a git worktree too: the SDK is looked up in this checkout, then in the main checkout.
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
tools=""
common="$(cd "$here" && git rev-parse --git-common-dir 2>/dev/null || true)"
main_root=""
if [ -n "$common" ]; then main_root="$(cd "$here" && cd "$common/.." 2>/dev/null && pwd || true)"; fi
for candidate in "${SCENELAB_TOOLS:-}" "$here/.tools" "${main_root:+$main_root/.tools}"; do
  if [ -n "$candidate" ] && [ -x "$candidate/dotnet/dotnet" ]; then tools="$candidate"; break; fi
done
if [ -z "$tools" ]; then
  echo "repo-local .NET SDK not found (expected .tools/dotnet/dotnet): run scripts/setup_linux.sh --no-apt in this clone, or set SCENELAB_TOOLS (docs/linux_setup.md step 4)" >&2
  exit 127
fi
export DOTNET_ROOT="$tools/dotnet"
export DOTNET_CLI_HOME="$tools/dotnet-home"
export NUGET_PACKAGES="$tools/nuget"
export DOTNET_CLI_TELEMETRY_OPTOUT=1 DOTNET_NOLOGO=1 DOTNET_SKIP_FIRST_TIME_EXPERIENCE=1
exec "$tools/dotnet/dotnet" "$@"
