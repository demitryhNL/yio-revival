#!/usr/bin/env bash
set -euo pipefail

# Run this on the YIO Remote (Raspberry Pi OS Lite 32-bit, Pi Zero W)
# AFTER Phase 1 hardware self-test (`yio_hw.py test`) passes!

APP_DIR="/opt/yio/revival"
APPS_DIR="/opt/yio/apps"
SWAP_SIZE_MB=1024

echo "[1/6] Configuring swap memory (ZRAM + ${SWAP_SIZE_MB}MB fallback swapfile for 512MB Pi Zero W)..."
# 1a. Kernel tuning: prefer RAM & compressed ZRAM before touching microSD swap
sudo tee /etc/sysctl.d/99-yio-swap.conf >/dev/null <<'EOF'
vm.swappiness=20
vm.vfs_cache_pressure=50
EOF
sudo sysctl -p /etc/sysctl.d/99-yio-swap.conf >/dev/null 2>&1 || true

# 1b. Fast in-RAM compressed ZRAM swap (~256MB, priority 100, zero SD card wear)
sudo apt-get update
if sudo apt-get install -y zram-tools; then
  sudo tee /etc/default/zramswap >/dev/null <<'EOF'
ALGO=lz4
PERCENT=50
PRIORITY=100
EOF
  sudo systemctl enable --now zramswap.service || true
  sudo systemctl restart zramswap.service || true
fi

# 1c. Persistent 1024MB disk swapfile (lower priority safety net for Qt5/pip/Python)
if [[ -f /etc/dphys-swapfile ]]; then
  sudo dphys-swapfile swapoff || true
  if grep -q '^#*CONF_SWAPSIZE=' /etc/dphys-swapfile; then
    sudo sed -i "s/^#*CONF_SWAPSIZE=.*/CONF_SWAPSIZE=${SWAP_SIZE_MB}/" /etc/dphys-swapfile
  else
    echo "CONF_SWAPSIZE=${SWAP_SIZE_MB}" | sudo tee -a /etc/dphys-swapfile >/dev/null
  fi
  sudo dphys-swapfile setup
  sudo dphys-swapfile swapon
  sudo systemctl enable dphys-swapfile || true
elif [[ ! -f /swapfile ]]; then
  sudo fallocate -l "${SWAP_SIZE_MB}M" /swapfile 2>/dev/null \
    || sudo dd if=/dev/zero of=/swapfile bs=1M count="${SWAP_SIZE_MB}" status=progress
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon -p 10 /swapfile
  if ! grep -q '^/swapfile ' /etc/fstab; then
    echo '/swapfile none swap sw,pri=10 0 0' | sudo tee -a /etc/fstab >/dev/null
  fi
fi
swapon --show || true

echo "[2/6] Installing prebuilt Qt5/QML & Python packages (no compiling on Pi Zero W)..."
sudo apt-get install -y \
  python3-pyqt5 \
  python3-pyqt5.qtquick \
  libqt5svg5 \
  qml-module-qtquick2 \
  qml-module-qtquick-window2 \
  qml-module-qtquick-layouts \
  qml-module-qtquick-controls2 \
  qml-module-qtquick-templates2 \
  python3-aiohttp \
  python3-zeroconf \
  python3-pip \
  python3-setuptools \
  python3-venv \
  mpv \
  bluez

echo "[3/6] Copying yio-revival into $APP_DIR and tuning Pi Zero W cache/swappiness..."
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
sudo mkdir -p "$APP_DIR" /var/cache/yio-revival
sudo cp -r "$SCRIPT_DIR/src" "$SCRIPT_DIR/pyproject.toml" "$APP_DIR/"
echo "vm.swappiness=10" | sudo tee /etc/sysctl.d/99-yio-perf.conf >/dev/null
sudo sysctl -w vm.swappiness=10 >/dev/null 2>&1 || true

echo "[4/6] Creating virtualenv inheriting system PyQt5 + installing androidtvremote2, yt-dlp, ytmusicapi, pychromecast..."
sudo python3 -m venv --system-site-packages "$APP_DIR/.venv"
sudo "$APP_DIR/.venv/bin/pip" install --no-cache-dir --upgrade pip setuptools wheel
sudo "$APP_DIR/.venv/bin/pip" install --no-cache-dir --extra-index-url https://www.piwheels.org/simple androidtvremote2 yt-dlp ytmusicapi pychromecast
sudo "$APP_DIR/.venv/bin/pip" install --no-deps --no-build-isolation -e "$APP_DIR"

echo "[5/6] Enabling persistent i2c-dev module..."
echo "i2c-dev" | sudo tee /etc/modules-load.d/yio.conf >/dev/null
sudo modprobe i2c-dev || true

echo "[6/6] Installing systemd service (yio-revival.service)..."
sudo cp "$SCRIPT_DIR/deploy/yio-revival.service" /etc/systemd/system/yio-revival.service
sudo systemctl daemon-reload
sudo systemctl enable yio-revival.service

echo ""
echo "Installed! Start it now with:"
echo "  sudo systemctl start yio-revival.service"
echo "View logs with:"
echo "  journalctl -u yio-revival.service -f"
