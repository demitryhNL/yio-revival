"""Core controller bridging YIO Hardware, Philips Hue CLIP v2, Android TV, and PyQt5 QML."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from pathlib import Path
from typing import Any

from yio_revival.backends.hue_client import BaseHueClient, HueClipV2Client, MockHueClient
from yio_revival.backends.local_services import (
    DailyWallpaperService,
    NotesStore,
    WeatherService,
    WifiService,
    read_system_telemetry,
)
from yio_revival.backends.tv_client import AndroidTvRemoteV2Client, BaseTvClient, MockTvClient
from yio_revival.backends.web_portal import WebPortalServer
from yio_revival.backends.household_services import (
    AfvalService,
    EnergyAndP1Service,
    build_wifi_qr_svg_uri,
)
from yio_revival.backends.ytmusic_cast import YouTubeMusicCastService
from yio_revival.config import WEATHER_CITIES, AppConfig
from yio_revival.hw.yio_hardware import BaseHardware, ButtonEvent, create_hardware
from yio_revival.models import BatteryState, describe_tv_app

log = logging.getLogger(__name__)


class RemoteCore:
    """Headless orchestrator running an asyncio event loop on a dedicated background thread.

    Designed so it can be unit-tested cleanly without PyQt5 installed, while QtBridge
    wraps it for the QML UI on the Pi Zero W.
    """

    def __init__(
        self,
        config: AppConfig,
        config_path: Path,
        mock_hw: bool = False,
        mock_hue: bool = False,
        mock_tv: bool = False,
        enable_web_portal: bool = True,
    ) -> None:
        self.config = config
        self.config_path = config_path
        self.enable_web_portal = enable_web_portal

        self.hw: BaseHardware = create_hardware(
            force_mock=mock_hw,
            long_press_ms=config.hardware.long_press_ms,
        )
        self.hw.haptics_enabled = config.hardware.haptics_enabled
        self.hw.set_brightness(config.hardware.manual_brightness)

        self.hue: BaseHueClient = (
            MockHueClient()
            if mock_hue
            else HueClipV2Client(bridge_ip=config.hue.bridge_ip, app_key=config.hue.app_key)
        )
        self.tv: BaseTvClient = (
            MockTvClient()
            if mock_tv
            else AndroidTvRemoteV2Client(
                host=config.tv.host,
                cert_file=config.tv.cert_file,
                key_file=config.tv.key_file,
                name=config.tv.name,
            )
        )
        self.weather = WeatherService(
            latitude=config.ui.weather_lat,
            longitude=config.ui.weather_lon,
            city=config.ui.weather_city,
            mock=mock_hue and mock_tv,
        )
        self.wallpaper = DailyWallpaperService(
            cache_dir=config_path.parent / "wallpapers",
            mock=mock_hue and mock_tv,
        )
        self.wifi = WifiService(mock=mock_hw)
        self.notes = NotesStore(config_path.parent / "notes.json")
        self.music = YouTubeMusicCastService(
            config_dir=config_path.parent,
            active_target=config.music.active_target,
            cast_name=config.music.cast_name,
            heos_host=config.music.heos_host,
            heos_pid=config.music.heos_pid,
            heos_name=config.music.heos_name,
            bt_mac=config.music.bt_mac,
            bt_name=config.music.bt_name,
            mock=mock_hue and mock_tv,
        )
        self.energy = EnergyAndP1Service(
            p1_host=config.household.p1_host,
            mock=mock_hue and mock_tv,
        )
        self.afval = AfvalService(
            postcode=config.household.afval_postcode,
            house_number=config.household.afval_house_number,
            mock=mock_hue and mock_tv,
        )
        self._qr_cache_key: tuple[str, str, str] | None = None
        self._qr_cache_uri: str = ""
        self._rev_lights = 1
        self._rev_rooms = 1
        self._rev_notes = 1
        self._rev_music = 1
        self.web_portal = WebPortalServer(self)
        self.sys_info: dict[str, Any] = read_system_telemetry()

        self.battery = BatteryState()
        self.dock_clock_active = False
        self.last_activity = time.monotonic()
        self.status_message = ""

        self._loop = asyncio.new_event_loop()
        self._thread: threading.Thread | None = None
        self._sleep_task: asyncio.Task | None = None
        self._ui_notify_cb: Any = None

        # Wire callbacks
        self.hw.on_button = self._on_button_event
        self.hw.on_battery = self._on_battery_update
        self.hw.on_proximity_wake = self._on_proximity_wake
        self.hw.on_ambient_light = self._on_ambient_light
        self.hue.on_state_changed = self._on_hue_changed
        self.tv.on_state_changed = self._notify_ui
        self.notes.on_changed = self._on_notes_changed
        self.music.on_state_changed = self._on_music_changed
        self.energy.on_state_changed = self._notify_ui

    def set_ui_callback(self, cb) -> None:
        self._ui_notify_cb = cb

    def _on_hue_changed(self) -> None:
        self._rev_lights += 1
        self._rev_rooms += 1
        self._notify_ui()

    def _on_notes_changed(self) -> None:
        self._rev_notes += 1
        self._notify_ui()

    def _on_music_changed(self) -> None:
        self._rev_music += 1
        self._notify_ui()

    def _notify_ui(self) -> None:
        if self._ui_notify_cb:
            self._ui_notify_cb()

    # --- Lifecycle ---
    def start(self) -> None:
        def _runner() -> None:
            asyncio.set_event_loop(self._loop)
            self._loop.create_task(self._async_start())
            self._loop.run_forever()

        self._thread = threading.Thread(target=_runner, name="yio-asyncio", daemon=True)
        self._thread.start()

    async def _async_start(self) -> None:
        self.hw.start(self._loop)
        tasks = [self.hue.start(), self.tv.start(), self.music.start(), self.weather.refresh(), self.energy.refresh_prices(), self.energy.refresh_p1(), self.afval.refresh(), self.wifi.scan()]
        if self.config.ui.daily_wallpaper:
            tasks.append(self.wallpaper.refresh(day_offset=0))
        if self.enable_web_portal:
            tasks.append(self.web_portal.start())
        await asyncio.gather(*tasks, return_exceptions=True)
        self._sleep_task = self._loop.create_task(self._idle_sleep_watchdog())
        self._notify_ui()

    def stop(self) -> None:
        if self._loop.is_running():
            fut = asyncio.run_coroutine_threadsafe(self._async_stop(), self._loop)
            try:
                fut.result(timeout=3.0)
            except Exception:
                pass
            self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread:
            self._thread.join(timeout=2.0)

    async def _async_stop(self) -> None:
        if self._sleep_task:
            self._sleep_task.cancel()
        self.hw.stop()
        current = asyncio.current_task()
        pending = [t for t in asyncio.all_tasks(self._loop) if t is not current and not t.done()]
        for t in pending:
            t.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        await asyncio.gather(self.hue.stop(), self.tv.stop(), self.music.stop(), self.web_portal.stop())

    def submit(self, coro) -> None:
        if self._loop.is_running():
            asyncio.run_coroutine_threadsafe(coro, self._loop)

    # --- Power / Sleep / Sensors / Hand-Wave Wake ---
    def _set_dock_clock(self, active: bool) -> None:
        self.dock_clock_active = active
        self.hw.proximity_monitor_active = active

    def touch_activity(self) -> None:
        self.last_activity = time.monotonic()
        if self.hw.asleep or self.dock_clock_active:
            self.wake()

    def wake(self) -> None:
        self.last_activity = time.monotonic()
        was_dock = self.dock_clock_active
        self._set_dock_clock(False)
        self.hw.wake_display(self.config.hardware.manual_brightness)
        if was_dock:
            self.hw.set_brightness(self.config.hardware.manual_brightness)
        self._notify_ui()

    def sleep_now(self) -> None:
        self._set_dock_clock(False)
        self.hw.sleep_display()
        self._notify_ui()

    def _on_proximity_wake(self) -> None:
        if self.config.hardware.proximity_wake:
            self.hw.haptic("click")
            self.wake()

    async def _idle_sleep_watchdog(self) -> None:
        weather_ticks = 0
        p1_ticks = 0
        price_ticks = 0
        afval_ticks = 0
        while True:
            await asyncio.sleep(2.0)
            weather_ticks += 1
            p1_ticks += 1
            price_ticks += 1
            afval_ticks += 1
            if p1_ticks >= 3:  # Every 6s poll local HomeWizard P1 Meter (if configured & awake)
                p1_ticks = 0
                if self.energy.p1_host and not self.hw.asleep:
                    try:
                        await self.energy.refresh_p1()
                    except Exception:
                        pass
            if weather_ticks >= 300:  # Every ~10 minutes refresh Open-Meteo + Buienradar 2h rain alert
                weather_ticks = 0
                try:
                    await self.weather.refresh()
                    self._notify_ui()
                except Exception:
                    pass
            if price_ticks >= 900:  # Every ~30 minutes refresh EnergyZero NL electricity prices
                price_ticks = 0
                try:
                    await self.energy.refresh_prices()
                except Exception:
                    pass
            if afval_ticks >= 10800:  # Every ~6 hours refresh Oude IJsselstreek Afvalkalender
                afval_ticks = 0
                try:
                    await self.afval.refresh()
                    self._notify_ui()
                except Exception:
                    pass

            idle_sec = time.monotonic() - self.last_activity
            timeout = self.config.hardware.sleep_timeout_sec

            dock_aod = self.battery.charging and self.config.hardware.dock_standby_clock
            bat_aod = (
                not self.battery.charging
                and self.config.hardware.always_on_clock
                and self.battery.soc_pct > self.config.hardware.low_battery_pct
            )

            if dock_aod or bat_aod:
                aod_delay = min(15, timeout) if (dock_aod and timeout > 0) else (timeout if timeout > 0 else 25)
                if not self.dock_clock_active and idle_sec >= aod_delay:
                    target_bri = 30 if self.battery.charging else 18
                    log.info("Idle (%ss): entering StandBy AOD Clock (bri=%d%%)", aod_delay, target_bri)
                    if self.hw.asleep:
                        self.hw.wake_display(target_bri)
                    else:
                        self.hw.set_brightness(target_bri)
                    self._set_dock_clock(True)
                    self._notify_ui()
                continue

            # If battery dropped below low_battery_pct while in AOD, fall back to full sleep
            if self.dock_clock_active and not (dock_aod or bat_aod):
                self._set_dock_clock(False)
                self.hw.sleep_display()
                self._notify_ui()
                continue

            dock_hold = self.battery.charging and self.config.hardware.keep_awake_on_dock
            if timeout > 0 and not self.hw.asleep and not dock_hold:
                if idle_sec >= timeout:
                    log.info("Idle timeout (%ss) reached; putting Sharp LCD to sleep", timeout)
                    self.hw.sleep_display()
                    self._notify_ui()

    def _on_battery_update(self, bat: BatteryState) -> None:
        was_charging = self.battery.charging
        changed = (bat.soc_pct != self.battery.soc_pct) or (bat.charging != was_charging)
        self.battery = bat
        if bat.charging and not was_charging:
            self.last_activity = time.monotonic()
        elif not bat.charging and was_charging and self.dock_clock_active and not self.config.hardware.always_on_clock:
            self._set_dock_clock(False)
            self.hw.set_brightness(self.config.hardware.manual_brightness)
            changed = True
        if changed:
            self._notify_ui()

    def _on_ambient_light(self, suggested_pwm: int) -> None:
        if self.config.hardware.auto_brightness and not self.hw.asleep and not self.dock_clock_active:
            self.hw.set_brightness(suggested_pwm)

    # --- Physical 13-Button Mapping ---
    def _primary_room(self):
        target = self.config.hue.primary_room_name.lower()
        for r in self.hue.rooms:
            if target in r.name.lower():
                return r
        return self.hue.rooms[0] if self.hue.rooms else None

    def _execute_mapped_action(self, action_spec: str) -> bool:
        """Execute a custom button action like 'tv:POWER', 'macro:movie', 'light_toggle:<id>', 'room_toggle:<id>', 'scene:<id>'."""
        spec = (action_spec or "").strip()
        if not spec or ":" not in spec:
            return False
        kind, target = spec.split(":", 1)
        if kind == "tv":
            self.submit(self.tv.send_key(target))
            return True
        if kind == "macro":
            self.run_macro(target)
            return True
        if kind == "light_toggle":
            self.submit(self.hue.toggle_light(target))
            return True
        if kind == "room_toggle":
            self.submit(self.hue.toggle_room(target))
            return True
        if kind == "room_dim_up":
            room = next((r for r in self.hue.rooms if r.grouped_light_id == target), None)
            if room:
                self.submit(self.hue.set_room_brightness(target, room.brightness + 15))
            return True
        if kind == "room_dim_down":
            room = next((r for r in self.hue.rooms if r.grouped_light_id == target), None)
            if room:
                self.submit(self.hue.set_room_brightness(target, room.brightness - 15))
            return True
        if kind == "scene":
            self.submit(self.hue.activate_scene(target))
            return True
        return False

    def set_button_mapping(self, button: str, press_type: str, action_spec: str) -> None:
        self.touch_activity()
        bmap = dict(self.config.hardware.button_map or {})
        entry = dict(bmap.get(button, {}))
        if action_spec:
            entry[press_type] = action_spec
        else:
            entry.pop(press_type, None)
        if entry:
            bmap[button] = entry
        else:
            bmap.pop(button, None)
        self.config.hardware.button_map = bmap
        self.config.save(self.config_path)
        self._notify_ui()

    def reset_button_map(self) -> None:
        self.touch_activity()
        self.config.hardware.button_map = {}
        self.config.save(self.config_path)
        self.status_message = "Button mappings reset to defaults"
        self._notify_ui()

    def _on_button_event(self, ev: ButtonEvent) -> None:
        self.touch_activity()
        press_type = "long" if ev.is_long else "short"
        log.info("Button event: %s (%s)", ev.name, press_type.upper())

        # 1) Custom user button remapping (configured in Web Console) takes priority
        custom = (self.config.hardware.button_map or {}).get(ev.name, {}).get(press_type, "")
        if custom and self._execute_mapped_action(custom):
            return

        # 1.5) Active YouTube Music playback: physical Volume / Play / Skip control the active cast speaker!
        if self.music.play_state in ("play", "pause") and not ev.is_long:
            if ev.name == "VOLUME_UP":
                self.submit(self.music.set_volume(self.music.volume + 5))
                return
            if ev.name == "VOLUME_DOWN":
                self.submit(self.music.set_volume(self.music.volume - 5))
                return
            if ev.name == "BOTTOM_LEFT":
                self.submit(self.music.play_pause())
                return
            if ev.name == "DPAD_RIGHT":
                self.submit(self.music.next_track())
                return
            if ev.name == "DPAD_LEFT":
                self.submit(self.music.prev_track())
                return

        # 2) Context-aware mode: when TV is in Standby, repurpose Vol / D-pad to control Hue lights
        if self.config.hardware.context_aware_buttons and not self.tv.state.power_on and not ev.is_long:
            room = self._primary_room()
            if room:
                if ev.name in ("VOLUME_UP", "DPAD_UP"):
                    self.submit(self.hue.set_room_brightness(room.grouped_light_id, room.brightness + 15))
                    return
                if ev.name in ("VOLUME_DOWN", "DPAD_DOWN"):
                    self.submit(self.hue.set_room_brightness(room.grouped_light_id, room.brightness - 15))
                    return
                if ev.name == "DPAD_MIDDLE":
                    self.submit(self.hue.toggle_room(room.grouped_light_id))
                    return
                if ev.name == "BOTTOM_LEFT":
                    self.run_macro("relax")
                    return

        key_map = {
            "DPAD_UP": "DPAD_UP",
            "DPAD_DOWN": "DPAD_DOWN",
            "DPAD_LEFT": "DPAD_LEFT",
            "DPAD_RIGHT": "DPAD_RIGHT",
            "DPAD_MIDDLE": "DPAD_CENTER",
            "TOP_LEFT": "BACK",
            "TOP_RIGHT": "HOME",
            "VOLUME_UP": "VOLUME_UP",
            "VOLUME_DOWN": "VOLUME_DOWN",
            "BOTTOM_LEFT": "MEDIA_PLAY_PAUSE",
        }

        if ev.name == "BOTTOM_RIGHT":
            if ev.is_long:
                act = self.config.hardware.hold_mute_action
                if act == "movie_mode":
                    self.run_macro("movie")
                elif act == "all_off":
                    self.run_macro("all_off")
                else:
                    room = self._primary_room()
                    if room:
                        self.submit(self.hue.toggle_room(room.grouped_light_id))
            else:
                self.submit(self.tv.send_key("MUTE"))
            return

        if ev.name in ("CHANNEL_UP", "CHANNEL_DOWN"):
            action = self.config.hardware.channel_rocker_action
            if action == "tv_channel":
                self.submit(self.tv.send_key(ev.name))
            elif action == "tv_volume":
                self.submit(self.tv.send_key("VOLUME_UP" if ev.name == "CHANNEL_UP" else "VOLUME_DOWN"))
            else:
                room = self._primary_room()
                if room:
                    delta = 15 if ev.name == "CHANNEL_UP" else -15
                    self.submit(self.hue.set_room_brightness(room.grouped_light_id, room.brightness + delta))
            return

        if ev.name == "TOP_RIGHT" and ev.is_long:
            self.submit(self.tv.send_key("POWER"))
            return

        if ev.name in key_map:
            self.submit(self.tv.send_key(key_map[ev.name]))

    # --- Macros & Settings ---
    def run_macro(self, name: str) -> None:
        self.touch_activity()
        self.hw.haptic("bump")
        if name == "movie":
            self.submit(self.hue.set_all_rooms(True, brightness=15, hex_color="#ff9d3b"))
            if not self.tv.state.power_on:
                self.submit(self.tv.send_key("POWER"))
        elif name == "bright":
            self.submit(self.hue.set_all_rooms(True, brightness=100, hex_color="#f5f7ff"))
        elif name == "relax":
            self.submit(self.hue.set_all_rooms(True, brightness=45, hex_color="#ffbd59"))
        elif name == "all_off":
            self.submit(self.hue.set_all_rooms(False))
            if self.tv.state.power_on:
                self.submit(self.tv.send_key("POWER"))

    def set_auto_brightness(self, enabled: bool) -> None:
        self.update_setting("hardware", "auto_brightness", bool(enabled))

    def set_haptics(self, enabled: bool) -> None:
        self.update_setting("hardware", "haptics_enabled", bool(enabled))

    def update_setting(self, section: str, key: str, value: Any) -> None:
        self.touch_activity()
        sec_obj = getattr(self.config, section, None)
        if sec_obj is None or not hasattr(sec_obj, key):
            return
        setattr(sec_obj, key, value)

        if section == "hardware":
            if key == "haptics_enabled":
                self.hw.haptics_enabled = bool(value)
            elif key == "manual_brightness":
                bri = max(5, min(100, int(value)))
                self.config.hardware.manual_brightness = bri
                if not self.config.hardware.auto_brightness:
                    self.hw.set_brightness(bri)
            elif key == "auto_brightness" and not value:
                self.hw.set_brightness(self.config.hardware.manual_brightness)
            elif key == "long_press_ms":
                ms = max(200, min(1500, int(value)))
                self.config.hardware.long_press_ms = ms
                self.hw._buttons_sm.long_press_sec = ms / 1000.0
            elif key == "sleep_timeout_sec":
                self.config.hardware.sleep_timeout_sec = max(0, min(600, int(value)))
            elif key == "low_battery_pct":
                self.config.hardware.low_battery_pct = max(5, min(40, int(value)))
        elif section == "ui":
            if key == "weather_city":
                city = str(value)
                if city in WEATHER_CITIES:
                    lat, lon = WEATHER_CITIES[city]
                    self.config.ui.weather_lat = lat
                    self.config.ui.weather_lon = lon
                    self.weather.city = city
                    self.weather.latitude = lat
                    self.weather.longitude = lon
                    self.submit(self.weather.refresh())
            elif key == "default_tab":
                self.config.ui.default_tab = max(0, min(5, int(value)))
            elif key == "daily_wallpaper" and bool(value):
                self.submit(self.wallpaper.refresh(day_offset=0))
        elif section == "household":
            if key == "p1_host":
                self.energy.p1_host = str(value).strip()
                self.energy.p1_data["host"] = self.energy.p1_host
                self.submit(self.energy.refresh_p1())
            elif key in ("afval_postcode", "afval_house_number"):
                self.afval.postcode = self.config.household.afval_postcode.replace(" ", "").upper()
                self.afval.house_number = self.config.household.afval_house_number.strip().upper()
                self.submit(self.afval.refresh())

        self.config.save(self.config_path)
        self._notify_ui()

    def reset_settings(self) -> None:
        self.touch_activity()
        self.config.reset_preferences()
        self.hw.haptics_enabled = self.config.hardware.haptics_enabled
        self.hw.set_brightness(self.config.hardware.manual_brightness)
        self.config.save(self.config_path)
        self.status_message = "Preferences reset to defaults (Hue & TV pairing kept)"
        self._notify_ui()

    def system_action(self, action: str) -> None:
        self.touch_activity()
        if action == "haptic_buzz":
            self.hw.haptic("buzz")
            self.status_message = "Sent DRV2605 haptic pulse"
            self._notify_ui()
            return
        if action == "refresh_sys":
            self.refresh_sys_info()
            return

        async def _run_cmd(cmd: list[str], label: str) -> None:
            if self.hw.is_mock:
                self.status_message = f"[Mock] Would run: {label}"
                self._notify_ui()
                return
            try:
                proc = await asyncio.create_subprocess_exec(*cmd)
                await proc.wait()
            except Exception as exc:
                self.status_message = f"{label} failed: {exc}"
                self._notify_ui()

        if action == "update_github":
            async def _update_from_github() -> None:
                if self.hw.is_mock:
                    self.status_message = "[Mock] Would git pull & restart from GitHub"
                    self._notify_ui()
                    return
                candidates = [
                    Path("/home/pi/yio-revival"),
                    Path.home() / "yio-revival",
                    Path(__file__).resolve().parents[2],
                ]
                repo_dir = next((d for d in candidates if (d / ".git").is_dir()), None)
                if not repo_dir:
                    self.status_message = "Git repo not found (expected ~/yio-revival)"
                    self._notify_ui()
                    return
                self.status_message = "Checking GitHub for updates..."
                self._notify_ui()
                try:
                    # Run git fetch/pull as repo owner (e.g. pi) so .git permissions stay clean,
                    # compare against FETCH_HEAD (works even on shallow/single-branch clones where
                    # refs/remotes/origin/main isn't updated), and always verify /opt/yio/revival/src/.
                    pull_cmd = (
                        f"cd '{repo_dir}' && "
                        "OWNER=$(stat -c %U .) && "
                        "run_git() { "
                        "  if [ \"$(id -u)\" = \"0\" ] && [ \"$OWNER\" != \"root\" ]; then "
                        f"    runuser -u \"$OWNER\" -- git -c safe.directory='{repo_dir}' \"$@\"; "
                        f"  else git -c safe.directory='{repo_dir}' \"$@\"; fi; "
                        "} && "
                        "run_git fetch --prune origin main && "
                        "LOCAL=$(run_git rev-parse HEAD) && "
                        "REMOTE=$(run_git rev-parse FETCH_HEAD) && "
                        "SHORT=$(run_git rev-parse --short FETCH_HEAD) && "
                        "CHANGED=0 && "
                        "if [ \"$LOCAL\" != \"$REMOTE\" ]; then "
                        "  run_git merge --ff-only FETCH_HEAD && CHANGED=1; "
                        "fi && "
                        "RSYNC_OUT=$(rsync -ai --delete src/ /opt/yio/revival/src/) && "
                        "if [ -n \"$RSYNC_OUT\" ]; then CHANGED=1; fi && "
                        "if [ \"$CHANGED\" = \"1\" ]; then "
                        "  cp deploy/yio-revival.service /etc/systemd/system/yio-revival.service && "
                        "  systemctl daemon-reload && "
                        "  echo \"UPDATED:$SHORT\"; "
                        "else "
                        "  echo \"UP_TO_DATE:$SHORT\"; "
                        "fi"
                    )
                    proc = await asyncio.create_subprocess_exec(
                        "bash", "-c", pull_cmd,
                        stdout=asyncio.subprocess.PIPE,
                        stderr=asyncio.subprocess.PIPE,
                    )
                    out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=60.0)
                    out_s = out_b.decode("utf-8", errors="replace").strip()
                    err_s = err_b.decode("utf-8", errors="replace").strip()
                    if proc.returncode != 0:
                        self.status_message = f"Update failed: {(err_s or out_s)[:90]}"
                        self._notify_ui()
                        return
                    short_sha = ""
                    for line in reversed(out_s.splitlines()):
                        if line.startswith("UP_TO_DATE:") or line.startswith("UPDATED:"):
                            short_sha = line.split(":", 1)[1].strip()
                            break
                    sha_tag = f" ({short_sha})" if short_sha else ""
                    if "UP_TO_DATE:" in out_s:
                        self.status_message = f"Already up to date with GitHub{sha_tag}!"
                        self._notify_ui()
                        return
                    self.status_message = f"Updated from GitHub{sha_tag}! Restarting YIO Revival..."
                    self._notify_ui()
                    await asyncio.sleep(0.8)
                    await asyncio.create_subprocess_exec("systemctl", "restart", "yio-revival.service")
                except Exception as exc:
                    self.status_message = f"GitHub update error: {exc}"
                    self._notify_ui()

            self.submit(_update_from_github())
            return

        if action == "restart_app":
            self.submit(_run_cmd(["sudo", "systemctl", "restart", "yio-revival.service"], "Restart YIO Revival"))
        elif action == "reboot_pi":
            self.submit(_run_cmd(["sudo", "reboot"], "Reboot Pi Zero W"))

    def refresh_sys_info(self) -> None:
        self.sys_info = read_system_telemetry()
        self._notify_ui()

    def scan_wifi(self) -> None:
        async def _task() -> None:
            self.status_message = "Scanning 2.4 GHz Wi-Fi..."
            self._notify_ui()
            await self.wifi.scan()
            self.status_message = f"Found {len(self.wifi.networks)} Wi-Fi networks"
            self._notify_ui()

        self.submit(_task())

    def connect_wifi(self, ssid: str, password: str = "") -> None:
        async def _task() -> None:
            self.status_message = f"Connecting to {ssid}..."
            self._notify_ui()
            ok, msg = await self.wifi.connect(ssid, password)
            self.status_message = msg
            if ok:
                self.sys_info = read_system_telemetry()
            self._notify_ui()

        self.submit(_task())

    def refresh_wallpaper(self, day_offset: int = 0) -> None:
        async def _task() -> None:
            await self.wallpaper.refresh(day_offset=day_offset)
            self._notify_ui()

        self.submit(_task())

    def media_action(self, action: str) -> None:
        self.touch_activity()
        self.hw.haptic("click")
        if self.music.play_state in ("play", "pause"):
            if action == "play_pause":
                self.submit(self.music.play_pause())
            elif action == "stop":
                self.submit(self.music.stop_playback())
            elif action == "next":
                self.submit(self.music.next_track())
            elif action == "prev":
                self.submit(self.music.prev_track())
            elif action == "vol_up":
                self.submit(self.music.set_volume(self.music.volume + 5))
            elif action == "vol_down":
                self.submit(self.music.set_volume(self.music.volume - 5))
            return
        tv_map = {
            "play_pause": "MEDIA_PLAY_PAUSE",
            "stop": "HOME",
            "next": "MEDIA_NEXT",
            "prev": "MEDIA_PREVIOUS",
            "vol_up": "VOLUME_UP",
            "vol_down": "VOLUME_DOWN",
        }
        if action in tv_map:
            self.submit(self.tv.send_key(tv_map[action]))

    def _active_media_snapshot(self) -> dict[str, Any]:
        cur = self.music.current_track()
        if self.music.play_state in ("play", "pause") and cur:
            return {
                "active": True,
                "kind": "music",
                "title": cur["title"],
                "subtitle": f"{cur['artist']} • {self.music.active_target_label()}",
                "source": "YouTube Music",
                "playing": self.music.play_state == "play",
                "volume": self.music.volume,
                "accentHex": cur.get("accent", "#ef4444"),
                "icon": "music",
                "artworkUrl": cur.get("localThumb") or cur.get("thumb") or "",
            }
        app_info = describe_tv_app(self.tv.state.current_app)
        if self.tv.state.power_on and self.tv.state.current_app not in ("", "Home", "Standby", "Settings"):
            return {
                "active": True,
                "kind": "tv",
                "title": app_info["title"],
                "subtitle": f"Playing on {self.tv.state.name}",
                "source": "Android TV",
                "playing": True,
                "volume": self.tv.state.volume,
                "accentHex": app_info["accentHex"],
                "icon": app_info["icon"],
                "artworkUrl": "",
            }
        return {
            "active": False,
            "kind": "",
            "title": "",
            "subtitle": "",
            "source": "",
            "playing": False,
            "volume": 0,
            "accentHex": "#38bdf8",
            "icon": "tv",
            "artworkUrl": "",
        }

    def _guest_wifi_snapshot(self) -> dict[str, Any]:
        ssid = (self.config.household.guest_wifi_ssid or self.wifi.ssid or "").strip()
        pwd = self.config.household.guest_wifi_password or ""
        sec = self.config.household.guest_wifi_security or "WPA"
        ck = (ssid, pwd, sec)
        if ck != self._qr_cache_key:
            self._qr_cache_key = ck
            self._qr_cache_uri = build_wifi_qr_svg_uri(ssid, pwd, sec) if ssid else ""
        return {
            "ssid": ssid,
            "password": pwd,
            "security": sec,
            "configured": bool(ssid),
            "qrUri": self._qr_cache_uri,
        }

    def snapshot(self) -> dict[str, Any]:
        """Plain JSON-serializable state snapshot consumed directly by QML and Web Portal."""
        app_info = describe_tv_app(self.tv.state.current_app if self.tv.state.power_on else "Standby")
        notes_list = self.notes.as_list()
        open_notes = sum(1 for n in notes_list if not n.get("done"))
        lights_on_count = (
            sum(1 for lt in self.hue.lights if lt.on)
            if self.hue.lights
            else sum(1 for r in self.hue.rooms if r.on)
        )
        return {
            "hueConnected": self.hue.connected,
            "hueBridgeIp": self.hue.bridge_ip or self.config.hue.bridge_ip,
            "lightsOnCount": lights_on_count,
            "lightsRev": self._rev_lights,
            "roomsRev": self._rev_rooms,
            "notesRev": self._rev_notes,
            "musicRev": self._rev_music,
            "music": self.music.as_dict(),
            "energy": self.energy.as_dict(),
            "afval": self.afval.data,
            "guestWifi": self._guest_wifi_snapshot(),
            "lights": [
                {
                    "id": lt.id,
                    "name": lt.name,
                    "roomName": lt.room_name,
                    "on": lt.on,
                    "brightness": lt.brightness,
                    "colorHex": lt.color_hex,
                    "supportsColor": lt.supports_color,
                    "icon": lt.icon,
                }
                for lt in self.hue.lights
            ],
            "rooms": [
                {
                    "id": r.id,
                    "groupedLightId": r.grouped_light_id,
                    "name": r.name,
                    "on": r.on,
                    "brightness": r.brightness,
                    "colorHex": r.color_hex,
                    "icon": r.icon,
                    "scenes": [
                        {"id": s.id, "name": s.name, "accentHex": s.accent_hex}
                        for s in r.scenes
                    ],
                }
                for r in self.hue.rooms
            ],
            "tvConnected": self.tv.state.connected,
            "tvPaired": self.tv.state.paired,
            "tvHost": self.tv.state.host or self.config.tv.host,
            "tvName": self.tv.state.name,
            "tvPowerOn": self.tv.state.power_on,
            "tvVolume": self.tv.state.volume,
            "tvMuted": self.tv.state.muted,
            "tvCurrentApp": app_info["title"],
            "tvNowPlaying": {
                "active": self.tv.state.power_on,
                "title": app_info["title"],
                "packageName": app_info["packageName"],
                "subtitle": (f"Now playing on {self.tv.state.name}" if self.tv.state.power_on else "TV is in standby"),
                "accentHex": app_info["accentHex"],
                "icon": app_info["icon"],
                "artworkUrl": "",
            },
            "media": self._active_media_snapshot(),
            "wallpaper": self.wallpaper.data,
            "batteryPct": self.battery.soc_pct,
            "batteryCharging": self.battery.charging,
            "dockClockActive": self.dock_clock_active,
            "batteryVoltageMv": self.battery.voltage_mv,
            "batteryMa": self.battery.avg_ma,
            "batteryTempC": self.battery.temp_c,
            "batterySohPct": self.battery.soh_pct,
            "autoBrightness": self.config.hardware.auto_brightness,
            "hapticsEnabled": self.config.hardware.haptics_enabled,
            "settings": {
                "primaryRoomName": self.config.hue.primary_room_name,
                "autoBrightness": self.config.hardware.auto_brightness,
                "manualBrightness": self.config.hardware.manual_brightness,
                "hapticsEnabled": self.config.hardware.haptics_enabled,
                "hapticStrength": self.config.hardware.haptic_strength,
                "sleepTimeoutSec": self.config.hardware.sleep_timeout_sec,
                "longPressMs": self.config.hardware.long_press_ms,
                "proximityWake": self.config.hardware.proximity_wake,
                "dockStandbyClock": self.config.hardware.dock_standby_clock,
                "alwaysOnClock": self.config.hardware.always_on_clock,
                "keepAwakeOnDock": self.config.hardware.keep_awake_on_dock,
                "lowBatteryPct": self.config.hardware.low_battery_pct,
                "channelRockerAction": self.config.hardware.channel_rocker_action,
                "holdMuteAction": self.config.hardware.hold_mute_action,
                "contextAwareButtons": self.config.hardware.context_aware_buttons,
                "buttonMap": self.config.hardware.button_map,
                "touchDevice": self.config.hardware.touch_device,
                "touchParams": self.config.hardware.touch_params,
                "accentHex": self.config.ui.accent_hex,
                "defaultTab": self.config.ui.default_tab,
                "clock24h": self.config.ui.clock_24h,
                "tempUnit": self.config.ui.temp_unit,
                "weatherCity": self.config.ui.weather_city,
                "dailyWallpaper": self.config.ui.daily_wallpaper,
                "p1Host": self.config.household.p1_host,
                "afvalPostcode": self.config.household.afval_postcode,
                "afvalHouseNumber": self.config.household.afval_house_number,
                "guestWifiSsid": self.config.household.guest_wifi_ssid,
                "guestWifiPassword": self.config.household.guest_wifi_password,
                "guestWifiSecurity": self.config.household.guest_wifi_security,
            },
            "weatherCities": list(WEATHER_CITIES.keys()),
            "isMockHw": self.hw.is_mock,
            "statusMessage": self.status_message,
            "weather": self.weather.data,
            "wifi": self.wifi.as_dict(),
            "notes": notes_list,
            "openNotesCount": open_notes,
            "sysInfo": self.sys_info,
        }


def build_qt_bridge(core: RemoteCore):
    """Wrap RemoteCore in a PyQt5 QObject with Signals/Slots for QML."""
    from PyQt5.QtCore import QObject, QTimer, pyqtProperty, pyqtSignal, pyqtSlot

    class QtBridge(QObject):
        stateChanged = pyqtSignal()
        _scheduleFlush = pyqtSignal()
        pairingMessage = pyqtSignal(str)

        def __init__(self, backend: RemoteCore) -> None:
            super().__init__()
            self._core = backend
            self._cached_state = self._core.snapshot()
            # Coalesce rapid backend bursts (e.g., Hue SSE / slider drags) into 60ms UI ticks
            self._flush_timer = QTimer(self)
            self._flush_timer.setSingleShot(True)
            self._flush_timer.setInterval(60)
            self._flush_timer.timeout.connect(self._flush_now)
            self._scheduleFlush.connect(self._arm_flush)
            self._core.set_ui_callback(self._on_backend_changed)

        def _on_backend_changed(self) -> None:
            self._scheduleFlush.emit()

        def _arm_flush(self) -> None:
            if not self._flush_timer.isActive():
                self._flush_timer.start()

        def _flush_now(self) -> None:
            self._cached_state = self._core.snapshot()
            self.stateChanged.emit()

        @pyqtProperty("QVariantMap", notify=stateChanged)
        def state(self):
            return self._cached_state

        @pyqtSlot()
        def wake(self) -> None:
            self._core.wake()

        @pyqtSlot(str)
        def haptic(self, effect: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic(effect)

        # --- Individual Hue Lights ---
        @pyqtSlot(str)
        def toggleLight(self, light_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.hue.toggle_light(light_id))

        @pyqtSlot(str, int)
        def setLightBrightness(self, light_id: str, brightness: int) -> None:
            self._core.touch_activity()
            self._core.submit(self._core.hue.set_light_brightness(light_id, brightness))

        @pyqtSlot(str, str)
        def setLightColor(self, light_id: str, hex_color: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.hue.set_light_color(light_id, hex_color))

        # --- Hue Rooms & Scenes ---
        @pyqtSlot(str)
        def toggleRoom(self, grouped_light_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.hue.toggle_room(grouped_light_id))

        @pyqtSlot(str, int)
        def setRoomBrightness(self, grouped_light_id: str, brightness: int) -> None:
            self._core.touch_activity()
            self._core.submit(self._core.hue.set_room_brightness(grouped_light_id, brightness))

        @pyqtSlot(str, str)
        def setRoomColor(self, grouped_light_id: str, hex_color: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.hue.set_room_color(grouped_light_id, hex_color))

        @pyqtSlot(str)
        def activateScene(self, scene_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.hue.activate_scene(scene_id))

        @pyqtSlot(str)
        def runMacro(self, macro_name: str) -> None:
            self._core.run_macro(macro_name)

        @pyqtSlot(str)
        def sendTvKey(self, key_code: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.tv.send_key(key_code))

        @pyqtSlot(str, str)
        def launchTvApp(self, app_name: str, app_url: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("bump")
            self._core.submit(self._core.tv.launch_app(app_name, app_url))

        @pyqtSlot(bool)
        def setAutoBrightness(self, enabled: bool) -> None:
            self._core.set_auto_brightness(enabled)

        @pyqtSlot(bool)
        def setHaptics(self, enabled: bool) -> None:
            self._core.set_haptics(enabled)

        @pyqtSlot(str, str, "QVariant")
        def updateSetting(self, section: str, key: str, value: Any) -> None:
            self._core.update_setting(section, key, value)

        @pyqtSlot()
        def resetSettings(self) -> None:
            self._core.reset_settings()

        @pyqtSlot(str)
        def systemAction(self, action: str) -> None:
            self._core.system_action(action)

        @pyqtSlot()
        def refreshWeather(self) -> None:
            self._core.touch_activity()
            self._core.submit(self._core.weather.refresh())

        @pyqtSlot(int)
        def refreshWallpaper(self, day_offset: int) -> None:
            self._core.touch_activity()
            self._core.refresh_wallpaper(day_offset)

        @pyqtSlot(str)
        def mediaAction(self, action: str) -> None:
            self._core.media_action(action)

        @pyqtSlot(str)
        def addNote(self, text: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.notes.add(text)

        @pyqtSlot(str)
        def toggleNote(self, note_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.notes.toggle(note_id)

        @pyqtSlot(str)
        def deleteNote(self, note_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.notes.delete(note_id)

        @pyqtSlot()
        def clearDoneNotes(self) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.notes.clear_done()

        # --- YouTube Music & Multi-Target Cast ---
        @pyqtSlot()
        def musicLoadHome(self) -> None:
            self._core.touch_activity()
            self._core.submit(self._core.music.load_home())

        @pyqtSlot()
        def musicLoadLibrary(self) -> None:
            self._core.touch_activity()
            self._core.submit(self._core.music.load_library())

        @pyqtSlot(str, str)
        def musicOpenPlaylist(self, playlist_id: str, title: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.music.open_playlist(playlist_id, title))

        @pyqtSlot(str, str)
        def musicSearch(self, query: str, filter_type: str) -> None:
            self._core.touch_activity()
            self._core.submit(self._core.music.search(query, filter_type))

        @pyqtSlot(str)
        def musicPlayTrack(self, video_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("bump")
            self._core.submit(self._core.music.play_track_by_id(video_id))

        @pyqtSlot(str)
        def musicPlayNext(self, video_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.music.play_next(video_id))

        @pyqtSlot(str)
        def musicAddQueue(self, video_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.music.add_to_queue(video_id))

        @pyqtSlot(str)
        def musicStartRadio(self, video_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("bump")
            self._core.submit(self._core.music.start_radio(video_id))

        @pyqtSlot(str)
        def musicToggleLike(self, video_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.music.toggle_like(video_id))

        @pyqtSlot(int)
        def musicJumpQueue(self, idx: int) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.music.jump_queue(idx))

        @pyqtSlot()
        def musicToggleShuffle(self) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.music.toggle_shuffle()

        @pyqtSlot()
        def musicCycleRepeat(self) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.music.cycle_repeat()

        @pyqtSlot(int)
        def musicSetVolume(self, level: int) -> None:
            self._core.touch_activity()
            self._core.submit(self._core.music.set_volume(level))

        @pyqtSlot(str, str)
        def musicSelectTarget(self, target_kind: str, device_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.config.music.active_target = target_kind
            if target_kind == "cast" and device_id:
                self._core.config.music.cast_name = device_id
            elif target_kind == "bluetooth" and device_id:
                self._core.config.music.bt_mac = device_id
            self._core.config.save(self._core.config_path)
            self._core.submit(self._core.music.select_target(target_kind, device_id))

        @pyqtSlot()
        def musicDiscoverAll(self) -> None:
            self._core.touch_activity()
            async def _all():
                await asyncio.gather(
                    self._core.music.discover_cast(),
                    self._core.music.discover_heos(),
                    self._core.music.scan_bluetooth(),
                    return_exceptions=True,
                )
            self._core.submit(_all())

        @pyqtSlot()
        def discoverP1(self) -> None:
            self._core.touch_activity()
            async def _task():
                ip = await self._core.energy.discover_p1()
                if ip:
                    self._core.config.household.p1_host = ip
                    self._core.config.save(self._core.config_path)
                    self._core.status_message = f"Found HomeWizard P1 at {ip}"
                else:
                    self._core.status_message = "No HomeWizard P1 found via mDNS; enter IP"
                self._core._notify_ui()
            self._core.submit(_task())

        @pyqtSlot()
        def refreshHousehold(self) -> None:
            self._core.touch_activity()
            async def _task():
                await asyncio.gather(
                    self._core.energy.refresh_prices(),
                    self._core.energy.refresh_p1(),
                    self._core.afval.refresh(),
                    return_exceptions=True,
                )
                self._core._notify_ui()
            self._core.submit(_task())

        @pyqtSlot(str, str, str)
        def setButtonMapping(self, button: str, press_type: str, action_spec: str) -> None:
            self._core.hw.haptic("click")
            self._core.set_button_mapping(button, press_type, action_spec)

        @pyqtSlot()
        def resetButtonMap(self) -> None:
            self._core.hw.haptic("click")
            self._core.reset_button_map()

        @pyqtSlot()
        def musicDiscoverHeos(self) -> None:
            self._core.touch_activity()
            async def _task():
                ip = await self._core.music.discover_heos()
                if ip:
                    self._core.config.music.heos_host = ip
                    self._core.config.save(self._core.config_path)
                    self._core.status_message = f"Found HEOS at {ip}"
                else:
                    self._core.status_message = "No HEOS found; enter IP"
                self._core._notify_ui()
            self._core.submit(_task())

        @pyqtSlot(str)
        def musicConnectHeos(self, host: str) -> None:
            self._core.touch_activity()
            async def _task():
                ok, msg = await self._core.music.connect_heos(host)
                if ok:
                    self._core.config.music.heos_host = host.strip()
                    self._core.config.music.heos_pid = self._core.music.heos_pid
                    self._core.config.music.heos_name = self._core.music.heos_name
                    self._core.config.save(self._core.config_path)
                self._core.status_message = msg
                self._core._notify_ui()
            self._core.submit(_task())

        @pyqtSlot()
        def refreshSysInfo(self) -> None:
            self._core.refresh_sys_info()

        @pyqtSlot()
        def scanWifi(self) -> None:
            self._core.touch_activity()
            self._core.scan_wifi()

        @pyqtSlot(str, str)
        def connectWifi(self, ssid: str, password: str) -> None:
            self._core.touch_activity()
            self._core.connect_wifi(ssid, password)

        @pyqtSlot()
        def discoverHue(self) -> None:
            async def _task() -> None:
                ip = await self._core.hue.discover_bridge()
                if ip:
                    self._core.config.hue.bridge_ip = ip
                    self._core.config.save(self._core.config_path)
                    self._core.status_message = f"Found Hue Bridge at {ip}"
                else:
                    self._core.status_message = "Hue auto-discovery failed; enter IP manually"
                self._core._notify_ui()

            self._core.submit(_task())

        @pyqtSlot(str)
        def pairHue(self, bridge_ip: str) -> None:
            async def _task() -> None:
                ok, result = await self._core.hue.pair_link_button(bridge_ip)
                if ok:
                    self._core.config.hue.bridge_ip = bridge_ip.strip()
                    self._core.config.hue.app_key = result
                    self._core.config.save(self._core.config_path)
                    self._core.status_message = f"Paired with Hue Bridge ({bridge_ip})"
                else:
                    self._core.status_message = f"Hue pairing: {result}"
                self._core._notify_ui()

            self._core.submit(_task())

        @pyqtSlot()
        def discoverTv(self) -> None:
            async def _task() -> None:
                ip, name = await self._core.tv.discover_tv()
                if ip:
                    self._core.config.tv.host = ip
                    self._core.config.tv.name = name or "Android TV"
                    self._core.config.save(self._core.config_path)
                    self._core.status_message = f"Found Android TV: {name} ({ip})"
                else:
                    self._core.status_message = "No Android TV found via mDNS; enter IP manually"
                self._core._notify_ui()

            self._core.submit(_task())

        @pyqtSlot(str)
        def startTvPairing(self, host: str) -> None:
            async def _task() -> None:
                ok, msg = await self._core.tv.start_pairing(host)
                if ok:
                    self._core.config.tv.host = host.strip()
                    self._core.config.save(self._core.config_path)
                self._core.status_message = msg
                self.pairingMessage.emit(msg)
                self._core._notify_ui()

            self._core.submit(_task())

        @pyqtSlot(str)
        def finishTvPairing(self, pin: str) -> None:
            async def _task() -> None:
                ok, msg = await self._core.tv.finish_pairing(pin)
                self._core.status_message = msg
                self.pairingMessage.emit(msg)
                self._core._notify_ui()

            self._core.submit(_task())

    return QtBridge(core)
