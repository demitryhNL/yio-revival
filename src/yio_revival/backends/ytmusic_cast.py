"""Feature-rich YouTube Music + Multi-Target Casting backend (Android TV Cast, HEOS Soundbar, Bluetooth).

Designed for low-RAM Pi Zero W operation:
  - ytmusicapi account browsing (Home feed, Quick Picks, Mixes, Library, Liked Songs, Playlists, Radio, Search, Likes)
  - yt-dlp audio URL resolution with background next-track pre-fetching
  - 200x200 album thumbnail disk cache (~/.config/yio-revival/ytm_thumbs)
  - Three unified output targets:
      1) Android TV / Chromecast via pychromecast (with full cover art & metadata on TV)
      2) Denon / Marantz HEOS Soundbar via local TCP :1255 CLI
      3) Bluetooth Speaker via BlueZ bluetoothctl + local mpv IPC playback
"""

from __future__ import annotations

import asyncio
import json
import logging
import random
import re
import socket
import time
import urllib.parse
from pathlib import Path
from typing import Any, Callable

log = logging.getLogger(__name__)

MOCK_TRACKS: list[dict[str, Any]] = [
    {"id": "4NRXx6U8ABQ", "title": "Blinding Lights",      "artist": "The Weeknd",            "album": "After Hours",        "duration": "3:20", "accent": "#ef4444", "thumb": "", "liked": True},
    {"id": "dX3k_QDnzHE", "title": "Midnight City",        "artist": "M83",                   "album": "Hurry Up, We're Dreaming", "duration": "4:03", "accent": "#a855f7", "thumb": "", "liked": True},
    {"id": "5NV6Rdv1a3I", "title": "Get Lucky",            "artist": "Daft Punk",             "album": "Random Access Memories", "duration": "4:08", "accent": "#f59e0b", "thumb": "", "liked": False},
    {"id": "jfKfPfyJRdk", "title": "Lofi Hip Hop Radio",   "artist": "Lofi Girl",             "album": "Beats to Relax",     "duration": "LIVE", "accent": "#38bdf8", "thumb": "", "liked": True},
    {"id": "fJ9rUzIMcZQ", "title": "Bohemian Rhapsody",    "artist": "Queen",                 "album": "A Night at the Opera", "duration": "5:55", "accent": "#fb7185", "thumb": "", "liked": False},
    {"id": "qod03PVTLqk", "title": "Cold Heart (PNAU)",    "artist": "Elton John & Dua Lipa", "album": "The Lockdown Sessions", "duration": "3:22", "accent": "#34d399", "thumb": "", "liked": True},
]


class YouTubeMusicCastService:
    """Unified YouTube Music browser, queue manager, and multi-target caster (Cast / HEOS / Bluetooth)."""

    def __init__(
        self,
        config_dir: Path,
        active_target: str = "heos",
        cast_name: str = "",
        heos_host: str = "",
        heos_pid: int = 0,
        heos_name: str = "HEOS Soundbar",
        bt_mac: str = "",
        bt_name: str = "",
        mock: bool = False,
    ) -> None:
        self.config_dir = config_dir
        self.auth_file = config_dir / "ytm_browser.json"
        self.thumb_dir = config_dir / "ytm_thumbs"
        self.thumb_dir.mkdir(parents=True, exist_ok=True)
        self.mock = mock
        self.on_state_changed: Callable[[], None] | None = None

        # Account & browse state
        self.logged_in: bool = False
        self.account: str = ""
        self.browse_tab: str = "home"  # home | library | search
        self.search_filter: str = "songs"  # songs | albums | playlists
        self.search_query: str = ""
        self.active_collection_title: str = "Quick Picks"
        self.home_sections: list[dict[str, Any]] = []
        self.playlists: list[dict[str, Any]] = []
        self.tracks: list[dict[str, Any]] = list(MOCK_TRACKS)
        self.busy: bool = False
        self.status: str = ""

        # Playback & queue state
        self.queue: list[dict[str, Any]] = []
        self.queue_index: int = -1
        self.play_state: str = "stop"  # play | pause | stop
        self.shuffle: bool = False
        self.repeat: str = "off"  # off | all | one
        self.volume: int = 40

        # Multi-target cast state
        self.active_target: str = active_target or "heos"  # cast | heos | bluetooth
        self.cast_devices: list[dict[str, Any]] = (
            [{"name": "Living Room TV", "host": "192.168.1.88"}] if mock else []
        )
        self.active_cast_name: str = cast_name or ("Living Room TV" if mock else "")

        self.heos_host: str = heos_host
        self.heos_connected: bool = mock
        self.heos_players: list[dict[str, Any]] = (
            [{"pid": 101, "name": "HEOS Soundbar"}, {"pid": 102, "name": "Kitchen Speaker"}] if mock else []
        )
        self.heos_pid: int = heos_pid or (101 if mock else 0)
        self.heos_name: str = heos_name or "HEOS Soundbar"

        self.bt_devices: list[dict[str, Any]] = (
            [{"mac": "AA:BB:CC:11:22:33", "name": "JBL Charge 5", "connected": False, "paired": True}] if mock else []
        )
        self.bt_mac: str = bt_mac
        self.bt_name: str = bt_name
        self.bt_connected: bool = False

        # Internal runtime handles
        self._ytm: Any = None
        self._heos_reader: asyncio.StreamReader | None = None
        self._heos_writer: asyncio.StreamWriter | None = None
        self._heos_lock = asyncio.Lock()
        self._mpv_proc: asyncio.subprocess.Process | None = None
        self._mpv_sock = "/tmp/yio-mpv.sock"
        self._url_cache: dict[str, tuple[float, str]] = {}  # video_id -> (expires_ts, stream_url)
        self._prefetch_task: asyncio.Task | None = None

        if mock:
            self.playlists = [
                {"id": "LM", "name": "Liked Music", "count": "142"},
                {"id": "PL_CHILL", "name": "Evening Chill", "count": "28"},
                {"id": "PL_FOCUS", "name": "Deep Focus", "count": "35"},
            ]
            self.home_sections = [
                {"title": "Quick Picks", "items": MOCK_TRACKS[:4]},
                {"title": "Listen Again", "items": MOCK_TRACKS[2:]},
            ]

    def _notify(self) -> None:
        if self.on_state_changed:
            self.on_state_changed()

    def current_track(self) -> dict[str, Any] | None:
        if 0 <= self.queue_index < len(self.queue):
            return self.queue[self.queue_index]
        return None

    def active_target_label(self) -> str:
        if self.active_target == "cast":
            return self.active_cast_name or "Android TV Cast"
        if self.active_target == "bluetooth":
            return self.bt_name or "Bluetooth Speaker"
        return self.heos_name or "HEOS Soundbar"

    # -------------------------------------------------------------------------
    # LIFECYCLE
    # -------------------------------------------------------------------------
    async def start(self) -> None:
        self._load_saved_auth()
        if not self.mock:
            if self.heos_host:
                await self.connect_heos(self.heos_host)
            if self.logged_in:
                await self.load_home()
        self._notify()

    async def stop(self) -> None:
        if self._prefetch_task and not self._prefetch_task.done():
            self._prefetch_task.cancel()
        await self._stop_mpv()
        if self._heos_writer:
            try:
                self._heos_writer.close()
            except Exception:
                pass
            self._heos_writer = None
            self._heos_reader = None

    # -------------------------------------------------------------------------
    # YOUTUBE MUSIC ACCOUNT AUTH & BROWSING (ytmusicapi)
    # -------------------------------------------------------------------------
    def _load_saved_auth(self) -> None:
        if not self.auth_file.exists():
            return
        try:
            raw = json.loads(self.auth_file.read_text(encoding="utf-8"))
            self.account = str(raw.get("_yio_account", "YouTube Music"))
            self.logged_in = True
            if not self.mock:
                from ytmusicapi import YTMusic
                self._ytm = YTMusic(str(self.auth_file))
        except Exception as exc:
            log.warning("Could not load saved YTMusic auth: %s", exc)
            self.logged_in = False
            self._ytm = None

    def _get_ytm(self):
        if self._ytm is not None:
            return self._ytm
        from ytmusicapi import YTMusic
        self._ytm = YTMusic(str(self.auth_file)) if self.auth_file.exists() else YTMusic()
        return self._ytm

    async def login(self, account_label: str, credential: str) -> tuple[bool, str]:
        cred = (credential or "").strip()
        label = (account_label or "YouTube Music").strip()
        if not cred:
            return False, "Paste your YouTube Music Cookie header or browser.json"

        if self.mock:
            self.logged_in = True
            self.account = label
            self.status = f"Signed in as {label}"
            self._notify()
            return True, self.status

        try:
            if cred.startswith("{"):
                auth_data = json.loads(cred)
            else:
                auth_data = {
                    "User-Agent": "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/130.0.0.0 Safari/537.36",
                    "Accept": "*/*",
                    "Accept-Language": "en-US,en;q=0.9",
                    "Content-Type": "application/json",
                    "X-Goog-AuthUser": "0",
                    "x-origin": "https://music.youtube.com",
                    "Cookie": cred,
                }
            auth_data["_yio_account"] = label
            self.auth_file.write_text(json.dumps(auth_data, indent=2), encoding="utf-8")
            from ytmusicapi import YTMusic
            self._ytm = YTMusic(str(self.auth_file))
            self.logged_in = True
            self.account = label
            self.status = f"Signed in as {label}"
            await self.load_home()
            await self.load_library()
            self._notify()
            return True, self.status
        except Exception as exc:
            return False, f"YTMusic sign-in failed: {exc}"

    async def logout(self) -> None:
        self.logged_in = False
        self.account = ""
        self._ytm = None
        self.auth_file.unlink(missing_ok=True)
        self.playlists = []
        self.status = "Signed out of YouTube Music"
        self._notify()

    @staticmethod
    def _normalize_track(item: dict[str, Any]) -> dict[str, Any] | None:
        vid = item.get("videoId")
        if not vid:
            return None
        artists = item.get("artists") or []
        artist_str = ", ".join(a.get("name", "") for a in artists if isinstance(a, dict)) or "YouTube Music"
        thumbs = item.get("thumbnails") or []
        thumb_url = thumbs[-1].get("url", "") if thumbs and isinstance(thumbs[-1], dict) else ""
        album_obj = item.get("album")
        album_name = album_obj.get("name", "") if isinstance(album_obj, dict) else ""
        palette = ("#ef4444", "#f59e0b", "#38bdf8", "#a855f7", "#22c55e", "#fb7185")
        accent = palette[sum(ord(c) for c in vid) % len(palette)]
        return {
            "id": str(vid),
            "title": str(item.get("title") or "Untitled"),
            "artist": artist_str,
            "album": str(album_name),
            "duration": str(item.get("duration") or ""),
            "thumb": thumb_url,
            "localThumb": "",
            "accent": accent,
            "liked": item.get("likeStatus") == "LIKE",
        }

    async def _cache_thumb(self, track: dict[str, Any]) -> None:
        """Download and disk-cache 200x200 album thumbnail asynchronously for instant Pi Zero W display."""
        vid = track.get("id", "")
        url = track.get("thumb", "")
        if not vid or not url or self.mock:
            return
        dest = self.thumb_dir / f"{vid}.jpg"
        if dest.exists() and dest.stat().st_size > 200:
            track["localThumb"] = f"file://{dest}"
            return
        try:
            import aiohttp
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=6) as resp:
                    if resp.status == 200:
                        data = await resp.read()
                        if len(data) > 200:
                            dest.write_bytes(data)
                            track["localThumb"] = f"file://{dest}"
                            self._notify()
        except Exception:
            pass

    async def load_home(self) -> None:
        self.browse_tab = "home"
        if self.mock:
            self.active_collection_title = "Quick Picks"
            self.tracks = list(MOCK_TRACKS)
            self._notify()
            return
        self.busy = True
        self._notify()
        try:
            ytm = self._get_ytm()
            raw_home = await asyncio.to_thread(ytm.get_home, 4)
            sections: list[dict[str, Any]] = []
            first_tracks: list[dict[str, Any]] = []
            for sec in raw_home or []:
                title = str(sec.get("title") or "For You")
                items = []
                for c in sec.get("contents") or []:
                    t = self._normalize_track(c)
                    if t:
                        items.append(t)
                if items:
                    sections.append({"title": title, "items": items[:12]})
                    if not first_tracks:
                        first_tracks = items[:12]
                        self.active_collection_title = title
            self.home_sections = sections
            if first_tracks:
                self.tracks = first_tracks
        except Exception as exc:
            self.status = f"Home feed: {exc}"
        finally:
            self.busy = False
            self._notify()

    async def load_library(self) -> None:
        self.browse_tab = "library"
        if self.mock:
            self._notify()
            return
        if not self.logged_in:
            self.status = "Sign in via Web Console (http://yio.local:8080/music) to browse your Library"
            self._notify()
            return
        self.busy = True
        self._notify()
        try:
            ytm = self._get_ytm()
            pls = await asyncio.to_thread(ytm.get_library_playlists, 20)
            parsed = [{"id": "LM", "name": "Liked Music", "count": ""}]
            for pl in pls or []:
                pid = pl.get("playlistId")
                if pid and pid != "LM":
                    parsed.append({
                        "id": str(pid),
                        "name": str(pl.get("title") or "Playlist"),
                        "count": str(pl.get("count") or ""),
                    })
            self.playlists = parsed
        except Exception as exc:
            self.status = f"Library error: {exc}"
        finally:
            self.busy = False
            self._notify()

    async def open_playlist(self, playlist_id: str, title: str = "") -> None:
        if self.mock:
            self.active_collection_title = title or "Playlist"
            self.tracks = list(MOCK_TRACKS)
            self._notify()
            return
        self.busy = True
        self._notify()
        try:
            ytm = self._get_ytm()
            if playlist_id == "LM":
                data = await asyncio.to_thread(ytm.get_liked_songs, 25)
                self.active_collection_title = "Liked Music"
            else:
                data = await asyncio.to_thread(ytm.get_playlist, playlist_id, 25)
                self.active_collection_title = title or str(data.get("title") or "Playlist")
            parsed = [t for t in (self._normalize_track(x) for x in (data.get("tracks") or [])) if t]
            if parsed:
                self.tracks = parsed
        except Exception as exc:
            self.status = f"Playlist load failed: {exc}"
        finally:
            self.busy = False
            self._notify()

    async def search(self, query: str, filter_type: str = "songs") -> None:
        q = (query or "").strip()
        self.search_query = q
        self.search_filter = filter_type or "songs"
        self.browse_tab = "search"
        if not q:
            self._notify()
            return
        if self.mock:
            low = q.lower()
            hits = [t for t in MOCK_TRACKS if low in t["title"].lower() or low in t["artist"].lower()]
            self.tracks = hits or list(MOCK_TRACKS)
            self.active_collection_title = f"Results: {q}"
            self._notify()
            return
        self.busy = True
        self._notify()
        try:
            ytm = self._get_ytm()
            res = await asyncio.to_thread(ytm.search, q, self.search_filter, None, 15)
            parsed = [t for t in (self._normalize_track(x) for x in (res or [])) if t]
            self.tracks = parsed
            self.active_collection_title = f"Results: {q}"
        except Exception as exc:
            self.status = f"Search error: {exc}"
        finally:
            self.busy = False
            self._notify()

    async def start_radio(self, video_id: str) -> None:
        if self.mock:
            self.queue = list(MOCK_TRACKS)
            self.queue_index = 0
            await self._play_current_queue_item()
            return
        self.busy = True
        self.status = "Starting Song Radio..."
        self._notify()
        try:
            ytm = self._get_ytm()
            watch = await asyncio.to_thread(ytm.get_watch_playlist, video_id, None, 20, True)
            parsed = [t for t in (self._normalize_track(x) for x in (watch.get("tracks") or [])) if t]
            if parsed:
                self.queue = parsed
                self.queue_index = 0
                self.active_collection_title = f"Radio: {parsed[0]['title']}"
                await self._play_current_queue_item()
        except Exception as exc:
            self.status = f"Radio error: {exc}"
        finally:
            self.busy = False
            self._notify()

    async def toggle_like(self, video_id: str) -> None:
        target = next((t for t in (self.queue + self.tracks) if t["id"] == video_id), None)
        new_liked = not bool(target and target.get("liked"))
        for lst in (self.queue, self.tracks):
            for t in lst:
                if t["id"] == video_id:
                    t["liked"] = new_liked
        self._notify()
        if not self.mock and self.logged_in:
            try:
                ytm = self._get_ytm()
                await asyncio.to_thread(ytm.rate_song, video_id, "LIKE" if new_liked else "INDIFFERENT")
            except Exception as exc:
                log.warning("Like sync failed: %s", exc)

    # -------------------------------------------------------------------------
    # QUEUE & AUDIO URL RESOLUTION (yt-dlp + pre-fetching)
    # -------------------------------------------------------------------------
    async def _resolve_stream_url(self, video_id: str) -> str:
        now = time.monotonic()
        cached = self._url_cache.get(video_id)
        if cached and cached[0] > now:
            return cached[1]
        if self.mock:
            return f"https://example.invalid/audio/{video_id}.m4a"

        def _extract() -> str:
            import yt_dlp
            opts = {
                "format": "bestaudio[ext=m4a]/bestaudio/best",
                "quiet": True,
                "no_warnings": True,
                "noplaylist": True,
                "skip_download": True,
            }
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(f"https://music.youtube.com/watch?v={video_id}", download=False)
                return str(info.get("url") or "")

        url = await asyncio.to_thread(_extract)
        if url:
            self._url_cache[video_id] = (now + 3600.0, url)
        return url

    def _schedule_next_prefetch(self) -> None:
        if self.mock or not self.queue:
            return
        next_idx = self.queue_index + 1
        if 0 <= next_idx < len(self.queue):
            next_vid = self.queue[next_idx]["id"]
            if self._prefetch_task and not self._prefetch_task.done():
                self._prefetch_task.cancel()
            self._prefetch_task = asyncio.create_task(self._safe_prefetch(next_vid))

    async def _safe_prefetch(self, video_id: str) -> None:
        try:
            await asyncio.sleep(2.0)
            await self._resolve_stream_url(video_id)
        except Exception:
            pass

    async def play_track_by_id(self, video_id: str) -> None:
        idx = next((i for i, t in enumerate(self.tracks) if t["id"] == video_id), -1)
        if idx >= 0:
            self.queue = [dict(t) for t in self.tracks]
            self.queue_index = idx
        else:
            qidx = next((i for i, t in enumerate(self.queue) if t["id"] == video_id), -1)
            if qidx >= 0:
                self.queue_index = qidx
            else:
                return
        await self._play_current_queue_item()

    async def play_next(self, video_id: str) -> None:
        tr = next((t for t in self.tracks if t["id"] == video_id), None)
        if not tr:
            return
        insert_at = max(0, self.queue_index + 1)
        self.queue.insert(insert_at, dict(tr))
        self.status = f"Playing next: {tr['title']}"
        self._notify()

    async def add_to_queue(self, video_id: str) -> None:
        tr = next((t for t in self.tracks if t["id"] == video_id), None)
        if not tr:
            return
        self.queue.append(dict(tr))
        self.status = f"Added to queue: {tr['title']}"
        self._notify()

    async def jump_queue(self, idx: int) -> None:
        if 0 <= idx < len(self.queue):
            self.queue_index = idx
            await self._play_current_queue_item()

    def toggle_shuffle(self) -> None:
        self.shuffle = not self.shuffle
        self._notify()

    def cycle_repeat(self) -> None:
        order = ("off", "all", "one")
        self.repeat = order[(order.index(self.repeat) + 1) % len(order)]
        self._notify()

    async def _play_current_queue_item(self) -> None:
        tr = self.current_track()
        if not tr:
            return
        self.busy = True
        self.status = f"Casting {tr['title']} -> {self.active_target_label()}..."
        self._notify()
        asyncio.create_task(self._cache_thumb(tr))
        try:
            url = await self._resolve_stream_url(tr["id"])
            if not url:
                self.status = "Could not resolve audio stream"
                return
            await self._stop_all_outputs()
            if self.active_target == "cast":
                ok, msg = await self._cast_play_url(url, tr)
            elif self.active_target == "bluetooth":
                ok, msg = await self._bt_play_url(url)
            else:
                ok, msg = await self._heos_play_url(url)
            if ok:
                self.play_state = "play"
                self.status = f"Playing on {self.active_target_label()}"
                self._schedule_next_prefetch()
            else:
                self.status = msg
        except Exception as exc:
            self.status = f"Cast error: {exc}"
        finally:
            self.busy = False
            self._notify()

    async def play_pause(self) -> None:
        if self.play_state == "stop" and self.queue:
            if self.queue_index < 0:
                self.queue_index = 0
            await self._play_current_queue_item()
            return
        new_state = "pause" if self.play_state == "play" else "play"
        self.play_state = new_state
        self._notify()
        if self.mock:
            return
        if self.active_target == "cast":
            await self._cast_cmd("pause" if new_state == "pause" else "play")
        elif self.active_target == "bluetooth":
            await self._mpv_ipc({"command": ["set_property", "pause", new_state == "pause"]})
        else:
            await self._heos_cmd(f"heos://player/set_play_state?pid={self.heos_pid}&state={new_state}")

    async def stop_playback(self) -> None:
        self.play_state = "stop"
        await self._stop_all_outputs()
        self._notify()

    async def next_track(self) -> None:
        if not self.queue:
            return
        if self.repeat == "one":
            await self._play_current_queue_item()
            return
        if self.shuffle and len(self.queue) > 1:
            choices = [i for i in range(len(self.queue)) if i != self.queue_index]
            self.queue_index = random.choice(choices)
        elif self.queue_index + 1 < len(self.queue):
            self.queue_index += 1
        elif self.repeat == "all":
            self.queue_index = 0
        else:
            await self.stop_playback()
            return
        await self._play_current_queue_item()

    async def prev_track(self) -> None:
        if not self.queue:
            return
        self.queue_index = max(0, self.queue_index - 1)
        await self._play_current_queue_item()

    async def set_volume(self, level: int) -> None:
        self.volume = max(0, min(100, int(level)))
        self._notify()
        if self.mock:
            return
        if self.active_target == "cast":
            await self._cast_cmd("volume", self.volume / 100.0)
        elif self.active_target == "bluetooth":
            await self._mpv_ipc({"command": ["set_property", "volume", self.volume]})
        else:
            await self._heos_cmd(f"heos://player/set_volume?pid={self.heos_pid}&level={self.volume}")

    async def select_target(self, target_kind: str, device_id: str = "") -> None:
        """Switch seamlessly between 'cast' (Android TV), 'heos', and 'bluetooth'."""
        was_playing = self.play_state == "play"
        self.active_target = target_kind
        if target_kind == "cast" and device_id:
            self.active_cast_name = device_id
        elif target_kind == "heos" and device_id:
            try:
                pid = int(device_id)
                self.heos_pid = pid
                p = next((x for x in self.heos_players if x["pid"] == pid), None)
                if p:
                    self.heos_name = p["name"]
            except ValueError:
                pass
        elif target_kind == "bluetooth" and device_id:
            await self.connect_bluetooth(device_id)
        self.status = f"Output: {self.active_target_label()}"
        self._notify()
        if was_playing and self.current_track():
            await self._play_current_queue_item()

    async def _stop_all_outputs(self) -> None:
        if self.mock:
            return
        await self._stop_mpv()
        if self.heos_connected and self.heos_pid:
            try:
                await self._heos_cmd(f"heos://player/set_play_state?pid={self.heos_pid}&state=stop")
            except Exception:
                pass
        if self.active_cast_name:
            try:
                await self._cast_cmd("stop")
            except Exception:
                pass

    # -------------------------------------------------------------------------
    # TARGET 1: ANDROID TV / CHROMECAST (pychromecast)
    # -------------------------------------------------------------------------
    async def discover_cast(self) -> list[dict[str, Any]]:
        if self.mock:
            return self.cast_devices
        try:
            def _scan():
                import pychromecast
                chromecasts, browser = pychromecast.get_chromecasts(timeout=4)
                found = [{"name": cc.name, "host": str(cc.cast_info.host)} for cc in chromecasts]
                pychromecast.discovery.stop_discovery(browser)
                return found

            found = await asyncio.to_thread(_scan)
            self.cast_devices = found
            if found and not self.active_cast_name:
                self.active_cast_name = found[0]["name"]
            self.status = f"Found {len(found)} Google Cast device(s)"
        except ImportError:
            self.status = "Install pychromecast on Pi to cast to Android TV"
        except Exception as exc:
            self.status = f"Cast discovery failed: {exc}"
        self._notify()
        return self.cast_devices

    async def _cast_play_url(self, url: str, track: dict[str, Any]) -> tuple[bool, str]:
        if self.mock:
            return True, "Mock Cast"
        try:
            def _play():
                import pychromecast
                casts, browser = pychromecast.get_listed_chromecasts(friendly_names=[self.active_cast_name], discovery_timeout=5)
                if not casts:
                    pychromecast.discovery.stop_discovery(browser)
                    return False, f"Cast device '{self.active_cast_name}' not found"
                cc = casts[0]
                cc.wait(timeout=6)
                cc.set_volume(self.volume / 100.0)
                mc = cc.media_controller
                mc.play_media(
                    url,
                    "audio/mp4",
                    title=track.get("title", ""),
                    thumb=track.get("thumb") or None,
                    metadata={"metadataType": 3, "title": track.get("title", ""), "artist": track.get("artist", "")},
                )
                mc.block_until_active(timeout=6)
                pychromecast.discovery.stop_discovery(browser)
                return True, "Casting to Android TV"

            return await asyncio.to_thread(_play)
        except Exception as exc:
            return False, f"Cast error: {exc}"

    async def _cast_cmd(self, cmd: str, val: float = 0.0) -> None:
        if self.mock or not self.active_cast_name:
            return
        try:
            def _run():
                import pychromecast
                casts, browser = pychromecast.get_listed_chromecasts(friendly_names=[self.active_cast_name], discovery_timeout=3)
                if casts:
                    cc = casts[0]
                    cc.wait(timeout=4)
                    if cmd == "pause":
                        cc.media_controller.pause()
                    elif cmd == "play":
                        cc.media_controller.play()
                    elif cmd == "stop":
                        cc.media_controller.stop()
                    elif cmd == "volume":
                        cc.set_volume(val)
                pychromecast.discovery.stop_discovery(browser)

            await asyncio.to_thread(_run)
        except Exception:
            pass

    # -------------------------------------------------------------------------
    # TARGET 2: DENON / MARANTZ HEOS SOUNDBAR (TCP :1255)
    # -------------------------------------------------------------------------
    async def discover_heos(self) -> str:
        if self.mock:
            return "192.168.1.95"
        msg = (
            "M-SEARCH * HTTP/1.1\r\n"
            "HOST: 239.255.255.250:1900\r\n"
            "MAN: \"ssdp:discover\"\r\n"
            "MX: 2\r\n"
            "ST: urn:schemas-denon-com:device:ACT-Denon:1\r\n\r\n"
        ).encode("utf-8")

        def _ssdp() -> str:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            sock.settimeout(2.2)
            try:
                sock.sendto(msg, ("239.255.255.250", 1900))
                while True:
                    _, addr = sock.recvfrom(2048)
                    if addr and addr[0]:
                        return addr[0]
            except OSError:
                return ""
            finally:
                sock.close()

        ip = await asyncio.to_thread(_ssdp)
        if ip:
            await self.connect_heos(ip)
        return ip

    async def _heos_cmd(self, cmd: str) -> dict[str, Any]:
        if not self.heos_host:
            return {}
        async with self._heos_lock:
            try:
                if self._heos_writer is None or self._heos_writer.is_closing():
                    self._heos_reader, self._heos_writer = await asyncio.wait_for(
                        asyncio.open_connection(self.heos_host, 1255), timeout=4.0
                    )
                self._heos_writer.write((cmd + "\r\n").encode("utf-8"))
                await self._heos_writer.drain()
                line = await asyncio.wait_for(self._heos_reader.readline(), timeout=4.0)
                return json.loads(line.decode("utf-8", errors="ignore") or "{}")
            except Exception as exc:
                log.warning("HEOS cmd failed (%s): %s", self.heos_host, exc)
                self._heos_writer = None
                self._heos_reader = None
                self.heos_connected = False
                return {}

    async def connect_heos(self, host: str) -> tuple[bool, str]:
        self.heos_host = host.strip()
        if not self.heos_host:
            return False, "Enter HEOS IP"
        if self.mock:
            self.heos_connected = True
            self._notify()
            return True, f"Connected to HEOS ({self.heos_host})"
        resp = await self._heos_cmd("heos://player/get_players")
        payload = resp.get("payload")
        if isinstance(payload, list) and payload:
            self.heos_players = [{"pid": int(p["pid"]), "name": str(p.get("name", "HEOS"))} for p in payload if "pid" in p]
            if not any(p["pid"] == self.heos_pid for p in self.heos_players):
                self.heos_pid = self.heos_players[0]["pid"]
                self.heos_name = self.heos_players[0]["name"]
            self.heos_connected = True
            self.status = f"HEOS connected: {self.heos_name}"
            self._notify()
            return True, self.status
        self.heos_connected = False
        self._notify()
        return False, f"No HEOS players at {self.heos_host}"

    async def _heos_play_url(self, url: str) -> tuple[bool, str]:
        if self.mock:
            return True, "Mock HEOS"
        if not self.heos_connected and self.heos_host:
            await self.connect_heos(self.heos_host)
        if not self.heos_pid:
            return False, "Connect a HEOS speaker first"
        enc = urllib.parse.quote(url, safe="")
        resp = await self._heos_cmd(f"heos://browse/play_stream?pid={self.heos_pid}&url={enc}")
        if resp:
            return True, f"Casting to {self.heos_name}"
        return False, "HEOS play_stream failed"

    # -------------------------------------------------------------------------
    # TARGET 3: BLUETOOTH SPEAKER (BlueZ bluetoothctl + mpv IPC)
    # -------------------------------------------------------------------------
    async def scan_bluetooth(self) -> list[dict[str, Any]]:
        if self.mock:
            return self.bt_devices
        try:
            proc = await asyncio.create_subprocess_exec(
                "bash", "-c", "bluetoothctl --timeout 5 scan on >/dev/null 2>&1; bluetoothctl devices",
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
            )
            out_b, _ = await asyncio.wait_for(proc.communicate(), timeout=10.0)
            devs: list[dict[str, Any]] = []
            for line in out_b.decode("utf-8", errors="replace").splitlines():
                m = re.match(r"Device\s+([0-9A-F:]{17})\s+(.+)", line.strip())
                if m:
                    mac, name = m.group(1), m.group(2).strip()
                    devs.append({"mac": mac, "name": name, "connected": mac == self.bt_mac and self.bt_connected})
            self.bt_devices = devs
            self.status = f"Found {len(devs)} Bluetooth device(s)"
        except Exception as exc:
            self.status = f"Bluetooth scan error: {exc}"
        self._notify()
        return self.bt_devices

    async def connect_bluetooth(self, mac: str) -> tuple[bool, str]:
        mac = mac.strip().upper()
        if not mac:
            return False, "Select a Bluetooth speaker"
        if self.mock:
            self.bt_mac = mac
            self.bt_connected = True
            d = next((x for x in self.bt_devices if x["mac"] == mac), None)
            self.bt_name = d["name"] if d else mac
            for x in self.bt_devices:
                x["connected"] = x["mac"] == mac
            self._notify()
            return True, f"Connected to {self.bt_name}"
        try:
            cmd = f"bluetoothctl pair {mac}; bluetoothctl trust {mac}; bluetoothctl connect {mac}"
            proc = await asyncio.create_subprocess_exec("bash", "-c", cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
            out_b, err_b = await asyncio.wait_for(proc.communicate(), timeout=18.0)
            ok = proc.returncode == 0 or b"Connection successful" in out_b
            self.bt_connected = ok
            if ok:
                self.bt_mac = mac
                d = next((x for x in self.bt_devices if x["mac"] == mac), None)
                self.bt_name = d["name"] if d else mac
                self.status = f"Bluetooth connected: {self.bt_name}"
            else:
                self.status = f"BT connect failed: {(err_b or out_b).decode('utf-8', errors='replace')[:60]}"
            self._notify()
            return ok, self.status
        except Exception as exc:
            return False, f"Bluetooth error: {exc}"

    async def _stop_mpv(self) -> None:
        if self._mpv_proc and self._mpv_proc.returncode is None:
            try:
                self._mpv_proc.terminate()
                await asyncio.wait_for(self._mpv_proc.wait(), timeout=2.0)
            except Exception:
                try:
                    self._mpv_proc.kill()
                except Exception:
                    pass
        self._mpv_proc = None

    async def _bt_play_url(self, url: str) -> tuple[bool, str]:
        if self.mock:
            return True, "Mock Bluetooth"
        await self._stop_mpv()
        try:
            Path(self._mpv_sock).unlink(missing_ok=True)
            self._mpv_proc = await asyncio.create_subprocess_exec(
                "mpv", "--no-video", "--no-terminal",
                f"--volume={self.volume}",
                f"--input-ipc-server={self._mpv_sock}",
                url,
                stdout=asyncio.subprocess.DEVNULL,
                stderr=asyncio.subprocess.DEVNULL,
            )
            return True, f"Playing on {self.bt_name or 'Bluetooth'}"
        except FileNotFoundError:
            return False, "Install mpv (sudo apt-get install -y mpv) for Bluetooth playback"
        except Exception as exc:
            return False, f"Bluetooth playback error: {exc}"

    async def _mpv_ipc(self, payload: dict[str, Any]) -> None:
        try:
            reader, writer = await asyncio.open_unix_connection(self._mpv_sock)
            writer.write((json.dumps(payload) + "\n").encode("utf-8"))
            await writer.drain()
            writer.close()
        except Exception:
            pass

    # -------------------------------------------------------------------------
    # SNAPSHOT FOR QML & WEB CONSOLE
    # -------------------------------------------------------------------------
    def as_dict(self) -> dict[str, Any]:
        cur = self.current_track()
        return {
            "loggedIn": self.logged_in,
            "account": self.account,
            "browseTab": self.browse_tab,
            "searchFilter": self.search_filter,
            "searchQuery": self.search_query,
            "collectionTitle": self.active_collection_title,
            "playlists": self.playlists[:20],
            "tracks": self.tracks[:20],
            "queue": self.queue[:25],
            "queueIndex": self.queue_index,
            "nowPlaying": cur,
            "playState": self.play_state,
            "shuffle": self.shuffle,
            "repeat": self.repeat,
            "volume": self.volume,
            "busy": self.busy,
            "status": self.status,
            "activeTarget": self.active_target,
            "activeTargetLabel": self.active_target_label(),
            "castDevices": self.cast_devices,
            "activeCastName": self.active_cast_name,
            "heosHost": self.heos_host,
            "heosConnected": self.heos_connected,
            "heosPlayers": self.heos_players,
            "heosPid": self.heos_pid,
            "heosName": self.heos_name,
            "btDevices": self.bt_devices,
            "btMac": self.bt_mac,
            "btName": self.bt_name,
            "btConnected": self.bt_connected,
        }
