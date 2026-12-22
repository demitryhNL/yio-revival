"""Household utility services for YIO Remote v1 Revival (Netherlands-tuned, zero-HA, low-RAM).

Includes:
  1. Pure-Python ISO/IEC 18004 QR Code SVG generator for Guest Wi-Fi (`WIFI:T:WPA;S:...;P:...;;`)
  2. EnergyAndP1Service:
       - Dynamic Dutch hourly electricity prices via EnergyZero Public API v1 (all-in incl. tax & BTW)
       - Local HomeWizard P1 Meter live watts, solar export & totals (`http://<ip>/api/v1/data` + mDNS discovery)
  3. AfvalService:
       - Afvalportaal Oude IJsselstreek (KlikoGroep) live waste pickup calendar for postcode + huisnummer
         (defaults to Schoolstraat 13A, 7064GM Silvolde) with Today/Tomorrow reminder pill.
"""

from __future__ import annotations

import asyncio
import datetime
import logging
import urllib.parse
from typing import Any, Callable
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

NL_TZ = ZoneInfo("Europe/Amsterdam")

# =============================================================================
# 1. PURE-PYTHON ISO/IEC 18004 QR CODE GENERATOR (BYTE MODE, EC LEVEL L, V1-V6)
# =============================================================================
# (version, total_codewords, ec_codewords_per_block, num_blocks, alignment_centers)
_QR_VERSIONS: list[tuple[int, int, int, int, list[int]]] = [
    (1,  26,  7, 1, []),
    (2,  44, 10, 1, [6, 18]),
    (3,  70, 15, 1, [6, 22]),
    (4, 100, 20, 1, [6, 26]),
    (5, 134, 26, 1, [6, 30]),
    (6, 172, 18, 2, [6, 34]),
]

# Precompute GF(256) exp/log tables with primitive polynomial 0x11D
_GF_EXP = [0] * 512
_GF_LOG = [0] * 256
_x = 1
for _i in range(255):
    _GF_EXP[_i] = _x
    _GF_LOG[_x] = _i
    _x <<= 1
    if _x & 0x100:
        _x ^= 0x11D
for _i in range(255, 512):
    _GF_EXP[_i] = _GF_EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _GF_EXP[_GF_LOG[a] + _GF_LOG[b]]


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = [1]
    for i in range(ec_len):
        nxt = [0] * (len(gen) + 1)
        factor = _GF_EXP[i]
        for j, g in enumerate(gen):
            nxt[j] ^= g
            nxt[j + 1] ^= _gf_mul(g, factor)
        gen = nxt
    rem = [0] * ec_len
    for b in data:
        lead = b ^ rem[0]
        rem = rem[1:] + [0]
        if lead:
            for j in range(ec_len):
                rem[j] ^= _gf_mul(gen[j + 1], lead)
    return rem


def _format_bits(mask: int) -> int:
    # EC Level L = 01 (2 bits) + mask (3 bits) -> 15-bit BCH(15,5) XOR 0x5412
    data = (0b01 << 3) | (mask & 7)
    rem = data << 10
    for i in range(4, -1, -1):
        if rem & (1 << (i + 10)):
            rem ^= 0x537 << i
    return ((data << 10) | rem) ^ 0x5412


def encode_qr_matrix(text: str) -> list[list[bool]]:
    """Encode UTF-8 text (up to 134 bytes) into a standard ISO/IEC 18004 QR boolean matrix."""
    payload = text.encode("utf-8")
    chosen = None
    for ver, total_cw, ec_cw, blocks, align in _QR_VERSIONS:
        data_cap = total_cw - ec_cw * blocks
        # Byte mode header = 4 bits mode + 8 bits length + payload + up to 4 bits terminator
        if len(payload) + 2 <= data_cap:
            chosen = (ver, total_cw, ec_cw, blocks, align, data_cap)
            break
    if chosen is None:
        payload = payload[:134]
        ver, total_cw, ec_cw, blocks, align = _QR_VERSIONS[-1]
        data_cap = total_cw - ec_cw * blocks
    else:
        ver, total_cw, ec_cw, blocks, align, data_cap = chosen

    # Build bit stream: 0100 (byte mode), 8-bit length, payload bytes, terminator, pad bytes
    bits: list[int] = []
    def _push(val: int, width: int) -> None:
        for shift in range(width - 1, -1, -1):
            bits.append((val >> shift) & 1)

    _push(0b0100, 4)
    _push(len(payload), 8)
    for b in payload:
        _push(b, 8)
    max_bits = data_cap * 8
    _push(0, min(4, max_bits - len(bits)))
    while len(bits) % 8 != 0:
        bits.append(0)
    data_cw = [sum(bits[i + k] << (7 - k) for k in range(8)) for i in range(0, len(bits), 8)]
    pad_idx = 0
    while len(data_cw) < data_cap:
        data_cw.append(0xEC if pad_idx % 2 == 0 else 0x11)
        pad_idx += 1

    # Split into blocks and interleave data + RS EC codewords
    block_size = data_cap // blocks
    d_blocks = [data_cw[i * block_size:(i + 1) * block_size] for i in range(blocks)]
    e_blocks = [_rs_remainder(b, ec_cw) for b in d_blocks]
    codewords: list[int] = []
    for i in range(block_size):
        for b in d_blocks:
            codewords.append(b[i])
    for i in range(ec_cw):
        for e in e_blocks:
            codewords.append(e[i])

    size = 17 + 4 * ver
    grid: list[list[bool]] = [[False] * size for _ in range(size)]
    func: list[list[bool]] = [[False] * size for _ in range(size)]

    def _set_func(r: int, c: int, val: bool) -> None:
        if 0 <= r < size and 0 <= c < size:
            grid[r][c] = val
            func[r][c] = True

    # Finder patterns + separators
    for fr, fc in ((0, 0), (0, size - 7), (size - 7, 0)):
        for dr in range(-1, 8):
            for dc in range(-1, 8):
                r, c = fr + dr, fc + dc
                if 0 <= r < size and 0 <= c < size:
                    in_outer = 0 <= dr <= 6 and 0 <= dc <= 6
                    on_border = dr in (0, 6) or dc in (0, 6)
                    in_core = 2 <= dr <= 4 and 2 <= dc <= 4
                    _set_func(r, c, in_outer and (on_border or in_core))

    # Alignment patterns
    for ar in align:
        for ac in align:
            if func[ar][ac]:
                continue
            for dr in range(-2, 3):
                for dc in range(-2, 3):
                    _set_func(ar + dr, ac + dc, max(abs(dr), abs(dc)) != 1)

    # Timing patterns & dark module
    for i in range(8, size - 8):
        if not func[6][i]:
            _set_func(6, i, i % 2 == 0)
        if not func[i][6]:
            _set_func(i, 6, i % 2 == 0)
    _set_func(4 * ver + 9, 8, True)

    # Reserve format info areas
    for i in range(9):
        if i != 6:
            func[8][i] = True
            func[i][8] = True
    for i in range(8):
        func[8][size - 1 - i] = True
        func[size - 1 - i][8] = True

    # Place data bits in standard upward/downward 2-column zigzag
    all_bits = [(cw >> shift) & 1 for cw in codewords for shift in range(7, -1, -1)]
    bit_i = 0
    upward = True
    col = size - 1
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if upward else range(size)
        for r in rows:
            for dc in (0, -1):
                c = col + dc
                if not func[r][c]:
                    grid[r][c] = bool(all_bits[bit_i]) if bit_i < len(all_bits) else False
                    bit_i += 1
        upward = not upward
        col -= 2

    # Evaluate masks 0..7 and pick lowest penalty (simplified balance + run penalty)
    mask_fns = [
        lambda r, c: (r + c) % 2 == 0,
        lambda r, c: r % 2 == 0,
        lambda r, c: c % 3 == 0,
        lambda r, c: (r + c) % 3 == 0,
        lambda r, c: (r // 2 + c // 3) % 2 == 0,
        lambda r, c: (r * c) % 2 + (r * c) % 3 == 0,
        lambda r, c: ((r * c) % 2 + (r * c) % 3) % 2 == 0,
        lambda r, c: ((r + c) % 2 + (r * c) % 3) % 2 == 0,
    ]

    best_mask = 0
    best_grid: list[list[bool]] | None = None
    best_score = 10**9
    for m_idx, m_fn in enumerate(mask_fns):
        cand = [
            [grid[r][c] ^ (not func[r][c] and m_fn(r, c)) for c in range(size)]
            for r in range(size)
        ]
        # Write format bits per ISO/IEC 18004 Figure 25 (MSB=bit14 .. LSB=bit0)
        fb = _format_bits(m_idx)
        for i in range(6):
            cand[8][i] = bool((fb >> (14 - i)) & 1)
        cand[8][7] = bool((fb >> 8) & 1)
        cand[8][8] = bool((fb >> 7) & 1)
        cand[7][8] = bool((fb >> 6) & 1)
        for i in range(6):
            cand[5 - i][8] = bool((fb >> (5 - i)) & 1)
        # Second copy: bottom-left vertical (bit 14 at size-1 .. bit 8 at size-7) + top-right horizontal (bit 7..0)
        for i in range(7):
            cand[size - 1 - i][8] = bool((fb >> (14 - i)) & 1)
        for i in range(8):
            cand[8][size - 8 + i] = bool((fb >> (7 - i)) & 1)
        cand[size - 8][8] = True  # fixed dark module

        # Score: run lengths + dark/light balance
        score = 0
        dark = 0
        for r in range(size):
            run = 1
            for c in range(size):
                if cand[r][c]:
                    dark += 1
                if c > 0 and cand[r][c] == cand[r][c - 1]:
                    run += 1
                    if run == 5:
                        score += 3
                    elif run > 5:
                        score += 1
                else:
                    run = 1
        score += abs(dark * 2 - size * size)
        if score < best_score:
            best_score = score
            best_mask = m_idx
            best_grid = cand
    assert best_grid is not None
    return best_grid


def _escape_wifi_qr(val: str) -> str:
    for ch in ("\\", ";", ",", ":", '"'):
        val = val.replace(ch, "\\" + ch)
    return val


def build_wifi_qr_svg_uri(ssid: str, password: str = "", security: str = "WPA") -> str:
    """Return a crisp white-on-quiet-zone SVG data URI for scanning Guest Wi-Fi on any phone."""
    ssid = (ssid or "").strip()
    if not ssid:
        return ""
    sec = "nopass" if (security == "nopass" or not password) else "WPA"
    payload = f"WIFI:T:{sec};S:{_escape_wifi_qr(ssid)};P:{_escape_wifi_qr(password)};;"
    mat = encode_qr_matrix(payload)
    n = len(mat)
    quiet = 2
    total = n + quiet * 2
    rects = []
    for r in range(n):
        for c in range(n):
            if mat[r][c]:
                rects.append(f"M{c + quiet} {r + quiet}h1v1h-1z")
    svg = (
        f"<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 {total} {total}' shape-rendering='crispEdges'>"
        f"<rect width='{total}' height='{total}' fill='#ffffff'/>"
        f"<path d='{''.join(rects)}' fill='#0b0e14'/></svg>"
    )
    return "data:image/svg+xml;utf8," + urllib.parse.quote(svg, safe="")


# =============================================================================
# 2. LIVE ENERGY (ENERGYZERO NL PRICES + HOMEWIZARD P1 METER)
# =============================================================================
class EnergyAndP1Service:
    """Fetches dynamic NL electricity prices (EnergyZero Public API v1) + local HomeWizard P1 Meter."""

    def __init__(self, p1_host: str = "", mock: bool = False) -> None:
        self.p1_host = p1_host.strip()
        self.mock = mock
        self.on_state_changed: Callable[[], None] | None = None

        self.prices_data: dict[str, Any] = {
            "available": mock,
            "currentPriceEur": 0.22 if mock else 0.0,
            "cheapestHour": "14:00" if mock else "",
            "cheapestPriceEur": 0.14 if mock else 0.0,
            "highestPriceEur": 0.34 if mock else 0.0,
            "avgPriceEur": 0.24 if mock else 0.0,
            "slots": (
                [
                    {"hour": f"{h:02d}:00", "price": round(0.14 + 0.16 * abs((h - 14) / 10.0), 2), "isCurrent": h == 12}
                    for h in range(24)
                ]
                if mock
                else []
            ),
        }
        self.p1_data: dict[str, Any] = {
            "connected": mock,
            "host": p1_host or ("192.168.1.77 (Mock)" if mock else ""),
            "activePowerW": -840 if mock else 0,
            "importKwh": 14210.4 if mock else 0.0,
            "exportKwh": 6120.8 if mock else 0.0,
            "gasM3": 3890.2 if mock else 0.0,
            "tariff": 2 if mock else 1,
            "wifiStrength": 84 if mock else 0,
        }

    def _notify(self) -> None:
        if self.on_state_changed:
            self.on_state_changed()

    @staticmethod
    def parse_energyzero_prices(raw: dict[str, Any], now_utc: datetime.datetime | None = None) -> dict[str, Any]:
        """Parse EnergyZero `/public/v1/prices` JSON into current, cheapest upcoming, and today's 24h slots."""
        now = now_utc or datetime.datetime.now(datetime.timezone.utc)
        now_nl = now.astimezone(NL_TZ)
        today_nl = now_nl.date()

        entries = raw.get("all_in_with_vat") or raw.get("base_with_vat") or []
        today_slots: list[dict[str, Any]] = []
        upcoming: list[tuple[str, float]] = []
        current_price: float | None = None

        for item in entries:
            st_s = item.get("start")
            en_s = item.get("end")
            val_s = (item.get("price") or {}).get("value")
            if not (st_s and en_s and val_s is not None):
                continue
            try:
                st = datetime.datetime.fromisoformat(st_s.replace("Z", "+00:00"))
                en = datetime.datetime.fromisoformat(en_s.replace("Z", "+00:00"))
                price = round(float(val_s), 4)
            except (ValueError, TypeError):
                continue

            st_nl = st.astimezone(NL_TZ)
            is_cur = st <= now < en
            if is_cur:
                current_price = price

            if st_nl.date() == today_nl:
                today_slots.append({
                    "hour": st_nl.strftime("%H:%M"),
                    "price": round(price, 3),
                    "isCurrent": is_cur,
                })
            if en > now and (st_nl.date() == today_nl or st_nl.date() == today_nl + datetime.timedelta(days=1)):
                upcoming.append((st_nl.strftime("%H:%M"), price))

        if not today_slots and not upcoming:
            return {"available": False, "currentPriceEur": 0.0, "cheapestHour": "", "cheapestPriceEur": 0.0, "highestPriceEur": 0.0, "avgPriceEur": 0.0, "slots": []}

        pool = upcoming if upcoming else [(s["hour"], s["price"]) for s in today_slots]
        cheapest_h, cheapest_p = min(pool, key=lambda x: x[1])
        all_p = [s["price"] for s in today_slots] or [p for _, p in pool]
        if current_price is None:
            current_price = pool[0][1]

        return {
            "available": True,
            "currentPriceEur": round(current_price, 2),
            "cheapestHour": cheapest_h,
            "cheapestPriceEur": round(cheapest_p, 2),
            "highestPriceEur": round(max(all_p), 2),
            "avgPriceEur": round(sum(all_p) / len(all_p), 2),
            "slots": today_slots,
        }

    async def refresh_prices(self) -> dict[str, Any]:
        if self.mock:
            return self.prices_data
        try:
            import aiohttp
            today_str = datetime.datetime.now(NL_TZ).strftime("%d-%m-%Y")
            url = (
                "https://public.api.energyzero.nl/public/v1/prices"
                f"?energyType=ENERGY_TYPE_ELECTRICITY&date={today_str}&interval=INTERVAL_HOUR"
            )
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers={"Accept": "application/json"}, timeout=8) as resp:
                    if resp.status == 200:
                        raw = await resp.json()
                        parsed = self.parse_energyzero_prices(raw)
                        if parsed["available"]:
                            self.prices_data = parsed
                            self._notify()
        except Exception as exc:
            log.debug("EnergyZero prices fetch skipped: %s", exc)
        return self.prices_data

    async def discover_p1(self) -> str:
        """Auto-discover HomeWizard P1 Meter on local LAN via mDNS (_hwenergy._tcp.local.)."""
        if self.mock:
            return "192.168.1.77"
        try:
            from zeroconf import ServiceBrowser, ServiceListener, Zeroconf
            found: list[str] = []

            class _Listener(ServiceListener):
                def add_service(self, zc: Zeroconf, type_: str, name: str) -> None:
                    info = zc.get_service_info(type_, name)
                    if info and info.parsed_addresses():
                        found.append(info.parsed_addresses()[0])
                def update_service(self, zc, t, n): pass
                def remove_service(self, zc, t, n): pass

            zc = Zeroconf()
            try:
                ServiceBrowser(zc, "_hwenergy._tcp.local.", _Listener())
                await asyncio.sleep(2.5)
            finally:
                zc.close()
            if found:
                self.p1_host = found[0]
                self.p1_data["host"] = found[0]
                await self.refresh_p1()
                return found[0]
        except Exception as exc:
            log.warning("HomeWizard P1 mDNS discovery failed: %s", exc)
        return self.p1_host

    async def refresh_p1(self) -> dict[str, Any]:
        if self.mock or not self.p1_host:
            return self.p1_data
        try:
            import aiohttp
            url = f"http://{self.p1_host}/api/v1/data"
            async with aiohttp.ClientSession() as session:
                async with session.get(url, timeout=3) as resp:
                    if resp.status == 200:
                        d = await resp.json()
                        new_w = int(round(float(d.get("active_power_w", 0))))
                        old_w = self.p1_data.get("activePowerW", 0)
                        was_conn = self.p1_data.get("connected", False)
                        self.p1_data = {
                            "connected": True,
                            "host": self.p1_host,
                            "activePowerW": new_w,
                            "importKwh": round(float(d.get("total_power_import_kwh", 0.0)), 1),
                            "exportKwh": round(float(d.get("total_power_export_kwh", 0.0)), 1),
                            "gasM3": round(float(d.get("total_gas_m3", 0.0)), 1),
                            "tariff": int(d.get("active_tariff", 1) or 1),
                            "wifiStrength": int(d.get("wifi_strength", 0) or 0),
                        }
                        # Only push QML update when watts moved noticeably (>=15W) or connection changed
                        if not was_conn or abs(new_w - old_w) >= 15:
                            self._notify()
        except Exception as exc:
            log.debug("HomeWizard P1 poll (%s) failed: %s", self.p1_host, exc)
            if self.p1_data.get("connected"):
                self.p1_data["connected"] = False
                self._notify()
        return self.p1_data

    def as_dict(self) -> dict[str, Any]:
        w = self.p1_data.get("activePowerW", 0)
        if abs(w) >= 1000:
            power_label = f"{w / 1000.0:+.2f} kW" if w < 0 else f"{w / 1000.0:.2f} kW"
        else:
            power_label = f"{w} W"
        return {
            "prices": self.prices_data,
            "p1": self.p1_data,
            "powerLabel": power_label,
            "isSolarExport": w < -20,
        }


# =============================================================================
# 3. AFVALKALENDER — AFVALPORTAAL OUDE IJSSELSTREEK (KLIKOGROEP)
# =============================================================================
WASTE_STYLE: dict[str, tuple[str, str]] = {
    "gft+e":   ("GFT+E",   "#22c55e"),
    "gft":     ("GFT",     "#22c55e"),
    "papier":  ("Papier",  "#38bdf8"),
    "pbd":     ("PBD/PMD", "#f97316"),
    "pmd":     ("PMD",     "#f97316"),
    "rest":    ("Restafval", "#94a3b8"),
}

NL_WEEKDAYS = ("Ma", "Di", "Wo", "Do", "Vr", "Za", "Zo")
NL_MONTHS = ("", "jan", "feb", "mrt", "apr", "mei", "jun", "jul", "aug", "sep", "okt", "nov", "dec")


class AfvalService:
    """Afvalportaal Oude IJsselstreek (KlikoGroep ID 454) waste pickup calendar."""

    PROVIDER_URL = "https://cp-oudeijsselstreek.klikocontainermanager.com/MyKliko/wasteCalendarJSON/454"

    def __init__(self, postcode: str = "7064GM", house_number: str = "13A", mock: bool = False) -> None:
        self.postcode = postcode.replace(" ", "").upper()
        self.house_number = house_number.strip().upper()
        self.mock = mock
        self.data: dict[str, Any] = {
            "postcode": self.postcode,
            "houseNumber": self.house_number,
            "reminderActive": mock,
            "reminderText": "Tomorrow: Papier" if mock else "",
            "reminderColor": "#38bdf8" if mock else "#94a3b8",
            "nextSummary": "Tomorrow: Papier" if mock else "",
            "upcoming": (
                [
                    {"date": "2026-12-23", "dateLabel": "Wo 23 dec", "daysAway": 1, "label": "Papier", "color": "#38bdf8"},
                    {"date": "2026-12-28", "dateLabel": "Ma 28 dec", "daysAway": 6, "label": "GFT+E", "color": "#22c55e"},
                    {"date": "2026-12-30", "dateLabel": "Wo 30 dec", "daysAway": 8, "label": "PBD/PMD", "color": "#f97316"},
                    {"date": "2026-12-31", "dateLabel": "Do 31 dec", "daysAway": 9, "label": "Restafval", "color": "#94a3b8"},
                ]
                if mock
                else []
            ),
        }

    @staticmethod
    def parse_kliko_calendar(raw: dict[str, Any], today: datetime.date | None = None) -> dict[str, Any]:
        today_d = today or datetime.datetime.now(NL_TZ).date()
        cal = raw.get("calendar") or {}
        entries: list[dict[str, Any]] = []
        for date_str, types_obj in cal.items():
            if not date_str or not types_obj:
                continue
            try:
                d = datetime.date.fromisoformat(date_str[:10])
            except ValueError:
                continue
            delta = (d - today_d).days
            if delta < 0:
                continue
            keys = list(types_obj.keys()) if isinstance(types_obj, dict) else list(types_obj)
            for k in keys:
                low = str(k).strip().lower()
                label, color = WASTE_STYLE.get(low, (low.upper(), "#a78bfa"))
                entries.append({
                    "date": d.isoformat(),
                    "dateLabel": f"{NL_WEEKDAYS[d.weekday()]} {d.day} {NL_MONTHS[d.month]}",
                    "daysAway": delta,
                    "label": label,
                    "color": color,
                })

        entries.sort(key=lambda e: (e["daysAway"], e["label"]))
        upcoming = entries[:10]

        today_items = [e for e in upcoming if e["daysAway"] == 0]
        tom_items = [e for e in upcoming if e["daysAway"] == 1]

        reminder_active = False
        reminder_text = ""
        reminder_color = "#94a3b8"
        if today_items:
            reminder_active = True
            reminder_text = "Today: " + " + ".join(e["label"] for e in today_items)
            reminder_color = today_items[0]["color"]
        elif tom_items:
            reminder_active = True
            reminder_text = "Tomorrow: " + " + ".join(e["label"] for e in tom_items)
            reminder_color = tom_items[0]["color"]

        next_summary = reminder_text
        if not next_summary and upcoming:
            nxt = upcoming[0]
            next_summary = f"{nxt['dateLabel']}: {nxt['label']}"

        return {
            "reminderActive": reminder_active,
            "reminderText": reminder_text,
            "reminderColor": reminder_color,
            "nextSummary": next_summary,
            "upcoming": upcoming,
        }

    async def refresh(self) -> dict[str, Any]:
        if self.mock or not (self.postcode and self.house_number):
            return self.data
        try:
            import aiohttp
            url = f"{self.PROVIDER_URL}/{self.postcode}/{self.house_number}"
            async with aiohttp.ClientSession() as session:
                async with session.get(url, headers={"User-Agent": "yio-revival"}, timeout=10) as resp:
                    if resp.status == 200:
                        raw = await resp.json()
                        parsed = self.parse_kliko_calendar(raw)
                        parsed["postcode"] = self.postcode
                        parsed["houseNumber"] = self.house_number
                        self.data = parsed
        except Exception as exc:
            log.debug("Oude IJsselstreek Afvalkalender fetch skipped: %s", exc)
        return self.data
