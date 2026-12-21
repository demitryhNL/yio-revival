#!/usr/bin/env bash
set -euo pipefail

# One-command over-the-air (Wi-Fi / SSH) update script for YIO Remote v1.
# Run this from your Linux PC — no need to remove the SD card!
#
# Usage:
#   ./deploy/sync_pi.sh                  # defaults to pi@yio.local
#   ./deploy/sync_pi.sh pi@192.168.1.55  # custom user@host

TARGET="${1:-${YIO_HOST:-pi@yio.local}}"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REMOTE_TMP="/tmp/yio-revival-sync"

echo "[1/3] Syncing src/, apps/, and deploy/ to $TARGET over SSH..."
rsync -az --delete \
  --exclude '__pycache__' \
  --exclude '*.pyc' \
  --exclude '.venv' \
  "$SCRIPT_DIR/src" \
  "$SCRIPT_DIR/apps" \
  "$SCRIPT_DIR/deploy" \
  "$SCRIPT_DIR/pyproject.toml" \
  "$TARGET:$REMOTE_TMP/"

echo "[2/3] Installing updated files into /opt/yio/ and restarting service..."
ssh "$TARGET" bash -s <<'EOF'
set -euo pipefail
sudo mkdir -p /opt/yio/revival /opt/yio/apps
sudo rsync -a --delete /tmp/yio-revival-sync/src/ /opt/yio/revival/src/
sudo cp /tmp/yio-revival-sync/pyproject.toml /opt/yio/revival/pyproject.toml
sudo rsync -a /tmp/yio-revival-sync/apps/ /opt/yio/apps/
sudo cp /tmp/yio-revival-sync/deploy/yio-revival.service /etc/systemd/system/yio-revival.service
sudo systemctl daemon-reload
sudo systemctl restart yio-revival.service
rm -rf /tmp/yio-revival-sync
EOF

echo "[3/3] Done! YIO Remote restarted cleanly."
echo "      Tip: watch live logs with: ssh $TARGET journalctl -u yio-revival.service -f"
