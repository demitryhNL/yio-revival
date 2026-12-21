"""Main entry point for YIO Remote v1 Revival (Pi Zero W framebuffer or Linux desktop preview)."""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
from pathlib import Path

from yio_revival.config import AppConfig
from yio_revival.controller import RemoteCore, build_qt_bridge


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="YIO Remote v1 Revival (Hue + Android TV + Local Apps)")
    parser.add_argument("--mock", action="store_true", help="Mock hardware, Hue Bridge, and Android TV (desktop preview)")
    parser.add_argument("--mock-hw", action="store_true", help="Force mock YIO hardware (desktop testing with real LAN devices)")
    parser.add_argument("--mock-hue", action="store_true", help="Use offline mock Philips Hue Bridge")
    parser.add_argument("--mock-tv", action="store_true", help="Use offline mock Android TV")
    parser.add_argument("--config-dir", type=Path, default=None, help="Override config directory")
    parser.add_argument("--debug", action="store_true", help="Enable verbose debug logging")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(
        level=logging.DEBUG if args.debug else logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )

    cfg, cfg_path = AppConfig.load(args.config_dir)

    repo_root = Path(__file__).resolve().parents[2]
    app_dirs = [
        repo_root / "apps",
        cfg_path.parent / "apps",
        Path("/opt/yio/apps"),
    ]

    # On Pi Zero W headless console (no DISPLAY/WAYLAND_DISPLAY), default to linuxfb + Goodix touch
    if not os.environ.get("DISPLAY") and not os.environ.get("WAYLAND_DISPLAY"):
        touch_spec = f"{cfg.hardware.touch_device}:{cfg.hardware.touch_params}"
        os.environ.setdefault("QT_QPA_PLATFORM", "linuxfb:fb=/dev/fb0")
        os.environ.setdefault("QT_QPA_FB_DISABLE_INPUT", "1")
        os.environ.setdefault("QT_QPA_GENERIC_PLUGINS", f"evdevtouch:{touch_spec}")
        os.environ.setdefault("QT_QPA_EVDEV_TOUCHSCREEN_PARAMETERS", touch_spec)

    os.environ.setdefault("QT_QUICK_CONTROLS_STYLE", "Material")
    os.environ.setdefault("QT_QUICK_CONTROLS_MATERIAL_THEME", "Dark")
    os.environ.setdefault("QT_QUICK_CONTROLS_MATERIAL_ACCENT", "#38bdf8")

    from PyQt5.QtCore import QUrl
    from PyQt5.QtGui import QGuiApplication
    from PyQt5.QtQml import QQmlApplicationEngine

    qt_app = QGuiApplication(sys.argv)
    core = RemoteCore(
        config=cfg,
        config_path=cfg_path,
        app_dirs=app_dirs,
        mock_hw=args.mock or args.mock_hw,
        mock_hue=args.mock or args.mock_hue,
        mock_tv=args.mock or args.mock_tv,
    )
    bridge = build_qt_bridge(core)

    engine = QQmlApplicationEngine()
    engine.rootContext().setContextProperty("bridge", bridge)
    qml_path = Path(__file__).resolve().parent / "ui" / "Main.qml"
    engine.load(QUrl.fromLocalFile(str(qml_path)))

    if not engine.rootObjects():
        logging.error("Failed to load QML interface at %s", qml_path)
        return 1

    core.start()

    # Allow clean Ctrl+C exit
    signal.signal(signal.SIGINT, lambda *_: qt_app.quit())
    exit_code = qt_app.exec_()
    core.stop()
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
