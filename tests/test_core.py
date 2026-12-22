"""Automated unit tests for YIO Remote v1 Revival (Hue Lights & Rooms, Android TV, Hardware, Weather, Portal)."""

from __future__ import annotations

import asyncio
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from yio_revival.backends.hue_client import HueClipV2Client
from yio_revival.backends.local_services import (
    WeatherService,
    WifiService,
    read_system_telemetry,
)
from yio_revival.config import AppConfig
from yio_revival.controller import RemoteCore
from yio_revival.hw.yio_hardware import ButtonEvent, ButtonStateMachine
from yio_revival.models import HueLight, HueRoom, cie_xy_to_hex, hex_to_cie_xy, mirek_to_hex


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
        self.assertEqual(sm.update({"TOP_LEFT"}, now=10.8), [])
        self.assertEqual(sm.update(set(), now=10.9), [])


class TestHueSseParsing(unittest.TestCase):
    def test_apply_sse_events_rooms_and_individual_lights(self):
        client = HueClipV2Client("192.168.1.42", "dummy-key")
        client.rooms = [
            HueRoom(id="r1", grouped_light_id="gl1", name="Living Room", on=False, brightness=50, light_ids=["l1"])
        ]
        client.lights = [
            HueLight(id="l1", name="Sofa Lamp", room_name="Living Room", on=False, brightness=40)
        ]
        client._light_to_room = {"l1": "gl1"}

        changed = client.apply_sse_events(
            [
                {
                    "type": "update",
                    "data": [
                        {"id": "gl1", "type": "grouped_light", "on": {"on": True}, "dimming": {"brightness": 82.4}},
                        {"id": "l1", "type": "light", "on": {"on": True}, "dimming": {"brightness": 65.2}, "color_temperature": {"mirek": 500}},
                    ],
                }
            ]
        )
        self.assertTrue(changed)
        self.assertTrue(client.rooms[0].on)
        self.assertEqual(client.rooms[0].brightness, 82)
        self.assertEqual(client.rooms[0].color_hex, "#ff9e3d")
        self.assertTrue(client.lights[0].on)
        self.assertEqual(client.lights[0].brightness, 65)
        self.assertEqual(client.lights[0].color_hex, "#ff9e3d")


class TestLocalServices(unittest.TestCase):
    def test_weather_and_system_telemetry(self):
        weather = WeatherService(mock=True)
        data = asyncio.run(weather.refresh())
        self.assertIn("tempC", data)
        self.assertEqual(len(data["hourly"]), 6)

        # Buienradar 2-hour rain parser
        dry = WeatherService.parse_buienradar_text("000|14:00\n000|14:05\n000|14:10\n")
        self.assertFalse(dry["rainComing"])
        self.assertEqual(dry["rainAlertText"], "")
        wet = WeatherService.parse_buienradar_text("000|14:00\n000|14:05\n000|14:10\n000|14:15\n110|14:20\n")
        self.assertTrue(wet["rainComing"])
        self.assertIn("20 min", wet["rainAlertText"])

        # Pure-Python Guest Wi-Fi QR SVG encoder + EnergyZero + Oude IJsselstreek Afvalkalender
        import datetime
        from yio_revival.backends.household_services import (
            AfvalService,
            EnergyAndP1Service,
            build_wifi_qr_svg_uri,
            _format_bits,
        )
        self.assertEqual(_format_bits(0), 0x77C4)
        qr_uri = build_wifi_qr_svg_uri("SilvoldeGuest", "Welcome2026")
        self.assertTrue(qr_uri.startswith("data:image/svg+xml;utf8,"))
        self.assertGreater(len(qr_uri), 1000)

        af = AfvalService.parse_kliko_calendar(
            {"calendar": {"2026-12-23": {"papier": {"isException": False}}, "2026-12-28": {"gft+e": {"isException": False}}}},
            today=datetime.date(2026, 12, 22),
        )
        self.assertTrue(af["reminderActive"])
        self.assertEqual(af["reminderText"], "Tomorrow: Papier")

        ez = EnergyAndP1Service.parse_energyzero_prices(
            {
                "all_in_with_vat": [
                    {"start": "2026-12-22T12:00:00Z", "end": "2026-12-22T13:00:00Z", "price": {"value": "0.28"}},
                    {"start": "2026-12-22T13:00:00Z", "end": "2026-12-22T14:00:00Z", "price": {"value": "0.14"}},
                ]
            },
            now_utc=datetime.datetime(2026, 12, 22, 12, 30, tzinfo=datetime.timezone.utc),
        )
        self.assertTrue(ez["available"])
        self.assertEqual(ez["currentPriceEur"], 0.28)
        self.assertEqual(ez["cheapestPriceEur"], 0.14)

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
    def test_config_roundtrip_individual_lights_and_wave_wake(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_dir = Path(tmp)
            cfg, cfg_path = AppConfig.load(cfg_dir)
            cfg.hue.bridge_ip = "192.168.1.42"
            cfg.save(cfg_path)

            cfg2, _ = AppConfig.load(cfg_dir)
            self.assertEqual(cfg2.hue.bridge_ip, "192.168.1.42")

            core = RemoteCore(
                config=cfg2,
                config_path=cfg_path,
                mock_hw=True,
                mock_hue=True,
                mock_tv=True,
                enable_web_portal=False,
            )
            core.start()
            try:
                time.sleep(0.15)
                snap = core.snapshot()
                self.assertTrue(snap["hueConnected"])
                self.assertTrue(snap["tvConnected"])
                self.assertEqual(len(snap["rooms"]), 4)
                self.assertEqual(len(snap["lights"]), 5)
                self.assertEqual(snap["weatherCities"], ["Doetinchem", "Ede", "Silvolde"])
                self.assertFalse(snap["media"]["active"])
                self.assertTrue(bool(snap["wallpaper"]["title"]))

                # Individual Hue light control
                first_light = snap["lights"][0]
                was_on = first_light["on"]
                core.submit(core.hue.toggle_light(first_light["id"]))
                time.sleep(0.08)
                self.assertEqual(core.snapshot()["lights"][0]["on"], not was_on)

                core.submit(core.hue.set_light_brightness(first_light["id"], 42))
                time.sleep(0.08)
                self.assertEqual(core.snapshot()["lights"][0]["brightness"], 42)

                # Dock StandBy Clock + hand-wave proximity wake
                core._set_dock_clock(True)
                self.assertTrue(core.dock_clock_active)
                self.assertTrue(core.hw.proximity_monitor_active)
                core._on_proximity_wake()
                self.assertFalse(core.dock_clock_active)
                self.assertFalse(core.hw.proximity_monitor_active)

                # Settings update (weather city)
                core.update_setting("ui", "weather_city", "Ede")
                self.assertEqual(core.config.ui.weather_city, "Ede")

                # Button remapper + context-aware standby buttons + lightsOnCount
                self.assertGreater(core.snapshot()["lightsOnCount"], 0)
                core.set_button_mapping("TOP_LEFT", "long", "macro:all_off")
                self.assertEqual(core.config.hardware.button_map["TOP_LEFT"]["long"], "macro:all_off")
                core._on_button_event(ButtonEvent("TOP_LEFT", is_long=True))
                time.sleep(0.08)
                self.assertEqual(core.snapshot()["lightsOnCount"], 0)
                core.reset_button_map()
                self.assertEqual(core.config.hardware.button_map, {})

                # YouTube Music + Multi-Target Cast (HEOS -> Cast -> Bluetooth)
                first_vid = snap["music"]["tracks"][0]["id"]
                core.submit(core.music.play_track_by_id(first_vid))
                time.sleep(0.1)
                msnap = core.snapshot()
                self.assertEqual(msnap["music"]["playState"], "play")
                self.assertTrue(msnap["media"]["active"])
                self.assertEqual(msnap["media"]["kind"], "music")
                # Physical volume button controls active cast speaker while music is playing
                prev_vol = msnap["music"]["volume"]
                core._on_button_event(ButtonEvent("VOLUME_UP", is_long=False))
                time.sleep(0.08)
                self.assertEqual(core.snapshot()["music"]["volume"], prev_vol + 5)
                # Switch target to Android TV Cast and Bluetooth seamlessly
                core.submit(core.music.select_target("cast", "Living Room TV"))
                time.sleep(0.08)
                self.assertEqual(core.snapshot()["music"]["activeTarget"], "cast")
                core.submit(core.music.select_target("bluetooth", "AA:BB:CC:11:22:33"))
                time.sleep(0.08)
                self.assertEqual(core.snapshot()["music"]["activeTarget"], "bluetooth")
                core.submit(core.music.stop_playback())
                time.sleep(0.08)
                self.assertEqual(core.snapshot()["music"]["playState"], "stop")
            finally:
                core.stop()


class TestWebPortal(unittest.TestCase):
    def test_portal_html_and_routes(self):
        try:
            import aiohttp  # noqa: F401
        except ImportError:
            self.skipTest("aiohttp not installed in test environment")

        with tempfile.TemporaryDirectory() as tmp:
            cfg, cfg_path = AppConfig.load(Path(tmp))
            core = RemoteCore(
                config=cfg,
                config_path=cfg_path,
                mock_hw=True,
                mock_hue=True,
                mock_tv=True,
                enable_web_portal=False,
            )
            app = core.web_portal.build_app()
            paths = {r.resource.canonical for r in app.router.routes() if r.resource}
            self.assertIn("/", paths)
            self.assertIn("/api/state", paths)
            self.assertIn("/api/hue/light/toggle", paths)
            self.assertIn("/api/hue/light/brightness", paths)


if __name__ == "__main__":
    unittest.main()
