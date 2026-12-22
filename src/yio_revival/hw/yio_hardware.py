"""YIO Remote v1 Hardware Driver (Pi Zero W) + Desktop Mock Fallback.

Drives all verified YIO Remote v1 PCB peripherals using Linux kernel interfaces
(zero wiringPi dependency):
  - Sharp 480x800 DPI LCD 9-bit SPI init/sleep/wake via MCP23017 #2 (0x21)
  - GPIO 12 hardware PWM backlight (/sys/class/pwm/pwmchip0/pwm0)
  - 13 physical buttons via MCP23017 #1 (0x20) with short & long press (>500ms)
  - DRV2605 haptic motor (0x5A)
  - BQ27441 battery fuel gauge (0x55)
  - APDS-9960 proximity wake + ambient light auto-brightness (0x39)
"""

from __future__ import annotations

import asyncio
import fcntl
import glob
import logging
import os
import time
from dataclasses import dataclass
from typing import Callable

from yio_revival.models import BatteryState

log = logging.getLogger(__name__)

I2C_SLAVE = 0x0703

ADDR_MCP_BUTTONS = 0x20
ADDR_MCP_DISPLAY = 0x21
ADDR_APDS9960 = 0x39
ADDR_BQ27441 = 0x55
ADDR_DRV2605 = 0x5A

MCP_IODIRA, MCP_IODIRB = 0x00, 0x01
MCP_GPINTENA, MCP_GPINTENB = 0x04, 0x05
MCP_INTCONA, MCP_INTCONB = 0x08, 0x09
MCP_IOCONA, MCP_IOCONB = 0x0A, 0x0B
MCP_GPPUA, MCP_GPPUB = 0x0C, 0x0D
MCP_INTCAPA, MCP_INTCAPB = 0x10, 0x11
MCP_GPIOA, MCP_GPIOB = 0x12, 0x13
MCP_OLATA, MCP_OLATB = 0x14, 0x15

BIT_RST = 1 << 4
BIT_CS = 1 << 5
BIT_MOSI = 1 << 6
BIT_CLK = 1 << 7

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


@dataclass
class ButtonEvent:
    name: str
    is_long: bool = False


class ButtonStateMachine:
    """Debounced short-press / long-press detector for all 13 MCP23017 buttons."""

    def __init__(self, long_press_sec: float = 0.5):
        self.long_press_sec = long_press_sec
        self._down_since: dict[str, float] = {}
        self._long_fired: set[str] = set()

    def update(self, pressed_buttons: set[str], now: float | None = None) -> list[ButtonEvent]:
        t = time.monotonic() if now is None else now
        events: list[ButtonEvent] = []

        # Newly pressed buttons
        for name in pressed_buttons:
            if name not in self._down_since:
                self._down_since[name] = t
            elif name not in self._long_fired and (t - self._down_since[name]) >= self.long_press_sec:
                self._long_fired.add(name)
                events.append(ButtonEvent(name=name, is_long=True))

        # Released buttons
        released = [name for name in self._down_since if name not in pressed_buttons]
        for name in released:
            self._down_since.pop(name, None)
            if name in self._long_fired:
                self._long_fired.discard(name)
            else:
                events.append(ButtonEvent(name=name, is_long=False))

        return events


class I2CBus:
    """Minimal Linux /dev/i2c-* wrapper using stdlib ioctl."""

    def __init__(self, path: str):
        self.path = path
        self.fd = os.open(path, os.O_RDWR)
        self._addr: int | None = None

    def close(self) -> None:
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def _select(self, addr: int) -> None:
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

    def write_reg8(self, addr: int, reg: int, val: int) -> None:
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


class BaseHardware:
    """Interface implemented by both real YIO Pi hardware and desktop mock."""

    is_mock: bool = True

    def __init__(self, long_press_ms: int = 500):
        self.on_button: Callable[[ButtonEvent], None] | None = None
        self.on_battery: Callable[[BatteryState], None] | None = None
        self.on_proximity_wake: Callable[[], None] | None = None
        self.on_ambient_light: Callable[[int], None] | None = None
        self.haptics_enabled = True
        self.asleep = False
        self.proximity_monitor_active = False
        self._brightness = 80
        self._buttons_sm = ButtonStateMachine(long_press_sec=long_press_ms / 1000.0)

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        pass

    def stop(self) -> None:
        pass

    def haptic(self, effect: str = "click") -> None:
        pass

    def set_brightness(self, percent: int) -> None:
        self._brightness = max(0, min(100, int(percent)))

    def sleep_display(self) -> None:
        self.asleep = True

    def wake_display(self, brightness: int = 80) -> None:
        self.asleep = False
        self.set_brightness(brightness)


class MockHardware(BaseHardware):
    """Desktop simulator hardware backend (used automatically when not on a YIO Pi)."""

    is_mock = True

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        log.info("Hardware running in DESKTOP MOCK mode (no YIO I2C bus detected)")
        if self.on_battery:
            self.on_battery(BatteryState(soc_pct=88, voltage_mv=4090, avg_ma=-160, temp_c=27.5, soh_pct=96, charging=False))

    def haptic(self, effect: str = "click") -> None:
        if self.haptics_enabled:
            log.debug("[MOCK HAPTIC] %s", effect)

    def simulate_button(self, name: str, is_long: bool = False) -> None:
        if self.on_button:
            self.on_button(ButtonEvent(name=name, is_long=is_long))


class YioPiHardware(BaseHardware):
    """Real Raspberry Pi Zero W YIO Remote v1 hardware controller."""

    is_mock = False

    def __init__(self, bus: I2CBus, long_press_ms: int = 500):
        super().__init__(long_press_ms=long_press_ms)
        self.bus = bus
        self._tasks: list[asyncio.Task] = []
        self._olata = 0
        self._has_haptic = False
        self._has_battery = False
        self._has_apds = False
        self._pwm_initialized = False
        self._pwm_enabled = False
        self._last_hw_brightness: int | None = None
        self._als_ema: float | None = None

    @classmethod
    def try_open(cls, long_press_ms: int = 500) -> "YioPiHardware | None":
        for dev in sorted(glob.glob("/dev/i2c-*")):
            bus = None
            try:
                bus = I2CBus(dev)
                if bus.probe(ADDR_MCP_BUTTONS) and bus.probe(ADDR_MCP_DISPLAY):
                    log.info("Detected real YIO Remote PCB on %s", dev)
                    return cls(bus, long_press_ms=long_press_ms)
                bus.close()
            except OSError:
                if bus:
                    bus.close()
        return None

    # --- Sharp LCD 9-bit SPI over MCP23017 #2 (0x21) ---
    def _init_display_expander(self) -> None:
        iodira = self.bus.read_reg8(ADDR_MCP_DISPLAY, MCP_IODIRA)
        self.bus.write_reg8(ADDR_MCP_DISPLAY, MCP_IODIRA, iodira & ~(BIT_RST | BIT_CS | BIT_MOSI | BIT_CLK))
        # Keep GPB0 (pin 108) LOW so battery charging stays enabled
        iodirb = self.bus.read_reg8(ADDR_MCP_DISPLAY, MCP_IODIRB)
        self.bus.write_reg8(ADDR_MCP_DISPLAY, MCP_IODIRB, iodirb & ~0x01)
        olatb = self.bus.read_reg8(ADDR_MCP_DISPLAY, MCP_OLATB)
        self.bus.write_reg8(ADDR_MCP_DISPLAY, MCP_OLATB, olatb & ~0x01)

        self._olata = (self.bus.read_reg8(ADDR_MCP_DISPLAY, MCP_OLATA) | BIT_RST | BIT_CS | BIT_MOSI) & ~BIT_CLK
        self.bus.write_reg8(ADDR_MCP_DISPLAY, MCP_OLATA, self._olata)

    def _set_spi_bits(self, set_mask: int = 0, clear_mask: int = 0) -> None:
        self._olata = (self._olata | set_mask) & ~clear_mask
        self.bus.write_reg8(ADDR_MCP_DISPLAY, MCP_OLATA, self._olata)

    def _write_9bit(self, word9: int) -> None:
        self._set_spi_bits(set_mask=BIT_CS | BIT_MOSI, clear_mask=BIT_CLK)
        self._set_spi_bits(clear_mask=BIT_CS)
        for i in range(9):
            bit = (word9 >> (8 - i)) & 1
            if bit:
                self._set_spi_bits(set_mask=BIT_MOSI, clear_mask=BIT_CLK)
            else:
                self._set_spi_bits(clear_mask=BIT_MOSI | BIT_CLK)
            self._set_spi_bits(set_mask=BIT_CLK)
            self._set_spi_bits(clear_mask=BIT_CLK)
        self._set_spi_bits(set_mask=BIT_CS, clear_mask=BIT_CLK)

    def _lcd_cmd(self, cmd: int, *data: int) -> None:
        self._write_9bit(cmd & 0xFF)
        for b in data:
            self._write_9bit(0x100 | (b & 0xFF))

    def init_display(self) -> None:
        self._init_display_expander()
        self._set_spi_bits(clear_mask=BIT_RST)
        time.sleep(0.002)
        self._set_spi_bits(set_mask=BIT_RST)
        time.sleep(0.008)
        self._lcd_cmd(0x29)
        self._lcd_cmd(0x11)
        time.sleep(0.150)
        self._lcd_cmd(0x36, 0x00)
        self._lcd_cmd(0x3A, 0x70)
        self._lcd_cmd(0xB0, 0x00)
        self._lcd_cmd(0xB8, 0x01)
        self._lcd_cmd(0xB9, 0x01, 0xFF)
        self._lcd_cmd(0xB0, 0x03)

    def sleep_display(self) -> None:
        if self.asleep:
            return
        self.asleep = True
        self.set_brightness(0)
        try:
            self._lcd_cmd(0x10)
            time.sleep(0.120)
            self._lcd_cmd(0x28)
        except OSError as exc:
            log.warning("LCD sleep SPI error: %s", exc)

    def wake_display(self, brightness: int = 80) -> None:
        if not self.asleep:
            return
        self.asleep = False
        try:
            self._lcd_cmd(0x11)
            time.sleep(0.120)
            self._lcd_cmd(0x29)
        except OSError as exc:
            log.warning("LCD wake SPI error: %s", exc)
        self.set_brightness(brightness)

    def set_brightness(self, percent: int) -> None:
        percent = max(0, min(100, int(percent)))
        self._brightness = percent
        if self._pwm_initialized and self._last_hw_brightness == percent:
            return
        chips = sorted(glob.glob("/sys/class/pwm/pwmchip*"))
        if not chips:
            return
        chip = chips[0]
        pwm0 = os.path.join(chip, "pwm0")
        try:
            if not os.path.isdir(pwm0):
                with open(os.path.join(chip, "export"), "w", encoding="utf-8") as f:
                    f.write("0")
                time.sleep(0.05)
            period_ns = 1_000_000  # 1 kHz — flicker-free for Sharp LCD backlight
            duty_ns = int(period_ns * percent / 100)
            if not self._pwm_initialized:
                # Configure period once while disabled, then enable cleanly
                with open(os.path.join(pwm0, "enable"), "w", encoding="utf-8") as f:
                    f.write("0")
                with open(os.path.join(pwm0, "period"), "w", encoding="utf-8") as f:
                    f.write(str(period_ns))
                with open(os.path.join(pwm0, "duty_cycle"), "w", encoding="utf-8") as f:
                    f.write(str(duty_ns))
                if percent > 0:
                    with open(os.path.join(pwm0, "enable"), "w", encoding="utf-8") as f:
                        f.write("1")
                    self._pwm_enabled = True
                else:
                    self._pwm_enabled = False
                self._pwm_initialized = True
            else:
                # Update duty_cycle live without turning enable off -> zero flicker!
                if percent == 0:
                    if self._pwm_enabled:
                        with open(os.path.join(pwm0, "duty_cycle"), "w", encoding="utf-8") as f:
                            f.write("0")
                        with open(os.path.join(pwm0, "enable"), "w", encoding="utf-8") as f:
                            f.write("0")
                        self._pwm_enabled = False
                else:
                    with open(os.path.join(pwm0, "duty_cycle"), "w", encoding="utf-8") as f:
                        f.write(str(duty_ns))
                    if not self._pwm_enabled:
                        with open(os.path.join(pwm0, "enable"), "w", encoding="utf-8") as f:
                            f.write("1")
                        self._pwm_enabled = True
            self._last_hw_brightness = percent
        except OSError as exc:
            log.warning("Backlight PWM error: %s", exc)

    # --- Peripherals ---
    def _init_peripherals(self) -> None:
        # MCP23017 #1 buttons
        self.bus.write_reg8(ADDR_MCP_BUTTONS, MCP_IODIRA, 0xBF)
        self.bus.write_reg8(ADDR_MCP_BUTTONS, MCP_IODIRB, 0xFF)
        self.bus.write_reg8(ADDR_MCP_BUTTONS, MCP_GPPUA, 0xBF)
        self.bus.write_reg8(ADDR_MCP_BUTTONS, MCP_GPPUB, 0xFF)
        self.bus.write_reg8(ADDR_MCP_BUTTONS, MCP_IOCONA, 0x40)
        self.bus.write_reg8(ADDR_MCP_BUTTONS, MCP_IOCONB, 0x40)
        self.bus.read_reg8(ADDR_MCP_BUTTONS, MCP_INTCAPA)
        self.bus.read_reg8(ADDR_MCP_BUTTONS, MCP_INTCAPB)

        # DRV2605 haptics
        self._has_haptic = self.bus.probe(ADDR_DRV2605)
        if self._has_haptic:
            self.bus.write_reg8(ADDR_DRV2605, 0x01, 0x00)
            fb = self.bus.read_reg8(ADDR_DRV2605, 0x1A)
            self.bus.write_reg8(ADDR_DRV2605, 0x1A, fb & 0x7F)
            c3 = self.bus.read_reg8(ADDR_DRV2605, 0x1D)
            self.bus.write_reg8(ADDR_DRV2605, 0x1D, c3 | 0x20)
            self.bus.write_reg8(ADDR_DRV2605, 0x03, 1)

        # BQ27441 fuel gauge
        self._has_battery = self.bus.probe(ADDR_BQ27441)

        # APDS-9960 proximity (hand-wave wake) + ALS (auto-brightness)
        self._has_apds = self.bus.probe(ADDR_APDS9960)
        self._last_prox_wake = 0.0
        if self._has_apds:
            # PPULSE (0x8E): 16us pulse length (bits 7:6 = 10) + 8 pulses (bits 5:0 = 7) -> 0x87
            self.bus.write_reg8(ADDR_APDS9960, 0x8E, 0x87)
            # CONTROL (0x8F): 100mA LED drive (00) + 4x PGAIN (10 -> 0x08) + 1x AGAIN (00)
            self.bus.write_reg8(ADDR_APDS9960, 0x8F, 0x08)
            # CONFIG2 (0x90): 150% LED boost (0x11) for crisp hand-wave range through glass
            self.bus.write_reg8(ADDR_APDS9960, 0x90, 0x11)
            # ENABLE (0x80): Power ON + ALS Enable + Proximity Enable (0x07)
            self.bus.write_reg8(ADDR_APDS9960, 0x80, 0x07)

    def haptic(self, effect: str = "click") -> None:
        if not (self.haptics_enabled and self._has_haptic):
            return
        waveforms = {"click": 2, "bump": 25, "buzz": 48, "press": 86}
        w = waveforms.get(effect, 2)
        try:
            self.bus.write_reg8(ADDR_DRV2605, 0x04, w)
            self.bus.write_reg8(ADDR_DRV2605, 0x05, 0)
            self.bus.write_reg8(ADDR_DRV2605, 0x0C, 1)
        except OSError:
            pass

    def _read_pressed_buttons(self) -> set[str]:
        # Single 2-byte sequential I2C read (GPIOA + GPIOB) halves bit-banged i2c-gpio CPU load
        ab = self.bus.read_reg16_le(ADDR_MCP_BUTTONS, MCP_GPIOA)
        a = ab & 0xFF
        b = (ab >> 8) & 0xFF
        pressed: set[str] = set()
        for mask, name in BUTTONS_PORT_A.items():
            if not (a & mask):
                pressed.add(name)
        for mask, name in BUTTONS_PORT_B.items():
            if not (b & mask):
                pressed.add(name)
        return pressed

    def _read_battery(self) -> BatteryState | None:
        if not self._has_battery:
            return None
        try:
            voltage_mv = self.bus.read_reg16_le(ADDR_BQ27441, 0x04)
            soc_pct = self.bus.read_reg16_le(ADDR_BQ27441, 0x1C)
            raw_curr = self.bus.read_reg16_le(ADDR_BQ27441, 0x10)
            avg_ma = raw_curr - 65536 if raw_curr >= 32768 else raw_curr
            temp_k10 = self.bus.read_reg16_le(ADDR_BQ27441, 0x02)
            soh_pct = self.bus.read_reg16_le(ADDR_BQ27441, 0x20) & 0xFF
            return BatteryState(
                soc_pct=max(0, min(100, soc_pct)),
                voltage_mv=voltage_mv,
                avg_ma=avg_ma,
                temp_c=round(temp_k10 * 0.1 - 273.15, 1),
                soh_pct=soh_pct,
                charging=avg_ma > 20,
            )
        except OSError:
            return None

    async def _poll_buttons_loop(self) -> None:
        while True:
            try:
                pressed = self._read_pressed_buttons()
                for ev in self._buttons_sm.update(pressed):
                    self.haptic("buzz" if ev.is_long else "click")
                    if self.on_button:
                        self.on_button(ev)
            except OSError as exc:
                log.warning("Button poll error: %s", exc)
            await asyncio.sleep(0.05)  # 20 Hz responsive polling (friendly to bit-banged i2c-gpio)

    async def _poll_sensors_loop(self) -> None:
        tick = 0
        while True:
            try:
                if self._has_apds:
                    if (self.asleep or self.proximity_monitor_active) and self.on_proximity_wake:
                        pdata = self.bus.read_reg8(ADDR_APDS9960, 0x9C)
                        now = time.monotonic()
                        if pdata >= 25 and (now - self._last_prox_wake) >= 1.5:
                            self._last_prox_wake = now
                            log.info("APDS-9960 hand-wave wake triggered (pdata=%d)", pdata)
                            self.on_proximity_wake()
                    elif not self.asleep and tick % 8 == 0 and self.on_ambient_light:
                        clear_lux = self.bus.read_reg16_le(ADDR_APDS9960, 0x94)
                        # Map raw clear channel (~0..800) to comfortable 25..100% PWM with smoothing
                        target = max(25.0, min(100.0, 25.0 + (min(clear_lux, 800) / 800.0) * 75.0))
                        if self._als_ema is None:
                            self._als_ema = target
                        else:
                            self._als_ema = self._als_ema * 0.7 + target * 0.3
                        pct = int(round(self._als_ema))
                        if self._last_hw_brightness is None or abs(pct - self._last_hw_brightness) >= 3:
                            self.on_ambient_light(pct)

                if tick % 20 == 0:
                    bat = self._read_battery()
                    if bat and self.on_battery:
                        self.on_battery(bat)
            except OSError as exc:
                log.debug("Sensor poll error: %s", exc)
            tick += 1
            await asyncio.sleep(0.25)

    def start(self, loop: asyncio.AbstractEventLoop) -> None:
        self.init_display()
        self._init_peripherals()
        self.set_brightness(self._brightness)
        self._tasks = [
            loop.create_task(self._poll_buttons_loop()),
            loop.create_task(self._poll_sensors_loop()),
        ]

    def stop(self) -> None:
        for t in self._tasks:
            t.cancel()
        self._tasks.clear()
        self.bus.close()


def create_hardware(force_mock: bool = False, long_press_ms: int = 500) -> BaseHardware:
    if not force_mock:
        real = YioPiHardware.try_open(long_press_ms=long_press_ms)
        if real is not None:
            return real
    return MockHardware(long_press_ms=long_press_ms)
