"""Full-featured local Web Management Portal for YIO Remote v1 Revival (port 8080).

Serves a zero-dependency, offline-ready dark management web app at:
  - http://yio.local:8080/           (Dashboard & Live Controls)
  - http://yio.local:8080/ytmusic    (YouTube Music Cookie Login + HEOS Casting)
  - http://yio.local:8080/connections (Wi-Fi, Hue Bridge, Android TV, HEOS)
  - http://yio.local:8080/settings   (All Display, Button, Style, Power & Touch Settings)
  - http://yio.local:8080/apps       (Hide & Reorder Local Mini-Apps)
  - http://yio.local:8080/notes      (Quick Notes & Checklist Editor)
  - http://yio.local:8080/system     (Telemetry, Config Backup/Restore, Reboot)
"""

from __future__ import annotations

import json
import logging
import asyncio
from dataclasses import asdict
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from yio_revival.controller import RemoteCore

log = logging.getLogger(__name__)


class WebPortalServer:
    """Lightweight aiohttp local management server for the YIO Remote."""

    def __init__(self, core: "RemoteCore") -> None:
        self.core = core
        self._runner: Any = None
        self.port: int = 8080

    def build_app(self):
        from aiohttp import web

        core = self.core

        async def serve_spa(_request):
            return web.Response(text=PORTAL_HTML, content_type="text/html")

        async def get_state(_request):
            snap = core.snapshot()
            snap["touchDevice"] = core.config.hardware.touch_device
            snap["touchParams"] = core.config.hardware.touch_params
            snap["weatherLat"] = core.config.ui.weather_lat
            snap["weatherLon"] = core.config.ui.weather_lon
            return web.json_response(snap)

        # --- Settings & Config ---
        async def post_settings(request):
            body = await request.json()
            updates = body.get("updates")
            if isinstance(updates, list):
                for item in updates:
                    core.update_setting(str(item["section"]), str(item["key"]), item["value"])
            else:
                core.update_setting(str(body["section"]), str(body["key"]), body["value"])
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_button_map(request):
            body = await request.json()
            core.set_button_mapping(
                str(body.get("button", "")),
                str(body.get("press_type", "short")),
                str(body.get("action", "")),
            )
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_button_reset(_request):
            core.reset_button_map()
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_settings_reset(_request):
            core.reset_settings()
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def get_config_export(_request):
            data = asdict(core.config)
            return web.Response(
                text=json.dumps(data, indent=2),
                content_type="application/json",
                headers={"Content-Disposition": 'attachment; filename="yio-revival-config.json"'},
            )

        async def post_config_import(request):
            body = await request.json()
            if not isinstance(body, dict):
                return web.json_response({"ok": False, "error": "Expected JSON object"}, status=400)
            core.config._merge_dict(body)
            core.config.save(core.config_path)
            core.hw.haptics_enabled = core.config.hardware.haptics_enabled
            core.status_message = "Imported configuration backup"
            core._notify_ui()
            return web.json_response({"ok": True, "state": core.snapshot()})

        # --- Hue Bridge ---
        async def post_hue_discover(_request):
            ip = await core.hue.discover_bridge()
            if ip:
                core.config.hue.bridge_ip = ip
                core.hue.bridge_ip = ip
                core.config.save(core.config_path)
            return web.json_response({"ok": bool(ip), "ip": ip or "", "state": core.snapshot()})

        async def post_hue_pair(request):
            body = await request.json()
            ip = str(body.get("bridge_ip", "")).strip()
            ok, detail = await core.hue.pair_link_button(ip)
            if ok:
                core.config.hue.bridge_ip = ip
                core.config.hue.app_key = detail
                core.config.save(core.config_path)
            return web.json_response({"ok": ok, "message": detail, "state": core.snapshot()})

        async def post_hue_toggle(request):
            body = await request.json()
            await core.hue.toggle_room(str(body.get("grouped_light_id", "")))
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_hue_brightness(request):
            body = await request.json()
            await core.hue.set_room_brightness(str(body.get("grouped_light_id", "")), int(body.get("brightness", 50)))
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_hue_macro(request):
            body = await request.json()
            core.run_macro(str(body.get("name", "")))
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_hue_light_toggle(request):
            body = await request.json()
            await core.hue.toggle_light(str(body.get("light_id", "")))
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_hue_light_brightness(request):
            body = await request.json()
            await core.hue.set_light_brightness(str(body.get("light_id", "")), int(body.get("brightness", 80)))
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_hue_light_color(request):
            body = await request.json()
            await core.hue.set_light_color(str(body.get("light_id", "")), str(body.get("hex", "#ffbd59")))
            return web.json_response({"ok": True, "state": core.snapshot()})

        # --- Android TV ---
        async def post_tv_discover(_request):
            ip, name = await core.tv.discover_tv()
            if ip:
                core.config.tv.host = ip
                core.config.tv.name = name or "Android TV"
                core.tv.state.host = ip
                core.tv.state.name = core.config.tv.name
                core.config.save(core.config_path)
            return web.json_response({"ok": bool(ip), "ip": ip or "", "name": name or "", "state": core.snapshot()})

        async def post_tv_pair_start(request):
            body = await request.json()
            host = str(body.get("host", "")).strip()
            ok, msg = await core.tv.start_pairing(host)
            if ok:
                core.config.tv.host = host
                core.config.save(core.config_path)
            return web.json_response({"ok": ok, "message": msg, "state": core.snapshot()})

        async def post_tv_pair_finish(request):
            body = await request.json()
            ok, msg = await core.tv.finish_pairing(str(body.get("pin", "")).strip())
            if ok:
                core.config.save(core.config_path)
            return web.json_response({"ok": ok, "message": msg, "state": core.snapshot()})

        async def post_tv_key(request):
            body = await request.json()
            await core.tv.send_key(str(body.get("key", "")))
            return web.json_response({"ok": True, "state": core.snapshot()})

        # --- Wi-Fi ---
        async def post_wifi_scan(_request):
            nets = await core.wifi.scan()
            core._notify_ui()
            return web.json_response({"ok": True, "networks": nets, "state": core.snapshot()})

        async def post_wifi_connect(request):
            body = await request.json()
            ok, msg = await core.wifi.connect(str(body.get("ssid", "")), str(body.get("password", "")))
            core.status_message = msg
            core._notify_ui()
            return web.json_response({"ok": ok, "message": msg, "state": core.snapshot()})

        # --- YouTube Music & Multi-Target Cast (Android TV Cast / HEOS / Bluetooth) ---
        async def post_music_login(request):
            body = await request.json()
            ok, msg = await core.music.login(str(body.get("account", "")), str(body.get("credential", "")))
            return web.json_response({"ok": ok, "message": msg, "state": core.snapshot()})

        async def post_music_logout(_request):
            await core.music.logout()
            return web.json_response({"ok": True, "message": "Signed out", "state": core.snapshot()})

        async def post_music_search(request):
            body = await request.json()
            await core.music.search(str(body.get("query", "")), str(body.get("filter", "songs")))
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_music_play(request):
            body = await request.json()
            await core.music.play_track_by_id(str(body.get("track_id", "")))
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_music_target(request):
            body = await request.json()
            kind = str(body.get("target", "heos"))
            dev = str(body.get("device_id", ""))
            core.config.music.active_target = kind
            if kind == "cast" and dev:
                core.config.music.cast_name = dev
            elif kind == "bluetooth" and dev:
                core.config.music.bt_mac = dev
            core.config.save(core.config_path)
            await core.music.select_target(kind, dev)
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_music_discover_cast(_request):
            devs = await core.music.discover_cast()
            return web.json_response({"ok": True, "devices": devs, "message": f"Found {len(devs)} Cast device(s)", "state": core.snapshot()})

        async def post_music_discover_heos(_request):
            ip = await core.music.discover_heos()
            if ip:
                core.config.music.heos_host = ip
                core.config.save(core.config_path)
            return web.json_response({"ok": bool(ip), "ip": ip, "message": f"Found HEOS: {ip}" if ip else "No HEOS found", "state": core.snapshot()})

        async def post_music_connect_heos(request):
            body = await request.json()
            host = str(body.get("host", "")).strip()
            ok, msg = await core.music.connect_heos(host)
            if ok:
                core.config.music.heos_host = host
                core.config.music.heos_pid = core.music.heos_pid
                core.config.music.heos_name = core.music.heos_name
                core.config.save(core.config_path)
            return web.json_response({"ok": ok, "message": msg, "state": core.snapshot()})

        async def post_music_scan_bt(_request):
            devs = await core.music.scan_bluetooth()
            return web.json_response({"ok": True, "devices": devs, "message": f"Found {len(devs)} Bluetooth device(s)", "state": core.snapshot()})

        async def post_music_connect_bt(request):
            body = await request.json()
            mac = str(body.get("mac", "")).strip()
            ok, msg = await core.music.connect_bluetooth(mac)
            if ok:
                core.config.music.bt_mac = core.music.bt_mac
                core.config.music.bt_name = core.music.bt_name
                core.config.music.active_target = "bluetooth"
                core.config.save(core.config_path)
            return web.json_response({"ok": ok, "message": msg, "state": core.snapshot()})

        async def post_music_volume(request):
            body = await request.json()
            await core.music.set_volume(int(body.get("level", 40)))
            return web.json_response({"ok": True, "state": core.snapshot()})

        # --- Household (HomeWizard P1, EnergyZero, Oude IJsselstreek Afval, Guest Wi-Fi QR) ---
        async def post_p1_discover(_request):
            ip = await core.energy.discover_p1()
            if ip:
                core.config.household.p1_host = ip
                core.config.save(core.config_path)
            return web.json_response({
                "ok": bool(ip),
                "ip": ip,
                "message": f"Found HomeWizard P1 at {ip}" if ip else "No HomeWizard P1 found via mDNS",
                "state": core.snapshot(),
            })

        async def post_household_refresh(_request):
            await asyncio.gather(
                core.energy.refresh_prices(),
                core.energy.refresh_p1(),
                core.afval.refresh(),
                return_exceptions=True,
            )
            return web.json_response({"ok": True, "message": "Refreshed Energy & Afvalkalender", "state": core.snapshot()})

        # --- Notes ---
        async def get_notes(_request):
            return web.json_response({"notes": core.notes.as_list()})

        async def post_notes(request):
            body = await request.json()
            core.notes.add(str(body.get("text", "")))
            return web.json_response({"ok": True, "notes": core.notes.as_list(), "state": core.snapshot()})

        async def toggle_note(request):
            core.notes.toggle(request.match_info["id"])
            return web.json_response({"ok": True, "notes": core.notes.as_list(), "state": core.snapshot()})

        async def delete_note(request):
            core.notes.delete(request.match_info["id"])
            return web.json_response({"ok": True, "notes": core.notes.as_list(), "state": core.snapshot()})

        async def clear_done_notes(_request):
            core.notes.clear_done()
            return web.json_response({"ok": True, "notes": core.notes.as_list(), "state": core.snapshot()})

        # --- Wallpaper & System ---
        async def post_wallpaper_refresh(request):
            body = await request.json()
            await core.wallpaper.refresh(int(body.get("day_offset", 0)))
            core._notify_ui()
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_system_action(request):
            body = await request.json()
            act = str(body.get("action", ""))
            if act == "haptic_buzz":
                core.hw.haptic("buzz")
            elif act == "refresh_sys":
                core.refresh_sys_info()
            elif act in ("restart_app", "reboot_pi"):
                core.system_action(act)
            return web.json_response({"ok": True, "state": core.snapshot()})

        app = web.Application()
        for route in ("/", "/music", "/connections", "/settings", "/notes", "/system"):
            app.router.add_get(route, serve_spa)

        app.router.add_get("/api/state", get_state)
        app.router.add_post("/api/settings", post_settings)
        app.router.add_post("/api/settings/reset", post_settings_reset)
        app.router.add_post("/api/buttons/map", post_button_map)
        app.router.add_post("/api/buttons/reset", post_button_reset)
        app.router.add_get("/api/config/export", get_config_export)
        app.router.add_post("/api/config/import", post_config_import)


        app.router.add_post("/api/media", post_media)

        app.router.add_post("/api/hue/discover", post_hue_discover)
        app.router.add_post("/api/hue/pair", post_hue_pair)
        app.router.add_post("/api/hue/toggle", post_hue_toggle)
        app.router.add_post("/api/hue/brightness", post_hue_brightness)
        app.router.add_post("/api/hue/macro", post_hue_macro)
        app.router.add_post("/api/hue/light/toggle", post_hue_light_toggle)
        app.router.add_post("/api/hue/light/brightness", post_hue_light_brightness)
        app.router.add_post("/api/hue/light/color", post_hue_light_color)

        app.router.add_post("/api/tv/discover", post_tv_discover)
        app.router.add_post("/api/tv/pair/start", post_tv_pair_start)
        app.router.add_post("/api/tv/pair/finish", post_tv_pair_finish)
        app.router.add_post("/api/tv/key", post_tv_key)

        app.router.add_post("/api/wifi/scan", post_wifi_scan)
        app.router.add_post("/api/wifi/connect", post_wifi_connect)
        app.router.add_post("/api/music/login", post_music_login)
        app.router.add_post("/api/music/logout", post_music_logout)
        app.router.add_post("/api/music/search", post_music_search)
        app.router.add_post("/api/music/play", post_music_play)
        app.router.add_post("/api/music/target", post_music_target)
        app.router.add_post("/api/music/cast/discover", post_music_discover_cast)
        app.router.add_post("/api/music/heos/discover", post_music_discover_heos)
        app.router.add_post("/api/music/heos/connect", post_music_connect_heos)
        app.router.add_post("/api/music/bt/scan", post_music_scan_bt)
        app.router.add_post("/api/music/bt/connect", post_music_connect_bt)
        app.router.add_post("/api/music/volume", post_music_volume)
        app.router.add_post("/api/household/p1/discover", post_p1_discover)
        app.router.add_post("/api/household/refresh", post_household_refresh)
        app.router.add_get("/api/notes", get_notes)
        app.router.add_post("/api/notes", post_notes)
        app.router.add_post("/api/notes/{id}/toggle", toggle_note)
        app.router.add_delete("/api/notes/{id}", delete_note)
        app.router.add_post("/api/notes/clear-done", clear_done_notes)

        app.router.add_post("/api/apps/toggle-hidden", post_apps_toggle_hidden)

        app.router.add_post("/api/notes", post_note)

        app.router.add_post("/api/wallpaper/refresh", post_wallpaper_refresh)
        app.router.add_post("/api/system/action", post_system_action)
        return app

    async def start(self, port: int = 8080) -> None:
        try:
            from aiohttp import web
        except ImportError:
            log.info("aiohttp not installed; skipping Web Management Portal")
            return
        self.port = port
        try:
            self._runner = web.AppRunner(self.build_app())
            await self._runner.setup()
            site = web.TCPSite(self._runner, "0.0.0.0", port)
            await site.start()
            log.info("YIO Web Management Portal live at http://0.0.0.0:%d/", port)
        except OSError as exc:
            log.warning("Could not bind Web Portal on port %d: %s", port, exc)
            self._runner = None

    async def stop(self) -> None:
        if self._runner:
            await self._runner.cleanup()
            self._runner = None


PORTAL_HTML = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width,initial-scale=1" />
<title>YIO Remote v1 — Web Management Portal</title>
<style>
  :root {
    --bg: #0e1117;
    --card: #161b24;
    --card2: #1d2330;
    --border: #283142;
    --fg: #eef2f7;
    --muted: #8b95a7;
    --accent: #38bdf8;
    --ok: #34d399;
    --warn: #f59e0b;
    --danger: #fb7185;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
    background: var(--bg); color: var(--fg); line-height: 1.45;
  }
  header {
    position: sticky; top: 0; z-index: 20;
    background: rgba(14,17,23,.92); backdrop-filter: blur(10px);
    border-bottom: 1px solid var(--border); padding: 12px 16px;
  }
  .wrap { max-width: 980px; margin: 0 auto; }
  .head-row { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 10px; }
  .brand { font-size: 17px; font-weight: 700; display: flex; align-items: center; gap: 8px; }
  .pills { display: flex; flex-wrap: wrap; gap: 6px; font-size: 12px; }
  .pill { background: var(--card); border: 1px solid var(--border); padding: 4px 10px; border-radius: 999px; color: var(--muted); }
  .pill b { color: var(--fg); }
  nav { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 10px; }
  nav button {
    background: var(--card); color: var(--muted); border: 1px solid var(--border);
    padding: 7px 12px; border-radius: 12px; font-size: 13px; font-weight: 600; cursor: pointer;
  }
  nav button { display: inline-flex; align-items: center; gap: 7px; }
  nav button.active { background: var(--accent); color: #091018; border-color: var(--accent); }
  .mi { display: inline-block; vertical-align: -3px; flex-shrink: 0; }
  .btn, .chip, .brand, h2 span, .row b, .list-item b { display: inline-flex; align-items: center; gap: 6px; }
  main { padding: 16px; }
  .grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 14px; }
  .card { background: var(--card); border: 1px solid var(--border); border-radius: 18px; padding: 16px; }
  .card h2 { margin: 0 0 10px; font-size: 15px; display: flex; align-items: center; justify-content: space-between; gap: 8px; }
  .sub { font-size: 12px; color: var(--muted); margin-bottom: 10px; }
  .row { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 8px 0; border-bottom: 1px solid rgba(255,255,255,.05); }
  .row:last-child { border-bottom: 0; }
  label { font-size: 13px; color: var(--fg); }
  input[type=text], input[type=password], input[type=number], textarea, select {
    width: 100%; background: #0e1117; color: var(--fg); border: 1px solid var(--border);
    border-radius: 12px; padding: 9px 11px; font-size: 13px; font-family: inherit;
  }
  textarea { min-height: 86px; resize: vertical; font-family: ui-monospace, monospace; font-size: 12px; }
  input[type=range] { width: 100%; accent-color: var(--accent); }
  .btn {
    background: var(--card2); color: var(--fg); border: 1px solid var(--border);
    padding: 8px 13px; border-radius: 11px; font-size: 13px; font-weight: 600; cursor: pointer;
  }
  .btn:hover { filter: brightness(1.12); }
  .btn.primary { background: var(--accent); color: #091018; border-color: var(--accent); }
  .btn.danger { background: rgba(251,113,133,.16); color: #fda4af; border-color: rgba(251,113,133,.4); }
  .btn.ok { background: rgba(52,211,153,.18); color: #6ee7b7; border-color: rgba(52,211,153,.4); }
  .btn.sm { padding: 5px 9px; font-size: 12px; border-radius: 9px; }
  .btn-group { display: flex; flex-wrap: wrap; gap: 6px; }
  .chip {
    background: #10141c; color: var(--muted); border: 1px solid var(--border);
    padding: 6px 10px; border-radius: 10px; font-size: 12px; font-weight: 600; cursor: pointer;
  }
  .chip.active { background: var(--accent); color: #091018; border-color: var(--accent); }
  .switch {
    min-width: 52px; text-align: center; padding: 5px 10px; border-radius: 999px;
    font-size: 12px; font-weight: 700; cursor: pointer; border: 1px solid var(--border);
    background: #10141c; color: var(--muted);
  }
  .switch.on { background: rgba(52,211,153,.2); color: #34d399; border-color: rgba(52,211,153,.5); }
  .swatch { width: 32px; height: 32px; border-radius: 10px; border: 2px solid transparent; cursor: pointer; }
  .swatch.active { border-color: #fff; transform: scale(1.08); }
  .list-item {
    display: flex; align-items: center; justify-content: space-between; gap: 10px;
    padding: 9px 11px; background: #10141c; border: 1px solid var(--border); border-radius: 12px; margin-bottom: 7px;
  }
  .mono { font-family: ui-monospace, SFMono-Regular, monospace; font-size: 12px; }
  #toast {
    position: fixed; right: 16px; bottom: 16px; z-index: 50; max-width: 360px;
    background: #1a2638; border: 1px solid var(--accent); color: #e0f2fe;
    padding: 10px 14px; border-radius: 14px; font-size: 13px; display: none;
    box-shadow: 0 12px 30px rgba(0,0,0,.45);
  }
  .stat-grid { display: grid; grid-template-columns: repeat(2, 1fr); gap: 8px; }
  .stat { background: #10141c; border: 1px solid var(--border); border-radius: 12px; padding: 9px 11px; }
  .stat .k { font-size: 11px; color: var(--muted); text-transform: uppercase; }
  .stat .v { font-size: 16px; font-weight: 700; margin-top: 2px; }
  .hidden { display: none !important; }
  .done { text-decoration: line-through; opacity: .5; }
</style>
</head>
<body>
<header>
  <div class="wrap">
    <div class="head-row">
      <div class="brand"><span id="brand-ico"></span> YIO Remote v1 <span class="mono" style="color:var(--muted);font-weight:400">Web Console</span></div>
      <div class="pills" id="top-pills"></div>
    </div>
    <nav id="nav-bar"></nav>
  </div>
</header>

<main class="wrap">
  <div id="view"></div>
</main>
<div id="toast"></div>

<script>
const MI_PATHS={"home":"M160-180v-390q0-14.25 6.38-27 6.37-12.75 17.62-21l260-195q15.68-12 35.84-12Q500-825 516-813l260 195q11.25 8.25 17.63 21 6.37 12.75 6.37 27v390q0 24.75-17.62 42.37Q764.75-120 740-120H590q-12.75 0-21.37-8.63Q560-137.25 560-150v-220q0-12.75-8.62-21.38Q542.75-400 530-400H430q-12.75 0-21.37 8.62Q400-382.75 400-370v220q0 12.75-8.62 21.37Q382.75-120 370-120H220q-24.75 0-42.37-17.63Q160-155.25 160-180Z","lightbulb":"M422.5-103.5Q399-127 399-161h162q0 34-23.5 57.5T480-80q-34 0-57.5-23.5ZM348-223q-13 0-21.5-8.5T318-253q0-13 8.5-21.5T348-283h264q13 0 21.5 8.5T642-253q0 13-8.5 21.5T612-223H348Zm-25-121q-66-43-104.5-107.5T180-597q0-122 89-211t211-89q122 0 211 89t89 211q0 81-38 145.5T637-344H323Z","tv":"M140-200q-24 0-42-18t-18-42v-520q0-24 18-42t42-18h680q24 0 42 18t18 42v520q0 24-18 42t-42 18H630v50q0 13-8.5 21.5T600-120H360q-13 0-21.5-8.5T330-150v-50H140Z","apps":"M179-179q-19-19-19-47t19-47q19-19 47-19t47 19q19 19 19 47t-19 47q-19 19-47 19t-47-19Zm254 0q-19-19-19-47t19-47q19-19 47-19t47 19q19 19 19 47t-19 47q-19 19-47 19t-47-19Zm254 0q-19-19-19-47t19-47q19-19 47-19t47 19q19 19 19 47t-19 47q-19 19-47 19t-47-19ZM179-433q-19-19-19-47t19-47q19-19 47-19t47 19q19 19 19 47t-19 47q-19 19-47 19t-47-19Zm254 0q-19-19-19-47t19-47q19-19 47-19t47 19q19 19 19 47t-19 47q-19 19-47 19t-47-19Zm254 0q-19-19-19-47t19-47q19-19 47-19t47 19q19 19 19 47t-19 47q-19 19-47 19t-47-19ZM179-687q-19-19-19-47t19-47q19-19 47-19t47 19q19 19 19 47t-19 47q-19 19-47 19t-47-19Zm254 0q-19-19-19-47t19-47q19-19 47-19t47 19q19 19 19 47t-19 47q-19 19-47 19t-47-19Zm254 0q-19-19-19-47t19-47q19-19 47-19t47 19q19 19 19 47t-19 47q-19 19-47 19t-47-19Z","settings":"M421-80q-14 0-25-9t-13-23l-15-94q-19-7-40-19t-37-25l-86 40q-14 6-28 1.5T155-226L97-330q-8-13-4.5-27t15.5-23l80-59q-2-9-2.5-20.5T185-480q0-9 .5-20.5T188-521l-80-59q-12-9-15.5-23t4.5-27l58-104q8-13 22-17.5t28 1.5l86 40q16-13 37-25t40-18l15-95q2-14 13-23t25-9h118q14 0 25 9t13 23l15 94q19 7 40.5 18.5T669-710l86-40q14-6 27.5-1.5T804-734l59 104q8 13 4.5 27.5T852-580l-80 57q2 10 2.5 21.5t.5 21.5q0 10-.5 21t-2.5 21l80 58q12 8 15.5 22.5T863-330l-58 104q-8 13-22 17.5t-28-1.5l-86-40q-16 13-36.5 25.5T592-206l-15 94q-2 14-13 23t-25 9H421Zm59-270q54 0 92-38t38-92q0-54-38-92t-92-38q-54 0-92 38t-38 92q0 54 38 92t92 38Z","music":"M286.5-163.5Q243-207 243-270t43.5-106.5Q330-420 393-420q28 0 50.5 8t39.5 22v-420q0-13 8.5-21.5T513-840h174q13 0 21.5 8.5T717-810v75q0 13-8.5 21.5T687-705H543v435q0 63-43.5 106.5T393-120q-63 0-106.5-43.5Z","calculate":"M314-316v63q0 10.83 7.12 17.92 7.11 7.08 18 7.08 10.88 0 17.88-7.08 7-7.09 7-17.92v-63h63q10.83 0 17.92-7.12 7.08-7.11 7.08-18 0-10.88-7.08-17.88-7.09-7-17.92-7h-63v-63q0-10.83-7.12-17.92-7.11-7.08-18-7.08-10.88 0-17.88 7.08-7 7.09-7 17.92v63h-63q-10.83 0-17.92 7.12-7.08 7.11-7.08 18 0 10.88 7.08 17.88 7.09 7 17.92 7h63Zm240 53h152q10.4 0 17.2-7.12 6.8-7.11 6.8-18 0-10.88-6.5-17.38Q717-312 706-312H553q-10.4 0-17.2 6.5-6.8 6.5-6.8 17.38 0 10.89 7.08 18Q543.17-263 554-263Zm0-107h151q10.83 0 17.92-7.12 7.08-7.11 7.08-18 0-10.88-7.08-17.88-7.09-7-17.92-7H554q-10.83 0-17.92 7.12-7.08 7.11-7.08 18 0 10.88 7.08 17.88 7.09 7 17.92 7ZM266-605h146q10.83 0 17.92-7.12 7.08-7.11 7.08-18 0-10.88-7.08-17.88-7.09-7-17.92-7H266q-10.83 0-17.92 7.12-7.08 7.11-7.08 18 0 10.88 7.08 17.88 7.09 7 17.92 7Zm-86 485q-24 0-42-18t-18-42v-600q0-24 18-42t42-18h600q24 0 42 18t18 42v600q0 24-18 42t-42 18H180Zm447-474 43 43q7.64 8 17.82 8t18.18-8q8-8 8-18t-8-18l-43-43 43-43q8-7.64 8-17.82T706-709q-8-8-18.18-8T670-709l-43 43-43-43q-7.64-8-17.82-8T548-709q-8 8-8 18.18t8 17.82l43 43-43 43q-8 7.71-8 18t8 18q7.64 8 17.82 8t18.18-8l43-43Z","notes":"m580-180 200-200H610q-12.75 0-21.37 8.62Q580-362.75 580-350v170Zm-400 60q-24.75 0-42.37-17.63Q120-155.25 120-180v-600q0-24.75 17.63-42.38Q155.25-840 180-840h600q24.75 0 42.38 17.62Q840-804.75 840-780v395q0 12.44-5 23.72T822-342L618-138q-8 8-19.28 13-11.28 5-23.72 5H180Zm150-300h110q12.75 0 21.38-8.68 8.62-8.67 8.62-21.5 0-12.82-8.62-21.32-8.63-8.5-21.38-8.5H330q-12.75 0-21.37 8.68-8.63 8.67-8.63 21.5 0 12.82 8.63 21.32 8.62 8.5 21.37 8.5Zm0-160h300q12.75 0 21.38-8.68 8.62-8.67 8.62-21.5 0-12.82-8.62-21.32-8.63-8.5-21.38-8.5H330q-12.75 0-21.37 8.68-8.63 8.67-8.63 21.5 0 12.82 8.63 21.32 8.62 8.5 21.37 8.5Z","timer":"M390-860q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h180q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H390Zm111.5 438.37q8.5-8.62 8.5-21.37v-170q0-12.75-8.68-21.38-8.67-8.62-21.5-8.62-12.82 0-21.32 8.62-8.5 8.63-8.5 21.38v170q0 12.75 8.68 21.37 8.67 8.63 21.5 8.63 12.82 0 21.32-8.63Zm-161 312.13Q275-138 226-187t-77.5-114.5Q120-367 120-441t28.5-139.5Q177-646 226-695t114.5-77.5Q406-801 480-801q67 0 125.5 22T710-717l30-30q9-9 21.5-9t21.5 9q9 9 9 21.5t-9 21.5l-30 30q36 40 61.5 97T840-441q0 74-28.5 139.5T734-187q-49 49-114.5 77.5T480-81q-74 0-139.5-28.5Z","fireplace":"M414-269q14 11 29.5 16t30.5 5q31.91 0 56.95-20Q556-288 560-323q5-49-31-73.5T473-459q-5 15-4.5 26t2.5 28q3 20 8 34.5t1 33.5q-5 23-23 41.5T414-269ZM80-140v-680q0-24.75 17.63-42.38Q115.25-880 140-880h680q24.75 0 42.38 17.62Q880-844.75 880-820v680q0 24.75-17.62 42.37Q844.75-80 820-80H140q-24.75 0-42.37-17.63Q80-115.25 80-140Zm60 0h100v-30.18q0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h66q-22-26-32.5-58T293-329q0-94 48-162t126-115q6-4 12.84-4t13 2q6.16 2 11.16 7t7 12q14 49 33 78t58 61q34 28 49 57t15 67q0 38.35-13 70.68Q640-223 616-200h74q12.75 0 21.38 8.62Q720-182.75 720-170v30h100v-680H140v680Z","schedule":"M513-492v-171q0-13-8.5-21.5T483-693q-13 0-21.5 8.5T453-663v183q0 6 2 11t6 10l144 149q9 10 22.5 9.5T650-310q9-9 9-22t-9-22L513-492ZM480-80q-82 0-155-31.5t-127.5-86Q143-252 111.5-325T80-480q0-82 31.5-155t86-127.5Q252-817 325-848.5T480-880q82 0 155 31.5t127.5 86Q817-708 848.5-635T880-480q0 82-31.5 155t-86 127.5Q708-143 635-111.5T480-80Z","scoreboard":"M608-365h99q14 0 24.5-10.5T742-400v-160q0-14-10.5-24.5T707-595h-99q-14 0-24.5 10.5T573-560v160q0 14 10.5 24.5T608-365Zm15-50h69v-130h-69v130Zm-370 50h109q11 0 18-7t7-18q0-11-7-18t-18-7h-94v-41h84q14 0 24.5-10.5T387-491v-69q0-14-10.5-24.5T352-595H243q-11 0-18 7t-7 18q0 11 7 18t18 7h94v41h-84q-14 0-24.5 10.5T218-469v69q0 14 10.5 24.5T253-365ZM140-160q-24 0-42-18t-18-42v-520q0-24 18-42t42-18h150v-50q0-13 8.5-21.5T320-880q13 0 21.5 8.5T350-850v50h260v-50q0-13 8.5-21.5T640-880q13 0 21.5 8.5T670-850v50h150q24 0 42 18t18 42v520q0 24-18 42t-42 18H140Zm361.5-371.5Q510-540 510-553t-8.5-21.5Q493-583 480-583t-21.5 8.5Q450-566 450-553t8.5 21.5Q467-523 480-523t21.5-8.5Zm0 146Q510-394 510-407t-8.5-21.5Q493-437 480-437t-21.5 8.5Q450-420 450-407t8.5 21.5Q467-377 480-377t21.5-8.5ZM498-677q7-7 7-18t-7-18q-7-7-18-7t-18 7q-7 7-7 18t7 18q7 7 18 7t18-7Zm0 430q7-7 7-18t-7-18q-7-7-18-7t-18 7q-7 7-7 18t7 18q7 7 18 7t18-7Z","casino":"M335.5-264.62q14.5-14.62 14.5-35.5 0-20.88-14.62-35.38-14.62-14.5-35.5-14.5-20.88 0-35.38 14.62-14.5 14.62-14.5 35.5 0 20.88 14.62 35.38 14.62 14.5 35.5 14.5 20.88 0 35.38-14.62Zm0-360q14.5-14.62 14.5-35.5 0-20.88-14.62-35.38-14.62-14.5-35.5-14.5-20.88 0-35.38 14.62-14.5 14.62-14.5 35.5 0 20.88 14.62 35.38 14.62 14.5 35.5 14.5 20.88 0 35.38-14.62Zm180 180q14.5-14.62 14.5-35.5 0-20.88-14.62-35.38-14.62-14.5-35.5-14.5-20.88 0-35.38 14.62-14.5 14.62-14.5 35.5 0 20.88 14.62 35.38 14.62 14.5 35.5 14.5 20.88 0 35.38-14.62Zm180 180q14.5-14.62 14.5-35.5 0-20.88-14.62-35.38-14.62-14.5-35.5-14.5-20.88 0-35.38 14.62-14.5 14.62-14.5 35.5 0 20.88 14.62 35.38 14.62 14.5 35.5 14.5 20.88 0 35.38-14.62Zm0-360q14.5-14.62 14.5-35.5 0-20.88-14.62-35.38-14.62-14.5-35.5-14.5-20.88 0-35.38 14.62-14.5 14.62-14.5 35.5 0 20.88 14.62 35.38 14.62 14.5 35.5 14.5 20.88 0 35.38-14.62ZM180-120q-24 0-42-18t-18-42v-600q0-24 18-42t42-18h600q24 0 42 18t18 42v600q0 24-18 42t-42 18H180Z","weather":"m749-169-63-63q-9-9-9-21.5t9-21.5q9-9 21.5-9t21.5 9l63 63q9 9 9 21.5t-9 21.5q-9 9-21.5 9t-21.5-9Zm-509-11q-58 0-99-41t-41-99q0-58 41-99t99-41q39 0 71.5 21t47.5 57l18 41h44q33 0 56 24t23 57q0 33-23.5 56.5T420-180H240Zm318-73q0-61-41-104.5T416-401q-20-56-68-89t-108-30q14-88 82.5-144T480-720q100 0 170 70t70 170q0 78-44.5 140T558-253Zm242-197q-13 0-21.5-8.5T770-480q0-13 8.5-21.5T800-510h90q13 0 21.5 8.5T920-480q0 13-8.5 21.5T890-450h-90ZM233-685l-64-64q-9-9-9-21t9-21q9-9 21-9t21 9l64 64q9 9 9 21t-9 21q-9 9-21 9t-21-9Zm452 0q-9-9-9-21.5t9-21.5l63-63q9-9 21.5-9t21.5 9q9 9 9 21t-9 21l-64 64q-9 9-21 9t-21-9Zm-226.5-93.5Q450-787 450-800v-90q0-13 8.5-21.5T480-920q13 0 21.5 8.5T510-890v90q0 13-8.5 21.5T480-770q-13 0-21.5-8.5Z","self_improvement":"M261-160q-26 0-43-17t-17-43q0-18 9-34.5t26-23.5l172-68v-138q-60 73-121.5 114T150-322q-12 2-21-7t-9-22q0-12 8.5-21t20.5-11q58-7 107-37t89-81l58-65q10-12 23.5-20t29.5-8h48q16 0 30 8t24 20l58 65q42 49 90 80t105 38q12 2 20.5 11t8.5 21q0 13-9 22t-21 7q-75-7-136.5-48T552-484v138l172 68q17 7 26 23.5t9 34.5q0 26-17 43t-43 17H396v-11q0-26 16-42t42-16h133q8 0 14-6t6-14q0-8-6-14t-14-6H454q-44 0-70 27t-26 71v11h-97Zm167.5-515.5Q407-697 407-727t21.5-51.5Q450-800 480-800t51.5 21.5Q553-757 553-727t-21.5 51.5Q510-654 480-654t-51.5-21.5Z","straighten":"M140-240q-24 0-42-18t-18-42v-360q0-23 18-41.5t42-18.5h130v210q0 13 8.5 21.5T300-480q13 0 21.5-8.5T330-510v-210h120v210q0 13 8.5 21.5T480-480q13 0 21.5-8.5T510-510v-210h120v210q0 13 8.5 21.5T660-480q13 0 21.5-8.5T690-510v-210h130q24 0 42 18.5t18 41.5v360q0 24-18 42t-42 18H140Z","monitoring":"M128.5-128.63Q120-137.25 120-150v-46q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v46q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63Zm165 0Q285-137.25 285-150v-206q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v206q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63Zm165 0Q450-137.25 450-150v-146q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v146q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63Zm165 0Q615-137.25 615-150v-246q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v246q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63Zm165 0Q780-137.25 780-150v-366q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v366q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63ZM559.5-499q-11.5 0-22.46-4.7-10.97-4.69-20.04-13.3L400-634 172-407q-9.07 9-21.53 8.5-12.47-.5-21.34-9.5-8.13-9-8.63-21t8.5-21l229-227q9.07-8.87 20.04-12.93Q389-694 400-694t22.34 4.07Q433.68-685.87 442-677l118 118 229-229q9-9 21-9t20.87 9q8.13 9 8.63 21t-8.5 21L602-517q-8 9-19.5 13.5t-23 4.5Z","wifi":"M417-154q-27-27-27-63t27-63q27-27 63-27t63 27q27 27 27 63t-27 63q-27 27-63 27t-63-27Zm209-378.5Q694-505 757-451q14 12 15 30.5T759-388q-14 14-32 13t-33-13q-53-44-106.5-63T480-470q-54 0-107.5 19T266-388q-15 12-33 13t-32-13q-14-14-13-32.5t15-30.5q63-54 131-81.5T480-560q78 0 146 27.5Zm95.5-219Q835-703 926-622q14 13 15.5 31.5T929-558q-14 14-33.5 13.5T861-558q-83-70-178-111t-203-41q-108 0-203 41T99-558q-15 13-34 13.5T32-558q-14-14-13-32.5T34-622q91-81 204.5-129.5T480-800q128 0 241.5 48.5Z","speaker":"M700-80H260q-25 0-42.5-17.5T200-140v-680q0-25 17.5-42.5T260-880h440q25 0 42.5 17.5T760-820v680q0 25-17.5 42.5T700-80ZM535-626q22-22 22-54t-22-54q-22-22-54-22t-54 22q-22 22-22 54t22 54q22 22 54 22t54-22Zm61.5 382.5Q644-291 644-360t-47.5-116.5Q549-524 480-524t-116.5 47.5Q316-429 316-360t47.5 116.5Q411-196 480-196t116.5-47.5Zm-190-43Q376-317 376-360t30.5-73.5Q437-464 480-464t73.5 30.5Q584-403 584-360t-30.5 73.5Q523-256 480-256t-73.5-30.5Z","movie":"m140-800 58 119q8 15 22 24t31 9q32 0 49-27.5t3-56.5l-33-68h89l58 119q8 15 22 24t31 9q32 0 49-27.5t3-56.5l-33-68h89l58 119q8 15 22 24t31 9q32 0 49-27.5t3-56.5l-33-68h112q24 0 42 18t18 42v520q0 24-18 42t-42 18H140q-24 0-42-18t-18-42v-520q0-24 18-42t42-18Z","wb_sunny":"M458.5-778.63Q450-787.25 450-800v-90q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v90q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63ZM685-685q-9-9-9-21.1 0-12.1 9-20.9l63-64q9.07-9 21.53-9 12.47 0 21.47 9 9 9 9 21t-9 21l-64 64q-9 9-21 9t-21-9Zm115 235q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h90q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5h-90ZM458.5-48.63Q450-57.25 450-70v-90q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v90q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63ZM233-685l-64-63q-9-8.87-9-21.43 0-12.57 9.39-21.57 8.61-9 20.61-9t21 9l64 64q9 9 9 21t-9 21q-9.27 8-21.64 8-12.36 0-20.36-8Zm516 516-64-64q-9-8.8-9-20.9 0-12.1 9-21.1 8.25-8 20.63-8 12.37 0 21.37 8l65 63q9 9 8.63 21.6-.37 12.61-8.53 21.5-8.89 8.9-21.5 8.9-12.6 0-21.6-9ZM70-450q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32Q57.25-510 70-510h90q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H70Zm99 280.61q-9-8.61-9-20.61t9-21l64-64q8.25-8 20.63-8 12.37 0 21.37 8.25 9 9 9 21.37 0 12.38-9 21.38l-63 63q-8.87 9-21.43 9-12.57 0-21.57-9.39ZM310-310q-70-70-70-170t70-170q70-70 170-70t170 70q70 70 70 170t-70 170q-70 70-170 70t-170-70Z","bedtime":"M484-80q-84 0-157.5-32t-128-86.5Q144-253 112-326.5T80-484q0-132 77.5-238T361-868q17-5 31 5t12 27q-7 88 23.5 169.5T521-522q63 63 145 94t170 24q17-2 26.5 13t4.5 32q-40 125-145.5 202T484-80Z","power":"M480-80q-82 0-155-31.5t-127.5-86Q143-252 111.5-325T80-480q0-75 26-142t72-120q9-11 21-10.5t20 8.5q8 8 10.5 20t-8.5 24q-38 45-59.5 101T140-480q0 141 99.5 240.5T480-140q142 0 241-99.5T820-480q0-63-21-119t-59-101q-11-12-9-24t10-20q8-8 20-8.5t21 10.5q46 53 72 120t26 142q0 82-31.5 155T763-197.5q-54 54.5-127 86T480-80Zm-21.5-368.5Q450-457 450-470v-380q0-13 8.5-21.5T480-880q13 0 21.5 8.5T510-850v380q0 13-8.5 21.5T480-440q-13 0-21.5-8.5Z","power_off":"M412-120q-13 0-21.5-8.5T382-150v-88L256-377q-8-8-12-18.5t-4-21.5v-192q0-25 17-42.5t41-17.5v84L88-795q-9-9-9-21t9-21q9-9 21-9t21 9l708 708q9 9 9 21t-9 21q-9 9-21 9t-21-9L610-273l-32 35v88q0 13-8.5 21.5T548-120H412Zm280-240L342-710v-100q0-13 8.5-21.5T372-840q13 0 21.5 8.5T402-810v141h156v-141q0-13 8.5-21.5T588-840q13 0 21.5 8.5T618-810v171l-30-30h72q25 0 42.5 17.5T720-609v194q0 11-3.5 21.5T705-375l-13 15Z","cloud":"M251-160q-88 0-149.5-61.5T40-371q0-78 50-137t127-71q20-97 94-158.5T482-799q112 0 189 81.5T748-522v24q72-2 122 46.5T920-329q0 69-50 119t-119 50H251Z","refresh":"M480-160q-133 0-226.5-93.5T160-480q0-133 93.5-226.5T480-800q85 0 149 34.5T740-671v-99q0-13 8.5-21.5T770-800q13 0 21.5 8.5T800-770v194q0 13-8.5 21.5T770-546H576q-13 0-21.5-8.5T546-576q0-13 8.5-21.5T576-606h138q-38-60-97-97t-137-37q-109 0-184.5 75.5T220-480q0 109 75.5 184.5T480-220q75 0 140-39.5T717-366q5-11 16.5-16.5t22.5-.5q12 5 16 16.5t-1 23.5q-39 84-117.5 133.5T480-160Z","play":"M320-258v-450q0-14 9-22t21-8q4 0 8 1t8 3l354 226q7 5 10.5 11t3.5 14q0 8-3.5 14T720-458L366-232q-4 2-8 3t-8 1q-12 0-21-8t-9-22Z","pause":"M615-200q-24.75 0-42.37-17.63Q555-235.25 555-260v-440q0-24.75 17.63-42.38Q590.25-760 615-760h55q24.75 0 42.38 17.62Q730-724.75 730-700v440q0 24.75-17.62 42.37Q694.75-200 670-200h-55Zm-325 0q-24.75 0-42.37-17.63Q230-235.25 230-260v-440q0-24.75 17.63-42.38Q265.25-760 290-760h55q24.75 0 42.38 17.62Q405-724.75 405-700v440q0 24.75-17.62 42.37Q369.75-200 345-200h-55Z","stop":"M240-300v-360q0-24.75 17.63-42.38Q275.25-720 300-720h360q24.75 0 42.38 17.62Q720-684.75 720-660v360q0 24.75-17.62 42.37Q684.75-240 660-240H300q-24.75 0-42.37-17.63Q240-275.25 240-300Z","skip_next":"M680-270v-420q0-13 8.5-21.5T710-720q13 0 21.5 8.5T740-690v420q0 13-8.5 21.5T710-240q-13 0-21.5-8.5T680-270Zm-460-27v-366q0-14 9-22t21-8q5 0 9 1.5t8 4.5l263 182q7 5 10 11.5t3 13.5q0 7-3 13.5T530-455L267-273q-4 3-8 4.5t-9 1.5q-12 0-21-8t-9-22Z","skip_previous":"M220-270v-420q0-13 8.5-21.5T250-720q13 0 21.5 8.5T280-690v420q0 13-8.5 21.5T250-240q-13 0-21.5-8.5T220-270Zm473-3L430-455q-7-5-10-11.5t-3-13.5q0-7 3-13.5t10-11.5l263-182q4-3 8-4.5t9-1.5q12 0 21 8t9 22v366q0 14-9 22t-21 8q-5 0-9-1.5t-8-4.5Z","volume_up":"M780-481q0-94-52.5-169T590-759q-12-5-17-16t0-22q5-12 17.5-16.5t25.5.5q101 41 162.5 131T840-481q0 111-61.5 201T616-149q-13 5-25.5.5T573-165q-5-11 0-22t17-16q85-34 137.5-109T780-481ZM280-360H150q-13 0-21.5-8.5T120-390v-180q0-13 8.5-21.5T150-600h130l149-149q14-14 32.5-6.5T480-728v496q0 20-18.5 27.5T429-211L280-360Zm380-120q0 52-26 94t-73 64q-8 4-14.5-1t-6.5-13v-289q0-8 6.5-13t14.5-1q47 22 73 65t26 94Z","volume_down":"M360-360H230q-13 0-21.5-8.5T200-390v-180q0-13 8.5-21.5T230-600h130l149-149q14-14 32.5-6.5T560-728v496q0 20-18.5 27.5T509-211L360-360Zm380-120q0 52-26 94t-73 64q-8 4-14.5-1t-6.5-13v-289q0-8 6.5-13t14.5-1q47 22 73 65t26 94Z","volume_off":"M681-188q-17 12-35.5 22T607-148q-12 5-24.5 0T565-165q-5-11 .5-22t17.5-16q15-5 28.5-12t26.5-17L473-397v165q0 20-18.5 27.5T422-211L273-360H143q-13 0-21.5-8.5T113-390v-180q0-13 8.5-21.5T143-600h126L70-799q-9-9-8.5-21.5T71-842q9-9 21.5-9t21.5 9l721 721q9 9 9 21.5T835-78q-9 9-22 9t-22-9L681-188Zm92-293q0-93-52.5-168.5T583-759q-12-5-17-16t0-22q5-12 17.5-16.5t25.5.5q101 41 162.5 130.5T833-481q0 38-7.5 75T802-334q-8 17-19.5 20.5T760-315q-11-5-16.5-14.5t.5-20.5q15-30 22-63t7-68ZM576-628q38 23 57.5 63.5T653-480v15q0 7-2 15-2 10-11 13t-17-5l-61-61q-5-5-7-10t-2-11v-91q0-9 7.5-13.5t15.5.5Zm-196-57q-5-5-5-11t5-11l42-42q14-14 32.5-6.5T473-728v100q0 10-9.5 13.5T447-618l-67-67Z","keyboard":"M140-200q-24 0-42-18.5T80-260v-440q0-24 18-42t42-18h680q24 0 42 18t18 42v440q0 23-18 41.5T820-200H140Zm190-125h300q12.75 0 21.38-8.68 8.62-8.67 8.62-21.5 0-12.82-8.62-21.32-8.63-8.5-21.38-8.5H330q-12.75 0-21.37 8.68-8.63 8.67-8.63 21.5 0 12.82 8.63 21.32 8.62 8.5 21.37 8.5Zm-75.5-258.68q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm124 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm123 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm124 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm123 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm-494 125q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm124 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm123 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm124 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm123 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Z","keyboard_hide":"M469-51 358-162q-7-7-3.25-16.5T369-188h223q9.92 0 13.46 9.5Q609-169 602-162L491-51q-4.64 5-10.82 5Q474-46 469-51ZM140-280q-24 0-42-18t-18-42v-440q0-24 18-42t42-18h680q24 0 42 18t18 42v440q0 24-18 42t-42 18H140Zm214-125h253q12.75 0 21.38-8.68 8.62-8.67 8.62-21.5 0-12.82-8.62-21.32-8.63-8.5-21.38-8.5H354q-12.75 0-21.37 8.68-8.63 8.67-8.63 21.5 0 12.82 8.63 21.32 8.62 8.5 21.37 8.5ZM248.5-663.68q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm127 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm126 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm127 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm126 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm-506 125q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm127 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm126 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm127 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Zm126 0q8.5-8.67 8.5-21.5 0-12.82-8.68-21.32-8.67-8.5-21.5-8.5-12.82 0-21.32 8.68-8.5 8.67-8.5 21.5 0 12.82 8.68 21.32 8.67 8.5 21.5 8.5 12.82 0 21.32-8.68Z","expand_more":"M469-358q-5-2-10-7L261-563q-9-9-8.5-21.5T262-606q9-9 21.5-9t21.5 9l175 176 176-176q9-9 21-8.5t21 9.5q9 9 9 21.5t-9 21.5L501-365q-5 5-10 7t-11 2q-6 0-11-2Z","backspace":"m560-438 91 91q9 9 21 9t21-9q9-9 9-21.5t-9-21.5l-91-90 90-90q9-9 9-21t-9-21q-9-9-21.5-9t-21.5 9l-89 90-91-91q-9-9-21-9t-21 9q-9 9-9 21.5t9 21.5l91 90-91 90q-9 9-9 21t9 21q9 9 21.5 9t21.5-9l90-90ZM350-160q-14 0-27-6.5T302-184L107-444q-12-16-12-36t12-36l194-260q8-11 21-17.5t27-6.5h472q25 0 42.5 17.5T881-740v520q0 25-17.5 42.5T821-160H350Z","shift":"M450-686 223-459q-9 9-21 9t-21-9q-9-9-9-21t9-21l278-278q5-5 10-7t11-2q6 0 11 2t10 7l278 278q9 9 9 21t-9 21q-9 9-21 9t-21-9L510-686v496q0 13-8.5 21.5T480-160q-13 0-21.5-8.5T450-190v-496Z","enter":"m236-449 145 145q9 9 8.5 21t-9.5 21q-9 9-21.5 9t-21.5-9L141-458q-5-5-7-10t-2-11q0-6 2-11t7-10l197-197q9-9 21.5-9t21.5 9q9 9 9 21.5t-9 21.5L235-508h545v-142q0-13 8.5-21.5T810-680q13 0 21.5 8.5T840-650v141q0 25-17.5 42.5T780-449H236Z","weekend":"M144-160q-44 0-74-31.5T40-268v-240q0-31 20.5-53.5T111-584q30 0 50.5 22.5T182-508v179h596v-179q0-31 20.5-53.5T849-584q30 0 50.5 22.5T920-508v240q0 45-29.5 76.5T817-160H144Zm98-229v-119q0-43-25-78t-65-53v-52q0-45 30-77t74-32h449q44 0 73.5 32t29.5 77v52q-41 16-65.5 51.5T718-508v119H242Z","dining":"M361-200q7-7 7-18v-253q29-4 49.5-26.5T438-549v-154q0-10-7-16.5t-17-6.5q-10 0-16.5 6.5T391-703v120h-22v-120q0-10-6.5-16.5T346-726q-10 0-16.5 6.5T323-703v120h-29v-120q0-10-6.5-16.5T271-726q-10 0-16.5 6.5T248-703v154q0 29 20 51.5t50 26.5v253q0 11 7 18t18 7q11 0 18-7Zm253 0q7-7 7-18v-241q35-14 55-50t20-84q0-57-27.5-95T599-726q-42 0-69 38t-27 95q0 51 18 86t50 48v241q0 11 7 18t18 7q11 0 18-7ZM140-80q-24 0-42-18t-18-42v-680q0-24 18-42t42-18h680q24 0 42 18t18 42v680q0 24-18 42t-42 18H140Z","kitchen":"M360.5-658.63q8.5-8.62 8.5-21.37v-58q0-12.75-8.68-21.38-8.67-8.62-21.5-8.62-12.82 0-21.32 8.62-8.5 8.63-8.5 21.38v58q0 12.75 8.68 21.37 8.67 8.63 21.5 8.63 12.82 0 21.32-8.63Zm0 361q8.5-8.62 8.5-21.37v-136q0-12.75-8.68-21.38-8.67-8.62-21.5-8.62-12.82 0-21.32 8.62-8.5 8.63-8.5 21.38v136q0 12.75 8.68 21.37 8.67 8.63 21.5 8.63 12.82 0 21.32-8.63ZM220-80q-24.75 0-42.37-17.63Q160-115.25 160-140v-398h640v398q0 24.75-17.62 42.37Q764.75-80 740-80H220Zm-60-518v-222q0-24.75 17.63-42.38Q195.25-880 220-880h520q24.75 0 42.38 17.62Q800-844.75 800-820v222H160Z","bed":"M80-230v-225q0-25 10-47t30-36v-116q0-45 30.5-75.5T226-760h180q22 0 41 10t33 27q14-17 32.5-27t40.5-10h180q45 0 76 30.5t31 75.5v116q20 14 30 36t10 47v225q0 13-8.5 21.5T850-200q-13 0-21.5-8.5T820-230v-50H140v50q0 13-8.5 21.5T110-200q-13 0-21.5-8.5T80-230Zm430-325h270v-99q0-20-13.5-33T733-700H550q-17 0-28.5 14T510-654v99Zm-330 0h270v-99q0-18-11.5-32T410-700H226q-19 0-32.5 13.5T180-654v99Z","shower":"M298-263q-12 0-21-9t-9-21q0-12 9-21t21-9q12 0 21 9t9 21q0 12-9 21t-21 9Zm182 0q-12 0-21-9t-9-21q0-12 9-21t21-9q12 0 21 9t9 21q0 12-9 21t-21 9Zm182 0q-12 0-21-9t-9-21q0-12 9-21t21-9q12 0 21 9t9 21q0 12-9 21t-21 9ZM230-413q-13 0-21.5-8.5T200-443v-30q0-107 72.5-187T450-751v-59q0-13 8.5-21.5T480-840q13 0 21.5 8.5T510-810v59q105 11 177.5 91T760-473v30q0 13-8.5 21.5T730-413H230Zm68 293q-12 0-21-9t-9-21q0-12 9-21t21-9q12 0 21 9t9 21q0 12-9 21t-21 9Zm182 0q-12 0-21-9t-9-21q0-12 9-21t21-9q12 0 21 9t9 21q0 12-9 21t-21 9Zm182 0q-12 0-21-9t-9-21q0-12 9-21t21-9q12 0 21 9t9 21q0 12-9 21t-21 9Z","computer":"M70-120q-13 0-21.5-8.5T40-150q0-13 8.5-21.5T70-180h820q13 0 21.5 8.5T920-150q0 13-8.5 21.5T890-120H70Zm70-120q-24 0-42-18t-18-42v-480q0-24 18-42t42-18h680q24 0 42 18t18 42v480q0 24-18 42t-42 18H140Z","door":"M150-120q-13 0-21.5-8.5T120-150q0-13 8.5-21.5T150-180h50v-600q0-24 18-42t42-18h440q24 0 42 18t18 42v600h50q13 0 21.5 8.5T840-150q0 13-8.5 21.5T810-120H150Zm441-339q10-10 10-24t-10-24q-10-10-24-10t-24 10q-10 10-10 24t10 24q10 10 24 10t24-10Z","yard":"M480-180q0-47-18.5-90T410-346q-30-30-68-47.5T262-415q-7-1-12.5 4.5T245-398q4 42 21.5 80t47.5 68q33 33 76 51.5t90 18.5Zm43.5-236.5Q540-433 540-460v-8q8 7 18 9t19 2q27 0 43.5-16.5T637-517q0-20-9-33t-24-24q15-6 24-21.5t9-35.5q0-27-16.5-43.5T577-691q-9 0-19 2t-18 9v-8q0-27-16.5-43.5T480-748q-27 0-43.5 16.5T420-688v8q-8-7-18-9t-19-2q-27 0-43.5 16.5T323-631q0 20 8.5 33.5T356-574q-16 7-24.5 22t-8.5 35q0 27 16.5 43.5T383-457q9 0 19.5-2t17.5-9v8q0 27 16.5 43.5T480-400q27 0 43.5-16.5Zm-99-102Q402-541 402-574t22.5-55.5Q447-652 480-652t55.5 22.5Q558-607 558-574t-22.5 55.5Q513-496 480-496t-55.5-22.5ZM480-180q47 0 90-18.5t76-51.5q30-30 47.5-68t21.5-80q1-7-4.5-12.5T698-415q-42 4-80 21.5T550-346q-33 33-51.5 76T480-180ZM140-80q-24 0-42-18t-18-42v-680q0-24 18-42t42-18h680q24 0 42 18t18 42v680q0 24-18 42t-42 18H140Z","person":"M222-255q63-40 124.5-60.5T480-336q72 0 134 20.5T739-255q44-54 62.5-109T820-480q0-145-97.5-242.5T480-820q-145 0-242.5 97.5T140-480q0 61 19 116t63 109Zm160.5-234.5Q343-529 343-587t39.5-97.5Q422-724 480-724t97.5 39.5Q617-645 617-587t-39.5 97.5Q538-450 480-450t-97.5-39.5ZM480-80q-84 0-157-31.5t-127-86Q142-252 111-325T80-480q0-83 31.5-156t86-127Q252-817 325-848.5T480-880q83 0 156 31.5T763-763q54 54 85.5 127T880-480q0 82-31.5 155T763-197.5q-54 54.5-127 86T480-80Z","bolt":"M360-360H217q-18 0-26.5-16t2.5-31l338-488q8-11 20-15t24 1q12 5 19 16t5 24l-39 309h176q19 0 27 17t-4 32L388-66q-8 10-20.5 13T344-55q-11-5-17.5-16T322-95l38-265Z","water_drop":"M251.5-174Q160-268 160-408q0-64 29-127t72.5-121q43.5-58 94-108.5T450-854q7-6 14.5-8.5T480-865q8 0 15.5 2.5T510-854q44 39 94.5 89.5t94 108.5Q742-598 771-535t29 127q0 140-91.5 234T480-80q-137 0-228.5-94ZM479-208q16 0 24.5-5.5T512-230q0-11-8.5-17t-25.5-6q-42 0-85.5-26.5T337-373q-2-9-9-14.5t-15-5.5q-11 0-17 8.5t-4 17.5q15 84 71 121.5T479-208Z","air":"M461-160q-38 0-69-22t-41-59q-3-13 6.5-23t23.5-10q11 0 19 7.5t13 18.5q6 14 19.5 21t28.5 7q23 0 38.5-15.5T515-274q0-23-15.5-38.5T461-328H110q-13 0-21.5-8.5T80-358q0-13 8.5-21.5T110-388h351q48 0 81 33t33 81q0 48-33 81t-81 33ZM110-568q-13 0-21.5-8.5T80-598q0-13 8.5-21.5T110-628h513q32 0 54-22t22-54q0-32-22-54t-54-22q-23 0-42 12t-26 33q-4 11-12.5 19t-19.5 8q-14 0-22.5-9.5T495-740q11-45 46.5-72.5T623-840q57 0 96.5 39.5T759-704q0 57-39.5 96.5T623-568H110Zm670 321q-13 2-22.5-6.5T748-276q0-11 8-19.5t19-12.5q22-7 33.5-26t11.5-42q0-30-21-51t-51-21H110q-13 0-21.5-8.5T80-478q0-13 8.5-21.5T110-508h638q55 0 93.5 38.5T880-376q0 47-27.5 83T780-247Z","close":"M480-438 270-228q-9 9-21 9t-21-9q-9-9-9-21t9-21l210-210-210-210q-9-9-9-21t9-21q9-9 21-9t21 9l210 210 210-210q9-9 21-9t21 9q9 9 9 21t-9 21L522-480l210 210q9 9 9 21t-9 21q-9 9-21 9t-21-9L480-438Z","check":"m378-332 363-363q9-9 21.5-9t21.5 9q9 9 9 21.5t-9 21.5L399-267q-9 9-21 9t-21-9L175-449q-9-9-8.5-21.5T176-492q9-9 21.5-9t21.5 9l159 160Z","check_box":"m419-407-98-98q-9-9-21-9t-21 9q-9 9-9 21.5t9 21.5l119 120q9 9 21 9t21-9l247-248q9-9 9-21t-9-21q-9-9-21.5-9t-21.5 9L419-407ZM180-120q-24 0-42-18t-18-42v-600q0-24 18-42t42-18h600q24 0 42 18t18 42v600q0 24-18 42t-42 18H180Z","check_box_blank":"M180-120q-24 0-42-18t-18-42v-600q0-24 18-42t42-18h600q24 0 42 18t18 42v600q0 24-18 42t-42 18H180Zm0-60h600v-600H180v600Z","tune":"M435.5-128.63Q427-137.25 427-150v-165q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v53h323q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H487v52q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63ZM150-202q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h187q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H150Zm165.5-174.63Q307-385.25 307-398v-52H150q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h157v-54q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v166q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63ZM457-450q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h353q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H457Zm144.5-173.63Q593-632.25 593-645v-165q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v52h157q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H653v53q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63ZM150-698q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h353q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H150Z","palette":"M480-80q-82 0-155-31.5t-127.5-86Q143-252 111.5-325T80-480q0-84 32-157t87.5-127q55.5-54 130-85T489-880q79 0 150 26.5T763.5-780q53.5 47 85 111.5T880-527q0 108-63 170.5T650-294h-75q-18 0-31 14t-13 31q0 20 14.5 38t14.5 43q0 26-24.5 57T480-80ZM282-469q15-15 15-35t-15-35q-15-15-35-15t-35 15q-15 15-15 35t15 35q15 15 35 15t35-15Zm126-170q15-15 15-35t-15-35q-15-15-35-15t-35 15q-15 15-15 35t15 35q15 15 35 15t35-15Zm214 0q15-15 15-35t-15-35q-15-15-35-15t-35 15q-15 15-15 35t15 35q15 15 35 15t35-15Zm131 170q15-15 15-35t-15-35q-15-15-35-15t-35 15q-15 15-15 35t15 35q15 15 35 15t35-15Z","gamepad":"M147-200q-38 0-59.5-25.5T72-296l48-335q8-53 49.5-91t94.5-38h433q53 0 94.5 38t49.5 91l47 335q6 45-15.5 70.5T813-200q-23 0-39-7.5T747-226L643-330H317L213-226q-11 11-27 18.5t-39 7.5Zm581-252q12-12 12-28t-12-28q-12-12-28-12t-28 12q-12 12-12 28t12 28q12 12 28 12t28-12Zm-85-130q12-12 12-28t-12-28q-12-12-28-12t-28 12q-12 12-12 28t12 28q12 12 28 12t28-12Zm-343 62v50q0 11 7 18t18 7q11 0 18-7t7-18v-50h50q11 0 18-7t7-18q0-11-7-18t-18-7h-50v-50q0-11-7-18t-18-7q-11 0-18 7t-7 18v50h-50q-11 0-18 7t-7 18q0 11 7 18t18 7h50Z","touch":"M445-80q-29 0-56-12t-45-35L143-383q-7-9-7-20t8-19l4-4q14-15 34.5-18.5T221-438l99 53v-365q0-13 8.5-21.5T350-780q13 0 21.5 8.5T380-750v230h300q50 0 85 35t35 85v170q0 63-43.5 106.5T650-80H445Zm26-570q-13 0-21.5-8.5T441-680q0-2 4-15 7-12 11-26t4-29q0-46-32-78t-78-32q-46 0-78 32t-32 78q0 15 4 29t11 26q2 3 3 6.5t1 8.5q0 13-8.5 21.5T229-650q-9 0-16-4t-11-12q-11-19-16.5-40t-5.5-44q0-71 49.5-120.5T350-920q71 0 120.5 49.5T520-750q0 23-5.5 44T498-666q-4 8-11 12t-16 4Z","build":"M354-370q-97 0-165-67.5T121-602q0-20 3-37.5t11-36.5q3-8 9-12t13-6q7-2 14 0t13 8l113 113 92-86-118-118q-6-6-8-13t0-14q2-7 6-12.5t12-8.5q19-8 36-11.5t37-3.5q99 0 168.5 69.5T592-602q0 24-5 47t-13 46l221 221q27 26 26.5 63.5T793-161q-26 24-61.5 23.5T670-164L447-388q-23 8-46 13t-47 5Z","save":"M180-120q-24 0-42-18t-18-42v-600q0-24 18-42t42-18h478q12 0 23.5 5t19.5 13l121 121q8 8 13 19.5t5 23.5v478q0 24-18 42t-42 18H180Zm373.5-155.5Q584-306 584-349t-30.5-73.5Q523-453 480-453t-73.5 30.5Q376-392 376-349t30.5 73.5Q437-245 480-245t73.5-30.5ZM263-584h298q13 0 21.5-8.5T591-614v-83q0-13-8.5-21.5T561-727H263q-13 0-21.5 8.5T233-697v83q0 13 8.5 21.5T263-584Z","upload":"M220-160q-24 0-42-18t-18-42v-113q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v113h520v-113q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v113q0 24-18 42t-42 18H220Zm230-524-99 99q-8.8 9-20.9 8.5-12.1-.5-21.49-9.5-8.61-9-8.61-21.5t9-21.5l150-150q5-5 10.13-7 5.14-2 11-2 5.87 0 10.87 2 5 2 10 7l151 151q9 9 9 21t-8.61 21q-9.39 9-21.89 9t-21.5-9l-99-98v341q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63-8.5-8.62-8.5-21.37v-341Z","download":"M469-327q-5-2-10-7L308-485q-9-9.27-8.5-21.64.5-12.36 9.11-21.36 9.39-9 21.89-9t21.5 9l98 99v-341q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v341l99-99q8.8-9 20.9-8.5 12.1.5 21.49 9.5 8.61 9 8.61 21.5t-9 21.5L501-334q-5 5-10.13 7-5.14 2-11 2-5.87 0-10.87-2ZM220-160q-24 0-42-18t-18-42v-113q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v113h520v-113q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v113q0 24-18 42t-42 18H220Z","search":"M378-329q-108.16 0-183.08-75Q120-479 120-585t75-181q75-75 181.5-75t181 75Q632-691 632-584.85 632-542 618-502q-14 40-42 75l242 240q9 8.56 9 21.78T818-143q-9 9-22.22 9-13.22 0-21.78-9L533-384q-30 26-69.96 40.5Q423.08-329 378-329Zm-1-60q81.25 0 138.13-57.5Q572-504 572-585t-56.87-138.5Q458.25-781 377-781q-82.08 0-139.54 57.5Q180-666 180-585t57.46 138.5Q294.92-389 377-389Z","battery":"M310-80q-12.75 0-21.37-8.63Q280-97.25 280-110v-676q0-12.75 8.63-21.38Q297.25-816 310-816h90v-34q0-12.75 8.63-21.38Q417.25-880 430-880h100q12.75 0 21.38 8.62Q560-862.75 560-850v34h90q12.75 0 21.38 8.62Q680-798.75 680-786v676q0 12.75-8.62 21.37Q662.75-80 650-80H310Z","vibration":"M301-120q-24.75 0-42.37-17.63Q241-155.25 241-180v-600q0-24.75 17.63-42.38Q276.25-840 301-840h359q24.75 0 42.38 17.62Q720-804.75 720-780v600q0 24.75-17.62 42.37Q684.75-120 660-120H301Zm178-520q12 0 21-9t9-21q0-12-9-21t-21-9q-12 0-21 9t-9 21q0 12 9 21t21 9ZM0-395v-170q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62Q60-577.75 60-565v170q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63Q17-365 8.5-373.63 0-382.25 0-395Zm120 88v-346q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v346q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63-8.5-8.62-8.5-21.37Zm780-88v-170q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v170q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63-8.5-8.62-8.5-21.37Zm-120 88v-346q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v346q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63-8.5-8.62-8.5-21.37Z","delete":"M261-120q-24.75 0-42.37-17.63Q201-155.25 201-180v-570h-11q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h158q0-13 8.63-21.5 8.62-8.5 21.37-8.5h204q12.75 0 21.38 8.62Q612-822.75 612-810h158q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5h-11v570q0 24.75-17.62 42.37Q723.75-120 699-120H261Zm157.5-154.63q8.5-8.62 8.5-21.37v-339q0-12.75-8.68-21.38-8.67-8.62-21.5-8.62-12.82 0-21.32 8.62-8.5 8.63-8.5 21.38v339q0 12.75 8.68 21.37 8.67 8.63 21.5 8.63 12.82 0 21.32-8.63Zm166 0q8.5-8.62 8.5-21.37v-339q0-12.75-8.68-21.38-8.67-8.62-21.5-8.62-12.82 0-21.32 8.62-8.5 8.63-8.5 21.38v339q0 12.75 8.68 21.37 8.67 8.63 21.5 8.63 12.82 0 21.32-8.63Z","add":"M450-450H230q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h220v-220q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v220h220q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H510v220q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63-8.5-8.62-8.5-21.37v-220Z","swap":"m194-323 100 100q9 9 9 21t-9 21q-9 9-21 9t-21-9L101-332q-5-5-7-10t-2-11q0-6 2-11t7-10l151-151q9-9 21-9t21 9q9 9 9 21t-9 21L194-383h286q13 0 21.5 8.5T510-353q0 13-8.5 21.5T480-323H194Zm572-254H480q-13 0-21.5-8.5T450-607q0-13 8.5-21.5T480-637h286L666-737q-9-9-9-21t9-21q9-9 21-9t21 9l151 151q5 5 7 10t2 11q0 6-2 11t-7 10L708-435q-9 9-21 9t-21-9q-9-9-9-21t9-21l100-100Z","visibility":"M600.5-379.62q49.5-49.62 49.5-120.5T600.38-620.5Q550.76-670 479.88-670T359.5-620.38Q310-570.76 310-499.88t49.62 120.38q49.62 49.5 120.5 49.5t120.38-49.62Zm-200-41.12q-32.5-32.73-32.5-79.5 0-46.76 32.74-79.26 32.73-32.5 79.5-32.5 46.76 0 79.26 32.74 32.5 32.73 32.5 79.5 0 46.76-32.74 79.26-32.73 32.5-79.5 32.5-46.76 0-79.26-32.74ZM234.5-276Q124-352 57-470q-4-7.13-6-14.65-2-7.52-2-15.43 0-7.92 2-15.38 2-7.47 6-14.54 67-118 177.5-194T480-800q135 0 245.5 76T903-530q4 7.12 6 14.65 2 7.52 2 15.43 0 7.92-2 15.38-2 7.47-6 14.54-67 118-177.5 194T480-200q-135 0-245.5-76Z","visibility_off":"M794-86 648-229q-41 15-83 22t-85 7q-136 0-247-75.5T56-471q-4-7-5.5-14T49-500q0-8 1.5-15t5.5-14q26-46 56-89t70-78L77-801q-9-9-9-21t9-21q9-9 21.5-9t21.5 9l716 716q8 8 8 19.5T836-87q-8 10-20.5 10T794-86ZM480-330q14 0 28.5-2t28.5-8L320-557q-5 14-7.5 28.5T310-500q0 71 49.5 120.5T480-330Zm5-470q135 0 245.5 76T905-528q4 7 5.5 13.5T912-500q0 8-1.5 14.5T905-472q-24 45-53.5 86.5T784-311q-11 10-25 9t-25-12l-93-93q-5-5-6-12.5t2-14.5q7-16 10-32.5t3-33.5q0-71-49.5-120.5T480-670q-17 0-33.5 3T414-657q-7 3-14.5 2t-12.5-6l-59-60q-14-14-10-33.5t23-25.5q35-11 71.5-15.5T485-800Zm72 219q20 20 28.5 46.5T589-480q-1 5-6 7.5t-10-2.5L455-593q-4-4-2.5-9.5t6.5-7.5q26-5 52 2.5t46 26.5Z","restart":"M418-126q-111-21-184.5-109T160-439q0-71 30-134t85-107q8-6 19-5.5t19 8.5q10 10 9 23t-13 23q-42 35-65.5 85.5T220-439q0 94 58 163.5T425-186q11 2 18.5 11t7.5 20q0 14-10 22.5t-23 6.5Zm126 0q-13 2-23-6.5T511-155q0-11 7.5-20t18.5-11q90-20 147-89.5T741-439q0-109-75.5-184.5T481-699h-20l39 39q8 8 8 21t-8 21q-9 9-22 9t-21-9l-91-90q-5-5-7-10t-2-11q0-6 2-11t7-10l91-91q8-8 21-8t22 8q8 9 8 22t-8 21l-39 39h20q134 0 227 93.5T801-439q0 116-73 204T544-126Z","router":"M180-120q-24 0-42-18t-18-42v-204q0-24 18-42t42-18h436v-146q0-13 8.5-21.5T646-620q13 0 21.5 8.5T676-590v146h104q24 0 42 18t18 42v204q0 24-18 42t-42 18H180Zm132-132q12-12 12-30t-12-30q-12-12-30-12t-30 12q-12 12-12 30t12 30q12 12 30 12t30-12Zm148 0q12-12 12-30t-12-30q-12-12-30-12t-30 12q-12 12-12 30t12 30q12 12 30 12t30-12Zm148 0q12-12 12-30t-12-30q-12-12-30-12t-30 12q-12 12-12 30t12 30q12 12 30 12t30-12Zm38-448q-15 0-29.5 4T589-684q-11 6-23 5t-20-9q-9-9-9-20.5t10-18.5q21-16 46-24.5t53-8.5q29 0 54 9t46 25q9 7 9 18.5t-8 19.5q-8 8-20.5 9t-23.5-5q-12-8-26.5-12t-30.5-4Zm-80.5-107Q529-794 503-773q-10 8-22.5 8t-21.5-9q-9-9-8.5-22t10.5-21q34-26 81.5-44.5T646-880q56 0 103.5 18.5T831-817q10 8 10.5 21t-8.5 22q-9 9-21.5 8.5T788-774q-26-20-62-33t-80-13q-44 0-80.5 13Z","lock":"M220-80q-24.75 0-42.37-17.63Q160-115.25 160-140v-434q0-24.75 17.63-42.38Q195.25-634 220-634h70v-96q0-78.85 55.61-134.42Q401.21-920 480.11-920q78.89 0 134.39 55.58Q670-808.85 670-730v96h70q24.75 0 42.38 17.62Q800-598.75 800-574v434q0 24.75-17.62 42.37Q764.75-80 740-80H220Zm314.5-222.03Q557-324.06 557-355q0-30-22.67-54.5t-54.5-24.5q-31.83 0-54.33 24.5t-22.5 55q0 30.5 22.67 52.5t54.5 22q31.83 0 54.33-22.03ZM350-634h260v-96q0-54.17-37.88-92.08-37.88-37.92-92-37.92T388-822.08q-38 37.91-38 92.08v96Z","dashboard":"M540-570q-12.75 0-21.37-8.63Q510-587.25 510-600v-210q0-12.75 8.63-21.38Q527.25-840 540-840h270q12.75 0 21.38 8.62Q840-822.75 840-810v210q0 12.75-8.62 21.37Q822.75-570 810-570H540ZM150-450q-12.75 0-21.37-8.63Q120-467.25 120-480v-330q0-12.75 8.63-21.38Q137.25-840 150-840h270q12.75 0 21.38 8.62Q450-822.75 450-810v330q0 12.75-8.62 21.37Q432.75-450 420-450H150Zm390 330q-12.75 0-21.37-8.63Q510-137.25 510-150v-330q0-12.75 8.63-21.38Q527.25-510 540-510h270q12.75 0 21.38 8.62Q840-492.75 840-480v330q0 12.75-8.62 21.37Q822.75-120 810-120H540Zm-390 0q-12.75 0-21.37-8.63Q120-137.25 120-150v-210q0-12.75 8.63-21.38Q137.25-390 150-390h270q12.75 0 21.38 8.62Q450-372.75 450-360v210q0 12.75-8.62 21.37Q432.75-120 420-120H150Z","relax":"M792-670q9 9 9 21t-9 21l-43 43q-9.07 9-21.53 9-12.47 0-21.34-9.05-9.13-9.06-8.63-21.5Q698-619 707-628l43-42q9-8 21-8.5t21 8.5ZM110-170q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32Q97.25-230 110-230h740q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H110Zm391.5-621.38q8.5 8.63 8.5 21.38v60q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63-8.5-8.62-8.5-21.37v-60q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62ZM169-672q9-9 21-9t21 9l44 44q9 9.07 9 21.53 0 12.47-9 21.86-9 8.61-21.5 8.11T212-586l-43-44q-8-9-8.5-21t8.5-21Zm31 352q0-117 81.5-198.5T480-600q117 0 198.5 81.5T760-320H200Z","light_mode":"M338.5-338.5Q280-397 280-480t58.5-141.5Q397-680 480-680t141.5 58.5Q680-563 680-480t-58.5 141.5Q563-280 480-280t-141.5-58.5ZM70-450q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32Q57.25-510 70-510h100q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H70Zm720 0q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h100q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H790ZM458.5-768.63Q450-777.25 450-790v-100q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v100q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63Zm0 720Q450-57.25 450-70v-100q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v100q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63ZM240-678l-57-56q-9-9-8.63-21.6.37-12.61 8.53-21.5 8.89-8.9 21.5-8.9 12.6 0 21.6 9l56 57q8 9 8 21t-8 20.5q-8 8.5-20.5 8.5t-21.5-8Zm494 495-56-57q-8-9-8-21.38 0-12.37 8.5-20.62 8.5-9 20.5-9t21 9l57 56q9 9 8.63 21.6-.37 12.61-8.53 21.5-8.89 8.9-21.5 8.9-12.6 0-21.6-9Zm-56-495q-9-9-9-21t9-21l56-57q9-9 21.6-8.63 12.61.37 21.5 8.53 8.9 8.89 8.9 21.5 0 12.6-9 21.6l-57 56q-8 8-20.36 8-12.37 0-21.64-8ZM182.9-182.9q-8.9-8.89-8.9-21.5 0-12.6 9-21.6l57-56q8.8-9 20.9-9 12.1 0 20.71 9 9.39 9 9.39 21t-9 21l-56 57q-9 9-21.6 8.63-12.61-.37-21.5-8.53Z","dark_mode":"M480-120q-150 0-255-105T120-480q0-135 79.5-229T408-830q20-5 34-1t22 15q8 10 7.5 25t-8.5 35q-9 23-14 47t-5 49q0 90 63 153t153 63q25 0 48.5-4.5T754-461q22-8 38-7t26 9q10 8 13 23t-2 36q-27 121-121 200.5T480-120Z","rainy":"M558-83q-11 5-23.5 1T517-97l-69-138q-5-11-1.5-23.5T461-276q11-5 23.5-1t17.5 15l69 138q5 11 1.5 23.5T558-83Zm240-1q-11 5-23.5 1T757-98l-69-138q-5-11-1.5-23.5T701-277q11-5 23.5-1t17.5 15l69 138q5 11 1.5 23.5T798-84Zm-480 0q-11 5-23.5 1.5T277-97l-69-138q-5-11-1-23.5t15-17.5q11-5 23.5-1.5T263-263l69 139q5 11 1 23t-15 17Zm-28-256q-87 0-148.5-61.5T80-550q0-79 56.5-141T277-759q32-56 84.5-88.5T480-880q91 0 152.5 57.5T708-680q79 4 125.5 53.5T880-510q0 70-49.5 120T710-340H290Z","thunderstorm":"M327-40q-10 0-15.5-8T309-65l27-75h-65q-4 0-6.5-3t-.5-7l41-115q2-7 7.5-11t13.5-4h61q8 0 12.5 6.5T401-259l-34 79h68q5 0 6.5 4t-1.5 8L346-47q-3 4-7 5.5T327-40Zm270-40q-10 0-15.5-8t-2.5-17l19-55h-67q-4 0-6.5-3t-.5-7l33-95q2-7 8-11t14-4h61q8 0 12.5 6.5T654-259l-26 59h66q5 0 7 4t-1 8L616-87q-1 1-19 7ZM290-340q-87 0-148.5-61.5T80-550q0-79 56.5-141T277-759q32-56 84.5-88.5T480-880q91 0 152.5 57.5T708-680q79 4 125.5 53.5T880-510q0 70-49.5 120T710-340H290Z","snowy":"M231.5-221.64q-11.5-11.64-11.5-28.5t11.64-28.36q11.64-11.5 28.5-11.5t28.36 11.64q11.5 11.64 11.5 28.5t-11.64 28.36q-11.64 11.5-28.5 11.5t-28.36-11.64Zm120 130q-11.5-11.64-11.5-28.5t11.64-28.36q11.64-11.5 28.5-11.5t28.36 11.64q11.5 11.64 11.5 28.5T408.36-91.5Q396.72-80 379.86-80T351.5-91.64Zm120-130q-11.5-11.64-11.5-28.5t11.64-28.36q11.64-11.5 28.5-11.5t28.36 11.64q11.5 11.64 11.5 28.5t-11.64 28.36q-11.64 11.5-28.5 11.5t-28.36-11.64Zm240 0q-11.5-11.64-11.5-28.5t11.64-28.36q11.64-11.5 28.5-11.5t28.36 11.64q11.5 11.64 11.5 28.5t-11.64 28.36q-11.64 11.5-28.5 11.5t-28.36-11.64Zm-120 130q-11.5-11.64-11.5-28.5t11.64-28.36q11.64-11.5 28.5-11.5t28.36 11.64q11.5 11.64 11.5 28.5T648.36-91.5Q636.72-80 619.86-80T591.5-91.64ZM290-380q-86.86 0-148.43-61.52Q80-503.04 80-589.83 80-669 136.5-731 193-793 277-799q32-56 84.5-88.5T480.42-920q90.58 0 152.08 57.5Q694-805 708-720q79 4 125.5 53.5T880-550.38Q880-480 830.42-430 780.83-380 710-380H290Z","foggy":"M720-205q-14 0-24.5-10.5T685-240q0-14 10.5-24.5T720-275q14 0 24.5 10.5T755-240q0 14-10.5 24.5T720-205ZM280-80q-14 0-24.5-10.5T245-115q0-14 10.5-24.5T280-150q14 0 24.5 10.5T315-115q0 14-10.5 24.5T280-80Zm-40-125q-14 0-24.5-10.5T205-240q0-14 10.5-24.5T240-275h360q14 0 24.5 10.5T635-240q0 14-10.5 24.5T600-205H240ZM400-80q-14 0-24.5-10.5T365-115q0-14 10.5-24.5T400-150h280q14 0 24.5 10.5T715-115q0 14-10.5 24.5T680-80H400ZM290-340q-87 0-148.5-61.5T80-550q0-79 56.5-141T277-759q32-56 84.5-88.5T480-880q91 0 152.5 57.5T708-680q79 4 125.5 53.5T880-510q0 70-49.5 120T710-340H290Z","partly_cloudy":"m749-169-63-63q-9-9-9-21.5t9-21.5q9-9 21.5-9t21.5 9l63 63q9 9 9 21.5t-9 21.5q-9 9-21.5 9t-21.5-9Zm-509-11q-58 0-99-41t-41-99q0-58 41-99t99-41q39 0 71.5 21t47.5 57l18 41h44q33 0 56 24t23 57q0 33-23.5 56.5T420-180H240Zm318-73q0-61-41-104.5T416-401q-20-56-68-89t-108-30q14-88 82.5-144T480-720q100 0 170 70t70 170q0 78-44.5 140T558-253Zm242-197q-13 0-21.5-8.5T770-480q0-13 8.5-21.5T800-510h90q13 0 21.5 8.5T920-480q0 13-8.5 21.5T890-450h-90ZM233-685l-64-64q-9-9-9-21t9-21q9-9 21-9t21 9l64 64q9 9 9 21t-9 21q-9 9-21 9t-21-9Zm452 0q-9-9-9-21.5t9-21.5l63-63q9-9 21.5-9t21.5 9q9 9 9 21t-9 21l-64 64q-9 9-21 9t-21-9Zm-226.5-93.5Q450-787 450-800v-90q0-13 8.5-21.5T480-920q13 0 21.5 8.5T510-890v90q0 13-8.5 21.5T480-770q-13 0-21.5-8.5Z","cast":"M881-220q0 24.75-17.62 42.37Q845.75-160 821-160H626q-10.71 0-17.97-8.1-7.27-8.1-8.03-18.9-4-96-41-181t-98.57-151.13q-61.58-66.14-143.5-108.5Q235-670 140-680q-25-3-42-19.9-17-16.89-17-42 0-25.1 17.62-41.6T141-800h680q24.75 0 42.38 17.62Q881-764.75 881-740v520Zm-570.47 60q-11.73 0-20.53-7.33T279-187q-9-69-56.5-117.5T107-362q-11-2-18.5-11.05T81-393.69Q81-406 88.5-415q7.5-9 18.5-8 93 9 158 75.5T340-188q2 11.79-7.5 19.89Q323-160 310.53-160ZM471-160q-12 0-21-8t-10-20q-11-134-103.5-229T111-523q-13-1-21.5-10.05-8.5-9.06-8.5-21.13Q81-567 91.5-575.5T116-583q154.76 12.84 263.38 123.42T500-193q1 14-7.62 23.5-8.63 9.5-21.38 9.5Zm-352.14 0Q102-160 90.5-171.64T79-200.14Q79-217 90.64-228.5t28.5-11.5q16.86 0 28.36 11.64t11.5 28.5q0 16.86-11.64 28.36t-28.5 11.5Z","edit":"M150-120q-13 0-21.5-8.5T120-150v-73q0-12 5-23.5t13-19.5l557-556q8-8 19-12.5t23-4.5q11 0 22 4.5t20 12.5l44 44q9 9 13 20t4 22q0 11-4.5 22.5T823-694L266-138q-8 8-19.5 13t-23.5 5h-73Zm589-577 40-40-41-41-40 40 41 41Z","arrow_up":"M450-686 223-459q-9 9-21 9t-21-9q-9-9-9-21t9-21l278-278q5-5 10-7t11-2q6 0 11 2t10 7l278 278q9 9 9 21t-9 21q-9 9-21 9t-21-9L510-686v496q0 13-8.5 21.5T480-160q-13 0-21.5-8.5T450-190v-496Z","arrow_down":"M450-274v-496q0-13 8.5-21.5T480-800q13 0 21.5 8.5T510-770v496l227-227q9-9 21-9t21 9q9 9 9 21t-9 21L501-181q-5 5-10 7t-11 2q-6 0-11-2t-10-7L181-459q-9-9-9-21t9-21q9-9 21-9t21 9l227 227Z","memory":"M377-407v-145q0-12.75 8.63-21.38Q394.25-582 407-582h145q12.75 0 21.38 8.62Q582-564.75 582-552v145q0 12.75-8.62 21.37Q564.75-377 552-377H407q-12.75 0-21.37-8.63Q377-394.25 377-407Zm-17 257v-50H260q-24 0-42-18t-18-42v-100h-50q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h50v-124h-50q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h50v-100q0-24 18-42t42-18h100v-46q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v46h124v-46q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v46h100q24 0 42 18t18 42v100h46q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5h-46v124h46q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5h-46v100q0 24-18 42t-42 18H604v50q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63-8.5-8.62-8.5-21.37v-50H420v50q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63-8.5-8.62-8.5-21.37Zm344-110v-444H260v444h444Z","restaurant":"M285-600v-250q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v250h65v-250q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v249.73q0 58.27-36.5 99.77Q397-459 345-448v338q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63Q285-97.25 285-110v-338q-52-11-88.5-52.5T160-600.27V-850q0-12.75 8.68-21.38 8.67-8.62 21.5-8.62 12.82 0 21.32 8.62 8.5 8.63 8.5 21.38v250h65Zm415 200h-85q-12.75 0-21.37-8.63Q585-417.25 585-430v-275q0-69 42.5-122t98.5-53q14 0 24 10.13T760-846v736q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63Q700-97.25 700-110v-290Z","coin":"M480-80q-82 0-155-31.5t-127.5-86Q143-252 111.5-325T80-480q0-83 31.5-156t86-127Q252-817 325-848.5T480-880q83 0 156 31.5T763-763q54 54 85.5 127T880-480q0 82-31.5 155T763-197.5q-54 54.5-127 86T480-80Zm18-121.5q8-8.5 8-19.5v-24q60-7 94.5-40.5T635-371q0-52-28.5-83T508-508q-63-21-86.5-41.5T398-603q0-31 22.5-48.5T482-669q24 0 43 9t33 27q7 8 17 11t19-2q11-5 14.5-16t-3.5-20q-17-24-41.5-38T508-715v-24q0-11-8-19t-19-8q-11 0-19.5 8t-8.5 19v24q-51 7-80.5 37T343-603q0 49 25.5 78t94.5 55q71 27 94 47t23 52q0 33-27 55.5T487-293q-33 0-60.5-16T384-354q-5-8-13.5-12.5T353-368q-13 5-17.5 15.5T338-331q20 33 47.5 53.5T451-247v27q0 11 8.5 19t19.5 8q11 0 19-8.5Z","pizza":"M480-840q97 0 187 32t167 89q12 9 18.5 21.95t6.5 26.67q0 8.38-2.5 16.84-2.5 8.45-7.5 16.54L530-156q-9 13.5-22.5 20.25T479.88-129q-14.12 0-27.5-6.5T430-156L111-637q-5.38-8.25-7.69-16.5Q101-661.75 101-670q0-13.85 6.5-26.92Q114-710 126-719q77-57 167-89t187-32Zm-71 258.94q16-16.06 16-39T408.94-659q-16.06-16-39-16T331-658.94q-16 16.06-16 39T331.06-581q16.06 16 39 16T409-581.06Zm110 215q16-16.06 16-39T518.94-444q-16.06-16-39-16T441-443.94q-16 16.06-16 39T441.06-366q16.06 16 39 16T519-366.06Z","star":"M480-269 294-157q-8 5-17 4.5t-16-5.5q-7-5-10.5-13t-1.5-18l49-212-164-143q-8-7-9.5-15.5t.5-16.5q2-8 9-13.5t17-6.5l217-19 84-200q4-9 12-13.5t16-4.5q8 0 16 4.5t12 13.5l84 200 217 19q10 1 17 6.5t9 13.5q2 8 .5 16.5T826-544L662-401l49 212q2 10-1.5 18T699-158q-7 5-16 5.5t-17-4.5L480-269Z","sd":"M220-80q-24 0-42-18t-18-42v-476q0-12.44 5-23.72T178-659l203-203q8-8 19.28-13 11.28-5 23.72-5h316q24 0 42 18t18 42v680q0 24-18 42t-42 18H220Zm214.5-456.63q8.5-8.62 8.5-21.37v-97q0-12.75-8.68-21.38-8.67-8.62-21.5-8.62-12.82 0-21.32 8.62-8.5 8.63-8.5 21.38v97q0 12.75 8.68 21.37 8.67 8.63 21.5 8.63 12.82 0 21.32-8.63Zm119 0q8.5-8.62 8.5-21.37v-97q0-12.75-8.68-21.38-8.67-8.62-21.5-8.62-12.82 0-21.32 8.62-8.5 8.63-8.5 21.38v97q0 12.75 8.68 21.37 8.67 8.63 21.5 8.63 12.82 0 21.32-8.63Zm119 0q8.5-8.62 8.5-21.37v-97q0-12.75-8.68-21.38-8.67-8.62-21.5-8.62-12.82 0-21.32 8.62-8.5 8.63-8.5 21.38v97q0 12.75 8.68 21.37 8.67 8.63 21.5 8.63 12.82 0 21.32-8.63Z","info":"M504.5-288.63q8.5-8.62 8.5-21.37v-180q0-12.75-8.68-21.38-8.67-8.62-21.5-8.62-12.82 0-21.32 8.62-8.5 8.63-8.5 21.38v180q0 12.75 8.68 21.37 8.67 8.63 21.5 8.63 12.82 0 21.32-8.63Zm-1-314.57q9.5-9.2 9.5-22.8 0-14.45-9.48-24.22-9.48-9.78-23.5-9.78t-23.52 9.78Q447-640.45 447-626q0 13.6 9.48 22.8 9.48 9.2 23.5 9.2t23.52-9.2ZM480.27-80q-82.74 0-155.5-31.5Q252-143 197.5-197.5t-86-127.34Q80-397.68 80-480.5t31.5-155.66Q143-709 197.5-763t127.34-85.5Q397.68-880 480.5-880t155.66 31.5Q709-817 763-763t85.5 127Q880-563 880-480.27q0 82.74-31.5 155.5Q817-252 763-197.68q-54 54.31-127 86Q563-80 480.27-80Z","history":"M477-120q-142 0-243.5-95.5T121-451q-1-12 7.5-21t21.5-9q12 0 20.5 8.5T181-451q11 115 95 193t201 78q127 0 215-89t88-216q0-124-89-209.5T477-780q-68 0-127.5 31T246-667h75q13 0 21.5 8.5T351-637q0 13-8.5 21.5T321-607H172q-13 0-21.5-8.5T142-637v-148q0-13 8.5-21.5T172-815q13 0 21.5 8.5T202-785v76q52-61 123.5-96T477-840q75 0 141 28t115.5 76.5Q783-687 811.5-622T840-482q0 75-28.5 141t-78 115Q684-177 618-148.5T477-120Zm34-374 115 113q9 9 9 21.5t-9 21.5q-9 9-21 9t-21-9L460-460q-5-5-7-10.5t-2-11.5v-171q0-13 8.5-21.5T481-683q13 0 21.5 8.5T511-653v159Z","queue_music":"M642.94-160q-47.94 0-81.44-33.56t-33.5-81.5q0-47.94 32.67-81.44Q593.33-390 640-390q15.97 0 30.48 3Q685-384 698-377v-308q0-14.88 10.35-24.94T734-720h111q14.88 0 24.94 10.29t10.06 25.5Q880-669 869.94-659T845-649h-87v375q0 47.5-33.56 80.75T642.94-160ZM150-320q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h246q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H150Zm0-170q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h413q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H150Zm0-170q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h413q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H150Z","album":"M480-316q70 0 120-47.5T650-480q0-71-49.5-120.5T480-650q-69 0-116.5 50T316-480q0 69 47.5 116.5T480-316Zm-28.5-135.5Q440-463 440-480t11.5-28.5Q463-520 480-520t28.5 11.5Q520-497 520-480t-11.5 28.5Q497-440 480-440t-28.5-11.5ZM480-80q-82 0-155-31.5t-127.5-86Q143-252 111.5-325T80-480q0-83 31.5-156t86-127Q252-817 325-848.5T480-880q83 0 156 31.5T763-763q54 54 85.5 127T880-480q0 82-31.5 155T763-197.5q-54 54.5-127 86T480-80Z","headphones":"M268-120h-88q-24 0-42-18t-18-42v-300q0-75 28.5-140.5t77-114q48.5-48.5 114-77T480-840q75 0 140.5 28.5t114 77q48.5 48.5 77 114T840-480v300q0 24-18 42t-42 18h-88q-25 0-42.5-17.5T632-180v-176q0-25 17.5-42.5T692-416h88v-64q0-125-87.5-212.5T480-780q-125 0-212.5 87.5T180-480v64h88q25 0 42.5 17.5T328-356v176q0 25-17.5 42.5T268-120Z","arrow_forward":"M686-450H190q-13 0-21.5-8.5T160-480q0-13 8.5-21.5T190-510h496L459-737q-9-9-9-21t9-21q9-9 21-9t21 9l278 278q5 5 7 10t2 11q0 6-2 11t-7 10L501-181q-9 9-21 9t-21-9q-9-9-9-21t9-21l227-227Z","brightness":"M346.16-160H220q-24.75 0-42.37-17.63Q160-195.25 160-220v-125.59L68-438q-9-9-13-19.81-4-10.82-4-22Q51-491 55-502q4-11 13-20l92-92.41V-740q0-24.75 17.63-42.38Q195.25-800 220-800h125.59L438-892q9-9 20.5-13t22.7-4q11.19 0 22.02 4.7 10.82 4.69 19.78 13.3l91 91h126q24.75 0 42.38 17.62Q800-764.75 800-740v125.59L892-522q9 9 13 19.81 4 10.82 4 22 0 11.19-4 22.19-4 11-13 20l-92 92.41V-220q0 24.75-17.62 42.37Q764.75-160 740-160H614l-91 90q-8.96 8.13-19.78 12.57Q492.39-53 481.2-53q-11.2 0-22.16-4.43Q448.07-61.87 439-70l-92.84-90ZM481-286q81 0 138-57.05 57-57.06 57-138Q676-562 618.96-619 561.92-676 481-676v390Z","timer_off":"M480-81q-74 0-139.5-28.5T226-187q-49-49-77.5-114.5T120-441q0-61 18.5-116T199-665L78-786q-9-9-9-21.5t9-21.5q9-9 21.5-9t21.5 9l709 709q9 9 9 21t-9 21q-9 9-21.5 9T787-78l-83-82q-48 38-103.5 58.5T480-81Zm-90-779q-13 0-21.5-8.5T360-890q0-13 8.5-21.5T390-920h180q13 0 21.5 8.5T600-890q0 13-8.5 21.5T570-860H390Zm358 573L510-525v-88q0-13-8.5-21.5T480-643q-13 0-21.5 8.5T450-613v28L325-710q-14-14-11-33t20-27q34-16 71.5-23.5T480-801q68 0 126.5 22.5T711-716l30-30q9-9 21-9t21 9q9 9 9 21t-9 21l-30 30q45 49 66 108.5T840-441q0 37-7.5 74T809-295q-8 17-27.5 19.5T748-287Z","hourglass":"M308-140h344v-127q0-72-50-121.5T480-438q-72 0-122 49.5T308-267v127Zm294-432q50-50 50-122v-126H308v126q0 72 50 122t122 50q72 0 122-50ZM190-80q-13 0-21.5-8.5T160-110q0-13 8.5-21.5T190-140h58v-127q0-71 40-129t106-84q-66-27-106-85t-40-129v-126h-58q-13 0-21.5-8.5T160-850q0-13 8.5-21.5T190-880h580q13 0 21.5 8.5T800-850q0 13-8.5 21.5T770-820h-58v126q0 71-40 129t-106 85q66 26 106 84t40 129v127h58q13 0 21.5 8.5T800-110q0 13-8.5 21.5T770-80H190Z","notifications":"M190-200q-13 0-21.5-8.5T160-230q0-13 8.5-21.5T190-260h50v-304q0-84 49.5-150.5T420-798v-22q0-25 17.5-42.5T480-880q25 0 42.5 17.5T540-820v22q81 17 130.5 83.5T720-564v304h50q13 0 21.5 8.5T800-230q0 13-8.5 21.5T770-200H190ZM480-80q-33 0-56.5-23.5T400-160h160q0 33-23.5 56.5T480-80Z","logout":"M180-120q-24 0-42-18t-18-42v-600q0-24 18-42t42-18h269q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H180v600h269q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H180Zm545-330H390q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h333l-81-81q-9-9-8.5-21t9.5-21q9-9 21.5-9t21.5 9l133 133q9 9 9 21t-9 21L687-326q-8.8 9-20.9 8.5-12.1-.5-21.49-9.5-8.61-9-8.61-21.5t9-21.5l80-80Z","login":"M511-120q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h269v-600H511q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h269q24 0 42 18t18 42v600q0 24-18 42t-42 18H511Zm-26-330H150q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h333l-81-81q-9-9-8.5-21t9.5-21q9-9 21.5-9t21.5 9l133 133q9 9 9 21t-9 21L447-326q-8.8 9-20.9 8.5-12.1-.5-21.49-9.5-8.61-9-8.61-21.5t9-21.5l80-80Z","key":"M188.5-388.5Q151-426 151-480t37.5-91.5Q226-609 280-609t91.5 37.5Q409-534 409-480t-37.5 91.5Q334-351 280-351t-91.5-37.5ZM280-240q81 0 142.5-46T503-407h32l50 50q5 5 10 7t11 2q6 0 11-2t10-7l63-63 63 63q5 5 10 7t11 2q6 0 11-2t10-7l104-104q5-5 7-10t2-11q0-6-2-11t-7-10l-43-43q-5-5-10-7t-11-2H503q-23-72-80.5-118.5T280-720q-100 0-170 70T40-480q0 100 70 170t170 70Z","link":"M280-280q-83 0-141.5-58.5T80-480q0-83 58.5-141.5T280-680h140q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H280q-58.33 0-99.17 40.76-40.83 40.77-40.83 99Q140-422 180.83-381q40.84 41 99.17 41h140q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H280Zm75-170q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h250q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H355Zm185 170q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h140q58.33 0 99.17-40.76 40.83-40.77 40.83-99Q820-538 779.17-579q-40.84-41-99.17-41H540q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h140q83 0 141.5 58.5T880-480q0 83-58.5 141.5T680-280H540Z","emoji_events":"M298-120v-60h152v-148q-54-11-96-46.5T296-463q-74-8-125-60t-51-125v-44q0-25 17.5-42.5T180-752h104v-88h392v88h104q25 0 42.5 17.5T840-692v44q0 73-51 125t-125 60q-16 53-58 88.5T510-328v148h152v60H298Zm-14-406v-166H180v44q0 45 29.5 78.5T284-526Zm392 0q45-10 74.5-43.5T780-648v-44H676v166Z","menu":"M150-240q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h660q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H150Zm0-210q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h660q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H150Zm0-210q-12.75 0-21.37-8.68-8.63-8.67-8.63-21.5 0-12.82 8.63-21.32 8.62-8.5 21.37-8.5h660q12.75 0 21.38 8.68 8.62 8.67 8.62 21.5 0 12.82-8.62 21.32-8.63 8.5-21.38 8.5H150Z","qr_code":"M520-120v-80h80v80h-80Zm-80-80v-200h80v200h-80Zm320-120v-160h80v160h-80Zm-80-160v-80h80v80h-80Zm-480 80v-80h80v80h-80Zm-80-80v-80h80v80h-80Zm360-280v-80h80v80h-80ZM170-650h140v-140H170v140Zm-50 20v-180q0-12.75 8.63-21.38Q137.25-840 150-840h180q12.75 0 21.38 8.62Q360-822.75 360-810v180q0 12.75-8.62 21.37Q342.75-600 330-600H150q-12.75 0-21.37-8.63Q120-617.25 120-630Zm50 460h140v-140H170v140Zm-50 20v-180q0-12.75 8.63-21.38Q137.25-360 150-360h180q12.75 0 21.38 8.62Q360-342.75 360-330v180q0 12.75-8.62 21.37Q342.75-120 330-120H150q-12.75 0-21.37-8.63Q120-137.25 120-150Zm530-500h140v-140H650v140Zm-50 20v-180q0-12.75 8.63-21.38Q617.25-840 630-840h180q12.75 0 21.38 8.62Q840-822.75 840-810v180q0 12.75-8.62 21.37Q822.75-600 810-600H630q-12.75 0-21.37-8.63Q600-617.25 600-630Zm80 510v-120h-80v-80h160v120h80v80H680ZM520-400v-80h160v80H520Zm-160 0v-80h-80v-80h240v80h-80v80h-80Zm40-200v-160h80v80h80v80H400Zm-190-90v-60h60v60h-60Zm0 480v-60h60v60h-60Zm480-480v-60h60v60h-60Z","recycling":"m383-618 74-121-59-98q-12-20-34.5-20T329-837l-83 137q-7 11-3.5 22.5T257-659l85 52q11 6 22.5 3t18.5-14Zm372 298-73-122q-7-11-3.5-23t14.5-18l86-50q11-6 23-3.5t18 13.5l49 82q11 17 12 38t-9 39q-10 20-29.5 32T800-320h-45ZM614-66 501-179q-9-9-9-21t9-21l113-113q7-7 16.5-3.5T640-324v44h190l-58 116q-11 20-30 32t-42 12h-60v44q0 10-9.5 13.5T614-66Zm-361-54q-20 0-36.5-10.5T192-158q-8-16-7.5-33.5T194-224l34-56h142q13 0 21.5 8.5T400-250v100q0 13-8.5 21.5T370-120H253Zm-99-114L89-364q-9-18-8.5-38.5T92-441l16-27-37-22q-8-5-7-15.5T75-518l155-39q12-3 22.5 3.5T266-535l39 156q2 10-6 15.5t-16 .5l-38-23-91 152Zm511-349-155-39q-10-2-11.5-12.5T506-650l38-22-125-208h141q21 0 39.5 10.5T629-841l52 87 37-23q8-5 16 1t6 16l-39 155q-3 12-13.5 18.5T665-583Z","electric_meter":"M360-110v-72q-106-37-173-129.5T120-522q0-75 28.5-140.5t77-114q48.5-48.5 114-77T479-882q74 0 140 28.5t115 77q49 48.5 77.5 114T840-522q0 118-67.5 209.5T600-183v73q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63Q540-97.25 540-110v-57q-15 2-29.88 3.5-14.88 1.5-31.24 1.5-14.88 0-29.88-1.5-15-1.5-29-3.5v57q0 12.75-8.68 21.37-8.67 8.63-21.5 8.63-12.82 0-21.32-8.63Q360-97.25 360-110Zm-10-500h260q12.75 0 21.38-8.68 8.62-8.67 8.62-21.5 0-12.82-8.62-21.32-8.63-8.5-21.38-8.5H350q-12.75 0-21.37 8.68-8.63 8.67-8.63 21.5 0 12.82 8.63 21.32 8.62 8.5 21.37 8.5Zm104 220-34 34q-10 9.96-10 22.98t9.97 23.02q9.96 10 23 10Q456-300 466-310l69-69q9-9 9-21t-9-21l-29-29 34-34q10-9.96 10-22.98T540.03-530q-9.96-10-23-10Q504-540 494-530l-69 69q-9 9-9 21t9 21l29 29Z","solar":"M150-820q-13 0-21.5-8.5T120-850q0-13 8.5-21.5T150-880h60q13 0 21.5 8.5T240-850q0 13-8.5 21.5T210-820h-60Zm-36 570-20 98q-5 28 12.5 50T153-80h297v-170H114Zm99-414 42-42q9-9 21-9t21 9q9 9 9 21.5t-9 21.5l-42 42q-9 9-21 9t-21-9q-9-9-9-21.5t9-21.5Zm-87 354h324v-170H209q-22 0-38 13.5T150-432l-24 122Zm324-240v-60q0-13 8.5-21.5T480-640q13 0 21.5 8.5T510-610v60q0 13-8.5 21.5T480-520q-13 0-21.5-8.5T450-550Zm60 470h297q29 0 46.5-22t12.5-50l-20-98H510v170Zm0-230h324l-24-122q-5-21-21-34.5T751-480H510v170Zm195-313-43-42q-9-9-9-21t9-21q9-9 21-8.5t21 8.5l43 42q9 9 9.5 21t-8.5 21q-9 9-21.5 9t-21.5-9Zm105-197h-60q-13 0-21.5-8.5T720-850q0-13 8.5-21.5T750-880h60q13 0 21.5 8.5T840-850q0 13-8.5 21.5T810-820Zm-443 79q-48-41-62-103-3-14 6.5-25t24.5-11h288q15 0 24.5 11t6.5 25q-14 62-62 103t-113 41q-65 0-113-41Z"};
const MI_EMOJI={"🏠":"home","💡":"lightbulb","📺":"tv","🧩":"apps","⚙️":"settings","🎵":"music","🧮":"calculate","📝":"notes","⏱️":"timer","🌅":"fireplace","🔥":"fireplace","🕒":"schedule","🎯":"scoreboard","🎲":"casino","🌦️":"rainy","🍅":"self_improvement","📏":"straighten","📊":"monitoring","🛋️":"weekend","🍽️":"dining","🍳":"kitchen","🛏️":"bed","🚿":"shower","💻":"computer","🚪":"door","🌿":"yard","⛅":"partly_cloudy","☁️":"cloud","🌧️":"rainy","☀️":"wb_sunny","🌙":"bedtime","🎬":"movie","🕯️":"relax","⛈️":"thunderstorm","❄️":"snowy","🌨️":"snowy","🌫️":"foggy","🌤️":"partly_cloudy","🌥️":"partly_cloudy","🌩️":"thunderstorm","🔊":"volume_up","📶":"wifi"};
function mi(name,size,color){size=size||20;const k=MI_EMOJI[name]||(MI_PATHS[name]?name:'apps');return '<svg class="mi" width="'+size+'" height="'+size+'" viewBox="0 -960 960 960" fill="'+(color||'currentColor')+'" style="vertical-align:middle;flex:none" aria-hidden="true"><path d="'+MI_PATHS[k]+'"/></svg>';}
document.getElementById('brand-ico').innerHTML = mi('tune', 22, 'var(--accent)');
const TABS = [
  ['dashboard',   'dashboard', 'Dashboard'],
  ['music',       'music',     'YT Music & Cast'],
  ['connections', 'wifi',      'Wi-Fi, Hue & TV'],
  ['settings',    'settings',  'All Settings'],
  ['notes',       'notes',     'Notes'],
  ['system',      'build',     'System & Backup'],
];

const PATH_TO_TAB = {
  '/': 'dashboard',
  '/music': 'music',
  '/connections': 'connections',
  '/settings': 'settings',
  '/notes': 'notes',
  '/system': 'system',
};

let activeTab = PATH_TO_TAB[location.pathname] || 'dashboard';
let S = null;
let selectedWifi = '';

function esc(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
}

let toastTimer = null;
function toast(msg) {
  if (!msg) return;
  const el = document.getElementById('toast');
  el.textContent = msg;
  el.style.display = 'block';
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.style.display = 'none'; }, 3200);
}

async function api(url, body = {}, method = 'POST') {
  const opts = { method: method || 'POST', headers: {} };
  if (opts.method !== 'GET' && opts.method !== 'HEAD') {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body ?? {});
  }
  const r = await fetch(url, opts);
  const data = await r.json();
  if (data && data.state) {
    S = data.state;
    applyAccent();
    render();
  }
  if (data && data.message) toast(data.message);
  return data;
}

async function refreshState() {
  S = await (await fetch('/api/state')).json();
  applyAccent();
  render();
}

function applyAccent() {
  if (S && S.settings && S.settings.accentHex) {
    document.documentElement.style.setProperty('--accent', S.settings.accentHex);
  }
}

function switchTab(id) {
  activeTab = id;
  history.replaceState(null, '', id === 'dashboard' ? '/' : '/' + id);
  render();
}

async function setSetting(section, key, value) {
  await api('/api/settings', { section, key, value });
  toast(`Saved ${key}`);
}

function renderTop() {
  const sys = S.sysInfo || {};
  document.getElementById('top-pills').innerHTML = `
    <span class="pill">Battery <b>${S.batteryCharging ? mi('bolt',14,'#facc15') : ''}${S.batteryPct}%</b></span>
    <span class="pill">RAM <b>${sys.memUsedMb || 0}/${sys.memTotalMb || 512}M</b></span>
    <span class="pill">Swap <b>${sys.swapUsedMb || 0}/${sys.swapTotalMb || 0}M</b></span>
    <span class="pill">Hue <b style="color:${S.hueConnected ? 'var(--ok)' : 'var(--danger)'}">${S.hueConnected ? 'OK' : 'Off'}</b></span>
    <span class="pill">TV <b style="color:${S.tvConnected ? 'var(--accent)' : 'var(--muted)'}">${S.tvConnected ? 'OK' : 'Off'}</b></span>
  `;
  document.getElementById('nav-bar').innerHTML = TABS.map(([id, ico, lbl]) =>
    `<button class="${activeTab === id ? 'active' : ''}" onclick="switchTab('${id}')">${mi(ico, 18)}<span>${lbl}</span></button>`
  ).join('');
}

function renderDashboard() {
  const sys = S.sysInfo || {};
  const m = S.media || {};
  const wp = S.wallpaper || {};
  const rooms = S.rooms || [];
  const lights = S.lights || [];
  const en = S.energy || {};
  const p1 = en.p1 || {};
  const pr = en.prices || {};
  const af = S.afval || {};
  return `
    <div class="grid">
      <div class="card">
        <h2><span>${mi('monitoring',20,'var(--accent)')} Remote Telemetry</span> <button class="btn sm" onclick="api('/api/system/action',{action:'refresh_sys'})">${mi('refresh',16)} Refresh</button></h2>
        <div class="stat-grid">
          <div class="stat"><div class="k">CPU Load</div><div class="v">${sys.cpuPct || 0}%</div></div>
          <div class="stat"><div class="k">SoC Temp</div><div class="v">${sys.socTempC || 0} °C</div></div>
          <div class="stat"><div class="k">RAM</div><div class="v">${sys.memUsedMb || 0} / ${sys.memTotalMb || 512} MB</div></div>
          <div class="stat"><div class="k">Swap</div><div class="v">${sys.swapUsedMb || 0} / ${sys.swapTotalMb || 0} MB</div></div>
          <div class="stat"><div class="k">Battery (BQ27441)</div><div class="v">${S.batteryCharging ? mi('bolt',16,'#facc15') : ''}${S.batteryPct}% (${S.batteryMa} mA)</div></div>
          <div class="stat"><div class="k">Wi-Fi / IP</div><div class="v mono">${esc(sys.ipAddr || '127.0.0.1')}</div></div>
        </div>
      </div>

      <div class="card">
        <h2><span>${mi('cloud',20,'var(--accent)')} Daily Cloud Wallpaper</span></h2>
        <div class="sub">${esc(wp.title || 'Photo of the Day')} (${esc(wp.date || '')})</div>
        <div class="btn-group">
          <button class="btn primary sm" onclick="api('/api/wallpaper/refresh',{day_offset: ((${wp.dayOffset || 0} + 1) % 7)}).then(()=>toast('Wallpaper cycled'))">${mi('refresh',16)} Cycle Cloud Photo</button>
          <button class="btn sm" onclick="api('/api/system/action',{action:'haptic_buzz'}).then(()=>toast('Sent DRV2605 buzz'))">${mi('vibration',16)} Test Remote Haptic</button>
        </div>
        <h2 style="margin-top:16px"><span>${mi('music',20,'var(--accent)')} Active Media Player</span></h2>
        ${m.active ? `
          <div class="list-item">
            <div><div style="font-weight:700">${esc(m.title)}</div><div class="sub" style="margin:0">${esc(m.subtitle)}</div></div>
            <div class="btn-group">
              <button class="btn sm" onclick="api('/api/media',{action:'prev'})">${mi('skip_previous',18)}</button>
              <button class="btn primary sm" onclick="api('/api/media',{action:'play_pause'})">${mi(m.playing ? 'pause' : 'play',18)}</button>
              <button class="btn sm" onclick="api('/api/media',{action:'next'})">${mi('skip_next',18)}</button>
              <button class="btn danger sm" onclick="api('/api/media',{action:'stop'})">${mi('stop',18)}</button>
            </div>
          </div>
        ` : '<div class="sub">No active media playing (mini player on remote Home screen is hidden).</div>'}
      </div>

      <div class="card">
        <h2><span>${mi('electric_meter',20,'#f59e0b')} Live Energy &amp; HomeWizard P1</span>
          <button class="btn sm" onclick="api('/api/household/refresh',{})">${mi('refresh',15)} Sync</button>
        </h2>
        <div class="stat-grid">
          <div class="stat"><div class="k">HomeWizard P1</div><div class="v" style="color:${en.isSolarExport ? 'var(--ok)' : 'var(--text)'}">${p1.connected ? esc(en.powerLabel) : 'Not linked'}</div></div>
          <div class="stat"><div class="k">NL Power Now</div><div class="v">${pr.available ? ('€' + Number(pr.currentPriceEur || 0).toFixed(2)) : '—'}</div></div>
          <div class="stat"><div class="k">Cheapest Hour</div><div class="v" style="color:var(--ok)">${pr.cheapestHour ? (esc(pr.cheapestHour) + ' (€' + Number(pr.cheapestPriceEur || 0).toFixed(2) + ')') : '—'}</div></div>
          <div class="stat"><div class="k">Gas Meter</div><div class="v">${p1.connected ? (p1.gasM3 + ' m³') : '—'}</div></div>
        </div>
      </div>

      <div class="card">
        <h2><span>${mi('recycling',20,'#22c55e')} Afvalkalender (${esc(af.postcode || '7064GM')} ${esc(af.houseNumber || '13A')})</span></h2>
        <div class="sub">${af.reminderActive ? `<b style="color:${esc(af.reminderColor)}">${esc(af.reminderText)}</b>` : (af.nextSummary ? 'Next: ' + esc(af.nextSummary) : 'Oude IJsselstreek')}</div>
        ${(af.upcoming || []).slice(0, 4).map(u => `
          <div class="list-item">
            <span style="display:inline-flex;align-items:center;gap:8px"><span style="width:10px;height:10px;border-radius:50%;background:${esc(u.color)};display:inline-block"></span><b>${esc(u.label)}</b></span>
            <span class="sub" style="margin:0">${esc(u.dateLabel)} (${u.daysAway === 0 ? 'Today' : (u.daysAway === 1 ? 'Tomorrow' : 'in ' + u.daysAway + 'd')})</span>
          </div>
        `).join('')}
      </div>

      <div class="card" style="grid-column: 1 / -1;">
        <h2><span>${mi('lightbulb',20,'#fde68a')} All Individual Hue Lights (${lights.length})</span>
          <span class="btn-group">
            <button class="btn sm" onclick="api('/api/hue/macro',{name:'movie'})">${mi('movie',16)} Movie</button>
            <button class="btn sm" onclick="api('/api/hue/macro',{name:'bright'})">${mi('wb_sunny',16)} Bright</button>
            <button class="btn sm" onclick="api('/api/hue/macro',{name:'relax'})">${mi('relax',16)} Relax</button>
            <button class="btn danger sm" onclick="api('/api/hue/macro',{name:'all_off'})">${mi('bedtime',16)} All Off</button>
          </span>
        </h2>
        <div class="grid">
          ${lights.map(l => `
            <div class="stat">
              <div class="row" style="padding:0 0 6px;border:0">
                <div><b>${mi('lightbulb',18,l.on?l.colorHex:'var(--muted)')} ${esc(l.name)}</b><div class="sub" style="margin:0">${esc(l.roomName || 'Hue Light')}</div></div>
                <button class="switch ${l.on ? 'on' : ''}" onclick="api('/api/hue/light/toggle',{light_id:'${esc(l.id)}'})">${l.on ? l.brightness + '%' : 'OFF'}</button>
              </div>
              <input type="range" min="1" max="100" value="${l.brightness}" onchange="api('/api/hue/light/brightness',{light_id:'${esc(l.id)}',brightness:Number(this.value)})" />
            </div>
          `).join('')}
        </div>
      </div>

      <div class="card" style="grid-column: 1 / -1;">
        <h2><span>${mi('weekend',20,'#fde68a')} Philips Hue Rooms</span>
          <span class="btn-group">
            <button class="btn sm" onclick="api('/api/hue/macro',{name:'movie'})">${mi('movie',16)} Movie</button>
            <button class="btn sm" onclick="api('/api/hue/macro',{name:'bright'})">${mi('wb_sunny',16)} Bright</button>
            <button class="btn sm" onclick="api('/api/hue/macro',{name:'relax'})">${mi('relax',16)} Relax</button>
            <button class="btn danger sm" onclick="api('/api/hue/macro',{name:'all_off'})">${mi('bedtime',16)} All Off</button>
          </span>
        </h2>
        <div class="grid">
          ${rooms.map(r => `
            <div class="stat">
              <div class="row" style="padding:0 0 6px;border:0">
                <b>${mi(r.icon,20,r.on?'#fde68a':'var(--muted)')} ${esc(r.name)}</b>
                <button class="switch ${r.on ? 'on' : ''}" onclick="api('/api/hue/toggle',{grouped_light_id:'${esc(r.groupedLightId)}'})">${r.on ? r.brightness + '%' : 'OFF'}</button>
              </div>
              <input type="range" min="1" max="100" value="${r.brightness}" onchange="api('/api/hue/brightness',{grouped_light_id:'${esc(r.groupedLightId)}',brightness:Number(this.value)})" />
            </div>
          `).join('')}
        </div>
      </div>
    </div>
  `;
}

function renderMusic() {
  const m = S.music || {};
  return `
    <div class="grid">
      <div class="card">
        <h2><span>${mi('music',20,'#ef4444')} YouTube Music Account</span></h2>
        <div class="sub">${m.loggedIn
          ? `Signed in as <b style="color:var(--ok)">${esc(m.account)}</b> — Home feed, Liked Music, Playlists &amp; Likes synced.`
          : 'Paste your <span class="mono">music.youtube.com</span> browser <b>Cookie</b> header (DevTools → Network → <code>browse</code> request) or full <code>browser.json</code>.'}</div>
        <div style="display:flex;flex-direction:column;gap:8px">
          <input id="ytm-acct" type="text" placeholder="Account label (e.g. your email)" value="${esc(m.account || '')}" />
          <textarea id="ytm-cred" placeholder="Paste Cookie header or browser.json here..."></textarea>
          <div class="btn-group">
            <button class="btn primary" onclick="api('/api/music/login',{account:document.getElementById('ytm-acct').value,credential:document.getElementById('ytm-cred').value})">Save &amp; Sign In</button>
            ${m.loggedIn ? `<button class="btn danger" onclick="api('/api/music/logout',{})">Sign Out</button>` : ''}
          </div>
        </div>
      </div>

      <div class="card">
        <h2><span>${mi('cast',20,'var(--accent)')} Cast Targets (HEOS • Android TV • Bluetooth)</span></h2>
        <div class="sub">Active output: <b style="color:var(--text)">${esc(m.activeTargetLabel || 'None')}</b></div>
        <div class="input-row" style="margin-bottom:8px">
          <input id="heos-ip" type="text" placeholder="HEOS Soundbar IP (e.g. 192.168.2.50)" value="${esc(m.heosHost || '')}" />
          <button class="btn sm" onclick="api('/api/music/heos/discover',{})">Discover</button>
          <button class="btn primary sm" onclick="api('/api/music/heos/connect',{host:document.getElementById('heos-ip').value})">Connect</button>
        </div>
        <div class="btn-group" style="margin-bottom:10px">
          ${(m.heosPlayers || []).map(p => `<button class="chip ${m.activeTarget==='heos'&&m.heosPid===p.pid?'active':''}" onclick="api('/api/music/target',{target:'heos',device_id:'${p.pid}'})">${mi('speaker',15)} ${esc(p.name)}</button>`).join('')}
        </div>
        <div class="row">
          <label>Android TV / Google Cast</label>
          <button class="btn sm" onclick="api('/api/music/cast/discover',{})">Scan Cast</button>
        </div>
        <div class="btn-group" style="margin:6px 0 10px">
          ${(m.castDevices || []).map(c => `<button class="chip ${m.activeTarget==='cast'&&m.activeCastName===c.name?'active':''}" onclick="api('/api/music/target',{target:'cast',device_id:'${esc(c.name)}'})">${mi('tv',15)} ${esc(c.name)}</button>`).join('') || '<span class="sub" style="margin:0">Click Scan Cast to find your Android TV</span>'}
        </div>
        <div class="row">
          <label>Bluetooth Speakers (Pi Zero W)</label>
          <button class="btn sm" onclick="api('/api/music/bt/scan',{})">Scan BT</button>
        </div>
        <div class="btn-group" style="margin:6px 0 10px">
          ${(m.btDevices || []).map(b => `<button class="chip ${m.activeTarget==='bluetooth'&&m.btMac===b.mac?'active':''}" onclick="api('/api/music/bt/connect',{mac:'${esc(b.mac)}'})">${mi('headphones',15)} ${esc(b.name)}</button>`).join('') || '<span class="sub" style="margin:0">Click Scan BT to pair a speaker</span>'}
        </div>
        <div class="row">
          <label>Cast Volume (${m.volume || 40}%)</label>
          <input style="max-width:200px" type="range" min="0" max="100" value="${m.volume || 40}" onchange="api('/api/music/volume',{level:Number(this.value)})" />
        </div>
      </div>

      <div class="card" style="grid-column: 1 / -1;">
        <h2><span>${mi('search',20,'var(--accent)')} Search &amp; Cast Track</span></h2>
        <div class="input-row" style="margin-bottom:10px">
          <input id="ytm-q" type="text" placeholder="Search song, artist, or album..." onkeydown="if(event.key==='Enter') api('/api/music/search',{query:this.value})" />
          <button class="btn primary" onclick="api('/api/music/search',{query:document.getElementById('ytm-q').value})">Search</button>
        </div>
        ${(m.tracks || []).map(t => `
          <div class="list-item">
            <div><b>${esc(t.title)}</b> <span class="sub" style="margin-left:6px">${esc(t.artist)} ${t.duration ? '• ' + esc(t.duration) : ''}</span></div>
            <button class="btn primary sm" onclick="api('/api/music/play',{track_id:'${esc(t.id)}'})">${mi('cast',15)} Cast</button>
          </div>
        `).join('')}
      </div>
    </div>
  `;
}

function renderConnections() {
  const w = S.wifi || {};
  const rooms = S.rooms || [];
  const cfg = S.settings || {};
  return `
    <div class="grid">
      <div class="card">
        <h2><span>${mi('wifi',20,'var(--accent)')} Wi-Fi Networks (2.4 GHz nmcli)</span> <button class="btn sm" onclick="api('/api/wifi/scan').then(()=>toast('Wi-Fi scan finished'))">Scan</button></h2>
        <div class="sub">Connected: <b style="color:${w.connected ? 'var(--ok)' : 'var(--warn)'}">${esc(w.ssid || 'Not connected')}</b> (${w.signal || 0}%)</div>
        ${(w.networks || []).map(n => `
          <div class="list-item" style="cursor:pointer;border-color:${selectedWifi === n.ssid ? 'var(--accent)' : 'var(--border)'}" onclick="selectedWifi='${esc(n.ssid)}';render()">
            <div><b>${n.active ? '✓ ' : ''}${esc(n.ssid)}</b> <span class="sub">(${esc(n.security)})</span></div>
            <span class="mono" style="display:inline-flex;align-items:center;gap:4px">${mi('wifi',16)} ${n.signal}%</span>
          </div>
        `).join('')}
        ${selectedWifi ? `
          <div style="display:flex;gap:8px;margin-top:8px">
            <input id="wifi-pwd" type="password" placeholder="Password for ${esc(selectedWifi)}" />
            <button class="btn primary" onclick="api('/api/wifi/connect',{ssid:selectedWifi,password:document.getElementById('wifi-pwd').value})">Join</button>
          </div>
        ` : ''}
      </div>

      <div class="card">
        <h2><span>${mi('lightbulb',20,'#fde68a')} Philips Hue Bridge (CLIP v2)</span></h2>
        <div class="sub">Status: <b style="color:${S.hueConnected ? 'var(--ok)' : 'var(--danger)'}">${S.hueConnected ? 'Connected' : 'Disconnected'}</b></div>
        <div style="display:flex;gap:8px;margin-bottom:10px">
          <input id="hue-ip" type="text" placeholder="Bridge IP (e.g. 192.168.1.42)" value="${esc(S.hueBridgeIp || '')}" />
          <button class="btn" onclick="api('/api/hue/discover').then(d=>toast(d.ip?('Found Hue: '+d.ip):'Bridge not auto-found'))">Discover</button>
          <button class="btn primary" onclick="api('/api/hue/pair',{bridge_ip:document.getElementById('hue-ip').value})">Pair (Link Btn)</button>
        </div>
        <div class="sub">Primary Hue Room (controlled by physical Channel Rocker &amp; Movie Mode):</div>
        <div class="btn-group">
          ${rooms.map(r => `<button class="chip ${cfg.primaryRoomName === r.name ? 'active' : ''}" onclick="setSetting('hue','primary_room_name','${esc(r.name)}')">${esc(r.name)}</button>`).join('')}
        </div>
      </div>

      <div class="card">
        <h2><span>${mi('tv',20,'var(--accent)')} Android TV (Remote Protocol v2)</span></h2>
        <div class="sub">Status: <b style="color:${S.tvConnected ? 'var(--ok)' : 'var(--muted)'}">${S.tvConnected ? 'Connected' : 'Disconnected'}</b> (${esc(S.tvName || 'Android TV')})</div>
        <div style="display:flex;gap:8px;margin-bottom:8px">
          <input id="tv-ip" type="text" placeholder="TV IP (e.g. 192.168.1.88)" value="${esc(S.tvHost || '')}" />
          <button class="btn" onclick="api('/api/tv/discover').then(d=>toast(d.ip?('Found TV: '+d.ip):'TV not auto-found'))">Discover</button>
          <button class="btn primary" onclick="api('/api/tv/pair/start',{host:document.getElementById('tv-ip').value})">Start PIN</button>
        </div>
        <div style="display:flex;gap:8px">
          <input id="tv-pin" type="text" placeholder="6-digit PIN shown on TV" />
          <button class="btn ok" onclick="api('/api/tv/pair/finish',{pin:document.getElementById('tv-pin').value})">Verify PIN</button>
        </div>
      </div>
    </div>
  `;
}

const PHYSICAL_BUTTONS = [
  ['DPAD_UP',      'D-Pad Up'],
  ['DPAD_DOWN',    'D-Pad Down'],
  ['DPAD_LEFT',    'D-Pad Left'],
  ['DPAD_RIGHT',   'D-Pad Right'],
  ['DPAD_MIDDLE',  'D-Pad Center'],
  ['TOP_LEFT',     'Top Left (Back)'],
  ['TOP_RIGHT',    'Top Right (Home / Power)'],
  ['VOLUME_UP',    'Volume Up'],
  ['VOLUME_DOWN',  'Volume Down'],
  ['CHANNEL_UP',   'Channel / Dim Up'],
  ['CHANNEL_DOWN', 'Channel / Dim Down'],
  ['BOTTOM_LEFT',  'Bottom Left (Play/Pause)'],
  ['BOTTOM_RIGHT', 'Bottom Right (Mute)'],
];

function buildButtonActionOptions(selected) {
  const groups = [
    ['Macros', [
      ['macro:movie',   'Macro: Movie Mode'],
      ['macro:bright',  'Macro: Bright All'],
      ['macro:relax',   'Macro: Relax'],
      ['macro:all_off', 'Macro: All Off'],
    ]],
    ['Individual Hue Lights', (S.lights || []).map(l => ['light_toggle:' + l.id, 'Toggle Light: ' + l.name + (l.roomName ? ' (' + l.roomName + ')' : '')])],
    ['Hue Rooms', (S.rooms || []).flatMap(r => [
      ['room_toggle:' + r.groupedLightId,   'Toggle Room: ' + r.name],
      ['room_dim_up:' + r.groupedLightId,   'Brighten Room: ' + r.name],
      ['room_dim_down:' + r.groupedLightId, 'Dim Room: ' + r.name],
    ])],
    ['Hue Scenes', (S.rooms || []).flatMap(r => (r.scenes || []).map(sc => ['scene:' + sc.id, 'Scene: ' + r.name + ' — ' + sc.name]))],
    ['Android TV Keys', [
      ['tv:POWER', 'TV: Power'], ['tv:HOME', 'TV: Home'], ['tv:BACK', 'TV: Back'],
      ['tv:MUTE', 'TV: Mute'], ['tv:VOLUME_UP', 'TV: Vol +'], ['tv:VOLUME_DOWN', 'TV: Vol -'],
      ['tv:MEDIA_PLAY_PAUSE', 'TV: Play / Pause'], ['tv:MEDIA_NEXT', 'TV: Next'], ['tv:MEDIA_PREVIOUS', 'TV: Previous'],
      ['tv:DPAD_UP', 'TV: Up'], ['tv:DPAD_DOWN', 'TV: Down'], ['tv:DPAD_LEFT', 'TV: Left'], ['tv:DPAD_RIGHT', 'TV: Right'], ['tv:DPAD_CENTER', 'TV: OK'],
    ]],
  ];
  let html = `<option value="" ${!selected ? 'selected' : ''}>Default / Context-Aware</option>`;
  for (const [label, opts] of groups) {
    if (!opts.length) continue;
    html += `<optgroup label="${esc(label)}">`;
    for (const [val, txt] of opts) {
      html += `<option value="${esc(val)}" ${selected === val ? 'selected' : ''}>${esc(txt)}</option>`;
    }
    html += '</optgroup>';
  }
  return html;
}

function renderButtonRemapper(c) {
  const bmap = c.buttonMap || {};
  return `<div class="grid">` + PHYSICAL_BUTTONS.map(([id, lbl]) => {
    const cur = bmap[id] || {};
    return `
      <div class="stat">
        <div style="font-weight:700;margin-bottom:6px">${esc(lbl)}</div>
        <div style="display:flex;flex-direction:column;gap:6px">
          <label style="font-size:12px;color:var(--muted)">Short Press
            <select style="width:100%;margin-top:2px;background:#0c0f15;color:var(--text);border:1px solid var(--border);border-radius:8px;padding:6px 8px;font-size:12px"
              onchange="api('/api/buttons/map',{button:'${id}',press_type:'short',action:this.value}).then(()=>toast('Saved ${esc(lbl)} short press'))">
              ${buildButtonActionOptions(cur.short || '')}
            </select>
          </label>
          <label style="font-size:12px;color:var(--muted)">Long Press
            <select style="width:100%;margin-top:2px;background:#0c0f15;color:var(--text);border:1px solid var(--border);border-radius:8px;padding:6px 8px;font-size:12px"
              onchange="api('/api/buttons/map',{button:'${id}',press_type:'long',action:this.value}).then(()=>toast('Saved ${esc(lbl)} long press'))">
              ${buildButtonActionOptions(cur.long || '')}
            </select>
          </label>
        </div>
      </div>
    `;
  }).join('') + `</div>`;
}

function renderSettings() {
  const c = S.settings || {};
  const sw = (sec, key, val) => `<button class="switch ${val ? 'on' : ''}" onclick="setSetting('${sec}','${key}',${!val})">${val ? 'ON' : 'OFF'}</button>`;
  const accents = ['#38bdf8', '#f59e0b', '#34d399', '#a78bfa', '#fb7185', '#fb923c'];
  const cities = S.weatherCities || ['Doetinchem', 'Ede', 'Silvolde'];
  return `
    <div class="grid">
      <div class="card">
        <h2><span>${mi('wb_sunny',20,'var(--accent)')} Display, Sleep &amp; Power</span></h2>
        <div class="row"><label>Auto-Brightness (APDS-9960 ALS)</label>${sw('hardware','auto_brightness',c.autoBrightness)}</div>
        <div class="row">
          <label>Manual Brightness (${c.manualBrightness || 80}%)</label>
          <input style="max-width:190px" type="range" min="10" max="100" step="5" value="${c.manualBrightness || 80}" onchange="setSetting('hardware','manual_brightness',Number(this.value))" />
        </div>
        <div class="row">
          <label>Screen Sleep Timeout</label>
          <div class="btn-group">${[[15,'15s'],[25,'25s'],[60,'60s'],[120,'2m'],[0,'Never']].map(([v,l]) => `<button class="chip ${c.sleepTimeoutSec===v?'active':''}" onclick="setSetting('hardware','sleep_timeout_sec',${v})">${l}</button>`).join('')}</div>
        </div>
        <div class="row"><label>Proximity Hand-Wave Wake</label>${sw('hardware','proximity_wake',c.proximityWake)}</div>
        <div class="row"><label>Keep Awake on YIO Dock</label>${sw('hardware','keep_awake_on_dock',c.keepAwakeOnDock)}</div>
        <div class="row"><label>Always-On Display<div class="sub" style="margin:0">Show moving clock when idle on battery</div></label>${sw('hardware','always_on_clock',c.alwaysOnClock)}</div>
        <div class="row"><label>Always-On Display in Dock<div class="sub" style="margin:0">Show moving clock when idle in charger dock</div></label>${sw('hardware','dock_standby_clock',c.dockStandbyClock)}</div>
        <div class="row">
          <label>Low Battery Alert</label>
          <div class="btn-group">${[10,15,20].map(v => `<button class="chip ${c.lowBatteryPct===v?'active':''}" onclick="setSetting('hardware','low_battery_pct',${v})">${v}%</button>`).join('')}</div>
        </div>
      </div>

      <div class="card">
        <h2><span>${mi('gamepad',20,'var(--accent)')} Physical Buttons &amp; Haptics</span></h2>
        <div class="row"><label>Haptic Feedback (DRV2605)</label>${sw('hardware','haptics_enabled',c.hapticsEnabled)}</div>
        <div class="row">
          <label>Haptic Strength</label>
          <div class="btn-group">${[['soft','Soft'],['medium','Medium'],['strong','Strong']].map(([v,l]) => `<button class="chip ${c.hapticStrength===v?'active':''}" onclick="setSetting('hardware','haptic_strength','${v}')">${l}</button>`).join('')}</div>
        </div>
        <div class="row">
          <label>Long-Press Threshold</label>
          <div class="btn-group">${[300,500,800].map(v => `<button class="chip ${c.longPressMs===v?'active':''}" onclick="setSetting('hardware','long_press_ms',${v})">${v}ms</button>`).join('')}</div>
        </div>
        <div class="row">
          <label>Channel Rocker (+/-)</label>
          <div class="btn-group">${[['hue_dim','Dim Hue'],['tv_channel','TV Ch'],['tv_volume','TV Vol']].map(([v,l]) => `<button class="chip ${c.channelRockerAction===v?'active':''}" onclick="setSetting('hardware','channel_rocker_action','${v}')">${l}</button>`).join('')}</div>
        </div>
        <div class="row">
          <label>Hold Mute Shortcut</label>
          <div class="btn-group">${[['toggle_room','Toggle Room'],['movie_mode','Movie Mode'],['all_off','All Off']].map(([v,l]) => `<button class="chip ${c.holdMuteAction===v?'active':''}" onclick="setSetting('hardware','hold_mute_action','${v}')">${l}</button>`).join('')}</div>
        </div>
        <div class="row"><label>Context-Aware Standby<div class="sub" style="margin:0">When TV is off, Vol/D-pad dims Hue</div></label>${sw('hardware','context_aware_buttons',c.contextAwareButtons)}</div>
      </div>

      <div class="card">
        <h2><span>${mi('palette',20,'var(--accent)')} Appearance, Clock &amp; Weather</span></h2>
        <div class="row">
          <label>Accent Color</label>
          <div class="btn-group">${accents.map(hex => `<button class="swatch ${c.accentHex===hex?'active':''}" style="background:${hex}" onclick="setSetting('ui','accent_hex','${hex}')"></button>`).join('')}</div>
        </div>
        <div class="row">
          <label>Default Start Tab</label>
          <div class="btn-group">${[[0,'home','Home'],[1,'lightbulb','Lights'],[2,'tv','TV'],[3,'music','Music']].map(([v,ic,l]) => `<button class="chip ${c.defaultTab===v?'active':''}" onclick="setSetting('ui','default_tab',${v})">${mi(ic,16)} ${l}</button>`).join('')}</div>
        </div>
        <div class="row"><label>Daily Cloud Wallpaper</label>${sw('ui','daily_wallpaper',c.dailyWallpaper)}</div>
        <div class="row"><label>24-Hour Clock</label>${sw('ui','clock_24h',c.clock24h)}</div>
        <div class="row">
          <label>Temperature Unit</label>
          <div class="btn-group">${['C','F'].map(u => `<button class="chip ${c.tempUnit===u?'active':''}" onclick="setSetting('ui','temp_unit','${u}')">°${u}</button>`).join('')}</div>
        </div>
        <div class="row">
          <label>Weather City (Open-Meteo)</label>
          <div class="btn-group">${cities.map(city => `<button class="chip ${c.weatherCity===city?'active':''}" onclick="setSetting('ui','weather_city','${esc(city)}')">${esc(city)}</button>`).join('')}</div>
        </div>
      </div>

      <div class="card" style="grid-column: 1 / -1;">
        <h2><span>${mi('gamepad',20,'var(--accent)')} Visual Button Remapper (All 13 Physical Buttons)</span>
          <button class="btn danger sm" onclick="api('/api/buttons/reset',{}).then(()=>toast('Button map reset'))">Reset All</button>
        </h2>
        <div class="sub">Override Short Press or Long Press for any physical button to trigger an individual Hue light, room, scene, macro, or Android TV key. Leave on "Default" to use built-in / context-aware behavior.</div>
        ${renderButtonRemapper(c)}
      </div>

      <div class="card">
        <h2><span>${mi('electric_meter',20,'#f59e0b')} HomeWizard P1, Afvalkalender &amp; Guest Wi-Fi QR</span></h2>
        <div class="sub">Configure your local P1 meter, Oude IJsselstreek address, and the Guest Wi-Fi QR shown in Apps &amp; Tools.</div>
        <div style="display:flex;flex-direction:column;gap:8px">
          <div class="input-row">
            <input id="p1-ip" type="text" placeholder="HomeWizard P1 IP (e.g. 192.168.2.40)" value="${esc(c.p1Host || '')}" />
            <button class="btn sm" onclick="api('/api/household/p1/discover',{})">Discover</button>
            <button class="btn primary sm" onclick="setSetting('household','p1_host',document.getElementById('p1-ip').value)">Save P1</button>
          </div>
          <div class="input-row">
            <input id="afval-pc" type="text" placeholder="Postcode (7064GM)" value="${esc(c.afvalPostcode || '7064GM')}" />
            <input id="afval-hn" type="text" placeholder="Huisnr (13A)" value="${esc(c.afvalHouseNumber || '13A')}" />
            <button class="btn primary sm" onclick="api('/api/settings',{updates:[{section:'household',key:'afval_postcode',value:document.getElementById('afval-pc').value},{section:'household',key:'afval_house_number',value:document.getElementById('afval-hn').value}]}).then(()=>toast('Saved Afvalkalender address'))">Save</button>
          </div>
          <div class="input-row">
            <input id="gw-ssid" type="text" placeholder="Guest Wi-Fi SSID (blank = current Wi-Fi)" value="${esc(c.guestWifiSsid || '')}" />
            <input id="gw-pwd" type="text" placeholder="Guest Wi-Fi Password" value="${esc(c.guestWifiPassword || '')}" />
            <select id="gw-sec" style="background:#0c0f15;color:var(--text);border:1px solid var(--border);border-radius:10px;padding:6px 8px;font-size:12px">
              <option value="WPA" ${(c.guestWifiSecurity || 'WPA') === 'WPA' ? 'selected' : ''}>WPA</option>
              <option value="nopass" ${c.guestWifiSecurity === 'nopass' ? 'selected' : ''}>Open</option>
            </select>
            <button class="btn primary sm" onclick="api('/api/settings',{updates:[{section:'household',key:'guest_wifi_ssid',value:document.getElementById('gw-ssid').value},{section:'household',key:'guest_wifi_password',value:document.getElementById('gw-pwd').value},{section:'household',key:'guest_wifi_security',value:document.getElementById('gw-sec').value}]}).then(()=>toast('Saved Guest Wi-Fi QR'))">Save QR</button>
          </div>
        </div>
      </div>

      <div class="card">
        <h2><span>${mi('touch',20,'var(--accent)')} Touchscreen &amp; Advanced Calibration</span></h2>
        <div class="sub">Saved in <span class="mono">config.json</span> for Goodix GT9271 evdev calibration.</div>
        <div style="display:flex;flex-direction:column;gap:8px">
          <label>Touch Input Device</label>
          <input id="touch-dev" type="text" value="${esc(S.touchDevice || '/dev/input/event0')}" />
          <label>Evdev Calibration Parameters</label>
          <input id="touch-par" type="text" value="${esc(S.touchParams || 'rotate=90:invertx')}" />
          <div class="btn-group">
            <button class="btn primary sm" onclick="api('/api/settings',{updates:[{section:'hardware',key:'touch_device',value:document.getElementById('touch-dev').value},{section:'hardware',key:'touch_params',value:document.getElementById('touch-par').value}]}).then(()=>toast('Saved touch calibration'))">Save Touch Config</button>
          </div>
        </div>
      </div>
    </div>
  `;
}

function renderNotes() {
  const notes = S.notes || [];
  return `
    <div class="card">
      <h2><span>${mi('notes',20,'#fbbf24')} Quick Notes &amp; Checklist</span>
        <button class="btn sm" onclick="api('/api/notes/clear-done',{}).then(()=>toast('Cleared completed notes'))">Clear Completed</button>
      </h2>
      <div class="sub">Synced live with the Notes shortcut on your YIO Remote Home page.</div>
      <div class="input-row" style="margin-bottom:12px">
        <input id="note-new" type="text" placeholder="Type a note and press Enter..." onkeydown="if(event.key==='Enter'){api('/api/notes',{text:this.value});this.value=''}" />
        <button class="btn primary" onclick="const i=document.getElementById('note-new');api('/api/notes',{text:i.value});i.value=''">Add</button>
      </div>
      ${notes.length ? notes.map(n => `
        <div class="list-item">
          <span class="${n.done ? 'done' : ''}" style="cursor:pointer;flex:1;display:inline-flex;align-items:center;gap:8px" onclick="api('/api/notes/${esc(n.id)}/toggle',{})">
            ${mi(n.done ? 'check_box' : 'check_box_blank', 20, n.done ? '#fbbf24' : 'var(--muted)')}
            <span>${esc(n.text)}</span>
          </span>
          <button class="btn danger sm" onclick="fetch('/api/notes/${esc(n.id)}',{method:'DELETE'}).then(refreshState)">${mi('close',16)}</button>
        </div>
      `).join('') : '<div class="sub">No notes yet.</div>'}
    </div>
  `;
}

function renderSystem() {
  return `
    <div class="grid">
      <div class="card">
        <h2><span>${mi('build',20,'var(--accent)')} System Actions</span></h2>
        <div class="sub">Manage the YIO Revival service running on your Raspberry Pi Zero W.</div>
        <div class="btn-group">
          <button class="btn primary" onclick="api('/api/system/action',{action:'update_github'}).then(()=>toast('Checking GitHub for updates...'))">${mi('download',16)} Update from GitHub</button>
          <button class="btn" onclick="api('/api/system/action',{action:'restart_app'}).then(()=>toast('Restarting YIO Revival...'))">${mi('restart',16)} Restart App</button>
          <button class="btn danger" onclick="if(confirm('Reboot Pi Zero W?')) api('/api/system/action',{action:'reboot_pi'}).then(()=>toast('Rebooting Pi...'))">⏻ Reboot Pi</button>
          <button class="btn danger" onclick="if(confirm('Reset preferences to defaults?')) api('/api/settings/reset',{}).then(()=>toast('Preferences reset'))">Reset Preferences</button>
        </div>
      </div>

      <div class="card">
        <h2><span>${mi('save',20,'var(--accent)')} Config Backup &amp; Restore</span></h2>
        <div class="sub">Export or restore <span class="mono">config.json</span> directly from your browser.</div>
        <div class="btn-group" style="margin-bottom:10px">
          <a class="btn primary" href="/api/config/export" download="yio-revival-config.json" style="text-decoration:none">⬇ Download Backup</a>
        </div>
        <textarea id="cfg-import" placeholder="Paste config.json here to restore..."></textarea>
        <div style="margin-top:8px">
          <button class="btn ok sm" onclick="importCfg()">${mi('upload',16)} Restore JSON</button>
        </div>
      </div>

      <div class="card" style="grid-column: 1 / -1;">
        <h2><span>${mi('info',20,'var(--accent)')} Live Settings Snapshot</span></h2>
        <pre class="mono" style="margin:0;overflow:auto;max-height:260px;background:#0e1117;padding:10px;border-radius:12px;border:1px solid var(--border)">${esc(JSON.stringify(S.settings || {}, null, 2))}</pre>
      </div>
    </div>
  `;
}

async function importCfg() {
  try {
    const obj = JSON.parse(document.getElementById('cfg-import').value);
    await api('/api/config/import', obj);
    toast('Configuration restored!');
  } catch (e) {
    toast('Invalid JSON: ' + e.message);
  }
}

function render() {
  if (!S) return;
  renderTop();
  const v = document.getElementById('view');
  if (activeTab === 'dashboard')        v.innerHTML = renderDashboard();
  else if (activeTab === 'music')       v.innerHTML = renderMusic();
  else if (activeTab === 'connections') v.innerHTML = renderConnections();
  else if (activeTab === 'settings')    v.innerHTML = renderSettings();
  else if (activeTab === 'notes')       v.innerHTML = renderNotes();
  else if (activeTab === 'system')      v.innerHTML = renderSystem();
}

refreshState();
setInterval(() => {
  if (!document.activeElement || !['INPUT','TEXTAREA'].includes(document.activeElement.tagName)) {
    refreshState();
  }
}, 5000);
</script>
</body>
</html>
"""
