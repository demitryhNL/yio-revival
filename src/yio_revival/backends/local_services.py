"""Local backend services powering on-device YIO Remote mini-apps.

Includes:
  - NotesStore + optional tiny local web UI (http://yio.local:8080/notes)
  - WeatherService using free Open-Meteo API (zero API key required)
  - SystemMonitor reading real Raspberry Pi Zero W CPU/RAM/temp/Wi-Fi telemetry
"""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger(__name__)


# =============================================================================
# NOTES STORE + LOCAL WEB EDITOR (http://yio.local:8080/notes)
# =============================================================================
@dataclass
class NoteItem:
    id: str
    text: str
    done: bool = False


class NotesStore:
    """Persistent JSON checklist with optional tiny aiohttp local web editor."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.items: list[NoteItem] = []
        self.on_changed: Callable[[], None] | None = None
        self._runner: Any = None
        self.load()

    def load(self) -> None:
        if self.path.exists():
            try:
                raw = json.loads(self.path.read_text(encoding="utf-8"))
                self.items = [
                    NoteItem(id=str(x["id"]), text=str(x["text"]), done=bool(x.get("done", False)))
                    for x in raw
                    if isinstance(x, dict) and "text" in x
                ]
                return
            except Exception:
                pass
        self.items = [
            NoteItem(id="n1", text="Flash spare SD card for YIO", done=False),
            NoteItem(id="n2", text="Pair Hue Bridge & Android TV", done=False),
            NoteItem(id="n3", text="Popcorn for movie night", done=True),
        ]

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps([asdict(i) for i in self.items], indent=2), encoding="utf-8")
        tmp.replace(self.path)

    def _notify(self) -> None:
        self.save()
        if self.on_changed:
            self.on_changed()

    def add(self, text: str) -> NoteItem | None:
        clean = text.strip()
        if not clean:
            return None
        item = NoteItem(id=uuid.uuid4().hex[:8], text=clean, done=False)
        self.items.insert(0, item)
        self._notify()
        return item

    def toggle(self, item_id: str) -> None:
        for item in self.items:
            if item.id == item_id:
                item.done = not item.done
                self._notify()
                return

    def delete(self, item_id: str) -> None:
        before = len(self.items)
        self.items = [i for i in self.items if i.id != item_id]
        if len(self.items) != before:
            self._notify()

    def clear_done(self) -> None:
        before = len(self.items)
        self.items = [i for i in self.items if not i.done]
        if len(self.items) != before:
            self._notify()

    def as_list(self) -> list[dict[str, Any]]:
        return [asdict(i) for i in self.items]

    async def start_web_editor(self, port: int = 8080) -> None:
        """Serve a tiny mobile-friendly web page at http://<pi-ip>:8080/notes."""
        try:
            from aiohttp import web
        except ImportError:
            log.info("aiohttp not installed; skipping Notes local web editor")
            return

        async def index(_request):
            html = """<!doctype html><html><head><meta charset=utf-8><meta name=viewport content="width=device-width,initial-scale=1">
<title>YIO Remote Notes</title><style>body{font-family:system-ui;background:#111318;color:#eef1f6;max-width:480px;margin:24px auto;padding:0 16px}
input{width:72%;padding:10px;border-radius:12px;border:1px solid #333;background:#1c202a;color:#fff}
button{padding:10px 14px;border-radius:12px;border:0;background:#38bdf8;color:#081018;font-weight:600;cursor:pointer}
li{display:flex;justify-content:space-between;align-items:center;padding:10px 12px;margin:8px 0;background:#1c202a;border-radius:14px}
.done{text-decoration:line-through;opacity:.5}</style></head><body><h2>YIO Remote Notes</h2>
<form id=f><input id=t placeholder="Add item..." required> <button>Add</button></form><ul id=l style="list-style:none;padding:0"></ul>
<script>async function load(){const d=await(await fetch('/api/notes')).json();l.innerHTML=d.map(i=>`<li class="${i.done?'done':''}"><span onclick="tog('${i.id}')" style="cursor:pointer;flex:1">${i.done?'☑':'☐'} ${i.text}</span><button style="background:#333;color:#fff;padding:4px 8px" onclick="del('${i.id}')">✕</button></li>`).join('')}
f.onsubmit=async e=>{e.preventDefault();await fetch('/api/notes',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text:t.value})});t.value='';load()};
async function tog(id){await fetch('/api/notes/'+id+'/toggle',{method:'POST'});load()}
async function del(id){await fetch('/api/notes/'+id,{method:'DELETE'});load()}load();</script></body></html>"""
            return web.Response(text=html, content_type="text/html")

        async def get_notes(_request):
            return web.json_response(self.as_list())

        async def post_note(request):
            body = await request.json()
            self.add(str(body.get("text", "")))
            return web.json_response(self.as_list())

        async def toggle_note(request):
            self.toggle(request.match_info["id"])
            return web.json_response(self.as_list())

        async def delete_note(request):
            self.delete(request.match_info["id"])
            return web.json_response(self.as_list())

        app = web.Application()
        app.router.add_get("/notes", index)
        app.router.add_get("/", index)
        app.router.add_get("/api/notes", get_notes)
        app.router.add_post("/api/notes", post_note)
        app.router.add_post("/api/notes/{id}/toggle", toggle_note)
        app.router.add_delete("/api/notes/{id}", delete_note)

        try:
            self._runner = web.AppRunner(app)
            await self._runner.setup()
            site = web.TCPSite(self._runner, "0.0.0.0", port)
            await site.start()
            log.info("Notes web editor live at http://0.0.0.0:%d/notes", port)
        except OSError as exc:
            log.warning("Could not bind Notes web editor on port %d: %s", port, exc)
            self._runner = None

    async def stop_web_editor(self) -> None:
        if self._runner:
            await self._runner.cleanup()
            self._runner = None


# =============================================================================
# WEATHER SERVICE (Open-Meteo — Free, Zero API Key)
# =============================================================================
WMO_WEATHER = {
    0: ("Clear", "wb_sunny"),
    1: ("Mainly Clear", "partly_cloudy"),
    2: ("Partly Cloudy", "partly_cloudy"),
    3: ("Overcast", "cloud"),
    45: ("Fog", "foggy"),
    48: ("Rime Fog", "foggy"),
    51: ("Light Drizzle", "rainy"),
    53: ("Drizzle", "rainy"),
    55: ("Dense Drizzle", "rainy"),
    61: ("Light Rain", "rainy"),
    63: ("Rain", "rainy"),
    65: ("Heavy Rain", "rainy"),
    71: ("Snow", "snowy"),
    80: ("Showers", "rainy"),
    95: ("Thunderstorm", "thunderstorm"),
}


class WeatherService:
    """Lightweight Open-Meteo + Buienradar weather fetcher with clean offline fallback."""

    def __init__(self, latitude: float = 51.9650, longitude: float = 6.2889, city: str = "Doetinchem", mock: bool = False) -> None:
        self.latitude = latitude
        self.longitude = longitude
        self.city = city
        self.mock = mock
        self.data: dict[str, Any] = {
            "city": city,
            "tempC": 7,
            "feelsC": 4,
            "highC": 9,
            "lowC": 3,
            "condition": "Partly Cloudy",
            "icon": "partly_cloudy",
            "rainChance": 25,
            "humidityPct": 78,
            "windKmh": 18,
            "windGustKmh": 29,
            "pressureHpa": 1014,
            "uvMax": 1.4,
            "sunrise": "08:42",
            "sunset": "16:29",
            "rainComing": False,
            "rainAlertText": "",
            "rainPeakMm": 0.0,
            "rainBars": [],
            "hourly": [
                {"hour": "Now", "temp": 7, "rain": 20, "icon": "partly_cloudy"},
                {"hour": "+1h", "temp": 7, "rain": 35, "icon": "rainy"},
                {"hour": "+2h", "temp": 6, "rain": 60, "icon": "rainy"},
                {"hour": "+3h", "temp": 6, "rain": 40, "icon": "rainy"},
                {"hour": "+4h", "temp": 5, "rain": 15, "icon": "cloud"},
                {"hour": "+5h", "temp": 5, "rain": 10, "icon": "cloud"},
            ],
            "daily": [
                {"day": "Today", "minC": 3, "maxC": 9, "rain": 40, "icon": "partly_cloudy"},
                {"day": "Wed",   "minC": 2, "maxC": 8, "rain": 65, "icon": "rainy"},
                {"day": "Thu",   "minC": 1, "maxC": 7, "rain": 20, "icon": "cloud"},
                {"day": "Fri",   "minC": 0, "maxC": 6, "rain": 10, "icon": "wb_sunny"},
                {"day": "Sat",   "minC": 2, "maxC": 8, "rain": 35, "icon": "partly_cloudy"},
            ],
        }

    @staticmethod
    def parse_buienradar_text(raw_text: str) -> dict[str, Any]:
        """Parse Buienradar 2-hour `RRR|HH:MM` (5-min step) forecast into alert + compact bar graph."""
        slots: list[tuple[int, str, float]] = []
        for idx, line in enumerate(raw_text.splitlines()):
            line = line.strip()
            if "|" not in line:
                continue
            val_s, time_s = line.split("|", 1)
            try:
                val = int(val_s.strip())
            except ValueError:
                continue
            mm_h = 0.0 if val <= 0 else round(10.0 ** ((val - 109.0) / 32.0), 2)
            slots.append((idx * 5, time_s.strip(), mm_h))

        # Downsample 24x5-min slots into 12x10-min bars for crisp 480px rendering
        bars: list[dict[str, Any]] = []
        for i in range(0, min(24, len(slots)), 2):
            chunk = slots[i : i + 2]
            peak = round(max(s[2] for s in chunk), 2)
            bars.append({"time": chunk[0][1], "mm": peak})

        rain_slots = [s for s in slots if s[2] >= 0.1]
        if not rain_slots:
            return {"rainComing": False, "rainAlertText": "", "rainPeakMm": 0.0, "rainBars": bars}

        first_min, first_time, first_mm = rain_slots[0]
        peak_mm = round(max(s[2] for s in rain_slots), 1)
        if first_min <= 5:
            label = f"Rain now • {first_mm:.1f} mm/h" if first_mm >= 0.3 else "Light rain now"
        else:
            label = f"Rain in {first_min} min ({first_time})"
        return {"rainComing": True, "rainAlertText": label, "rainPeakMm": peak_mm, "rainBars": bars}

    async def refresh(self) -> dict[str, Any]:
        if self.mock:
            return self.data
        try:
            from datetime import datetime
            import aiohttp

            om_url = (
                "https://api.open-meteo.com/v1/forecast"
                f"?latitude={self.latitude}&longitude={self.longitude}"
                "&current=temperature_2m,apparent_temperature,relative_humidity_2m,weather_code,wind_speed_10m,wind_gusts_10m,pressure_msl"
                "&hourly=temperature_2m,precipitation_probability,weather_code"
                "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset,uv_index_max"
                "&forecast_days=5&timezone=auto"
            )
            br_url = f"https://gpsgadget.buienradar.nl/data/raintext/?lat={self.latitude:.2f}&lon={self.longitude:.2f}"

            rain_info = {
                "rainComing": self.data.get("rainComing", False),
                "rainAlertText": self.data.get("rainAlertText", ""),
                "rainPeakMm": self.data.get("rainPeakMm", 0.0),
                "rainBars": self.data.get("rainBars", []),
            }

            async with aiohttp.ClientSession() as session:
                async with session.get(om_url, timeout=7) as resp:
                    if resp.status != 200:
                        return self.data
                    raw = await resp.json()

                try:
                    async with session.get(br_url, timeout=5) as br_resp:
                        if br_resp.status == 200:
                            rain_info = self.parse_buienradar_text(await br_resp.text())
                except Exception as exc:
                    log.debug("Buienradar 2h fetch skipped: %s", exc)

            cur = raw.get("current", {})
            wcode = int(cur.get("weather_code", 2))
            cond, icon = WMO_WEATHER.get(wcode, ("Cloudy", "cloud"))

            hourly = raw.get("hourly", {})
            times = hourly.get("time", [])
            temps = hourly.get("temperature_2m", [])
            rains = hourly.get("precipitation_probability", [])
            codes = hourly.get("weather_code", [])

            # Align hourly forecast to the current local hour instead of 00:00
            cur_hour_prefix = str(cur.get("time", ""))[:13]
            start_idx = 0
            if cur_hour_prefix:
                for i, t in enumerate(times):
                    if str(t)[:13] >= cur_hour_prefix:
                        start_idx = i
                        break

            slots = []
            end_idx = min(start_idx + 8, len(times), len(temps), len(rains), len(codes))
            for idx in range(start_idx, end_idx):
                _, hicon = WMO_WEATHER.get(int(codes[idx]), ("Cloudy", "cloud"))
                slots.append(
                    {
                        "hour": "Now" if idx == start_idx else str(times[idx])[-5:],
                        "temp": int(round(float(temps[idx]))),
                        "rain": int(rains[idx] or 0),
                        "icon": hicon,
                    }
                )

            daily = raw.get("daily", {})
            d_dates = daily.get("time", [])
            d_codes = daily.get("weather_code", [])
            d_max = daily.get("temperature_2m_max", [])
            d_min = daily.get("temperature_2m_min", [])
            d_rain = daily.get("precipitation_probability_max", [])
            d_rise = daily.get("sunrise", [])
            d_set = daily.get("sunset", [])
            d_uv = daily.get("uv_index_max", [])

            day_names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
            daily_slots = []
            for idx in range(min(5, len(d_dates), len(d_codes), len(d_max), len(d_min))):
                _, dicon = WMO_WEATHER.get(int(d_codes[idx]), ("Cloudy", "cloud"))
                lbl = "Today" if idx == 0 else str(d_dates[idx])[-5:]
                if idx > 0:
                    try:
                        lbl = day_names[datetime.strptime(str(d_dates[idx]), "%Y-%m-%d").weekday()]
                    except ValueError:
                        pass
                daily_slots.append(
                    {
                        "day": lbl,
                        "minC": int(round(float(d_min[idx]))),
                        "maxC": int(round(float(d_max[idx]))),
                        "rain": int(d_rain[idx] or 0) if idx < len(d_rain) else 0,
                        "icon": dicon,
                    }
                )

            self.data = {
                "city": self.city,
                "tempC": int(round(float(cur.get("temperature_2m", 7)))),
                "feelsC": int(round(float(cur.get("apparent_temperature", 5)))),
                "highC": daily_slots[0]["maxC"] if daily_slots else int(round(float(cur.get("temperature_2m", 7)))),
                "lowC": daily_slots[0]["minC"] if daily_slots else int(round(float(cur.get("temperature_2m", 7)))),
                "condition": cond,
                "icon": icon,
                "rainChance": slots[0]["rain"] if slots else 0,
                "humidityPct": int(round(float(cur.get("relative_humidity_2m", 75)))),
                "windKmh": int(round(float(cur.get("wind_speed_10m", 10)))),
                "windGustKmh": int(round(float(cur.get("wind_gusts_10m", cur.get("wind_speed_10m", 10))))),
                "pressureHpa": int(round(float(cur.get("pressure_msl", 1013)))),
                "uvMax": round(float(d_uv[0]), 1) if d_uv else 0.0,
                "sunrise": str(d_rise[0])[-5:] if d_rise else "",
                "sunset": str(d_set[0])[-5:] if d_set else "",
                "rainComing": rain_info["rainComing"],
                "rainAlertText": rain_info["rainAlertText"],
                "rainPeakMm": rain_info["rainPeakMm"],
                "rainBars": rain_info["rainBars"],
                "hourly": slots or self.data["hourly"],
                "daily": daily_slots or self.data["daily"],
            }
        except Exception as exc:
            log.debug("Open-Meteo weather fetch skipped/offline: %s", exc)
        return self.data


# =============================================================================
# SYSTEM & BATTERY MONITOR (Pi Zero W Linux Telemetry)
# =============================================================================
def read_system_telemetry() -> dict[str, Any]:
    """Read lightweight Linux system stats (CPU load, RAM, SoC temp, IP, Wi-Fi)."""
    cpu_pct = 0
    try:
        load1 = float(Path("/proc/loadavg").read_text().split()[0])
        cpu_pct = max(1, min(100, int(round(load1 * 100))))
    except OSError:
        cpu_pct = 12

    mem_used_mb, mem_total_mb = 0, 512
    swap_used_mb, swap_total_mb = 0, 1280
    try:
        info = {}
        for line in Path("/proc/meminfo").read_text().splitlines():
            parts = line.split()
            if len(parts) >= 2:
                info[parts[0].rstrip(":")] = int(parts[1])
        total_kb = info.get("MemTotal", 524288)
        avail_kb = info.get("MemAvailable", total_kb // 2)
        mem_total_mb = total_kb // 1024
        mem_used_mb = max(0, (total_kb - avail_kb) // 1024)
        swap_total_kb = info.get("SwapTotal", 0)
        swap_free_kb = info.get("SwapFree", swap_total_kb)
        swap_total_mb = swap_total_kb // 1024
        swap_used_mb = max(0, (swap_total_kb - swap_free_kb) // 1024)
    except OSError:
        mem_used_mb, mem_total_mb = 92, 512
        swap_used_mb, swap_total_mb = 24, 1280

    temp_c = 41.0
    try:
        raw_t = int(Path("/sys/class/thermal/thermal_zone0/temp").read_text().strip())
        temp_c = round(raw_t / 1000.0, 1)
    except OSError:
        pass

    ip_addr = "127.0.0.1"
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip_addr = s.getsockname()[0]
        s.close()
    except OSError:
        pass

    wifi_dbm = -54
    try:
        for line in Path("/proc/net/wireless").read_text().splitlines():
            if "wlan" in line:
                cols = line.split()
                wifi_dbm = int(float(cols[3].rstrip(".")))
                break
    except Exception:
        pass

    return {
        "cpuPct": cpu_pct,
        "memUsedMb": mem_used_mb,
        "memTotalMb": mem_total_mb,
        "swapUsedMb": swap_used_mb,
        "swapTotalMb": swap_total_mb,
        "socTempC": temp_c,
        "ipAddr": ip_addr,
        "wifiDbm": wifi_dbm,
        "hostname": socket.gethostname(),
    }


# =============================================================================
# WI-FI MANAGER (Raspberry Pi OS NetworkManager `nmcli` + Desktop Mock)
# =============================================================================
class WifiService:
    """Scan and connect to Wi-Fi networks via `nmcli` (with `iw` fallback) on Raspberry Pi OS."""

    def __init__(self, mock: bool = False) -> None:
        self.mock = mock
        self.connected: bool = mock
        self.ssid: str = "HomeWiFi-2.4G" if mock else ""
        self.signal: int = 86 if mock else 0
        self.scanning: bool = False
        self.networks: list[dict[str, Any]] = (
            [
                {"ssid": "HomeWiFi-2.4G", "signal": 86, "security": "WPA2", "active": True},
                {"ssid": "HomeWiFi-Guest", "signal": 72, "security": "WPA2", "active": False},
                {"ssid": "Ziggo-5A42", "signal": 48, "security": "WPA2", "active": False},
                {"ssid": "KPN-Box12", "signal": 34, "security": "WPA3", "active": False},
            ]
            if mock
            else []
        )

    @staticmethod
    def _parse_nmcli_wifi_list(output: str) -> list[dict[str, Any]]:
        seen: dict[str, dict[str, Any]] = {}
        for line in output.splitlines():
            # nmcli -t escapes literal ':' as '\:'
            parts = line.replace("\\:", "\x00").split(":")
            if len(parts) < 4:
                continue
            active = parts[0].strip().lower() == "yes"
            ssid = parts[1].replace("\x00", ":").strip()
            if not ssid:
                continue
            try:
                sig = int(parts[2].strip())
            except ValueError:
                sig = 0
            sec = parts[3].replace("\x00", ":").strip() or "Open"
            prev = seen.get(ssid)
            if not prev or active or sig > prev["signal"]:
                seen[ssid] = {
                    "ssid": ssid,
                    "signal": sig,
                    "security": sec,
                    "active": active or bool(prev and prev["active"]),
                }
        return sorted(seen.values(), key=lambda n: (not n["active"], -n["signal"], n["ssid"]))

    async def _run_cmd(self, *args: str, timeout: float = 15.0) -> tuple[int, str, str]:
        proc = await asyncio.create_subprocess_exec(
            *args,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, stderr = await asyncio.wait_for(proc.communicate(), timeout=timeout)
        return (
            proc.returncode or 0,
            stdout.decode("utf-8", errors="replace"),
            stderr.decode("utf-8", errors="replace"),
        )

    async def _refresh_active_ssid(self) -> None:
        """Fallback lookup of active Wi-Fi SSID via iwgetid when scan list has no active flag."""
        try:
            rc, out, _ = await self._run_cmd("iwgetid", "-r", timeout=4.0)
            ssid = out.strip()
            if rc == 0 and ssid:
                self.ssid = ssid
                self.connected = True
        except Exception:
            pass

    async def scan(self) -> list[dict[str, Any]]:
        self.scanning = True
        try:
            if self.mock:
                await asyncio.sleep(0.15)
                for n in self.networks:
                    n["active"] = n["ssid"] == self.ssid
                return self.networks

            parsed: list[dict[str, Any]] = []
            # 1) Try full nmcli rescan (18s timeout for Pi Zero W 2.4GHz scan)
            try:
                rc, out, err = await self._run_cmd(
                    "nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL,SECURITY",
                    "dev", "wifi", "list", "--rescan", "yes",
                    timeout=18.0,
                )
                if rc == 0:
                    parsed = self._parse_nmcli_wifi_list(out)
                else:
                    log.warning("nmcli rescan failed (rc=%s): %s", rc, err.strip())
            except Exception as exc:
                log.warning("nmcli rescan error (%s); trying cached list", exc)

            # 2) Fallback to cached nmcli list if rescan failed or returned empty
            if not parsed:
                try:
                    rc, out, err = await self._run_cmd(
                        "nmcli", "-t", "-f", "ACTIVE,SSID,SIGNAL,SECURITY",
                        "dev", "wifi", "list", "--rescan", "no",
                        timeout=8.0,
                    )
                    if rc == 0:
                        parsed = self._parse_nmcli_wifi_list(out)
                    elif err.strip():
                        log.warning("nmcli cached list failed: %s", err.strip())
                except FileNotFoundError:
                    log.warning("nmcli not installed on host")
                except Exception as exc:
                    log.warning("nmcli cached list error: %s", exc)

            self.networks = parsed
            active_net = next((n for n in parsed if n["active"]), None)
            if active_net:
                self.connected = True
                self.ssid = active_net["ssid"]
                self.signal = active_net["signal"]
            else:
                await self._refresh_active_ssid()
                if self.ssid:
                    for n in self.networks:
                        if n["ssid"] == self.ssid:
                            n["active"] = True
                            self.signal = n["signal"]
        finally:
            self.scanning = False
        return self.networks

    async def connect(self, ssid: str, password: str = "") -> tuple[bool, str]:
        target = ssid.strip()
        if not target:
            return False, "Select or enter a Wi-Fi network first"

        if self.mock:
            await asyncio.sleep(0.15)
            self.ssid = target
            self.connected = True
            matched = False
            for n in self.networks:
                n["active"] = n["ssid"] == target
                if n["active"]:
                    self.signal = n["signal"]
                    matched = True
            if not matched:
                self.signal = 80
                self.networks.insert(0, {"ssid": target, "signal": 80, "security": "WPA2" if password else "Open", "active": True})
            return True, f"Connected to {target}"

        cmd = ["nmcli", "dev", "wifi", "connect", target, "ifname", "wlan0"]
        if password:
            cmd += ["password", password]
        try:
            rc, out, err = await self._run_cmd(*cmd, timeout=25.0)
            if rc != 0 and "no network with ssid" in (err + out).lower():
                # Rescan once and retry
                await self._run_cmd("nmcli", "dev", "wifi", "rescan", "ifname", "wlan0", timeout=12.0)
                await asyncio.sleep(2.0)
                rc, out, err = await self._run_cmd(*cmd, timeout=25.0)
            if rc == 0:
                await self.scan()
                self.ssid = target
                self.connected = True
                return True, f"Connected to {target}"
            msg = (err or out).strip()
            return False, f"Wi-Fi error: {msg or 'Could not connect'}"
        except FileNotFoundError:
            return False, "nmcli not available on this host"
        except Exception as exc:
            return False, f"Wi-Fi error: {exc}"

    def as_dict(self) -> dict[str, Any]:
        return {
            "connected": self.connected,
            "ssid": self.ssid,
            "signal": self.signal,
            "scanning": self.scanning,
            "networks": self.networks,
        }


# =============================================================================
# DAILY CLOUD WALLPAPER SERVICE (Bing Photo of the Day, Cached Locally Per Day)
# =============================================================================
class DailyWallpaperService:
    """Fetches a fresh daily wallpaper from the cloud and caches it on disk per day."""

    def __init__(self, cache_dir: Path, mock: bool = False) -> None:
        self.cache_dir = cache_dir
        self.mock = mock
        self.day_offset = 0
        self.data: dict[str, Any] = {
            "date": self._today_str(),
            "title": "Alpine Dawn Over Misty Peaks",
            "copyright": "Daily Cloud Photo (Bing Photo of the Day)",
            "localPath": "",
            "imageUrl": "",
            "dayOffset": 0,
        }

    @staticmethod
    def _today_str() -> str:
        from datetime import date

        return date.today().isoformat()

    async def refresh(self, day_offset: int = 0) -> dict[str, Any]:
        from datetime import date, timedelta

        idx = max(0, min(7, int(day_offset)))
        self.day_offset = idx
        target_date = (date.today() - timedelta(days=idx)).isoformat()
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        img_path = self.cache_dir / f"wallpaper_{target_date}.jpg"
        meta_path = self.cache_dir / f"wallpaper_{target_date}.json"

        # Serve from local cache if already downloaded today
        if img_path.is_file() and meta_path.is_file():
            try:
                cached = json.loads(meta_path.read_text(encoding="utf-8"))
                cached["localPath"] = str(img_path)
                cached["dayOffset"] = idx
                self.data = cached
                return self.data
            except Exception:
                pass

        if self.mock:
            titles = [
                "Veluwe Heather at Sunrise",
                "Northern Lights Over Tromsø",
                "Alpine Dawn Over Misty Peaks",
                "Dutch Windmills in Golden Hour",
                "Pacific Coast Twilight",
                "Autumn Forest Reflection",
                "Starry Night Over Dolomites",
                "Calm Fjord Morning",
            ]
            self.data = {
                "date": target_date,
                "title": titles[idx % len(titles)],
                "copyright": f"Cloud Photo • {target_date}",
                "localPath": "",
                "imageUrl": "",
                "dayOffset": idx,
            }
            return self.data

        try:
            import aiohttp

            api_url = f"https://www.bing.com/HPImageArchive.aspx?format=js&idx={idx}&n=1&mkt=nl-NL"
            async with aiohttp.ClientSession() as session:
                async with session.get(api_url, timeout=8) as resp:
                    if resp.status != 200:
                        return self.data
                    payload = await resp.json(content_type=None)
                images = payload.get("images") or []
                if not images:
                    return self.data
                entry = images[0]
                rel_url = str(entry.get("url", ""))
                full_url = f"https://www.bing.com{rel_url}" if rel_url.startswith("/") else rel_url
                title = str(entry.get("title") or "Photo of the Day")
                copy_txt = str(entry.get("copyright") or "Bing Photo of the Day")

                if full_url:
                    async with session.get(full_url, timeout=15) as img_resp:
                        if img_resp.status == 200:
                            img_path.write_bytes(await img_resp.read())
                            meta = {
                                "date": target_date,
                                "title": title,
                                "copyright": copy_txt,
                                "localPath": str(img_path),
                                "imageUrl": full_url,
                                "dayOffset": idx,
                            }
                            meta_path.write_text(json.dumps(meta, indent=2), encoding="utf-8")
                            self.data = meta
        except Exception as exc:
            log.debug("Daily cloud wallpaper fetch skipped/offline: %s", exc)
        return self.data


