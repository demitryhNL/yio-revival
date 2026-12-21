"""Automated unit tests for YIO Remote v1 Revival Phase 2/3 backend, hardware SM, and local apps."""

from __future__ import annotations

import asyncio
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from yio_revival.apps_loader import discover_local_apps
from yio_revival.backends.hue_client import HueClipV2Client, MockHueClient
from yio_revival.backends.local_services import (
    DailyWallpaperService,
    NotesStore,
    WeatherService,
    WifiService,
    read_system_telemetry,
)
from yio_revival.backends.tv_client import MockTvClient
from yio_revival.config import AppConfig
from yio_revival.controller import RemoteCore
from yio_revival.hw.yio_hardware import ButtonEvent, ButtonStateMachine
from yio_revival.models import HueRoom, cie_xy_to_hex, hex_to_cie_xy, mirek_to_hex


EXPECTED_LOCAL_APPS = {
    "ytmusic",
    "calculator",
    "notes",
    "timer",
    "ambience",
    "clock",
    "scorekeeper",
    "dice",
    "weather",
    "pomodoro",
    "converter",
    "sysmon",
}


class TestModelsAndColors(unittest.TestCase):
    def test_cie_xy_roundtrip(self):
        x, y = hex_to_cie_xy("#ffbd59")
        self.assertTrue(0.35 < x < 0.55)
        self.assertTrue(0.35 < y < 0.50)
        out = cie_xy_to_hex(x, y)
        self.assertTrue(out.startswith("#") and len(out) == 7)

    def test_mirek_bounds(self):
        cool = mirek_to_hex(153)
        warm = mirek_to_hex(500)
        self.assertNotEqual(cool, warm)
        self.assertEqual(cool, "#eef4ff")
        self.assertEqual(warm, "#ff9e3d")


class TestButtonStateMachine(unittest.TestCase):
    def test_short_press(self):
        sm = ButtonStateMachine(long_press_sec=0.5)
        self.assertEqual(sm.update({"DPAD_UP"}, now=1.0), [])
        self.assertEqual(sm.update({"DPAD_UP"}, now=1.2), [])
        evs = sm.update(set(), now=1.25)
        self.assertEqual(evs, [ButtonEvent("DPAD_UP", is_long=False)])

    def test_long_press_fires_once_and_not_on_release(self):
        sm = ButtonStateMachine(long_press_sec=0.5)
        self.assertEqual(sm.update({"TOP_LEFT"}, now=10.0), [])
        evs = sm.update({"TOP_LEFT"}, now=10.55)
        self.assertEqual(evs, [ButtonEvent("TOP_LEFT", is_long=True)])
        # Still held -> no repeat
        self.assertEqual(sm.update({"TOP_LEFT"}, now=10.8), [])
        # Released after long -> no short event
        self.assertEqual(sm.update(set(), now=10.9), [])


class TestHueSseParsing(unittest.TestCase):
    def test_apply_sse_events(self):
        client = HueClipV2Client("192.168.1.42", "dummy-key")
        client.rooms = [
            HueRoom(id="r1", grouped_light_id="gl1", name="Living Room", on=False, brightness=50, light_ids=["l1"])
        ]
        client._light_to_room = {"l1": "gl1"}

        changed = client.apply_sse_events(
            [
                {
                    "type": "update",
                    "data": [
                        {"id": "gl1", "type": "grouped_light", "on": {"on": True}, "dimming": {"brightness": 82.4}},
                        {"id": "l1", "type": "light", "color_temperature": {"mirek": 500}},
                    ],
                }
            ]
        )
        self.assertTrue(changed)
        self.assertTrue(client.rooms[0].on)
        self.assertEqual(client.rooms[0].brightness, 82)
        self.assertEqual(client.rooms[0].color_hex, "#ff9e3d")


class TestLocalAppsLoader(unittest.TestCase):
    def test_discovers_all_11_installed_and_placeholder_apps(self):
        repo_apps = Path(__file__).resolve().parents[1] / "apps"
        with tempfile.TemporaryDirectory() as tmp:
            slot_dir = Path(tmp) / "custom_slot"
            slot_dir.mkdir()
            (slot_dir / "manifest.json").write_text(
                json.dumps(
                    {
                        "id": "custom_slot",
                        "name": "Future Slot",
                        "subtitle": "Reserved",
                        "icon": "✨",
                        "accent_hex": "#22c55e",
                        "entry": "Main.qml",
                        "status": "placeholder",
                    }
                ),
                encoding="utf-8",
            )

            apps = {a.id: a for a in discover_local_apps([repo_apps, Path(tmp)])}
            for app_id in EXPECTED_LOCAL_APPS:
                self.assertIn(app_id, apps, f"Missing local app: {app_id}")
                self.assertEqual(apps[app_id].status, "installed")
                self.assertTrue(Path(apps[app_id].entry_qml).is_file(), f"Missing Main.qml for {app_id}")

            self.assertIn("custom_slot", apps)
            self.assertEqual(apps["custom_slot"].status, "placeholder")


class TestLocalServices(unittest.TestCase):
    def test_notes_store_crud_and_persistence(self):
        with tempfile.TemporaryDirectory() as tmp:
            notes_path = Path(tmp) / "notes.json"
            store = NotesStore(notes_path)
            initial_len = len(store.items)

            added = store.add("Buy Hue dimmer")
            self.assertIsNotNone(added)
            assert added is not None
            self.assertEqual(len(store.items), initial_len + 1)

            store.toggle(added.id)
            self.assertTrue(store.items[0].done)

            reloaded = NotesStore(notes_path)
            self.assertEqual(reloaded.items[0].text, "Buy Hue dimmer")
            self.assertTrue(reloaded.items[0].done)

            reloaded.clear_done()
            self.assertTrue(all(not i.done for i in reloaded.items))

            if reloaded.items:
                first_id = reloaded.items[0].id
                reloaded.delete(first_id)
                self.assertTrue(all(i.id != first_id for i in reloaded.items))

    def test_weather_and_system_telemetry(self):
        weather = WeatherService(mock=True)
        data = asyncio.run(weather.refresh())
        self.assertIn("tempC", data)
        self.assertEqual(len(data["hourly"]), 6)

        sys_info = read_system_telemetry()
        for key in ("cpuPct", "memUsedMb", "memTotalMb", "swapUsedMb", "swapTotalMb", "socTempC", "ipAddr", "wifiDbm"):
            self.assertIn(key, sys_info)

    def test_wifi_nmcli_parser_and_mock_connect(self):
        raw = "\n".join(
            [
                "no:Ziggo-5A42:48:WPA2",
                "yes:My\\:HomeWiFi:88:WPA2",
                "no:My\\:HomeWiFi:55:WPA2",
                "no::90:WPA2",
                "no:CafeFree:62:",
            ]
        )
        parsed = WifiService._parse_nmcli_wifi_list(raw)
        self.assertEqual(len(parsed), 3)
        self.assertEqual(parsed[0]["ssid"], "My:HomeWiFi")
        self.assertTrue(parsed[0]["active"])
        self.assertEqual(parsed[1]["ssid"], "CafeFree")
        self.assertEqual(parsed[1]["security"], "Open")

        wifi = WifiService(mock=True)
        nets = asyncio.run(wifi.scan())
        self.assertGreaterEqual(len(nets), 4)
        ok, msg = asyncio.run(wifi.connect("HomeWiFi-Guest", "secret123"))
        self.assertTrue(ok)
        self.assertIn("HomeWiFi-Guest", msg)
        self.assertEqual(wifi.ssid, "HomeWiFi-Guest")


class TestRemoteCoreIntegration(unittest.TestCase):
    def test_config_roundtrip_and_core_actions(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_dir = Path(tmp)
            cfg, cfg_path = AppConfig.load(cfg_dir)
            cfg.hue.bridge_ip = "192.168.1.42"
            cfg.save(cfg_path)

            cfg2, _ = AppConfig.load(cfg_dir)
            self.assertEqual(cfg2.hue.bridge_ip, "192.168.1.42")

            repo_apps = Path(__file__).resolve().parents[1] / "apps"
            core = RemoteCore(
                config=cfg2,
                config_path=cfg_path,
                app_dirs=[repo_apps],
                mock_hw=True,
                mock_hue=True,
                mock_tv=True,
                enable_web_notes=False,
            )
            core.start()
            try:
                import time

                time.sleep(0.15)
                snap = core.snapshot()
                self.assertTrue(snap["hueConnected"])
                self.assertTrue(snap["tvConnected"])
                self.assertEqual(len(snap["rooms"]), 4)
                self.assertEqual(len(snap["localApps"]), 12)
                self.assertFalse(snap["media"]["active"])  # Hidden when idle
                self.assertTrue(bool(snap["wallpaper"]["title"]))

                # Daily cloud wallpaper cycling
                first_wp = snap["wallpaper"]["title"]
                core.refresh_wallpaper(1)
                time.sleep(0.1)
                self.assertNotEqual(core.snapshot()["wallpaper"]["title"], first_wp)

                # YouTube Music -> HEOS cast activates Home conditional mini media player
                core.cast_ytmusic("ytm_1")
                time.sleep(0.1)
                media_on = core.snapshot()["media"]
                self.assertTrue(media_on["active"])
                self.assertEqual(media_on["kind"], "heos")
                self.assertTrue(media_on["playing"])

                # Stop media hides mini media player again
                core.media_action("stop")
                time.sleep(0.1)
                self.assertFalse(core.snapshot()["media"]["active"])

                # YouTube Music login, playlists, and logout
                core.login_ytmusic("demitry@example.com", "SAPISID=testcookie")
                time.sleep(0.1)
                heos_snap = core.snapshot()["heos"]
                self.assertTrue(heos_snap["loggedIn"])
                self.assertEqual(heos_snap["account"], "demitry@example.com")
                self.assertGreaterEqual(len(heos_snap["playlists"]), 3)
                self.assertTrue((cfg_dir / "ytmusic_auth.json").is_file())

                core.load_ytmusic_playlist("LM")
                time.sleep(0.1)
                self.assertEqual(core.snapshot()["heos"]["activePlaylist"], "LM")

                core.logout_ytmusic()
                time.sleep(0.1)
                self.assertFalse(core.snapshot()["heos"]["loggedIn"])

                # Hide & reorder apps in Apps menu
                first_app_id = core.snapshot()["localApps"][0]["id"]
                second_app_id = core.snapshot()["localApps"][1]["id"]
                core.move_app(second_app_id, -1)
                self.assertEqual(core.snapshot()["localApps"][0]["id"], second_app_id)
                self.assertEqual(core.snapshot()["localApps"][1]["id"], first_app_id)

                core.toggle_app_hidden("dice")
                self.assertEqual(len(core.snapshot()["visibleLocalApps"]), 11)
                core.reset_app_layout()
                self.assertEqual(len(core.snapshot()["visibleLocalApps"]), 12)

                # Simulate physical button: long-press Mute toggles Living Room light
                living_before = snap["rooms"][0]["on"]
                core._on_button_event(ButtonEvent("BOTTOM_RIGHT", is_long=True))
                time.sleep(0.1)
                self.assertNotEqual(core.snapshot()["rooms"][0]["on"], living_before)

                # Simulate Movie Mode macro
                core.run_macro("movie")
                time.sleep(0.1)
                after = core.snapshot()
                self.assertTrue(after["tvPowerOn"])
                self.assertEqual(after["rooms"][0]["brightness"], 15)

                # Pomodoro Hue sync
                core.set_pomodoro_hue("focus")
                time.sleep(0.1)
                self.assertEqual(core.snapshot()["rooms"][0]["colorHex"], "#eef4ff")
                self.assertEqual(core.snapshot()["rooms"][0]["brightness"], 85)

                core.set_pomodoro_hue("break")
                time.sleep(0.1)
                self.assertEqual(core.snapshot()["rooms"][0]["colorHex"], "#ffbd59")
                self.assertEqual(core.snapshot()["rooms"][0]["brightness"], 45)

                # Ambience start / stop
                core.start_ambience("fireplace")
                time.sleep(0.1)
                self.assertEqual(core.snapshot()["activeAmbience"], "fireplace")
                core.stop_ambience()
                self.assertEqual(core.snapshot()["activeAmbience"], "")

                # Smart Timer Hue blink helper
                core.blink_hue()
                time.sleep(0.1)

                # Rich settings persistence & live behavior
                core.update_setting("ui", "accent_hex", "#a78bfa")
                core.update_setting("ui", "clock_24h", False)
                core.update_setting("ui", "weather_city", "Ede")
                core.update_setting("hardware", "hold_mute_action", "all_off")
                core.update_setting("hardware", "channel_rocker_action", "tv_volume")
                core.update_setting("hardware", "sleep_timeout_sec", 60)

                s = core.snapshot()["settings"]
                self.assertEqual(s["accentHex"], "#a78bfa")
                self.assertFalse(s["clock24h"])
                self.assertEqual(s["weatherCity"], "Ede")
                self.assertEqual(core.snapshot()["weatherCities"], ["Doetinchem", "Ede", "Silvolde"])
                self.assertEqual(s["sleepTimeoutSec"], 60)

                # Hold Mute -> All Off shortcut
                core._on_button_event(ButtonEvent("BOTTOM_RIGHT", is_long=True))
                time.sleep(0.1)
                self.assertTrue(all(not r["on"] for r in core.snapshot()["rooms"]))

                # Reload from disk to verify persistence
                reloaded, _ = AppConfig.load(cfg_dir)
                self.assertEqual(reloaded.ui.accent_hex, "#a78bfa")
                self.assertEqual(reloaded.ui.weather_city, "Ede")
                self.assertEqual(reloaded.hardware.hold_mute_action, "all_off")

                # Reset preferences preserves Hue bridge IP
                core.reset_settings()
                self.assertEqual(core.snapshot()["settings"]["accentHex"], "#38bdf8")
                self.assertEqual(core.config.hue.bridge_ip, "192.168.1.42")
            finally:
                core.stop()


class TestWebPortal(unittest.TestCase):
    def test_portal_html_and_routes(self):
        from yio_revival.backends.web_portal import PORTAL_HTML, WebPortalServer

        self.assertIn("YIO Remote v1", PORTAL_HTML)
        self.assertIn("/api/ytmusic/login", PORTAL_HTML)
        self.assertIn("/api/config/export", PORTAL_HTML)

        try:
            from aiohttp.test_utils import TestClient, TestServer
        except ImportError:
            self.skipTest("aiohttp not installed in test environment")

        async def _exercise():
            with tempfile.TemporaryDirectory() as tmp:
                cfg_dir = Path(tmp)
                cfg, cfg_path = AppConfig.load(cfg_dir)
                repo_apps = Path(__file__).resolve().parents[1] / "apps"
                core = RemoteCore(
                    config=cfg,
                    config_path=cfg_path,
                    app_dirs=[repo_apps],
                    mock_hw=True,
                    mock_hue=True,
                    mock_tv=True,
                    enable_web_notes=False,
                )
                await core.hue.start()
                await core.tv.start()
                await core.heos.start()

                app = WebPortalServer(core).build_app()
                async with TestClient(TestServer(app)) as client:
                    # SPA routes
                    for path in ("/", "/ytmusic", "/connections", "/settings", "/apps", "/notes", "/system"):
                        resp = await client.get(path)
                        self.assertEqual(resp.status, 200)

                    # Live state
                    st = await (await client.get("/api/state")).json()
                    self.assertEqual(len(st["localApps"]), 12)

                    # Update setting
                    r = await (await client.post("/api/settings", json={"section": "ui", "key": "weather_city", "value": "Silvolde"})).json()
                    self.assertTrue(r["ok"])
                    self.assertEqual(r["state"]["settings"]["weatherCity"], "Silvolde")

                    # YouTube Music login + cast via Web Console
                    r_login = await (await client.post("/api/ytmusic/login", json={"account": "demitry@nl", "credential": "SAPISID=abc"})).json()
                    self.assertTrue(r_login["ok"])
                    self.assertTrue(r_login["state"]["heos"]["loggedIn"])

                    r_cast = await (await client.post("/api/ytmusic/cast", json={"track_id": "ytm_1"})).json()
                    self.assertTrue(r_cast["ok"])
                    self.assertTrue(r_cast["state"]["media"]["active"])

                    # Apps hide/reorder via Web Console
                    r_hide = await (await client.post("/api/apps/toggle-hidden", json={"id": "dice"})).json()
                    self.assertEqual(len(r_hide["state"]["visibleLocalApps"]), 11)

                    # Notes via Web Console
                    notes = await (await client.post("/api/notes", json={"text": "Buy Hue strip"})).json()
                    self.assertEqual(notes[0]["text"], "Buy Hue strip")

                    # Export & Import config
                    exp = await client.get("/api/config/export")
                    self.assertEqual(exp.status, 200)
                    exported = await exp.json()
                    self.assertEqual(exported["ui"]["weather_city"], "Silvolde")

                    exported["ui"]["accent_hex"] = "#fb7185"
                    imp = await (await client.post("/api/config/import", json=exported)).json()
                    self.assertTrue(imp["ok"])
                    self.assertEqual(imp["state"]["settings"]["accentHex"], "#fb7185")

        asyncio.run(_exercise())


if __name__ == "__main__":
    unittest.main()
