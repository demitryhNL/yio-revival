#!/usr/bin/env python3
"""
YIO Remote v1 — Phase 1 Hardware Bring-Up & Self-Test (Zero External Dependencies)

Works on stock Raspberry Pi OS Lite (32-bit, Pi Zero W) using Linux kernel interfaces:
  - /dev/i2c-*        (auto-detects the bit-banged i2c-gpio bus from sharp.dtbo)
  - /sys/class/pwm/*  (hardware PWM backlight on BCM GPIO 12 via dtoverlay=pwm,pin=12,func=4)
  - /dev/fb0          (Sharp 480x800 DPI framebuffer)
  - /dev/input/event* (Goodix GT9271 capacitive touchscreen)

Usage:
  sudo python3 yio_hw.py init           # Initialize Sharp LCD + turn on backlight (80%)
  sudo python3 yio_hw.py test           # Full hardware self-test (I2C, LCD pattern, haptic, battery)
  sudo python3 yio_hw.py monitor        # Live monitor for all 13 physical buttons + touchscreen
  sudo python3 yio_hw.py sleep          # Put Sharp LCD into standby + backlight off
  sudo python3 yio_hw.py wake           # Wake Sharp LCD + backlight 80%
  sudo python3 yio_hw.py brightness 50  # Set backlight brightness (0-100)
"""

import fcntl
import glob
import os
import select
import struct
import sys
import time

I2C_SLAVE = 0x0703

# Verified YIO Remote I2C addresses on the bit-banged i2c-gpio bus
ADDR_MCP_BUTTONS = 0x20  # MCP23017 #1: 13 physical buttons + sensor IRQs
ADDR_MCP_DISPLAY = 0x21  # MCP23017 #2: LCD 9-bit SPI (GPA4-7) + charger enable (GPB0)
ADDR_APDS9960    = 0x39  # Proximity / Gesture / Ambient Light sensor
ADDR_BQ27441     = 0x55  # 2500mAh Battery Fuel Gauge
ADDR_DRV2605     = 0x5A  # Haptic vibration motor driver

# MCP23017 registers (IOCON.BANK = 0 default)
MCP_IODIRA  = 0x00
MCP_IODIRB  = 0x01
MCP_GPINTENA = 0x04
MCP_GPINTENB = 0x05
MCP_INTCONA = 0x08
MCP_INTCONB = 0x09
MCP_IOCONA  = 0x0A
MCP_IOCONB  = 0x0B
MCP_GPPUA   = 0x0C
MCP_GPPUB   = 0x0D
MCP_INTFA   = 0x0E
MCP_INTFB   = 0x0F
MCP_INTCAPA = 0x10
MCP_INTCAPB = 0x11
MCP_GPIOA   = 0x12
MCP_GPIOB   = 0x13
MCP_OLATA   = 0x14
MCP_OLATB   = 0x15

# MCP23017 #2 (0x21) Port A bit masks (wiringPi pins 104..107 = GPA4..GPA7)
BIT_RST  = 1 << 4  # pin 104
BIT_CS   = 1 << 5  # pin 105
BIT_MOSI = 1 << 6  # pin 106
BIT_CLK  = 1 << 7  # pin 107

# MCP23017 #1 (0x20) button map (active LOW with internal pull-ups)
BUTTONS_PORT_A = {
    0x02: "DPAD_UP",
    0x04: "TOP_RIGHT",
    0x08: "CHANNEL_UP",
    0x10: "DPAD_RIGHT",
    0x20: "CHANNEL_DOWN",
}
BUTTONS_PORT_B = {
    0x01: "BOTTOM_RIGHT",
    0x02: "DPAD_MIDDLE",
    0x04: "DPAD_DOWN",
    0x08: "BOTTOM_LEFT",
    0x10: "VOLUME_DOWN",
    0x20: "DPAD_LEFT",
    0x40: "VOLUME_UP",
    0x80: "TOP_LEFT",
}


class I2CBus:
    """Minimal Linux i2c-dev wrapper using pure Python stdlib."""

    def __init__(self, path: str):
        self.path = path
        self.fd = os.open(path, os.O_RDWR)
        self._addr = None

    def close(self):
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def _select(self, addr: int):
        if self._addr != addr:
            fcntl.ioctl(self.fd, I2C_SLAVE, addr)
            self._addr = addr

    def probe(self, addr: int) -> bool:
        try:
            self._select(addr)
            os.read(self.fd, 1)
            return True
        except OSError:
            return False

    def write_reg8(self, addr: int, reg: int, val: int):
        self._select(addr)
        os.write(self.fd, bytes([reg & 0xFF, val & 0xFF]))

    def read_reg8(self, addr: int, reg: int) -> int:
        self._select(addr)
        os.write(self.fd, bytes([reg & 0xFF]))
        return os.read(self.fd, 1)[0]

    def read_reg16_le(self, addr: int, reg: int) -> int:
        self._select(addr)
        os.write(self.fd, bytes([reg & 0xFF]))
        lo, hi = os.read(self.fd, 2)
        return lo | (hi << 8)


def find_yio_i2c_bus() -> I2CBus:
    """Auto-detect which /dev/i2c-* bus carries the YIO Remote peripherals."""
    candidates = sorted(glob.glob("/dev/i2c-*"))
    if not candidates:
        raise RuntimeError(
            "No /dev/i2c-* devices found. Ensure i2c-dev is loaded (sudo modprobe i2c-dev) "
            "and dtoverlay=sharp is active."
        )
    for dev in candidates:
        bus = None
        try:
            bus = I2CBus(dev)
            if bus.probe(ADDR_MCP_BUTTONS) and bus.probe(ADDR_MCP_DISPLAY):
                return bus
            bus.close()
        except OSError:
            if bus:
                bus.close()
    raise RuntimeError(
        f"Checked {candidates}, but did not find MCP23017 chips at 0x20 & 0x21. "
        "Verify sharp.dtbo is loaded (dmesg | grep -i i2c)."
    )


class SharpDisplaySPI:
    """Bit-banged 9-bit SPI over MCP23017 #2 (0x21 GPA4-GPA7), matching YIO display-init."""

    def __init__(self, bus: I2CBus):
        self.bus = bus
        # Configure GPA4..GPA7 as outputs; leave GPA0..GPA3 untouched.
        iodira = self.bus.read_reg8(ADDR_MCP_DISPLAY, MCP_IODIRA)
        self.bus.write_reg8(ADDR_MCP_DISPLAY, MCP_IODIRA, iodira & ~(BIT_RST | BIT_CS | BIT_MOSI | BIT_CLK))
        # Keep GPB0 (pin 108) LOW so battery charging remains enabled.
        iodirb = self.bus.read_reg8(ADDR_MCP_DISPLAY, MCP_IODIRB)
        self.bus.write_reg8(ADDR_MCP_DISPLAY, MCP_IODIRB, iodirb & ~0x01)
        olatb = self.bus.read_reg8(ADDR_MCP_DISPLAY, MCP_OLATB)
        self.bus.write_reg8(ADDR_MCP_DISPLAY, MCP_OLATB, olatb & ~0x01)

        self.olata = self.bus.read_reg8(ADDR_MCP_DISPLAY, MCP_OLATA) | BIT_RST | BIT_CS | BIT_MOSI
        self.olata &= ~BIT_CLK
        self._flush()

    def _flush(self):
        self.bus.write_reg8(ADDR_MCP_DISPLAY, MCP_OLATA, self.olata)

    def _set_bits(self, set_mask: int = 0, clear_mask: int = 0):
        self.olata = (self.olata | set_mask) & ~clear_mask
        self._flush()

    def _write_9bit(self, word9: int):
        # Idle: CS HIGH, MOSI HIGH, CLK LOW -> pull CS LOW
        self._set_bits(set_mask=BIT_CS | BIT_MOSI, clear_mask=BIT_CLK)
        self._set_bits(clear_mask=BIT_CS)
        for i in range(9):
            bit = (word9 >> (8 - i)) & 1
            # Set MOSI while CLK is LOW (respect SPI data setup time)
            if bit:
                self._set_bits(set_mask=BIT_MOSI, clear_mask=BIT_CLK)
            else:
                self._set_bits(clear_mask=BIT_MOSI | BIT_CLK)
            # Clock rising edge latches bit, then return CLK LOW
            self._set_bits(set_mask=BIT_CLK)
            self._set_bits(clear_mask=BIT_CLK)
        self._set_bits(set_mask=BIT_CS, clear_mask=BIT_CLK)

    def send_cmd(self, cmd: int, *data_bytes: int):
        self._write_9bit(cmd & 0xFF)
        for b in data_bytes:
            self._write_9bit(0x100 | (b & 0xFF))

    def init_panel(self):
        # Exact reset + register sequence extracted from YIO remote-os display-init
        self._set_bits(clear_mask=BIT_RST)
        time.sleep(0.002)
        self._set_bits(set_mask=BIT_RST)
        time.sleep(0.008)

        self.send_cmd(0x29)              # Display ON
        self.send_cmd(0x11)              # Sleep OUT
        time.sleep(0.150)
        self.send_cmd(0x36, 0x00)        # MADCTL
        self.send_cmd(0x3A, 0x70)        # COLMOD (24/18-bit DPI)
        self.send_cmd(0xB0, 0x00)        # Unlock manufacturer commands
        self.send_cmd(0xB8, 0x01)        # CABC / Backlight control
        self.send_cmd(0xB9, 0x01, 0xFF)  # PWM brightness max
        self.send_cmd(0xB0, 0x03)        # Lock manufacturer commands

    def sleep_panel(self):
        self.send_cmd(0x10)              # Sleep IN
        time.sleep(0.120)
        self.send_cmd(0x28)              # Display OFF

    def wake_panel(self):
        self.send_cmd(0x29)              # Display ON
        self.send_cmd(0x11)              # Sleep OUT


def set_backlight(percent: int):
    """Control GPIO 12 hardware PWM backlight via /sys/class/pwm/pwmchip0/pwm0."""
    percent = max(0, min(100, int(percent)))
    chips = sorted(glob.glob("/sys/class/pwm/pwmchip*"))
    if not chips:
        raise RuntimeError(
            "No /sys/class/pwm/pwmchip* found. Add 'dtoverlay=pwm,pin=12,func=4' "
            "to /boot/firmware/config.txt and reboot."
        )
    chip = chips[0]
    pwm0 = os.path.join(chip, "pwm0")
    if not os.path.isdir(pwm0):
        with open(os.path.join(chip, "export"), "w") as f:
            f.write("0")
        for _ in range(20):
            if os.path.exists(os.path.join(pwm0, "period")):
                break
            time.sleep(0.05)

    period_ns = 1_000_000  # 1 kHz (flicker-free)
    duty_ns = int(period_ns * percent / 100)

    def _w(name: str, val: int):
        with open(os.path.join(pwm0, name), "w") as f:
            f.write(str(val))

    _w("enable", 0)
    _w("period", period_ns)
    _w("duty_cycle", duty_ns)
    if percent > 0:
        _w("enable", 1)


def haptic_click(bus: I2CBus, waveform: int = 2):
    """Trigger a DRV2605 haptic click (2=Click, 25=Bump, 48=Buzz, 86=Press)."""
    bus.write_reg8(ADDR_DRV2605, 0x01, 0x00)  # MODE: out of standby / INTTRIG
    fb = bus.read_reg8(ADDR_DRV2605, 0x1A)
    bus.write_reg8(ADDR_DRV2605, 0x1A, fb & 0x7F)  # ERM motor
    c3 = bus.read_reg8(ADDR_DRV2605, 0x1D)
    bus.write_reg8(ADDR_DRV2605, 0x1D, c3 | 0x20)  # ERM open-loop
    bus.write_reg8(ADDR_DRV2605, 0x03, 1)     # Library 1
    bus.write_reg8(ADDR_DRV2605, 0x04, waveform)
    bus.write_reg8(ADDR_DRV2605, 0x05, 0)     # End sequence
    bus.write_reg8(ADDR_DRV2605, 0x0C, 1)     # GO


def read_battery(bus: I2CBus) -> dict:
    """Read live battery stats from BQ27441 fuel gauge (0x55)."""
    voltage_mv = bus.read_reg16_le(ADDR_BQ27441, 0x04)
    soc_pct = bus.read_reg16_le(ADDR_BQ27441, 0x1C)
    raw_curr = bus.read_reg16_le(ADDR_BQ27441, 0x10)
    avg_ma = raw_curr - 65536 if raw_curr >= 32768 else raw_curr
    temp_k10 = bus.read_reg16_le(ADDR_BQ27441, 0x02)
    temp_c = round((temp_k10 * 0.1) - 273.15, 1)
    soh_pct = bus.read_reg16_le(ADDR_BQ27441, 0x20) & 0xFF
    return {
        "soc_pct": soc_pct,
        "voltage_mv": voltage_mv,
        "avg_ma": avg_ma,
        "temp_c": temp_c,
        "soh_pct": soh_pct,
    }


def draw_test_pattern():
    """Draw a Google-Home-style color-tile test pattern directly to /dev/fb0."""
    fb_path = "/dev/fb0"
    if not os.path.exists(fb_path):
        raise RuntimeError("/dev/fb0 not found. Did you comment out dtoverlay=vc4-kms-v3d?")

    with open("/sys/class/graphics/fb0/virtual_size") as f:
        w, h = map(int, f.read().strip().split(","))
    with open("/sys/class/graphics/fb0/bits_per_pixel") as f:
        bpp = int(f.read().strip())
    with open("/sys/class/graphics/fb0/stride") as f:
        stride = int(f.read().strip())

    print(f"  Framebuffer: {w}x{h} @ {bpp}bpp (stride={stride})")

    def pack_rgb(r: int, g: int, b: int) -> bytes:
        if bpp == 32:
            return bytes([b, g, r, 0xFF])
        if bpp == 16:
            rgb565 = ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)
            return struct.pack("<H", rgb565)
        if bpp == 24:
            return bytes([b, g, r])
        raise RuntimeError(f"Unsupported bpp: {bpp}")

    bg = pack_rgb(18, 19, 24)        # Dark Material background
    tiles = [
        pack_rgb(255, 196, 86),      # Warm Hue amber
        pack_rgb(98, 178, 255),      # Cool white / blue
        pack_rgb(142, 224, 152),     # Mint green
        pack_rgb(242, 139, 130),     # Coral red
    ]
    border = pack_rgb(255, 255, 255)
    px_size = bpp // 8

    buf = bytearray(stride * h)
    # Fill background
    bg_row = bg * w + bytes(stride - w * px_size)
    for y in range(h):
        buf[y * stride : (y + 1) * stride] = bg_row

    # 4-pixel white frame around the screen perimeter to verify alignment
    for y in range(h):
        if y < 4 or y >= h - 4:
            buf[y * stride : y * stride + w * px_size] = border * w
        else:
            buf[y * stride : y * stride + 4 * px_size] = border * 4
            buf[y * stride + (w - 4) * px_size : y * stride + w * px_size] = border * 4

    # Draw 4 horizontal Google-Home-style pill bands (2x2 grid)
    margin = 28
    gap = 20
    tw = (w - 2 * margin - gap) // 2
    th = 160
    for idx, color in enumerate(tiles):
        col = idx % 2
        row = idx // 2
        x0 = margin + col * (tw + gap)
        y0 = 140 + row * (th + gap)
        tile_row = color * tw
        for y in range(y0, min(y0 + th, h)):
            start = y * stride + x0 * px_size
            buf[start : start + tw * px_size] = tile_row

    with open(fb_path, "wb") as f:
        f.write(buf)


def init_buttons(bus: I2CBus):
    """Configure MCP23017 #1 (0x20) with pull-ups for reading all 13 physical buttons."""
    bus.write_reg8(ADDR_MCP_BUTTONS, MCP_IODIRA, 0xBF)
    bus.write_reg8(ADDR_MCP_BUTTONS, MCP_IODIRB, 0xFF)
    bus.write_reg8(ADDR_MCP_BUTTONS, MCP_GPPUA, 0xBF)
    bus.write_reg8(ADDR_MCP_BUTTONS, MCP_GPPUB, 0xFF)
    # Mirror INTA/INTB, active-low interrupt on GPIO 18
    bus.write_reg8(ADDR_MCP_BUTTONS, MCP_IOCONA, 0x40)
    bus.write_reg8(ADDR_MCP_BUTTONS, MCP_IOCONB, 0x40)
    bus.write_reg8(ADDR_MCP_BUTTONS, MCP_INTCONA, 0x00)
    bus.write_reg8(ADDR_MCP_BUTTONS, MCP_INTCONB, 0x00)
    bus.write_reg8(ADDR_MCP_BUTTONS, MCP_GPINTENA, 0xBF)
    bus.write_reg8(ADDR_MCP_BUTTONS, MCP_GPINTENB, 0xFF)
    # Clear any pending interrupts
    bus.read_reg8(ADDR_MCP_BUTTONS, MCP_INTCAPA)
    bus.read_reg8(ADDR_MCP_BUTTONS, MCP_INTCAPB)


def find_goodix_event_device():
    for path in sorted(glob.glob("/sys/class/input/event*/device/name")):
        try:
            name = open(path).read().strip()
            if "goodix" in name.lower():
                ev = path.split("/")[4]
                return f"/dev/input/{ev}", name
        except OSError:
            pass
    return None, None


def cmd_test():
    print("=== YIO Remote v1 Phase 1 Hardware Self-Test ===")
    bus = find_yio_i2c_bus()
    print(f"[OK] Found YIO I2C bus at {bus.path}")

    devices = [
        (ADDR_MCP_BUTTONS, "MCP23017 #1 (13 Buttons)"),
        (ADDR_MCP_DISPLAY, "MCP23017 #2 (LCD SPI + Charger)"),
        (ADDR_APDS9960,    "APDS-9960   (Proximity/ALS/Gesture)"),
        (ADDR_BQ27441,     "BQ27441     (Battery Fuel Gauge)"),
        (ADDR_DRV2605,     "DRV2605     (Haptic Motor)"),
    ]
    for addr, label in devices:
        ok = bus.probe(addr)
        print(f"  [{'OK' if ok else 'MISSING'}] 0x{addr:02X} — {label}")

    if bus.probe(ADDR_APDS9960):
        chip_id = bus.read_reg8(ADDR_APDS9960, 0x92)
        print(f"  APDS-9960 Chip ID: 0x{chip_id:02X} (expected 0xAB)")

    if bus.probe(ADDR_BQ27441):
        bat = read_battery(bus)
        print(
            f"  Battery: {bat['soc_pct']}% | {bat['voltage_mv']} mV | "
            f"{bat['avg_ma']} mA | {bat['temp_c']} C | Health {bat['soh_pct']}%"
        )

    print("[..] Initializing Sharp 480x800 LCD via 9-bit SPI...")
    SharpDisplaySPI(bus).init_panel()
    print("[OK] LCD SPI init complete")

    print("[..] Setting hardware PWM backlight (GPIO 12) to 80%...")
    set_backlight(80)
    print("[OK] Backlight ON")

    print("[..] Drawing 4-tile test pattern to /dev/fb0...")
    draw_test_pattern()
    print("[OK] Test pattern drawn — look at the remote screen!")

    if bus.probe(ADDR_DRV2605):
        print("[..] Triggering haptic motor bump...")
        haptic_click(bus, waveform=25)
        print("[OK] Haptic pulse sent")

    ev_path, ev_name = find_goodix_event_device()
    if ev_path:
        print(f"[OK] Goodix touchscreen found: {ev_path} ({ev_name})")
    else:
        print("[WARN] Goodix touchscreen not found in /sys/class/input/event* (check dmesg | grep -i goodix)")

    bus.close()
    print("\nSelf-test finished! Run 'sudo python3 yio_hw.py monitor' to test all 13 buttons + touch.")


def cmd_monitor():
    bus = find_yio_i2c_bus()
    init_buttons(bus)
    prev_a = bus.read_reg8(ADDR_MCP_BUTTONS, MCP_GPIOA)
    prev_b = bus.read_reg8(ADDR_MCP_BUTTONS, MCP_GPIOB)

    ev_path, ev_name = find_goodix_event_device()
    ev_fd = None
    if ev_path:
        ev_fd = os.open(ev_path, os.O_RDONLY | os.O_NONBLOCK)
        print(f"Listening on {ev_path} ({ev_name}) + MCP23017 buttons on {bus.path}")
    else:
        print(f"Listening on MCP23017 buttons on {bus.path} (no Goodix touch device found)")
    print("Press any button or tap the touchscreen (Ctrl+C to exit)...\n")

    # Linux 32-bit input_event struct: 2x int32 (tv_sec, tv_usec), uint16 type, uint16 code, int32 value = 16 bytes
    ev_fmt = "iiHHi"
    ev_size = struct.calcsize(ev_fmt)
    tx = ty = None

    try:
        while True:
            # Poll MCP23017 buttons at ~50 Hz
            cur_a = bus.read_reg8(ADDR_MCP_BUTTONS, MCP_GPIOA)
            cur_b = bus.read_reg8(ADDR_MCP_BUTTONS, MCP_GPIOB)
            diff_a = prev_a ^ cur_a
            diff_b = prev_b ^ cur_b
            if diff_a:
                for mask, name in BUTTONS_PORT_A.items():
                    if diff_a & mask:
                        pressed = not (cur_a & mask)
                        print(f"[BUTTON] {name:14s} {'PRESSED' if pressed else 'RELEASED'}")
                        if pressed:
                            try:
                                haptic_click(bus, waveform=2)
                            except OSError:
                                pass
                prev_a = cur_a
            if diff_b:
                for mask, name in BUTTONS_PORT_B.items():
                    if diff_b & mask:
                        pressed = not (cur_b & mask)
                        print(f"[BUTTON] {name:14s} {'PRESSED' if pressed else 'RELEASED'}")
                        if pressed:
                            try:
                                haptic_click(bus, waveform=2)
                            except OSError:
                                pass
                prev_b = cur_b

            # Drain Goodix touch events if present
            if ev_fd is not None:
                r, _, _ = select.select([ev_fd], [], [], 0.02)
                if r:
                    try:
                        chunk = os.read(ev_fd, ev_size * 32)
                        for i in range(0, len(chunk) - (len(chunk) % ev_size), ev_size):
                            _, _, etype, code, val = struct.unpack_from(ev_fmt, chunk, i)
                            if etype == 3 and code in (0, 53):  # ABS_X / ABS_MT_POSITION_X
                                tx = val
                            elif etype == 3 and code in (1, 54):  # ABS_Y / ABS_MT_POSITION_Y
                                ty = val
                            elif etype == 0 and code == 0 and (tx is not None or ty is not None):
                                print(f"[TOUCH]  raw x={tx}, y={ty}")
                                tx = ty = None
                    except BlockingIOError:
                        pass
            else:
                time.sleep(0.02)
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        if ev_fd is not None:
            os.close(ev_fd)
        bus.close()


def main():
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    cmd = sys.argv[1].lower()
    if cmd == "test":
        cmd_test()
    elif cmd == "monitor":
        cmd_monitor()
    elif cmd == "init":
        bus = find_yio_i2c_bus()
        SharpDisplaySPI(bus).init_panel()
        bus.close()
        set_backlight(80)
        print("Display initialized and backlight set to 80%.")
    elif cmd == "sleep":
        set_backlight(0)
        bus = find_yio_i2c_bus()
        SharpDisplaySPI(bus).sleep_panel()
        bus.close()
        print("Display sleeping.")
    elif cmd == "wake":
        bus = find_yio_i2c_bus()
        SharpDisplaySPI(bus).wake_panel()
        bus.close()
        set_backlight(80)
        print("Display awake.")
    elif cmd == "brightness":
        if len(sys.argv) < 3:
            print("Usage: yio_hw.py brightness <0-100>")
            sys.exit(1)
        set_backlight(int(sys.argv[2]))
    else:
        print(f"Unknown command: {cmd}")
        sys.exit(1)


if __name__ == "__main__":
    main()
