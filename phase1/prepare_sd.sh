#!/usr/bin/env bash
set -euo pipefail

# Run on your Linux PC after flashing Raspberry Pi OS Lite (32-bit) to a spare microSD card.
# Usage: ./prepare_sd.sh /media/$USER/bootfs

BOOTFS="${1:-}"
if [[ -z "$BOOTFS" || ! -f "$BOOTFS/config.txt" ]]; then
  echo "Usage: $0 /path/to/mounted/bootfs"
  echo "Example: $0 /media/$USER/bootfs"
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "[1/4] Fetching sharp.dtbo and goodix.dtbo from YIO-Remote/remote-os..."
mkdir -p "$BOOTFS/overlays"
BASE_URL="https://raw.githubusercontent.com/YIO-Remote/remote-os/master/buildroot-external/board/remote/boot-overlay/overlays"
curl -fsSL "$BASE_URL/sharp.dtbo" -o "$BOOTFS/overlays/sharp.dtbo"
curl -fsSL "$BASE_URL/goodix.dtbo" -o "$BOOTFS/overlays/goodix.dtbo"

echo "[2/4] Backing up original config.txt -> config.txt.orig..."
if [[ ! -f "$BOOTFS/config.txt.orig" ]]; then
  cp "$BOOTFS/config.txt" "$BOOTFS/config.txt.orig"
fi

echo "[3/4] Commenting out vc4-kms-v3d and appending YIO hardware block..."
sed -i 's/^[[:space:]]*dtoverlay=vc4-kms-v3d/#dtoverlay=vc4-kms-v3d (disabled for YIO Sharp DPI LCD)/' "$BOOTFS/config.txt"
sed -i 's/^[[:space:]]*dtparam=audio=on/#dtparam=audio=on (disabled for YIO GPIO12 PWM backlight)/' "$BOOTFS/config.txt"

if ! grep -q "YIO Remote v1 Hardware Block" "$BOOTFS/config.txt"; then
  printf "\n" >> "$BOOTFS/config.txt"
  cat "$SCRIPT_DIR/config.yio.txt" >> "$BOOTFS/config.txt"
fi

echo "[4/4] Copying yio_hw.py to boot partition (/boot/firmware/yio_hw.py on the Pi)..."
cp "$SCRIPT_DIR/yio_hw.py" "$BOOTFS/yio_hw.py"
chmod +x "$BOOTFS/yio_hw.py" || true

sync
echo ""
echo "Done! Safely eject the SD card, insert it into your YIO Remote, power it on, and SSH in:"
echo "  sudo modprobe i2c-dev"
echo "  sudo python3 /boot/firmware/yio_hw.py test"
