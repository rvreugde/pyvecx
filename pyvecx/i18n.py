# SPDX-FileCopyrightText: 2026 Raf van de Vreugde
# SPDX-License-Identifier: GPL-3.0-or-later
"""Translations of PyVecx.

The texts in the code are English and double as keys. `_` translates a text
when it is shown; `N_` only marks a text that will be translated later.
To add a language, add its name to LANGUAGES and its texts to TRANSLATIONS.
"""

LANGUAGES = {"en": "English", "nl": "Nederlands"}

TRANSLATIONS = {"en": {}, "nl": {
    "Continue": "Verder spelen",
    "Choose a game": "Spel kiezen",
    "Settings": "Instellingen",
    "Controls": "Besturing",
    "Restart game": "Spel herstarten",
    "Debugger": "Debugger",
    "Quit": "Stoppen",
    "open": "open",
    "on": "aan",
    "off": "uit",
    "none": "geen",
    "Sound": "Geluid",
    "Volume": "Volume",
    "Colour overlay": "Kleuroverlay",
    "Glow": "Gloed",
    "Full screen": "Volledig scherm",
    "Language": "Taal",
    "Joystick": "Joystick",
    "arrow keys": "pijltjes",
    "Buttons 1-4": "Knop 1-4",
    "Pause": "Pauze",
    "Reset": "Reset",
    "Overlay": "Overlay",
    "Fullscreen": "Volscherm",
    "Menu": "Menu",
    "Enter: select   Esc: back": "Enter: kiezen   Esc: terug",
    "pygame-ce is missing. Install it with:  pip install pygame-ce":
        "pygame-ce ontbreekt. Installeer het met:  pip install pygame-ce",
    "PyVecx, a Vectrex emulator": "PyVecx, een Vectrex-emulator",
    "cartridge (.vec, .bin or .gam); without one: the menu":
        "cartridge (.vec, .bin of .gam); zonder: het menu",
    "system ROM (default: rom.dat)": "systeem-ROM (standaard: rom.dat)",
    "height of the window (default 820)":
        "hoogte van het venster (standaard 820)",
    "name or file of an overlay, or none":
        "naam of bestand van een overlay, of none",
    "gamepad buttons for buttons 1-4, out of a b x y l r (default %(default)s)":
        "gamepadknoppen voor knop 1-4, uit a b x y l r (standaard %(default)s)",
    "without sound": "zonder geluid",
    "No sound: %s (install numpy with: pip install numpy)":
        "Geen geluid: %s (installeer numpy met: pip install numpy)",
    "No sound: %s": "Geen geluid: %s",
    "No overlay: %s": "Geen overlay: %s",
    "No full screen: %s": "Geen volledig scherm: %s",
    "overlay %r not found": "overlay %r niet gevonden",
    "Error: %s": "Fout: %s",
    "PyVecx - %.0f%% speed, %.1f ms per frame":
        "PyVecx - %.0f%% snelheid, %.1f ms per beeld",
    "error: %s": "fout: %s",
    "invalid register %d in TFR/EXG": "ongeldig register %d in TFR/EXG",
    "illegal opcode $%02X at $%04X": "ongeldige opcode $%02X op $%04X",
    "invalid index postbyte $%02X": "ongeldige index-postbyte $%02X",
    "the system ROM must be 8192 bytes, not %d":
        "de systeem-ROM moet 8192 bytes groot zijn, niet %d",
    "cartridges above 64 KB are not supported":
        "cartridges groter dan 64 KB worden niet ondersteund",
    "overlay %s is not usable: %s: %s": "overlay %s is onbruikbaar: %s: %s",
    "unknown type of shape: %r": "onbekend type vlak: %r",
    "Settings not saved: %s": "Instellingen niet bewaard: %s",
    "choose 4 different letters out of a b x y l r":
        "kies 4 verschillende letters uit a b x y l r",
    "Player %d: %s": "Speler %d: %s",
    "(unknown layout)": "(indeling onbekend)",
    "Gamepad not usable: %s": "Gamepad onbruikbaar: %s",
    "Gamepad of player %d disconnected": "Gamepad van speler %d losgekoppeld",
    "stopped": "gestopt",
    "step": "stap",
    "breakpoint": "breakpoint",
    "%s = $%02X, by $%04X": "%s = $%02X, door $%04X",
    "next frame": "volgend beeld",
    "returned from subroutine": "terug uit subroutine",
    "RUNNING": "LOOPT",
    "STOPPED: ": "STIL: ",
    "CODE": "CODE",
    "(F5 to stop)": "(F5 om te stoppen)",
    "MEMORY": "GEHEUGEN",
    "BEAM": "STRAAL",
    "unknown address": "onbekend adres",
    "Code at address": "Code op adres",
    "Memory at address": "Geheugen op adres",
    "Breakpoint at address": "Breakpoint op adres",
    "Watch at address": "Watch op adres",
    "F5 continue/stop  F10 over  F11 into  F8 frame":
        "F5 verder/stop  F10 over  F11 in  F8 beeld",
    "F9 breakpoint   shift+F11 out   F12 close":
        "F9 breakpoint   shift+F11 uit    F12 sluiten",
    "G code  M memory  B breakpoint  W watch":
        "G code  M geheugen  B breakpoint  W watch",
}}

_current = "en"


def set_language(code):
    global _current
    _current = code if code in LANGUAGES else "en"


def _(text):
    """Translate a text to the current language."""
    return TRANSLATIONS[_current].get(text, text)


def N_(text):
    """Mark a text for translation without translating it yet."""
    return text
