"""Domain models and color conversion utilities for Hue CLIP v2, Android TV, and Local Apps."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class HueScene:
    id: str
    name: str
    group_id: str
    accent_hex: str = "#ffbd59"


@dataclass
class HueRoom:
    id: str                # Room resource ID
    grouped_light_id: str  # Grouped light resource ID for control & SSE updates
    name: str
    on: bool = False
    brightness: int = 100  # 1..100
    color_hex: str = "#ffbd59"
    icon: str = "lightbulb"
    light_ids: list[str] = field(default_factory=list)
    scenes: list[HueScene] = field(default_factory=list)


@dataclass
class HueLight:
    id: str                # Individual light resource ID (/clip/v2/resource/light/{id})
    name: str
    room_name: str = ""
    on: bool = False
    brightness: int = 100  # 1..100
    color_hex: str = "#ffbd59"
    supports_color: bool = True
    icon: str = "lightbulb"


@dataclass
class TvState:
    connected: bool = False
    paired: bool = False
    host: str = ""
    name: str = "Android TV"
    power_on: bool = False
    volume: int = 30
    max_volume: int = 100
    muted: bool = False
    current_app: str = "Home"


@dataclass
class BatteryState:
    soc_pct: int = 100
    voltage_mv: int = 4150
    avg_ma: int = 0
    temp_c: float = 25.0
    soh_pct: int = 100
    charging: bool = False


@dataclass
class LocalAppManifest:
    id: str
    name: str
    subtitle: str
    icon: str
    accent_hex: str
    status: str  # "installed" | "placeholder"
    entry_qml: str = ""
    path: str = ""


# Common Android TV app deep-links used by androidtvremote2.send_launch_app_url()
ANDROID_TV_APPS: list[dict[str, str]] = [
    {"name": "Netflix",  "url": "https://www.netflix.com/title", "accent": "#e50914"},
    {"name": "YouTube",  "url": "https://www.youtube.com",       "accent": "#ff2b2b"},
    {"name": "Disney+",  "url": "https://www.disneyplus.com",    "accent": "#1e63ff"},
    {"name": "Plex",     "url": "plex://",                       "accent": "#e5a00d"},
    {"name": "Spotify",  "url": "https://open.spotify.com",      "accent": "#1db954"},
    {"name": "Google TV", "url": "HOME",                         "accent": "#64748b"},
]


def hex_to_cie_xy(hex_color: str) -> tuple[float, float]:
    """Convert #RRGGBB sRGB color to Philips Hue CIE 1931 (x, y) coordinates."""
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i : i + 2], 16) / 255.0 for i in (0, 2, 4))

    def linearize(c: float) -> float:
        return ((c + 0.055) / 1.055) ** 2.4 if c > 0.04045 else c / 12.92

    rl, gl, bl = linearize(r), linearize(g), linearize(b)
    X = rl * 0.664511 + gl * 0.154324 + bl * 0.162028
    Y = rl * 0.283881 + gl * 0.668433 + bl * 0.047685
    Z = rl * 0.000088 + gl * 0.072310 + bl * 0.986039
    total = X + Y + Z
    if total == 0:
        return (0.3127, 0.3290)
    return (round(X / total, 4), round(Y / total, 4))


def cie_xy_to_hex(x: float, y: float, brightness: float = 1.0) -> str:
    """Convert Philips Hue CIE 1931 (x, y) to #RRGGBB for UI tile tinting."""
    if y <= 0.0001:
        return "#ffbd59"
    z = max(0.0, 1.0 - x - y)
    Y = max(0.2, min(1.0, brightness))
    X = (Y / y) * x
    Z = (Y / y) * z

    r = X * 1.656492 - Y * 0.354851 - Z * 0.255038
    g = -X * 0.707196 + Y * 1.655397 + Z * 0.036152
    b = X * 0.051713 - Y * 0.121364 + Z * 1.011530

    max_c = max(r, g, b, 1.0)
    r, g, b = max(0.0, r / max_c), max(0.0, g / max_c), max(0.0, b / max_c)

    def gamma(c: float) -> int:
        v = 12.92 * c if c <= 0.0031308 else 1.055 * (c ** (1.0 / 2.4)) - 0.055
        return max(0, min(255, int(round(v * 255))))

    return f"#{gamma(r):02x}{gamma(g):02x}{gamma(b):02x}"


def mirek_to_hex(mirek: int) -> str:
    """Approximate Hue mirek color temperature (153=6500K cool .. 500=2000K candle) as #RRGGBB."""
    t = max(0.0, min(1.0, (mirek - 153) / (500 - 153)))
    # Interpolate #eef4ff (cool daylight) -> #ff9e3d (warm candle)
    r = int(round(0xEE + (0xFF - 0xEE) * t))
    g = int(round(0xF4 + (0x9E - 0xF4) * t))
    b = int(round(0xFF + (0x3D - 0xFF) * t))
    return f"#{r:02x}{g:02x}{b:02x}"


def guess_room_icon(name: str) -> str:
    n = name.lower()
    if any(k in n for k in ("living", "lounge", "woonkamer", "sofa")):
        return "weekend"
    if any(k in n for k in ("tv", "cinema", "media", "backlight", "play")):
        return "tv"
    if any(k in n for k in ("kitchen", "keuken")):
        return "kitchen"
    if any(k in n for k in ("dining", "eet", "table")):
        return "dining"
    if any(k in n for k in ("bed", "slaap", "master")):
        return "bed"
    if any(k in n for k in ("bath", "bad")):
        return "shower"
    if any(k in n for k in ("office", "desk", "study", "werk")):
        return "computer"
    if any(k in n for k in ("hall", "gang", "entry", "porch")):
        return "door"
    if any(k in n for k in ("garden", "tuin", "patio", "balcon")):
        return "yard"
    return "lightbulb"


TV_APP_CATALOG: list[tuple[tuple[str, ...], str, str, str]] = [
    (("youtube",),              "YouTube",       "#ef4444", "play"),
    (("netflix",),              "Netflix",       "#e50914", "movie"),
    (("disney",),               "Disney+",       "#38bdf8", "star"),
    (("spotify",),              "Spotify",       "#22c55e", "music"),
    (("plex",),                 "Plex",          "#f59e0b", "movie"),
    (("jellyfin",),             "Jellyfin",      "#a855f7", "movie"),
    (("kodi",),                 "Kodi",          "#38bdf8", "movie"),
    (("videoland",),            "Videoland",     "#ef4444", "movie"),
    (("npo",),                  "NPO Start",     "#f97316", "tv"),
    (("ziggo",),                "Ziggo GO",      "#f97316", "tv"),
    (("amazon", "prime"),       "Prime Video",   "#0ea5e9", "movie"),
    (("appletv", "atve"),       "Apple TV+",     "#94a3b8", "tv"),
    (("hbo", "max"),            "Max",           "#6366f1", "movie"),
    (("viaplay",),              "Viaplay",       "#f43f5e", "movie"),
    (("twitch",),               "Twitch",        "#a855f7", "tv"),
    (("home", "launcher", "tvlauncher"), "Home Screen", "#38bdf8", "home"),
]


def describe_tv_app(raw_app: str) -> dict[str, str]:
    """Turn an Android TV package ID or app name into friendly Now Playing cover-art metadata."""
    val = (raw_app or "").strip()
    low = val.lower()
    if not low or low in ("standby", "off"):
        return {"title": "TV Standby", "accentHex": "#475569", "icon": "tv", "packageName": val}
    for keys, title, accent, icon in TV_APP_CATALOG:
        if any(k in low for k in keys):
            return {"title": title, "accentHex": accent, "icon": icon, "packageName": val}
    # Clean unknown package names (e.g. com.example.myapp -> Myapp)
    pretty = val.split(".")[-1].replace("_", " ").replace("-", " ").title() if "." in val else val
    return {"title": pretty or "Android TV", "accentHex": "#38bdf8", "icon": "tv", "packageName": val}

