"""Persistent JSON configuration for YIO Remote v1 Revival."""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any


DEFAULT_CONFIG_DIR = Path.home() / ".config" / "yio-revival"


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
    sleep_timeout_sec: int = 25
    long_press_ms: int = 500
    touch_device: str = "/dev/input/event0"
    touch_params: str = "rotate=90:invertx"


@dataclass
class AppConfig:
    hue: HueConfig = field(default_factory=HueConfig)
    tv: TvConfig = field(default_factory=TvConfig)
    hardware: HardwareConfig = field(default_factory=HardwareConfig)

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
        ):
            sub = raw.get(section_name)
            if isinstance(sub, dict):
                for k, v in sub.items():
                    if hasattr(section_obj, k):
                        setattr(section_obj, k, v)

    def save(self, cfg_path: Path) -> None:
        cfg_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = cfg_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")
        tmp.replace(cfg_path)
