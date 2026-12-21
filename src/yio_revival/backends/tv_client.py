"""Android TV Remote Protocol v2 Client (androidtvremote2) + Desktop Mock."""

from __future__ import annotations

import asyncio
import logging
import ssl
from pathlib import Path
from typing import Any, Callable

from yio_revival.models import TvState

log = logging.getLogger(__name__)


class BaseTvClient:
    """Common interface for Android TV Remote v2 and MockTvClient."""

    def __init__(self) -> None:
        self.state = TvState()
        self.on_state_changed: Callable[[], None] | None = None

    def _notify(self) -> None:
        if self.on_state_changed:
            self.on_state_changed()

    async def start(self) -> None:
        pass

    async def stop(self) -> None:
        pass

    async def discover_tv(self) -> tuple[str, str]:
        return ("", "")

    async def start_pairing(self, host: str) -> tuple[bool, str]:
        return (False, "Not implemented")

    async def finish_pairing(self, pin: str) -> tuple[bool, str]:
        return (False, "Not implemented")

    async def send_key(self, key_code: str) -> None:
        pass

    async def launch_app(self, app_name: str, app_url: str) -> None:
        pass


class MockTvClient(BaseTvClient):
    """Offline mock Android TV for testing on Linux desktop away from home."""

    def __init__(self) -> None:
        super().__init__()
        self.state = TvState(
            connected=True,
            paired=True,
            host="192.168.1.88 (Mock)",
            name="Living Room TV",
            power_on=True,
            volume=35,
            muted=False,
            current_app="Home",
        )
        self._pending_pin = "123456"

    async def start(self) -> None:
        self._notify()

    async def discover_tv(self) -> tuple[str, str]:
        return ("192.168.1.88", "Living Room TV")

    async def start_pairing(self, host: str) -> tuple[bool, str]:
        self.state.host = f"{host} (Mock)"
        self._pending_pin = "123456"
        return (True, "Mock TV PIN is 123456")

    async def finish_pairing(self, pin: str) -> tuple[bool, str]:
        if pin.strip() == self._pending_pin:
            self.state.paired = True
            self.state.connected = True
            self._notify()
            return (True, "Paired with Mock Android TV")
        return (False, f"Invalid PIN (enter {self._pending_pin})")

    async def send_key(self, key_code: str) -> None:
        log.info("[MOCK TV] send_key(%s)", key_code)
        if key_code == "POWER":
            self.state.power_on = not self.state.power_on
        else:
            self.state.power_on = True
            if key_code == "VOLUME_UP":
                self.state.muted = False
                self.state.volume = min(100, self.state.volume + 5)
            elif key_code == "VOLUME_DOWN":
                self.state.muted = False
                self.state.volume = max(0, self.state.volume - 5)
            elif key_code == "MUTE":
                self.state.muted = not self.state.muted
            elif key_code in ("HOME", "BACK"):
                self.state.current_app = "Home"
        self._notify()

    async def launch_app(self, app_name: str, app_url: str) -> None:
        log.info("[MOCK TV] launch_app(%s -> %s)", app_name, app_url)
        self.state.power_on = True
        self.state.current_app = "Home" if app_url == "HOME" else app_name
        self._notify()


class AndroidTvRemoteV2Client(BaseTvClient):
    """Real Android TV / Google TV client using androidtvremote2 (same protocol as Google TV app)."""

    def __init__(self, host: str, cert_file: str, key_file: str, name: str = "Android TV") -> None:
        super().__init__()
        self.state.host = host
        self.state.name = name
        self.cert_file = cert_file
        self.key_file = key_file
        self._remote: Any = None
        self._pair_lock = asyncio.Lock()

    def _clear_invalid_cert_pair(self) -> None:
        """Delete stale/corrupt/mismatched cert+key files so androidtvremote2 regenerates a clean pair."""
        cert_p = Path(self.cert_file)
        key_p = Path(self.key_file)
        cert_p.parent.mkdir(parents=True, exist_ok=True)
        if not cert_p.exists() and not key_p.exists():
            return
        if cert_p.exists() != key_p.exists():
            log.warning("Removing incomplete Android TV cert/key pair")
            cert_p.unlink(missing_ok=True)
            key_p.unlink(missing_ok=True)
            return
        try:
            ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            ctx.load_cert_chain(str(cert_p), str(key_p))
        except Exception as exc:
            log.warning("Removing mismatched/corrupt Android TV cert/key pair (%s)", exc)
            cert_p.unlink(missing_ok=True)
            key_p.unlink(missing_ok=True)

    def _build_remote(self, host: str):
        from androidtvremote2 import AndroidTVRemote

        return AndroidTVRemote(
            client_name="YIO Remote v1",
            certfile=self.cert_file,
            keyfile=self.key_file,
            host=host,
        )

    def _attach_callbacks(self, remote: Any) -> None:
        def on_is_on(is_on: bool) -> None:
            self.state.power_on = bool(is_on)
            self._notify()

        def on_current_app(app: str) -> None:
            self.state.current_app = app or "Home"
            self._notify()

        def on_volume(vol_info: dict[str, Any]) -> None:
            if "level" in vol_info:
                self.state.volume = int(vol_info["level"])
            if "max" in vol_info and vol_info["max"]:
                self.state.max_volume = int(vol_info["max"])
            if "muted" in vol_info:
                self.state.muted = bool(vol_info["muted"])
            self._notify()

        def on_available(avail: bool) -> None:
            self.state.connected = bool(avail)
            self._notify()

        remote.add_is_on_updated_callback(on_is_on)
        remote.add_current_app_updated_callback(on_current_app)
        remote.add_volume_info_updated_callback(on_volume)
        remote.add_is_available_updated_callback(on_available)

    async def discover_tv(self) -> tuple[str, str]:
        """Discover Android TV on LAN via Zeroconf (_androidtvremote2._tcp.local.)."""
        try:
            from zeroconf import ServiceBrowser, ServiceListener, Zeroconf

            found: list[tuple[str, str]] = []

            class _Listener(ServiceListener):
                def add_service(self, zc: Zeroconf, type_: str, name: str) -> None:
                    info = zc.get_service_info(type_, name)
                    if info and info.parsed_addresses():
                        ip = info.parsed_addresses()[0]
                        friendly = name.split(".")[0]
                        found.append((ip, friendly))

                def update_service(self, zc: Zeroconf, type_: str, name: str) -> None:
                    pass

                def remove_service(self, zc: Zeroconf, type_: str, name: str) -> None:
                    pass

            zc = Zeroconf()
            try:
                ServiceBrowser(zc, "_androidtvremote2._tcp.local.", _Listener())
                await asyncio.sleep(2.5)
            finally:
                zc.close()

            if found:
                return found[0]
        except Exception as exc:
            log.warning("Android TV Zeroconf discovery failed: %s", exc)
        return (self.state.host, self.state.name)

    async def start(self) -> None:
        if not self.state.host:
            return
        if not (Path(self.cert_file).exists() and Path(self.key_file).exists()):
            log.info("Android TV not paired yet (no cert at %s)", self.cert_file)
            return
        try:
            self._remote = self._build_remote(self.state.host)
            self._attach_callbacks(self._remote)
            await self._remote.async_connect()
            self._remote.keep_reconnecting()
            self.state.paired = True
            self.state.connected = True
            self._notify()
        except Exception as exc:
            log.warning("Android TV connect failed (%s); may need re-pairing", exc)
            self.state.connected = False
            self._notify()

    async def stop(self) -> None:
        if self._remote:
            try:
                self._remote.disconnect()
            except Exception:
                pass
            self._remote = None

    async def start_pairing(self, host: str) -> tuple[bool, str]:
        self.state.host = host.strip()
        async with self._pair_lock:
            try:
                await self.stop()
                self._clear_invalid_cert_pair()
                self._remote = self._build_remote(self.state.host)
                await self._remote.async_generate_cert_if_missing()
                await self._remote.async_start_pairing()
                return (True, "Check TV screen for 6-digit PIN")
            except ssl.SSLError as exc:
                # One clean retry with freshly regenerated cert/key pair
                log.warning("Android TV SSL error (%s); regenerating cert/key pair", exc)
                Path(self.cert_file).unlink(missing_ok=True)
                Path(self.key_file).unlink(missing_ok=True)
                try:
                    self._remote = self._build_remote(self.state.host)
                    await self._remote.async_generate_cert_if_missing()
                    await self._remote.async_start_pairing()
                    return (True, "Check TV screen for 6-digit PIN")
                except Exception as exc2:
                    return (False, f"Pairing start failed: {exc2}")
            except Exception as exc:
                return (False, f"Pairing start failed: {exc}")

    async def finish_pairing(self, pin: str) -> tuple[bool, str]:
        if not self._remote:
            return (False, "Start pairing first")
        try:
            await self._remote.async_finish_pairing(pin.strip())
            self._attach_callbacks(self._remote)
            await self._remote.async_connect()
            self._remote.keep_reconnecting()
            self.state.paired = True
            self.state.connected = True
            self._notify()
            return (True, f"Paired with {self.state.host}")
        except Exception as exc:
            return (False, f"PIN rejected: {exc}")

    async def send_key(self, key_code: str) -> None:
        if not self._remote:
            return
        try:
            self._remote.send_key_command(key_code)
        except Exception as exc:
            log.warning("Android TV send_key(%s) failed: %s", key_code, exc)

    async def launch_app(self, app_name: str, app_url: str) -> None:
        if not self._remote:
            return
        try:
            if app_url == "HOME":
                self._remote.send_key_command("HOME")
            else:
                self._remote.send_launch_app_command(app_url)
        except Exception as exc:
            log.warning("Android TV launch_app(%s) failed: %s", app_name, exc)
