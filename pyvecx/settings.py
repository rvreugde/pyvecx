# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Settings of PyVecx, kept in ~/.config/pyvecx/settings.json."""
import json
import os
import pathlib

from pyvecx.i18n import LANGUAGES, _

DEFAULTS = {"language": "en", "volume": 50, "muted": False, "overlay": True,
            "glow": True, "fullscreen": False}


def path():
    base = os.environ.get("XDG_CONFIG_HOME") or pathlib.Path.home() / ".config"
    return pathlib.Path(base) / "pyvecx" / "settings.json"


def load():
    """Read the settings; whatever is missing or invalid gets its default."""
    settings = dict(DEFAULTS)
    try:
        saved = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return settings
    if isinstance(saved, dict):
        for key, default in DEFAULTS.items():
            if type(saved.get(key)) is type(default):
                settings[key] = saved[key]
    settings["volume"] = max(0, min(100, settings["volume"]))
    if settings["language"] not in LANGUAGES:
        settings["language"] = DEFAULTS["language"]
    return settings


def save(settings):
    try:
        path().parent.mkdir(parents=True, exist_ok=True)
        path().write_text(json.dumps(settings, indent=2) + "\n",
                          encoding="utf-8")
    except OSError as err:
        print(_("Settings not saved: %s") % err)
