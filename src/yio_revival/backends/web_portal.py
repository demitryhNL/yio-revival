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

        # --- YouTube Music & HEOS ---
        async def post_ytm_login(request):
            body = await request.json()
            ok, msg = await core.heos.login_ytmusic(
                str(body.get("account", "")),
                str(body.get("credential", "")),
            )
            core.status_message = msg
            core._notify_ui()
            return web.json_response({"ok": ok, "message": msg, "state": core.snapshot()})

        async def post_ytm_logout(_request):
            await core.heos.logout_ytmusic()
            core.status_message = "Signed out of YouTube Music"
            core._notify_ui()
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_ytm_search(request):
            body = await request.json()
            await core.heos.search_ytmusic(str(body.get("query", "")))
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_ytm_cast(request):
            body = await request.json()
            tid = str(body.get("track_id", ""))
            track = next((t for t in core.heos.state.search_results if t.get("id") == tid), None)
            if not track:
                return web.json_response({"ok": False, "message": "Track not found"}, status=404)
            ok, msg = await core.heos.cast_track(track)
            core.status_message = msg
            core._notify_ui()
            return web.json_response({"ok": ok, "message": msg, "state": core.snapshot()})

        async def post_ytm_playlist(request):
            body = await request.json()
            await core.heos.load_playlist(str(body.get("playlist_id", "")))
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_heos_discover(_request):
            ip = await core.heos.discover_heos()
            if ip:
                core.config.heos.host = ip
                await core.heos.refresh_players()
                core.config.heos.player_id = core.heos.state.active_pid
                core.config.heos.player_name = core.heos.state.active_player_name
                core.config.save(core.config_path)
            return web.json_response({"ok": bool(ip), "ip": ip or "", "state": core.snapshot()})

        async def post_heos_connect(request):
            body = await request.json()
            host = str(body.get("host", "")).strip()
            core.heos.state.host = host
            core.config.heos.host = host
            players = await core.heos.refresh_players()
            if players:
                core.config.heos.player_id = core.heos.state.active_pid
                core.config.heos.player_name = core.heos.state.active_player_name
                core.config.save(core.config_path)
            return web.json_response({"ok": bool(players), "state": core.snapshot()})

        async def post_heos_player(request):
            body = await request.json()
            await core.heos.select_player(int(body.get("pid", 0)))
            core.config.heos.player_id = core.heos.state.active_pid
            core.config.heos.player_name = core.heos.state.active_player_name
            core.config.save(core.config_path)
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_heos_volume(request):
            body = await request.json()
            await core.heos.set_volume(int(body.get("level", 35)))
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_media(request):
            body = await request.json()
            core.media_action(str(body.get("action", "")))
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

        # --- Apps Hide & Reorder ---
        async def post_apps_move(request):
            body = await request.json()
            core.move_app(str(body.get("id", "")), int(body.get("delta", 0)))
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_apps_toggle_hidden(request):
            body = await request.json()
            core.toggle_app_hidden(str(body.get("id", "")))
            return web.json_response({"ok": True, "state": core.snapshot()})

        async def post_apps_reset(_request):
            core.reset_app_layout()
            return web.json_response({"ok": True, "state": core.snapshot()})

        # --- Notes (backwards compatible with /api/notes) ---
        async def get_notes(_request):
            return web.json_response(core.notes.as_list())

        async def post_note(request):
            body = await request.json()
            core.notes.add(str(body.get("text", "")))
            return web.json_response(core.notes.as_list())

        async def toggle_note(request):
            core.notes.toggle(request.match_info["id"])
            return web.json_response(core.notes.as_list())

        async def delete_note(request):
            core.notes.delete(request.match_info["id"])
            return web.json_response(core.notes.as_list())

        async def clear_done_notes(_request):
            core.notes.clear_done()
            return web.json_response(core.notes.as_list())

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
        for route in ("/", "/ytmusic", "/connections", "/settings", "/apps", "/notes", "/system"):
            app.router.add_get(route, serve_spa)

        app.router.add_get("/api/state", get_state)
        app.router.add_post("/api/settings", post_settings)
        app.router.add_post("/api/settings/reset", post_settings_reset)
        app.router.add_get("/api/config/export", get_config_export)
        app.router.add_post("/api/config/import", post_config_import)

        app.router.add_post("/api/ytmusic/login", post_ytm_login)
        app.router.add_post("/api/ytmusic/logout", post_ytm_logout)
        app.router.add_post("/api/ytmusic/search", post_ytm_search)
        app.router.add_post("/api/ytmusic/cast", post_ytm_cast)
        app.router.add_post("/api/ytmusic/playlist", post_ytm_playlist)

        app.router.add_post("/api/heos/discover", post_heos_discover)
        app.router.add_post("/api/heos/connect", post_heos_connect)
        app.router.add_post("/api/heos/player", post_heos_player)
        app.router.add_post("/api/heos/volume", post_heos_volume)
        app.router.add_post("/api/media", post_media)

        app.router.add_post("/api/hue/discover", post_hue_discover)
        app.router.add_post("/api/hue/pair", post_hue_pair)
        app.router.add_post("/api/hue/toggle", post_hue_toggle)
        app.router.add_post("/api/hue/brightness", post_hue_brightness)
        app.router.add_post("/api/hue/macro", post_hue_macro)

        app.router.add_post("/api/tv/discover", post_tv_discover)
        app.router.add_post("/api/tv/pair/start", post_tv_pair_start)
        app.router.add_post("/api/tv/pair/finish", post_tv_pair_finish)
        app.router.add_post("/api/tv/key", post_tv_key)

        app.router.add_post("/api/wifi/scan", post_wifi_scan)
        app.router.add_post("/api/wifi/connect", post_wifi_connect)

        app.router.add_post("/api/apps/move", post_apps_move)
        app.router.add_post("/api/apps/toggle-hidden", post_apps_toggle_hidden)
        app.router.add_post("/api/apps/reset", post_apps_reset)

        app.router.add_get("/api/notes", get_notes)
        app.router.add_post("/api/notes", post_note)
        app.router.add_post("/api/notes/{id}/toggle", toggle_note)
        app.router.add_delete("/api/notes/{id}", delete_note)
        app.router.add_post("/api/notes/clear-done", clear_done_notes)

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
  nav button.active { background: var(--accent); color: #091018; border-color: var(--accent); }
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
      <div class="brand">🎛️ YIO Remote v1 <span class="mono" style="color:var(--muted);font-weight:400">Web Console</span></div>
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
const TABS = [
  ['dashboard',   '🏠 Dashboard'],
  ['ytmusic',     '🎵 YT Music & HEOS'],
  ['connections', '📶 Wi-Fi, Hue & TV'],
  ['settings',    '⚙️ All Settings'],
  ['apps',        '🧩 Apps Order'],
  ['notes',       '📝 Notes'],
  ['system',      '🛠️ System & Backup'],
];

const PATH_TO_TAB = {
  '/': 'dashboard',
  '/ytmusic': 'ytmusic',
  '/connections': 'connections',
  '/settings': 'settings',
  '/apps': 'apps',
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

async function api(url, body = null, method = null) {
  const opts = { method: method || (body !== null ? 'POST' : 'GET'), headers: {} };
  if (body !== null) {
    opts.headers['Content-Type'] = 'application/json';
    opts.body = JSON.stringify(body);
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
    <span class="pill">Battery <b>${S.batteryCharging ? '⚡ ' : ''}${S.batteryPct}%</b></span>
    <span class="pill">RAM <b>${sys.memUsedMb || 0}/${sys.memTotalMb || 512}M</b></span>
    <span class="pill">Swap <b>${sys.swapUsedMb || 0}/${sys.swapTotalMb || 0}M</b></span>
    <span class="pill">Hue <b style="color:${S.hueConnected ? 'var(--ok)' : 'var(--danger)'}">${S.hueConnected ? 'OK' : 'Off'}</b></span>
    <span class="pill">TV <b style="color:${S.tvConnected ? 'var(--accent)' : 'var(--muted)'}">${S.tvConnected ? 'OK' : 'Off'}</b></span>
  `;
  document.getElementById('nav-bar').innerHTML = TABS.map(([id, lbl]) =>
    `<button class="${activeTab === id ? 'active' : ''}" onclick="switchTab('${id}')">${lbl}</button>`
  ).join('');
}

function renderDashboard() {
  const sys = S.sysInfo || {};
  const m = S.media || {};
  const wp = S.wallpaper || {};
  const rooms = S.rooms || [];
  return `
    <div class="grid">
      <div class="card">
        <h2>📡 Remote Telemetry <button class="btn sm" onclick="api('/api/system/action',{action:'refresh_sys'})">↻ Refresh</button></h2>
        <div class="stat-grid">
          <div class="stat"><div class="k">CPU Load</div><div class="v">${sys.cpuPct || 0}%</div></div>
          <div class="stat"><div class="k">SoC Temp</div><div class="v">${sys.socTempC || 0} °C</div></div>
          <div class="stat"><div class="k">RAM</div><div class="v">${sys.memUsedMb || 0} / ${sys.memTotalMb || 512} MB</div></div>
          <div class="stat"><div class="k">Swap</div><div class="v">${sys.swapUsedMb || 0} / ${sys.swapTotalMb || 0} MB</div></div>
          <div class="stat"><div class="k">Battery (BQ27441)</div><div class="v">${S.batteryCharging ? '⚡ ' : ''}${S.batteryPct}% (${S.batteryMa} mA)</div></div>
          <div class="stat"><div class="k">Wi-Fi / IP</div><div class="v mono">${esc(sys.ipAddr || '127.0.0.1')}</div></div>
        </div>
      </div>

      <div class="card">
        <h2>☁️ Daily Cloud Wallpaper</h2>
        <div class="sub">${esc(wp.title || 'Photo of the Day')} (${esc(wp.date || '')})</div>
        <div class="btn-group">
          <button class="btn primary sm" onclick="api('/api/wallpaper/refresh',{day_offset: ((${wp.dayOffset || 0} + 1) % 7)}).then(()=>toast('Wallpaper cycled'))">↻ Cycle Cloud Photo</button>
          <button class="btn sm" onclick="api('/api/system/action',{action:'haptic_buzz'}).then(()=>toast('Sent DRV2605 buzz'))">📳 Test Remote Haptic</button>
        </div>
        <h2 style="margin-top:16px">🎛️ Active Media Player</h2>
        ${m.active ? `
          <div class="list-item">
            <div><div style="font-weight:700">${esc(m.title)}</div><div class="sub" style="margin:0">${esc(m.subtitle)}</div></div>
            <div class="btn-group">
              <button class="btn sm" onclick="api('/api/media',{action:'prev'})">⏮</button>
              <button class="btn primary sm" onclick="api('/api/media',{action:'play_pause'})">${m.playing ? '⏸' : '▶'}</button>
              <button class="btn sm" onclick="api('/api/media',{action:'next'})">⏭</button>
              <button class="btn danger sm" onclick="api('/api/media',{action:'stop'})">⏹</button>
            </div>
          </div>
        ` : '<div class="sub">No active media playing (mini player on remote Home screen is hidden).</div>'}
      </div>

      <div class="card" style="grid-column: 1 / -1;">
        <h2>💡 Philips Hue Quick Controls
          <span class="btn-group">
            <button class="btn sm" onclick="api('/api/hue/macro',{name:'movie'})">🎬 Movie</button>
            <button class="btn sm" onclick="api('/api/hue/macro',{name:'bright'})">☀️ Bright</button>
            <button class="btn sm" onclick="api('/api/hue/macro',{name:'relax'})">🌅 Relax</button>
            <button class="btn danger sm" onclick="api('/api/hue/macro',{name:'all_off'})">🌙 All Off</button>
          </span>
        </h2>
        <div class="grid">
          ${rooms.map(r => `
            <div class="stat">
              <div class="row" style="padding:0 0 6px;border:0">
                <b>${esc(r.icon)} ${esc(r.name)}</b>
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

function renderYtMusic() {
  const h = S.heos || {};
  return `
    <div class="grid">
      <div class="card">
        <h2>🎵 YouTube Music Account Login</h2>
        <div class="sub">
          ${h.loggedIn
            ? `Signed in as <b style="color:var(--ok)">${esc(h.account)}</b> — saved locally in <span class="mono">ytmusic_auth.json</span> (0600).`
            : 'Paste your <span class="mono">music.youtube.com</span> browser <b>Cookie</b> header (from F12 → Network → <code>browse</code> request) or <code>ytmusicapi</code> JSON to unlock your real Liked Music &amp; Playlists.'}
        </div>
        <div style="display:flex;flex-direction:column;gap:8px">
          <input id="ytm-acct" type="text" placeholder="Google email or @handle" value="${esc(h.account || '')}" />
          <textarea id="ytm-cred" placeholder="Paste Cookie header (SAPISID=...) or ytmusicapi JSON here"></textarea>
          <div class="btn-group">
            <button class="btn primary" onclick="api('/api/ytmusic/login',{account:document.getElementById('ytm-acct').value, credential:document.getElementById('ytm-cred').value})">Save &amp; Sign In</button>
            ${h.loggedIn ? `<button class="btn danger" onclick="api('/api/ytmusic/logout')">Sign Out</button>` : ''}
          </div>
        </div>
      </div>

      <div class="card">
        <h2>🔊 Denon / Marantz HEOS Speaker (TCP :1255)</h2>
        <div class="sub">Connected: <b style="color:${h.connected ? 'var(--ok)' : 'var(--warn)'}">${h.connected ? 'Yes' : 'No'}</b> • Active: <b>${esc(h.activePlayerName || 'None')}</b></div>
        <div style="display:flex;gap:8px;margin-bottom:10px">
          <input id="heos-ip" type="text" placeholder="HEOS Speaker IP (e.g. 192.168.1.95)" value="${esc(h.host || '')}" />
          <button class="btn" onclick="api('/api/heos/discover').then(d=>toast(d.ip?('Found HEOS: '+d.ip):'No HEOS found'))">Discover</button>
          <button class="btn primary" onclick="api('/api/heos/connect',{host:document.getElementById('heos-ip').value})">Connect</button>
        </div>
        <div class="btn-group" style="margin-bottom:10px">
          ${(h.players || []).map(p => `<button class="chip ${p.pid === h.activePid ? 'active' : ''}" onclick="api('/api/heos/player',{pid:${p.pid}})">🔊 ${esc(p.name)}</button>`).join('')}
        </div>
        <div class="row">
          <label>HEOS Volume (${h.volume || 0}%)</label>
          <input style="max-width:220px" type="range" min="0" max="100" value="${h.volume || 35}" onchange="api('/api/heos/volume',{level:Number(this.value)})" />
        </div>
      </div>

      <div class="card" style="grid-column: 1 / -1;">
        <h2>🔎 Search &amp; Cast to HEOS</h2>
        ${h.loggedIn && (h.playlists || []).length ? `
          <div class="btn-group" style="margin-bottom:10px">
            ${h.playlists.map(pl => `<button class="chip ${h.activePlaylist === pl.id ? 'active' : ''}" onclick="api('/api/ytmusic/playlist',{playlist_id:'${esc(pl.id)}'})">${esc(pl.name)}</button>`).join('')}
          </div>
        ` : ''}
        <div style="display:flex;gap:8px;margin-bottom:12px">
          <input id="ytm-q" type="text" placeholder="Search artist, song, or album..." onkeydown="if(event.key==='Enter') api('/api/ytmusic/search',{query:this.value})" />
          <button class="btn primary" onclick="api('/api/ytmusic/search',{query:document.getElementById('ytm-q').value})">Search</button>
        </div>
        ${(h.results || []).map(t => `
          <div class="list-item">
            <div><b>${esc(t.title)}</b><div class="sub" style="margin:0">${esc(t.artist)} • ${esc(t.duration || '')}</div></div>
            <button class="btn primary sm" onclick="api('/api/ytmusic/cast',{track_id:'${esc(t.id)}'})">▶ Cast to HEOS</button>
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
        <h2>📶 Wi-Fi Networks (2.4 GHz nmcli) <button class="btn sm" onclick="api('/api/wifi/scan').then(()=>toast('Wi-Fi scan finished'))">Scan</button></h2>
        <div class="sub">Connected: <b style="color:${w.connected ? 'var(--ok)' : 'var(--warn)'}">${esc(w.ssid || 'Not connected')}</b> (${w.signal || 0}%)</div>
        ${(w.networks || []).map(n => `
          <div class="list-item" style="cursor:pointer;border-color:${selectedWifi === n.ssid ? 'var(--accent)' : 'var(--border)'}" onclick="selectedWifi='${esc(n.ssid)}';render()">
            <div><b>${n.active ? '✓ ' : ''}${esc(n.ssid)}</b> <span class="sub">(${esc(n.security)})</span></div>
            <span class="mono">📶 ${n.signal}%</span>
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
        <h2>💡 Philips Hue Bridge (CLIP v2)</h2>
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
        <h2>📺 Android TV (Remote Protocol v2)</h2>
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

function renderSettings() {
  const c = S.settings || {};
  const sw = (sec, key, val) => `<button class="switch ${val ? 'on' : ''}" onclick="setSetting('${sec}','${key}',${!val})">${val ? 'ON' : 'OFF'}</button>`;
  const accents = ['#38bdf8', '#f59e0b', '#34d399', '#a78bfa', '#fb7185', '#fb923c'];
  const cities = S.weatherCities || ['Doetinchem', 'Ede', 'Silvolde'];
  return `
    <div class="grid">
      <div class="card">
        <h2>☀️ Display, Sleep &amp; Power</h2>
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
        <div class="row"><label>Auto Dock StandBy Clock</label>${sw('hardware','dock_standby_clock',c.dockStandbyClock)}</div>
        <div class="row">
          <label>Low Battery Alert</label>
          <div class="btn-group">${[10,15,20].map(v => `<button class="chip ${c.lowBatteryPct===v?'active':''}" onclick="setSetting('hardware','low_battery_pct',${v})">${v}%</button>`).join('')}</div>
        </div>
      </div>

      <div class="card">
        <h2>🎮 Physical Buttons &amp; Haptics</h2>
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
      </div>

      <div class="card">
        <h2>🎨 Appearance, Clock &amp; Weather</h2>
        <div class="row">
          <label>Accent Color</label>
          <div class="btn-group">${accents.map(hex => `<button class="swatch ${c.accentHex===hex?'active':''}" style="background:${hex}" onclick="setSetting('ui','accent_hex','${hex}')"></button>`).join('')}</div>
        </div>
        <div class="row">
          <label>Default Start Tab</label>
          <div class="btn-group">${[[0,'🏠 Home'],[1,'💡 Lights'],[2,'📺 TV'],[3,'🧩 Apps']].map(([v,l]) => `<button class="chip ${c.defaultTab===v?'active':''}" onclick="setSetting('ui','default_tab',${v})">${l}</button>`).join('')}</div>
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

      <div class="card">
        <h2>🖐️ Touchscreen &amp; Advanced Calibration</h2>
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

function renderApps() {
  const apps = S.localApps || [];
  return `
    <div class="card">
      <h2>🧩 Organize &amp; Hide Local Apps <button class="btn danger sm" onclick="api('/api/apps/reset').then(()=>toast('Apps order reset'))">Reset Order</button></h2>
      <div class="sub">Reorder or hide apps on your remote screen — changes apply immediately on the YIO Remote!</div>
      ${apps.map((a, idx) => `
        <div class="list-item" style="opacity:${a.hidden ? 0.5 : 1}">
          <div>
            <b>${esc(a.icon)} ${esc(a.name)}</b>
            <span class="sub" style="margin-left:6px">${esc(a.subtitle)} ${a.hidden ? '• (Hidden)' : ''}</span>
          </div>
          <div class="btn-group">
            <button class="btn sm" ${idx === 0 ? 'disabled' : ''} onclick="api('/api/apps/move',{id:'${esc(a.id)}',delta:-1})">▲</button>
            <button class="btn sm" ${idx === apps.length - 1 ? 'disabled' : ''} onclick="api('/api/apps/move',{id:'${esc(a.id)}',delta:1})">▼</button>
            <button class="btn sm ${a.hidden ? 'ok' : 'danger'}" onclick="api('/api/apps/toggle-hidden',{id:'${esc(a.id)}'})">${a.hidden ? 'Show' : 'Hide'}</button>
          </div>
        </div>
      `).join('')}
    </div>
  `;
}

function renderNotes() {
  const notes = S.notes || [];
  return `
    <div class="card">
      <h2>📝 Quick Notes &amp; Checklist <button class="btn sm" onclick="api('/api/notes/clear-done',{}).then(refreshState)">Clear Completed</button></h2>
      <div style="display:flex;gap:8px;margin-bottom:12px">
        <input id="new-note" type="text" placeholder="Add a note (syncs immediately to remote)..." onkeydown="if(event.key==='Enter') addNoteWeb()" />
        <button class="btn primary" onclick="addNoteWeb()">Add</button>
      </div>
      ${notes.length === 0 ? '<div class="sub">No notes yet.</div>' : notes.map(n => `
        <div class="list-item">
          <span class="${n.done ? 'done' : ''}" style="cursor:pointer;flex:1" onclick="fetch('/api/notes/${esc(n.id)}/toggle',{method:'POST'}).then(refreshState)">${n.done ? '☑' : '☐'} ${esc(n.text)}</span>
          <button class="btn danger sm" onclick="fetch('/api/notes/${esc(n.id)}',{method:'DELETE'}).then(refreshState)">✕</button>
        </div>
      `).join('')}
    </div>
  `;
}

async function addNoteWeb() {
  const el = document.getElementById('new-note');
  const txt = (el.value || '').trim();
  if (!txt) return;
  await fetch('/api/notes', { method: 'POST', headers: {'Content-Type':'application/json'}, body: JSON.stringify({ text: txt }) });
  el.value = '';
  refreshState();
}

function renderSystem() {
  return `
    <div class="grid">
      <div class="card">
        <h2>🛠️ System Actions</h2>
        <div class="sub">Manage the YIO Revival service running on your Raspberry Pi Zero W.</div>
        <div class="btn-group">
          <button class="btn" onclick="api('/api/system/action',{action:'restart_app'}).then(()=>toast('Restarting YIO Revival...'))">↻ Restart App</button>
          <button class="btn danger" onclick="if(confirm('Reboot Pi Zero W?')) api('/api/system/action',{action:'reboot_pi'}).then(()=>toast('Rebooting Pi...'))">⏻ Reboot Pi</button>
          <button class="btn danger" onclick="if(confirm('Reset preferences to defaults?')) api('/api/settings/reset',{}).then(()=>toast('Preferences reset'))">Reset Preferences</button>
        </div>
      </div>

      <div class="card">
        <h2>💾 Config Backup &amp; Restore</h2>
        <div class="sub">Export or restore <span class="mono">config.json</span> directly from your browser.</div>
        <div class="btn-group" style="margin-bottom:10px">
          <a class="btn primary" href="/api/config/export" download="yio-revival-config.json" style="text-decoration:none">⬇ Download Backup</a>
        </div>
        <textarea id="cfg-import" placeholder="Paste config.json here to restore..."></textarea>
        <div style="margin-top:8px">
          <button class="btn ok sm" onclick="importCfg()">⬆ Restore JSON</button>
        </div>
      </div>

      <div class="card" style="grid-column: 1 / -1;">
        <h2>📄 Live Settings Snapshot</h2>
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
  else if (activeTab === 'ytmusic')     v.innerHTML = renderYtMusic();
  else if (activeTab === 'connections') v.innerHTML = renderConnections();
  else if (activeTab === 'settings')    v.innerHTML = renderSettings();
  else if (activeTab === 'apps')        v.innerHTML = renderApps();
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
