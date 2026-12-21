# YIO Remote v1 Revival (Philips Hue + Android TV + 11 Local Apps)

Modern, zero-Home-Assistant software stack for the **YIO Remote v1** (Raspberry Pi Zero W, 3.5" `480×800` Sharp DPI touchscreen, Goodix GT9271 touch, 13 MCP23017 physical buttons, DRV2605 haptics, BQ27441 fuel gauge, APDS-9960 proximity/ALS).

## Project Layout

- `phase1/` — Zero-dependency hardware bring-up (`prepare_sd.sh`, `config.yio.txt`, `yio_hw.py`).
- `src/yio_revival/`
  - `hw/yio_hardware.py` — Real Pi Zero W I2C/SPI/PWM driver + desktop mock fallback.
  - `backends/hue_client.py` — Local Philips Hue Bridge CLIP v2 (HTTPS REST + real-time SSE) + mock.
  - `backends/tv_client.py` — Local Android TV Remote Protocol v2 (`androidtvremote2`, 6-digit PIN pairing) + mock.
  - `backends/local_services.py` — Persistent `NotesStore` (+ local web editor on `:8080/notes`), Open-Meteo `WeatherService`, `WifiService` (`nmcli`), and Pi Zero W telemetry.
  - `apps_loader.py` — Dynamic scanner for on-device mini-apps in `apps/` and `/opt/yio/apps/`.
  - `controller.py` — Headless `RemoteCore` + PyQt5/QML `QtBridge`.
  - `ui/Main.qml` — `480×800` Google-Home-style interface (`Lights`, `TV`, `Apps`, `Setup` with Wi-Fi + Hue + Android TV pairing).
- `apps/` — **11 installed local QML mini-apps:**
  `calculator`, `notes`, `timer`, `ambience`, `clock`, `scorekeeper`, `dice`, `weather`, `pomodoro`, `converter`, `sysmon`.
- `deploy/` — Zero-compile Pi Zero W installer (`install_pi.sh`), `yio-revival.service`, and 1-command Wi-Fi OTA sync (`sync_pi.sh`).

## 1. Preview on Your Linux Desktop (No Pi Needed)

```bash
sudo apt install python3-pyqt5 python3-pyqt5.qtquick \
  qml-module-qtquick2 qml-module-qtquick-window2 \
  qml-module-qtquick-layouts qml-module-qtquick-controls2

PYTHONPATH=src python3 -m yio_revival.main --mock
```

Or test against your **real Hue Bridge + Android TV** from your Linux desktop (mocking only the YIO hardware):

```bash
pip install aiohttp androidtvremote2 zeroconf
PYTHONPATH=src python3 -m yio_revival.main --mock-hw
```

## 2. First-Time Setup on YIO Remote v1 (Spare MicroSD Card)

1. Flash **Raspberry Pi OS Lite (32-bit)** to a spare microSD card with Raspberry Pi Imager (set hostname `yio`, user `pi`, 2.4 GHz Wi-Fi, enable SSH).
2. Mount `bootfs` on Linux and run Phase 1 prep:
   ```bash
   chmod +x phase1/prepare_sd.sh
   ./phase1/prepare_sd.sh /media/$USER/bootfs
   ```
3. Boot the remote, SSH in, and run the hardware self-test:
   ```bash
   ssh pi@yio.local
   sudo modprobe i2c-dev
   sudo python3 /boot/firmware/yio_hw.py test
   ```
4. Copy this repo to the remote and run the zero-compile installer:
   ```bash
   scp -r yio-revival pi@yio.local:~/
   ssh pi@yio.local 'cd ~/yio-revival && chmod +x deploy/install_pi.sh && ./deploy/install_pi.sh && sudo systemctl start yio-revival.service'
   ```
5. Open the **⚙️ Setup** tab on the remote screen to manage **Wi-Fi**, pair your **Hue Bridge** (press link button), and pair your **Android TV** (enter the 6-digit TV PIN on the touchscreen).

## 3. Over-the-Air Updates Over Wi-Fi (No SD Card Removal)

Push any code, QML, or local mini-app changes from your Linux PC over SSH in ~2 seconds:

```bash
./deploy/sync_pi.sh pi@yio.local
```
