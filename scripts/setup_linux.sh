#!/usr/bin/env bash
# Install the toolchain for offline SceneLab development on a fresh Ubuntu 24.04 x86_64 machine, at
# the versions CI pins (.github/workflows/ci.yml). docs/linux_setup.md is the guide; this script is its
# step 4. Safe to re-run: every step checks what is already there and skips it.
#
#   scripts/setup_linux.sh            install everything below
#   scripts/setup_linux.sh --no-apt   skip the apt packages (no sudo; install them yourself); also the
#                                     way to set up each new clone on a provisioned machine (the worker)
#
# - apt: git, curl, ca-certificates, xz-utils and libicu (the .NET SDK needs ICU)
# - uv 0.12.23 in ~/.local/bin, then uv's managed CPython 3.12 (.python-version)
# - Node 24.21.0 in ~/.local/opt, linked into ~/.local/bin (the n8n Code-node tests, tests/n8n/)
# - the .NET 8 SDK 8.0.425 in the repo-local .tools/dotnet (scripts/dotnet.sh, the Roslyn validator)
# - the project environment (uv sync --frozen) and a build of tools/ExtensionValidator
#
# It never touches .env, PostgreSQL, Docker, the NVIDIA driver or Unity; the guide covers those.
set -euo pipefail

UV_VERSION=0.12.23
NODE_VERSION=24.21.0
DOTNET_SDK_VERSION=8.0.425
APT_PACKAGES=(git curl ca-certificates xz-utils libicu-dev)

repo="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
bin="$HOME/.local/bin"
use_apt=1

for arg in "$@"; do
  case "$arg" in
    --no-apt) use_apt=0 ;;
    -h | --help)
      sed -n '2,16p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'
      exit 0
      ;;
    *)
      echo "unknown option: $arg (see --help)" >&2
      exit 2
      ;;
  esac
done

step() { printf '\n==> %s\n' "$*"; }
fail() {
  echo "error: $*" >&2
  exit 1
}

[ "$(uname -s)" = Linux ] || fail "this script is for Linux; docs/worker_setup.md covers Windows"
# pgserver, the embedded PostgreSQL behind the database tests, has no Linux arm64 wheel.
[ "$(uname -m)" = x86_64 ] || fail "x86_64 only: pgserver has no Linux $(uname -m) wheel"
[ "$(id -u)" -ne 0 ] || fail "run as your normal user, not root; the script asks for sudo when apt needs it"

scratch="$(mktemp -d)"
trap 'rm -rf "$scratch"' EXIT

mkdir -p "$bin"
case ":$PATH:" in
  *":$bin:"*) ;;
  *) export PATH="$bin:$PATH" ;;
esac

step "apt packages: ${APT_PACKAGES[*]}"
if [ "$use_apt" -eq 0 ]; then
  echo "skipped (--no-apt)"
elif ! command -v apt-get >/dev/null 2>&1; then
  echo "no apt-get on this system: install the equivalents of ${APT_PACKAGES[*]} yourself"
else
  missing=()
  for package in "${APT_PACKAGES[@]}"; do
    dpkg -s "$package" >/dev/null 2>&1 || missing+=("$package")
  done
  if [ "${#missing[@]}" -eq 0 ]; then
    echo "already installed"
  else
    sudo apt-get update
    sudo apt-get install -y "${missing[@]}"
  fi
fi

step "uv $UV_VERSION"
if command -v uv >/dev/null 2>&1; then
  found="$(uv --version | awk '{print $2}')"
  if [ "$found" = "$UV_VERSION" ]; then
    echo "already installed: $(command -v uv)"
  else
    echo "warning: uv $found is installed at $(command -v uv); CI pins $UV_VERSION" >&2
  fi
else
  curl -LsSf "https://astral.sh/uv/$UV_VERSION/install.sh" | sh
  command -v uv >/dev/null 2>&1 || fail "uv was installed outside $bin; put it on PATH and re-run"
fi
uv python install 3.12

step "Node $NODE_VERSION"
if command -v node >/dev/null 2>&1 && [ "$(node --version | cut -d. -f1)" = v24 ]; then
  echo "already installed: $(command -v node) $(node --version)"
else
  name="node-v$NODE_VERSION-linux-x64"
  base="https://nodejs.org/dist/v$NODE_VERSION"
  curl -fsSL "$base/$name.tar.xz" -o "$scratch/$name.tar.xz"
  curl -fsSL "$base/SHASUMS256.txt" -o "$scratch/SHASUMS256.txt"
  (cd "$scratch" && grep " $name.tar.xz\$" SHASUMS256.txt | sha256sum -c -)
  mkdir -p "$HOME/.local/opt"
  rm -rf "${HOME:?}/.local/opt/$name"
  tar -xJf "$scratch/$name.tar.xz" -C "$HOME/.local/opt"
  for tool in node npm npx; do
    ln -sf "$HOME/.local/opt/$name/bin/$tool" "$bin/$tool"
  done
  hash -r
  if [ "$(command -v node)" != "$bin/node" ]; then
    echo "warning: $(command -v node) comes before $bin/node on PATH; the tests use the first one" >&2
  fi
fi

step ".NET SDK $DOTNET_SDK_VERSION in .tools/dotnet"
dotnet="$repo/.tools/dotnet/dotnet"
if [ -x "$dotnet" ] && "$dotnet" --list-sdks 2>/dev/null | grep -q "^$DOTNET_SDK_VERSION "; then
  echo "already installed"
else
  curl -fsSL https://dot.net/v1/dotnet-install.sh -o "$scratch/dotnet-install.sh"
  bash "$scratch/dotnet-install.sh" --version "$DOTNET_SDK_VERSION" \
    --install-dir "$repo/.tools/dotnet" --no-path
fi

step "uv sync --frozen"
cd "$repo"
# Like CI: the virtual environment uses uv's managed CPython, never the distribution's Python.
UV_PYTHON_PREFERENCE=only-managed uv sync --frozen

step "build tools/ExtensionValidator"
# Without a build the Roslyn test reports the validator as unavailable instead of exercising it.
scripts/dotnet.sh build tools/ExtensionValidator --nologo

step "summary"
echo "uv:      $(uv --version)"
echo "python:  $(uv run --frozen python --version)"
echo "node:    $(node --version)"
echo "dotnet:  $(scripts/dotnet.sh --version)"
uv run --frozen scenelab --help >/dev/null
echo "scenelab: ok"
echo
echo "If a new terminal cannot find uv or node, log out and back in: Ubuntu puts $bin on PATH at"
echo "login once the directory exists."
echo "Next: the checks in docs/linux_setup.md, step 5."
