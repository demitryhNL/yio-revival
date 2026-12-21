"""Persistent JSON configuration for YIO Remote v1 Revival."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_CONFIG_DIR = Path.home() / ".config" / "yio-revival"

WEATHER_CITIES: dict[str, tuple[float, float]] = {
    "Amsterdam": (52.3676, 4.9041),
    "Rotterdam": (51.9244, 4.4777),
    "Utrecht": (52.0907, 5.1214),
    "Eindhoven": (51.4416, 5.4697),
    "London": (51.5072, -0.1276),
    "New York": (40.7128, -74.0060),
}


@dataclass
class HueConfig:
    bridge_ip: str = ""
    app_key: str = ""
    primary_room_name: str = "Living Room"


@dataclass
class TvConfig:
    host: str = ""
    name: str = "Android TV"
    cert_file: str = ""
    key_file: str = ""


@dataclass
class HardwareConfig:
    auto_brightness: bool = True
    manual_brightness: int = 80
    haptics_enabled: bool = True
    haptic_strength: str = "medium"  # soft | medium | strong
    sleep_timeout_sec: int = 25      # 0 = Never
    long_press_ms: int = 500         # 300 | 500 | 800
    proximity_wake: bool = True
    dock_standby_clock: bool = True
    keep_awake_on_dock: bool = True
    low_battery_pct: int = 15        # 10 | 15 | 20
    channel_rocker_action: str = "hue_dim"  # hue_dim | tv_channel | tv_volume
    hold_mute_action: str = "toggle_room"   # toggle_room | movie_mode | all_off
    touch_device: str = "/dev/input/event0"
    touch_params: str = "rotate=90:invertx"


@dataclass
class UiConfig:
    accent_hex: str = "#38bdf8"
    default_tab: int = 0             # 0=Lights, 1=TV, 2=Apps
    clock_24h: bool = True
    temp_unit: str = "C"             # C | F
    weather_city: str = "Amsterdam"
    weather_lat: float = 52.3676
    weather_lon: float = 4.9041
    notes_web_editor: bool = True


@dataclass
class AppConfig:
    hue: HueConfig = field(default_factory=HueConfig)
    tv: TvConfig = field(default_factory=TvConfig)
    hardware: HardwareConfig = field(default_factory=HardwareConfig)
    ui: UiConfig = field(default_factory=UiConfig)

    @classmethod
    def load(cls, config_dir: Path | None = None) -> tuple["AppConfig", Path]:
        cfg_dir = config_dir or DEFAULT_CONFIG_DIR
        cfg_dir.mkdir(parents=True, exist_ok=True)
        cfg_path = cfg_dir / "config.json"

        cfg = cls()
        cfg.tv.cert_file = str(cfg_dir / "atv_cert.pem")
        cfg.tv.key_file = str(cfg_dir / "atv_key.pem")

        if cfg_path.exists():
            try:
                raw = json.loads(cfg_path.read_text(encoding="utf-8"))
                cfg._merge_dict(raw)
            except (json.JSONDecodeError, OSError):
                pass
        return cfg, cfg_path

    def _merge_dict(self, raw: dict[str, Any]) -> None:
        for section_name, section_obj in (
            ("hue", self.hue),
            ("tv", self.tv),
            ("hardware", self.hardware),
            ("ui", self.ui),
        ):
            sub = raw.get(section_name)
            if isinstance(sub, dict):
                for k, v in sub.items():
                    if hasattr(section_obj, k):
                        setattr(section_obj, k, v)

    def reset_preferences(self) -> None:
        """Reset display, button, power, and UI settings while keeping Hue/TV pairing."""
        self.hardware = HardwareConfig()
        self.ui = UiConfig()
        self.hue.primary_room_name = "Living Room"

    def save(self, cfg_path: Path) -> None:
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = cfg_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        tmp.replace(cfg_path)
