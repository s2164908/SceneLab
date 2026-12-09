#!/usr/bin/env bash
# Install or refresh the live preview for collaborators.
#
# Usage: deploy/install.sh <name> <owner/repo> [--start]
#
#   <name>        prefix for the compose project, the containers, the two user
#                 units, and the data directory (kept in the maintainers' notes,
#                 not in this repository)
#   <owner/repo>  the private repository whose pinned issue carries the link
#   --start       enable and (re)start the units after installing
#
# Everything it writes lives outside the repository:
#   ~/.local/share/<name>/            mode 700
#     token        random path secret, mode 600 (created once, then kept)
#     phrases      phrases removed from exported pages; created by hand, may be empty
#     export/site/ the exported site (rebuilt on every run)
#     deploy/      a copy of compose.yaml, site/, and link_watcher.py
#     compose.env  variables for compose.yaml
#     current-url  the full current link, mode 600 (written by the watcher)
#     issue        number of the pinned issue (written by hand once it exists)
#   ~/.config/systemd/user/<name>.service       docker compose up / stop
#   ~/.config/systemd/user/<name>-link.service  link_watcher.py
#
# Stop everything with:
#   systemctl --user disable --now <name>-link.service <name>.service

set -euo pipefail

[ $# -ge 2 ] || { sed -n '2,12p' "$0"; exit 2; }
NAME="$1"; REPO="$2"; START="${3:-}"
[[ "$NAME" =~ ^[a-z0-9][a-z0-9-]*$ ]] || { echo "invalid name" >&2; exit 2; }
[[ "$REPO" =~ ^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$ ]] || { echo "invalid repository" >&2; exit 2; }

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
HOME_DIR="$HOME/.local/share/$NAME"
UNIT_DIR="$HOME/.config/systemd/user"
DOCKER="$(command -v docker)"
PYTHON="$(command -v python3)"
COMPOSE=("$DOCKER" compose -p "$NAME" --env-file "$HOME_DIR/compose.env" -f "$HOME_DIR/deploy/compose.yaml")

install -d -m 700 "$HOME_DIR" "$HOME_DIR/deploy"
install -d -m 755 "$HOME_DIR/export"

if [ ! -s "$HOME_DIR/token" ]; then
  (umask 077; "$PYTHON" -c 'import secrets; print(secrets.token_hex(24))' > "$HOME_DIR/token")
  echo "created a new token"
fi
chmod 600 "$HOME_DIR/token"

rm -rf "$HOME_DIR/deploy/site"
cp -r "$SRC/site" "$HOME_DIR/deploy/site"
cp "$SRC/compose.yaml" "$SRC/link_watcher.py" "$HOME_DIR/deploy/"

cat > "$HOME_DIR/compose.env" <<EOF
PREVIEW_NAME=$NAME
PREVIEW_HOME=$HOME_DIR
PREVIEW_UID=$(id -u)
PREVIEW_GID=$(id -g)
EOF
chmod 600 "$HOME_DIR/compose.env"

if [ ! -f "$HOME_DIR/phrases" ]; then
  echo "create $HOME_DIR/phrases first: one phrase per line that must not appear on exported pages (it may be empty)" >&2
  exit 1
fi
"$PYTHON" -I "$SRC/build_site.py" "$HOME_DIR/export/site" "$HOME_DIR/phrases"
"${COMPOSE[@]}" build --quiet site

install -d "$UNIT_DIR"
cat > "$UNIT_DIR/$NAME.service" <<EOF
[Unit]
Description=Live preview containers (static site and quick tunnel)
After=network-online.target
Wants=network-online.target

[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=${COMPOSE[*]} up -d --no-build --wait
ExecStop=${COMPOSE[*]} stop
Restart=on-failure
RestartSec=30

[Install]
WantedBy=default.target
EOF

cat > "$UNIT_DIR/$NAME-link.service" <<EOF
[Unit]
Description=Publish the live preview link to the pinned issue
After=$NAME.service
PartOf=$NAME.service

[Service]
ExecStart=$PYTHON -I $HOME_DIR/deploy/link_watcher.py --name $NAME --home $HOME_DIR --repo $REPO
Restart=always
RestartSec=30

[Install]
WantedBy=default.target
EOF

systemctl --user daemon-reload
echo "installed $NAME.service and $NAME-link.service"

if [ "$START" = "--start" ]; then
  systemctl --user enable "$NAME.service" "$NAME-link.service"
  systemctl --user restart "$NAME.service"
  systemctl --user restart "$NAME-link.service"
  echo "started"
fi
echo "stop with: systemctl --user disable --now $NAME-link.service $NAME.service"
