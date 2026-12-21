"""Core application controller bridging asyncio backends + YIO hardware to PyQt5/QML."""

from __future__ import annotations

import asyncio
import logging
import threading
import time
from pathlib import Path
from typing import Any

from yio_revival.apps_loader import discover_local_apps
from yio_revival.backends.heos_client import BaseHeosClient, HeosClient, MockHeosClient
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
from yio_revival.config import WEATHER_CITIES, AppConfig
from yio_revival.hw.yio_hardware import BaseHardware, ButtonEvent, create_hardware
from yio_revival.models import ANDROID_TV_APPS, BatteryState

log = logging.getLogger(__name__)


class RemoteCore:
    """Headless orchestrator (testable without Qt!) for Hue, Android TV, HEOS, Hardware, and Local Apps."""

    def __init__(
        self,
        config: AppConfig,
        config_path: Path,
        app_dirs: list[Path],
        mock_hw: bool = False,
        mock_hue: bool = False,
        mock_tv: bool = False,
        enable_web_notes: bool = True,
    ) -> None:
        self.config = config
        self.config_path = config_path
        self.app_dirs = app_dirs
        self.enable_web_notes = enable_web_notes and config.ui.notes_web_editor

        self.hw: BaseHardware = create_hardware(
            force_mock=mock_hw,
            long_press_ms=config.hardware.long_press_ms,
        )
        self.hw.haptics_enabled = config.hardware.haptics_enabled

        self.hue: BaseHueClient = (
            MockHueClient()
            if mock_hue
            else HueClipV2Client(config.hue.bridge_ip, config.hue.app_key)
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
        self.heos: BaseHeosClient = (
            MockHeosClient(auth_dir=config_path.parent)
            if (mock_hue and mock_tv)
            else HeosClient(
                host=config.heos.host,
                player_id=config.heos.player_id,
                player_name=config.heos.player_name,
                auth_dir=config_path.parent,
            )
        )

        self.notes = NotesStore(config_path.parent / "notes.json")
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
        self.web_portal = WebPortalServer(self)
        self.sys_info: dict[str, Any] = read_system_telemetry()
        self.active_ambience: str = ""
        self.ambience_remaining_sec: int = 0

        self.battery = BatteryState()
        self.dock_clock_active = False
        self.local_apps = discover_local_apps(app_dirs)
        self.last_activity = time.monotonic()
        self.status_message = ""

        self._loop = asyncio.new_event_loop()
        self._thread: threading.Thread | None = None
        self._sleep_task: asyncio.Task | None = None
        self._ambience_task: asyncio.Task | None = None
        self._ui_notify_cb: Any = None

        # Wire callbacks
        self.hw.on_button = self._on_button_event
        self.hw.on_battery = self._on_battery_update
        self.hw.on_proximity_wake = self._on_proximity_wake
        self.hw.on_ambient_light = self._on_ambient_light
        self.hue.on_state_changed = self._notify_ui
        self.tv.on_state_changed = self._notify_ui
        self.heos.on_state_changed = self._notify_ui
        self.notes.on_changed = self._notify_ui

    def set_ui_callback(self, cb) -> None:
        self._ui_notify_cb = cb

    def _notify_ui(self) -> None:
        if self._ui_notify_cb:
            self._ui_notify_cb()

    def start(self) -> None:
        def _runner() -> None:
            asyncio.set_event_loop(self._loop)
            self._loop.create_task(self._async_start())
            self._loop.run_forever()

        self._thread = threading.Thread(target=_runner, name="yio-asyncio", daemon=True)
        self._thread.start()

    async def _async_start(self) -> None:
        self.hw.start(self._loop)
        tasks = [self.hue.start(), self.tv.start(), self.heos.start(), self.weather.refresh()]
        if self.config.ui.daily_wallpaper:
            tasks.append(self.wallpaper.refresh(0))
        if self.enable_web_notes:
            tasks.append(self.web_portal.start(port=8080))
        await asyncio.gather(*tasks)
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
        if self._ambience_task:
            self._ambience_task.cancel()
        current = asyncio.current_task()
        pending = [t for t in asyncio.all_tasks() if t is not current and not t.done()]
        for task in pending:
            task.cancel()
        if pending:
            await asyncio.gather(*pending, return_exceptions=True)
        await asyncio.gather(self.hue.stop(), self.tv.stop(), self.heos.stop(), self.web_portal.stop())
        self.hw.stop()

    def submit(self, coro) -> None:
        if self._loop.is_running():
            asyncio.run_coroutine_threadsafe(coro, self._loop)

    # --- Power / Sleep / Sensors ---
    def touch_activity(self) -> None:
        self.last_activity = time.monotonic()
        if self.hw.asleep or self.dock_clock_active:
            self.wake()

    def wake(self) -> None:
        self.last_activity = time.monotonic()
        was_dock = self.dock_clock_active
        self.dock_clock_active = False
        self.hw.wake_display(self.config.hardware.manual_brightness)
        if was_dock:
            self.hw.set_brightness(self.config.hardware.manual_brightness)
        self._notify_ui()

    def sleep_now(self) -> None:
        self.dock_clock_active = False
        self.hw.sleep_display()
        self._notify_ui()

    def _on_proximity_wake(self) -> None:
        if self.config.hardware.proximity_wake:
            self.wake()

    async def _idle_sleep_watchdog(self) -> None:
        while True:
            await asyncio.sleep(2.0)
            idle_sec = time.monotonic() - self.last_activity
            timeout = self.config.hardware.sleep_timeout_sec

            if self.battery.charging and self.config.hardware.dock_standby_clock:
                # On charging dock: show burn-in-safe moving StandBy clock after short idle
                dock_delay = min(15, timeout) if timeout > 0 else 15
                if not self.dock_clock_active and idle_sec >= dock_delay:
                    log.info("Docked & idle (%ss): entering Dock StandBy Clock", dock_delay)
                    if self.hw.asleep:
                        self.hw.wake_display(30)
                    else:
                        self.hw.set_brightness(30)
                    self.dock_clock_active = True
                    self._notify_ui()
                continue

            if self.dock_clock_active and not self.battery.charging:
                self.wake()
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
            # Just placed on charger dock — reset activity timer so StandBy clock engages cleanly
            self.last_activity = time.monotonic()
        elif not bat.charging and was_charging and self.dock_clock_active:
            # Lifted off dock — wake immediately into normal remote UI
            self.dock_clock_active = False
            self.hw.set_brightness(self.config.hardware.manual_brightness)
            changed = True
        if changed:
            self._notify_ui()

    def _on_ambient_light(self, suggested_pwm: int) -> None:
        if self.config.hardware.auto_brightness and not self.hw.asleep and not self.dock_clock_active:
            self.hw.set_brightness(suggested_pwm)

    # --- Physical 13-Button Mapping (Matches Emulator) ---
    def _primary_room(self):
        target = self.config.hue.primary_room_name.lower()
        for r in self.hue.rooms:
            if target in r.name.lower():
                return r
        return self.hue.rooms[0] if self.hue.rooms else None

    def _on_button_event(self, ev: ButtonEvent) -> None:
        self.touch_activity()
        log.info("Button event: %s (%s)", ev.name, "LONG" if ev.is_long else "SHORT")

        key_map = {
            "DPAD_UP": "DPAD_UP",
            "DPAD_DOWN": "DPAD_DOWN",
            "DPAD_LEFT": "DPAD_LEFT",
            "DPAD_RIGHT": "DPAD_RIGHT",
            "DPAD_MIDDLE": "DPAD_CENTER",
            "TOP_RIGHT": "HOME",
            "VOLUME_UP": "VOLUME_UP",
            "VOLUME_DOWN": "VOLUME_DOWN",
            "BOTTOM_LEFT": "MEDIA_PLAY_PAUSE",
        }
        if ev.name in key_map:
            self.submit(self.tv.send_key(key_map[ev.name]))
        elif ev.name == "TOP_LEFT":
            self.submit(self.tv.send_key("POWER" if ev.is_long else "BACK"))
        elif ev.name == "BOTTOM_RIGHT":
            if ev.is_long:
                action = self.config.hardware.hold_mute_action
                if action == "movie_mode":
                    self.run_macro("movie")
                elif action == "all_off":
                    self.run_macro("all_off")
                else:
                    room = self._primary_room()
                    if room:
                        self.submit(self.hue.toggle_room(room.grouped_light_id))
            else:
                self.submit(self.tv.send_key("MUTE"))
        elif ev.name in ("CHANNEL_UP", "CHANNEL_DOWN"):
            action = self.config.hardware.channel_rocker_action
            if action == "tv_channel":
                self.submit(self.tv.send_key("CHANNEL_UP" if ev.name == "CHANNEL_UP" else "CHANNEL_DOWN"))
            elif action == "tv_volume":
                self.submit(self.tv.send_key("VOLUME_UP" if ev.name == "CHANNEL_UP" else "VOLUME_DOWN"))
            else:
                room = self._primary_room()
                if room:
                    delta = 15 if ev.name == "CHANNEL_UP" else -15
                    new_bri = max(5, min(100, room.brightness + delta))
                    self.submit(self.hue.set_room_brightness(room.grouped_light_id, new_bri))

    # --- Actions callable from UI ---
    def run_macro(self, name: str) -> None:
        self.touch_activity()
        self.hw.haptic("bump")
        if name == "movie":
            if not self.tv.state.power_on:
                self.submit(self.tv.send_key("POWER"))
            room = self._primary_room()
            if room:
                self.submit(self.hue.set_room_brightness(room.grouped_light_id, 15))
                self.submit(self.hue.set_room_color(room.grouped_light_id, "#ff9d3b"))
        elif name == "bright":
            self.submit(self.hue.set_all_rooms(True, brightness=100, hex_color="#fff1d6"))
        elif name == "relax":
            self.submit(self.hue.set_all_rooms(True, brightness=45, hex_color="#ffbd59"))
        elif name == "all_off":
            self.submit(self.hue.set_all_rooms(False))

    def set_auto_brightness(self, enabled: bool) -> None:
        self.update_setting("hardware", "auto_brightness", bool(enabled))

    def set_haptics(self, enabled: bool) -> None:
        self.update_setting("hardware", "haptics_enabled", bool(enabled))

    def update_setting(self, section: str, key: str, value: Any) -> None:
        self.touch_activity()
        section_obj = getattr(self.config, section, None)
        if section_obj is None or not hasattr(section_obj, key):
            log.warning("Unknown setting %s.%s", section, key)
            return

        setattr(section_obj, key, value)

        # Apply live hardware & service side effects
        if section == "hardware":
            if key == "haptics_enabled":
                self.hw.haptics_enabled = bool(value)
            elif key == "manual_brightness":
                bri = max(10, min(100, int(value)))
                self.config.hardware.manual_brightness = bri
                if not self.config.hardware.auto_brightness:
                    self.hw.set_brightness(bri)
            elif key == "auto_brightness" and not value:
                self.hw.set_brightness(self.config.hardware.manual_brightness)
            elif key == "long_press_ms" and hasattr(self.hw, "btn_sm"):
                self.hw.btn_sm.long_press_sec = max(0.2, int(value) / 1000.0)
        elif section == "ui":
            if key == "weather_city" and str(value) in WEATHER_CITIES:
                lat, lon = WEATHER_CITIES[str(value)]
                self.config.ui.weather_lat = lat
                self.config.ui.weather_lon = lon
                self.weather.city = str(value)
                self.weather.latitude = lat
                self.weather.longitude = lon
                self.weather.data["city"] = str(value)
                self.submit(self.weather.refresh())
            elif key == "notes_web_editor":
                if value:
                    self.submit(self.web_portal.start(port=8080))
                else:
                    self.submit(self.web_portal.stop())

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
        self.hw.haptic("buzz")
        if self.hw.is_mock:
            self.status_message = f"Mock mode: would run `{action}` on Pi Zero W"
            self._notify_ui()
            return

        async def _run_cmd(cmd: list[str], label: str) -> None:
            self.status_message = label
            self._notify_ui()
            try:
                await asyncio.create_subprocess_exec(*cmd)
            except Exception as exc:
                self.status_message = f"{action} failed: {exc}"
                self._notify_ui()

        if action == "restart_app":
            self.submit(_run_cmd(["systemctl", "restart", "yio-revival.service"], "Restarting YIO Revival..."))
        elif action == "reboot_pi":
            self.submit(_run_cmd(["reboot"], "Rebooting Raspberry Pi Zero W..."))

    # --- Local App Hardware & Hue Helpers ---
    async def _blink_hue_async(self) -> None:
        room = self._primary_room()
        if not room:
            return
        orig_on, orig_bri = room.on, room.brightness
        for _ in range(2):
            await self.hue.set_room_brightness(room.grouped_light_id, 100)
            await asyncio.sleep(0.35)
            await self.hue.set_room_brightness(room.grouped_light_id, 15)
            await asyncio.sleep(0.35)
        if orig_on:
            await self.hue.set_room_brightness(room.grouped_light_id, orig_bri)
        else:
            await self.hue.toggle_room(room.grouped_light_id)

    def blink_hue(self) -> None:
        self.hw.haptic("buzz")
        self.submit(self._blink_hue_async())

    def stop_ambience(self) -> None:
        if self._ambience_task and not self._ambience_task.done():
            self._ambience_task.cancel()
        self._ambience_task = None
        self.active_ambience = ""
        self.ambience_remaining_sec = 0
        self._notify_ui()

    def start_ambience(self, mode: str, minutes: int = 30) -> None:
        self.stop_ambience()
        self.active_ambience = mode
        self.hw.haptic("bump")
        self.submit(self._launch_ambience_task(mode, minutes))
        self._notify_ui()

    async def _launch_ambience_task(self, mode: str, minutes: int) -> None:
        self._ambience_task = asyncio.create_task(self._run_ambience_loop(mode, minutes))

    async def _run_ambience_loop(self, mode: str, minutes: int) -> None:
        import random

        room = self._primary_room()
        if not room:
            self.active_ambience = ""
            self._notify_ui()
            return
        try:
            if mode == "fireplace":
                palette = ["#ff6a1a", "#ff8c2b", "#ff5500", "#ffad42"]
                while True:
                    await self.hue.set_room_color(room.grouped_light_id, random.choice(palette))
                    await self.hue.set_room_brightness(room.grouped_light_id, random.randint(22, 58))
                    await asyncio.sleep(1.2)
            elif mode == "aurora":
                palette = ["#38d9c0", "#5ce69a", "#64a8ff", "#b57cff"]
                idx = 0
                while True:
                    await self.hue.set_room_color(room.grouped_light_id, palette[idx % len(palette)])
                    await self.hue.set_room_brightness(room.grouped_light_id, 55)
                    idx += 1
                    await asyncio.sleep(2.5)
            elif mode == "bedtime":
                total_sec = max(60, minutes * 60)
                start_bri = max(20, room.brightness)
                self.ambience_remaining_sec = total_sec
                step = 10
                while self.ambience_remaining_sec > 0:
                    frac = self.ambience_remaining_sec / total_sec
                    target_bri = max(1, int(round(start_bri * frac)))
                    await self.hue.set_room_color(room.grouped_light_id, "#ff9d3b")
                    await self.hue.set_room_brightness(room.grouped_light_id, target_bri)
                    self._notify_ui()
                    await asyncio.sleep(min(step, self.ambience_remaining_sec))
                    self.ambience_remaining_sec = max(0, self.ambience_remaining_sec - step)
                await self.hue.set_all_rooms(False)
                if self.tv.state.power_on:
                    await self.tv.send_key("POWER")
                self.active_ambience = ""
                self._notify_ui()
        except asyncio.CancelledError:
            return

    def set_pomodoro_hue(self, phase: str) -> None:
        room = self._primary_room()
        if not room:
            return
        if phase == "focus":
            self.submit(self.hue.set_room_color(room.grouped_light_id, "#eef4ff"))
            self.submit(self.hue.set_room_brightness(room.grouped_light_id, 85))
        elif phase == "break":
            self.submit(self.hue.set_room_color(room.grouped_light_id, "#ffbd59"))
            self.submit(self.hue.set_room_brightness(room.grouped_light_id, 45))

    def refresh_sys_info(self) -> None:
        self.sys_info = read_system_telemetry()
        self._notify_ui()

    def scan_wifi(self) -> None:
        async def _task() -> None:
            self.status_message = "Scanning Wi-Fi networks..."
            self._notify_ui()
            nets = await self.wifi.scan()
            self.status_message = f"Found {len(nets)} Wi-Fi network(s)"
            self._notify_ui()

        self.submit(_task())

    def connect_wifi(self, ssid: str, password: str = "") -> None:
        async def _task() -> None:
            self.status_message = f"Connecting to {ssid}..."
            self._notify_ui()
            ok, msg = await self.wifi.connect(ssid, password)
            if ok:
                self.sys_info = read_system_telemetry()
            self.status_message = msg
            self._notify_ui()

        self.submit(_task())

    # --- Daily Cloud Wallpaper, HEOS / YouTube Music, and App Ordering/Hiding ---
    def refresh_wallpaper(self, day_offset: int = 0) -> None:
        async def _task() -> None:
            await self.wallpaper.refresh(day_offset)
            self._notify_ui()

        self.submit(_task())

    def discover_heos(self) -> None:
        async def _task() -> None:
            ip = await self.heos.discover_heos()
            if ip:
                self.config.heos.host = ip
                await self.heos.refresh_players()
                self.config.heos.player_id = self.heos.state.active_pid
                self.config.heos.player_name = self.heos.state.active_player_name
                self.config.save(self.config_path)
                self.status_message = f"Connected HEOS speaker: {self.heos.state.active_player_name} ({ip})"
            else:
                self.status_message = "No HEOS speaker auto-found; enter HEOS IP manually"
            self._notify_ui()

        self.submit(_task())

    def connect_heos(self, host: str) -> None:
        async def _task() -> None:
            clean = host.strip()
            self.heos.state.host = clean
            self.config.heos.host = clean
            players = await self.heos.refresh_players()
            if players:
                self.config.heos.player_id = self.heos.state.active_pid
                self.config.heos.player_name = self.heos.state.active_player_name
                self.config.save(self.config_path)
                self.status_message = f"HEOS connected: {self.heos.state.active_player_name}"
            else:
                self.status_message = f"Could not reach HEOS at {clean}:1255"
            self._notify_ui()

        self.submit(_task())

    def select_heos_player(self, pid: int) -> None:
        async def _task() -> None:
            await self.heos.select_player(pid)
            self.config.heos.player_id = self.heos.state.active_pid
            self.config.heos.player_name = self.heos.state.active_player_name
            self.config.save(self.config_path)
            self._notify_ui()

        self.submit(_task())

    def search_ytmusic(self, query: str) -> None:
        async def _task() -> None:
            self.status_message = f"Searching YouTube Music: {query}..."
            self._notify_ui()
            await self.heos.search_ytmusic(query)
            self.status_message = ""
            self._notify_ui()

        self.submit(_task())

    def cast_ytmusic(self, track_id: str) -> None:
        track = next((t for t in self.heos.state.search_results if t.get("id") == track_id), None)
        if not track:
            return

        async def _task() -> None:
            self.status_message = f"Casting '{track.get('title', '')}' to HEOS..."
            self._notify_ui()
            _, msg = await self.heos.cast_track(track)
            self.status_message = msg
            self._notify_ui()

        self.submit(_task())

    def login_ytmusic(self, account: str, credential: str = "") -> None:
        async def _task() -> None:
            _, msg = await self.heos.login_ytmusic(account, credential)
            self.status_message = msg
            self._notify_ui()

        self.submit(_task())

    def logout_ytmusic(self) -> None:
        async def _task() -> None:
            await self.heos.logout_ytmusic()
            self.status_message = "Signed out of YouTube Music"
            self._notify_ui()

        self.submit(_task())

    def load_ytmusic_playlist(self, playlist_id: str) -> None:
        async def _task() -> None:
            await self.heos.load_playlist(playlist_id)
            self._notify_ui()

        self.submit(_task())

    def media_action(self, action: str) -> None:
        """Control whichever media source is currently active (HEOS Music or Android TV)."""
        self.touch_activity()
        heos_active = self.heos.state.play_state in ("play", "pause") and bool(self.heos.state.title)
        if heos_active:
            if action == "play_pause":
                nxt = "pause" if self.heos.state.play_state == "play" else "play"
                self.submit(self.heos.set_play_state(nxt))
            elif action == "stop":
                self.submit(self.heos.set_play_state("stop"))
            elif action == "next":
                self.submit(self.heos.next_track())
            elif action == "prev":
                self.submit(self.heos.prev_track())
            elif action == "vol_up":
                self.submit(self.heos.set_volume(self.heos.state.volume + 5))
            elif action == "vol_down":
                self.submit(self.heos.set_volume(self.heos.state.volume - 5))
            return

        # Fallback to Android TV playback control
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

    def _ordered_local_apps(self):
        by_id = {a.id: a for a in self.local_apps}
        order = [aid for aid in self.config.ui.app_order if aid in by_id]
        for a in self.local_apps:
            if a.id not in order:
                order.append(a.id)
        return [by_id[aid] for aid in order]

    def move_app(self, app_id: str, delta: int) -> None:
        self.touch_activity()
        ids = [a.id for a in self._ordered_local_apps()]
        if app_id not in ids:
            return
        idx = ids.index(app_id)
        new_idx = max(0, min(len(ids) - 1, idx + int(delta)))
        if new_idx != idx:
            ids.insert(new_idx, ids.pop(idx))
            self.config.ui.app_order = ids
            self.config.save(self.config_path)
            self._notify_ui()

    def toggle_app_hidden(self, app_id: str) -> None:
        self.touch_activity()
        hidden = list(self.config.ui.hidden_apps)
        if app_id in hidden:
            hidden.remove(app_id)
        else:
            hidden.append(app_id)
        self.config.ui.hidden_apps = hidden
        self.config.save(self.config_path)
        self._notify_ui()

    def reset_app_layout(self) -> None:
        self.touch_activity()
        self.config.ui.app_order = []
        self.config.ui.hidden_apps = []
        self.config.save(self.config_path)
        self.status_message = "Apps order & visibility reset"
        self._notify_ui()

    def _active_media_snapshot(self) -> dict[str, Any]:
        # HEOS YouTube Music takes priority when playing/paused
        if self.heos.state.play_state in ("play", "pause") and self.heos.state.title:
            return {
                "active": True,
                "kind": "heos",
                "title": self.heos.state.title,
                "subtitle": f"{self.heos.state.artist} • {self.heos.state.active_player_name}",
                "source": "YouTube Music → HEOS",
                "playing": self.heos.state.play_state == "play",
                "volume": self.heos.state.volume,
                "accentHex": "#ef4444",
            }
        # Android TV media app active
        if self.tv.state.power_on and self.tv.state.current_app not in ("", "Home", "Standby", "Settings"):
            return {
                "active": True,
                "kind": "tv",
                "title": self.tv.state.current_app,
                "subtitle": f"Playing on {self.tv.state.name}",
                "source": "Android TV",
                "playing": True,
                "volume": self.tv.state.volume,
                "accentHex": "#38bdf8",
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
        }

    def snapshot(self) -> dict[str, Any]:
        """Plain JSON-serializable state snapshot consumed directly by QML."""
        hidden_set = set(self.config.ui.hidden_apps)
        ordered_apps = [
            {
                "id": a.id,
                "name": a.name,
                "subtitle": a.subtitle,
                "icon": a.icon,
                "accentHex": a.accent_hex,
                "status": a.status,
                "entryQml": a.entry_qml,
                "path": a.path,
                "hidden": a.id in hidden_set,
            }
            for a in self._ordered_local_apps()
        ]
        return {
            "hueConnected": self.hue.connected,
            "hueBridgeIp": self.hue.bridge_ip or self.config.hue.bridge_ip,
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
            "tvCurrentApp": self.tv.state.current_app,
            "tvApps": ANDROID_TV_APPS,
            "heos": self.heos.as_dict(),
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
                "keepAwakeOnDock": self.config.hardware.keep_awake_on_dock,
                "lowBatteryPct": self.config.hardware.low_battery_pct,
                "channelRockerAction": self.config.hardware.channel_rocker_action,
                "holdMuteAction": self.config.hardware.hold_mute_action,
                "accentHex": self.config.ui.accent_hex,
                "defaultTab": self.config.ui.default_tab,
                "clock24h": self.config.ui.clock_24h,
                "tempUnit": self.config.ui.temp_unit,
                "weatherCity": self.config.ui.weather_city,
                "dailyWallpaper": self.config.ui.daily_wallpaper,
                "notesWebEditor": self.config.ui.notes_web_editor,
            },
            "weatherCities": list(WEATHER_CITIES.keys()),
            "isMockHw": self.hw.is_mock,
            "statusMessage": self.status_message,
            "notes": self.notes.as_list(),
            "weather": self.weather.data,
            "wifi": self.wifi.as_dict(),
            "sysInfo": self.sys_info,
            "activeAmbience": self.active_ambience,
            "ambienceRemainingSec": self.ambience_remaining_sec,
            "localApps": ordered_apps,
            "visibleLocalApps": [a for a in ordered_apps if not a["hidden"]],
        }


def build_qt_bridge(core: RemoteCore):
    """Wrap RemoteCore in a PyQt5 QObject with Signals/Slots for QML."""
    from PyQt5.QtCore import QObject, pyqtProperty, pyqtSignal, pyqtSlot

    class QtBridge(QObject):
        stateChanged = pyqtSignal()
        pairingMessage = pyqtSignal(str)

        def __init__(self, backend: RemoteCore) -> None:
            super().__init__()
            self._core = backend
            self._cached_state = self._core.snapshot()
            self._core.set_ui_callback(self._on_backend_changed)

        def _on_backend_changed(self) -> None:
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
            self._core.hw.haptic("bump")
            self._core.submit(self._core.hue.activate_scene(scene_id))

        @pyqtSlot(str)
        def runMacro(self, macro_name: str) -> None:
            self._core.run_macro(macro_name)

        @pyqtSlot()
        def blinkHue(self) -> None:
            self._core.blink_hue()

        @pyqtSlot(str, int)
        def startAmbience(self, mode: str, minutes: int) -> None:
            self._core.start_ambience(mode, minutes)

        @pyqtSlot()
        def stopAmbience(self) -> None:
            self._core.stop_ambience()

        @pyqtSlot(str)
        def setPomodoroHue(self, phase: str) -> None:
            self._core.set_pomodoro_hue(phase)

        @pyqtSlot(str)
        def addNote(self, text: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.notes.add(text)

        @pyqtSlot(str)
        def toggleNote(self, item_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.notes.toggle(item_id)

        @pyqtSlot(str)
        def deleteNote(self, item_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.notes.delete(item_id)

        @pyqtSlot()
        def clearDoneNotes(self) -> None:
            self._core.touch_activity()
            self._core.notes.clear_done()

        @pyqtSlot()
        def refreshWeather(self) -> None:
            async def _task():
                await self._core.weather.refresh()
                self.stateChanged.emit()

            self._core.submit(_task())

        @pyqtSlot()
        def refreshSysInfo(self) -> None:
            self._core.refresh_sys_info()

        @pyqtSlot(str)
        def sendTvKey(self, key_code: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.tv.send_key(key_code))

        @pyqtSlot(str, str)
        def launchTvApp(self, app_name: str, app_url: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.submit(self._core.tv.launch_app(app_name, app_url))

        @pyqtSlot()
        def discoverHue(self) -> None:
            async def _task():
                ip = await self._core.hue.discover_bridge()
                if ip:
                    self._core.config.hue.bridge_ip = ip
                    self._core.hue.bridge_ip = ip
                    self._core.status_message = f"Found Hue Bridge at {ip} — press link button then tap Pair"
                else:
                    self._core.status_message = "Hue Bridge not auto-found; enter IP manually"
                self.stateChanged.emit()
                self.pairingMessage.emit(self._core.status_message)

            self._core.submit(_task())

        @pyqtSlot(str)
        def pairHue(self, bridge_ip: str) -> None:
            async def _task():
                ok, detail = await self._core.hue.pair_link_button(bridge_ip)
                if ok:
                    self._core.config.hue.bridge_ip = bridge_ip.strip()
                    self._core.config.hue.app_key = detail
                    self._core.config.save(self._core.config_path)
                    self._core.status_message = f"Paired with Hue Bridge ({bridge_ip.strip()})"
                else:
                    self._core.status_message = f"Hue pairing: {detail}"
                self.stateChanged.emit()
                self.pairingMessage.emit(self._core.status_message)

            self._core.submit(_task())

        @pyqtSlot()
        def discoverTv(self) -> None:
            async def _task():
                ip, name = await self._core.tv.discover_tv()
                if ip:
                    self._core.config.tv.host = ip
                    self._core.config.tv.name = name or "Android TV"
                    self._core.tv.state.host = ip
                    self._core.tv.state.name = self._core.config.tv.name
                    self._core.status_message = f"Found {self._core.config.tv.name} at {ip}"
                else:
                    self._core.status_message = "No Android TV found via mDNS; enter IP manually"
                self.stateChanged.emit()
                self.pairingMessage.emit(self._core.status_message)

            self._core.submit(_task())

        @pyqtSlot(str)
        def startTvPairing(self, host: str) -> None:
            async def _task():
                ok, msg = await self._core.tv.start_pairing(host)
                if ok:
                    self._core.config.tv.host = host.strip()
                    self._core.config.save(self._core.config_path)
                self._core.status_message = msg
                self.stateChanged.emit()
                self.pairingMessage.emit(msg)

            self._core.submit(_task())

        @pyqtSlot(str)
        def finishTvPairing(self, pin: str) -> None:
            async def _task():
                ok, msg = await self._core.tv.finish_pairing(pin)
                if ok:
                    self._core.config.save(self._core.config_path)
                self._core.status_message = msg
                self.stateChanged.emit()
                self.pairingMessage.emit(msg)

            self._core.submit(_task())

        @pyqtSlot(bool)
        def setAutoBrightness(self, enabled: bool) -> None:
            self._core.set_auto_brightness(enabled)

        @pyqtSlot(bool)
        def setHaptics(self, enabled: bool) -> None:
            self._core.set_haptics(enabled)

        @pyqtSlot()
        def scanWifi(self) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.scan_wifi()

        @pyqtSlot(str, str)
        def connectWifi(self, ssid: str, password: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("bump")
            self._core.connect_wifi(ssid, password)

        @pyqtSlot(str, str, "QVariant")
        def updateSetting(self, section: str, key: str, value) -> None:
            self._core.hw.haptic("click")
            self._core.update_setting(section, key, value)

        @pyqtSlot()
        def resetSettings(self) -> None:
            self._core.hw.haptic("bump")
            self._core.reset_settings()

        @pyqtSlot(str)
        def systemAction(self, action: str) -> None:
            self._core.system_action(action)

        @pyqtSlot(int)
        def refreshWallpaper(self, day_offset: int) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.refresh_wallpaper(day_offset)

        @pyqtSlot()
        def discoverHeos(self) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.discover_heos()

        @pyqtSlot(str)
        def connectHeos(self, host: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("bump")
            self._core.connect_heos(host)

        @pyqtSlot(int)
        def selectHeosPlayer(self, pid: int) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.select_heos_player(pid)

        @pyqtSlot(str)
        def searchYtMusic(self, query: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.search_ytmusic(query)

        @pyqtSlot(str)
        def castYtMusic(self, track_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("bump")
            self._core.cast_ytmusic(track_id)

        @pyqtSlot(str, str)
        def loginYtMusic(self, account: str, credential: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("bump")
            self._core.login_ytmusic(account, credential)

        @pyqtSlot()
        def logoutYtMusic(self) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.logout_ytmusic()

        @pyqtSlot(str)
        def loadYtPlaylist(self, playlist_id: str) -> None:
            self._core.touch_activity()
            self._core.hw.haptic("click")
            self._core.load_ytmusic_playlist(playlist_id)

        @pyqtSlot(int)
        def setHeosVolume(self, level: int) -> None:
            self._core.touch_activity()
            self._core.submit(self._core.heos.set_volume(level))

        @pyqtSlot(str)
        def mediaAction(self, action: str) -> None:
            self._core.hw.haptic("click")
            self._core.media_action(action)

        @pyqtSlot(str, int)
        def moveApp(self, app_id: str, delta: int) -> None:
            self._core.hw.haptic("click")
            self._core.move_app(app_id, delta)

        @pyqtSlot(str)
        def toggleAppHidden(self, app_id: str) -> None:
            self._core.hw.haptic("click")
            self._core.toggle_app_hidden(app_id)

        @pyqtSlot()
        def resetAppLayout(self) -> None:
            self._core.hw.haptic("bump")
            self._core.reset_app_layout()

        @pyqtSlot(str, bool)
        def simulateButton(self, name: str, is_long: bool) -> None:
            self._core._on_button_event(ButtonEvent(name=name, is_long=is_long))

    return QtBridge(core)

