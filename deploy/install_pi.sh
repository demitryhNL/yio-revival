#!/usr/bin/env bash
set -euo pipefail

# Run this on the YIO Remote (Raspberry Pi OS Lite 32-bit, Pi Zero W)
# AFTER Phase 1 hardware self-test (`yio_hw.py test`) passes!

APP_DIR="/opt/yio/revival"
APPS_DIR="/opt/yio/apps"

echo "[1/5] Installing prebuilt Qt5/QML & Python packages (no compiling on Pi Zero W)..."
sudo apt-get update
sudo apt-get install -y \
  python3-pyqt5 \
  python3-pyqt5.qtquick \
  qml-module-qtquick2 \
  qml-module-qtquick-window2 \
  qml-module-qtquick-layouts \
  qml-module-qtquick-controls2 \
  qml-module-qtquick-templates2 \
  python3-aiohttp \
  python3-zeroconf \
  python3-pip \
  python3-venv

echo "[2/5] Copying yio-revival into $APP_DIR and initializing $APPS_DIR..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
sudo mkdir -p "$APP_DIR" "$APPS_DIR"
sudo cp -r "$SCRIPT_DIR/src" "$SCRIPT_DIR/pyproject.toml" "$APP_DIR/"
sudo cp -rn "$SCRIPT_DIR/apps/"* "$APPS_DIR/" 2>/dev/null || true

echo "[3/5] Creating virtualenv inheriting system PyQt5 + installing androidtvremote2..."
sudo python3 -m venv --system-site-packages "$APP_DIR/.venv"
sudo "$APP_DIR/.venv/bin/pip" install --no-cache-dir --upgrade pip
sudo "$APP_DIR/.venv/bin/pip" install --no-cache-dir --extra-index-url https://www.piwheels.org/simple androidtvremote2
sudo "$APP_DIR/.venv/bin/pip" install --no-deps --no-build-isolation -e "$APP_DIR"

echo "[4/5] Enabling persistent i2c-dev module..."
echo "i2c-dev" | sudo tee /etc/modules-load.d/yio.conf >/dev/null
sudo modprobe i2c-dev || true

echo "[5/5] Installing systemd service (yio-revival.service)..."
sudo cp "$SCRIPT_DIR/deploy/yio-revival.service" /etc/systemd/system/yio-revival.service
sudo systemctl daemon-reload
sudo systemctl enable yio-revival.service

echo ""
echo "Installed! Start it now with:"
echo "  sudo systemctl start yio-revival.service"
echo "View logs with:"
echo "  journalctl -u yio-revival.service -f"
