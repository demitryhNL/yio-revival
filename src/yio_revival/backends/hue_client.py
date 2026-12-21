"""Philips Hue Bridge CLIP v2 Local Client (HTTPS REST + Real-Time SSE) + Desktop Mock."""

from __future__ import annotations

import asyncio
import json
import logging
import ssl
from typing import Any, Callable

from yio_revival.models import (
    HueLight,
    HueRoom,
    HueScene,
    cie_xy_to_hex,
    guess_room_icon,
    hex_to_cie_xy,
    mirek_to_hex,
)

log = logging.getLogger(__name__)


class BaseHueClient:
    """Common interface for real Philips Hue Bridge CLIP v2 and MockHueClient."""

    def __init__(self) -> None:
        self.rooms: list[HueRoom] = []
        self.lights: list[HueLight] = []
        self.connected: bool = False
        self.bridge_ip: str = ""
        self.on_state_changed: Callable[[], None] | None = None

    def _notify(self) -> None:
        if self.on_state_changed:
            self.on_state_changed()

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def discover_bridge(self) -> str:
        return ""

    async def pair_link_button(self, bridge_ip: str) -> tuple[bool, str]:
        return False, "Not implemented"

    async def toggle_room(self, grouped_light_id: str) -> None:
        pass

    async def set_room_brightness(self, grouped_light_id: str, brightness: int) -> None:
        pass

    async def set_room_color(self, grouped_light_id: str, hex_color: str) -> None:
        pass

    async def activate_scene(self, scene_id: str) -> None:
        pass

    async def set_all_rooms(self, on: bool, brightness: int | None = None, hex_color: str | None = None) -> None:
        pass

    async def toggle_light(self, light_id: str) -> None:
        pass

    async def set_light_brightness(self, light_id: str, brightness: int) -> None:
        pass

    async def set_light_color(self, light_id: str, hex_color: str) -> None:
        pass


class MockHueClient(BaseHueClient):
    """Offline mock Hue Bridge for testing on Linux desktop away from home."""

    def __init__(self) -> None:
        super().__init__()
        self.bridge_ip = "192.168.1.42 (Mock)"
        self.lights = [
            HueLight("lt-sofa",    "Sofa Floor Lamp", "Living Room",  True,  78, "#ffbd59", True, "lightbulb"),
            HueLight("lt-ceiling", "Living Ceiling",  "Living Room",  True,  70, "#ffe1a8", True, "lightbulb"),
            HueLight("lt-tvstrip", "TV Play Strip",   "TV Backlight", True,  55, "#64a8ff", True, "tv"),
            HueLight("lt-dining",  "Dining Pendant",  "Dining Table", False, 60, "#ffd28a", True, "dining"),
            HueLight("lt-kitchen", "Kitchen Counter", "Kitchen",      True,  90, "#fff1d6", True, "kitchen"),
        ]
        self.rooms = [
            HueRoom(
                id="room-living",
                grouped_light_id="gl-living",
                name="Living Room",
                on=True,
                brightness=75,
                color_hex="#ffbd59",
                icon="🛋️",
                scenes=[
                    HueScene("sc-liv-movie", "Movie", "room-living", "#ff9d3b"),
                    HueScene("sc-liv-relax", "Relax", "room-living", "#ffbd59"),
                    HueScene("sc-liv-read", "Read", "room-living", "#ffe1a8"),
                    HueScene("sc-liv-bright", "Bright", "room-living", "#f5f7ff"),
                ],
            ),
            HueRoom(
                id="room-tv",
                grouped_light_id="gl-tv",
                name="TV Backlight",
                on=True,
                brightness=55,
                color_hex="#64a8ff",
                icon="📺",
                scenes=[
                    HueScene("sc-tv-cinema", "Cinema Blue", "room-tv", "#3b6dff"),
                    HueScene("sc-tv-sunset", "Sunset", "room-tv", "#ff784f"),
                ],
            ),
            HueRoom(
                id="room-dining",
                grouped_light_id="gl-dining",
                name="Dining Table",
                on=False,
                brightness=60,
                color_hex="#ffd28a",
                icon="🍽️",
                scenes=[
                    HueScene("sc-din-dinner", "Dinner", "room-dining", "#ffbd59"),
                    HueScene("sc-din-work", "Concentrate", "room-dining", "#f5f7ff"),
                ],
            ),
            HueRoom(
                id="room-kitchen",
                grouped_light_id="gl-kitchen",
                name="Kitchen",
                on=True,
                brightness=90,
                color_hex="#fff1d6",
                icon="🍳",
                scenes=[
                    HueScene("sc-kit-cook", "Cooking", "room-kitchen", "#f5f7ff"),
                    HueScene("sc-kit-night", "Nightlight", "room-kitchen", "#ff9d3b"),
                ],
            ),
        ]

    async def start(self) -> None:
        self.connected = True
        self._notify()

    async def discover_bridge(self) -> str:
        return "192.168.1.42"

    async def pair_link_button(self, bridge_ip: str) -> tuple[bool, str]:
        self.bridge_ip = f"{bridge_ip} (Mock)"
        self.connected = True
        self._notify()
        return True, "mock-hue-app-key-001"

    def _find(self, gl_id: str) -> HueRoom | None:
        return next((r for r in self.rooms if r.grouped_light_id == gl_id), None)

    async def toggle_room(self, grouped_light_id: str) -> None:
        r = self._find(grouped_light_id)
        if r:
            r.on = not r.on
            self._notify()

    async def set_room_brightness(self, grouped_light_id: str, brightness: int) -> None:
        r = self._find(grouped_light_id)
        if r:
            r.on = True
            r.brightness = max(1, min(100, int(brightness)))
            self._notify()

    async def set_room_color(self, grouped_light_id: str, hex_color: str) -> None:
        r = self._find(grouped_light_id)
        if r:
            r.on = True
            r.color_hex = hex_color
            self._notify()

    async def activate_scene(self, scene_id: str) -> None:
        for r in self.rooms:
            for sc in r.scenes:
                if sc.id == scene_id:
                    r.on = True
                    r.color_hex = sc.accent_hex
                    if "movie" in sc.name.lower() or "night" in sc.name.lower():
                        r.brightness = 18
                    elif "relax" in sc.name.lower() or "dinner" in sc.name.lower():
                        r.brightness = 48
                    elif "bright" in sc.name.lower() or "cook" in sc.name.lower():
                        r.brightness = 100
                    self._notify()
                    return

    async def set_all_rooms(self, on: bool, brightness: int | None = None, hex_color: str | None = None) -> None:
        for r in self.rooms:
            r.on = on
            if brightness is not None:
                r.brightness = max(1, min(100, int(brightness)))
            if hex_color is not None:
                r.color_hex = hex_color
        for lt in self.lights:
            lt.on = on
            if brightness is not None:
                lt.brightness = max(1, min(100, int(brightness)))
            if hex_color is not None:
                lt.color_hex = hex_color
        self._notify()

    async def toggle_light(self, light_id: str) -> None:
        lt = next((x for x in self.lights if x.id == light_id), None)
        if lt:
            lt.on = not lt.on
            self._notify()

    async def set_light_brightness(self, light_id: str, brightness: int) -> None:
        lt = next((x for x in self.lights if x.id == light_id), None)
        if lt:
            lt.on = True
            lt.brightness = max(1, min(100, int(brightness)))
            self._notify()

    async def set_light_color(self, light_id: str, hex_color: str) -> None:
        lt = next((x for x in self.lights if x.id == light_id), None)
        if lt:
            lt.on = True
            lt.color_hex = hex_color
            self._notify()


class HueClipV2Client(BaseHueClient):
    """Real local Philips Hue Bridge CLIP v2 client with SSE live updates."""

    def __init__(self, bridge_ip: str, app_key: str) -> None:
        super().__init__()
        self.bridge_ip = bridge_ip
        self.app_key = app_key
        self._session: Any = None
        self._sse_task: asyncio.Task | None = None
        self._ssl_ctx = ssl.create_default_context()
        # Hue Bridge uses a local self-signed certificate bound to its Bridge ID
        self._ssl_ctx.check_hostname = False
        self._ssl_ctx.verify_mode = ssl.CERT_NONE
        self._light_to_room: dict[str, str] = {}

    def _headers(self) -> dict[str, str]:
        return {"hue-application-key": self.app_key, "Content-Type": "application/json"}

    def _base_url(self) -> str:
        return f"https://{self.bridge_ip}"

    async def _ensure_session(self):
        if self._session is None:
            import aiohttp
            self._session = aiohttp.ClientSession(connector=aiohttp.TCPConnector(ssl=self._ssl_ctx))
        return self._session

    async def discover_bridge(self) -> str:
        """Discover local Hue Bridge IP via Signify discovery endpoint."""
        session = await self._ensure_session()
        try:
            async with session.get("https://discovery.meethue.com", timeout=5) as resp:
                if resp.status == 200:
                    data = await resp.json()
                    if isinstance(data, list) and data:
                        ip = data[0].get("internalipaddress", "")
                        if ip:
                            return ip
        except Exception as exc:
            log.warning("Hue cloud discovery failed (%s); enter Bridge IP manually", exc)
        return self.bridge_ip

    async def pair_link_button(self, bridge_ip: str) -> tuple[bool, str]:
        """Pair with the Hue Bridge after the user presses the physical link button."""
        self.bridge_ip = bridge_ip.strip()
        session = await self._ensure_session()
        url = f"https://{self.bridge_ip}/api"
        payload = {"devicetype": "yio_revival#pizero", "generateclientkey": True}
        try:
            async with session.post(url, json=payload, timeout=5) as resp:
                data = await resp.json()
                if isinstance(data, list) and data:
                    first = data[0]
                    if "success" in first and "username" in first["success"]:
                        self.app_key = first["success"]["username"]
                        await self.refresh_all()
                        self._start_sse()
                        return True, self.app_key
                    if "error" in first:
                        return False, first["error"].get("description", "Press link button on Bridge")
        except Exception as exc:
            return False, f"Connection error: {exc}"
        return False, "Unexpected response from Hue Bridge"

    async def start(self) -> None:
        if not (self.bridge_ip and self.app_key):
            self.connected = False
            self._notify()
            return
        await self.refresh_all()
        self._start_sse()

    def _start_sse(self) -> None:
        if self._sse_task and not self._sse_task.done():
            self._sse_task.cancel()
        self._sse_task = asyncio.create_task(self._sse_loop())

    async def stop(self) -> None:
        if self._sse_task:
            self._sse_task.cancel()
            self._sse_task = None
        if self._session:
            await self._session.close()
            self._session = None

    async def _get_resource(self, resource: str) -> list[dict[str, Any]]:
        session = await self._ensure_session()
        async with session.get(
            f"{self._base_url()}/clip/v2/resource/{resource}",
            headers=self._headers(),
            timeout=6,
        ) as resp:
            resp.raise_for_status()
            payload = await resp.json()
            return payload.get("data", [])

    async def refresh_all(self) -> None:
        """Load rooms, grouped lights, individual lights (for live colors), and scenes."""
        try:
            rooms_raw, gl_raw, lights_raw, scenes_raw = await asyncio.gather(
                self._get_resource("room"),
                self._get_resource("grouped_light"),
                self._get_resource("light"),
                self._get_resource("scene"),
            )
        except Exception as exc:
            log.warning("Hue refresh failed: %s", exc)
            self.connected = False
            self._notify()
            return

        gl_by_id = {g["id"]: g for g in gl_raw}
        lights_by_owner: dict[str, list[dict[str, Any]]] = {}
        for lt in lights_raw:
            owner_id = lt.get("owner", {}).get("rid")
            if owner_id:
                lights_by_owner.setdefault(owner_id, []).append(lt)

        scenes_by_room: dict[str, list[HueScene]] = {}
        for sc in scenes_raw:
            gid = sc.get("group", {}).get("rid")
            if not gid:
                continue
            scenes_by_room.setdefault(gid, []).append(
                HueScene(
                    id=sc["id"],
                    name=sc.get("metadata", {}).get("name", "Scene"),
                    group_id=gid,
                    accent_hex="#ffbd59",
                )
            )

        parsed_rooms: list[HueRoom] = []
        light_room_name: dict[str, str] = {}
        self._light_to_room.clear()
        for rm in rooms_raw:
            rid = rm["id"]
            name = rm.get("metadata", {}).get("name", "Room")
            gl_id = ""
            for svc in rm.get("services", []):
                if svc.get("rtype") == "grouped_light":
                    gl_id = svc.get("rid", "")
                    break
            if not gl_id:
                continue

            gl = gl_by_id.get(gl_id, {})
            on = bool(gl.get("on", {}).get("on", False))
            bri = int(round(gl.get("dimming", {}).get("brightness", 100)))

            # Collect lights owned by devices in this room to infer live color
            room_light_ids: list[str] = []
            color_hex = "#ffbd59"
            for child in rm.get("children", []):
                for lt in lights_by_owner.get(child.get("rid", ""), []):
                    room_light_ids.append(lt["id"])
                    self._light_to_room[lt["id"]] = gl_id
                    light_room_name[lt["id"]] = name
                    if lt.get("on", {}).get("on"):
                        color_hex = self._extract_light_hex(lt, color_hex)

            parsed_rooms.append(
                HueRoom(
                    id=rid,
                    grouped_light_id=gl_id,
                    name=name,
                    on=on,
                    brightness=max(1, min(100, bri)),
                    color_hex=color_hex,
                    icon=guess_room_icon(name),
                    light_ids=room_light_ids,
                    scenes=sorted(scenes_by_room.get(rid, []), key=lambda s: s.name),
                )
            )

        parsed_lights: list[HueLight] = []
        for lt in lights_raw:
            lid = lt.get("id", "")
            if not lid:
                continue
            lname = lt.get("metadata", {}).get("name", "Light")
            rname = light_room_name.get(lid, "")
            lon = bool(lt.get("on", {}).get("on", False))
            lbri = int(round(lt.get("dimming", {}).get("brightness", 100)))
            lhex = self._extract_light_hex(lt, "#ffbd59")
            has_color = isinstance(lt.get("color"), dict) or isinstance(lt.get("color_temperature"), dict)
            parsed_lights.append(
                HueLight(
                    id=lid,
                    name=lname,
                    room_name=rname,
                    on=lon,
                    brightness=max(1, min(100, lbri)),
                    color_hex=lhex,
                    supports_color=has_color,
                    icon=guess_room_icon(lname if rname == "" else rname),
                )
            )
        self.rooms = sorted(parsed_rooms, key=lambda r: r.name)
        self.lights = sorted(parsed_lights, key=lambda l: (l.room_name.lower(), l.name.lower()))
        self.connected = True
        self._notify()

    @staticmethod
    def _extract_light_hex(lt: dict[str, Any], fallback: str = "#ffbd59") -> str:
        xy = lt.get("color", {}).get("xy")
        if isinstance(xy, dict) and "x" in xy and "y" in xy:
            return cie_xy_to_hex(float(xy["x"]), float(xy["y"]))
        mirek = lt.get("color_temperature", {}).get("mirek")
        if isinstance(mirek, int):
            return mirek_to_hex(mirek)
        return fallback

    def apply_sse_events(self, events: list[dict[str, Any]]) -> bool:
        """Apply Hue CLIP v2 SSE event payload to in-memory room states."""
        changed = False
        gl_map = {r.grouped_light_id: r for r in self.rooms}
        lt_map = {l.id: l for l in self.lights}
        for ev in events:
            for item in ev.get("data", []):
                rtype = item.get("type")
                iid = item.get("id")
                if rtype == "grouped_light" and iid in gl_map:
                    room = gl_map[iid]
                    if "on" in item and "on" in item["on"]:
                        room.on = bool(item["on"]["on"])
                        changed = True
                    if "dimming" in item and "brightness" in item["dimming"]:
                        room.brightness = max(1, min(100, int(round(item["dimming"]["brightness"]))))
                        changed = True
                elif rtype == "light":
                    if iid in lt_map:
                        lt = lt_map[iid]
                        if "on" in item and "on" in item["on"]:
                            lt.on = bool(item["on"]["on"])
                            changed = True
                        if "dimming" in item and "brightness" in item["dimming"]:
                            lt.brightness = max(1, min(100, int(round(item["dimming"]["brightness"]))))
                            changed = True
                        new_lhex = self._extract_light_hex(item, lt.color_hex)
                        if new_lhex != lt.color_hex:
                            lt.color_hex = new_lhex
                            changed = True
                    if iid in self._light_to_room:
                        room = gl_map.get(self._light_to_room[iid])
                        if room:
                            new_hex = self._extract_light_hex(item, room.color_hex)
                            if new_hex != room.color_hex:
                                room.color_hex = new_hex
                                changed = True
        if changed:
            self._notify()
        return changed

    async def _sse_loop(self) -> None:
        backoff = 1.0
        while True:
            try:
                session = await self._ensure_session()
                headers = {
                    "hue-application-key": self.app_key,
                    "Accept": "text/event-stream",
                }
                async with session.get(
                    f"{self._base_url()}/eventstream/clip/v2",
                    headers=headers,
                    timeout=None,
                ) as resp:
                    resp.raise_for_status()
                    self.connected = True
                    backoff = 1.0
                    self._notify()
                    async for raw_line in resp.content:
                        line = raw_line.decode("utf-8", errors="ignore").strip()
                        if line.startswith("data:"):
                            try:
                                events = json.loads(line[5:].strip())
                                if isinstance(events, list):
                                    self.apply_sse_events(events)
                            except json.JSONDecodeError:
                                pass
            except asyncio.CancelledError:
                return
            except Exception as exc:
                log.warning("Hue SSE disconnected (%s); retrying in %.0fs", exc, backoff)
                self.connected = False
                self._notify()
                await asyncio.sleep(backoff)
                backoff = min(15.0, backoff * 2)

    async def _put(self, path: str, body: dict[str, Any]) -> None:
        session = await self._ensure_session()
        try:
            async with session.put(
                f"{self._base_url()}/clip/v2/resource/{path}",
                headers=self._headers(),
                json=body,
                timeout=5,
            ) as resp:
                if resp.status >= 400:
                    log.warning("Hue PUT %s failed: HTTP %s", path, resp.status)
        except Exception as exc:
            log.warning("Hue PUT %s error: %s", path, exc)

    async def toggle_room(self, grouped_light_id: str) -> None:
        room = next((r for r in self.rooms if r.grouped_light_id == grouped_light_id), None)
        if not room:
            return
        target = not room.on
        room.on = target
        self._notify()
        await self._put(f"grouped_light/{grouped_light_id}", {"on": {"on": target}})

    async def set_room_brightness(self, grouped_light_id: str, brightness: int) -> None:
        room = next((r for r in self.rooms if r.grouped_light_id == grouped_light_id), None)
        bri = max(1, min(100, int(brightness)))
        if room:
            room.on = True
            room.brightness = bri
            self._notify()
        await self._put(
            f"grouped_light/{grouped_light_id}",
            {"on": {"on": True}, "dimming": {"brightness": float(bri)}},
        )

    async def set_room_color(self, grouped_light_id: str, hex_color: str) -> None:
        room = next((r for r in self.rooms if r.grouped_light_id == grouped_light_id), None)
        x, y = hex_to_cie_xy(hex_color)
        if room:
            room.on = True
            room.color_hex = hex_color
            self._notify()
        await self._put(
            f"grouped_light/{grouped_light_id}",
            {"on": {"on": True}, "color": {"xy": {"x": x, "y": y}}},
        )

    async def activate_scene(self, scene_id: str) -> None:
        await self._put(f"scene/{scene_id}", {"recall": {"action": "active"}})

    async def set_all_rooms(self, on: bool, brightness: int | None = None, hex_color: str | None = None) -> None:
        body: dict[str, Any] = {"on": {"on": on}}
        if brightness is not None:
            body["dimming"] = {"brightness": float(max(1, min(100, brightness)))}
        if hex_color is not None:
            x, y = hex_to_cie_xy(hex_color)
            body["color"] = {"xy": {"x": x, "y": y}}
        for r in self.rooms:
            r.on = on
            if brightness is not None:
                r.brightness = max(1, min(100, brightness))
            if hex_color is not None:
                r.color_hex = hex_color
        for lt in self.lights:
            lt.on = on
            if brightness is not None:
                lt.brightness = max(1, min(100, brightness))
            if hex_color is not None:
                lt.color_hex = hex_color
        self._notify()
        await asyncio.gather(*(self._put(f"grouped_light/{r.grouped_light_id}", body) for r in self.rooms))

    async def toggle_light(self, light_id: str) -> None:
        lt = next((x for x in self.lights if x.id == light_id), None)
        if not lt:
            return
        target = not lt.on
        lt.on = target
        self._notify()
        await self._put(f"light/{light_id}", {"on": {"on": target}})

    async def set_light_brightness(self, light_id: str, brightness: int) -> None:
        lt = next((x for x in self.lights if x.id == light_id), None)
        bri = max(1, min(100, int(brightness)))
        if lt:
            lt.on = True
            lt.brightness = bri
            self._notify()
        await self._put(
            f"light/{light_id}",
            {"on": {"on": True}, "dimming": {"brightness": float(bri)}},
        )

    async def set_light_color(self, light_id: str, hex_color: str) -> None:
        lt = next((x for x in self.lights if x.id == light_id), None)
        x, y = hex_to_cie_xy(hex_color)
        if lt:
            lt.on = True
            lt.color_hex = hex_color
            self._notify()
        await self._put(
            f"light/{light_id}",
            {"on": {"on": True}, "color": {"xy": {"x": x, "y": y}}},
        )
