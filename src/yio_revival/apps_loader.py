"""Modular Local Apps loader for on-device YIO Remote mini-apps (e.g. Calculator, Notes)."""

from __future__ import annotations

import json
import logging
from pathlib import Path

from yio_revival.models import LocalAppManifest

log = logging.getLogger(__name__)


def discover_local_apps(app_dirs: list[Path]) -> list[LocalAppManifest]:
    """Scan app directories for */manifest.json descriptors.

    Each mini-app folder contains a manifest.json:
      {
        "id": "calculator",
        "name": "Calculator",
        "subtitle": "Quick math",
        "icon": "calculate",
        "accent_hex": "#6366f1",
        "entry": "Main.qml",
        "status": "placeholder"
      }
    If `entry` points to an existing .qml file and status != "placeholder",
    the launcher marks the app as "installed" and loads it dynamically via QML Loader.
    """
    seen: dict[str, LocalAppManifest] = {}
    for root in app_dirs:
        if not root.is_dir():
            continue
        for manifest_path in sorted(root.glob("*/manifest.json")):
            try:
                raw = json.loads(manifest_path.read_text(encoding="utf-8"))
                app_id = str(raw["id"]).strip()
                entry_rel = str(raw.get("entry", "Main.qml")).strip()
                entry_file = manifest_path.parent / entry_rel
                declared_status = str(raw.get("status", "installed")).strip().lower()
                is_installed = declared_status == "installed" and entry_file.is_file()

                seen[app_id] = LocalAppManifest(
                    id=app_id,
                    name=str(raw.get("name", app_id.title())),
                    subtitle=str(raw.get("subtitle", "")),
                    icon=str(raw.get("icon", "apps")),
                    accent_hex=str(raw.get("accent_hex", "#64748b")),
                    status="installed" if is_installed else "placeholder",
                    entry_qml=str(entry_file) if is_installed else "",
                    path=str(manifest_path.parent),
                )
            except Exception as exc:
                log.warning("Skipping invalid local app manifest %s: %s", manifest_path, exc)

    return list(seen.values())
