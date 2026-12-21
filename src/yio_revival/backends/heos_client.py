"""Local Denon/Marantz HEOS Speaker Control (TCP port 1255) + YouTube Music Casting.

HEOS speakers expose a documented, zero-auth local JSON CLI on TCP port 1255.
This client discovers HEOS speakers via SSDP, lists players, controls playback
and volume, and casts YouTube Music tracks by resolving audio streams via `yt-dlp`
and sending `heos://browse/play_stream?pid=<pid>&url=<stream_url>`.
"""

from __future__ import annotations

import asyncio
import json
import logging
import socket
import urllib.parse
from dataclasses import asdict, dataclass, field
from typing import Any, Callable

log = logging.getLogger(__name__)

HEOS_PORT = 1255

DEFAULT_YTM_CATALOG: list[dict[str, str]] = [
    {"id": "ytm_1", "title": "Blinding Lights", "artist": "The Weeknd", "duration": "3:20", "accent": "#ef4444", "query": "The Weeknd Blinding Lights audio"},
    {"id": "ytm_2", "title": "Midnight City", "artist": "M83", "duration": "4:03", "accent": "#a855f7", "query": "M83 Midnight City audio"},
    {"id": "ytm_3", "title": "Get Lucky", "artist": "Daft Punk", "duration": "4:08", "accent": "#f59e0b", "query": "Daft Punk Get Lucky audio"},
    {"id": "ytm_4", "title": "Lofi Hip Hop Radio", "artist": "Lofi Girl", "duration": "LIVE", "accent": "#38bdf8", "query": "Lofi Girl chill beats"},
    {"id": "ytm_5", "title": "Bohemian Rhapsody", "artist": "Queen", "duration": "5:55", "accent": "#fb7185", "query": "Queen Bohemian Rhapsody audio"},
    {"id": "ytm_6", "title": "Cold Heart (PNAU Remix)", "artist": "Elton John & Dua Lipa", "duration": "3:22", "accent": "#34d399", "query": "Elton John Dua Lipa Cold Heart audio"},
]


@dataclass
class HeosPlayer:
    pid: int
    name: str
    ip: str = ""
    model: str = "HEOS"


@dataclass
class HeosState:
    connected: bool = False
    host: str = ""
    active_pid: int = 0
    active_player_name: str = "HEOS Speaker"
    players: list[HeosPlayer] = field(default_factory=list)
    play_state: str = "stop"  # play | pause | stop
    volume: int = 38
    muted: bool = False
    title: str = ""
    artist: str = ""
    source: str = "YouTube Music"
    queue_index: int = 0
    search_results: list[dict[str, str]] = field(default_factory=lambda: list(DEFAULT_YTM_CATALOG))


class BaseHeosClient:
    def __init__(self) -> None:
        self.state = HeosState()
        self.on_state_changed: Callable[[], None] | None = None

    def _notify(self) -> None:
        if self.on_state_changed:
            self.on_state_changed()

    async def start(self) -> None: ...
    async def stop(self) -> None: ...
    async def discover_heos(self) -> str | None: ...
    async def refresh_players(self) -> list[HeosPlayer]: ...
    async def select_player(self, pid: int) -> None: ...
    async def search_ytmusic(self, query: str) -> list[dict[str, str]]: ...
    async def cast_track(self, track: dict[str, str]) -> tuple[bool, str]: ...
    async def set_play_state(self, state: str) -> None: ...
    async def set_volume(self, level: int) -> None: ...
    async def next_track(self) -> None: ...
    async def prev_track(self) -> None: ...

    def as_dict(self) -> dict[str, Any]:
        return {
            "connected": self.state.connected,
            "host": self.state.host,
            "activePid": self.state.active_pid,
            "activePlayerName": self.state.active_player_name,
            "players": [asdict(p) for p in self.state.players],
            "playState": self.state.play_state,
            "volume": self.state.volume,
            "muted": self.state.muted,
            "title": self.state.title,
            "artist": self.state.artist,
            "source": self.state.source,
            "results": self.state.search_results,
        }


class MockHeosClient(BaseHeosClient):
    """Desktop / test simulator for Denon/Marantz HEOS + YouTube Music casting."""

    async def start(self) -> None:
        self.state.connected = True
        self.state.host = "192.168.1.95"
        self.state.players = [
            HeosPlayer(pid=1001, name="HEOS Living Room", ip="192.168.1.95", model="Denon Home 250"),
            HeosPlayer(pid=1002, name="HEOS Kitchen", ip="192.168.1.96", model="Denon Home 150"),
        ]
        self.state.active_pid = 1001
        self.state.active_player_name = "HEOS Living Room"
        self._notify()

    async def stop(self) -> None:
        self.state.connected = False

    async def discover_heos(self) -> str | None:
        return self.state.host or "192.168.1.95"

    async def refresh_players(self) -> list[HeosPlayer]:
        return self.state.players

    async def select_player(self, pid: int) -> None:
        for p in self.state.players:
            if p.pid == pid:
                self.state.active_pid = p.pid
                self.state.active_player_name = p.name
                self._notify()
                return

    async def search_ytmusic(self, query: str) -> list[dict[str, str]]:
        q = query.strip().lower()
        if not q:
            self.state.search_results = list(DEFAULT_YTM_CATALOG)
        else:
            matches = [
                t for t in DEFAULT_YTM_CATALOG
                if q in t["title"].lower() or q in t["artist"].lower()
            ]
            if not matches:
                matches = [
                    {
                        "id": f"ytm_q_{abs(hash(q)) % 10000}",
                        "title": query.strip().title(),
                        "artist": "YouTube Music",
                        "duration": "3:45",
                        "accent": "#ef4444",
                        "query": query.strip(),
                    }
                ]
            self.state.search_results = matches
        self._notify()
        return self.state.search_results

    async def cast_track(self, track: dict[str, str]) -> tuple[bool, str]:
        self.state.title = track.get("title", "Unknown Track")
        self.state.artist = track.get("artist", "YouTube Music")
        self.state.source = "YouTube Music"
        self.state.play_state = "play"
        for idx, t in enumerate(self.state.search_results):
            if t.get("id") == track.get("id"):
                self.state.queue_index = idx
                break
        self._notify()
        return True, f"Casting '{self.state.title}' to {self.state.active_player_name}"

    async def set_play_state(self, state: str) -> None:
        if state in ("play", "pause", "stop"):
            self.state.play_state = state
            if state == "stop":
                self.state.title = ""
                self.state.artist = ""
            self._notify()

    async def set_volume(self, level: int) -> None:
        self.state.volume = max(0, min(100, int(level)))
        self._notify()

    async def next_track(self) -> None:
        if not self.state.search_results:
            return
        self.state.queue_index = (self.state.queue_index + 1) % len(self.state.search_results)
        await self.cast_track(self.state.search_results[self.state.queue_index])

    async def prev_track(self) -> None:
        if not self.state.search_results:
            return
        self.state.queue_index = (self.state.queue_index - 1) % len(self.state.search_results)
        await self.cast_track(self.state.search_results[self.state.queue_index])


class HeosClient(BaseHeosClient):
    """Real Denon/Marantz HEOS LAN client (TCP 1255) + `yt-dlp` YouTube Music streamer."""

    def __init__(self, host: str = "", player_id: int = 0, player_name: str = "HEOS Speaker") -> None:
        super().__init__()
        self.state.host = host
        self.state.active_pid = player_id
        self.state.active_player_name = player_name

    async def start(self) -> None:
        if not self.state.host:
            found = await self.discover_heos()
            if found:
                self.state.host = found
        if self.state.host:
            await self.refresh_players()

    async def stop(self) -> None:
        self.state.connected = False

    async def _send_cmd(self, command: str, timeout: float = 4.0) -> dict[str, Any]:
        if not self.state.host:
            return {}
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(self.state.host, HEOS_PORT),
            timeout=timeout,
        )
        try:
            writer.write((command + "\r\n").encode("utf-8"))
            await writer.drain()
            raw = await asyncio.wait_for(reader.readline(), timeout=timeout)
            return json.loads(raw.decode("utf-8", errors="replace"))
        finally:
            writer.close()
            try:
                await writer.wait_closed()
            except Exception:
                pass

    async def discover_heos(self) -> str | None:
        """Find a HEOS speaker on the local LAN via SSDP M-SEARCH."""
        def _ssdp_probe() -> str | None:
            msg = (
                "M-SEARCH * HTTP/1.1\r\n"
                "HOST: 239.255.255.250:1900\r\n"
                'MAN: "ssdp:discover"\r\n'
                "MX: 2\r\n"
                "ST: urn:schemas-denon-com:device:ACT-Denon:1\r\n\r\n"
            ).encode("ascii")
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            sock.settimeout(2.2)
            try:
                sock.sendto(msg, ("239.255.255.250", 1900))
                while True:
                    data, addr = sock.recvfrom(4096)
                    if b"ACT-Denon" in data or b"HEOS" in data.upper():
                        return addr[0]
            except OSError:
                return None
            finally:
                sock.close()

        ip = await asyncio.to_thread(_ssdp_probe)
        if ip:
            self.state.host = ip
            self._notify()
        return ip

    async def refresh_players(self) -> list[HeosPlayer]:
        try:
            resp = await self._send_cmd("heos://player/get_players")
            payload = resp.get("payload") or []
            players = [
                HeosPlayer(
                    pid=int(p.get("pid", 0)),
                    name=str(p.get("name", "HEOS Speaker")),
                    ip=str(p.get("ip", self.state.host)),
                    model=str(p.get("model", "HEOS")),
                )
                for p in payload
                if isinstance(p, dict)
            ]
            if players:
                self.state.players = players
                self.state.connected = True
                if not any(p.pid == self.state.active_pid for p in players):
                    self.state.active_pid = players[0].pid
                    self.state.active_player_name = players[0].name
                self._notify()
        except Exception as exc:
            log.warning("HEOS get_players failed (%s): %s", self.state.host, exc)
            self.state.connected = False
            self._notify()
        return self.state.players

    async def select_player(self, pid: int) -> None:
        for p in self.state.players:
            if p.pid == pid:
                self.state.active_pid = p.pid
                self.state.active_player_name = p.name
                self._notify()
                return

    async def search_ytmusic(self, query: str) -> list[dict[str, str]]:
        q = query.strip()
        if not q:
            self.state.search_results = list(DEFAULT_YTM_CATALOG)
            self._notify()
            return self.state.search_results
        try:
            proc = await asyncio.create_subprocess_exec(
                "yt-dlp",
                "--flat-playlist",
                "--dump-single-json",
                f"ytsearch6:{q} audio",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15.0)
            if proc.returncode == 0:
                data = json.loads(stdout.decode("utf-8", errors="replace"))
                entries = data.get("entries") or []
                results = []
                for e in entries[:6]:
                    vid = str(e.get("id", ""))
                    if not vid:
                        continue
                    dur_s = int(e.get("duration") or 0)
                    dur = f"{dur_s // 60}:{dur_s % 60:02d}" if dur_s else "3:30"
                    results.append(
                        {
                            "id": vid,
                            "title": str(e.get("title", "Track")),
                            "artist": str(e.get("channel") or e.get("uploader") or "YouTube Music"),
                            "duration": dur,
                            "accent": "#ef4444",
                            "url": f"https://music.youtube.com/watch?v={vid}",
                        }
                    )
                if results:
                    self.state.search_results = results
                    self._notify()
                    return results
        except FileNotFoundError:
            log.warning("yt-dlp not installed; using curated catalog")
        except Exception as exc:
            log.warning("YouTube Music search error: %s", exc)
        return self.state.search_results

    async def _resolve_stream_url(self, track: dict[str, str]) -> str | None:
        target = track.get("url") or (
            f"ytsearch1:{track.get('query') or (track.get('title', '') + ' ' + track.get('artist', ''))}"
        )
        try:
            proc = await asyncio.create_subprocess_exec(
                "yt-dlp",
                "-f",
                "bestaudio[ext=m4a]/bestaudio",
                "--no-playlist",
                "-g",
                target,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=15.0)
            if proc.returncode == 0:
                lines = [ln.strip() for ln in stdout.decode("utf-8", errors="replace").splitlines() if ln.strip()]
                if lines:
                    return lines[0]
        except Exception as exc:
            log.warning("yt-dlp stream resolve failed: %s", exc)
        return None

    async def cast_track(self, track: dict[str, str]) -> tuple[bool, str]:
        if not self.state.host:
            await self.discover_heos()
        if not self.state.host:
            return False, "No HEOS speaker found — enter HEOS IP in Setup"
        if not self.state.active_pid:
            await self.refresh_players()
        if not self.state.active_pid:
            return False, f"Could not reach HEOS at {self.state.host}:1255"

        stream_url = await self._resolve_stream_url(track)
        if not stream_url:
            return False, "Could not resolve YouTube Music audio stream (check yt-dlp)"

        encoded = urllib.parse.quote(stream_url, safe="")
        try:
            await self._send_cmd(f"heos://browse/play_stream?pid={self.state.active_pid}&url={encoded}", timeout=6.0)
            self.state.title = track.get("title", "YouTube Music")
            self.state.artist = track.get("artist", "YouTube Music")
            self.state.source = "YouTube Music"
            self.state.play_state = "play"
            self.state.connected = True
            self._notify()
            return True, f"Casting '{self.state.title}' → {self.state.active_player_name}"
        except Exception as exc:
            return False, f"HEOS play_stream failed: {exc}"

    async def set_play_state(self, state: str) -> None:
        if state not in ("play", "pause", "stop") or not self.state.active_pid:
            return
        try:
            await self._send_cmd(f"heos://player/set_play_state?pid={self.state.active_pid}&state={state}")
            self.state.play_state = state
            if state == "stop":
                self.state.title = ""
                self.state.artist = ""
            self._notify()
        except Exception as exc:
            log.warning("HEOS set_play_state failed: %s", exc)

    async def set_volume(self, level: int) -> None:
        lvl = max(0, min(100, int(level)))
        if not self.state.active_pid:
            return
        try:
            await self._send_cmd(f"heos://player/set_volume?pid={self.state.active_pid}&level={lvl}")
            self.state.volume = lvl
            self._notify()
        except Exception as exc:
            log.warning("HEOS set_volume failed: %s", exc)

    async def next_track(self) -> None:
        if self.state.search_results:
            self.state.queue_index = (self.state.queue_index + 1) % len(self.state.search_results)
            await self.cast_track(self.state.search_results[self.state.queue_index])

    async def prev_track(self) -> None:
        if self.state.search_results:
            self.state.queue_index = (self.state.queue_index - 1) % len(self.state.search_results)
            await self.cast_track(self.state.search_results[self.state.queue_index])
