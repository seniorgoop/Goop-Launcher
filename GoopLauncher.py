import customtkinter as ctk
import base64
import io
import subprocess
import threading
import os
import json
import shutil
import urllib.request
import urllib.error
import tkinter
from tkinter import filedialog, messagebox, Canvas
import webbrowser
import shlex
import signal
import sys
import math
import random
import time
import re
import zipfile
import tempfile
import hashlib
import stat
import glob
import fnmatch
import csv
import statistics
import platform
import uuid
import urllib.parse
from collections import deque
from datetime import datetime, timezone
try:
    from PIL import Image, ImageDraw, ImageFilter, ImageChops
except ImportError:  # the banner falls back to a still picture
    Image = None

# --- UI THEME ---
# Default palette (the "Slime" theme, matching the logo). At startup the theme
# picked in Settings replaces these values; see THEMES below.
ACCENT = "#b4e430"              # logo slime body
BLACK = "#080a06"
CARD_BG = "#12150f"
INPUT_BG = "#080a06"
BORDER_COLOR = "#36432a"
TEXT_MUTED = "#B9C2AE"

# Supporting shades derived from the brand colors so every state matches.
TEXT = "#F4F8EE"                # primary text
TEXT_FAINT = "#7C866F"          # tertiary text, captions
SURFACE_2 = "#1c2216"           # raised surfaces: active nav pill, chips
CARD_BORDER = "#222a1a"         # subtle card outline
DIVIDER = "#171c12"             # hairlines between bars and content
ACCENT_HOVER = "#9cc03c"        # primary button hover (logo outline shade)
ACCENT_SOFT = "#1f2b0f"         # slime-tinted fill for badges and graph area
HOVER_BG = "#29331e"            # hover for outline / ghost buttons
# Status colors. Success is teal so it never looks like the lime brand color.
SUCCESS = "#4DD9C6"
WARNING = "#FFC46B"
DANGER = "#FF5C6C"
DANGER_SOFT = "#3a1418"
HERO_BG = "#111a0b"             # deep slime-green hero banner

# Fonts are resolved at startup from what is installed (see _resolve_fonts).
UI_FONT = "Sans"
MONO_FONT = "Monospace"
UI_FONT_CANDIDATES = ("Inter", "Inter Variable", "Inter Display", "Noto Sans", "Cantarell",
                      "Adwaita Sans", "Ubuntu", "Roboto", "DejaVu Sans")
MONO_FONT_CANDIDATES = ("JetBrains Mono", "Fira Code", "Source Code Pro", "Noto Sans Mono",
                        "Adwaita Mono", "DejaVu Sans Mono", "Monospace")


def _apply_goop_theme():
    """Recolor customtkinter's built-in theme so widgets without explicit colors
    (scrollbars, dropdown menus, option-menu hovers, checkbox borders, text
    selection) use Goop's palette instead of the default blue/grey."""
    theme = ctk.ThemeManager.theme
    overrides = {
        "CTk": {"fg_color": BLACK},
        "CTkToplevel": {"fg_color": BLACK},
        "CTkFrame": {"fg_color": CARD_BG, "top_fg_color": SURFACE_2, "border_color": CARD_BORDER},
        "CTkButton": {"fg_color": ACCENT, "hover_color": ACCENT_HOVER, "border_color": BORDER_COLOR,
                      "text_color": TEXT, "text_color_disabled": TEXT_FAINT},
        "CTkLabel": {"text_color": TEXT},
        "CTkEntry": {"fg_color": INPUT_BG, "border_color": BORDER_COLOR, "text_color": TEXT,
                     "placeholder_text_color": TEXT_FAINT},
        "CTkCheckBox": {"fg_color": ACCENT, "border_color": BORDER_COLOR, "hover_color": ACCENT_HOVER,
                        "checkmark_color": BLACK, "text_color": TEXT, "text_color_disabled": TEXT_FAINT},
        "CTkSwitch": {"fg_color": SURFACE_2, "progress_color": ACCENT, "button_color": TEXT,
                      "button_hover_color": "#FFFFFF", "text_color": TEXT, "text_color_disabled": TEXT_FAINT},
        "CTkRadioButton": {"fg_color": ACCENT, "border_color": BORDER_COLOR, "hover_color": ACCENT_HOVER,
                           "text_color": TEXT, "text_color_disabled": TEXT_FAINT},
        "CTkProgressBar": {"fg_color": SURFACE_2, "progress_color": ACCENT, "border_color": BORDER_COLOR},
        "CTkSlider": {"fg_color": SURFACE_2, "progress_color": ACCENT, "button_color": ACCENT,
                      "button_hover_color": ACCENT_HOVER},
        "CTkOptionMenu": {"fg_color": INPUT_BG, "button_color": SURFACE_2, "button_hover_color": HOVER_BG,
                          "text_color": TEXT, "text_color_disabled": TEXT_FAINT},
        "CTkComboBox": {"fg_color": INPUT_BG, "border_color": BORDER_COLOR, "button_color": SURFACE_2,
                        "button_hover_color": HOVER_BG, "text_color": TEXT, "text_color_disabled": TEXT_FAINT},
        "CTkScrollbar": {"button_color": SURFACE_2, "button_hover_color": BORDER_COLOR},
        "CTkSegmentedButton": {"fg_color": SURFACE_2, "selected_color": ACCENT, "selected_hover_color": ACCENT_HOVER,
                               "unselected_color": SURFACE_2, "unselected_hover_color": HOVER_BG,
                               "text_color": TEXT, "text_color_disabled": TEXT_FAINT},
        "CTkTextbox": {"fg_color": INPUT_BG, "border_color": BORDER_COLOR, "text_color": TEXT,
                       "scrollbar_button_color": SURFACE_2, "scrollbar_button_hover_color": BORDER_COLOR},
        "CTkScrollableFrame": {"label_fg_color": SURFACE_2},
        "DropdownMenu": {"fg_color": CARD_BG, "hover_color": HOVER_BG, "text_color": TEXT},
    }
    for widget, colors in overrides.items():
        section = theme.get(widget)
        if not isinstance(section, dict):
            continue
        for key, value in colors.items():
            if key in section:  # Only touch keys this customtkinter version knows.
                section[key] = [value, value]
    for widget in ("CTkButton", "CTkEntry", "CTkOptionMenu", "CTkComboBox", "CTkCheckBox"):
        if isinstance(theme.get(widget), dict) and "corner_radius" in theme[widget]:
            # Soft, rounded controls to match the slime logo.
            theme[widget]["corner_radius"] = {"CTkButton": 16, "CTkCheckBox": 7}.get(widget, 12)


def _resolve_fonts(root):
    """Pick the first installed UI and monospace fonts (Tk silently falls back to
    an old-looking default when a family such as "Inter" is missing)."""
    global UI_FONT, MONO_FONT
    try:
        from tkinter import font as tkfont
        installed = {name.casefold(): name for name in tkfont.families(root)}
    except Exception:
        return
    UI_FONT = next((installed[c.casefold()] for c in UI_FONT_CANDIDATES if c.casefold() in installed), UI_FONT)
    MONO_FONT = next((installed[c.casefold()] for c in MONO_FONT_CANDIDATES if c.casefold() in installed), MONO_FONT)
    # Widgets created without a font (entries, dropdowns) use the theme's default family.
    if isinstance(ctk.ThemeManager.theme.get("CTkFont"), dict):
        ctk.ThemeManager.theme["CTkFont"]["family"] = UI_FONT
    global PIXEL_FONTS
    PIXEL_FONTS = PIXEL_FONTS and all(f.casefold() in installed for f in ("Pixelify Sans", "Jersey 10", "VT323"))


# --- 8-bit text ---
# Goop ships three open-source pixel fonts in assets/fonts (SIL OFL, see OFL.txt).
# They are loaded for this process only (nothing is installed), and every font
# request for UI_FONT / MONO_FONT is swapped for a pixel one in _pixel_font:
# big text gets chunky Pixelify Sans, small text the compact and very legible
# Jersey 10, logs VT323. Settings > Appearance can switch back to plain text.
PIXEL_FONTS = False


def _load_pixel_fonts(enabled):
    """Hand the bundled fonts to fontconfig, which Tk uses to find fonts. Must run
    before the first window is created."""
    global PIXEL_FONTS
    if not enabled or not sys.platform.startswith("linux"):
        return
    try:
        import ctypes
        import ctypes.util
        fontconfig = ctypes.CDLL(ctypes.util.find_library("fontconfig") or "libfontconfig.so.1")
        folder = os.path.join(APP_ROOT, "assets", "fonts")
        PIXEL_FONTS = all(fontconfig.FcConfigAppFontAddFile(None, os.path.join(folder, name).encode())
                          for name in ("PixelifySans.ttf", "Jersey10-Regular.ttf", "VT323-Regular.ttf"))
    except (OSError, AttributeError):
        PIXEL_FONTS = False


def _pixel_font(font, display=False):
    """Map a (family, size, *style) font tuple to its pixel-font twin. Sizes are
    bumped so text keeps the same visual size (pixel fonts draw small). Pixelify
    Sans is kept for titles (and display=True), since its small digits and B/8/5
    are easy to misread."""
    if not PIXEL_FONTS or not isinstance(font, tuple) or len(font) < 2:
        return font
    family, size, *style = font
    if family == UI_FONT:
        if display or abs(size) >= 20:
            return ("Pixelify Sans", size, *style)
        return ("Jersey 10", round(size * 1.3), *style)
    if family == MONO_FONT:
        return ("VT323", round(size * 1.4), *style)
    return font


def _install_pixel_text():
    """Route every customtkinter font through _pixel_font."""
    if not PIXEL_FONTS:
        return
    from customtkinter.windows.widgets.scaling.scaling_base_class import CTkScalingBaseClass
    base_scale = CTkScalingBaseClass._apply_font_scaling
    if getattr(base_scale, "_goop_pixel", False):
        return

    def apply_font_scaling(self, font):
        if isinstance(font, tuple):
            font = _pixel_font(font)
        return base_scale(self, font)

    def create_scaled_tuple(self, font_scaling):
        family, size, *style = _pixel_font((self._family, self._size))
        return family, round(-abs(size) * font_scaling), self._tuple_style_string

    apply_font_scaling._goop_pixel = True
    CTkScalingBaseClass._apply_font_scaling = apply_font_scaling
    ctk.CTkFont.create_scaled_tuple = create_scaled_tuple


def _blend(color_a, color_b, amount):
    """Mix two #rrggbb colors; amount 0 gives color_a, 1 gives color_b."""
    a = [int(color_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(color_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b))


# --- Small Pillow helpers (Pillow's ImageTk isn't available here) ---
def _rgb(hex_color, alpha=255):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5)) + (alpha,)


# Goop keeps everything next to this file, so it runs from wherever it was downloaded.
APP_ROOT = os.path.dirname(os.path.abspath(__file__))
CONFIG_FILE = os.path.join(APP_ROOT, "config.json")
RUNNERS_DIR = os.path.join(APP_ROOT, "runners")
PORTS_DIR = os.path.join(APP_ROOT, "ports")
SESSIONS_DIR = os.path.join(APP_ROOT, "performance", "sessions")
DOWNLOADS_DIR = os.path.expanduser("~/.cache/GoopLauncher/downloads")

# Require at least 3,000 post-warm-up frame times (roughly 50 seconds at 60 FPS)
# before using MangoHud results for public submissions or automatic winners.
MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS = 3000
LARP_RELEASES_API = "https://api.github.com/repos/larpcity/larp/releases?per_page=100"

PRESETS = {
    "LarpCity (Linux)": "https://github.com/larpcity/larp.git",
    "VIctory-xmem": "https://github.com/lobomfz/VIctory-xmem.git",
    "Custom URL": "CUSTOM"
}

# --- GLOBAL ENVIRONMENT SETUP ---
local_bin = os.path.expanduser("~/.local/bin")
cargo_bin = os.path.expanduser("~/.cargo/bin")

# Build PATH from non-empty entries only (an empty entry means "current directory"),
# and compare whole entries rather than substrings.
_path_parts = [part for part in os.environ.get("PATH", "").split(":") if part]
for _extra in (local_bin, cargo_bin):
    if _extra not in _path_parts:
        _path_parts.insert(0, _extra)
os.environ["PATH"] = ":".join(_path_parts)

dxc_root = os.path.expanduser("~/.local/share/dxc")
if os.path.exists(os.path.join(dxc_root, "bin/dxc")):
    os.environ["DXC"] = os.path.join(dxc_root, "bin/dxc")
    lib_path = os.path.join(dxc_root, "lib")
    # Never leave an empty LD_LIBRARY_PATH entry: "lib:" makes the loader also
    # search the current working directory for shared libraries.
    _ld_parts = [part for part in os.environ.get("LD_LIBRARY_PATH", "").split(":") if part]
    if lib_path not in _ld_parts:
        os.environ["LD_LIBRARY_PATH"] = ":".join([lib_path] + _ld_parts)

ctk.set_appearance_mode("dark")
ctk.set_default_color_theme("dark-blue")
# --- COLOR THEMES (Settings > Theme). Exactly five; "Slime" matches the logo. ---
# Each theme sets the palette above plus the dashboard artwork colors.
THEMES = {
    "Slime": {
        "ACCENT": "#b4e430", "ACCENT_HOVER": "#9cc03c", "ACCENT_SOFT": "#1f2b0f",
        "BLACK": "#080a06", "CARD_BG": "#12150f", "INPUT_BG": "#080a06",
        "BORDER_COLOR": "#36432a", "TEXT": "#F4F8EE", "TEXT_MUTED": "#B9C2AE",
        "TEXT_FAINT": "#7C866F", "SURFACE_2": "#1c2216", "CARD_BORDER": "#222a1a",
        "DIVIDER": "#171c12", "HOVER_BG": "#29331e", "SUCCESS": "#4DD9C6",
        "WARNING": "#FFC46B", "DANGER": "#FF5C6C", "DANGER_SOFT": "#3a1418",
        "HERO_BG": "#111a0b",
        "HERO_SKY": [(0.0, "#070d04"), (0.55, "#1e3a0c"), (1.0, "#4f7f14")],
        "HERO_SUN_TOP": "#e8e48a", "HERO_BUILDING": "#0a0f07", "HERO_WINDOW": "#d8f070",
        "HERO_GROUND": "#0b1108", "HERO_GRID": "#2f4d16", "CHART_BAR_IDLE": "#3d5419",
    },
    "Bubblegum": {
        "ACCENT": "#fc0fc0", "ACCENT_HOVER": "#d10ca0", "ACCENT_SOFT": "#2f1234",
        "BLACK": "#0a0614", "CARD_BG": "#15121e", "INPUT_BG": "#0a0614",
        "BORDER_COLOR": "#3d2b5c", "TEXT": "#F5F3FF", "TEXT_MUTED": "#B8B4CC",
        "TEXT_FAINT": "#7E7896", "SURFACE_2": "#211a30", "CARD_BORDER": "#241c35",
        "DIVIDER": "#1b1528", "HOVER_BG": "#2d1f47", "SUCCESS": "#5BE3A8",
        "WARNING": "#FFC46B", "DANGER": "#FF4D7D", "DANGER_SOFT": "#3a1027",
        "HERO_BG": "#1a0f2b",
        "HERO_SKY": [(0.0, "#1b0b33"), (0.55, "#6a1a6e"), (1.0, "#ff5aa5")],
        "HERO_SUN_TOP": "#ffd77a", "HERO_BUILDING": "#12091f", "HERO_WINDOW": "#ff7ccf",
        "HERO_GROUND": "#120a20", "HERO_GRID": "#4a1650", "CHART_BAR_IDLE": "#5a1f5e",
    },
    "Deep Sea": {
        "ACCENT": "#2ad4ff", "ACCENT_HOVER": "#1aa8cc", "ACCENT_SOFT": "#0c2633",
        "BLACK": "#050a12", "CARD_BG": "#0d1520", "INPUT_BG": "#050a12",
        "BORDER_COLOR": "#26405a", "TEXT": "#EEF6FF", "TEXT_MUTED": "#AEC0D4",
        "TEXT_FAINT": "#6E8299", "SURFACE_2": "#16212f", "CARD_BORDER": "#1a2636",
        "DIVIDER": "#121b27", "HOVER_BG": "#1f3044", "SUCCESS": "#5BE3A8",
        "WARNING": "#FFC46B", "DANGER": "#FF5C7A", "DANGER_SOFT": "#3a1420",
        "HERO_BG": "#0a1626",
        "HERO_SKY": [(0.0, "#040a18"), (0.55, "#0c2f55"), (1.0, "#1f7fa8")],
        "HERO_SUN_TOP": "#d8f6ff", "HERO_BUILDING": "#060d1a", "HERO_WINDOW": "#9be8ff",
        "HERO_GROUND": "#06101c", "HERO_GRID": "#14405e", "CHART_BAR_IDLE": "#164a63",
    },
    "Ember": {
        "ACCENT": "#ff8a2a", "ACCENT_HOVER": "#d96d14", "ACCENT_SOFT": "#33190a",
        "BLACK": "#0d0806", "CARD_BG": "#18110d", "INPUT_BG": "#0d0806",
        "BORDER_COLOR": "#4a3226", "TEXT": "#FFF5EE", "TEXT_MUTED": "#CDBBAE",
        "TEXT_FAINT": "#8E7A6C", "SURFACE_2": "#241912", "CARD_BORDER": "#2a1e16",
        "DIVIDER": "#1d1510", "HOVER_BG": "#33241a", "SUCCESS": "#7FDB8A",
        "WARNING": "#FFE066", "DANGER": "#FF4D5E", "DANGER_SOFT": "#3d1216",
        "HERO_BG": "#1f120b",
        "HERO_SKY": [(0.0, "#120806"), (0.55, "#5a1e0c"), (1.0, "#e0561c")],
        "HERO_SUN_TOP": "#ffe08a", "HERO_BUILDING": "#120a07", "HERO_WINDOW": "#ffb35c",
        "HERO_GROUND": "#120a07", "HERO_GRID": "#5a2a14", "CHART_BAR_IDLE": "#5e3218",
    },
    "Royal": {
        "ACCENT": "#f5c542", "ACCENT_HOVER": "#d4a72c", "ACCENT_SOFT": "#2e2610",
        "BLACK": "#07061a", "CARD_BG": "#100f26", "INPUT_BG": "#07061a",
        "BORDER_COLOR": "#33306a", "TEXT": "#F6F4FF", "TEXT_MUTED": "#BDBAD8",
        "TEXT_FAINT": "#7A7799", "SURFACE_2": "#1b1938", "CARD_BORDER": "#1f1d40",
        "DIVIDER": "#15132e", "HOVER_BG": "#26234d", "SUCCESS": "#5BE3A8",
        "WARNING": "#FF9F5A", "DANGER": "#FF5C7A", "DANGER_SOFT": "#3a1228",
        "HERO_BG": "#13113a",
        "HERO_SKY": [(0.0, "#06051a"), (0.55, "#2a1f6e"), (1.0, "#7a4fc0")],
        "HERO_SUN_TOP": "#fff1b0", "HERO_BUILDING": "#0a0820", "HERO_WINDOW": "#ffd966",
        "HERO_GROUND": "#0a0820", "HERO_GRID": "#3a3280", "CHART_BAR_IDLE": "#3d3a78",
    },
}
DEFAULT_THEME = "Slime"




def _saved_theme_name():
    """The theme chosen in Settings, read straight from config.json at startup
    (widgets take their colors when they are created, so it must be known first)."""
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            name = json.load(f).get("theme", DEFAULT_THEME)
    except (OSError, ValueError, AttributeError):
        return DEFAULT_THEME
    return name if name in THEMES else DEFAULT_THEME


ACTIVE_THEME = _saved_theme_name()


def _saved_pixel_text():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            return bool(json.load(f).get("pixel_text", True))
    except (OSError, ValueError, AttributeError):
        return True


PIXEL_TEXT_SETTING = _saved_pixel_text()

# Text size (Settings > Appearance). "TV" is for the couch, with a controller.
UI_SIZES = {"Normal": 1.0, "Large": 1.2, "TV": 1.45}


def _saved_ui_size():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            name = json.load(f).get("ui_size", "Normal")
    except (OSError, ValueError, AttributeError):
        return "Normal"
    return name if name in UI_SIZES else "Normal"


UI_SIZE_SETTING = _saved_ui_size()
ctk.set_widget_scaling(UI_SIZES[UI_SIZE_SETTING])


_load_pixel_fonts(PIXEL_TEXT_SETTING)
globals().update(THEMES[ACTIVE_THEME])


def _slime_tint():
    """Soak the dark surfaces in a little of the theme's slime color, so the app
    feels like it's sitting in goo rather than on plain black."""
    def mix(color_a, color_b, amount):
        a = [int(color_a[i:i + 2], 16) for i in (1, 3, 5)]
        b = [int(color_b[i:i + 2], 16) for i in (1, 3, 5)]
        return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b))
    accent = globals()["ACCENT"]
    for key, amount in (("BLACK", 0.07), ("INPUT_BG", 0.05), ("CARD_BG", 0.1), ("SURFACE_2", 0.13),
                        ("HOVER_BG", 0.17), ("DIVIDER", 0.1), ("CARD_BORDER", 0.2), ("BORDER_COLOR", 0.28),
                        ("TEXT_FAINT", 0.12)):
        globals()[key] = mix(globals()[key], accent, amount)


_slime_tint()
_apply_goop_theme()
if sys.platform.startswith("linux"):
    # customtkinter polls for DPI changes 10 times a second, but on Linux that check
    # always returns the same value, so the polling is pure overhead.
    ctk.ScalingTracker.update_loop_interval = 60_000
# Goop always uses its own dark theme, so customtkinter needn't check for a
# light/dark switch 33 times a second.
ctk.AppearanceModeTracker.update_loop_interval = 60_000

GOOP_VERSION = "1.0.0"

# Brand logo (window icon + top bar badge). goop_logo_{40,80,256}.png sit next to it.
LOGO_FILE = os.path.join(APP_ROOT, "assets", "goop_logo.png")
LOGO_SIZES = (256, 80, 40)
LOGO_BASE_COLOR = "#b4e430"     # the slime color the logo art is painted in


def _themed_logo_files():
    """Paths to the logo PNGs (largest first) tinted to the active theme's ACCENT.
    Tinted copies are cached in assets/themed/<theme>/ and rebuilt when the source
    art changes. Falls back to the original lime art if Pillow can't recolor."""
    logo_dir = os.path.dirname(LOGO_FILE)
    originals = [os.path.join(logo_dir, f"goop_logo_{n}.png") for n in LOGO_SIZES]
    if ACCENT.lower() == LOGO_BASE_COLOR:
        return originals
    import colorsys
    out_dir = os.path.join(logo_dir, "themed", ACTIVE_THEME.replace(" ", "_"))
    themed = [os.path.join(out_dir, os.path.basename(p)) for p in originals]
    try:
        if all(os.path.exists(t) and os.path.getmtime(t) >= os.path.getmtime(o) for t, o in zip(themed, originals)):
            return themed
        from PIL import Image

        def hsv(hex_color):
            r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (1, 3, 5))
            return colorsys.rgb_to_hsv(r, g, b)

        bh, bs, bv = hsv(LOGO_BASE_COLOR)
        ah, as_, av = hsv(ACCENT)
        shift = round((ah - bh) * 256)
        s_scale, v_scale = as_ / bs, av / bv
        os.makedirs(out_dir, exist_ok=True)
        for src, dst in zip(originals, themed):
            img = Image.open(src).convert("RGBA")
            alpha = img.getchannel("A")
            h, s, v = img.convert("RGB").convert("HSV").split()
            h = h.point(lambda x: (x + shift) % 256)
            s = s.point(lambda x: min(255, round(x * s_scale)))
            v = v.point(lambda x: min(255, round(x * v_scale)))
            tinted = Image.merge("HSV", (h, s, v)).convert("RGB")
            tinted.putalpha(alpha)
            tinted.save(dst)
        return themed
    except Exception:
        return originals

# Goop's own, easy-to-find folders. Created automatically at startup.
#   Goop's folder/Saves/Game Saves -> link to the game's real save folder (auto-detected)
#   Goop's folder/Saves/Backups    -> save backups
#   Goop's folder/Mods             -> default mods folder
GOOP_SAVES_DIR = os.path.join(APP_ROOT, "Saves")
GOOP_SAVES_LINK = os.path.join(GOOP_SAVES_DIR, "Game Saves")
GOOP_MODS_DIR = os.path.join(APP_ROOT, "Mods")
LEGACY_SAVE_BACKUP_DIR = os.path.join(APP_ROOT, "backups", "saves")

# Persistent activity log and on-screen console limits.
LOG_DIR = os.path.join(APP_ROOT, "logs")
LOG_FILE = os.path.join(LOG_DIR, "goop.log")
LOG_FILE_MAX_START_BYTES = 2 * 1024 * 1024      # rotate to goop.log.1 at startup above this
LOG_FILE_MAX_SESSION_BYTES = 20 * 1024 * 1024   # stop writing for this run above this
LOG_CONSOLE_MAX_LINES = 4000
LOG_CONSOLE_TRIM_LINES = 1000

LAUNCH_MODES = ["Auto", "Script", "PowerShell", "Python", "Native", "Wine", "UMU / Proton"]
CONSOLE_OPTIONS = ["Series X", "Series S"]
RESOLUTION_OPTIONS = ["720p", "1080p", "1440p", "4K"]
RESOLUTION_LABELS = {"1280x720": "720p", "1920x1080": "1080p", "2560x1440": "1440p", "3840x2160": "4K"}

# Goop's own graphics presets. At launch Goop turns the chosen preset (plus the Resolution
# setting) into whatever the port understands; for LarpCity that's its LARP_ variables.
# Anything set under Settings → Advanced → Environment variables still wins.
GRAPHICS_PRESETS = {
    "Quality": {"upscaler": "fsr", "scale": "quality", "fps": 60, "about": "FSR upscaling with the sharpest picture."},
    "Balanced": {"upscaler": "fsr", "scale": "balanced", "fps": 60, "about": "FSR upscaling with a good mix of looks and speed."},
    "Performance": {"upscaler": "fsr", "scale": "performance", "fps": 60, "about": "FSR upscaling for the highest frame rate."},
    "Native": {"upscaler": "off", "scale": "native", "fps": 60, "about": "No upscaling. Full resolution, needs a strong graphics card."},
    "Port default": {"about": "Goop only sets the resolution and leaves everything else to the port."},
}
DEFAULT_GRAPHICS_PRESET = "Balanced"
RESOLUTION_SIZES = {label: size for size, label in RESOLUTION_LABELS.items()}

COMPATIBILITY_KNOWLEDGE = [
    {
        "id": "umu-cmd-helper",
        "title": "UMU warning: Executable not found: cmd",
        "patterns": [r"Executable not found:\s*cmd"],
        "severity": "Informational",
        "details": "UMU reported that it could not resolve a Windows cmd helper. This warning alone does not prove the launch failed; in the supplied LARP log, Proton continued and the game reached rendering.",
        "actions": [
            "Check whether the game actually starts before treating this warning as fatal.",
            "If launch fails, inspect the first Proton/UMU error after this warning and verify the selected Proton installation is complete.",
        ],
    },
    {
        "id": "proton-drive-parent",
        "title": "Proton could not resolve a parent path for the game drive",
        "patterns": [r"Proton: Error: unable to use parent for game drive"],
        "severity": "Informational when the game continues",
        "details": "This warning appeared in a supplied LARP log, but Proton continued, selected the Radeon adapter, initialized D3D12 and reached rendering. It is not by itself proof of a failed launch.",
        "actions": [
            "If the game reaches rendering and remains playable, do not change the prefix solely because of this message.",
            "If the game fails before rendering, check the first error after this line and verify that the selected game folder and WINEPREFIX are accessible to the current user.",
        ],
    },
    {
        "id": "sdl-gamepad",
        "title": "SDL3 gamepad support was not loaded by the port",
        "patterns": [r"SDL3\.dll not loaded", r"host pads:.*SDL3"],
        "severity": "Informational unless using a controller that requires SDL3",
        "details": "The port could not load its SDL3 gamepad helper. This does not necessarily affect keyboard/mouse controls or other controller backends.",
        "actions": [
            "If your controller works, no action is needed.",
            "If a DualShock or DualSense controller is not detected, inspect the port's SDL3 path instructions and confirm the packaged SDL3.dll is present.",
        ],
    },
    {
        "id": "normal-user-exit",
        "title": "The port exited after the game window was closed",
        "patterns": [r"title: ending \(suspended\)", r"\[larp exited with code 0\]"],
        "severity": "Informational",
        "details": "A normal zero exit after the title reports that it is ending/suspended is consistent with the user closing the game. It is not classified as a crash.",
        "actions": ["No action is needed when you intentionally closed the game and it exited cleanly."],
    },
    {
        "id": "audio-device",
        "title": "No usable audio output device",
        "patterns": [r"found no audio output it could use", r"no audio output device"],
        "severity": "Warning",
        "details": "The compatibility layer did not find an audio endpoint when the game initialized.",
        "actions": [
            "While logged into the desktop, run `wpctl status` and check that an output sink is present.",
            "Check `systemctl --user status pipewire pipewire-pulse wireplumber`.",
            "If the output became available after launch, restart the game and check again.",
        ],
    },
    {
        "id": "vr-path-registry",
        "title": "OpenVR path registry could not be read",
        "patterns": [r"Unable to read VR Path Registry"],
        "severity": "Informational",
        "details": "This is generally unrelated to a non-VR GTA VI session. It is only relevant when a VR component is expected.",
        "actions": ["Ignore this message for ordinary non-VR play unless another VR-specific feature is failing."],
    },
    {
        "id": "controls-file",
        "title": "LARP controls.ini was not found",
        "patterns": [r"no controls\.ini found"],
        "severity": "Informational",
        "details": "LARP is using its built-in default keyboard and mouse bindings.",
        "actions": [
            "No action is needed if the default controls work.",
            "To customize controls, copy `controls.example.ini` to `controls.ini` in the LARP folder, next to the options file, as described by the LARP log.",
        ],
    },
    {
        "id": "nvsl-files-amd",
        "title": "NVIDIA Streamline files are unavailable",
        "patterns": [r'Section ["\']?nvsl_files["\']? not found'],
        "severity": "Informational on AMD",
        "details": "The log mentions an NVIDIA-specific Streamline section. It is not evidence that AMD FSR failed.",
        "actions": ["On an AMD GPU using FSR, this message can normally be ignored unless another NVIDIA-only feature was deliberately selected."],
    },
    {
        "id": "vulkan-no-driver",
        "title": "Vulkan could not find a usable GPU driver",
        "patterns": [r"VK_ERROR_INCOMPATIBLE_DRIVER", r"vkCreateInstance failed", r"Failed to create (?:a )?Vulkan instance"],
        "severity": "Error",
        "details": "The Vulkan loader could not create an instance. This usually means no working Vulkan driver (ICD) is installed or visible to the game.",
        "actions": [
            "Run `vulkaninfo --summary` in a terminal. If it also fails, install your GPU's Vulkan driver (Mesa/RADV for AMD, the proprietary driver for NVIDIA) and reboot.",
            "On a multi-GPU system, confirm the GPU you expect is listed by vulkaninfo.",
        ],
    },
    {
        "id": "vulkan-loader-missing",
        "title": "The Vulkan loader library (libvulkan) is missing",
        "patterns": [r"libvulkan\.so\.1: cannot open shared object file"],
        "severity": "Error",
        "details": "A program tried to load the Vulkan loader library and could not find it.",
        "actions": [
            "Install your distribution's Vulkan loader package (vulkan-loader on Fedora), then try again.",
            "Run `vulkaninfo --summary` to confirm Vulkan works outside the game.",
        ],
    },
    {
        "id": "vulkan-out-of-memory",
        "title": "Vulkan reported out of memory",
        "patterns": [r"VK_ERROR_OUT_OF_DEVICE_MEMORY", r"VK_ERROR_OUT_OF_HOST_MEMORY"],
        "severity": "Error",
        "details": "The GPU (device memory) or the system (host memory) ran out of memory for an allocation.",
        "actions": [
            "Try a lighter graphics profile (for example FSR Performance) or a lower resolution.",
            "Close other GPU-heavy applications and watch the GPU MEMORY and SYSTEM MEMORY tiles on the Performance page.",
        ],
    },
    {
        "id": "vulkan-device-lost",
        "title": "The GPU device was lost (driver reset or hang)",
        "patterns": [r"VK_ERROR_DEVICE_LOST", r"DXGI_ERROR_DEVICE_(?:REMOVED|HUNG|RESET)"],
        "severity": "Error",
        "details": "The graphics driver reported that the GPU stopped responding or was reset while the game was running.",
        "actions": [
            "Check the kernel log for GPU reset messages: `journalctl -k -b | grep -i -E 'amdgpu|nvidia|i915|xe'`.",
            "Try a lighter graphics profile, keep Mesa/kernel/GPU driver up to date, and watch GPU temperature on the Performance page.",
        ],
    },
    {
        "id": "disk-full",
        "title": "A disk is full",
        "patterns": [r"No space left on device"],
        "severity": "Error",
        "details": "Something tried to write a file but the target filesystem is out of space.",
        "actions": [
            "Run `df -h` and check the drives holding the game, the Wine prefix (~/.local/share) and ~/.cache.",
            "Free up space, then try again.",
        ],
    },
    {
        "id": "umu-missing",
        "title": "umu-run is not installed",
        "patterns": [r"umu-run: (?:command )?not found", r"umu-run: No such file"],
        "severity": "Error",
        "details": "The launch script needs the UMU launcher (umu-run), but it is not on PATH.",
        "actions": [
            "Install UMU (umu-launcher) from your distribution or the upstream project, then click Check dependencies in Settings → Advanced.",
            "If it is installed in ~/.local/bin, restart Goop so that folder is on PATH.",
        ],
    },
    {
        "id": "segmentation-fault",
        "title": "A process crashed with a segmentation fault",
        "patterns": [r"Segmentation fault", r"\bSIGSEGV\b"],
        "severity": "Error",
        "details": "A program in the launch chain crashed. The cause is usually not visible from this line alone.",
        "actions": [
            "Look at the 30-50 log lines before the crash for the first real error.",
            "Try a lighter graphics profile and an up-to-date Proton/driver; include the log when reporting it to the port's maintainers.",
        ],
    },
]


def _natural_key(text):
    """Sort 'GE-Proton9-2' before 'GE-Proton10-1' instead of plain alphabetical order."""
    return [int(part) if part.isdigit() else part.lower() for part in re.split(r"(\d+)", str(text))]


def _scrub_home(value):
    """Replace the user's home directory with ~ in a report meant for sharing."""
    home = os.path.expanduser("~")
    if isinstance(value, str):
        return value.replace(home, "~") if home and home != "/" else value
    if isinstance(value, list):
        return [_scrub_home(item) for item in value]
    if isinstance(value, dict):
        return {key: _scrub_home(item) for key, item in value.items()}
    return value


def _parse_env_text(text):
    """Parse the Settings environment box into (variables, warnings).

    Accepts KEY=value, an optional leading `export `, and one pair of matching
    quotes around the value. Comments and blank lines are skipped.
    """
    variables = {}
    warnings = []
    for raw_line in str(text or "").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if "=" not in line:
            warnings.append(f"Ignored malformed environment entry: {raw_line.strip()}")
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", key):
            variables[key] = value
        else:
            warnings.append(f"Ignored invalid environment variable name: {key}")
    return variables, warnings


def _match_known_messages(text):
    """Return COMPATIBILITY_KNOWLEDGE entries whose patterns appear in text."""
    return [
        item for item in COMPATIBILITY_KNOWLEDGE
        if any(re.search(pattern, text, re.I) for pattern in item["patterns"])
    ]



# ---------- Flat pixel goo (Play banner) ----------
def _rgb_tuple(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def _mix_rgb(color_a, color_b, amount):
    return _rgb_tuple(_blend(color_a, color_b, amount))


# ---------- Flat pixel skin for cards, buttons and input boxes ----------
# CustomTkinter draws each widget's box on its own small canvas. This paints a
# pixel-art version over that box, in the same style as the goo Play button: a
# chunky outline with stepped corners, a lit top and left edge and a shaded
# underside. The inside keeps the widget's exact color so labels on it blend in.
GOO_SKIN_CELL = 3
_goo_skin_cache = {}


def _luma(hex_color):
    r, g, b = _rgb_tuple(hex_color)
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255


def _goo_photo(img):
    """A Pillow RGB image as a Tk PhotoImage (PIL.ImageTk isn't always installed)."""
    return tkinter.PhotoImage(data=b"P6 %d %d 255\n" % img.size + img.tobytes(), format="PPM")


def _goo_cached(key, build):
    image = _goo_skin_cache.get(key)
    if image is None:
        image = _goo_photo(build())
        if len(_goo_skin_cache) > 700:
            _goo_skin_cache.clear()
        _goo_skin_cache[key] = image
    return image


def _goo_skin_image(width, height, fill, outline, bg, radius, rims=True):
    return _goo_cached((width, height, fill, outline, bg, radius, rims),
                       lambda: _goo_skin_pil(width, height, fill, outline, bg, radius, rims))


def _goo_skin_pil(width, height, fill, outline, bg, radius, rims=True, cell=GOO_SKIN_CELL):
    """The skin as an exact-size Pillow image."""
    cols, rows = max(3, -(-width // cell)), max(3, -(-height // cell))
    # Drawn with a 1-cell margin so the straight sides get an outline too, not just the corners.
    padded = Image.new("L", (cols + 2, rows + 2), 0)
    # Corner steps are capped so small boxes keep straight sides instead of turning into hexagons.
    radius_cells = max(1, min(round(radius / cell), 3, (min(cols, rows) - 1) // 3))
    ImageDraw.Draw(padded).rounded_rectangle((1, 1, cols, rows), radius=radius_cells, fill=255)
    shape = padded.crop((1, 1, cols + 1, rows + 1))
    inner = padded.filter(ImageFilter.MinFilter(3)).crop((1, 1, cols + 1, rows + 1))
    edge = ImageChops.subtract(shape, inner)
    frame = Image.new("RGB", (cols, rows), _rgb_tuple(bg))
    frame.paste(_rgb_tuple(fill), mask=inner)
    frame.paste(_rgb_tuple(outline), mask=edge)
    # Scale up to chunky pixels, then trim the extra from the plain middle so the
    # outline lands exactly on the widget's edges.
    big = frame.resize((cols * cell, rows * cell), Image.NEAREST)
    extra_x, extra_y = cols * cell - width, rows * cell - height
    if extra_x or extra_y:
        exact = Image.new("RGB", (width, height))
        half_w, half_h = width // 2, height // 2
        for sx, dx, w in ((0, 0, half_w), (half_w + extra_x, half_w, width - half_w)):
            for sy, dy, h in ((0, 0, half_h), (half_h + extra_y, half_h, height - half_h)):
                exact.paste(big.crop((sx, sy, sx + w, sy + h)), (dx, dy))
        big = exact
    return big


def _goo_outline_for(fill_color):
    """A darker outline, like the goo button's, for boxes without a border of their own."""
    return _blend(fill_color, BLACK, 0.55) if _luma(fill_color) > 0.35 else _blend(fill_color, "#ffffff", 0.08)


def _goo_hex(widget, color):
    """A widget color resolved for the current light/dark mode, or None if it isn't plain #rrggbb."""
    if color in (None, "transparent"):
        return None
    color = widget._apply_appearance_mode(color)
    return color if isinstance(color, str) and color.startswith("#") and len(color) == 7 else None


def _goo_place(canvas, image):
    items = canvas.find_withtag("goo_skin")
    if len(items) == 1:  # swap the picture in place (no item churn on every repaint)
        if canvas.itemcget(items[0], "image") != str(image):
            canvas.itemconfigure(items[0], image=image)
    else:
        canvas.delete("goo_skin")
        canvas.create_image(0, 0, anchor="nw", image=image, tags="goo_skin")
    canvas.tag_raise("goo_skin")


# Bold pixel checkmark on an 8x8 cell grid (the box's outline is the outer ring).
GOO_CHECK_CELLS = ((6, 1), (5, 2), (6, 2), (2, 3), (4, 3), (5, 3), (2, 4), (3, 4), (4, 4), (3, 5))


def _goo_paint_checkbox(w):
    canvas = w._canvas
    width = round(w._apply_widget_scaling(w._checkbox_width))
    height = round(w._apply_widget_scaling(w._checkbox_height))
    bg = _goo_hex(w, w._bg_color)
    hovering = getattr(w, "_goo_hover", False) and w._hover and w._state == "normal"
    checked = w._check_state is True
    if checked:
        fill = _goo_hex(w, w._hover_color if hovering else w._fg_color)
    else:
        fill = _goo_hex(w, w._hover_color) if hovering else bg
        if hovering and fill and bg:
            fill = _blend(bg, fill, 0.35)  # a hint of color, the box still reads as empty
    border = _goo_hex(w, w._border_color)
    mark = _goo_hex(w, w._checkmark_color)
    if not (bg and fill and border and mark):
        return
    outline = _goo_outline_for(fill) if checked else border
    radius = round(w._apply_widget_scaling(w._corner_radius))

    def build():
        img = _goo_skin_pil(width, height, fill, outline, bg, radius, rims=checked)
        if checked:
            draw = ImageDraw.Draw(img)
            sx, sy = width / 8, height / 8
            for cx, cy in GOO_CHECK_CELLS:
                draw.rectangle((round(cx * sx), round(cy * sy), round((cx + 1) * sx) - 1, round((cy + 1) * sy) - 1),
                               fill=_rgb_tuple(mark))
        return img
    _goo_place(canvas, _goo_cached(("check", width, height, fill, outline, bg, radius, checked, mark), build))


def _goo_paint_switch(w):
    canvas = w._canvas
    width = round(w._apply_widget_scaling(w._switch_width))
    height = round(w._apply_widget_scaling(w._switch_height))
    on = w._check_state is True
    bg = _goo_hex(w, w._bg_color)
    track = _goo_hex(w, w._progress_color if on else w._fg_color)
    hovering = getattr(w, "_goo_hover", False) and w._hover and w._state == "normal"
    knob = _goo_hex(w, w._button_hover_color if hovering else w._button_color)
    if not (bg and track and knob):
        return
    cell = GOO_SKIN_CELL
    radius = round(w._apply_widget_scaling(w._corner_radius))

    def build():
        img = _goo_skin_pil(width, height, track, _goo_outline_for(track), bg, radius)
        size = max(cell * 3, (height // cell - 2) * cell)  # the knob sits inside the outline
        top = (height - size) // 2
        x = width - size - cell if on else cell
        # A small knob is drawn by hand: outline ring with its corners cut, solid inside.
        draw = ImageDraw.Draw(img)
        draw.rectangle((x + cell, top, x + size - cell - 1, top + size - 1), fill=_rgb_tuple(_goo_outline_for(track)))
        draw.rectangle((x, top + cell, x + size - 1, top + size - cell - 1), fill=_rgb_tuple(_goo_outline_for(track)))
        draw.rectangle((x + cell, top + cell, x + size - cell - 1, top + size - cell - 1), fill=_rgb_tuple(knob))
        return img
    _goo_place(canvas, _goo_cached(("switch", width, height, track, knob, bg, radius, on), build))


def _goo_flow(draw, x0, x1, y0, y1, cell, phase, fill_rgb, light_rgb, dark_rgb):
    """Liquid running through a filled bar: light ripples travel right, bubbles rise and
    the front edge sloshes. Loops every 16 phases."""
    ncols = (x1 - x0 + 1) // cell
    nrows = (y1 - y0 + 1) // cell
    
    for c in range(ncols):
        for r in range(nrows):
            x = x0 + c * cell
            y = y0 + r * cell
            rect = (x, y, x + cell - 1, y + cell - 1)
            
            if r == 0 and (c - phase) % 8 in (0, 1):
                draw.rectangle(rect, fill=light_rgb)
            elif (c - phase) % 8 == 4 and nrows >= 2 and r == 1:
                draw.rectangle(rect, fill=light_rgb)
            elif (c * 7 + 3) % 11 == 0 and r == nrows - 1 - ((phase // 2 + c) % nrows):
                draw.rectangle(rect, fill=light_rgb)
            elif c == ncols - 1 and (r + phase // 4) % 2 == 0:
                draw.rectangle(rect, fill=dark_rgb)


def _goo_paint_progressbar(w):
    if w._orientation.lower() != "horizontal":
        return
    canvas = w._canvas
    width = round(w._apply_widget_scaling(w._current_width))
    height = round(w._apply_widget_scaling(w._current_height))
    bg, track = _goo_hex(w, w._bg_color), _goo_hex(w, w._fg_color)
    fill = _goo_hex(w, w._progress_color)
    if not (bg and track and fill) or width < 12 or height < 4:
        return
    cell = GOO_SKIN_CELL if height >= 4 * GOO_SKIN_CELL else 2
    cols = max(1, (width - 2 * cell) // cell)
    value = w._determinate_value if w._mode == "determinate" else 0.0
    filled = max(0, min(cols, round(value * cols)))
    outline = _goo_outline_for(track)
    phase = getattr(w, "_goo_phase", None)  # set on bars that flow (Ports), advanced by the app

    def build():
        img = _goo_skin_pil(width, height, track, outline, bg, cell, rims=False, cell=cell)
        draw = ImageDraw.Draw(img)
        # The empty track sits sunken: a shadow along its top.
        if filled:
            right = cell + filled * cell - 1
            bottom = height - cell - 1
            draw.rectangle((cell, cell, right, bottom), fill=_rgb_tuple(fill))
            if phase is not None:
                _goo_flow(draw, cell, right, cell, bottom, cell, phase, _rgb_tuple(fill),
                          _mix_rgb(fill, "#ffffff", 0.45), _mix_rgb(fill, "#000000", 0.25))
        return img
    _goo_place(canvas, _goo_cached(("bar", width, height, track, fill, bg, cell, filled, phase), build))


def _goo_paint_segmented(seg):
    """One pixel strip across all segments; the selected one is a pill inside it.
    Each segment button shows its own slice of the strip, so there are no seams."""
    seg._goo_pending = None
    try:
        buttons = [seg._buttons_dict[v] for v in seg._value_list]
        if not buttons:
            return
        width, height = seg.winfo_width(), seg.winfo_height()
        bg, strip = _goo_hex(seg, seg._bg_color), _goo_hex(seg, seg._sb_fg_color)
        if not (bg and strip) or width < 12 or height < 12:
            return
        cell = GOO_SKIN_CELL
        radius = round(seg._apply_widget_scaling(seg._sb_corner_radius))
        spans = []
        for value, button in zip(seg._value_list, buttons):
            x, bw = button.winfo_x(), button.winfo_width()
            if value == seg._current_value:
                color = _goo_hex(seg, seg._sb_selected_hover_color if button._mouse_inside else seg._sb_selected_color)
            elif button._mouse_inside and button._state == "normal":
                color = _goo_hex(seg, seg._sb_unselected_hover_color)
            else:
                color = None
            spans.append((x, bw, color))
        key = ("seg", width, height, bg, strip, radius, tuple(spans))
        whole = _goo_skin_cache.get(key + ("pil",))
        if whole is None:
            whole = _goo_skin_pil(width, height, strip, _goo_outline_for(strip), bg, radius)
            for x, bw, color in spans:
                if color and bw > 4 * cell and height > 4 * cell:
                    pill = _goo_skin_pil(bw - 2 * cell, height - 2 * cell, color, _goo_outline_for(color), strip, radius)
                    whole.paste(pill, (x + cell, cell))
            _goo_skin_cache[key + ("pil",)] = whole
        for (x, bw, _), button in zip(spans, buttons):
            bh = button.winfo_height()
            image = _goo_cached(key + (x, bw), lambda x=x, bw=bw, bh=bh: whole.crop((x, 0, x + bw, min(height, bh))))
            _goo_place(button._canvas, image)
    except Exception:
        pass


def _goo_queue_segmented(seg):
    if getattr(seg, "_goo_pending", None) is None:
        try:
            seg._goo_pending = seg.after_idle(_goo_paint_segmented, seg)
        except Exception:
            pass


def _goo_skin_paint(widget, fill, border_color=None, border_width=0):
    try:
        canvas = widget._canvas
        mode = widget._apply_appearance_mode
        bg = mode(widget._bg_color)
        border = mode(border_color) if border_width and border_color and border_color != "transparent" else None
        if fill == "transparent" or fill is None:
            if border is None:
                canvas.delete("goo_skin")
                return
            fill_color = bg
        else:
            fill_color = mode(fill)
        width = round(widget._apply_widget_scaling(widget._current_width))
        height = round(widget._apply_widget_scaling(widget._current_height))
        if min(width, height) < 12 or (fill_color == bg and border is None):
            canvas.delete("goo_skin")
            return
        if not all(isinstance(c, str) and c.startswith("#") and len(c) == 7 for c in (fill_color, bg)):
            return
        if border is None or not border.startswith("#") or len(border) != 7:
            border = _goo_outline_for(fill_color)  # no border of its own
        radius = round(widget._apply_widget_scaling(widget._corner_radius))
        _goo_place(canvas, _goo_skin_image(width, height, fill_color, border, bg, radius, rims=fill not in ("transparent", None)))
    except Exception:
        pass  # never let the skin break a widget; it just keeps the plain look


_goo_cels = {}


def _goo_pill_pil(width, height, fill, bg, sag, swell=1.0, squash=0.0, outline=None, drips=True, cell=GOO_SKIN_CELL):
    """A button as a blob of slime, like the Play button: a lumpy pill with little
    drips along its underside. sag lets the drips hang lower, swell (hover) puffs the
    body out to the widget's edges, squash (click) flattens it."""
    cols, rows = max(6, -(-width // cell)), max(5, -(-height // cell))
    cel = _goo_cels.get(fill)
    if cel is None:
        cel = _goo_cels[fill] = GooCel(fill, BLACK)
    ss = GooCel.SS
    soft, draw = cel.canvas((cols, rows))
    # Plain buttons (no drips) use the whole height; slime buttons leave room for drips.
    body_bottom = (rows - 2.4 + 0.3 * (1 - swell) if drips else rows - 0.6 - 0.6 * (1 - swell)) + 0.6 * squash
    swell = max(swell, squash)  # a squished blob spreads out
    inset_x = max(0.5, 0.5 + 1.4 * (1 - swell) - 0.8 * squash)
    inset_y = 0.6 + 0.6 * (1 - swell) + 1.4 * squash
    if not drips:
        # Keep the whole outline inside the widget: puff and squish within a margin.
        inset_x = 1.5 + 0.8 * (1 - swell)
        inset_y = 1.5 + 0.5 * (1 - swell) + 0.5 * squash
        body_bottom = rows - 1.5 - 0.5 * (1 - swell)
    draw.rounded_rectangle((inset_x * ss, inset_y * ss, (cols - inset_x) * ss, body_bottom * ss),
                           radius=min(3.5, rows / 3) * ss, fill=255)
    rng = random.Random(cols * 31 + rows)
    count = (2 if cols < 40 else 3) if drips else 0
    for k in range(count):
        x = cols * (k + 1) / (count + 1) + rng.uniform(-cols * 0.08, cols * 0.08)
        w = rng.uniform(3.4, 4.4)
        length = min(rows - 0.3 - body_bottom, rng.uniform(-0.6, 0.0) + 2.6 * sag)
        draw.ellipse(((x - w / 2) * ss, (body_bottom - 2.5) * ss, (x + w / 2) * ss, (body_bottom + length) * ss), fill=255)
    light = Image.new("L", (cols, rows), 0)
    ImageDraw.Draw(light).rectangle((2, 1, round(cols * 0.55), 1), fill=255)
    shine = Image.new("L", (cols, rows), 0)
    ImageDraw.Draw(shine).rectangle((2, 2, 3, 2), fill=255)
    frame = cel.shade(soft, Image.new("RGB", (cols, rows), _rgb_tuple(bg)), extra_light=light, extra_shine=shine,
                      blur=0.8, outline=outline)
    big = frame.resize((cols * cell, rows * cell), Image.NEAREST)
    # Trim the extra from the plain middle so the blob fits the widget exactly.
    extra_x, extra_y = cols * cell - width, rows * cell - height
    if extra_x or extra_y:
        exact = Image.new("RGB", (width, height))
        half_w, half_h = width // 2, height // 2
        for sx, dx, w in ((0, 0, half_w), (half_w + extra_x, half_w, width - half_w)):
            for sy, dy, h in ((0, 0, half_h), (half_h + extra_y, half_h, height - half_h)):
                exact.paste(big.crop((sx, sy, sx + w, sy + h)), (dx, dy))
        big = exact
    return big


def _goo_button_colors(w):
    """(fill, outline) for a button's goo, or None when it should stay invisible
    (a text-only button that isn't hovered)."""
    hovering = getattr(w, "_mouse_inside", False) and w._hover and w._state == "normal"
    raw = w._hover_color if hovering and w._hover_color is not None else w._fg_color
    bg = _goo_hex(w, w._bg_color)
    border = _goo_hex(w, w._border_color) if w._border_width else None
    fill = _goo_hex(w, raw)
    if fill is None:
        if border is None or bg is None:
            return None
        return bg, border            # an outlined button: goo in the page color with its border
    if border is None and _luma(fill) <= 0.42:
        border = _goo_outline_for(fill)
    return fill, border


def _goo_paint_pill(w):
    """Paint a CTkButton as goo. Returns False if it can't be (then the plain skin is used)."""
    canvas = w._canvas
    width = round(w._apply_widget_scaling(w._current_width))
    height = round(w._apply_widget_scaling(w._current_height))
    bg = _goo_hex(w, w._bg_color)
    if not bg or min(width, height) < 18:
        return False
    colors = _goo_button_colors(w)
    if colors is None:
        canvas.delete("goo_skin")
        return True
    fill, outline = colors
    base = _goo_hex(w, w._fg_color)
    drips = base is not None and _luma(base) > 0.42  # only the bright slime-colored buttons drip
    q = lambda value: round(value * 4) / 4  # quarter steps, so frames get reused from the cache
    sag, swell, squash = q(getattr(w, "_goo_sag", 0.0)), q(getattr(w, "_goo_swell", 0.0)), q(getattr(w, "_goo_squash", 0.0))
    _goo_place(canvas, _goo_cached(("pill", width, height, fill, outline, bg, sag, swell, squash, drips),
                                   lambda: _goo_pill_pil(width, height, fill, bg, sag, swell, squash, outline, drips)))
    return True


def _goo_animate_pill(w):
    """Ease drips, swell and squash toward where the pointer says they should be:
    hovering puffs the goo up and lets the drips hang, pressing squishes it. A few
    frames, then it stops (nothing runs while buttons sit still)."""
    w._goo_anim = None
    try:
        hovering = getattr(w, "_mouse_inside", False) and w._state == "normal"
        pressed = hovering and getattr(w, "_goo_pressed", False)
        moving = False
        for attr, target, speed in (("_goo_sag", 1.0 if hovering else 0.0, 0.2),
                                    ("_goo_swell", 1.0 if hovering else 0.0, 0.34),
                                    ("_goo_squash", 1.0 if pressed else 0.0, 0.5)):
            value = getattr(w, attr, 0.0)
            if abs(value - target) > 0.01:
                setattr(w, attr, value + max(-speed, min(speed, target - value)))
                moving = True
        if not moving:
            return
        _goo_paint_pill(w)
        w._goo_anim = w.after(35, _goo_animate_pill, w)
    except Exception:
        pass


def _goo_kick_pill(w):
    if getattr(w, "_goo_anim", None) is None:
        _goo_animate_pill(w)


def _goo_bind_press(w):
    """Squish on click, like the Play button (once per button)."""
    if getattr(w, "_goo_press_bound", False):
        return
    w._goo_press_bound = True

    def press(_event=None):
        w._goo_pressed = True
        _goo_kick_pill(w)

    def release(_event=None):
        w._goo_pressed = False
        _goo_kick_pill(w)
    for part in (w._canvas, getattr(w, "_text_label", None), getattr(w, "_image_label", None)):
        if part is not None:
            part.bind("<ButtonPress-1>", press, add="+")
            part.bind("<ButtonRelease-1>", release, add="+")


def _goo_center_text(w):
    """Optically center a goo button's text. The pixel fonts leave room for descenders,
    so text sits ~2 px high in a plain pill; slime (dripping) pills sit higher in their
    widget, so there it only needs a nudge right. Done by splitting the spare space
    unevenly between the spacer rows/columns, so the button never grows (padding did,
    and the top bar then clipped the tabs)."""
    label = getattr(w, "_text_label", None)
    if label is None or not label.winfo_manager():
        return
    base = _goo_hex(w, w._fg_color)
    dripping = base is not None and _luma(base) > 0.42
    shift = round(w._apply_widget_scaling(2))
    # CTk centres the text with spacer rows 0/4 and columns 0/4 (each with a minsize).
    min_rows = int(w.grid_rowconfigure(0)["minsize"]) + int(w.grid_rowconfigure(4)["minsize"])
    min_cols = int(w.grid_columnconfigure(0)["minsize"]) + int(w.grid_columnconfigure(4)["minsize"])
    spare_y = round(w._apply_widget_scaling(w._current_height)) - label.winfo_reqheight() - min_rows
    spare_x = round(w._apply_widget_scaling(w._current_width)) - label.winfo_reqwidth() - min_cols
    nudge = min(shift, (spare_y - 1) // 2)  # small buttons have less room to spare
    if not dripping and nudge > 0:
        w.grid_rowconfigure(2, weight=0)
        w.grid_rowconfigure(0, weight=spare_y // 2 + nudge)
        w.grid_rowconfigure(4, weight=max(1, spare_y // 2 - nudge))
    # The pixel fonts leave a blank pixel or two after the last letter, so the text looks
    # a touch left. Grid weights couldn't move it (the spacer columns soak up the split),
    # so it's pushed right with left padding, only when there's room to spare.
    pad_x = (2 * shift, 0) if spare_x > 2 * shift + 2 else (0, 0)
    flat = lambda v: tuple(int(n) for n in (v if isinstance(v, (tuple, list)) else str(v).split()))
    info = label.grid_info()
    have_x, have_y = flat(info.get("padx", 0)), flat(info.get("pady", 0))
    if (have_x * 2)[:2] != pad_x or any(have_y):  # only touch the grid when it changes (no redraw loops)
        label.grid_configure(padx=pad_x, pady=0)


def _install_goo_skin():
    """Wrap CustomTkinter's drawing so every card, button and input box gets the skin."""
    if Image is None or getattr(ctk, "_goo_skinned", False):
        return
    ctk._goo_skinned = True

    def wrap(cls, paint):
        original = cls._draw

        def _draw(self, no_color_updates=False):
            original(self, no_color_updates)
            paint(self)
        cls._draw = _draw

    wrap(ctk.CTkFrame, lambda w: _goo_skin_paint(w, w._fg_color, w._border_color, w._border_width))
    wrap(ctk.CTkEntry, lambda w: _goo_skin_paint(w, w._fg_color, w._border_color, w._border_width))
    wrap(ctk.CTkTextbox, lambda w: _goo_skin_paint(w, w._fg_color, w._border_color, w._border_width))

    def button_fill(w):
        hovering = getattr(w, "_mouse_inside", False) and w._hover and w._state == "normal"
        if hovering and w._hover_color is not None:
            return w._hover_color
        return w._fg_color

    wrap(ctk.CTkLabel, lambda w: _goo_skin_paint(w, w._fg_color))  # chips and badges

    def option_menu(w):
        _goo_skin_paint(w, w._fg_color)
        w._canvas.tag_raise("dropdown_arrow")  # the arrow is drawn on the same canvas
    wrap(ctk.CTkOptionMenu, option_menu)
    def button(w):
        if isinstance(w.master, ctk.CTkSegmentedButton):
            _goo_queue_segmented(w.master)  # segments share one strip, painted together
            return
        try:
            if _goo_paint_pill(w):  # every button is goo, like Play
                _goo_bind_press(w)
                _goo_center_text(w)
                return
        except Exception:
            pass
        _goo_skin_paint(w, button_fill(w), w._border_color, w._border_width)
    wrap(ctk.CTkButton, button)
    for name in ("_on_enter", "_on_leave"):
        original = getattr(ctk.CTkButton, name)

        def hover(self, event=None, _original=original):
            _original(self, event)
            button(self)
            if not isinstance(self.master, ctk.CTkSegmentedButton):
                _goo_kick_pill(self)
        setattr(ctk.CTkButton, name, hover)

    def safe(paint):
        def run(w):
            try:
                paint(w)
            except Exception:
                pass  # never let the skin break a widget
        return run
    wrap(ctk.CTkProgressBar, safe(_goo_paint_progressbar))
    for cls, paint in ((ctk.CTkCheckBox, _goo_paint_checkbox), (ctk.CTkSwitch, _goo_paint_switch)):
        wrap(cls, safe(paint))
        for name, inside in (("_on_enter", True), ("_on_leave", False)):
            original = getattr(cls, name)

            def hover(self, event=0, _original=original, _inside=inside, _paint=safe(paint)):
                _original(self, event)
                self._goo_hover = _inside
                _paint(self)
            setattr(cls, name, hover)


class GooCel:
    """Flat 2D goo: shapes are drawn soft and fused (metaball style), then filled with
    one flat tone and a hard outline. All the heavy lifting is Pillow, so it stays cheap."""
    SS = 2  # shapes are drawn at 2x and fused before shrinking to the pixel grid
    THRESH = [255 if v >= 118 else 0 for v in range(256)]

    def __init__(self, accent, black):
        self.pal = {"out": _mix_rgb(accent, black, 0.7), "deep": _mix_rgb(accent, black, 0.45),
                    "shadow": _mix_rgb(accent, black, 0.24), "base": _rgb_tuple(accent),
                    "light": _mix_rgb(accent, "#ffffff", 0.38), "shine": _mix_rgb(accent, "#ffffff", 0.88)}

    def canvas(self, size):
        img = Image.new("L", (size[0] * self.SS, size[1] * self.SS), 0)
        return img, ImageDraw.Draw(img)

    def shade(self, soft, backdrop, extra_light=None, extra_shine=None, blur=1.1, outline=None):
        m = soft.filter(ImageFilter.GaussianBlur(self.SS * blur)).resize(backdrop.size, Image.BOX).point(self.THRESH)
        outline_color = _rgb_tuple(outline) if outline else None
        outline = ImageChops.subtract(m.filter(ImageFilter.MaxFilter(3)), m)
        frame = backdrop.copy()
        pal = self.pal
        frame.paste(outline_color or pal["out"], mask=outline)
        frame.paste(pal["base"], mask=m)
        return frame  # flat 2D goo: solid slime and its outline, no light or shadow


SLIME_BAR_ROWS = 4.6


def _slime_bar_cell(width):
    """Pixel size shared by the Play banner and the slime ceiling, so their bars match."""
    return max(3, round(width / 300))


def _slime_bar_rest(cols, rng):
    """The resting, gently lumpy underside of the slime bar (in cells from the top)."""
    p = [rng.uniform(0, 6.3) for _ in range(3)]
    return [SLIME_BAR_ROWS + 0.4 * math.sin(x * 0.05 + p[0]) + 0.2 * math.sin(x * 0.13 + p[1])
            + 0.08 * math.sin(x * 0.27 + p[2]) for x in range(cols + 1)]


# Animations run at 20 fps. Their physics were tuned per 10 fps tick, so every step
# advances by ANIM_DT of a tick: same motion and timing, twice the frames.
ANIM_DT = 0.5


def _damp(factor, dt):
    """A per-tick damping factor, scaled to a step of dt ticks."""
    return factor ** dt


def _blit(canvas, item, frame, cell):
    """Show a small RGB frame on a canvas image item, scaled up by cell.

    Reuses one source and one zoomed photo per item and only copies the rectangle
    that changed since the last frame (resting goo costs nothing), instead of
    decoding and zooming a whole new image every frame."""
    state = canvas.__dict__.setdefault("_blits", {}).get(item)
    if state is None or state["cell"] != cell or state["prev"].size != frame.size:
        src = tkinter.PhotoImage(master=canvas)
        dst = tkinter.PhotoImage(master=canvas, width=frame.size[0] * cell, height=frame.size[1] * cell)
        state = {"cell": cell, "src": src, "dst": dst, "prev": None}
        canvas._blits = {item: state}  # one goo image per canvas; drop images of deleted items
        canvas.itemconfigure(item, image=dst)
        box = (0, 0) + frame.size
    else:
        if state["prev"] is frame:
            return
        box = ImageChops.difference(frame, state["prev"]).getbbox()
        if box is None:
            state["prev"] = frame
            return
    state["prev"] = frame
    part = frame.crop(box) if box != (0, 0) + frame.size else frame
    state["src"].configure(data=b"P6 %d %d 255\n" % part.size + part.tobytes(), format="PPM")
    dst = state["dst"]
    dst.tk.call(dst.name, "copy", state["src"].name, "-from", 0, 0, part.size[0], part.size[1],
                "-zoom", cell, cell, "-to", box[0] * cell, box[1] * cell)


def _slime_wave(x, t):
    """The bar's underside rolls in slow waves (cells, added to its resting shape)."""
    return 0.27 * math.sin(x * 0.07 + t * 0.05) + 0.12 * math.sin(x * 0.19 - t * 0.09)


class SlimeBanner:
    """The Play banner: a liquid bar along the top with drips that fill up, stretch,
    pinch off and land in puddles that spread and soak away."""

    def __init__(self, cols, rows, accent, black, hero_bg, seed=9, floor=True):
        self.floor = floor  # False: drops just fall out of view (the thin bar on other pages)
        self.cols, self.rows = cols, rows
        self.cel = GooCel(accent, black)
        rng = self.rng = random.Random(seed)
        self.frame = 0
        # Dithered backdrop, darker toward the bottom-left where the title sits.
        bayer = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
        shades = [_mix_rgb(hero_bg, black, i / 6) for i in range(7)]
        back = Image.new("RGB", (cols, rows))
        px = []
        for y in range(rows):
            t = y / max(1, rows - 1)
            for x in range(cols):
                s = min(1.0, t * 0.75 + (1 - x / cols) * t * 0.5) * 6
                px.append(shades[min(6, int(s) + (1 if (s - int(s)) * 16 > bayer[y % 4][x % 4] else 0))])
        back.putdata(px)
        self.backdrop = back
        self.band = SLIME_BAR_ROWS  # same bar as the slime ceiling on the other pages
        self.rest = _slime_bar_rest(cols, rng)
        self.u = [0.0] * (cols + 1)
        self.v = [0.0] * (cols + 1)
        self.surface = list(self.rest)
        # Glossy streaks along the top of the bar.
        self.streaks, x = [], rng.uniform(3, 10)
        while x < cols:
            self.streaks.append((x, rng.uniform(5, 12)))
            x += rng.uniform(20, 45)
        self.drips, x = [], rng.uniform(4, 9)
        while x < cols - 4:
            right = x > cols * 0.5
            self.drips.append(self._new_drip(x, right))
            lump_x = x + rng.uniform(6, 9)
            if rng.random() < 0.6 and lump_x < cols - 2:  # a lazy lump of goo between drips
                self.drips.append(self._new_drip(lump_x, right, lump=True))
            x += rng.uniform(14, 26)
        self.drops, self.puddles, self.specks = [], [], []
        for _ in range(40):  # start mid-scene, not all at rest
            self.step(1.0)

    def _new_drip(self, x, right, lump=False):
        rng = self.rng
        width = rng.uniform(5, 8) if lump else (rng.uniform(3.4, 5.6) if right else rng.uniform(3.0, 4.4))
        d = {"x": x, "w": width, "right": right, "lump": lump, "len": rng.uniform(0.5, 4), "vel": 0.0,
             "mass": rng.uniform(0, 0.6), "ox": 0.0, "ovx": 0.0, "pinch": 0.0, "wait": rng.randint(0, 120)}
        self._plan(d)
        return d

    def _plan(self, d):
        rng = self.rng
        if d["lump"]:  # swells and sags a little, never lets go
            d["rate"], d["full"], d["reach"] = rng.uniform(0.004, 0.01), 1.0, rng.uniform(1, 3)
        elif d["right"]:
            d["rate"], d["full"] = rng.uniform(0.006, 0.016), rng.uniform(0.8, 1.0)
            d["reach"] = rng.uniform(self.rows * 0.13, self.rows * 0.35)
        else:  # over the title: slower, shorter
            d["rate"], d["full"] = rng.uniform(0.003, 0.008), rng.uniform(0.6, 1.0)
            d["reach"] = rng.uniform(self.rows * 0.07, self.rows * 0.17)

    def kick(self, x, amount):
        i = int(round(x))
        for dx, w in ((0, 1.0), (-1, 0.7), (1, 0.7), (-2, 0.35), (2, 0.35), (-3, 0.1), (3, 0.1)):
            if 0 <= i + dx <= self.cols:
                self.u[i + dx] += amount * w

    def step(self, dt=ANIM_DT):
        rows, cols = self.rows, self.cols
        self.frame += dt
        u, v = self.u, self.v
        for _ in range(max(1, round(2 * dt))):  # the ripple solver runs in fixed half-tick passes
            for x in range(cols + 1):
                left = u[x - 1] if x else u[x]
                right = u[x + 1] if x < cols else u[x]
                v[x] = (v[x] + (left + right - 2 * u[x]) * 0.2 - u[x] * 0.02) * 0.985  # ripples bounce a while
            for x in range(cols + 1):
                u[x] += v[x]
        t = self.frame
        self.surface = [self.rest[x] + u[x] + 0.35 * math.sin(x * 0.08 + t * 0.045) + 0.3 * math.sin(x * 0.045 - t * 0.03)
                        for x in range(cols + 1)]
        for d in self.drips:
            # Sideways wobble: a soft spring, set off when the drip snaps back.
            d["ovx"] = (d["ovx"] - d["ox"] * 0.08 * dt) * _damp(0.96, dt)
            d["ox"] += d["ovx"] * dt
            if d["wait"] > 0:
                d["wait"] -= dt
                d["vel"] = (d["vel"] + (1.0 - d["len"]) * 0.16 * dt) * _damp(0.9, dt)  # boings up and down after the snap
                d["len"] += d["vel"] * dt
                continue
            d["mass"] += d["rate"] * dt
            fill = d["mass"] / d["full"]
            if d["lump"] and (fill >= 1 or fill <= 0):
                d["rate"] = -d["rate"]
                fill = max(0.0, min(1.0, fill))
            if fill < 1:
                # Slowly fills and sags; heavier goo hangs lower.
                # Slowly fills and sags, and bobs on its strand like it's on a spring.
                target = 1.0 + d["reach"] * fill ** 1.6 + 0.5 * fill * math.sin(self.frame * 0.13 + d["x"])
                d["vel"] = (d["vel"] + (target - d["len"]) * 0.07 * dt) * _damp(0.88, dt)
                d["pinch"] = max(0.0, d["pinch"] - 0.05 * dt)
            else:
                # Too heavy: it stretches faster and faster and the neck pinches thin.
                d["vel"] = min(1.2, d["vel"] + (0.035 + d["vel"] * 0.04) * dt)
                d["pinch"] = min(1.0, d["pinch"] + 0.06 * dt)
            d["len"] += d["vel"] * dt
            if d["pinch"] >= 1.0 and d["len"] > 4:
                self._let_go(d)
        floor = rows - 1.0
        for drop in self.drops:
            drop["vy"] = min(2.6, drop["vy"] + 0.14 * dt)
            drop["y"] += drop["vy"] * dt
            if not self.floor:
                drop["done"] = drop["y"] - drop["r"] * 2 > rows
            elif drop["y"] + drop["r"] * 0.6 >= floor:
                drop["done"] = True
                self._land(drop)
        self.drops = [d for d in self.drops if not d.get("done")]
        for p in self.puddles:
            p["age"] += dt
            p["hv"] = (p["hv"] + (p["h0"] - p["h"]) * 0.18 * dt) * _damp(0.8, dt)  # jiggles after a hit
            p["h"] += p["hv"] * dt
            if p["w"] < p["wmax"]:
                p["w"] += (p["wmax"] - p["w"]) * (1 - _damp(0.88, dt))  # spreads out
            if p["age"] > 60:
                p["h0"] = max(0.0, p["h0"] - 0.012 * dt)  # then soaks away
                p["wmax"] = max(0.0, p["wmax"] - 0.03 * dt)
                p["w"] = min(p["w"], p["wmax"])
        self.puddles = [p for p in self.puddles if p["h0"] > 0.15 and p["w"] > 1]
        for s in self.specks:
            s["x"] += s["vx"] * dt
            s["vy"] += 0.18 * dt
            s["y"] += s["vy"] * dt
            s["life"] -= dt
        self.specks = [s for s in self.specks if s["life"] > 0 and s["y"] < rows]

    def _let_go(self, d):
        rng = self.rng
        top = self.surface[min(int(d["x"]), self.cols)]
        r = self._bulb_r(d)
        self.drops.append({"x": d["x"] + d["ox"], "y": top + d["len"] - r, "r": r, "vy": max(0.25, d["vel"])})
        self.kick(d["x"], 2.6)   # the strand snaps back up into the bar, which bounces
        d.update(len=d["len"] * 0.35, vel=-0.6, mass=0.05, pinch=0.0, wait=rng.randint(30, 160))
        d["ovx"] += rng.choice((-1, 1)) * rng.uniform(0.3, 0.5)
        self._plan(d)

    def _land(self, drop):
        rng = self.rng
        for p in self.puddles:
            if abs(p["x"] - drop["x"]) < p["w"] / 2 + 3:
                p.update(wmax=min(16, p["wmax"] + drop["r"] * 1.6), h0=min(2.6, p["h0"] + 0.25), age=0)
                p["hv"] += 0.9 + drop["vy"] * 0.2
                break
        else:
            if len(self.puddles) >= 5:
                self.puddles.pop(0)
            self.puddles.append({"x": drop["x"], "w": drop["r"] * 2, "wmax": drop["r"] * 3.5 + rng.uniform(1, 3),
                                 "h0": 1.5, "h": 0.5, "hv": 1.0, "age": 0})
        for _ in range(rng.randint(2, 4)):
            self.specks.append({"x": drop["x"], "y": self.rows - 2.0, "vx": rng.uniform(-0.7, 0.7),
                                "vy": rng.uniform(-1.3, -0.6), "life": rng.randint(6, 11)})

    @staticmethod
    def _bulb_r(d):
        return d["w"] * 0.42 + min(1.0, d["mass"] / d["full"]) * d["w"] * 0.3

    def render(self):
        cols, rows, ss = self.cols, self.rows, GooCel.SS
        soft, draw = self.cel.canvas((cols, rows))
        sf = [v + _slime_wave(x, self.frame) for x, v in enumerate(self.surface)]
        # The bar.
        pts = [(0, -ss * 4), (cols * ss, -ss * 4)]
        pts += [(x * ss, sf[x] * ss) for x in range(cols, -1, -1)]
        draw.polygon(pts, fill=255)
        glints = []
        # Drips: a thick root out of the bar, a strand that thins as it pinches, and a round bulb.
        for d in self.drips:
            x, w, length = d["x"], d["w"], max(0.3, d["len"])
            top = sf[min(int(x), cols)]
            r = self._bulb_r(d)
            bx = x + d["ox"]
            by = top + length - r * (1 + 0.35 * d["pinch"])
            neck = w * (0.8 - 0.65 * d["pinch"]) / 2
            root = w * 0.8  # flares out where it leaves the bar
            draw.polygon([((x - root) * ss, (top - 1) * ss), ((x + root) * ss, (top - 1) * ss),
                          ((x + w * 0.45) * ss, (top + min(2.5, length * 0.5)) * ss),
                          ((x - w * 0.45) * ss, (top + min(2.5, length * 0.5)) * ss)], fill=255)
            draw.polygon([((x - w / 2) * ss, (top - 1) * ss), ((x + w / 2) * ss, (top - 1) * ss),
                          ((bx + neck) * ss, by * ss), ((bx - neck) * ss, by * ss)], fill=255)
            ry = r * (1 + 0.3 * d["pinch"])  # heavier bulbs pull long, like a teardrop
            if length > 1.5:
                draw.ellipse(((bx - r) * ss, (by - ry * 0.6) * ss, (bx + r) * ss, (by + ry * 1.4) * ss), fill=255)
                if r > 1.6 and not d["lump"]:
                    glints.append((bx - r * 0.45, by - ry * 0.1))
        for drop in self.drops:
            r, x, y = drop["r"], drop["x"], drop["y"]
            stretch = 1 + drop["vy"] * 0.18
            draw.ellipse(((x - r / stretch ** 0.5) * ss, (y - r * stretch) * ss,
                          (x + r / stretch ** 0.5) * ss, (y + r) * ss), fill=255)
            if r > 1.6:
                glints.append((x - r * 0.4, y - r * 0.3))
            tail = r * 0.45
            draw.ellipse(((x - tail) * ss, (y - r * stretch - tail * 3) * ss, (x + tail) * ss, (y - r * stretch + tail) * ss), fill=255)
        for p in self.puddles:
            h = max(0.4, p["h"])
            draw.ellipse(((p["x"] - p["w"] / 2) * ss, (rows - h * 1.2) * ss, (p["x"] + p["w"] / 2) * ss, (rows + h) * ss), fill=255)
        # Cel highlight: a lit band across the top of the bar, glossy streaks and glints.
        light = Image.new("L", (cols, rows), 0)
        ImageDraw.Draw(light).polygon([(0, 0), (cols, 0)] + [(x, sf[x] * 0.42) for x in range(cols, -1, -3)], fill=255)
        gloss = Image.new("L", (cols, rows), 0)
        gd = ImageDraw.Draw(gloss)
        for sx, sw in self.streaks:
            gd.line(((sx, 2), (sx + sw, 2)), fill=255)
        for gx, gy in glints:
            gd.rectangle((round(gx), round(gy), round(gx), round(gy) + 1), fill=255)
        frame = self.cel.shade(soft, self.backdrop, extra_light=light, extra_shine=gloss)
        fd = ImageDraw.Draw(frame)
        for s in self.specks:
            fd.point((s["x"], s["y"]), fill=self.cel.pal["light"] if s["life"] > 4 else self.cel.pal["shadow"])
        return frame


class GooButton(tkinter.Canvas):
    """A button made of flat pixel slime: a lumpy pill with drips sagging off its
    underside. It swells on hover and squishes when clicked. Supports the bits of
    the CTkButton API Goop uses (configure/cget text, state, fg_color)."""
    CELL = 3

    def __init__(self, master, text, command, width=180, height=52, drip_room=18, bg=None,
                 fg_color=None, text_color=None, text_color_disabled=None, font=None):
        self._cols = -(-(width + 6 * self.CELL) // self.CELL)
        self._rows = -(-(height + 2 * self.CELL + drip_room) // self.CELL)
        super().__init__(master, width=self._cols * self.CELL, height=self._rows * self.CELL, bg=bg,
                         highlightthickness=0, borderwidth=0, cursor="hand2")
        self._bg = bg
        self._body_rows = (height + 2 * self.CELL) / self.CELL
        self._opts = {"text": text, "state": "normal", "fg_color": fg_color or ACCENT,
                      "text_color": text_color or BLACK, "text_color_disabled": text_color_disabled or TEXT_FAINT}
        self._command = command
        self._backdrop = Image.new("RGB", (self._cols, self._rows), _rgb_tuple(bg))
        self._cel_for = {}
        rng = random.Random(len(text) + width)
        self._drips = [{"x": f, "w": rng.uniform(3.0, 4.2), "len": 0.0, "vel": 0.0, "phase": rng.uniform(0, 6.3),
                        "speed": rng.uniform(0.02, 0.04), "reach": rng.uniform(1.5, 3.2)}
                       for f in (0.2, 0.47, 0.78)]
        self._swell = self._swell_v = self._squash = self._squash_v = 0.0
        self._hover = self._pressed = False
        self._t = rng.uniform(0, 100)
        self._image_item = self.create_image(0, 0, anchor="nw")
        self._font = _pixel_font(font or (UI_FONT, 18, "bold"), display=True)
        self._fit_cache = {}
        self._text_item = self.create_text(0, 0, text=text, font=self._font)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.step(settle=True)

    # -- CTkButton-compatible bits --
    def cget(self, key):
        if key in self._opts:
            return self._opts[key]
        return super().cget(key)

    def configure(self, **kwargs):
        mine = {k: kwargs.pop(k) for k in list(kwargs) if k in self._opts or k == "command"}
        if "command" in mine:
            self._command = mine.pop("command")
        self._opts.update(mine)
        if self._opts["state"] == "disabled":
            self._hover = self._pressed = False
        if kwargs:
            super().configure(**kwargs)
        if mine:
            super().configure(cursor="hand2" if self._opts["state"] != "disabled" else "arrow")
            self.render()

    config = configure

    def _fitted_font(self, text):
        """Shrink the label until it fits inside the blob (e.g. "Finish setup")."""
        if text not in self._fit_cache:
            import tkinter.font as tkfont
            family, size, *style = self._font
            room = (self._cols - 12) * self.CELL
            while size > 10 and tkfont.Font(family=family, size=size, weight="bold" if "bold" in style else "normal").measure(text) > room:
                size -= 1
            self._fit_cache[text] = (family, size, *style)
        return self._fit_cache[text]

    # -- interaction --
    def _enabled(self):
        return self._opts["state"] != "disabled"

    def _set_hover(self, on):
        self._hover = on and self._enabled()

    def _on_press(self, _event):
        if self._enabled():
            self._pressed = True
            self._squash_v += 0.5

    def _on_release(self, event):
        if not self._pressed:
            return
        self._pressed = False
        self._swell_v += 0.35  # springs back up, then wobbles
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        if inside and self._enabled() and self._command:
            self._command()

    # -- animation --
    def step(self, settle=False, dt=ANIM_DT):
        """Advance the springs and the drips by one frame (Goop's banner timer drives it)."""
        self._t += dt
        live = self._enabled()
        target_swell = 0.8 if self._hover else 0.0
        target_squash = 1.0 if self._pressed else 0.0
        self._swell_v = (self._swell_v + (target_swell - self._swell) * 0.2 * dt) * _damp(0.72, dt)
        self._swell += self._swell_v * dt
        self._squash_v = (self._squash_v + (target_squash - self._squash) * 0.3 * dt) * _damp(0.65, dt)
        self._squash += self._squash_v * dt
        for d in self._drips:
            sag = 0.5 + 0.5 * math.sin(self._t * d["speed"] + d["phase"]) if live else 0.2
            target = d["reach"] * sag + (1.6 if self._hover else 0.0)
            if settle:
                d["len"], d["vel"] = target, 0.0
            d["vel"] = (d["vel"] + (target - d["len"]) * 0.08 * dt) * _damp(0.8, dt)
            d["len"] += d["vel"] * dt

    def _cel(self):
        color = self._opts["fg_color"] if self._enabled() or self._opts["fg_color"] != ACCENT else _blend(ACCENT, self._bg, 0.55)
        if color not in self._cel_for:
            self._cel_for[color] = GooCel(color, BLACK)
        return self._cel_for[color]

    def render(self):
        # Skip frames that would look the same (springs at rest, drips within half a cell).
        key = (round(self._swell * 6), round(self._squash * 6), tuple(round(d["len"] * 3) for d in self._drips),
               self._enabled(), self._opts["text"], self._opts["fg_color"], self._opts["text_color"], self._bg, self._cols)
        if key == getattr(self, "_shown_key", None):
            return
        self._shown_key = key
        cols, ss = self._cols, GooCel.SS
        cel = self._cel()
        soft, draw = cel.canvas((cols, self._rows))
        grow, squash = self._swell, self._squash
        left, top = 3.0 - grow - squash * 0.6, 1.5 - grow + squash * 0.9
        right, bottom = cols - 3.0 + grow + squash * 0.6, self._body_rows - 0.5 + grow * 0.5
        radius = (bottom - top) / 2
        draw.rounded_rectangle((left * ss, top * ss, right * ss, bottom * ss), radius=radius * ss, fill=255)
        for d in self._drips:
            x, w = left + (right - left) * d["x"], d["w"]
            base = bottom - 1.2
            r = w * 0.48
            length = max(0.0, min(d["len"], self._rows - 1.5 - r * 1.4 - base))  # stays inside the button
            draw.polygon([((x - w * 0.8) * ss, (base - 1) * ss), ((x + w * 0.8) * ss, (base - 1) * ss),
                          ((x + w * 0.35) * ss, (base + length) * ss), ((x - w * 0.35) * ss, (base + length) * ss)], fill=255)
            draw.ellipse(((x - r) * ss, (base + length - r * 0.4) * ss, (x + r) * ss, (base + length + r * 1.4) * ss), fill=255)
        light = Image.new("L", (cols, self._rows), 0)
        ImageDraw.Draw(light).rounded_rectangle((left + 1, top, right - 1, top + (bottom - top) * 0.36),
                                                radius=max(1, radius * 0.7), fill=255)
        shine = Image.new("L", (cols, self._rows), 0)
        sx = round(left + radius * 0.9)
        ImageDraw.Draw(shine).line(((sx, round(top + 1)), (sx + 6, round(top + 1))), fill=255)
        frame = cel.shade(soft, self._backdrop, extra_light=light, extra_shine=shine)
        _blit(self, self._image_item, frame, self.CELL)
        middle = (top + bottom) / 2 * self.CELL
        self.coords(self._text_item, cols * self.CELL / 2, middle)
        self.itemconfigure(self._text_item, text=self._opts["text"], font=self._fitted_font(self._opts["text"]),
                           fill=self._opts["text_color"] if self._enabled() else self._opts["text_color_disabled"])


class SlimeCeiling(tkinter.Canvas):
    """The slime bar under the top bar on every page but Play. It is the Play banner's
    slime (same bar, drips, bounce and drops), just cut short: drops fall out of view
    instead of landing. Ticked by the app only while Goop is in view."""
    ROWS = 16

    def __init__(self, master, bg):
        self.CELL = 4
        super().__init__(master, height=self.ROWS * self.CELL, bg=bg, highlightthickness=0, borderwidth=0)
        self._bg = bg
        self._goo = None
        self._cols = 0
        self._dirty = True
        self._image_item = self.create_image(0, 0, anchor="nw")
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, event):
        cell = _slime_bar_cell(event.width)
        cols = max(20, event.width // cell + 1)
        if cols == self._cols and cell == self.CELL:
            return
        if cell != self.CELL:
            self.CELL = cell
            self.configure(height=self.ROWS * cell)
        self._cols = cols
        self._goo = SlimeBanner(cols, self.ROWS, ACCENT, BLACK, self._bg, seed=7, floor=False)
        self._dirty = True
        self.render()

    def step(self):
        """Advance one frame; returns True if anything changed."""
        if self._goo is None:
            return False
        self._goo.step(ANIM_DT)
        self._dirty = True
        return True

    def render(self):
        if not self._dirty or self._goo is None:
            return
        self._dirty = False
        frame = self._goo.render()
        _blit(self, self._image_item, frame, self.CELL)


class GooMarker(tkinter.Canvas):
    """The open tab's marker: a small slime blob. Switching tabs, its front races to
    the new tab and the back follows a moment later, so it stretches thin like goo
    and snaps back into a blob."""
    CELL = 2

    def __init__(self, master, width, bg):
        self._cols, self._rows = -(-width // self.CELL), 6
        self._half = 5.5  # half the blob's width in cells; set to the tab label's width
        super().__init__(master, width=self._cols * self.CELL, height=self._rows * self.CELL, bg=bg,
                         highlightthickness=0, borderwidth=0)
        self._cel = GooCel(ACCENT, BLACK)
        self._backdrop = Image.new("RGB", (self._cols, self._rows), _rgb_tuple(bg))
        self._head = self._tail = None
        self._head_v = self._tail_v = 0.0
        self._target = 0.0
        self._after = None
        self._image_item = self.create_image(0, 0, anchor="nw")

    def move_to(self, x_px, animate=True, width_px=None):
        self._target = x_px / self.CELL
        if width_px:
            self._half = max(4.0, width_px / self.CELL / 2 - 1)
        if self._head is None or not animate:
            self._head = self._tail = self._target
            self._head_v = self._tail_v = 0.0
            self._render()
        elif self._after is None:
            self._tick()

    def _tick(self):
        self._after = None
        self._head_v = (self._head_v + (self._target - self._head) * 0.3) * 0.55
        self._head += self._head_v
        self._tail_v = (self._tail_v + (self._head - self._tail) * 0.09) * 0.72  # the back lags behind
        self._tail += self._tail_v
        self._render()
        if max(abs(self._target - self._head), abs(self._head - self._tail), abs(self._tail_v)) > 0.05:
            self._after = self.after(16, self._tick)
        else:
            self._head = self._tail = self._target
            self._render()

    def _render(self):
        ss, mid = GooCel.SS, self._rows / 2
        soft, draw = self._cel.canvas((self._cols, self._rows))
        head, tail = self._head, self._tail
        gap = abs(head - tail)
        full = self._half
        for x, half in ((head, full), (tail, max(2.5, full - gap * 0.08))):
            draw.rounded_rectangle(((x - half) * ss, (mid - 1.3) * ss, (x + half) * ss, (mid + 1.3) * ss),
                                   radius=1.3 * ss, fill=255)
        bridge = max(0.5, 1.0 - gap * 0.02)  # the strand thins the further it stretches
        draw.rectangle((min(head, tail) * ss, (mid - bridge) * ss, max(head, tail) * ss, (mid + bridge) * ss), fill=255)
        frame = self._cel.shade(soft, self._backdrop, blur=0.7)
        _blit(self, self._image_item, frame, self.CELL)


class SpeechBubble(tkinter.Canvas):
    """The slime buddy's speech: a little blob of slime (same goo as the buttons) with
    drips hanging toward him, and text that types itself out a letter at a time, with
    short pauses on punctuation. Mimics the bits of CTkLabel the app uses:
    configure(text=) and cget("text")."""

    def __init__(self, master, font, bg, fill, border, fg, width_px=250):
        super().__init__(master, bg=bg, highlightthickness=0, borderwidth=0, width=10, height=10)
        self._font, self._bg, self._fill, self._border, self._fg = font, bg, fill, border, fg
        self._width_px, self._text, self._shown = width_px, "", 0
        self._box_item = None
        self._typing = self._hide_job = None
        self.on_show = self.on_hide = None
        self._text_item = self.create_text(2, 1, anchor="nw", font=font, fill=fg, width=width_px, justify="center")

    def configure(self, cnf=None, text=None, text_color=None, **kw):
        if cnf or kw:
            super().configure(cnf, **kw)
        if text is None or text == self._text:
            return
        self._text, self._shown = text, 0
        if self._typing:
            self.after_cancel(self._typing)
            self._typing = None
        self.itemconfigure(self._text_item, text="")
        if not text:
            if self.on_hide:
                self.on_hide()
            return
        # Size for the whole line up front, so the words don't shift while typing.
        self.itemconfigure(self._text_item, text=text)
        x0, y0, x1, y1 = self.bbox(self._text_item)
        self.itemconfigure(self._text_item, text="")
        # A soft box (same skin as the buttons, no outline) sized for the full line, with
        # a little pixel tail pointing down at him. The text is typed inside it, so the
        # letters never spill out while they appear.
        pad_x, pad_y, tail = 10, 5, 6
        width, box_h = x1 - x0 + 2 * pad_x, y1 - y0 + 2 * pad_y
        height = box_h + tail
        img = Image.new("RGB", (width, height), _rgb_tuple(self._bg))
        img.paste(_goo_skin_pil(width, box_h, self._fill, self._fill, self._bg, 8, rims=False), (0, 0))
        draw, c, mid = ImageDraw.Draw(img), 3, width // 2
        for row, half in enumerate((3, 2, 1)):  # stepped pixel tail
            y = box_h - 3 + row * c
            draw.rectangle((mid - half * c, y, mid + half * c - 1, y + c - 1), fill=_rgb_tuple(self._fill))
        self._box_image = tkinter.PhotoImage(data=b"P6 %d %d 255\n" % img.size + img.tobytes(), format="PPM")
        if getattr(self, "_box_item", None) is None:
            self._box_item = self.create_image(0, 0, anchor="nw")
            self.tag_lower(self._box_item)
        self.itemconfigure(self._box_item, image=self._box_image)
        super().configure(width=width, height=height)
        self.coords(self._text_item, width // 2, pad_y - 1)
        self.itemconfigure(self._text_item, anchor="n")
        if self.on_show:
            self.on_show()
        self._type()

    config = configure

    def cget(self, key):
        return self._text if key == "text" else super().cget(key)

    def hide_after(self, ms):
        if self._hide_job:
            self.after_cancel(self._hide_job)
        self._hide_job = self.after(ms, lambda: self.configure(text=""))

    def _type(self):
        self._typing = None
        self._shown += 1
        self.itemconfigure(self._text_item, text=self._text[:self._shown])
        if self._shown < len(self._text):
            last = self._text[self._shown - 1]
            self._typing = self.after(200 if last in ".!?" else 90 if last == "," else 35, self._type)


def _install_auto_scrollbars():
    """Scrolling pages only show their scrollbar when there's something to scroll."""
    if getattr(ctk.CTkScrollableFrame, "_goo_auto", False):
        return
    ctk.CTkScrollableFrame._goo_auto = True
    original = ctk.CTkScrollableFrame.__init__

    def init(self, *args, **kwargs):
        original(self, *args, **kwargs)

        def follow(top, bottom):
            # Runs whenever the visible part changes (that's how the scrollbar is told).
            self._scrollbar.set(top, bottom)
            if not getattr(self, "_goo_fit_pending", False):  # set() can re-enter; decide once, settled
                self._goo_fit_pending = True
                self.after_idle(settle)

        def settle():
            self._goo_fit_pending = False
            top, bottom = self._parent_canvas.yview()
            fits = top <= 0.0 and bottom >= 1.0
            bar = self._scrollbar
            if fits == getattr(bar, "_goo_hidden", False):
                return
            # Tk can leave a removed scrollbar drawn where it was, so it's also parked off-screen.
            if fits:
                bar.grid_remove()
                bar.place(x=-10000, y=-10000)
            else:
                bar.place_forget()
                bar.grid()
            bar._goo_hidden = fits
        self._parent_canvas.configure(yscrollcommand=follow)
        relayout = self._create_grid

        def create_grid():  # CTk re-adds the scrollbar when it redoes its layout
            relayout()
            follow(*self._parent_canvas.yview())
        self._create_grid = create_grid
    ctk.CTkScrollableFrame.__init__ = init


class GooPal(tkinter.Canvas):
    """Goop's little slime buddy on the Play page. It breathes, blinks, watches the
    pointer, hops while you play, wobbles while shaders cook, droops after a rough
    session, and squishes when you poke it. It is a little
    bigger the more you've played. Animated by the banner's timer; no timer of its own."""
    CELL = 3

    def __init__(self, master, bg, on_poke=None, width=168, height=120):
        self._cols, self._rows = width // self.CELL, height // self.CELL
        super().__init__(master, width=self._cols * self.CELL, height=self._rows * self.CELL, bg=bg,
                         highlightthickness=0, borderwidth=0, cursor="hand2")
        self._cel = GooCel(ACCENT, BLACK)
        self._backdrop = Image.new("RGB", (self._cols, self._rows), _rgb_tuple(bg))
        self._on_poke = on_poke
        self._rng = random.Random()
        self.mood = "idle"          # idle, happy (playing), busy (compiling), sad (rough last session), sleepy (setup)
        self.size = 1.0             # grows a little with play time
        self._t = 0
        self._hop = self._hop_v = 0.0       # height above the floor (cells)
        self._squash = self._squash_v = 0.0
        self._blink = 0
        self._wince = 0
        self._look = [0.0, 0.0]
        self._look_target = [0.0, 0.0]
        self._drops = []
        self._image_item = self.create_image(0, 0, anchor="nw")
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._poke)
        self.step()
        self.render()

    def _on_motion(self, event):
        cx, cy = self._cols * self.CELL / 2, self._rows * self.CELL * 0.55
        self._look_target = [max(-1.0, min(1.0, (event.x - cx) / 60)), max(-1.0, min(1.0, (event.y - cy) / 50))]
        # The pointer is getting close: he narrows his eyes and watches it.
        self._wary = math.hypot(event.x - cx, event.y - cy) < 48

    def _on_leave(self, _event=None):
        self._look_target = [0.0, 0.0]
        self._wary = False

    BOOM_AT = 10          # pokes (without a long enough break) until he blows up
    GONE_TICKS = 1200     # safety net only: normally the app calls revive() once his face has slid off
    REFORM_TICKS = 20

    @property
    def gone(self):
        return getattr(self, "_boom", 0) > 0

    def _poke(self, _event=None):
        now = time.monotonic()
        if self.gone or getattr(self, "_reform", 0) > 0:
            return  # nothing left to poke
        if now - getattr(self, "last_poke", 0) > 15:
            self.rage = 0  # left alone for a while: he forgives (mostly)
        self.last_poke = now
        self.rage = getattr(self, "rage", 0) + 1
        if self.rage >= self.BOOM_AT:
            self._explode()
            if self._on_poke:
                self._on_poke()
            return
        if getattr(self, "_sulk", 0) > 0:  # hiding in his puddle: he ignores you
            self._sulk = max(self._sulk, 40)
            if self._on_poke:
                self._on_poke()
            return
        self._squash_v = min(self._squash_v + 0.55, 0.6)  # rapid clicks don't stack into a crushed blob
        self._angry = 22  # he hates being touched: glares and shakes for a couple of seconds
        self._excited = 0
        self._blink = 0
        # Pokes in a row make him angrier (and at ten he blows up, see BOOM_AT).
        self.poke_streak = getattr(self, "poke_streak", 0) + 1
        self._streak_cool = 40
        if self._on_poke:
            self._on_poke()

    def _explode(self):
        """Ten pokes: he bursts. Bits of goo fly off and only a puddle is left for a while."""
        self.rage = self.poke_streak = 0
        self._boom, self._sulk, self._angry, self._smug, self._wince = self.GONE_TICKS, 0, 0, 0, 0
        self._squash = self._squash_v = self._hop = self._hop_v = 0.0
        cx, cy = self._cols / 2, self._rows - 12
        rng = self._rng
        self._drops = [{"x": cx + rng.uniform(-6, 6), "y": cy + rng.uniform(-6, 4),
                        "vx": rng.uniform(-1.6, 1.6), "vy": rng.uniform(-2.6, -0.6), "r": rng.choice((0, 1, 1))}
                       for _ in range(22)]

    def revive(self):
        """Pull himself back together out of the puddle."""
        if self.gone:
            self._boom, self._reform = 0, self.REFORM_TICKS

    def smug(self):
        """A smug look, for when something went wrong right after you poked him."""
        self._smug = 50
        self._angry = self._excited = 0

    def cheer(self):
        """A happy hop, for good news."""
        if self._hop <= 0:
            self._hop_v = 1.4
        self._squash_v -= 0.3
        self._excited = 9

    def flinch(self):
        """A wince, for bad news."""
        self._squash_v += 0.6
        self._wince = 22  # about two seconds of T_T

    def step(self, dt=ANIM_DT):
        tick = int(self._t + dt) != int(self._t)  # a whole 10 fps tick boundary was crossed
        self._t += dt
        t, rng = self._t, self._rng
        if self.gone:
            self._boom = max(0, self._boom - dt)
            if self._boom == 0:
                self._reform = self.REFORM_TICKS
        elif getattr(self, "_reform", 0) > 0:
            self._reform = max(0, self._reform - dt)
            if self._reform == 0:
                self.returned = True  # the app picks this up and lets him say something
                self._angry = 25
        # Eyes ease toward where they're looking; blink now and then.
        for i in (0, 1):
            self._look[i] += (self._look_target[i] - self._look[i]) * (1 - _damp(0.7, dt))
        self._wince = max(0, self._wince - dt)
        self._excited = max(0, getattr(self, "_excited", 0) - dt)
        self._angry = max(0, getattr(self, "_angry", 0) - dt)
        self._smug = max(0, getattr(self, "_smug", 0) - dt)
        self._sulk = max(0, getattr(self, "_sulk", 0) - dt)
        self._streak_cool = max(0, getattr(self, "_streak_cool", 0) - dt)
        if self._streak_cool == 0:
            self.poke_streak = 0  # leave him alone for a few seconds and he calms down
        if self._blink > 0:
            self._blink = max(0, self._blink - dt)
        elif rng.random() < (0.012 if self.mood != "sleepy" else 0.03) * dt:
            self._blink = 3
        # Happy hops while the game runs.
        if self.mood == "happy" and self._hop <= 0 and tick and int(t) % 18 == 0:
            self._hop_v = 1.1
            self._squash_v -= 0.25
        airborne = self._hop > 0
        self._hop_v -= 0.16 * dt
        self._hop = max(0.0, self._hop + self._hop_v * dt)
        if self._hop == 0.0 and self._hop_v < 0:
            if airborne and self._hop_v < -0.5:
                self._squash_v += min(0.4, -self._hop_v * 0.25)  # lands with a splat
            self._hop_v = 0.0  # resting on the floor: no gravity build-up, no phantom splats
        self._squash_v = (self._squash_v - self._squash * 0.22 * dt) * _damp(0.6, dt)  # settles after a couple of wobbles
        self._squash = max(-0.35, min(0.6, self._squash + self._squash_v * dt))
        floor = self._rows - 3.0
        for d in self._drops:
            d["vy"] += 0.18 * dt
            d["x"] += d["vx"] * dt
            d["y"] += d["vy"] * dt
            if d["y"] >= floor:
                d["done"] = True
        self._drops = [d for d in self._drops if not d.get("done")]

    def render(self):
        """Draw a frame, but only when something visible changed. Shapes are snapped to
        half cells and cached, so a resting buddy costs next to nothing."""
        cols, rows, t = self._cols, self._rows, self._t
        q = lambda v: round(v * 2) / 2
        floor = rows - 3.0
        if self.gone:  # blown up: a flat puddle and flying bits of goo
            key = ("gone", tuple((round(d["x"]), round(d["y"])) for d in self._drops))
            if key == getattr(self, "_shown_key", None):
                return
            self._shown_key = key
            frame = self._paint_body(0.5, 0.5, q(cols / 2), q(floor - 1.0), q(floor - 2.0), q(9.0), floor)
            draw, goo = ImageDraw.Draw(frame), _rgb_tuple(getattr(self, "_tint", ACCENT))
            for d in self._drops:
                x, y, r = round(d["x"]), round(d["y"]), d["r"]
                draw.rectangle((x - r, y - r, x + r, y + r), fill=goo)
            _blit(self, self._image_item, frame, self.CELL)
            return
        # Slow breathing: he rises a pixel and settles back, about every 5 seconds.
        breath = 0.5 if math.sin(t * 0.1) > 0.2 else 0.0
        sad = self.mood == "sad"
        w = q(14.0 * self.size * (1 + self._squash * 0.3))
        h = q(13.0 * self.size * (1 - self._squash * 0.28) * (0.82 if sad else 1.0)) + breath
        sulk = getattr(self, "_sulk", 0)
        if sulk:  # sinks fast, then rises slowly again at the end
            h = q(h * max(0.42, min(1.0, abs(sulk - 35) / 35 * 1.6 - 0.6)))
        reform = getattr(self, "_reform", 0)
        if reform:  # pulling himself back together out of the puddle
            grow = 1 - reform / self.REFORM_TICKS
            h, w = q(max(0.5, h * grow)), q(w * (0.6 + 0.4 * grow))
        sway = math.sin(t * 0.35) * 2.2 if self.mood == "busy" else 0.0
        cx, bottom = q(cols / 2 + sway), q(floor - 1.0 - self._hop)
        top = bottom - 2 * h
        # His puddle stays put: same size while he sits, breathes, wobbles or jumps (it's goo,
        # not a shadow). It only spreads when he lands on it or gets squished into it.
        splat = max(0.0, self._squash) if self._hop <= 0 else 0.0
        reach = q((14.0 * self.size * (1 + splat * 0.3)) * 1.5 + 1)
        face = (self.mood, self._blink > 0, self._wince > 0, getattr(self, "_excited", 0) > 0, getattr(self, "_angry", 0) > 0, sulk > 0, getattr(self, "_smug", 0) > 0,
                getattr(self, "_wary", False), round(self._look[0] * 1.2),
                (self._t // 4) % 12 if self.mood == "sleepy" else 0)
        # Jelly wobble: his top sways a little side to side, more right after a poke.
        lean = q(math.sin(t * 0.15) * (0.6 + 1.6 * min(1.0, abs(self._squash) * 3)))
        if getattr(self, "_angry", 0) > 12:
            lean = 1.0 if int(t) % 2 else -1.0  # shaking with rage
        key = (w, h, cx, bottom, reach, lean, face)
        if key == getattr(self, "_shown_key", None):
            return  # nothing changed on screen: skip the redraw entirely
        self._shown_key = key
        cache = self.__dict__.setdefault("_frames", {})
        base = cache.get(key[:6])
        if base is None:
            if len(cache) > 96:
                cache.clear()
            base = cache[key[:6]] = self._paint_body(w, h, cx, bottom, top, reach, floor, lean)
        frame = base.copy()
        self._draw_face(ImageDraw.Draw(frame), cx + lean * 0.5, top, h, w)
        _blit(self, self._image_item, frame, self.CELL)

    def _paint_body(self, w, h, cx, bottom, top, reach, floor, lean=0.0):
        """The buddy without his face: a wobbly jelly cube with soft corners and a little
        square shine, sitting in a darker puddle."""
        ss, cols, rows = GooCel.SS, self._cols, self._rows
        pool_cel = getattr(self, "_pool_cel", None)
        if pool_cel is None:
            pool_cel = self._pool_cel = GooCel(_blend(ACCENT, BLACK, 0.35), BLACK)
        # The puddle: its own shape and shade, so it reads as a puddle, not part of him.
        pool, pool_draw = pool_cel.canvas((cols, rows))
        pool_draw.ellipse(((cols / 2 - reach) * ss, (floor - 2.4) * ss, (cols / 2 + reach) * ss, (floor + 1.6) * ss),
                          fill=255)
        ground = pool_cel.shade(pool, self._backdrop, blur=0.5)
        # His body: a cube whose top leans with the wobble; the blur in shade() rounds the corners.
        soft, draw = self._cel.canvas((cols, rows))
        wt, wb, top = w * 0.88, w * 0.96, top + h * 0.35
        draw.polygon([((cx - wt + lean) * ss, top * ss), ((cx + wt + lean) * ss, top * ss),
                      ((cx + wb) * ss, (bottom + 0.5) * ss), ((cx - wb) * ss, (bottom + 0.5) * ss)], fill=255)
        frame = self._cel.shade(soft, ground, blur=1.5)
        if w >= 6 and bottom - top >= 6:  # no shine on a puddle (blown up) or a half-formed blob
            shine = _mix_rgb(getattr(self, "_tint", ACCENT), "#ffffff", 0.7)
            sx, sy = round(cx - wt + lean + 3), round(top + 2)
            ImageDraw.Draw(frame).rectangle((sx, sy, sx + 1, sy + 2), fill=shine)
            ImageDraw.Draw(frame).point((sx + 2, sy), fill=shine)
        return frame

    def _draw_face(self, draw, cx, top, h, w):
        """Emoticon face: ^v^ idle, >v< excited or poked, T_T sad, o w o busy, -v- sleepy.
        Everything is laid out around one centre column so the face never looks lopsided."""
        ink = _rgb_tuple(BLACK)
        blush = _mix_rgb(getattr(self, "_tint", ACCENT), "#ff7aa8", 0.55)
        c = round(cx) + round(self._look[0] * 1.2)   # leans a little toward the pointer
        eye_y = round(top + h * 1.0)
        shapes = {
            "^": [(-2, 1), (-1, 0), (0, -1), (1, 0), (2, 1)],
            ">": [(-1, -2), (0, -1), (1, 0), (0, 1), (-1, 2)],
            "<": [(1, -2), (0, -1), (-1, 0), (0, 1), (1, 2)],
            "-": [(-2, 0), (-1, 0), (0, 0), (1, 0), (2, 0)],
            "T": [(-2, -1), (-1, -1), (0, -1), (1, -1), (2, -1), (0, 0), (0, 1), (0, 2)],
            "o": [(-1, -1), (0, -1), (-1, 0), (0, 0)],
        }
        moody = getattr(self, "_angry", 0) or getattr(self, "_sulk", 0) or getattr(self, "_smug", 0)
        if self.mood == "sleepy" and not moody:  # little z's float up from the top right
            zee = ((0, 0), (1, 0), (2, 0), (3, 0), (2, 1), (1, 2), (0, 3), (1, 3), (2, 3), (3, 3))
            z_ink = _mix_rgb(getattr(self, "_tint", ACCENT), "#ffffff", 0.5)
            for k in range(2):
                phase = (self._t // 4 + k * 6) % 12
                zx, zy = round(cx + w * 0.9 + phase * 0.5), round(top + 6 - phase)
                if zy > 1 and zx + 3 < self._cols:
                    draw.point([(zx + dx, zy + dy) for dx, dy in zee], fill=z_ink)
        sad = self.mood == "sad" or self._wince > 0
        excited = (getattr(self, "_excited", 0) > 0 or self.mood == "happy") and not sad
        white, tear = (255, 255, 255), (150, 220, 255)
        gap = 6
        if getattr(self, "_sulk", 0) > 0:  # sulking: just two flat, unimpressed eyes
            for ex in (c - gap, c + gap):
                draw.rectangle((ex - 1, eye_y, ex + 1, eye_y), fill=ink)
            return
        if getattr(self, "_smug", 0) > 0:  # told you so: half-shut eyes and a lopsided smirk
            for ex in (c - gap, c + gap):
                draw.rectangle((ex - 2, eye_y, ex + 2, eye_y), fill=ink)
                draw.rectangle((ex - 1, eye_y + 1, ex + 1, eye_y + 1), fill=ink)
            my = eye_y + 4
            draw.point([(c - 2, my + 1), (c - 1, my + 1), (c, my + 1), (c + 1, my), (c + 2, my - 1)], fill=ink)
            return
        if getattr(self, "_angry", 0) > 0:  # poked: a furious glare
            red = (235, 70, 80)
            for side, ex in ((-1, c - gap), (1, c + gap)):
                # brows slanting down toward the middle, over half-shut glaring eyes
                draw.point([(ex + 2 * side, eye_y - 3), (ex + side, eye_y - 2), (ex, eye_y - 2), (ex - side, eye_y - 1)], fill=ink)
                draw.rectangle((ex - 1, eye_y, ex + 1, eye_y + 1), fill=ink)
                draw.point((ex - side, eye_y), fill=white)
            my = eye_y + 5
            draw.point([(c - 2, my + 1), (c - 1, my), (c, my), (c + 1, my), (c + 2, my + 1)], fill=ink)  # scowl
            vx, vy = round(cx + w * 0.55), round(top + h * 0.5)  # throbbing anger mark
            if (self._t // 3) % 2:
                draw.point([(vx, vy), (vx + 2, vy), (vx + 1, vy + 1), (vx, vy + 2), (vx + 2, vy + 2)], fill=red)
            return
        if self.mood == "busy":
            eye_y -= 1  # busy: looking up at what he's cooking
        elif self._look[1] > 0.3:
            eye_y += 1
        for side, ex in ((-1, c - gap), (1, c + gap)):
            if excited:
                shape = ">" if side < 0 else "<"
                draw.point([(ex + dx, eye_y + dy) for dx, dy in shapes[shape]], fill=ink)
            elif self._blink or self.mood == "sleepy":
                draw.point([(ex + dx, eye_y + 1) for dx in (-1, 0, 1)], fill=ink)
            elif sad:
                draw.point([(ex + dx, eye_y + dy) for dx, dy in shapes["T"]], fill=ink)
                draw.point((ex + side, eye_y + 3 + (self._t // 3) % 3), fill=tear)  # tear rolling down
            elif getattr(self, "_wary", False) and self.mood == "idle":  # pointer nearby: suspicious squint
                draw.rectangle((ex - 2, eye_y, ex + 2, eye_y), fill=ink)
                draw.rectangle((ex - 1, eye_y + 1, ex + 1, eye_y + 2), fill=ink)
                draw.point((ex + round(self._look[0]), eye_y + 1), fill=white)
            else:  # big shiny eyes: a 3x4 oval with a glint
                draw.rectangle((ex - 1, eye_y - 1, ex + 1, eye_y + 2), fill=ink)
                draw.point((ex - 1, eye_y - 1), fill=white)
        if not sad:  # rosy cheeks
            for bx in (c - gap - 3, c + gap + 2):
                draw.rectangle((bx, eye_y + 3, bx + 1, eye_y + 3), fill=blush)
        my = eye_y + 4
        if excited:  # open mouth with a little tongue
            draw.rectangle((c - 1, my, c + 1, my + 1), fill=ink)
            draw.point((c, my + 1), fill=blush)
        elif sad:
            draw.point([(c - 1, my + 1), (c, my), (c + 1, my + 1)], fill=ink)      # frown
        elif self.mood == "busy":
            draw.rectangle((c - 1, my, c + 1, my), fill=ink)                        # focused
        elif self._blink or self.mood == "sleepy":
            draw.point((c, my), fill=ink)
        elif getattr(self, "_wary", False) and self.mood == "idle":
            draw.rectangle((c - 1, my + 1, c + 1, my + 1), fill=ink)                # unimpressed
        else:
            draw.point([(c - 2, my), (c - 1, my + 1), (c, my + 1), (c + 1, my + 1), (c + 2, my)], fill=ink)  # smile

class GoopLauncher(ctk.CTk):
    def __init__(self):
        _install_goo_skin()
        _install_auto_scrollbars()
        super().__init__()
        _resolve_fonts(self)
        _install_pixel_text()

        self.title(f"Goop Launcher V{GOOP_VERSION} - GTA VI Linux Hub")
        self.geometry("1240x860")
        self.minsize(980, 660)
        self.configure(fg_color=BLACK)

        # One managed subprocess operation at a time (clone/update/build/prefix/launch).
        # Every operation runs in its own process group so Stop can reach child processes.
        self.operation_lock = threading.RLock()
        self.active_operation = None
        self.closing = False
        self.process = None  # Kept as a compatibility reference for the active launch process.
        self.process_lock = threading.Lock()
        self.launching = False
        self.views = {}
        self.nav_buttons = {}
        # First ever start (no config yet): open on Setup until the player finishes it.
        # Existing installs count as already set up.
        self.setup_complete = os.path.exists(CONFIG_FILE)
        self.detected_exe = ""

        # Worker threads put log lines on this queue; the Tk main loop drains it
        # in batches, so threads never touch widgets and floods stay responsive.
        self._log_queue = deque()
        self._log_lines = 0
        self._log_file = None
        self._log_file_bytes = 0
        self._log_file_lock = threading.Lock()
        self._log_drain_after = None
        self._init_log_file()
        self.last_command_tail = []
        self.last_diagnostic_report = None
        self._compat_running = False
        self._portwatch_fetching = False
        self._benchmark_summary_cache = {}

        # Performance telemetry comes from Linux /proc, AMD DRM sysfs, or NVIDIA
        # nvidia-smi. FPS and frame pacing are populated only when the selected port reports them.
        self.perf_lock = threading.RLock()
        self.perf_session = None
        self.perf_fps_samples = deque(maxlen=600)
        self.perf_frame_samples = deque(maxlen=300)
        self.perf_frame_stats = {}
        # About two hours of once-per-second hardware samples.
        self.perf_history = deque(maxlen=7200)
        self.benchmark_session_paths = {}
        self.benchmark_history_items = []
        self.perf_runner_gpu_pct = None
        self.perf_runner_vram_used_mb = None
        self._nvidia_gpu_lock = threading.Lock()
        self._nvidia_gpu_cache = None
        self._nvidia_gpu_cache_time = 0.0
        self._nvidia_gpu_refreshing = False
        self._cpu_previous = self._read_cpu_counters()
        self._group_cpu_previous = None
        self._perf_refresh_after = None
        self.performance_labels = {}
        self._last_perf_metrics = None
        self._current_view = None

        os.makedirs(RUNNERS_DIR, exist_ok=True)
        os.makedirs(PORTS_DIR, exist_ok=True)
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        self.grid_columnconfigure(0, weight=1)
        # Rows: top bar, hairline, page content, (collapsible log), hairline, status bar.
        self.grid_rowconfigure(2, weight=1)

        # --- TOP NAVIGATION BAR ---
        self.topbar = ctk.CTkFrame(self, height=64, corner_radius=0, fg_color=BLACK)
        self.topbar.grid(row=0, column=0, sticky="ew")
        self.topbar.grid_columnconfigure(2, weight=1)

        brand = ctk.CTkFrame(self.topbar, fg_color="transparent")
        brand.grid(row=0, column=0, padx=(22, 26), pady=12, sticky="w")
        if not self._apply_logo(brand):
            ctk.CTkLabel(
                brand, text="G", width=36, height=36, corner_radius=10, fg_color=ACCENT,
                text_color=BLACK, font=ctk.CTkFont(family=UI_FONT, size=20, weight="bold")
            ).pack(side="left")

        nav = ctk.CTkFrame(self.topbar, fg_color="transparent")
        nav.grid(row=0, column=1, sticky="w")
        # The four everyday pages are the main tabs. Setup and Settings are
        # one-time / occasional, so they sit on the right as quieter buttons.
        nav_items = [
            ("🏠 Dashboard", "Play"),
            ("📊 Performance", "Performance"),
            ("🧩 Mods", "Mods"),
            ("🌐 Port Status", "Ports"),
        ]
        for view_name, label in nav_items:
            btn = ctk.CTkButton(
                nav, text=label, width=10, height=38, corner_radius=10,
                font=ctk.CTkFont(family=UI_FONT, size=14, weight="bold"),
                fg_color="transparent", text_color=TEXT_MUTED, hover_color=CARD_BG,
                command=lambda name=view_name: self.switch_view(name)
            )
            btn.pack(side="left", padx=2)
            self.nav_buttons[view_name] = btn
        # A little slime marker under the open tab that glides (and stretches) between tabs.
        self._nav_frame = nav
        self.nav_marker = None  # created once the tabs are laid out (needs their width)
        self._flow_bars = []  # Ports score bars with slime flowing through them
        self._nav_marker_after = None

        utility = ctk.CTkFrame(self.topbar, fg_color="transparent")
        utility.grid(row=0, column=3, padx=(10, 22), pady=12, sticky="e")
        # One button: "Setup" until the first run is finished, "Settings" afterwards (same page).
        for view_name, label in (("🧰 Setup", "Settings"),):
            btn = ctk.CTkButton(
                utility, text=label, width=10, height=36, corner_radius=10,
                font=ctk.CTkFont(family=UI_FONT, size=13, weight="bold"),
                fg_color="transparent", text_color=TEXT_MUTED, hover_color=CARD_BG,
                border_width=1, border_color=CARD_BORDER,
                command=lambda name=view_name: self.switch_view(name)
            )
            btn.pack(side="left", padx=(8, 0))
            self.nav_buttons[view_name] = btn

        # A slime ceiling under the top bar (pages other than Play); a hairline if Pillow is missing.
        self.slime_ceiling, self._ceiling_after = None, None
        if Image is not None:
            self.slime_ceiling = SlimeCeiling(self, BLACK)
            self.slime_ceiling.grid(row=1, column=0, sticky="ew", pady=(6, 0))  # a gap so the tab marker never touches it
        else:
            ctk.CTkFrame(self, height=1, corner_radius=0, fg_color=DIVIDER).grid(row=1, column=0, sticky="ew")

        # --- CONTENT AREA ---
        self.content_area = ctk.CTkFrame(self, fg_color="transparent")
        self.content_area.grid(row=2, column=0, sticky="nsew", padx=(28, 22), pady=(18, 8))
        self.content_area.grid_rowconfigure(0, weight=1)
        self.content_area.grid_columnconfigure(0, weight=1)

        self.build_dashboard_view()
        self.build_setup_view()  # also builds the Saves and Troubleshoot sections
        self.build_performance_view()
        self.build_mods_view()
        self.build_port_view()
        self.build_settings_view()
        self.on_preset_change(self.preset_var.get())
        self._build_play_quick_settings()

        # --- COLLAPSIBLE ACTIVITY LOG (opens above the status bar) ---
        self.log_body = ctk.CTkFrame(self, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        self.log_body.grid(row=3, column=0, sticky="ew", padx=28, pady=(0, 10))
        self.log_body.grid_columnconfigure(0, weight=1)
        self.log_box = ctk.CTkTextbox(
            self.log_body, height=170, fg_color=INPUT_BG, text_color=TEXT,
            font=(MONO_FONT, 12), border_width=0, corner_radius=10
        )
        self.log_box.grid(row=0, column=0, sticky="ew", padx=(10, 8), pady=10)
        log_btns = ctk.CTkFrame(self.log_body, fg_color="transparent")
        log_btns.grid(row=0, column=1, sticky="ns", padx=(0, 10), pady=10)
        for text, command in (
            ("Diagnose", self.diagnose_console_log),
            ("Copy", self.copy_log_to_clipboard),
            ("Log file", self.open_log_file),
            ("Clear", self.clear_log),
        ):
            primary = text == "Diagnose"
            ctk.CTkButton(
                log_btns, text=text, width=92, height=32,
                font=ctk.CTkFont(family=UI_FONT, size=12, weight="bold"),
                fg_color=ACCENT if primary else SURFACE_2,
                hover_color=ACCENT_HOVER if primary else (DANGER_SOFT if text == "Clear" else HOVER_BG),
                text_color=BLACK if primary else TEXT, command=command
            ).pack(pady=(0, 6))
        self.log_expanded = False
        self.log_body.grid_remove()

        # --- STATUS BAR ---
        ctk.CTkFrame(self, height=1, corner_radius=0, fg_color=DIVIDER).grid(row=4, column=0, sticky="ew")
        self.log_frame = ctk.CTkFrame(self, height=44, corner_radius=0, fg_color=BLACK)
        self.log_frame.grid(row=5, column=0, sticky="ew")
        self.log_frame.grid_columnconfigure(1, weight=1)
        self.log_toggle_btn = ctk.CTkButton(
            self.log_frame, text="▴  Activity log", width=10, height=30, corner_radius=8,
            font=ctk.CTkFont(family=UI_FONT, size=12, weight="bold"),
            fg_color="transparent", text_color=TEXT_MUTED, hover_color=CARD_BG,
            command=self.toggle_log_console
        )
        self.log_toggle_btn.grid(row=0, column=0, padx=(16, 8), pady=7, sticky="w")
        self.log_summary_label = ctk.CTkLabel(
            self.log_frame, text="Ready.",
            text_color=TEXT_FAINT, font=(UI_FONT, 11), anchor="w"
        )
        self.log_summary_label.grid(row=0, column=1, sticky="ew", padx=(0, 12))
        self.status_activity_label = ctk.CTkLabel(
            self.log_frame, text="● Idle", text_color=TEXT_FAINT,
            font=ctk.CTkFont(family=UI_FONT, size=12, weight="bold")
        )
        self.status_activity_label.grid(row=0, column=2, padx=12, sticky="e")
        self.status_version_label = ctk.CTkLabel(
            self.log_frame, text=f"Goop {GOOP_VERSION}  ·  {self._os_pretty_name()}",
            text_color=ACCENT, font=(UI_FONT, 11)
        )
        self.status_version_label.grid(row=0, column=3, padx=(4, 18), sticky="e")

        self.switch_view("🏠 Dashboard")
        self._drain_log_queue()
        self.log(f"Welcome to Goop Launcher {GOOP_VERSION}.")
        self.load_config()
        self.after(1500, self._pal_greet)
        self._setup_goop_folders()
        self._auto_detect_setup()
        self.refresh_shader_status()
        self._refresh_dashboard_hero()
        self._apply_setup_mode()
        if not self.setup_complete:
            self.switch_view("🧰 Setup", section="game")
        self._install_mouse_wheel()
        self._install_shortcuts()
        self._track_window_activity()
        # Text boxes re-check whether they need scrollbars 5 times a second by default.
        for box in (self.log_box, self.compatibility_log_input, self.env_box):
            box._scrollbar_update_time = 1000
        self._schedule_performance_refresh()
        self.after(1000, self._start_gamepad_watch)
        self._install_goop_dialogs()
        if LAUNCH_OPTIONS["play"]:
            self.after(1500, self._cli_play)
        else:
            self.after(5000, self._start_update_check)
            self.after(9000, self._start_port_update_check)

    # ---------- Branding ----------
    def _apply_logo(self, parent):
        """Set the window icon and put the logo in the top bar. Uses Tk's own PNG
        support so it works even when Pillow's ImageTk isn't installed.
        Returns False when the logo files are missing."""
        try:
            # Tk only shows images that are still referenced, so keep them on self.
            self._window_icons = [tkinter.PhotoImage(file=path) for path in _themed_logo_files()]
            self.iconphoto(True, *self._window_icons)
            try:
                scaling = ctk.ScalingTracker.get_window_scaling(self)
            except Exception:
                scaling = 1.0
            self._topbar_logo = self._window_icons[1] if scaling >= 1.5 else self._window_icons[2]
        except (tkinter.TclError, OSError):
            return False
        tkinter.Label(parent, image=self._topbar_logo, bg=BLACK, bd=0, highlightthickness=0).pack(side="left")
        return True

    # ---------- Goop's own Saves and Mods folders ----------
    GOOP_FOLDER_README = {
        GOOP_SAVES_DIR: (
            "Goop Launcher - Saves\n"
            "=====================\n\n"
            "Game Saves  -> a shortcut to GTA VI's real save folder inside your Wine prefix.\n"
            "               Goop finds it for you and re-checks every time the game closes.\n"
            "               It appears after the game has saved at least once.\n"
            "Backups     -> zip backups of your saves (made automatically each time you press Play,\n"
            "               and whenever you click 'Back up now'). Restore them from Settings → Saves in Goop.\n"
        ),
        GOOP_MODS_DIR: (
            "Goop Launcher - Mods\n"
            "====================\n\n"
            "Drop mod files or folders here, or use 'Add mod files' on Goop's Mods page.\n"
            "Mods you switch off are moved to 'Mods (disabled)' next to this folder.\n"
            "If your port loads mods from somewhere else, pick that folder on the Mods page instead.\n"
        ),
    }

    def _setup_goop_folders(self):
        """Create Goop's folder/Saves and Goop's folder/Mods, point the Mods page at
        Goop's folder when nothing usable is set, and find the game's save folder."""
        for folder, readme in self.GOOP_FOLDER_README.items():
            try:
                os.makedirs(folder, exist_ok=True)
                readme_path = os.path.join(folder, "README.txt")
                if not os.path.exists(readme_path):
                    with open(readme_path, "w", encoding="utf-8") as f:
                        f.write(readme)
            except OSError as exc:
                self.log(f"⚠️ Could not create {folder}: {exc}")
        try:
            os.makedirs(self.SAVE_BACKUP_DIR, mode=0o700, exist_ok=True)
        except OSError:
            pass
        self._migrate_legacy_backups()

        if self._mods_dirs()[0] is None:
            self.mods_path_entry.delete(0, "end")
            self.mods_path_entry.insert(0, GOOP_MODS_DIR)
            self.save_config()
            self.log(f"🧩 Mods folder set to Goop's own folder: {GOOP_MODS_DIR}")

        self._auto_find_save_folder()

    def _migrate_legacy_backups(self):
        """Move backups from the old Goop's folder/backups/saves into Saves/Backups."""
        if not os.path.isdir(LEGACY_SAVE_BACKUP_DIR) or os.path.islink(LEGACY_SAVE_BACKUP_DIR):
            return
        try:
            os.makedirs(self.SAVE_BACKUP_DIR, mode=0o700, exist_ok=True)
            moved = 0
            for name in os.listdir(LEGACY_SAVE_BACKUP_DIR):
                source = os.path.join(LEGACY_SAVE_BACKUP_DIR, name)
                target = os.path.join(self.SAVE_BACKUP_DIR, name)
                if os.path.isfile(source) and not os.path.exists(target):
                    shutil.move(source, target)
                    moved += 1
            for empty in (LEGACY_SAVE_BACKUP_DIR, os.path.dirname(LEGACY_SAVE_BACKUP_DIR)):
                try:
                    os.rmdir(empty)  # Only removes the folder when it is empty.
                except OSError:
                    break
            if moved:
                self.log(f"💾 Moved {moved} save backup(s) to {self.SAVE_BACKUP_DIR}")
        except OSError as exc:
            self.log(f"⚠️ Could not move old save backups: {exc}")

    def _auto_find_save_folder(self):
        """In the background: if no valid save folder is set, look for one; then keep the
        Saves/Game Saves shortcut pointing at it. Safe to call from any thread."""
        if threading.current_thread() is not threading.main_thread():
            self._ui_call(self._auto_find_save_folder)
            return
        prefix = self.wineprefix_entry.get().strip()

        def worker():
            try:
                candidates = self._find_save_folder_candidates(prefix)
            except Exception as exc:
                self.log(f"⚠️ Automatic save folder search failed: {exc}")
                candidates = []

            def apply():
                current = self._save_dir()
                if (current is None or not os.path.isdir(current)) and candidates:
                    self.save_path_entry.delete(0, "end")
                    self.save_path_entry.insert(0, candidates[0])
                    self.save_config()
                    self.log(f"💾 Found GTA VI save folder automatically: {candidates[0]}")
                    current = candidates[0]
                    self.refresh_saves()
                self._update_saves_link(current)
            self._ui_call(apply)
        threading.Thread(target=worker, daemon=True).start()

    def _update_saves_link(self, target):
        """Point Goop's folder/Saves/Game Saves at the real save folder. Never replaces
        anything that isn't a symlink Goop made."""
        if not target or not os.path.isdir(target):
            return
        target = os.path.abspath(target)
        if target == os.path.abspath(GOOP_SAVES_LINK):
            return
        try:
            if os.path.islink(GOOP_SAVES_LINK):
                if os.readlink(GOOP_SAVES_LINK) == target:
                    return
                os.unlink(GOOP_SAVES_LINK)
            elif os.path.exists(GOOP_SAVES_LINK):
                return  # The user put a real file/folder there; leave it alone.
            os.symlink(target, GOOP_SAVES_LINK, target_is_directory=True)
            self.log(f"🔗 {GOOP_SAVES_LINK} now opens your game saves.")
        except OSError as exc:
            self.log(f"⚠️ Could not create the Game Saves shortcut: {exc}")

    def _use_goop_mods_folder(self):
        self.mods_path_entry.delete(0, "end")
        self.mods_path_entry.insert(0, GOOP_MODS_DIR)
        os.makedirs(GOOP_MODS_DIR, exist_ok=True)
        self.save_config()
        self.refresh_mods()

    def _open_goop_saves_folder(self):
        os.makedirs(GOOP_SAVES_DIR, exist_ok=True)
        self._update_saves_link(self._save_dir())
        self._open_with_desktop(GOOP_SAVES_DIR)

    # ---------- Mouse-wheel scrolling ----------
    WHEEL_STEP_PX = 70

    def _install_mouse_wheel(self):
        """One wheel handler for every page, whatever the customtkinter version.

        customtkinter 5.2.x only listens for <MouseWheel>, which Tk 8.6 on Linux
        never sends (the wheel arrives as Button-4/5), so pages did not scroll.
        Binding here replaces customtkinter's own per-frame handlers, so each
        notch scrolls exactly once.
        """
        self._wheel_targets = {}
        pending = [self]
        while pending:
            widget = pending.pop()
            if isinstance(widget, ctk.CTkScrollableFrame):
                canvas = getattr(widget, "_parent_canvas", None)
                if canvas is not None:
                    try:
                        # customtkinter 6 snaps Linux scrolling to 30px steps; use
                        # 1px so wheel and scrollbar movement are smooth and exact.
                        canvas.configure(yscrollincrement=1)
                    except Exception:
                        pass
                    for part in (widget, canvas, getattr(widget, "_parent_frame", None), getattr(widget, "_scrollbar", None)):
                        if part is not None:
                            self._wheel_targets[str(part)] = canvas
            try:
                pending.extend(widget.winfo_children())
            except Exception:
                pass
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(sequence, self._on_mouse_wheel)

    def _on_mouse_wheel(self, event):
        if getattr(event, "num", None) == 4:
            steps = -1.0
        elif getattr(event, "num", None) == 5:
            steps = 1.0
        else:
            delta = getattr(event, "delta", 0) or 0
            if not delta:
                return
            # Windows/Tk 9 report 120 per notch; macOS reports small raw deltas.
            steps = -delta / 120.0 if abs(delta) >= 120 or not sys.platform == "darwin" else -float(delta)
            if 0 < abs(steps) < 1:
                steps = 1.0 if steps > 0 else -1.0  # High-resolution wheels/touchpads.
        widget = event.widget
        if isinstance(widget, str):
            try:
                widget = self.nametowidget(widget)
            except Exception:
                return
        while widget is not None:
            if isinstance(widget, tkinter.Menu):
                return  # Wheel over an open dropdown list.
            if isinstance(widget, tkinter.Text):
                # Text boxes (activity log, results) scroll themselves; hand the
                # wheel to the page only when the box has nothing left to scroll.
                first, last = widget.yview()
                has_overflow = (first, last) != (0.0, 1.0)
                at_edge = (steps < 0 and first <= 0.0) or (steps > 0 and last >= 1.0)
                if has_overflow and not at_edge:
                    return
            canvas = self._wheel_targets.get(str(widget))
            if canvas is not None:
                self._smooth_scroll(canvas, steps * self.WHEEL_STEP_PX)
                return
            widget = getattr(widget, "master", None)

    SCROLL_FRAME_MS = 12   # ~80 fps while a scroll is gliding, idle otherwise

    def _smooth_scroll(self, canvas, pixels):
        """Glide instead of jumping: each wheel notch adds to how far the page still has
        to go, and every frame covers a third of what's left, so it eases to a stop."""
        glide = self.__dict__.setdefault("_glides", {})
        state = glide.setdefault(str(canvas), {"left": 0.0, "job": None})
        if state["left"] * pixels < 0:
            state["left"] = 0.0  # changed direction: drop the rest of the old glide
        state["left"] = max(-1200.0, min(1200.0, state["left"] + pixels))
        if state["job"] is None:
            self._glide_tick(canvas, state)

    def _glide_tick(self, canvas, state):
        state["job"] = None
        left = state["left"]
        if abs(left) < 1.0:
            state["left"] = 0.0
            return
        move = left * 0.33
        if abs(move) < 1.0:
            move = left
        state["left"] = left - move
        self._scroll_canvas_pixels(canvas, move)
        state["job"] = self.after(self.SCROLL_FRAME_MS, self._glide_tick, canvas, state)

    @staticmethod
    def _scroll_canvas_pixels(canvas, pixels):
        """Scroll by a fixed number of pixels, independent of scroll-increment settings."""
        try:
            region = [float(value) for value in str(canvas.cget("scrollregion")).split()]
            if len(region) != 4:
                box = canvas.bbox("all")
                if not box:
                    return
                region = [float(value) for value in box]
            total = region[3] - region[1]
            visible = canvas.winfo_height()
            if total <= visible or total <= 0:
                return
            top = canvas.yview()[0] + pixels / total
            canvas.yview_moveto(min(max(0.0, top), 1.0 - visible / total))
        except Exception:
            return

    def on_closing(self):
        """Close safely: confirm if a task is running, stop its whole process group,
        give the worker time to save the benchmark session, then exit."""
        if getattr(self, "_exit_in_progress", False):
            return
        with self.operation_lock:
            token = self.active_operation
        if token is not None:
            kind = token.get("kind", "task")
            what = "GTA VI is still running" if kind == "launch" else f"A {kind} is still running"
            try:
                if not messagebox.askyesno("Exit Goop Launcher", f"{what}.\n\nStop it and exit?"):
                    return
            except Exception:
                pass
        self._exit_in_progress = True
        try:
            self.save_config()  # Keep settings typed since the last save.
        except Exception:
            pass
        if self._perf_refresh_after is not None:
            try:
                self.after_cancel(self._perf_refresh_after)
            except Exception:
                pass
            self._perf_refresh_after = None
        if token is None:
            self._final_destroy()
            return
        try:
            self.withdraw()  # Hide the window while children are being stopped.
        except Exception:
            pass
        self._request_operation_stop(token, announce=False)
        self._exit_wait_started = time.monotonic()
        self._exit_killed = False
        self._wait_for_exit(token)

    def _wait_for_exit(self, token):
        """Poll (without blocking Tk) until the stopped task has fully finished."""
        elapsed = time.monotonic() - self._exit_wait_started
        done = token["done"].is_set()
        if not done and elapsed >= 4.0 and not self._exit_killed:
            # Wine/Proton children can ignore SIGTERM. The daemon escalator thread
            # would die with the app, so force-kill the group here before exiting.
            self._signal_process_group(token.get("pgid"), signal.SIGKILL)
            self._exit_killed = True
        if done or elapsed >= 12.0:
            self._final_destroy()
            return
        try:
            self.after(100, lambda: self._wait_for_exit(token))
        except Exception:
            self._final_destroy()

    def _final_destroy(self):
        self.closing = True
        with self._log_file_lock:
            if self._log_file:
                try:
                    self._log_file.close()
                except OSError:
                    pass
                self._log_file = None
        try:
            self.destroy()
        except Exception:
            pass
        if getattr(self, "_restart_after_exit", False):
            # Start a fresh Goop so every widget picks up the new theme.
            try:
                subprocess.Popen([sys.executable, os.path.abspath(__file__)], start_new_session=True,
                                 cwd=os.path.dirname(os.path.abspath(__file__)), stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError as exc:
                print(f"Could not restart Goop Launcher: {exc}", file=sys.stderr)

    def _install_shortcuts(self):
        """Ctrl+1–4 switch tabs, Ctrl+, opens Settings, Ctrl+L shows the activity log."""
        tabs = ("🏠 Dashboard", "📊 Performance", "🧩 Mods", "🌐 Port Status")
        for number, view in enumerate(tabs, start=1):
            self.bind_all(f"<Control-Key-{number}>", lambda _e, v=view: self.switch_view(v))
        self.bind_all("<Control-comma>", lambda _e: self.switch_view("🧰 Setup"))
        self.bind_all("<Control-l>", lambda _e: self.toggle_log_console())
        # The slime buddy dozes off when nobody touches Goop for a while (and the Play
        # page animates slower meanwhile); any mouse or key input wakes it.
        self._last_input, self._dozing = time.monotonic(), False
        self.bind_all("<Motion>", self._note_input, add="+")
        self.bind_all("<KeyPress>", self._note_input, add="+")

    def _track_window_activity(self):
        """Goop counts as "in view" only while its window is shown and focused.
        Out of view (playing the game, minimized, another app on top) the
        animations stop completely and the pages stop redrawing."""
        self._window_active = True
        self._activity_check_after = None
        for event in ("<FocusIn>", "<FocusOut>", "<Map>", "<Unmap>"):
            self.bind(event, self._queue_activity_check, add="+")

    def _queue_activity_check(self, _event=None):
        # Focus hops between child widgets fire Out/In pairs; check once things settle.
        if self._activity_check_after is None and not self.closing:
            self._activity_check_after = self.after(80, self._update_window_activity)

    def _update_window_activity(self):
        self._activity_check_after = None
        try:
            shown = self.state() not in ("iconic", "withdrawn") and bool(self.winfo_viewable())
        except Exception:
            shown = True
        try:
            focused = self.focus_displayof() is not None
        except Exception:
            focused = True  # Tk can't name some popup menus; they belong to Goop anyway
        active = shown and focused
        if active == self._window_active:
            return
        self._window_active = active
        if active:
            self._resume_animations()
            self._refresh_visible_page()

    def _in_view(self, page):
        return (not self.closing and self._current_view == page
                and getattr(self, "_window_active", True))

    def _resume_animations(self):
        if getattr(self, "_goo", None) is not None and self._hero_anim_after is None and self._in_view("🏠 Dashboard"):
            self._hero_anim_after = self.after(self.HERO_FRAME_MS, self._hero_tick)
        if getattr(self, "slime_ceiling", None) is not None and self._ceiling_after is None and self._ceiling_shown():
            self._ceiling_after = self.after(self.CEILING_FRAME_MS, self._ceiling_tick)

    CEILING_FRAME_MS = 50   # 20 fps; the physics step by ANIM_DT

    def _ceiling_shown(self):
        return (not self.closing and getattr(self, "_window_active", True)
                and self._current_view not in (None, "🏠 Dashboard"))

    def _ceiling_tick(self):
        self._ceiling_after = None
        if not self._ceiling_shown():
            return  # stopped; _resume_animations starts it again
        try:
            self.slime_ceiling.step()
            self.slime_ceiling.render()
            self._ceiling_frames = getattr(self, "_ceiling_frames", 0) + 1
            # The Ports score bars flow at 10 fps (every other frame): same speed as before, half the repaints.
            if self._current_view == "🌐 Port Status" and self._flow_bars and self._ceiling_frames % 2 == 0:
                self._flow_bars = [bar for bar in self._flow_bars if bar.winfo_exists()]
                for bar in self._flow_bars:
                    bar._goo_phase = (bar._goo_phase + 1) % 16
                    _goo_paint_progressbar(bar)
        except Exception:
            pass
        self._ceiling_after = self.after(self.CEILING_FRAME_MS, self._ceiling_tick)

    def _refresh_visible_page(self):
        """Catch the visible page up after Goop was out of view."""
        try:
            if self._current_view == "📊 Performance":
                self._render_performance_metrics(self._last_perf_metrics or {})
            elif self._current_view == "🏠 Dashboard":
                self._refresh_dashboard_hero()
            self._refresh_status_bar()
        except Exception:
            pass

    def _ui_call(self, callback):
        """Schedule a UI update safely; workers may finish as the window closes."""
        if self.closing:
            return
        try:
            self.after(0, callback)
        except Exception:
            pass

    def _begin_operation(self, kind):
        """Claim the single managed-operation slot; return a cancellation token."""
        with self.operation_lock:
            if self.active_operation is not None:
                return None
            token = {
                "kind": kind,
                "process": None,
                "pgid": None,
                "cancel_requested": False,
                "escalator_started": False,
                # Set once the operation (including any benchmark save) has fully finished.
                "done": threading.Event(),
            }
            self.active_operation = token
            return token

    def _register_operation_process(self, token, proc):
        with self.operation_lock:
            if self.active_operation is not token:
                cancelled = True
            else:
                token["process"] = proc
                token["pgid"] = proc.pid
                cancelled = token["cancel_requested"]
                if token["kind"] == "launch":
                    self.process = proc
                    self.launching = False
        if token.get("kind") == "launch":
            with self.perf_lock:
                if self.perf_session and self.perf_session.get("active"):
                    self.perf_session["pgid"] = proc.pid
        if cancelled:
            self._signal_process_group(proc.pid, signal.SIGTERM)
            self._start_stop_escalator(token)

    @staticmethod
    def _signal_process_group(pgid, sig):
        if not pgid:
            return False
        try:
            os.killpg(pgid, sig)
            return True
        except ProcessLookupError:
            return False
        except (PermissionError, OSError):
            return False

    def _start_stop_escalator(self, token):
        with self.operation_lock:
            if token.get("escalator_started"):
                return
            token["escalator_started"] = True
        def escalate():
            time.sleep(4)
            with self.operation_lock:
                pgid = token.get("pgid")
                cancelled = token.get("cancel_requested")
            # The parent may exit before a detached child. Check the process group
            # itself, not just the operation slot, so those children are also cleaned up.
            if cancelled and pgid and self._signal_process_group(pgid, 0):
                if self._signal_process_group(pgid, signal.SIGKILL):
                    self.log("⚠️ Process group did not exit after 4 seconds; force-stopped remaining children.")
        threading.Thread(target=escalate, daemon=True).start()

    def _request_operation_stop(self, token, announce=True):
        with self.operation_lock:
            if self.active_operation is not token:
                return False
            token["cancel_requested"] = True
            pgid = token.get("pgid")
            kind = token.get("kind", "operation")
        if announce:
            self.log(f"⏹ Cancellation requested: {kind}.")
        if pgid:
            self._signal_process_group(pgid, signal.SIGTERM)
            self._start_stop_escalator(token)
        return True

    def _finish_operation(self, token):
        try:
            with self.operation_lock:
                if self.active_operation is token:
                    self.active_operation = None
                if self.process is token.get("process"):
                    self.process = None
                if token.get("kind") == "launch":
                    self.launching = False
            if token.get("kind") == "launch":
                try:
                    self._finish_performance_session(token)
                except Exception as exc:
                    self.log(f"⚠️ Could not finalize the performance session: {exc}")
                self._ui_call(self.refresh_shader_status)  # New recordings may exist now.
        finally:
            done = token.get("done")
            if done is not None:
                done.set()

    def _run_tracked_command(self, token, command, cwd=None, env=None):
        """Run and stream a command while keeping its complete process group stoppable."""
        command = [str(part) for part in command]
        self.log(f"$ {shlex.join(command)}")
        tail = deque(maxlen=400)
        self.last_command_tail = []
        proc = subprocess.Popen(
            command,
            cwd=cwd,
            env=env,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
            start_new_session=True,
        )
        self._register_operation_process(token, proc)
        if proc.stdout:
            for line in proc.stdout:
                text = line.rstrip()
                tail.append(text)
                self.log(text)
        code = proc.wait()
        # Kept so a failed launch can be matched against known error signatures.
        self.last_command_tail = list(tail)
        return code

    # Pages that now live as sections inside Setup (old page name -> section key).
    SETUP_SECTION_ALIASES = {"💾 Saves": "saves", "🛠 Compatibility": "troubleshoot", "⚙️ Settings": None}

    def switch_view(self, name, section=None):
        if name in self.SETUP_SECTION_ALIASES:
            name, section = "🧰 Setup", section or self.SETUP_SECTION_ALIASES[name]
        if name == "🧰 Setup" and hasattr(self, "setup_sections"):
            self.show_setup_section(section or self._setup_section or "game")
        for btn_name, btn in self.nav_buttons.items():
            # Active tab: raised pill with bright text (Epic-style); others stay flat.
            btn.configure(fg_color=SURFACE_2, text_color=TEXT) if btn_name == name else btn.configure(fg_color="transparent", text_color=TEXT_MUTED)
        for view_name, frame in self.views.items():
            frame.grid(row=0, column=0, sticky="nsew") if view_name == name else frame.grid_forget()
        self._current_view = name
        self._glide_nav_marker()
        if getattr(self, "slime_ceiling", None) is not None:
            # Play has its own slime banner, so the ceiling steps aside there.
            if name == "🏠 Dashboard":
                self.slime_ceiling.grid_remove()
            else:
                self.slime_ceiling.grid()
        if hasattr(self, "hero_art"):
            # The Play banner takes the ceiling's place, edge to edge.
            if name == "🏠 Dashboard":
                self.hero_art.grid()
            else:
                self.hero_art.grid_remove()
        self.content_area.grid_configure(pady=(4, 8))
        if name == "🏠 Dashboard":
            self._fit_play_banner()
        if getattr(self, "_pal_spot", None) is not None:  # the slime buddy only lives on Play
            if name == "🏠 Dashboard":
                self._pal_spot.place(relx=1.0, rely=1.0, anchor="se")
                tkinter.Misc.tkraise(self._pal_spot)
            else:
                self._pal_spot.place_forget()
            self._place_pal_bubble()
        self._resume_animations()
        if name in ("🧰 Setup", "🏠 Dashboard") and hasattr(self, "shader_stats") \
                and time.monotonic() - getattr(self, "_shader_measured_at", -1e9) > 120:
            # Measuring walks the whole shader cache (often 10k+ files), so tab switches reuse
            # a recent result; precompiling, clearing and playing refresh it directly.
            self.refresh_shader_status()
        if name == "🧩 Mods" and hasattr(self, "mods_list"):
            self.refresh_mods()
        elif name == "🌐 Port Status" and hasattr(self, "port_scroll") and self._portwatch_data is None and not self._portwatch_fetching:
            self.fetch_portwatch_data()
        self._resume_animations()
        if name == "🏠 Dashboard" and hasattr(self, "hero_play_btn"):
            self._refresh_dashboard_hero()
        if name == "📊 Performance" and hasattr(self, "perf_list"):
            # Widgets are only redrawn while this page is visible; catch up now
            # (and take a fresh reading, since nothing is sampled while idle elsewhere).
            try:
                self._last_perf_metrics = self._collect_performance_metrics()
                self._render_performance_metrics(self._last_perf_metrics or {})
                self._update_insights_panel()
            except Exception:
                pass

    def _glide_nav_marker(self, _retry=0):
        """Move the slime marker under the open tab (hidden on Settings)."""
        if Image is None:
            return
        if self._nav_marker_after is not None:
            self.after_cancel(self._nav_marker_after)
            self._nav_marker_after = None
        nav = self._nav_frame
        btn = self.nav_buttons.get(self._current_view)
        if nav.winfo_width() <= 1:
            if _retry < 20:  # not laid out yet (first start)
                self._nav_marker_after = self.after(50, lambda: self._glide_nav_marker(_retry + 1))
            return
        if self.nav_marker is None:
            self.nav_marker = GooMarker(self.topbar, nav.winfo_width() + 8, BLACK)
        if btn is None or btn.master is not nav:
            self.nav_marker.place_forget()
            return
        shown = bool(self.nav_marker.winfo_ismapped())
        self.nav_marker.place(x=nav.winfo_x() - 4, y=nav.winfo_y() + nav.winfo_height() + 2)  # below the tabs, never over them
        label = getattr(btn, "_text_label", None)
        text_w = label.winfo_reqwidth() if label is not None else btn.winfo_width() * 0.6
        self.nav_marker.move_to(btn.winfo_x() + btn.winfo_width() / 2 + 4, animate=shown and self.winfo_viewable(),
                                width_px=min(text_w, btn.winfo_width() - 8))


    # ==================== VIEW 1: DASHBOARD ====================
    def build_dashboard_view(self):
        view = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent", corner_radius=0)
        self.views["🏠 Dashboard"] = view
        view.grid_columnconfigure((0, 1), weight=1, uniform="play")
        # Left: tiles (Play, quick settings, last session, next up). Right: your GTA VI screenshots.
        left = ctk.CTkFrame(view, fg_color="transparent")
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(4, 0))
        left.grid_columnconfigure((0, 1), weight=1, uniform="tiles")
        left.grid_rowconfigure(2, weight=1)
        self.play_left = left

        # --- Banner: pixel-art scene with the game title over it ---
        # It hangs full width right under the top bar (the same row the slime ceiling uses on
        # other pages), so its slime bar lines up with the ceiling everywhere else.
        self.hero_art = Canvas(self, height=230, bg=BLACK, highlightthickness=0, borderwidth=0)
        self.hero_art.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.hero_art.grid_remove()  # shown by switch_view on the Play page
        self.hero_art.bind("<Configure>", lambda _event: self._schedule_hero_art())
        # On short windows the banner gives up some of its empty drip space so the tiles fit.
        self.bind("<Configure>", lambda event: event.widget is self and self._fit_play_banner(), add="+")
        self._hero_art_after = None
        self._hero_anim_after = None
        self._goo = None
        self._banner_text = ("Grand Theft Auto VI", "", TEXT_MUTED)

        # --- Play bar: the main button plus a few plain facts about your playing ---
        bar = ctk.CTkFrame(left, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        bar.grid_columnconfigure(2, weight=1)
        if Image is not None:
            # A slime blob with drips; animated by the banner's timer.
            self.hero_play_btn = GooButton(bar, "▶   Play", self._hero_primary_action, bg=CARD_BG,
                                           font=(UI_FONT, 18, "bold"))
            self.hero_play_btn.grid(row=0, column=0, padx=(12, 4), pady=(10, 8), sticky="n")
        else:
            self.hero_play_btn = ctk.CTkButton(
                bar, text="▶   Play", width=180, height=52, corner_radius=26,
                fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color=BLACK,
                font=ctk.CTkFont(family=UI_FONT, size=18, weight="bold"),
                command=self._hero_primary_action
            )
            self.hero_play_btn.grid(row=0, column=0, padx=(14, 8), pady=14)
        self.hero_stop_btn = ctk.CTkButton(
            bar, text="Stop", width=78, height=52, corner_radius=26,
            fg_color="transparent", border_width=1, border_color=BORDER_COLOR,
            hover_color=DANGER_SOFT, text_color=TEXT_MUTED,
            font=ctk.CTkFont(family=UI_FONT, size=14, weight="bold"),
            command=self.stop_runner
        )
        self.hero_stop_btn.grid(row=0, column=1, pady=14)
        self.hero_stop_btn.grid_remove()  # only shown while something is running

        facts = ctk.CTkFrame(bar, fg_color="transparent")
        facts.grid(row=0, column=2, sticky="w", padx=(22, 10))
        self.hero_stats = {}
        for index, (key, title) in enumerate((("last_played", "Last played"), ("playtime", "Play time"),
                                              ("last_fps", "Last average"))):
            if index:
                ctk.CTkFrame(facts, width=1, height=34, fg_color=CARD_BORDER).pack(side="left", padx=20)
            cell = ctk.CTkFrame(facts, fg_color="transparent")
            cell.pack(side="left")
            ctk.CTkLabel(cell, text=title, text_color=TEXT_FAINT, font=(UI_FONT, 11), anchor="w", height=16).pack(anchor="w")
            value = ctk.CTkLabel(cell, text="—", text_color=TEXT, anchor="w", height=22,
                                 font=ctk.CTkFont(family=UI_FONT, size=15, weight="bold"))
            value.pack(anchor="w")
            self.hero_stats[key] = value

        # Quick settings tile; filled by _build_play_quick_settings once the Launch settings exist.
        self.play_quick_card = ctk.CTkFrame(left, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        self.play_quick_card.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 12))

        # --- Recent sessions ---
        recent_card = ctk.CTkFrame(left, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        recent_card.grid(row=2, column=0, sticky="nsew", padx=(0, 6))
        recent_card.grid_columnconfigure(0, weight=1)
        recent = ctk.CTkFrame(recent_card, fg_color="transparent")
        recent.grid(row=0, column=0, sticky="nsew", padx=14, pady=(10, 12))
        recent.grid_columnconfigure(0, weight=1)
        head = self._play_heading(recent, "Last session", "All", lambda: self.switch_view("📊 Performance"))
        head.grid_columnconfigure(0, weight=0)
        head.grid_columnconfigure(1, weight=1)
        self.play_total_label = ctk.CTkLabel(head, text="", text_color=TEXT_FAINT, anchor="w", font=(UI_FONT, 12))
        self.play_total_label.grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.play_sessions_list = ctk.CTkFrame(recent, fg_color="transparent", height=1)
        self.play_sessions_list.grid(row=1, column=0, sticky="ew")
        self.play_sessions_list.grid_columnconfigure(1, weight=1)
        self._play_sessions_key = None
        # The Play page no longer lists setup state; these keep the tones for Setup's status dots.
        self.hero_chips, self._chip_dots, self._chip_tones = {}, {}, {}
        self._build_play_extras(left)
        self._build_play_overview(view)

    # ---------- Play page, bottom: handy shortcuts + Goop's slime buddy ----------
    # He's a pet, not a help desk: little reactions, no tips.
    PAL_POKE_LINES = (  # first pokes: annoyed
        "Don't touch me.",
        "Ugh. What.",
        "Ew. Your cursor.",
        "Personal space!",
        "Rude.",
        "Go play your game.",
    )
    PAL_ANGRY_LINES = (  # third poke in a row and on: furious
        "Do that again. I dare you.",
        "I bite, you know.",
        "I'm not a stress ball!",
        "Keep clicking. See what happens.",
        "ONE more time.",
    )

    PAL_WARN_LINES = (  # pokes 7, 8 and 9 (of 10): he's about to blow
        "I'm warning you.",
        "I'm gonna POP.",
        "STOP. I MEAN IT.",
    )
    PAL_CHATTER = (  # every once in a while, unprompted
        "Hm.",
        "I'm not bored. You're bored.",
        "Nice launcher. Mine now.",
        "Don't even think about clicking me.",
        "I could eat a whole shader cache.",
        "*blub*",
        "Are you gonna play or what?",
        "I'm 98% goo. The other 2% is spite.",
        "Your cursor smells weird.",
        "I saw that.",
        "Goop goop.",
        "This desk is sticky. That's me.",
    )
    PAL_BACK_LINES = (  # after he blew up and pulled himself back together
        "...I'm back. Don't.",
        "You owe me a face.",
        "That was YOUR fault.",
    )

    def _build_play_extras(self, view):
        bottom = ctk.CTkFrame(view, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        bottom.grid(row=2, column=1, sticky="nsew", padx=(6, 0))
        bottom.grid_columnconfigure(0, weight=1)

        # Next up: only what's worth doing right now (from setup, shaders, backups and the last session).
        handy = ctk.CTkFrame(bottom, fg_color="transparent")
        handy.grid(row=0, column=0, sticky="nsew", padx=14, pady=(10, 4))
        handy.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(handy, text="Next up", text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 8))
        if not hasattr(self, "_icon_zoom"):
            try:
                scale = ctk.ScalingTracker.get_window_scaling(self)
            except Exception:
                scale = 1.0
            self._icon_zoom = 3 if scale >= 1.5 else 2
        self._play_tiles = {}
        self._play_todo_key = None
        self._play_all_clear = ctk.CTkLabel(handy, text="Nothing to do. You're all set, have fun!",
                                            text_color=TEXT_MUTED, anchor="w", font=(UI_FONT, 13))
        tiles = (("update", "update", "Update Goop", self.update_goop),
                 ("portupdate", "port", "Update port", self._play_port_update),
                 ("check", "troubleshoot", "Finish setup", self._play_check),
                 ("shaders", "shaders", "Shaders", self._play_shaders),
                 ("tip", "launch", "Last session", lambda: self.switch_view("📊 Performance")),
                 ("backup", "saves", "Back up saves", self._play_backup))
        for index, (key, icon, title, action) in enumerate(tiles):
            tile = ctk.CTkFrame(handy, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER,
                                cursor="hand2")
            tile.grid(row=1 + index, column=0, sticky="ew", pady=(0, 8))
            tile.grid_columnconfigure(1, weight=1)
            image = self._pixel_icon(icon, ACCENT)
            glyph = tkinter.Label(tile, image=image, bg=CARD_BG, borderwidth=0)
            glyph.image = image
            glyph.grid(row=0, column=0, rowspan=2, padx=(14, 12), pady=12)
            name = ctk.CTkLabel(tile, text=title, text_color=TEXT, anchor="w", height=18,
                                font=ctk.CTkFont(family=UI_FONT, size=13, weight="bold"))
            name.grid(row=0, column=1, sticky="sw", pady=(11, 0))
            status = ctk.CTkLabel(tile, text="", text_color=TEXT_FAINT, anchor="w", height=16, font=(UI_FONT, 12))
            status.grid(row=1, column=1, sticky="nw", pady=(0, 11))
            self._play_tiles[key] = (tile, name, status)

            def enter(_e, tile=tile, glyph=glyph):
                tile.configure(fg_color=HOVER_BG)
                glyph.configure(bg=HOVER_BG)

            def leave(_e, tile=tile, glyph=glyph):
                # <Leave> also fires when moving onto a child; only reset when truly outside.
                x, y = tile.winfo_pointerxy()
                if tile.winfo_containing(x, y) not in (None,) and str(tile.winfo_containing(x, y)).startswith(str(tile)):
                    return
                tile.configure(fg_color=CARD_BG)
                glyph.configure(bg=CARD_BG)

            for widget in (tile, glyph, name, status):
                widget.bind("<Enter>", enter, add="+")
                widget.bind("<Leave>", leave, add="+")
                widget.bind("<Button-1>", lambda _e, act=action: act(), add="+")
            for label in (name, status):
                label.configure(cursor="hand2")
            glyph.configure(cursor="hand2")

        # Right: the slime buddy and what it has to say.
        self.goo_pal = None
        if Image is not None:
            # He sits in the Play page's bottom-right corner, under the screenshots, just above the
            # log. He's placed over the page rather than given his own row, so the tiles on the left
            # can use the full height on small windows.
            pal_spot = self._pal_spot = ctk.CTkFrame(self.content_area, fg_color="transparent")
            self.goo_pal = GooPal(pal_spot, BLACK, on_poke=self._pal_poked)
            self.goo_pal.grid(row=0, column=0, sticky="s")
            # What he says pops up in a dialog box over his head and types itself out.
            # No box: his words just type out above his head, small, like he's talking.
            self.pal_says = SpeechBubble(self, _pixel_font((UI_FONT, 11)), bg=BLACK, fill=SURFACE_2,
                                         border=ACCENT, fg=TEXT, width_px=190)
            self.pal_says.on_show = self._place_pal_bubble
            self.pal_says.on_hide = self.pal_says.place_forget
            self._pal_line = None
            self._pal_quip_until = 0
            self._pal_quip_index = random.randrange(len(self.PAL_POKE_LINES))
            self._pal_chat_at = time.monotonic() + random.uniform(40, 90)

    def _pal_crash_react(self):
        """The game crashed. If you poked him in the last 15 minutes, he saw it coming."""
        pal = getattr(self, "goo_pal", None)
        if pal is not None and time.monotonic() - getattr(pal, "last_poke", -1e9) < 15 * 60:
            self._pal_react("Told you.", good=None)  # you poked him; this is what you get
        else:
            self._pal_react("Oof… that hurt. T_T", good=False)

    def _pal_react(self, line, good=True):
        """The buddy hops (or winces) and says something about what just happened.
        Safe to call from any thread."""
        def show():
            pal = getattr(self, "goo_pal", None)
            if pal is None or pal.gone or getattr(pal, "_reform", 0) > 0:
                return  # blown up: no one there to react
            self._dozing = False
            if good is None:
                pal.smug()
            else:
                pal.cheer() if good else pal.flinch()
            self._pal_quip_until = time.monotonic() + 9
            self.pal_says.configure(text=line)
            self.pal_says.hide_after(9000)
            self._refresh_dashboard_hero()
        self._ui_call(show)

    def _place_pal_bubble(self):
        """Show the dialog box over the buddy's head (only on Play, only with something to say)."""
        bubble, pal = getattr(self, "pal_says", None), getattr(self, "goo_pal", None)
        if bubble is None or pal is None:
            return
        if self._current_view == "🏠 Dashboard" and bubble.cget("text"):
            bubble.place(in_=pal, relx=0.5, y=40, anchor="s")
            tkinter.Misc.tkraise(bubble)  # Canvas.lift means tag_raise
        else:
            bubble.place_forget()

    def _pal_poked(self):
        pal = self.goo_pal
        self._pal_pokes = getattr(self, "_pal_pokes", 0) + 1  # enough of these and he holds a grudge
        sulk = getattr(pal, "_sulk", 0)
        if pal.gone:  # ten pokes: he burst, and his face is now on your screen
            self.pal_says.configure(text="")
            self._pal_splat()
            return
        if pal.rage >= pal.BOOM_AT - 3:
            line = self.PAL_WARN_LINES[pal.rage - (pal.BOOM_AT - 3)]
        elif sulk >= 70:
            line = "That's it. I'm leaving."
        elif sulk:
            line = "..."
        else:
            lines = self.PAL_ANGRY_LINES if pal.poke_streak >= 3 else self.PAL_POKE_LINES
            self._pal_quip_index = (self._pal_quip_index + 1) % len(lines)
            line = lines[self._pal_quip_index]
        self._pal_quip_until = time.monotonic() + 7
        self.pal_says.configure(text=line)
        self.pal_says.hide_after(7000)

    def _pal_chatter(self):
        """Called every frame: now and then he says something on his own, and he has
        something to say when he comes back after blowing up."""
        pal, now = self.goo_pal, time.monotonic()
        if getattr(pal, "returned", False):
            pal.returned = False
            line = random.choice(self.PAL_BACK_LINES)
        elif (now < self._pal_chat_at or now < self._pal_quip_until or self._dozing or pal.gone
              or pal.mood not in ("idle", "happy") or self.pal_says.cget("text")):
            return
        else:
            line = random.choice(self.PAL_CHATTER)
        self._pal_chat_at = now + random.uniform(60, 150)
        self._pal_quip_until = now + 6
        self.pal_says.configure(text=line)
        self.pal_says.hide_after(6000)

    def _splat_shape(self, cols, rows, rng, face=False):
        """A pixel-art goo splat as (x, y, length, color) runs of cells: a lumpy blob with
        drips, a darker rim, and (for his face) X_X eyes and a screaming mouth."""
        rgb = lambda c: c if isinstance(c, tuple) else _rgb_tuple(c)
        mask = Image.new("L", (cols * 4, rows * 4), 0)
        md = ImageDraw.Draw(mask)
        cx, cy, rx, ry = cols * 2, rows * 1.7, cols * 1.33, rows * 1.15
        md.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
        for _ in range(9):  # splatter lumps around the rim
            a, r = rng.uniform(0, math.tau), rng.uniform(0.15, 0.4) * rx
            x, y = cx + math.cos(a) * rx * 1.1, cy + math.sin(a) * ry * 1.1
            md.ellipse((x - r, y - r, x + r, y + r), fill=255)
        for _ in range(4 if face else 2):  # drips running down
            x, y1 = cx + rng.uniform(-0.85, 0.85) * rx, cy + rng.uniform(1.2, 1.9) * ry
            md.rectangle((x - rx * 0.13, cy, x + rx * 0.13, y1), fill=255)
            md.ellipse((x - rx * 0.18, y1 - rx * 0.15, x + rx * 0.18, y1 + rx * 0.2), fill=255)
        mask = mask.resize((cols, rows), Image.BILINEAR).point(lambda v: 255 if v > 110 else 0)
        img = Image.new("RGB", (cols, rows), rgb(BLACK))
        img.paste(Image.new("RGB", (cols, rows), rgb(_mix_rgb(ACCENT, BLACK, 0.55))), mask=mask)
        img.paste(Image.new("RGB", (cols, rows), rgb(ACCENT)), mask=mask.filter(ImageFilter.MinFilter(3)))
        if face:
            d, ink = ImageDraw.Draw(img), rgb(BLACK)
            ex, ey = cols // 2, round(rows * 0.4)
            for sx in (ex - 6, ex + 4):  # X_X eyes
                d.line((sx, ey, sx + 2, ey + 2), fill=ink)
                d.line((sx, ey + 2, sx + 2, ey), fill=ink)
            d.rectangle((ex - 2, ey + 5, ex + 2, ey + 7), fill=ink)  # open mouth, mid-scream
            d.point((ex, ey + 7), fill=rgb(_mix_rgb(ACCENT, "#ff7aa8", 0.55)))
            d.rectangle((ex - 9, ey - 5, ex - 8, ey - 4), fill=rgb(_mix_rgb(ACCENT, "#ffffff", 0.7)))  # shine
        px, alpha, runs = img.load(), mask.load(), []
        for y in range(rows):
            x = 0
            while x < cols:
                if not alpha[x, y]:
                    x += 1
                    continue
                start, color = x, px[x, y]
                while x < cols and alpha[x, y] and px[x, y] == color:
                    x += 1
                runs.append((start, y, x - start, "#%02x%02x%02x" % color))
        return runs

    def _pal_splat(self):
        """He bursts in the bottom right and chunks of him fly at the screen, growing as
        they come closer, then splat onto the glass where they hit, his face the biggest.
        Everything is plain Tk frames (Tk has no see-through overlays), so the splats have
        real shapes over the widgets. They stick for a few seconds, then slide down and
        are gone. Click any of it to wipe it all off."""
        self._pal_unsplat()
        self.update_idletasks()
        rng = random.Random()
        win_w, win_h = self.winfo_width(), self.winfo_height()
        pal = self.goo_pal
        sx = pal.winfo_rootx() - self.winfo_rootx() + pal.winfo_width() / 2
        sy = pal.winfo_rooty() - self.winfo_rooty() + pal.winfo_height() * 0.6
        dark, goo = _mix_rgb(ACCENT, BLACK, 0.55), ACCENT
        hexc = lambda c: c if isinstance(c, str) else "#%02x%02x%02x" % c
        dark, goo = hexc(dark), hexc(goo)
        bits = []
        # His face goes up and to the left, toward the middle; the rest spray all around it.
        targets = [(True, win_w * rng.uniform(0.35, 0.55), win_h * rng.uniform(0.3, 0.45), 30, 26, 12)]
        fx, fy = targets[0][1], targets[0][2]
        for tries in range(400):
            if len(targets) >= 8:
                break
            tx, ty = rng.uniform(0.05, 0.95) * win_w, rng.uniform(0.1, 0.8) * win_h
            if abs(tx - fx) < 260 and abs(ty - fy) < 220 and tries < 200:
                continue  # keep the little splats off his face (gives up on a tiny window)
            cols = rng.randint(8, 13)
            targets.append((False, tx, ty, cols, cols, rng.choice((6, 8, 10))))
        for i, (face, tx, ty, cols, rows, cell) in enumerate(targets):
            # A blob with cut corners: a wide and a tall bar of rim, each with goo inside.
            parts = [tkinter.Frame(self, bg=dark, borderwidth=0, highlightthickness=0) for _ in range(2)]
            parts += [tkinter.Frame(self, bg=goo, borderwidth=0, highlightthickness=0) for _ in range(2)]
            bits.append({"face": face, "from": (sx, sy), "to": (tx, ty), "cols": cols, "rows": rows,
                         "cell": cell, "parts": parts, "delay": 4 if face else rng.randint(0, 3),  # face lands last, on top
                         "arc": rng.uniform(40, 140)})
        self._splat = {"bits": bits, "pieces": [], "t": 0, "landed": None, "rng": rng}
        self._splat_after = self.after(30, self._splat_tick)

    def _pal_revive(self):
        pal = getattr(self, "goo_pal", None)
        if pal is not None:
            pal.revive()

    def _splat_land(self, bit):
        """A chunk hits the screen: swap it for a splat centred where it hit."""
        sp = self._splat
        for part in bit["parts"]:
            part.destroy()
        cols, rows, cell = bit["cols"], bit["rows"], bit["cell"]
        ox, oy = round(bit["to"][0] - cols * cell / 2), round(bit["to"][1] - rows * cell / 2)
        wipe = lambda _e=None: self._pal_unsplat(revive=True)
        for x, y, length, color in self._splat_shape(cols, rows, sp["rng"], face=bit["face"]):
            f = tkinter.Frame(self, bg=color, width=length * cell, height=cell,
                              borderwidth=0, highlightthickness=0, cursor="hand2")
            f.place(x=ox + x * cell, y=oy + y * cell)
            f.bind("<Button-1>", wipe)
            tkinter.Misc.tkraise(f)
            sp["pieces"].append([f, oy + y * cell])

    FLIGHT_TICKS = 11  # 30 ms each: about a third of a second from his puddle to your face

    def _splat_tick(self):
        sp = getattr(self, "_splat", None)
        if not sp:
            return
        sp["t"] += 1
        flying = False
        for bit in sp["bits"]:
            if bit.get("done"):
                continue
            k = sp["t"] - bit["delay"]
            if k <= 0:
                flying = True
                continue
            p = min(1.0, k / self.FLIGHT_TICKS)
            if p >= 1.0:
                bit["done"] = True
                self._splat_land(bit)
                continue
            flying = True
            # Coming at the screen: it starts as a speck and swells faster the closer it gets.
            full = max(bit["cols"], bit["rows"]) * bit["cell"] * 0.7
            size = max(4, round(full * (0.06 + 0.94 * p ** 2.2)))
            (fx, fy), (tx, ty) = bit["from"], bit["to"]
            x = fx + (tx - fx) * p
            y = fy + (ty - fy) * p - math.sin(p * math.pi) * bit["arc"]  # a little arc on the way
            rim, cut = max(1, size // 8), max(1, size // 5)
            x0, y0 = round(x - size / 2), round(y - size / 2)
            for part, inset in zip(bit["parts"], (0, 0, rim, rim)):
                wide = part in (bit["parts"][0], bit["parts"][2])
                cx, cy = (inset, cut + inset) if wide else (cut + inset, inset)
                part.place(x=x0 + cx, y=y0 + cy, width=max(1, size - 2 * cx), height=max(1, size - 2 * cy))
                tkinter.Misc.tkraise(part)
        if flying:
            self._splat_after = self.after(30, self._splat_tick)
            return
        # All landed: stick for 4.5 s, then slide down the window as one until it's all gone.
        sp["landed"] = (sp["landed"] or 0) + 1
        t = sp["landed"] - 45
        if t > 0:
            for piece in sp["pieces"]:
                piece[1] += min(40, t * 0.6)
                piece[0].place_configure(y=round(piece[1]))
            if all(piece[1] > self.winfo_height() for piece in sp["pieces"]):
                self._pal_unsplat(revive=True)  # face is off the screen: now he can come back
                return
        self._splat_after = self.after(100, self._splat_tick)

    def _pal_unsplat(self, revive=False):
        sp, self._splat = getattr(self, "_splat", None), None
        if revive and sp:
            self.after(1500, self._pal_revive)
        if getattr(self, "_splat_after", None):
            self.after_cancel(self._splat_after)
            self._splat_after = None
        for bit in (sp or {}).get("bits", ()):
            for part in bit["parts"]:
                part.destroy()
        for piece in (sp or {}).get("pieces", ()):
            piece[0].destroy()

    def _pal_greet(self):
        """Poked him a lot last time? He remembers."""
        if getattr(self, "_pal_grudge", False) and getattr(self, "goo_pal", None) is not None:
            self._pal_quip_until = time.monotonic() + 8
            self.pal_says.configure(text="Oh. It's you.")
            self.pal_says.hide_after(8000)

    def _play_backup(self):
        if hasattr(self, "backup_now_btn"):
            self.backup_saves_now()
            self.after(1500, self._refresh_dashboard_hero)

    def _play_todo(self, newest_backup, last_session, insights, shader_info, precompiling, setup_missing):
        todos = []

        if setup_missing:
            todos.append(("check", "Finish setup", "Check what's missing"))

        updates = getattr(self, "_goop_update_count", 0)
        if updates:
            todos.append(("update", "Update Goop", f"{updates} new change{'s' if updates != 1 else ''}, then Goop restarts"))

        port_update = getattr(self, "_port_update", None)
        if port_update:
            todos.append(("portupdate", f"Update {port_update['port']}", f"{port_update['version']} is out"))

        if precompiling:
            todos.append(("shaders", "Compiling shaders…", "The game starts right after"))
        elif shader_info.get("pending") and shader_info.get("replay"):
            n = len(shader_info["pending"])
            todos.append(("shaders", f"Precompile {n} new shaders", "Less stutter the first time you see a place"))

        for tone, title, detail in insights:  # only real problems; the rest is on Last session already
            if tone == "bad":
                todos.append(("tip", title, (detail[:70] + "…") if len(detail) > 70 else detail))
                break

        if last_session and (newest_backup is None or (last_session.get("ended_epoch") and newest_backup < last_session["ended_epoch"])):
            todos.append(("backup", "Back up your saves", "Your last session isn't backed up yet" if newest_backup else "No backups yet"))

        return todos[:4]

    def _play_shaders(self):
        info = getattr(self, "_shader_info", {}) or {}
        with self.operation_lock:
            busy = self.active_operation is not None
        if info.get("pending") and info.get("replay") and not busy:
            self.precompile_shaders()
        else:
            self.switch_view("🧰 Setup", "shaders")

    def _play_check(self):
        self.switch_view("🛠 Compatibility")
        self.run_compatibility_check()

    @staticmethod
    def _ago(timestamp):
        seconds = max(0, time.time() - timestamp)
        if seconds < 90:
            return "just now"
        if seconds < 3600:
            return f"{seconds // 60:.0f} min ago"
        if seconds < 86400 * 2:
            return f"{seconds // 3600:.0f} h ago"
        return f"{seconds // 86400:.0f} days ago"

    def _update_play_extras(self, running_game, ready, setup_missing, last_fps, total_seconds):
        """Statuses on the shortcut tiles and the buddy's mood (from _refresh_dashboard_hero)."""
        tiles = getattr(self, "_play_tiles", None)
        if not tiles:
            return
        # Runs every second on the Play page: only rescan backups when the folder changed.
        try:
            stamp = os.stat(self.SAVE_BACKUP_DIR).st_mtime_ns
        except OSError:
            stamp = None
        if getattr(self, "_backup_scan", (object(),))[0] != stamp:
            backups = glob.glob(os.path.join(self.SAVE_BACKUP_DIR, "*.zip")) if stamp is not None else []
            self._backup_scan = (stamp, max((os.path.getmtime(path) for path in backups), default=None))
        newest = self._backup_scan[1]
        items = self.benchmark_history_items or []
        last = dict(items[0]) if items else None
        insights = []
        if last is not None:
            try:
                last["ended_epoch"] = datetime.fromisoformat(str(last.get("ended_at"))).timestamp()
            except ValueError:
                last["ended_epoch"] = None
            try:
                insights = self._compute_session_insights(items[0], self._previous_sessions_for(items[0]))
            except Exception:
                insights = []
        todo = self._play_todo(newest, last, insights, getattr(self, "_shader_info", {}) or {},
                               getattr(self, "_precompiling", False), setup_missing)
        if todo != self._play_todo_key:  # only touch the widgets when the list changed
            self._play_todo_key = todo
            shown = set()
            for index, (key, title, detail) in enumerate(todo):
                tile, name, status = tiles[key]
                name.configure(text=title)
                status.configure(text=detail)
                tile.grid(row=1 + index, column=0)
                shown.add(key)
            for key, (tile, _name, _status) in tiles.items():
                if key not in shown:
                    tile.grid_remove()
            self._play_all_clear.grid(row=1, column=0, sticky="w") if not todo else self._play_all_clear.grid_remove()

        pal = getattr(self, "goo_pal", None)
        if pal is None:
            return
        rough = isinstance(last_fps, (int, float)) and last_fps < 30
        if running_game:
            mood, line = "happy", "Go go go!"
        elif getattr(self, "_precompiling", False):
            mood, line = "busy", "Mmm, cooking…"
        elif setup_missing:
            mood, line = "sleepy", "Zzz…"
        elif rough:
            mood, line = "sad", "*pat pat* rough one last time."
        elif ready:
            mood, line = "idle", ""  # quiet when nothing is going on
        else:
            mood, line = "idle", ""
        if mood == "idle" and getattr(self, "_dozing", False):
            mood, line = "sleepy", "Zzz…"
        elif mood != "idle":
            self._dozing = False
        pal.mood = mood
        pal.size = 0.94 + 0.06 * min(1.0, total_seconds / (20 * 3600))  # full size after about 20 hours
        if time.monotonic() >= self._pal_quip_until and line != self._pal_line:
            self._pal_line = line  # say each status once, then let the box go away
            self.pal_says.configure(text=line)
            self.pal_says.hide_after(8000)

    def _play_heading(self, parent, title, link_text, command):
        head = ctk.CTkFrame(parent, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        head.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(head, text=title, text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(head, text=link_text + "  →", width=10, height=26, fg_color="transparent", hover_color=HOVER_BG,
                      text_color=TEXT_FAINT, font=(UI_FONT, 12), command=command).grid(row=0, column=2, sticky="e")
        return head

    @staticmethod
    def _short_duration(seconds):
        """'1h 05m', '12m' or '40s' (friendlier than hh:mm:ss on the Play page)."""
        seconds = max(0, int(seconds or 0))
        hours, minutes = seconds // 3600, seconds % 3600 // 60
        if hours:
            return f"{hours}h {minutes:02d}m"
        return f"{minutes}m" if minutes else f"{seconds}s"

    @staticmethod
    def _friendly_date(started_at):
        """'Today 14:05', 'Yesterday', 'Dec 3' from an ISO timestamp string."""
        try:
            when = datetime.fromisoformat(str(started_at).replace("Z", "+00:00"))
            if when.tzinfo is not None:
                when = when.astimezone().replace(tzinfo=None)
        except ValueError:
            return str(started_at)[:10] or "—"
        days = (datetime.now().date() - when.date()).days
        if days == 0:
            return "Today " + when.strftime("%H:%M")
        if days == 1:
            return "Yesterday " + when.strftime("%H:%M")
        return when.strftime("%b %-d") + ("" if when.year == datetime.now().year else when.strftime(", %Y"))

    def _render_play_sessions(self, items):
        total = sum(self._safe_number(item.get("duration_seconds")) or 0 for item in items)
        # Short on purpose: the card can be narrow. Whole hours once past one hour.
        short = f"{int(total // 3600)}h" if total >= 3600 else self._short_duration(total)
        self.play_total_label.configure(text=f"{short} total" if total else "")
        key = tuple(item.get("path") for item in items[:1])
        if key == self._play_sessions_key:
            return
        self._play_sessions_key = key
        for widget in self.play_sessions_list.winfo_children():
            widget.destroy()
        if not items:
            ctk.CTkLabel(self.play_sessions_list, text="Nothing here yet. Each time you play, the session shows up here.",
                         text_color=TEXT_FAINT, font=(UI_FONT, 13), anchor="w").grid(row=0, column=0, columnspan=4, sticky="w", pady=9)
            return
        # The bar above already shows when, how long and the average, so this row says how it felt.
        for index, item in enumerate(items[:1]):
            num = lambda value: value if isinstance(value, (int, float)) else None
            fps, low = num(item.get("benchmark_fps_average")), num(item.get("one_percent_low_fps"))
            slow, temp = num(item.get("fps_below_30_pct")), num(item.get("max_gpu_temp_c"))
            before = next((num(other.get("benchmark_fps_average")) for other in items[1:]
                           if num(other.get("benchmark_fps_average")) is not None), None)
            if fps is not None and before is not None and abs(fps - before) >= 1:
                trend = (f"{fps - before:+.0f} FPS vs the time before", SUCCESS if fps > before else WARNING)
            elif fps is not None and before is not None:
                trend = ("Same as the time before", TEXT_MUTED)
            else:
                trend = ("", TEXT_MUTED)
            if fps is None and low is None:
                note = ctk.CTkLabel(self.play_sessions_list, text="No FPS numbers for it yet. Turn on MangoHud under Quick settings → More → While you play to see dips and stutter.",
                                    text_color=TEXT_FAINT, font=(UI_FONT, 12), anchor="w", justify="left")
                note.grid(row=0, column=0, columnspan=4, sticky="w")
                # Wrap to the card's width (wraplength is in unscaled units, like the widget sizes).
                holder = self.play_sessions_list
                wrap = lambda _e=None, n=note: n.winfo_exists() and n.configure(
                    wraplength=max(120, int(holder.winfo_width() / n._get_widget_scaling()) - 8))
                holder.bind("<Configure>", wrap)
                self.after_idle(wrap)
                continue
            cells = (
                (f"Dips to {low:.0f} FPS" if low is not None else "Dips: —", TEXT, "w"),
                (f"Under 30 FPS {slow:.0f}% of the time" if slow is not None else "", TEXT_MUTED, "w"),
                (f"GPU peaked at {temp:.0f}°C" if temp is not None else "", TEXT_MUTED, "e"),
                trend[:1] + (trend[1], "e"),
            )
            for line, (text, color, _anchor) in enumerate(cell for cell in cells if cell[0]):
                ctk.CTkLabel(self.play_sessions_list, text=text, text_color=color, font=(UI_FONT, 13), anchor="w",
                             height=22).grid(row=line, column=0, columnspan=4, sticky="w")

    # ---------- Play page, right column: your GTA VI screenshots ----------
    PLAY_SHOTS = 4  # one large, all four in the strip under it
    SHOT_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")

    def _build_play_overview(self, view):
        shots = self.play_shots_card = ctk.CTkFrame(view, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        shots.grid(row=1, column=1, sticky="new", padx=(8, 0), pady=(4, 0))  # sized by its picture, so it stops above the slime buddy
        shots.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(shots, text="Screenshots", text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 4))
        ctk.CTkButton(shots, text="Open folder  →", width=10, height=26, fg_color="transparent", hover_color=HOVER_BG,
                      text_color=TEXT_FAINT, font=(UI_FONT, 12), command=self._open_shots_folder).grid(row=0, column=1, sticky="e", padx=8, pady=(8, 4))
        # The big picture; a tkinter.Label so it can hold a PhotoImage (no PIL.ImageTk here).
        self.play_shot_big = tkinter.Label(shots, bg=INPUT_BG, fg=TEXT_FAINT, borderwidth=0, cursor="hand2",
                                           font=_pixel_font((UI_FONT, 12)), justify="center")
        self.play_shot_big.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14)
        self.play_shot_big.bind("<Button-1>", lambda _e: self._open_featured_shot())
        self.play_shots_grid = ctk.CTkFrame(shots, fg_color="transparent", height=1)
        self.play_shots_grid.grid(row=2, column=0, columnspan=2, sticky="ew", padx=10, pady=(6, 12))
        self.play_shots_grid.grid_columnconfigure(tuple(range(self.PLAY_SHOTS)), weight=1, uniform="shots")
        shots.bind("<Configure>", lambda _e: self._shots_resized())
        self._shots_key = None
        self._shots_checked = 0.0
        self._shots_busy = False
        self._shots_resize_after = None
        self._shot_images = []
        self._shot_thumbs = []  # [(path, big PhotoImage, small PhotoImage, strip Label)]
        self._shot_featured = None

    def _shots_resized(self):
        if self._shots_resize_after:
            self.after_cancel(self._shots_resize_after)
        self._shots_resize_after = self.after(300, lambda: self._schedule_shots_scan(force=True))

    def _build_play_quick_settings(self):
        """Console, resolution and graphics preset next to Play, sharing the Launch settings' values."""
        card = getattr(self, "play_quick_card", None)
        if card is None or not hasattr(self, "graphics_preset_var"):
            return
        menus = (("Console", CONSOLE_OPTIONS, self.console_var, None),
                 ("Resolution", RESOLUTION_OPTIONS, self.res_var, None),
                 ("Graphics", list(GRAPHICS_PRESETS.keys()), self.graphics_preset_var,
                  lambda _value: (self._update_graphics_preset_hint(), self.save_config())))
        self.play_quick_menus = {}
        for index, (title, values, variable, command) in enumerate(menus):
            pad = (14 if index == 0 else 6, 14 if index == 2 else 6)
            ctk.CTkLabel(card, text=title, text_color=TEXT_FAINT, anchor="w", font=(UI_FONT, 11), height=16).grid(
                row=1, column=index, sticky="w", padx=pad)
            menu = ctk.CTkOptionMenu(card, values=values, variable=variable, fg_color=INPUT_BG, button_color=SURFACE_2,
                                     width=60, height=32, command=command or (lambda _value: self.save_config()))
            menu.grid(row=2, column=index, sticky="ew", padx=pad, pady=(2, 14))
            self.play_quick_menus[title] = menu
        card.grid_columnconfigure((0, 1, 2), weight=1, uniform="quick")
        ctk.CTkLabel(card, text="Quick settings", text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 4))
        ctk.CTkButton(card, text="More  →", width=10, height=26, fg_color="transparent", hover_color=HOVER_BG,
                      text_color=TEXT_FAINT, font=(UI_FONT, 12),
                      command=lambda: self.switch_view("🧰 Setup", section="launch")).grid(row=0, column=2, sticky="e", padx=8, pady=(8, 4))
        self._sync_play_quick_settings()

    def _sync_play_quick_settings(self):
        """Grey out what the selected port ignores, the same as on the Launch page."""
        menus = getattr(self, "play_quick_menus", None)
        if not menus:
            return
        menus["Resolution"].configure(state=self.res_menu.cget("state"))
        menus["Graphics"].configure(state="normal" if getattr(self, "_graphics_presets_supported", True) else "disabled")

    def _refresh_play_overview(self, items):
        if not hasattr(self, "play_shots_grid"):
            return
        self._play_session_spans = []
        for item in items or []:
            try:
                start = datetime.fromisoformat(str(item.get("started_at", "")).replace("Z", "+00:00")).timestamp()
            except ValueError:
                continue
            self._play_session_spans.append((start, start + float(item.get("duration_seconds") or 0) + 60))
        if time.monotonic() - self._shots_checked > 20:  # this runs every second; the folders rarely change
            self._schedule_shots_scan()

    def _shot_folders(self):
        """Where screenshots end up on Linux: the desktop's Screenshots folder and Steam's (F12)."""
        pictures = os.path.expanduser("~/Pictures")
        try:
            out = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True, timeout=2).stdout.strip()
            pictures = out or pictures
        except (OSError, subprocess.SubprocessError):
            pass
        folders = [os.path.join(pictures, "Screenshots"), pictures]
        folders += glob.glob(os.path.expanduser("~/.local/share/Steam/userdata/*/760/remote/*/screenshots"))
        folders += glob.glob(os.path.expanduser("~/.steam/steam/userdata/*/760/remote/*/screenshots"))
        seen, result = set(), []
        for folder in folders:
            real = os.path.realpath(folder)
            if os.path.isdir(real) and real not in seen:
                seen.add(real)
                result.append(folder)
        return result

    def _open_shots_folder(self):
        folders = self._shot_folders()
        if folders:
            self._open_with_desktop(folders[0])
        else:
            self.log("No screenshots folder found yet. Take one with Print Screen (or F12 in Steam) first.")

    def _open_featured_shot(self):
        if self._shot_featured:
            self._open_with_desktop(self._shot_featured)

    def _schedule_shots_scan(self, force=False):
        if self._shots_busy or not self.play_shot_big.winfo_exists():
            return
        if force:
            self._shots_key = None
        self._shots_checked = time.monotonic()
        self._shots_busy = True
        spans = list(getattr(self, "_play_session_spans", []))
        width = max(160, self.play_shots_grid.winfo_width())
        big_w = width - 8
        small_w = max(60, int(width / self.PLAY_SHOTS) - 10)
        small_h = int(small_w * 9 / 16)
        # The big picture takes what's left of the window under the card's title and above the strip,
        # so the page never needs to scroll; never taller than 16:9.
        visible = getattr(self.views["🏠 Dashboard"], "_parent_canvas", self.content_area)
        top = self.play_shots_card.winfo_rooty() - visible.winfo_rooty()
        room = visible.winfo_height() - top - 40 - (small_h + 24) - 16
        if getattr(self, "_pal_spot", None) is not None:
            room -= self._pal_spot.winfo_reqheight() + 4  # leave the slime buddy his corner below the card
        if room < 120:
            # Short window: drop the thumbnail strip and give its space to the picture.
            room += small_h + 24
            small_h = 0
        big_h = max(80, min(int(big_w * 9 / 16), room))

        def worker():
            try:
                files = []
                for folder in self._shot_folders():
                    try:
                        names = os.listdir(folder)
                    except OSError:
                        continue
                    for name in names:
                        if name.lower().endswith(self.SHOT_EXTENSIONS):
                            path = os.path.join(folder, name)
                            try:
                                files.append((os.path.getmtime(path), path))
                            except OSError:
                                pass
                # Only GTA VI: screenshots taken while one of your game sessions was running.
                chosen = [entry for entry in sorted(set(files), reverse=True)
                          if any(start <= entry[0] <= end for start, end in spans)][:self.PLAY_SHOTS]
                key = (tuple(chosen), big_w, big_h)
                if key == self._shots_key:
                    return
                thumbs = []
                for _mtime, path in chosen:
                    big = self._shot_thumbnail(path, big_w, big_h)
                    small = self._shot_thumbnail(path, small_w, small_h)
                    if big and small:
                        thumbs.append((path, big, small))
                self._ui_call(lambda: self._render_shots(key, thumbs, big_w, big_h, small_h))
            finally:
                self._shots_busy = False

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _shot_thumbnail(path, width, height):
        """A 16:9 center-cropped PNG thumbnail as base64 (Tk shows PNG itself; PIL.ImageTk is missing here)."""
        if Image is None:
            return None
        try:
            with Image.open(path) as image:
                image = image.convert("RGB")
                ratio = max(width / image.width, height / image.height)
                image = image.resize((max(1, round(image.width * ratio)), max(1, round(image.height * ratio))), Image.LANCZOS)
                left, top = (image.width - width) // 2, (image.height - height) // 2
                image = image.crop((left, top, left + width, top + height))
                buffer = io.BytesIO()
                image.save(buffer, format="PNG")
                return base64.b64encode(buffer.getvalue())
        except Exception:
            return None

    def _render_shots(self, key, thumbs, big_w, big_h, small_h):
        self._shots_key = key
        self.play_shot_big.configure(image="")  # let go of the old picture before it's freed
        for widget in self.play_shots_grid.winfo_children():
            widget.destroy()
        self._shot_thumbs = []
        if small_h:
            self.play_shots_grid.grid()
            self.play_shot_big.grid_configure(pady=0)
        else:
            self.play_shots_grid.grid_remove()  # short window: just the big picture
            self.play_shot_big.grid_configure(pady=(0, 12))
        if not thumbs:
            self._shot_featured = None
            # An empty 16:9 box the size the picture would be, with how to fill it.
            blank = tkinter.PhotoImage(width=big_w, height=big_h + (small_h + 6 if small_h else 0))  # also fills the empty strip
            self._shot_images = [blank]
            self.play_shot_big.configure(
                image=blank, compound="center", cursor="arrow",
                text="Screenshots you take while playing GTA VI show up here.\n\nPress Print Screen in-game (or F12 with Steam).")
            return
        self.play_shot_big.configure(text="", cursor="hand2")
        for index, (path, big, small) in enumerate(thumbs):
            big_img, small_img = tkinter.PhotoImage(data=big), tkinter.PhotoImage(data=small)
            cell = tkinter.Label(self.play_shots_grid, image=small_img, bg=CARD_BG, borderwidth=0, cursor="hand2",
                                 highlightthickness=2, highlightbackground=CARD_BORDER)
            cell.grid(row=0, column=index, padx=4)
            cell.bind("<Button-1>", lambda _e, i=index: self._feature_shot(i))
            self._shot_thumbs.append((path, big_img, small_img, cell))
        self._feature_shot(0)

    def _feature_shot(self, index):
        """Show one screenshot large and ring its thumbnail."""
        if not 0 <= index < len(self._shot_thumbs):
            return
        path, big_img, _small, _cell = self._shot_thumbs[index]
        self._shot_featured = path
        self.play_shot_big.configure(image=big_img)
        for other, (_p, _b, _s, cell) in enumerate(self._shot_thumbs):
            cell.configure(highlightbackground=ACCENT if other == index else CARD_BORDER)

    # ==================== SHADER PRE-COMPILER ====================
    # How it works (the same approach Steam uses on Linux):
    #  1. Goop gives GTA VI its own large, persistent shader cache (Mesa's default
    #     limit is 1 GB, which a game this size outgrows, so shaders get evicted
    #     and recompiled, which causes stutter).
    #  2. While you play, the Fossilize Vulkan layer records every pipeline the game
    #     builds (.foz files).
    #  3. Before the next launch, fossilize-replay compiles those recordings into
    #     the same cache, so the game finds them ready instead of compiling mid-game.
    SHADER_ROOT = os.path.join(APP_ROOT, "shaders")
    SHADER_CACHE_DIR = os.path.join(SHADER_ROOT, "cache")
    SHADER_RECORDINGS_DIR = os.path.join(SHADER_ROOT, "recordings")
    SHADER_STATE_FILE = os.path.join(SHADER_ROOT, "state.json")

    @staticmethod
    def _find_fossilize_replay():
        for name in ("fossilize-replay", "fossilize_replay"):
            found = shutil.which(name)
            if found:
                return found
        # Steam ships its own copy; it is used only when no system copy exists.
        for candidate in ("~/.local/share/Steam/ubuntu12_64/fossilize_replay", "~/.steam/steam/ubuntu12_64/fossilize_replay"):
            path = os.path.expanduser(candidate)
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
        return None

    @staticmethod
    def _find_fossilize_layer():
        """Find the VK_LAYER_fossilize manifest and how to switch it on."""
        data_dirs = [os.path.expanduser("~/.local/share")] + [d for d in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if d]
        search = []
        for base in data_dirs + ["/etc"]:
            for kind in ("implicit_layer.d", "explicit_layer.d"):
                search.append((os.path.join(base, "vulkan", kind), kind.startswith("implicit")))
        for folder, implicit in search:
            for manifest in sorted(glob.glob(os.path.join(folder, "*.json"))):
                try:
                    with open(manifest, encoding="utf-8") as handle:
                        data = json.load(handle)
                except (OSError, ValueError):
                    continue
                layers = data.get("layers") if isinstance(data.get("layers"), list) else [data.get("layer")]
                for layer in layers:
                    if isinstance(layer, dict) and "fossilize" in str(layer.get("name", "")).casefold():
                        enable = layer.get("enable_environment") if isinstance(layer.get("enable_environment"), dict) else None
                        return {"name": str(layer["name"]), "implicit": implicit, "enable_environment": enable, "manifest": manifest}
        return None

    def _replay_supports_threads(self, binary):
        cache = getattr(self, "_replay_help_cache", {})
        if binary not in cache:
            try:
                result = subprocess.run([binary, "--help"], capture_output=True, text=True, timeout=5)
                cache[binary] = "--num-threads" in (result.stdout or "") + (result.stderr or "")
            except (OSError, subprocess.TimeoutExpired):
                cache[binary] = False
            self._replay_help_cache = cache
        return cache[binary]

    def _shader_cache_env(self):
        """Environment that points every driver/translation layer at Goop's GTA VI cache.
        Worker threads get the size read last time on the UI thread (Tk isn't thread-safe)."""
        if threading.current_thread() is threading.main_thread():
            try:
                self._shader_size_gb = max(2, min(100, int(float(self.shader_size_entry.get().strip() or "10"))))
            except ValueError:
                self._shader_size_gb = 10
        size_gb = getattr(self, "_shader_size_gb", 10)
        cache = self.SHADER_CACHE_DIR
        return {
            "MESA_SHADER_CACHE_DIR": os.path.join(cache, "mesa"),
            "MESA_SHADER_CACHE_MAX_SIZE": f"{size_gb}G",
            "__GL_SHADER_DISK_CACHE": "1",
            "__GL_SHADER_DISK_CACHE_PATH": os.path.join(cache, "nvidia"),
            "__GL_SHADER_DISK_CACHE_SIZE": str(size_gb * 1024 ** 3),
            "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP": "1",
            "VKD3D_SHADER_CACHE_PATH": os.path.join(cache, "vkd3d"),
        }

    def _shader_recording_env(self, base_env):
        layer = self._find_fossilize_layer()
        if not layer:
            return {}
        os.makedirs(self.SHADER_RECORDINGS_DIR, mode=0o700, exist_ok=True)
        extra = {"FOSSILIZE_DUMP_PATH": os.path.join(self.SHADER_RECORDINGS_DIR, "gta6-" + datetime.now().strftime("%Y%m%d-%H%M%S"))}
        if layer["implicit"] and layer["enable_environment"]:
            extra.update({str(k): str(v) for k, v in layer["enable_environment"].items()})
        else:
            existing = [item for item in str(base_env.get("VK_INSTANCE_LAYERS", "")).split(":") if item]
            if layer["name"] not in existing:
                existing.append(layer["name"])
            extra["VK_INSTANCE_LAYERS"] = ":".join(existing)
        return extra

    def _shader_recordings(self):
        return sorted(glob.glob(os.path.join(self.SHADER_RECORDINGS_DIR, "*.foz")))

    def _load_shader_state(self):
        try:
            with open(self.SHADER_STATE_FILE, encoding="utf-8") as handle:
                state = json.load(handle)
            return state if isinstance(state, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save_shader_state(self, state):
        os.makedirs(self.SHADER_ROOT, mode=0o700, exist_ok=True)
        temp = self.SHADER_STATE_FILE + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=1)
        os.replace(temp, self.SHADER_STATE_FILE)

    @staticmethod
    def _file_signature(path):
        try:
            info = os.stat(path)
            return [info.st_size, int(info.st_mtime)]
        except OSError:
            return None

    def _pending_recordings(self):
        replayed = self._load_shader_state().get("replayed", {})
        return [path for path in self._shader_recordings() if replayed.get(path) != self._file_signature(path)]

    def _notify_if_away(self, title, body):
        """A desktop notification, only when you're not looking at Goop. Call on the UI thread."""
        try:
            if self.focus_displayof() is not None and self.state() != "iconic":
                return  # Goop is in front: the log and the buddy already say it
        except (tkinter.TclError, KeyError):
            pass
        sender = shutil.which("notify-send")
        if not sender:
            return
        icon = os.path.join(APP_ROOT, "assets", "goop_logo_256.png")
        command = [sender, "--app-name=Goop Launcher", title, body]
        if os.path.isfile(icon):
            command.insert(1, f"--icon={icon}")
        try:
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
        except OSError:
            pass

    def _run_precompile(self, token, files):
        """Replay recordings into the shader cache. Runs in a worker thread.
        Returns (compiled_count, failed_count)."""
        binary = self._find_fossilize_replay()
        if not binary or not files:
            return 0, 0
        env = os.environ.copy()
        cache_env = self._shader_cache_env()
        env.update(cache_env)
        for path in cache_env.values():
            if path.startswith(self.SHADER_CACHE_DIR):
                os.makedirs(path, mode=0o700, exist_ok=True)
        threads = ["--num-threads", str(max(1, (os.cpu_count() or 2) - 1))] if self._replay_supports_threads(binary) else []
        state = self._load_shader_state()
        replayed = state.setdefault("replayed", {})
        compiled = failed = 0
        self._precompiling = True
        try:
            for index, path in enumerate(files, start=1):
                if token.get("cancel_requested"):
                    break
                self._shader_progress = (index, len(files))
                self._ui_call(self._refresh_shader_card)
                self.log(f"🧱 Precompiling shaders {index}/{len(files)}: {os.path.basename(path)}")
                code = self._run_tracked_command(token, [binary, *threads, path], cwd=self.SHADER_ROOT, env=env)
                if token.get("cancel_requested"):
                    break
                if code == 0:
                    compiled += 1
                    replayed[path] = self._file_signature(path)
                else:
                    failed += 1
                    self.log(f"⚠️ fossilize-replay exited with code {code} for {os.path.basename(path)}")
            state["last_precompile"] = datetime.now().isoformat(timespec="seconds")
            self._save_shader_state(state)
        finally:
            self._precompiling = False
            self._shader_progress = None
            self._ui_call(self.refresh_shader_status)
        if compiled and not token.get("cancel_requested"):
            self._pal_react("Yum, shaders!")
            self._ui_call(lambda: self._notify_if_away("Shaders are ready", "GTA VI should stutter less now. Have fun!"))
        elif failed:
            self._pal_react("Uh oh… T_T", good=False)
        return compiled, failed

    def precompile_shaders(self):
        if not self._find_fossilize_replay():
            messagebox.showinfo("Fossilize not found", "Precompiling needs Fossilize (fossilize-replay). "
                                "Install it with your package manager, then try again.")
            return
        files = self._pending_recordings() or self._shader_recordings()
        if not files:
            messagebox.showinfo("Nothing to precompile yet", "Play GTA VI once with recording on. Goop records the shaders the game "
                                "builds, then precompiles them before your next launch.")
            return
        token = self._begin_operation("shader precompile")
        if token is None:
            self.log("⚠️ Another task is running. Stop it before precompiling shaders.")
            return
        self._shader_cache_env()  # Read the cache size here, on the UI thread.

        def worker():
            try:
                compiled, failed = self._run_precompile(token, files)
                if token.get("cancel_requested"):
                    self.log("⏹ Shader precompiling stopped.")
                else:
                    self.log(f"✅ Precompiled {compiled} shader recording(s)" + (f", {failed} failed" if failed else "") + ".")
            except Exception as exc:
                self.log(f"❌ Shader precompiling failed: {exc}")
            finally:
                self._finish_operation(token)
        threading.Thread(target=worker, daemon=True).start()

    def clear_shader_cache(self):
        with self.operation_lock:
            busy = self.active_operation is not None
        if busy:
            messagebox.showwarning("Busy", "Close the game and wait for running tasks to finish before clearing the shader cache.")
            return
        if not messagebox.askyesno("Clear shader cache?", "Delete Goop's compiled GTA VI shaders?\n\nUse this if you see graphical glitches after "
                                   "a driver or port update. Your recordings are kept, so the next precompile rebuilds everything."):
            return
        if os.path.isdir(self.SHADER_CACHE_DIR) and os.path.commonpath([self.SHADER_CACHE_DIR, APP_ROOT]) == APP_ROOT:
            shutil.rmtree(self.SHADER_CACHE_DIR, ignore_errors=True)
        state = self._load_shader_state()
        state["replayed"] = {}
        self._save_shader_state(state)
        self.log("🧹 Shader cache cleared. Recordings will be precompiled again before the next launch.")
        self.refresh_shader_status()

    @staticmethod
    def _folder_size(path):
        total = 0
        for current, _dirs, files in os.walk(path):
            for name in files:
                try:
                    total += os.lstat(os.path.join(current, name)).st_size
                except OSError:
                    pass
        return total

    def _build_shader_card(self, view, row):
        card = self.create_card(view, None, row)
        card.grid_columnconfigure(0, weight=1)
        facts = self.fact_row(card, (("cache", "Compiled cache"), ("recordings", "Recordings"), ("last", "Last precompiled")))
        facts.grid(row=1, column=0, columnspan=3, sticky="w", padx=18, pady=(18, 8))
        self.shader_stats = facts.labels
        self.shader_status_label = ctk.CTkLabel(card, text="", text_color=TEXT_MUTED, font=(UI_FONT, 12), anchor="w", justify="left", wraplength=620)
        self.shader_status_label.grid(row=2, column=0, columnspan=3, sticky="w", padx=18, pady=(0, 10))
        self.shader_progress = ctk.CTkProgressBar(card, height=12, corner_radius=4, fg_color=SURFACE_2, progress_color=ACCENT)
        self.shader_progress.grid(row=3, column=0, columnspan=3, sticky="ew", padx=15, pady=(0, 10))
        self.shader_progress.set(0)
        self.shader_progress.grid_remove()

        options = ctk.CTkFrame(card, fg_color="transparent")
        options.grid(row=4, column=0, columnspan=3, sticky="ew", padx=18, pady=(0, 6))
        self.shader_cache_var = ctk.BooleanVar(value=True)
        self.shader_record_var = ctk.BooleanVar(value=True)
        self.shader_auto_var = ctk.BooleanVar(value=True)
        cache_row = ctk.CTkFrame(options, fg_color="transparent")
        cache_row.pack(anchor="w", pady=2)
        ctk.CTkCheckBox(cache_row, text="Keep a dedicated shader cache, up to", variable=self.shader_cache_var,
                        command=self._shader_settings_changed, fg_color=ACCENT, hover_color=ACCENT_HOVER).pack(side="left")
        self.shader_size_entry = ctk.CTkEntry(cache_row, width=52, height=28, fg_color=INPUT_BG, border_color=BORDER_COLOR, justify="center")
        self.shader_size_entry.insert(0, "10")
        self.shader_size_entry.pack(side="left", padx=6)
        self.shader_size_entry.bind("<FocusOut>", lambda _event: self.save_config())
        ctk.CTkLabel(cache_row, text="GB", text_color=TEXT_MUTED).pack(side="left")
        ctk.CTkCheckBox(options, text="Record shaders while I play (needs Fossilize)", variable=self.shader_record_var,
                        command=self._shader_settings_changed, fg_color=ACCENT, hover_color=ACCENT_HOVER).pack(anchor="w", pady=2)
        ctk.CTkCheckBox(options, text="Precompile new shaders when I press Play", variable=self.shader_auto_var,
                        command=self._shader_settings_changed, fg_color=ACCENT, hover_color=ACCENT_HOVER).pack(anchor="w", pady=2)

        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.grid(row=5, column=0, columnspan=3, sticky="ew", padx=18, pady=(10, 18))
        self.precompile_btn = ctk.CTkButton(buttons, text="Precompile now", width=150, height=36, fg_color=ACCENT, text_color=BLACK,
                                            hover_color=ACCENT_HOVER, font=(UI_FONT, 13, "bold"), command=self.precompile_shaders)
        self.precompile_btn.pack(side="left")
        ctk.CTkButton(buttons, text="Clear cache", width=110, height=36, fg_color=SURFACE_2, text_color=TEXT, hover_color=DANGER_SOFT,
                      command=self.clear_shader_cache).pack(side="left", padx=8)
        self._shader_info = {}
        self._shader_progress = None
        self._precompiling = False

    def _shader_settings_changed(self):
        self.save_config()
        self.refresh_shader_status()

    def refresh_shader_status(self):
        """Measure cache/recordings in the background, then update the card."""
        if not hasattr(self, "shader_stats"):
            return

        def worker():
            info = {
                "replay": self._find_fossilize_replay(),
                "layer": self._find_fossilize_layer(),
                "cache_bytes": self._folder_size(self.SHADER_CACHE_DIR) if os.path.isdir(self.SHADER_CACHE_DIR) else 0,
                "recordings": self._shader_recordings(),
                "pending": self._pending_recordings(),
                "last": self._load_shader_state().get("last_precompile"),
            }
            info["recording_bytes"] = sum(os.path.getsize(path) for path in info["recordings"] if os.path.exists(path))

            def done():
                self._shader_info = info
                self._shader_measured_at = time.monotonic()
                self._refresh_shader_card()
                self._refresh_dashboard_hero()
            self._ui_call(done)
        threading.Thread(target=worker, daemon=True).start()

    def _refresh_shader_card(self):
        if not hasattr(self, "shader_stats"):
            return
        info = self._shader_info or {}
        replay, layer = info.get("replay"), info.get("layer")
        recordings, pending = info.get("recordings") or [], info.get("pending") or []
        self.shader_stats["cache"].configure(text=self._human_size(info.get("cache_bytes", 0)) if info else "—")
        self.shader_stats["recordings"].configure(text=(f"{len(recordings)}" + (f" · {len(pending)} new" if pending else "")) if info else "—")
        last = info.get("last")
        try:
            last_text = datetime.fromisoformat(last).strftime("%b %d, %H:%M") if last else "Never"
        except ValueError:
            last_text = "Never"
        self.shader_stats["last"].configure(text=last_text)
        if self._shader_progress:
            index, total = self._shader_progress
            self.shader_progress.grid()
            self.shader_progress.set((index - 1) / max(1, total))
            text, color = f"Precompiling shaders… recording {index} of {total}. You can keep using Goop; Stop cancels.", ACCENT
        elif replay and layer:
            text, color = ("Ready. " + (f"{len(pending)} new recording(s) will be compiled before your next launch." if pending
                                        else "All recorded shaders are compiled." if recordings else "Shaders will be recorded the next time you play.")), SUCCESS
        elif not self.shader_cache_var.get():
            text, color = "Turned off. GTA VI uses the normal system shader cache.", TEXT_MUTED
        else:
            missing = [name for name, ok in (("the Fossilize layer", layer), ("fossilize-replay", replay)) if not ok]
            text = ("The bigger dedicated cache is active, which already reduces repeat stutter. For full precompiling, install "
                    + " and ".join(missing) + " from Valve's Fossilize project (github.com/ValveSoftware/Fossilize), then reopen this page.")
            color = WARNING
        if not self._shader_progress:
            self.shader_progress.grid_remove()
        self.shader_status_label.configure(text=text, text_color=color)
        busy = getattr(self, "_precompiling", False)
        self.precompile_btn.configure(state="disabled" if busy or not replay else "normal",
                                      text="Compiling…" if busy else "Precompile now")

    def _apply_shader_launch_env(self, env, user_env):
        """Add cache + recording settings to a launch, never overriding values you set yourself."""
        applied = {}
        if self.shader_cache_var.get():
            for key, value in self._shader_cache_env().items():
                if key not in user_env and key not in os.environ:
                    env[key] = value
                    applied[key] = value
                    if key.endswith(("_DIR", "_PATH")) and value.startswith(self.SHADER_CACHE_DIR):
                        os.makedirs(value, mode=0o700, exist_ok=True)
        if self.shader_record_var.get():
            recording = self._shader_recording_env(env)
            env.update(recording)
            applied.update(recording)
        return applied

    # ==================== VIEW: SETUP ====================
    # Sections of the Setup page: (key, group, title, caption). Groups are split by a line in the rail.
    SETUP_SECTIONS = (
        # Ordered from what everyone needs to what few people touch.
        ("game", "GAME", "Game", "Where GTA VI is installed"),
        ("port", "GAME", "Port", "The Linux version that runs it"),
        ("launch", "GAME", "Launch", "Console, Proton, Steam"),
        ("shaders", "GAME", "Shaders", "Less stutter while you play"),
        ("saves", "FILES", "Saves", "Save folder and backups"),
        ("folders", "FILES", "Folders", "Open any Goop or game folder"),
        ("look", "GOOP", "Appearance", "Colors, text style and size"),
        ("troubleshoot", "HELP", "Troubleshoot", "System checks and error help"),
        ("advanced", "HELP", "Advanced", "Build options and environment"),
    )
    SETUP_DOT_COLORS = {"ok": SUCCESS, "warn": WARNING, "bad": DANGER}
    # 12x12 pixel-art icons for the Setup rail ('#' = filled).
    SETUP_ICONS = {
        "update": ("....####....", "....####....", "....####....", "....####....", "..########..", "...######...",
                   "....####....", ".....##.....", "............", "#..........#", "#..........#", "############"),
        "game": ("............", "............", "..########..", ".##########.", "##.#####.###", "#...###.#.##",
                 "##.#####.###", "############", "####....####", "###......###", ".#........#.", "............"),
        "port": ("............", "...#....#...", "...#....#...", "...#....#...", ".##########.", ".##########.",
                 ".##########.", "..########..", "...######...", ".....##.....", ".....##.....", ".....##....."),
        "shaders": (".....#......", ".....#....#.", ".....#......", "....###.....", "...#####....", "###########.",
                    "...#####....", "....###.....", ".....#....#.", ".....#...###", ".....#....#.", "............"),
        "saves": ("##########..", "###....##.#.", "###....##.##", "###....##.##", "############", "############",
                  "#..........#", "#..........#", "#..........#", "#..........#", "############", "............"),
        "folders": ("............", "............", "####........", "#..#........", "#...#######.", "#.........#.",
                    "#.##########", "#.#.......#.", "##.......#..", "#.........#.", "##########..", "............"),
        "look": ("...######...", ".##########.", "##.##.######", "############", "#.#####...##", "######.....#",
                 "######.....#", "#.#####...##", "############", ".##########.", "...######...", "............"),
        "launch": (".....##.....", "....####....", "....####....", "...######...", "...##..##...", "...##..##...",
                   "...######...", "..########..", ".###.##.###.", ".##..##..##.", ".....##.....", "....#..#...."),
        "advanced": (".....##.....", "..#.####.#..", ".##########.", "..########..", ".####..####.", "####....####",
                     "####....####", ".####..####.", "..########..", ".##########.", "..#.####.#..", ".....##....."),
        "troubleshoot": (".......##...", "......###..#", "......###.##", "......######", ".....######.", "....#####...",
                         "...###......", "..###.......", ".###........", "###.........", "##..........", "............"),
    }

    def build_setup_view(self):
        view = ctk.CTkFrame(self.content_area, fg_color="transparent", corner_radius=0)
        self.views["🧰 Setup"] = view
        self.setup_view = view
        view.grid_columnconfigure(1, weight=1)
        view.grid_rowconfigure(0, weight=1)

        # --- Left: a slim rail of section icons; names appear on hover ---
        rail = ctk.CTkFrame(view, width=72, fg_color=CARD_BG, corner_radius=18, border_width=1, border_color=CARD_BORDER)
        rail.grid(row=0, column=0, sticky="ns", padx=(0, 24), pady=(0, 6))
        rail.grid_propagate(False)
        rail.grid_columnconfigure(0, weight=1)
        self.setup_rail = rail
        self.setup_sections = {}
        self.setup_nav = {}
        self._setup_section = None
        self._setup_states = {}
        self._setup_tip = None
        self._setup_tip_after = None
        self._setup_tip_key = None
        self._setup_tip_frames = {}
        try:
            scale = ctk.ScalingTracker.get_window_scaling(self)
        except Exception:
            scale = 1.0
        self._icon_zoom = 3 if scale >= 1.5 else 2
        row, group = 0, None
        for key, group_name, title, caption in self.SETUP_SECTIONS:
            if group is not None and group_name != group:
                ctk.CTkFrame(rail, height=2, width=28, corner_radius=1, fg_color=BORDER_COLOR).grid(row=row, column=0, pady=8)
                row += 1
            group = group_name
            item = self._setup_nav_item(rail, key)
            item["frame"].grid(row=row, column=0, pady=(14 if row == 0 else 3, 3))
            self.setup_nav[key] = item
            row += 1

        # --- Right: the selected section ---
        host = ctk.CTkFrame(view, fg_color="transparent")
        host.grid(row=0, column=1, sticky="nsew")
        host.grid_rowconfigure(1, weight=1)
        host.grid_columnconfigure(0, weight=1)

        # First-run welcome (hidden once setup is finished; see _apply_setup_mode).
        welcome = ctk.CTkFrame(host, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=_blend(CARD_BORDER, ACCENT, 0.45))
        welcome.grid(row=0, column=0, sticky="ew", padx=(0, 17), pady=(0, 16))
        welcome.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(welcome, text="Welcome to Goop", text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=17, weight="bold")).grid(row=0, column=0, sticky="w", padx=18, pady=(14, 0))
        ctk.CTkLabel(welcome, text="Goop has already looked for GTA VI and a Linux port. When Game and Port both show a green dot, you're ready to play.",
                     text_color=TEXT_MUTED, anchor="w", justify="left", wraplength=560, font=(UI_FONT, 12)).grid(row=1, column=0, sticky="w", padx=18, pady=(0, 14))
        self.finish_setup_btn = ctk.CTkButton(welcome, text="Skip for now", width=150, height=40, fg_color=SURFACE_2, text_color=TEXT,
                                              hover_color=HOVER_BG, font=(UI_FONT, 13, "bold"), command=self._finish_setup)
        self.finish_setup_btn.grid(row=0, column=1, rowspan=2, padx=18)
        self.setup_welcome = welcome
        # One scroll area shared by every section (each CTkScrollableFrame builds its
        # own canvas and scrollbar, which made this page slow to create).
        self.setup_scroll = ctk.CTkScrollableFrame(host, fg_color="transparent", corner_radius=0)
        self.setup_scroll.grid(row=1, column=0, sticky="nsew")
        self.setup_scroll.grid_columnconfigure(0, weight=1)
        for key, _group, _title, _caption in self.SETUP_SECTIONS:
            section = ctk.CTkFrame(self.setup_scroll, fg_color="transparent", corner_radius=0)
            section.grid_columnconfigure(0, weight=1)
            self.setup_sections[key] = section

        self._build_setup_game(self.setup_sections["game"])
        self._build_setup_port(self.setup_sections["port"])
        shaders = self.setup_sections["shaders"]
        self.section_header(shaders, "Shaders", "Games build shaders (small graphics programs) as you play, which causes stutter. Goop keeps and prepares them ahead of time. The defaults suit most people.")
        self._build_shader_card(shaders, 2)
        self.build_saves_view(self.setup_sections["saves"])
        self._build_setup_folders(self.setup_sections["folders"])
        self.build_compatibility_view(self.setup_sections["troubleshoot"])
        self.show_setup_section("game")

    FOLDER_LABELS = ("Game", "Port", "Game saves", "Save backups", "Mods", "Wine prefix",
                     "Shader cache", "Play sessions", "Logs", "Goop")

    def _folder_targets(self):
        """(label, path) for every folder worth opening; paths come from current settings."""
        def entry_path(entry):
            raw = entry.get().strip()
            return os.path.abspath(os.path.expanduser(raw)) if raw else ""
        mods, _problem = self._mods_dirs()
        return (  # Same order as FOLDER_LABELS.
            ("Game", entry_path(self.game_folder_entry)),
            ("Port", entry_path(self.path_entry)),
            ("Game saves", self._save_dir() or ""),
            ("Save backups", self.SAVE_BACKUP_DIR),
            ("Mods", mods or entry_path(self.mods_path_entry)),
            ("Wine prefix", entry_path(self.wineprefix_entry)),
            ("Shader cache", self.SHADER_ROOT),
            ("Play sessions", self._benchmark_history_directory()),
            ("Logs", LOG_DIR),
            ("Goop", APP_ROOT),
        )

    def _build_setup_folders(self, view):
        self.section_header(view, "Folders", "Everything Goop uses, one click away.")
        card = self.create_card(view, None, 2)
        card.grid_columnconfigure(1, weight=1)
        self.folder_rows = []
        last = len(self.FOLDER_LABELS) - 1
        for index, label in enumerate(self.FOLDER_LABELS):
            top = 14 if index == 0 else 3
            bottom = 14 if index == last else 3
            ctk.CTkLabel(card, text=label, text_color=TEXT, anchor="w", width=110,
                         font=(UI_FONT, 13, "bold")).grid(row=index + 1, column=0, sticky="w", padx=(18, 8), pady=(top, bottom))
            path_label = ctk.CTkLabel(card, text="", text_color=TEXT_MUTED, anchor="w", font=(UI_FONT, 12))
            path_label.grid(row=index + 1, column=1, sticky="ew", pady=(top, bottom))
            button = ctk.CTkButton(card, text="Open", width=76, height=30, fg_color=SURFACE_2, text_color=TEXT,
                                   hover_color=HOVER_BG, font=(UI_FONT, 12, "bold"))
            button.grid(row=index + 1, column=2, padx=18, pady=(top, bottom))
            self.folder_rows.append((path_label, button))

    def _refresh_folder_rows(self):
        if not hasattr(self, "folder_rows"):
            return
        home = os.path.expanduser("~")
        for (label, path), (path_label, button) in zip(self._folder_targets(), self.folder_rows):
            exists = bool(path) and os.path.isdir(path)
            shown = ("~" + path[len(home):]) if path.startswith(home + os.sep) else path
            if len(shown) > 70:
                shown = shown[:30] + "…" + shown[-39:]
            path_label.configure(text=shown if exists else (f"{shown} (not created yet)" if path else "Not set"),
                                 text_color=TEXT_MUTED if exists else TEXT_FAINT)
            button.configure(state="normal" if exists else "disabled",
                             command=(lambda p=path: self._open_with_desktop(p)))

    def _pixel_icon(self, key, color):
        """A rail icon as a Tk image, drawn from SETUP_ICONS (no image files or Pillow needed)."""
        pattern = self.SETUP_ICONS[key]
        image = tkinter.PhotoImage(width=len(pattern[0]), height=len(pattern))
        for y, line in enumerate(pattern):
            for x, char in enumerate(line):
                if char == "#":
                    image.put(color, (x, y))
        return image.zoom(self._icon_zoom)

    def _setup_nav_item(self, parent, key):
        """One rail button: pixel icon, active marker and status dot. Hover shows its name."""
        frame = ctk.CTkFrame(parent, width=50, height=50, fg_color="transparent", corner_radius=12)
        frame.grid_propagate(False)
        icons = {"idle": self._pixel_icon(key, TEXT_FAINT), "hover": self._pixel_icon(key, TEXT),
                 "active": self._pixel_icon(key, ACCENT)}
        icon = tkinter.Label(frame, image=icons["idle"], bg=CARD_BG, bd=0, highlightthickness=0)
        icon.place(relx=0.5, rely=0.5, anchor="center")
        bar = ctk.CTkFrame(parent, width=3, height=22, corner_radius=2, fg_color=ACCENT)
        dot = tkinter.Label(frame, text="", bg=CARD_BG, fg=TEXT_FAINT, bd=0, font=(UI_FONT, 7))
        dot.place(relx=1.0, x=-5, y=4, anchor="ne")
        item = {"frame": frame, "icon": icon, "icons": icons, "bar": bar, "dot": dot}

        def paint(state):
            bg = SURFACE_2 if state in ("active", "hover") else CARD_BG
            frame.configure(fg_color=bg if state != "idle" else "transparent")
            icon.configure(image=icons[state], bg=bg)
            dot.configure(bg=bg)

        item["paint"] = paint

        def on_enter(_event):
            if self._setup_section != key:
                paint("hover")
            self._show_setup_tip(key, frame)

        def on_leave(_event):
            # <Leave> also fires when moving onto the icon inside the button; ignore that.
            pointer = frame.winfo_containing(frame.winfo_pointerx(), frame.winfo_pointery())
            if pointer is not None and str(pointer).startswith(str(frame)):
                return
            if self._setup_section != key:
                paint("idle")
            self._hide_setup_tip()

        for widget in (frame, icon, dot):
            widget.bind("<Button-1>", lambda _event: self.switch_view("🧰 Setup", section=key))
            widget.bind("<Enter>", on_enter)
            widget.bind("<Leave>", on_leave)
            widget.configure(cursor="hand2")
        return item

    # ---------- Pixel-reveal hover labels for the Setup rail ----------
    def _bg_color_at(self, root_x, root_y):
        """The colour Goop paints at a screen point (the nearest non-transparent
        customtkinter widget there), so floating art can blend into it."""
        widget = self.winfo_containing(root_x, root_y)
        while widget is not None and widget is not self:
            if isinstance(widget, ctk.CTkBaseClass):
                try:
                    color = widget.cget("fg_color")
                except Exception:
                    color = None
                if isinstance(color, (list, tuple)):
                    color = color[-1]
                if isinstance(color, str) and color.startswith("#"):
                    return color
            widget = widget.master
        return BLACK

    def _setup_tip_images(self, key, backdrop=None):
        """Frames for the hover label: blocky first, then sharper, then crisp.
        `backdrop(width, height)` returns the colours behind its four corners
        (top-left, top-right, bottom-left, bottom-right) so the rounded slime shape
        blends in. Drawn with Pillow; returns None if Pillow can't render text."""
        frames = None
        try:
            import base64
            import io
            from PIL import Image, ImageDraw, ImageFont
            scale = self._icon_zoom / 2

            def font_file(bold):
                style = ":bold" if bold else ""
                return subprocess.run(["fc-match", "-f", "%{file}", f"{UI_FONT}{style}"], capture_output=True,
                                      text=True, timeout=3).stdout.strip()

            if not hasattr(self, "_tip_fonts"):
                self._tip_fonts = (ImageFont.truetype(font_file(True), round(14 * scale)),
                                   ImageFont.truetype(font_file(False), round(11 * scale)))
            title_font, caption_font = self._tip_fonts
            title = next(t for k, _g, t, _c in self.SETUP_SECTIONS if k == key)
            caption = next(c for k, _g, _t, c in self.SETUP_SECTIONS if k == key)
            pad = round(12 * scale)
            title_box = title_font.getbbox(title)
            caption_box = caption_font.getbbox(caption)
            pad_x = pad + round(8 * scale)  # clear of the blob's rounded ends
            width = max(title_box[2], caption_box[2]) + pad_x * 2
            gap = round(4 * scale)
            height = pad + title_box[3] + gap + caption_box[3] + pad - round(2 * scale)
            # A pixel-art box: notched corners and an accent bar; the text sits on top.
            samples = backdrop(width, height) if backdrop else ((BLACK,),)
            cache_key = (key, samples)
            if cache_key in self._setup_tip_frames:
                return self._setup_tip_frames[cache_key]
            grid = Image.new("RGBA", (len(samples[0]), len(samples)))
            grid.putdata([_rgb(color) for row in samples for color in row])
            img = grid.resize((width, height), Image.NEAREST)
            box = ImageDraw.Draw(img)
            notch = round(3 * scale)
            box.polygon([(notch, 0), (width - 1 - notch, 0), (width - 1, notch), (width - 1, height - 1 - notch),
                         (width - 1 - notch, height - 1), (notch, height - 1), (0, height - 1 - notch), (0, notch)],
                        fill=SURFACE_2, outline=BORDER_COLOR)
            box.rectangle([0, notch, round(2 * scale), height - 1 - notch], fill=ACCENT)
            draw = ImageDraw.Draw(img)
            draw.text((pad_x, pad - title_box[1] // 2), title, font=title_font, fill=TEXT)
            draw.text((pad_x, pad + title_box[3] + gap - caption_box[1] // 2), caption, font=caption_font, fill=TEXT_MUTED)
            frames = []
            for block in (10, 7, 5, 3, 2, 1):
                block = max(1, round(block * scale))
                small = img.resize((max(1, img.width // block), max(1, img.height // block)), Image.BOX) if block > 1 else img
                frame = small.resize(img.size, Image.NEAREST) if block > 1 else img
                buffer = io.BytesIO()
                frame.save(buffer, format="PNG")
                frames.append(tkinter.PhotoImage(data=base64.b64encode(buffer.getvalue()).decode("ascii"), format="png"))
            self._setup_tip_frames[cache_key] = frames
        except Exception:
            frames = None
        return frames

    def _show_setup_tip(self, key, anchor):
        if self._setup_tip_key == key:
            return  # already showing (the pointer just moved onto the icon inside the button)
        self._hide_setup_tip()
        self._setup_tip_key = key
        view = self.setup_view
        view.update_idletasks()  # positions below need the finished layout
        if self._setup_tip is None:
            self._setup_tip = tkinter.Label(view, bd=0, highlightthickness=0, bg=BLACK, fg=TEXT,
                                            font=_pixel_font((UI_FONT, 12, "bold")), padx=10, pady=6)
        tip = self._setup_tip
        x = self.setup_rail.winfo_rootx() - view.winfo_rootx() + self.setup_rail.winfo_width() + 10
        y = anchor.winfo_rooty() - view.winfo_rooty() + anchor.winfo_height() // 2

        def backdrop(width, height):
            """Colours behind the label, sampled every few pixels (rows of colours)."""
            left, top = view.winfo_rootx() + x, view.winfo_rooty() + y - height // 2
            step = 4
            return tuple(tuple(self._bg_color_at(left + px, top + py) for px in range(step // 2, width, step))
                         for py in range(step // 2, height, step))

        frames = self._setup_tip_images(key, backdrop)
        if not frames:
            title = next(t for k, _g, t, _c in self.SETUP_SECTIONS if k == key)
            tip.configure(image="", text=title, bg=SURFACE_2)
            tip.place(x=x, y=y, anchor="w")
            tip.lift()
            return
        tip.configure(text="", image=frames[0], bg=BLACK)
        tip.place(x=x, y=y, anchor="w")
        tip.lift()

        def step(index):
            if index >= len(frames):
                self._setup_tip_after = None
                return
            tip.configure(image=frames[index])
            self._setup_tip_after = self.after(38, lambda: step(index + 1))

        self._setup_tip_after = self.after(38, lambda: step(1))

    def _hide_setup_tip(self):
        self._setup_tip_key = None
        if self._setup_tip_after is not None:
            self.after_cancel(self._setup_tip_after)
            self._setup_tip_after = None
        if self._setup_tip is not None:
            self._setup_tip.place_forget()

    def show_setup_section(self, key):
        if key not in self.setup_sections:
            key = "game"
        changed = key != self._setup_section
        self._setup_section = key
        if changed:
            self._hide_setup_tip()
            try:
                self.setup_scroll._parent_canvas.yview_moveto(0)  # start each section at the top
            except Exception:
                pass
        for name, section in self.setup_sections.items():
            item = self.setup_nav[name]
            if name == key:
                section.grid(row=0, column=0, sticky="nsew")
                item["paint"]("active")
                item["bar"].place(in_=item["frame"], x=-10, rely=0.5, anchor="w")
            else:
                section.grid_forget()
                item["paint"]("idle")
                item["bar"].place_forget()
        if not changed:
            return
        if key == "saves" and hasattr(self, "saves_list"):
            self.refresh_saves()
        elif key == "troubleshoot" and hasattr(self, "diag_grid") and not self._diag_has_run:
            self.run_compatibility_check()
        elif key == "shaders" and hasattr(self, "shader_stats"):
            self.refresh_shader_status()
        elif key == "folders":
            self._refresh_folder_rows()

    def _set_setup_state(self, key, state):
        """Colour a rail status dot: ok, warn, bad or None (no dot)."""
        if self._setup_states.get(key) == state or key not in getattr(self, "setup_nav", {}):
            return
        self._setup_states[key] = state
        color = self.SETUP_DOT_COLORS.get(state)
        self.setup_nav[key]["dot"].configure(text="●" if color else "", fg=color or TEXT_FAINT)
        essentials_ok = self._setup_states.get("game") == "ok" and self._setup_states.get("port") == "ok"
        if hasattr(self, "finish_setup_btn"):
            self.finish_setup_btn.configure(
                text="Start playing  →" if essentials_ok else "Skip for now",
                fg_color=ACCENT if essentials_ok else SURFACE_2, hover_color=ACCENT_HOVER if essentials_ok else HOVER_BG,
                text_color=BLACK if essentials_ok else TEXT)
        setup_btn = self.nav_buttons.get("🧰 Setup")
        if setup_btn is not None:
            setup_btn.configure(border_color=CARD_BORDER if essentials_ok else _blend(CARD_BORDER, WARNING, 0.6))

    def _apply_setup_mode(self):
        """First run: the button says Setup and the welcome card shows. Afterwards it's Settings."""
        self.nav_buttons["🧰 Setup"].configure(text="Settings" if self.setup_complete else "Setup")
        if self.setup_complete:
            self.setup_welcome.grid_remove()
        else:
            self.setup_welcome.grid()

    def _finish_setup(self, open_play=True):
        if not self.setup_complete:
            self.setup_complete = True
            self.save_config()
            self._apply_setup_mode()
            self.log("✅ Setup finished. Everything here stays available under Settings.")
        if open_play:
            self.switch_view("🏠 Dashboard")

    def section_header(self, view, title, subtitle, row=0):
        """Title, description and a right-aligned actions frame for a Setup section."""
        header = ctk.CTkFrame(view, fg_color="transparent")
        header.grid(row=row, column=0, sticky="ew", pady=(2, 18))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text=title, text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=24, weight="bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(header, text=subtitle, text_color=TEXT_MUTED, anchor="w", justify="left", wraplength=640,
                     font=(UI_FONT, 13)).grid(row=1, column=0, sticky="w", pady=(3, 0))
        # Tiny until buttons are added (an empty CTkFrame is 200px tall).
        actions = ctk.CTkFrame(header, fg_color="transparent", width=1, height=1)
        actions.grid(row=0, column=1, rowspan=2, sticky="e", padx=(16, 0))
        return actions

    def _build_setup_game(self, view):
        actions = self.section_header(view, "Game", "Where GTA VI is installed. Goop finds it automatically; use Browse only if it was missed.")
        self.find_game_btn = ctk.CTkButton(actions, text="Find automatically", width=150, height=40, fg_color=ACCENT, text_color=BLACK,
                                           hover_color=ACCENT_HOVER, font=(UI_FONT, 13, "bold"), command=lambda: self.find_game_install(auto=False))
        self.find_game_btn.pack(side="left")

        card1 = self.create_card(view, None, 2)
        card1.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(card1, text="Game folder", text_color=TEXT_MUTED).grid(row=1, column=0, padx=(18, 12), pady=(18, 8), sticky="w")
        self.game_folder_entry = ctk.CTkEntry(card1, placeholder_text="Select your game folder…", fg_color=INPUT_BG, border_color=BORDER_COLOR, height=38)
        self.game_folder_entry.grid(row=1, column=1, padx=(0, 10), pady=(18, 8), sticky="ew")
        ctk.CTkButton(card1, text="Browse", width=96, height=38, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.browse_game_folder).grid(row=1, column=2, padx=(0, 18), pady=(18, 8), sticky="e")

        ctk.CTkLabel(card1, text="Game executable", text_color=TEXT_MUTED).grid(row=2, column=0, padx=(18, 12), pady=8, sticky="w")
        self.game_exe_entry = ctk.CTkEntry(card1, placeholder_text="Select game_scarlett_master.exe…", fg_color=INPUT_BG, border_color=BORDER_COLOR, height=38)
        self.game_exe_entry.grid(row=2, column=1, padx=(0, 10), pady=8, sticky="ew")
        ctk.CTkButton(card1, text="Browse", width=96, height=38, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.browse_game_exe).grid(row=2, column=2, padx=(0, 18), pady=8, sticky="e")

        self.game_status = ctk.CTkLabel(card1, text="Not selected yet", text_color=DANGER, font=(UI_FONT, 12), wraplength=640, justify="left")
        self.game_status.grid(row=3, column=0, columnspan=3, padx=18, pady=(2, 16), sticky="w")

    def _build_setup_port(self, view):
        actions = self.section_header(view, "Port", "GTA VI is a Windows game. A port is a community project that runs it on Linux. Pick one and Goop installs it for you.")
        self.auto_setup_btn = ctk.CTkButton(actions, text="Set up", width=130, height=40, fg_color=ACCENT, text_color=BLACK,
                                            font=(UI_FONT, 13, "bold"), hover_color=ACCENT_HOVER, command=self.auto_setup_selected_port)
        self.auto_setup_btn.pack(side="left")

        card2 = self.create_card(view, None, 2)
        card2.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(card2, text="Port", text_color=TEXT_MUTED).grid(row=1, column=0, padx=(18, 12), pady=(18, 8), sticky="w")
        self.preset_var = ctk.StringVar(value="LarpCity (Linux)")
        self.preset_menu = ctk.CTkOptionMenu(card2, values=list(PRESETS.keys()), variable=self.preset_var, command=self.on_preset_change, fg_color=INPUT_BG, button_color=SURFACE_2, height=38)
        self.preset_menu.grid(row=1, column=1, padx=(0, 18), pady=(18, 8), sticky="ew")

        self.release_channel_label = ctk.CTkLabel(card2, text="Release", text_color=TEXT_MUTED)
        self.release_channel_label.grid(row=2, column=0, padx=(18, 12), pady=8, sticky="w")
        self.release_channel_var = ctk.StringVar(value="Stable (recommended)")
        self.release_channel_menu = ctk.CTkOptionMenu(
            card2, values=["Stable (recommended)", "Latest Linux test (experimental)"],
            variable=self.release_channel_var, fg_color=INPUT_BG, button_color=SURFACE_2, height=38
        )
        self.release_channel_menu.grid(row=2, column=1, padx=(0, 18), pady=8, sticky="ew")

        self.custom_url_entry = ctk.CTkEntry(card2, placeholder_text="Paste a Git repository URL (https://…)", fg_color=INPUT_BG, border_color=BORDER_COLOR, height=38)
        self.custom_url_entry.grid(row=2, column=0, columnspan=2, padx=15, pady=8, sticky="ew")
        self.custom_url_entry.grid_remove()

        self.runner_status = ctk.CTkLabel(card2, text="Choose a port, then click the button above. Goop downloads it and sets it up for you.", text_color=TEXT_MUTED, font=(UI_FONT, 12), wraplength=640, justify="left")
        self.runner_status.grid(row=3, column=0, columnspan=2, padx=18, pady=(4, 16), sticky="w")

        # Advanced options stay folded away; Auto Setup fills them in.
        self.port_advanced_btn = ctk.CTkButton(view, text="Advanced options  ▸", width=10, height=30, fg_color="transparent",
                                               hover_color=HOVER_BG, text_color=TEXT_FAINT, font=(UI_FONT, 12),
                                               command=self._toggle_port_advanced)
        self.port_advanced_btn.grid(row=3, column=0, sticky="w", pady=(0, 8))
        advanced = self.create_card(view, None, 4)
        self.port_advanced_card = advanced
        advanced.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(advanced, text="Launch file", text_color=TEXT_MUTED).grid(row=1, column=0, padx=(18, 12), pady=(18, 8), sticky="w")
        self.launch_file_entry = ctk.CTkEntry(advanced, placeholder_text="Filled in automatically for supported ports", fg_color=INPUT_BG, border_color=BORDER_COLOR, height=38)
        self.launch_file_entry.grid(row=1, column=1, padx=(0, 10), pady=(18, 8), sticky="ew")
        ctk.CTkButton(advanced, text="Browse", width=96, height=38, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.browse_runner_file).grid(row=1, column=2, padx=(0, 18), pady=(18, 8), sticky="e")

        ctk.CTkLabel(advanced, text="Arguments", text_color=TEXT_MUTED).grid(row=2, column=0, padx=(18, 12), pady=8, sticky="w")
        self.runner_args_entry = ctk.CTkEntry(advanced, placeholder_text='Usually filled automatically. Advanced override: {game_exe}, {runner_binary}', fg_color=INPUT_BG, border_color=BORDER_COLOR, height=38)
        self.runner_args_entry.grid(row=2, column=1, columnspan=2, padx=(0, 18), pady=8, sticky="ew")

        # Hidden for LarpCity, whose installer does everything (see on_preset_change).
        self.manual_steps_label = ctk.CTkLabel(advanced, text="Manual steps", text_color=TEXT_MUTED)
        self.manual_steps_label.grid(row=3, column=0, padx=(18, 12), pady=(8, 16), sticky="w")
        manual = self.manual_steps_frame = ctk.CTkFrame(advanced, fg_color="transparent")
        manual.grid(row=3, column=1, columnspan=2, sticky="w", pady=(8, 16))
        self.install_runner_btn = ctk.CTkButton(manual, text="Download / Update", width=130, height=36, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.install_runner)
        self.install_runner_btn.grid(row=0, column=0)
        self.build_runner_btn = ctk.CTkButton(manual, text="Build", width=86, height=36, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.build_runner)
        self.build_runner_btn.grid(row=0, column=1, padx=(8, 0))
        advanced.grid_remove()

    def _toggle_port_advanced(self):
        if self.port_advanced_card.winfo_manager():
            self.port_advanced_card.grid_remove()
            self.port_advanced_btn.configure(text="Advanced options  ▸")
        else:
            self.port_advanced_card.grid()
            self.port_advanced_btn.configure(text="Advanced options  ▾")

    # ---------- Automatic game & port detection ----------
    GAME_EXE_NAME = "game_scarlett_master.exe"
    GAME_SCAN_SECONDS = 45
    GAME_SCAN_SKIP_DIRS = frozenset({
        "node_modules", ".git", "__pycache__", "shadercache", "proc", "sys", "dev", ".cache", ".Trash",
        "Trash", "snap", "flatpak", "lost+found", "dosdevices",
    })

    @classmethod
    def _game_search_roots(cls):
        """Likely places first: game libraries, Wine/Proton prefixes, then other drives."""
        home = os.path.expanduser("~")
        user = os.path.basename(home)
        roots = [
            (os.path.join(home, "Games"), 9),
            (os.path.join(home, ".wine"), 7),
            (os.path.join(home, ".local/share/Steam/steamapps/common"), 4),
            (os.path.join(home, ".steam/steam/steamapps/common"), 4),
            (os.path.join(home, ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"), 4),
            (os.path.join(home, ".local/share/bottles/bottles"), 8),
            (os.path.join(home, ".var/app/com.usebottles.bottles/data/bottles/bottles"), 8),
            (os.path.join(home, ".var/app/com.heroicgameslauncher.hgl/config/heroic"), 6),
            (os.path.join(home, ".config/heroic"), 6),
            (os.path.join(home, ".local/share/lutris"), 7),
            (os.path.join(home, ".local/share/larp"), 8),
            (os.path.join(home, ".local/share/GoopLauncher/prefixes"), 8),
            (os.path.join(APP_ROOT, "prefixes"), 8),
        ]
        # Extra Steam libraries (other drives) from Steam's own list.
        for vdf in (os.path.join(home, ".local/share/Steam/steamapps/libraryfolders.vdf"),
                    os.path.join(home, ".steam/steam/steamapps/libraryfolders.vdf")):
            try:
                with open(vdf, encoding="utf-8", errors="replace") as handle:
                    for library in re.findall(r'"path"\s+"([^"]+)"', handle.read()):
                        roots.append((os.path.join(library.replace("\\\\", "/"), "steamapps", "common"), 4))
            except OSError:
                pass
        for mount_root in (f"/run/media/{user}", f"/media/{user}", "/mnt"):
            for mount in sorted(glob.glob(os.path.join(mount_root, "*"))):
                roots.append((mount, 7))
        roots.append((home, 7))  # Last resort: the rest of the home folder.
        seen, result = set(), []
        for root, depth in roots:
            root = os.path.abspath(root)
            if root not in seen and os.path.isdir(root):
                seen.add(root)
                result.append((root, depth))
        return result

    @classmethod
    def _scan_for_game_executables(cls, deadline, roots=None):
        """Find game_scarlett_master.exe files. Bounded by depth, skipped folders and time."""
        found, visited = [], set()
        target = cls.GAME_EXE_NAME.casefold()
        for root, max_depth in (roots or cls._game_search_roots()):
            stack = [(root, 0)]
            while stack:
                if time.monotonic() > deadline:
                    return found, False
                current, depth = stack.pop()
                try:
                    real = os.path.realpath(current)
                    if real in visited:
                        continue
                    visited.add(real)
                    with os.scandir(current) as entries:
                        children = []
                        for entry in entries:
                            name = entry.name
                            try:
                                if entry.is_file(follow_symlinks=False):
                                    if name.casefold() == target:
                                        found.append(entry.path)
                                elif entry.is_dir(follow_symlinks=False) and depth < max_depth:
                                    lower = name.casefold()
                                    if name in cls.GAME_SCAN_SKIP_DIRS:
                                        continue
                                    if lower == "windows" and os.path.basename(current).casefold() == "drive_c":
                                        continue  # The Windows system folder inside a prefix is huge and never has the game.
                                    if name.startswith(".") and current == os.path.expanduser("~") and root == current:
                                        continue  # Hidden home folders were covered by the targeted roots above.
                                    children.append((entry.path, depth + 1))
                            except OSError:
                                continue
                        stack.extend(children)
                except OSError:
                    continue
        return found, True

    @staticmethod
    def _game_folder_for_exe(exe):
        """The install folder for an exe: …/Grand Theft Auto VI for …/Grand Theft Auto VI/game/exe."""
        folder = os.path.dirname(exe)
        if os.path.basename(folder).casefold() in {"game", "bin", "x64", "binaries"}:
            folder = os.path.dirname(folder)
        return folder

    @staticmethod
    def _rank_game_exe(path):
        lower = path.casefold()
        score = 0
        if "grand theft auto vi" in lower or "gta vi" in lower or "gta6" in lower or "gta 6" in lower:
            score += 4
        if "/program files" in lower:
            score += 2
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        if size < 1024 * 1024:
            score -= 10  # Real game executables are large; tiny files are stubs or leftovers.
        try:
            modified = os.path.getmtime(path)
        except OSError:
            modified = 0
        return (score, modified)

    def find_game_install(self, auto=True):
        """Search for GTA VI in the background and fill in the game folder and exe."""
        if getattr(self, "_game_scan_running", False):
            return
        self._game_scan_running = True
        self.game_status.configure(text="🔎 Searching for GTA VI…", text_color=TEXT_MUTED)
        self.find_game_btn.configure(state="disabled", text="Searching…")
        if not auto:
            self.log("🔎 Searching for GTA VI…")

        def worker():
            started = time.monotonic()
            try:
                found, complete = self._scan_for_game_executables(started + self.GAME_SCAN_SECONDS)
            except Exception as exc:
                found, complete = [], False
                self.log(f"⚠️ Game search failed: {exc}")
            found = sorted(dict.fromkeys(found), key=self._rank_game_exe, reverse=True)

            def done():
                self._game_scan_running = False
                self.find_game_btn.configure(state="normal", text="Find automatically")
                if found:
                    exe = found[0]
                    folder = self._game_folder_for_exe(exe)
                    self.game_folder_entry.delete(0, "end")
                    self.game_folder_entry.insert(0, folder)
                    self.game_exe_entry.delete(0, "end")
                    self.game_exe_entry.insert(0, exe)
                    self.detected_exe = exe
                    self.game_status.configure(text=f"✅ Found GTA VI automatically ({time.monotonic() - started:.0f}s)", text_color=SUCCESS)
                    self.log(f"✨ Found GTA VI: {exe}")
                    for other in found[1:4]:
                        self.log(f"   Another copy was found too: {other} (use Browse to pick it instead)")
                    self.save_config()
                else:
                    reason = "" if complete else " before the time limit"
                    self.game_status.configure(
                        text=f"⚠️ Couldn't find GTA VI automatically{reason}. Click Browse and pick your GTA VI folder.",
                        text_color=WARNING,
                    )
                    self.log(f"ℹ️ GTA VI wasn't found automatically{reason}. Open Settings → Game and click Browse to choose it.")
                self._refresh_dashboard_hero()
            self._ui_call(done)
        threading.Thread(target=worker, daemon=True).start()

    def _auto_detect_setup(self):
        """At startup: find the game if it isn't set (or moved), and reuse an existing port install."""
        exe = os.path.expanduser(self.game_exe_entry.get().strip())
        if not (exe and os.path.isfile(exe) and os.path.basename(exe).casefold() == self.GAME_EXE_NAME):
            folder = os.path.expanduser(self.game_folder_entry.get().strip())
            quick = self._find_gta_executable(folder) if folder else ""
            if quick:
                self.game_folder_entry.delete(0, "end")
                self.game_folder_entry.insert(0, self._game_folder_for_exe(quick))
                self.game_exe_entry.delete(0, "end")
                self.game_exe_entry.insert(0, quick)
                self.detected_exe = quick
                self.game_status.configure(text="✅ GTA VI game executable selected", text_color=SUCCESS)
                self.save_config()
            else:
                self.find_game_install(auto=True)
        launch = os.path.expanduser(self.launch_file_entry.get().strip())
        if self.preset_var.get() == "LarpCity (Linux)" and not (launch and os.path.isfile(launch)):
            installs = [path for path in glob.glob(os.path.join(PORTS_DIR, "LarpCity", "*")) if os.path.isdir(path) and not os.path.basename(path).startswith(".")]
            installs.sort(key=lambda path: _natural_key(os.path.basename(path)), reverse=True)
            for install in installs:
                entry = self._find_larp_linux_entry(install)
                if entry:
                    console_arg = "series-x" if self.console_var.get() == "Series X" else "series-s"
                    self.path_entry.delete(0, "end")
                    self.path_entry.insert(0, install)
                    self.launch_file_entry.delete(0, "end")
                    self.launch_file_entry.insert(0, entry)
                    if not self.runner_args_entry.get().strip():
                        self.runner_args_entry.insert(0, f'"{{game_exe}}" -- --console {console_arg}')
                    if self.launch_mode_var.get() == "Auto":
                        self.launch_mode_var.set("Script")
                    self.runner_status.configure(text=f"✅ Using your existing LarpCity install ({os.path.basename(install)})", text_color=SUCCESS)
                    self.log(f"✨ Reusing installed LarpCity {os.path.basename(install)}: {entry}")
                    self.save_config()
                    break

    # ---------- Play page banner: pixel-art slime dripping down (animated) ----------
    BAYER_4 = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
    HERO_FRAME_MS = 50   # 20 frames a second, like the slime ceiling; paused while the Play page isn't showing
    PAL_DOZE_SECONDS = 180

    def _note_input(self, _event=None):
        self._last_input = time.monotonic()
        if self._dozing:
            self._dozing = False
            self._pal_react("Oh! You're back.")
            if self._hero_anim_after is not None:  # back to full speed right away
                self.after_cancel(self._hero_anim_after)
                self._hero_anim_after = None
                self._resume_animations()

    def _schedule_hero_art(self):
        """Rebuild the banner shortly after the last resize."""
        if self._hero_art_after is not None:
            self.after_cancel(self._hero_art_after)
        self._hero_art_after = self.after(120, self._draw_hero_art)

    PLAY_BANNER_MAX, PLAY_BANNER_MIN = 230, 160

    def _fit_play_banner(self):
        """Banner height for this window: full size when there's room, shorter on small screens."""
        canvas = getattr(self, "hero_art", None)
        if canvas is None:
            return
        scale = self.play_left._get_widget_scaling()
        # About 500 (unscaled) px go to the top bar, tiles and log below the banner.
        height = max(self.PLAY_BANNER_MIN, min(self.PLAY_BANNER_MAX, int(self.winfo_height() - 500 * scale)))
        if int(canvas.cget("height")) != height:
            canvas.configure(height=height)
        if getattr(self, "_current_view", None) == "🏠 Dashboard":
            self.content_area.grid_configure(pady=(10 if height >= 200 else 2, 8))

    def _draw_hero_art(self):
        """Set up the slime scene for the banner's size and start animating it."""
        self._hero_art_after = None
        canvas = getattr(self, "hero_art", None)
        if canvas is None:
            return
        width, height = max(300, canvas.winfo_width()), max(self.PLAY_BANNER_MIN, canvas.winfo_height())
        cell = _slime_bar_cell(width)
        cols, rows = -(-width // cell), -(-height // cell)
        canvas.delete("all")
        if Image is None:
            self._goo = None
            canvas.create_rectangle(0, 0, width, height, fill=HERO_BG, outline="")
        else:
            self._goo = SlimeBanner(cols, rows, ACCENT, BLACK, HERO_BG)
            self._goo_cell = cell
            self._hero_img_item = canvas.create_image(0, 0, anchor="nw")
        self._draw_banner_text()
        if self._goo is not None:
            try:
                self._render_hero_frame()
            except Exception:
                pass
        self._resume_animations()

    def _hero_tick(self):
        self._hero_anim_after = None
        goo = getattr(self, "_goo", None)
        if goo is None or self.closing:
            return
        if not self._in_view("🏠 Dashboard"):
            return  # stopped; _resume_animations starts it again
        # Dozing: one 10 fps tick every 300 ms, so a third of the speed at ~3 fps (nobody's watching).
        dt = 1.0 if self._dozing else ANIM_DT
        try:
            goo.step(dt)
            self._render_hero_frame()
            if isinstance(self.hero_play_btn, GooButton):
                self.hero_play_btn.step(dt=dt)
                self.hero_play_btn.render()
            if getattr(self, "goo_pal", None) is not None:
                if (not self._dozing and self.goo_pal.mood == "idle"
                        and time.monotonic() - self._last_input > self.PAL_DOZE_SECONDS):
                    self._dozing = True
                    self._refresh_dashboard_hero()
                self.goo_pal.step(dt)
                self.goo_pal.render()
                self._pal_chatter()
        except Exception:
            pass  # one bad frame must never stop the animation for good
        # While the buddy dozes nobody is watching, so a third of the frame rate is plenty.
        self._hero_anim_after = self.after(self.HERO_FRAME_MS * (6 if self._dozing else 1), self._hero_tick)

    def _render_hero_frame(self):
        frame = self._goo.render()
        _blit(self.hero_art, self._hero_img_item, frame, self._goo_cell)

    def _draw_banner_text(self):
        canvas = self.hero_art
        canvas.delete("banner_text")
        title, status, color = self._banner_text
        height = max(self.PLAY_BANNER_MIN, canvas.winfo_height())
        x = 28  # lines up with the page content below the banner
        lift = 0 if height >= 200 else 16  # a short banner moves its text down, closer to the tiles
        height += lift
        canvas.create_text(x + 2, height - 64, text=title, anchor="sw", fill=BLACK, tags="banner_text",
                           font=_pixel_font((UI_FONT, 30, "bold")))
        canvas.create_text(x, height - 66, text=title, anchor="sw", fill=TEXT, tags="banner_text",
                           font=_pixel_font((UI_FONT, 30, "bold")))
        canvas.create_text(x, height - 30, text=status, anchor="sw", fill=color, tags="banner_text",
                           font=_pixel_font((UI_FONT, 14)))

    def _set_banner_status(self, status, color):
        text = ("Grand Theft Auto VI", status, color)
        if text != self._banner_text:
            self._banner_text = text
            self._draw_banner_text()

    def _hero_primary_action(self):
        """Play when everything is ready; otherwise take the player to Setup."""
        if self.hero_play_btn.cget("text").endswith("Finish setup"):
            # Open the first section that still needs attention.
            states = getattr(self, "_setup_states", {})
            first = next((key for key in ("game", "port") if states.get(key) != "ok"), "game")
            self.switch_view("🧰 Setup", section=first)
        else:
            self._finish_setup(open_play=False)  # pressing Play also ends first-run setup
            self.run_runner()

    def _set_chip(self, key, text, tone):
        """Record a readiness tone (used by Setup's status dots) and update its label if shown."""
        self._chip_tones[key] = tone
        label = self.hero_chips.get(key)
        if label is None:
            return
        color = {"ok": SUCCESS, "warn": WARNING, "bad": DANGER}.get(tone, TEXT_FAINT)
        if label.cget("text") != text:
            label.configure(text=text, text_color=TEXT if tone != "bad" else DANGER)
        if self._chip_dots[key].cget("text_color") != color:
            self._chip_dots[key].configure(text_color=color)

    def _refresh_dashboard_hero(self):
        """Update the hero banner, readiness chips and quick stats (cheap; runs each second)."""
        if not hasattr(self, "hero_play_btn"):
            return
        game_exe = os.path.expanduser(self.game_exe_entry.get().strip() or self.detected_exe)
        game_ok = bool(game_exe) and os.path.isfile(game_exe) and os.path.basename(game_exe).lower() == "game_scarlett_master.exe"
        runner = os.path.expanduser(self.launch_file_entry.get().strip())
        runner_ok = bool(runner) and os.path.isfile(runner)
        port = self.preset_var.get()
        proton = self.proton_var.get() if hasattr(self, "proton_var") else "UMU default"

        scanning = getattr(self, "_game_scan_running", False)
        if scanning and not game_ok:
            self._set_chip("game", "Searching…", "neutral")
        else:
            self._set_chip("game", "Found" if game_ok else "Not found", "ok" if game_ok else "bad")
        self._set_chip("port", port if runner_ok else f"{port} (not installed)", "ok" if runner_ok else "warn")
        self._set_chip("proton", os.path.basename(proton.rstrip("/")) if proton and proton != "UMU default" else "UMU default", "neutral")
        shader_info = getattr(self, "_shader_info", {}) or {}
        if getattr(self, "_precompiling", False):
            self._set_chip("shaders", "Compiling…", "warn")
        elif shader_info.get("pending") and shader_info.get("replay"):
            self._set_chip("shaders", f"{len(shader_info['pending'])} to precompile", "warn")
        elif shader_info.get("replay") and shader_info.get("recordings"):
            self._set_chip("shaders", "Precompiled", "ok")
        elif hasattr(self, "shader_cache_var") and self.shader_cache_var.get():
            self._set_chip("shaders", "Cache on", "neutral")
        else:
            self._set_chip("shaders", "Cache off", "neutral")

        # Setup sidebar status dots.
        self._set_setup_state("game", "ok" if game_ok else (None if scanning else "bad"))
        self._set_setup_state("port", "ok" if runner_ok else "warn")
        self._set_setup_state("shaders", {"ok": "ok", "warn": "warn"}.get(self._chip_tones.get("shaders")))

        with self.operation_lock:
            token = self.active_operation
        running_game = token is not None and token.get("kind") == "launch"
        if running_game:
            with self.perf_lock:
                session = self.perf_session or {}
                started = session.get("started_monotonic")
            elapsed = self._format_duration(time.monotonic() - started) if started else ""
            status, color = f"Playing on {port}  ·  {elapsed}".rstrip(" ·"), SUCCESS
            if getattr(self, "_precompiling", False):
                status, color = "Compiling shaders first, the game starts right after", WARNING
            play_text, play_state = "●   Running", "disabled"
        elif token is not None:
            status, color = f"{str(token.get('kind', 'Working')).capitalize()} in progress…", ACCENT
            play_text, play_state = "▶   Play", "disabled"
        elif game_ok and runner_ok:
            status, color = f"Ready  ·  {port}", TEXT_MUTED
            play_text, play_state = "▶   Play", "normal"
        elif scanning and not game_ok:
            status, color = "Looking for your GTA VI install…", TEXT_MUTED
            play_text, play_state = "▶   Play", "disabled"
        else:
            missing = [] if game_ok else ["find the game"]
            if not runner_ok:
                missing.append(f"install {port}")
            status, color = "Setup isn't finished: " + " and ".join(missing), WARNING
            play_text, play_state = "Finish setup", "normal"
        self._set_banner_status(status, color)
        if self.hero_play_btn.cget("text") != play_text or self.hero_play_btn.cget("state") != play_state:
            self.hero_play_btn.configure(
                text=play_text, state=play_state,
                fg_color=SUCCESS if running_game else ACCENT,
                text_color_disabled=BLACK if running_game else TEXT_FAINT,
            )
        stop_visible = self.hero_stop_btn.grid_info() != {}
        if (token is not None) != stop_visible:
            if token is not None:
                self.hero_stop_btn.configure(text_color=DANGER, border_color=_blend(BORDER_COLOR, DANGER, 0.6))
                self.hero_stop_btn.grid()
            else:
                self.hero_stop_btn.grid_remove()

        items = self.benchmark_history_items or []
        latest = items[0] if items else None
        fps = latest.get("benchmark_fps_average") if latest else None
        total = sum(float(item.get("duration_seconds") or 0) for item in items)
        stats = {
            "last_fps": f"{fps:.0f} FPS" if isinstance(fps, (int, float)) else "—",
            "last_played": self._friendly_date(latest.get("started_at", "")) if latest else "Never",
            "playtime": self._short_duration(total) if items else "—",
            "sessions": str(len(items)),
        }
        for key, value in stats.items():
            label = self.hero_stats.get(key)
            if label is not None and label.cget("text") != value:
                label.configure(text=value)
        self._render_play_sessions(items)
        self._refresh_play_overview(items)
        self._update_play_extras(running_game, game_ok and runner_ok, not (game_ok and runner_ok) and not scanning,
                                 fps, total)

    @staticmethod
    def _auto_setup_label(choice):
        """Text of the main setup button for each port (kept in one place)."""
        if choice in {"LarpCity (Linux)", "LarpCity (source)"}:
            return "Install / Update"
        if choice == "VIctory-xmem":
            return "Install & build"
        return "Set up"

    # How each port uses the Console / Resolution settings (must match launch_runner).
    PORT_SETTINGS_HINTS = {
        "LarpCity": ("LarpCity uses the Console and Resolution settings and the graphics preset below on every launch.", True),
        "VIctory-xmem": ("VIctory-xmem uses the Console and Resolution settings and the graphics preset below on every launch. "
                         "It needs an AMD RX 6000 or newer graphics card.", True),
        "Custom URL": ("Console and Resolution are passed to Victory/FoxHound-style runners (victory.exe, foxhound.exe), and "
                       "Console also updates --console in your launch arguments. Other ports may ignore them.", True),
    }

    def _update_port_settings_hints(self, choice):
        """Make the Settings page describe the port that's actually selected."""
        if not hasattr(self, "console_res_hint"):
            return
        key = "LarpCity" if choice in {"LarpCity (Linux)", "LarpCity (source)"} else choice
        text, uses_resolution = self.PORT_SETTINGS_HINTS.get(key, self.PORT_SETTINGS_HINTS["Custom URL"])
        self.console_res_hint.configure(text=text)
        self.res_menu.configure(state="normal" if uses_resolution else "disabled")
        self._graphics_presets_supported = key in {"LarpCity", "VIctory-xmem"}
        if not hasattr(self, "graphics_preset_menu"):
            return
        self.graphics_preset_menu.configure(state="normal" if self._graphics_presets_supported else "disabled")
        self._update_graphics_preset_hint()
        self._sync_play_quick_settings()

    def _update_graphics_preset_hint(self, *_args):
        if not hasattr(self, "graphics_preset_hint"):
            return
        if getattr(self, "_graphics_presets_supported", True):
            about = GRAPHICS_PRESETS.get(self.graphics_preset_var.get(), {}).get("about", "")
            text = f"{about} Used from the next launch. Lines under Settings → Advanced → Environment variables still win."
        else:
            text = "This port doesn't support Goop's graphics presets yet. Change its graphics in the game instead."
        self.graphics_preset_hint.configure(text=text)

    @staticmethod
    def _graphics_env_for_port(prefix, preset_name, resolution_label):
        """LarpCity's LARP_ variables (prefix "LARP") for a Goop preset and resolution."""
        preset = GRAPHICS_PRESETS.get(preset_name, GRAPHICS_PRESETS[DEFAULT_GRAPHICS_PRESET])
        env = {}
        if resolution_label in RESOLUTION_SIZES:
            env[f"{prefix}_RESOLUTION"] = RESOLUTION_SIZES[resolution_label]
        if preset.get("upscaler"):
            env[f"{prefix}_UPSCALER"] = preset["upscaler"]
            env[f"{prefix}_UPSCALER_SCALE"] = preset["scale"]
        if preset.get("fps"):
            env[f"{prefix}_FRAME_RATE"] = str(preset["fps"])
        return env

    @staticmethod
    def _graphics_settings_for_xmem(preset_name, resolution_label, console_label):
        """VIctory-xmem's run.conf settings for a Goop preset, resolution and console. Goop passes them after
        `./run.sh play`, which is the only place that wins over run.conf."""
        preset = GRAPHICS_PRESETS.get(preset_name, GRAPHICS_PRESETS[DEFAULT_GRAPHICS_PRESET])
        settings = {"CONSOLE": "series-s" if console_label == "Series S" else "series-x"}
        if resolution_label in RESOLUTION_SIZES:
            settings["VICTORY_OUTPUT"] = RESOLUTION_SIZES[resolution_label]
        if preset.get("upscaler") == "fsr":
            settings["VICTORY_FSR"] = preset["scale"]
        elif preset.get("upscaler") == "off":
            settings["VICTORY_FSR"] = ""
        if preset.get("fps"):
            settings["VICTORY_FRAME_INTERVAL_MS"] = f"{1000 / preset['fps']:.3f}"
        return settings

    def on_preset_change(self, choice):
        is_custom = choice == "Custom URL"
        is_larp = choice in {"LarpCity (Linux)", "LarpCity (source)"}
        self._update_port_settings_hints(choice)
        if is_custom:
            self.custom_url_entry.grid()
        else:
            self.custom_url_entry.grid_remove()
        if choice == "VIctory-xmem":
            self.release_channel_label.grid_remove()
            self.release_channel_menu.grid_remove()
            self.install_runner_btn.grid_remove()
            self.build_runner_btn.grid_remove()
            self.manual_steps_label.grid_remove()
            self.manual_steps_frame.grid_remove()
            self.auto_setup_btn.configure(text="Install & build")
            self.runner_status.configure(
                text="For AMD RX 6000 or newer. Goop downloads VIctory-xmem and builds it with its own graphics driver. "
                     "The first build takes a while.",
                text_color=TEXT_MUTED,
            )
        elif is_larp:
            self.release_channel_label.grid()
            self.release_channel_menu.grid()
            self.install_runner_btn.grid_remove()
            self.build_runner_btn.grid_remove()
            self.manual_steps_label.grid_remove()
            self.manual_steps_frame.grid_remove()
            self.auto_setup_btn.configure(text="Install / Update")
            self.runner_status.configure(
                text="Recommended. Downloads the official Linux release and sets everything up for you.",
                text_color=TEXT_MUTED,
            )
        else:
            self.release_channel_label.grid_remove()
            self.release_channel_menu.grid_remove()
            self.install_runner_btn.grid()
            self.build_runner_btn.grid()
            self.manual_steps_label.grid()
            self.manual_steps_frame.grid()
            if True:
                self.auto_setup_btn.configure(text="Set up")
                self.runner_status.configure(
                    text="For advanced users. Goop downloads the project; you set its build and launch steps yourself.",
                    text_color=TEXT_MUTED,
                )

    def browse_game_exe(self):
        path = filedialog.askopenfilename(
            title="Select the game executable",
            filetypes=[("Windows executable", "*.exe"), ("All files", "*.*")],
        )
        if path:
            if os.path.basename(path).lower() != "game_scarlett_master.exe":
                messagebox.showwarning(
                    "Select the GTA VI game executable",
                    "Goop needs game_scarlett_master.exe, not a launcher such as AmericasLauncher.exe.\n\nBrowse to the actual game executable inside the game folder."
                )
                return
            self.game_exe_entry.delete(0, "end")
            self.game_exe_entry.insert(0, path)
            self.detected_exe = path
            self.game_status.configure(text="✅ GTA VI game executable selected", text_color=SUCCESS)
            self.save_config()

    def browse_runner_folder(self):
        folder = filedialog.askdirectory(title="Select the port folder")
        if folder:
            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, folder)
            detected = self.find_runner_entry(folder)
            if detected:
                self.launch_file_entry.delete(0, "end")
                self.launch_file_entry.insert(0, detected)
            self.save_config()

    def browse_runner_file(self):
        path = filedialog.askopenfilename(
            title="Select the port's launch file",
            filetypes=[("Launch files", "*.sh *.exe *.AppImage *.py *.ps1"), ("All files", "*.*")],
        )
        if path:
            self.launch_file_entry.delete(0, "end")
            self.launch_file_entry.insert(0, path)
            self.save_config()

    # ==================== VIEW 2: PERFORMANCE ====================
    # ==================== PERFORMANCE PAGE ====================
    # Left: your sessions as cards (a stripe in the session's rating color). Right: the picked
    # session: a pixel-block FPS graph you can point at, what your PC was doing (goo bars, like
    # the Ports page), and Goop, colored and talking by how well it ran.
    PERF_RATING_COLORS = {"smooth": None, "okay": "#b8e05a", "rough": "#ff9a4a", "none": None}  # None = ACCENT / faint
    PERF_MAX_CARDS = 60

    def _perf_color(self, rating):
        if rating == "smooth":
            return ACCENT
        if rating == "none":
            return TEXT_FAINT
        return self.PERF_RATING_COLORS[rating]

    def build_performance_view(self):
        view = ctk.CTkFrame(self.content_area, fg_color="transparent", corner_radius=0)
        self.views["📊 Performance"] = view
        view.grid_columnconfigure(1, weight=1)
        view.grid_rowconfigure(0, weight=1)

        # --- Left: session cards ---
        left = ctk.CTkFrame(view, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER, width=300)
        left.grid(row=0, column=0, sticky="nsw", padx=(0, 16))
        left.grid_propagate(False)
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(1, weight=1)
        ctk.CTkLabel(left, text="Sessions", text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=15, weight="bold")).grid(row=0, column=0, sticky="w", padx=18, pady=(14, 6))
        self.perf_list = ctk.CTkScrollableFrame(left, fg_color="transparent", corner_radius=0)
        self.perf_list.grid(row=1, column=0, sticky="nsew", padx=(8, 4), pady=(0, 12))
        self.perf_list.grid_columnconfigure(0, weight=1)
        self._perf_cards = {}
        self._perf_cards_key = None
        # Which setting has run best across your sessions.
        self.perf_best = ctk.CTkLabel(left, text="", anchor="w", justify="left", wraplength=250, text_color=TEXT_MUTED,
                                      fg_color=INPUT_BG, corner_radius=12, font=(UI_FONT, 12))
        self.perf_best.grid(row=2, column=0, sticky="ew", padx=12, pady=(0, 14), ipadx=8, ipady=8)

        # --- Right: the picked session ---
        right = ctk.CTkFrame(view, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(right, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 10))
        head.grid_columnconfigure(1, weight=1)
        self.perf_title = ctk.CTkLabel(head, text="", anchor="w", font=ctk.CTkFont(family=UI_FONT, size=24, weight="bold"))
        self.perf_title.grid(row=0, column=0, sticky="w")
        self.perf_meta = ctk.CTkLabel(head, text="", anchor="w", text_color=TEXT_FAINT, font=(UI_FONT, 15))
        self.perf_meta.grid(row=1, column=0, columnspan=5, sticky="w", pady=(2, 0))  # own line: labels make it long
        self.perf_score = ctk.CTkLabel(head, text="", anchor="e", text_color=TEXT_FAINT,
                                       font=ctk.CTkFont(family=UI_FONT, size=17, weight="bold"))
        self.perf_score.grid(row=0, column=2, sticky="e")
        self.perf_delete_btn = ctk.CTkButton(head, text="Delete", width=70, height=28, fg_color="transparent", hover_color=HOVER_BG,
                                             border_width=1, border_color=CARD_BORDER, text_color=TEXT_FAINT, font=(UI_FONT, 12),
                                             command=self.delete_history_session)
        self.perf_delete_btn.grid(row=0, column=4, sticky="e", padx=(8, 0))
        self.perf_label_btn = ctk.CTkButton(head, text="Label", width=64, height=28, fg_color="transparent", hover_color=HOVER_BG,
                                            border_width=1, border_color=CARD_BORDER, text_color=TEXT_FAINT, font=(UI_FONT, 12),
                                            command=self.label_history_session)
        self.perf_label_btn.grid(row=0, column=3, sticky="e", padx=(14, 0))
        # What changed since the session before: why one ran better or worse than the other.
        self.perf_changes = ctk.CTkLabel(head, text="", anchor="w", justify="left", text_color=TEXT_MUTED, font=(UI_FONT, 13))
        self.perf_changes.grid(row=2, column=0, columnspan=5, sticky="w", pady=(2, 0))
        head.bind("<Configure>", lambda e: self.perf_changes.configure(
            wraplength=max(200, int(e.width / self.perf_changes._get_widget_scaling()) - 10)), add="+")

        self.perf_graph = Canvas(right, bg=INPUT_BG, highlightthickness=0, borderwidth=0, height=260)
        self.perf_graph.grid(row=1, column=0, sticky="nsew", padx=24)
        self.perf_graph.bind("<Configure>", lambda _e: self._perf_draw_graph())
        self.perf_graph.bind("<Motion>", self._perf_graph_hover)
        self.perf_graph.bind("<Leave>", lambda _e: self.perf_graph.delete("hover"))

        bottom = ctk.CTkFrame(right, fg_color="transparent")
        bottom.grid(row=2, column=0, sticky="ew", padx=24, pady=(18, 18))
        bottom.grid_columnconfigure(0, weight=1)
        self.perf_meters = Canvas(bottom, bg=CARD_BG, highlightthickness=0, borderwidth=0, height=5 * 30)
        self.perf_meters.grid(row=0, column=0, sticky="sew", padx=(0, 24))
        self.perf_meters.bind("<Configure>", lambda _e: self._perf_draw_meters())

        goop = ctk.CTkFrame(bottom, fg_color="transparent", width=240)
        goop.grid(row=0, column=1, sticky="se")
        self.perf_say = ctk.CTkLabel(goop, text="", wraplength=210, justify="left", anchor="w", corner_radius=12,
                                     fg_color=SURFACE_2, text_color=TEXT, font=(UI_FONT, 14))
        self.perf_say.grid(row=0, column=0, sticky="e", ipadx=10, ipady=8)
        # The speech box's stepped pixel tail, pointing down at Goop.
        self._perf_tail = [tkinter.Frame(goop, width=12, height=6, bg=SURFACE_2, borderwidth=0),
                           tkinter.Frame(goop, width=6, height=6, bg=SURFACE_2, borderwidth=0)]
        self._perf_tail[0].grid(row=1, column=0, sticky="e", padx=(0, 60))
        self._perf_tail[1].grid(row=2, column=0, sticky="e", padx=(0, 60))
        self.perf_pal = None
        if Image is not None:
            self.perf_pal = GooPal(goop, CARD_BG)
            self.perf_pal._tint = TEXT_FAINT
            self.perf_pal._perf_color = TEXT_FAINT
            self.perf_pal._cel = GooCel(TEXT_FAINT, BLACK)
            self.perf_pal._pool_cel = GooCel(_blend(TEXT_FAINT, BLACK, 0.35), BLACK)
            self.perf_pal.grid(row=3, column=0, sticky="e", pady=(2, 0))
        self._perf_pal_after = None

        self._selected_history_path = None
        self._perf_selected_live = False
        self._perf_view = None  # what the right side shows: a dict built by _perf_session_view
        self._perf_live_tick = 0
        self.refresh_benchmark_history()

    # ----- data -----
    def _perf_rating(self, summary):
        num = self._safe_number
        avg = num(summary.get("benchmark_fps_average"))
        slow = num(summary.get("fps_below_30_pct")) or 0.0
        if avg is None:
            return "none"
        if avg >= 50 and slow < 5:
            return "smooth"
        if avg < 36 or slow >= 15:
            return "rough"
        return "okay"

    def _perf_session_view(self, summary, live=False):
        """Everything the right side needs for one session, worked out once."""
        session = summary.get("session") or {}
        num = self._safe_number
        fps = []
        for item in session.get("fps_samples") or []:
            if isinstance(item, dict) and num(item.get("fps")) is not None:
                fps.append((float(num(item.get("elapsed_seconds")) or 0.0), float(item["fps"])))
        hw = [item for item in (session.get("hardware_samples") or []) if isinstance(item, dict)]
        values = sorted(v for _t, v in fps)
        median = values[len(values) // 2] if values else 0.0
        hitch_line = max(20.0, median * 0.6)
        ident = session.get("hardware_identity") or summary.get("hardware_identity") or {}
        peak = lambda key: max((num(item.get(key)) for item in hw if num(item.get(key)) is not None), default=None)
        gib = 1024 ** 3
        vram_total = (num(ident.get("gpu_vram_bytes")) or 0) / gib or None
        ram_total = (num(ident.get("system_ram_bytes")) or 0) / gib or None
        vram = peak("vram_used_bytes")
        ram = peak("ram_used_bytes")
        launch = session.get("launch_configuration") or {}
        return {
            "summary": summary, "live": live, "rating": self._perf_rating(summary),
            "fps": fps, "hw": hw, "hitch_line": hitch_line,
            "hitches": sum(1 for _t, v in fps if v < hitch_line),
            "avg": num(summary.get("benchmark_fps_average")),
            "duration": num(summary.get("duration_seconds")) or (fps[-1][0] if fps else 0.0),
            "gpu": peak("gpu_percent"), "temp": peak("gpu_temp_c"), "cpu": peak("cpu_percent"),
            "vram": vram / gib if vram else None, "vram_total": vram_total,
            "ram": ram / gib if ram else None, "ram_total": ram_total,
            "setup": " ".join(str(part) for part in (launch.get("console"), launch.get("resolution")) if part),
        }

    # ----- left: session cards -----
    def _render_history_list(self):
        if not hasattr(self, "perf_list"):
            return
        items = self.benchmark_history_items[:self.PERF_MAX_CARDS]
        live = self._live_session_summary()
        key = (bool(live), tuple((item.get("path"), self._session_label(item)) for item in items))
        if key != self._perf_cards_key:
            self._perf_cards_key = key
            for widget in self.perf_list.winfo_children():
                widget.destroy()
            self._perf_cards = {}
            entries = ([("__live__", live)] if live else []) + [(item.get("path"), item) for item in items]
            if not entries:
                ctk.CTkLabel(self.perf_list, text="Nothing yet. Each time you play,\nthe session shows up here.",
                             text_color=TEXT_FAINT, justify="left", anchor="w", font=(UI_FONT, 13)).grid(row=0, column=0, sticky="w", padx=8, pady=8)
            for row, (path, summary) in enumerate(entries):
                self._perf_cards[path] = self._perf_build_card(row, path, summary)
        for path, (card, stripe, number, color) in self._perf_cards.items():
            picked = (path == "__live__") if getattr(self, "_perf_selected_live", False) else (path == self._selected_history_path)
            card.configure(fg_color=SURFACE_2 if picked else INPUT_BG, border_color=color if picked else INPUT_BG)

    def _perf_build_card(self, row, path, summary):
        is_live = path == "__live__"
        rating = self._perf_rating(summary)
        color = self._perf_color(rating)
        card = ctk.CTkFrame(self.perf_list, fg_color=INPUT_BG, corner_radius=14, border_width=2, border_color=INPUT_BG, cursor="hand2")
        card.grid(row=row, column=0, sticky="ew", pady=(0, 8))
        card.grid_columnconfigure(1, weight=1)
        stripe = tkinter.Frame(card, width=8, bg=color, borderwidth=0, cursor="hand2")
        stripe.grid(row=0, column=0, rowspan=2, sticky="ns", padx=(4, 0), pady=6)
        when = "Playing now" if is_live else self._friendly_date(summary.get("started_at", ""))
        sub = f"{summary.get('port', 'GTA VI')} · {self._short_duration(summary.get('duration_seconds'))}"
        label = self._session_label(summary)
        if label and not is_live:
            sub = f"“{label}” · {self._short_duration(summary.get('duration_seconds'))}"
        avg = self._safe_number(summary.get("benchmark_fps_average"))
        day = ctk.CTkLabel(card, text=when, anchor="w", text_color=ACCENT if is_live else TEXT, height=20,
                           font=ctk.CTkFont(family=UI_FONT, size=15, weight="bold"))
        day.grid(row=0, column=1, sticky="sw", padx=12, pady=(8, 0))
        info = ctk.CTkLabel(card, text=sub, anchor="w", text_color=TEXT_FAINT, height=16, font=(UI_FONT, 12))
        info.grid(row=1, column=1, sticky="nw", padx=12, pady=(0, 8))
        number = ctk.CTkLabel(card, text=f"{avg:.0f}" if avg is not None else "—", text_color=color, height=26,
                              font=ctk.CTkFont(family=MONO_FONT, size=22, weight="bold"))
        number.grid(row=0, column=2, sticky="se", padx=(4, 14), pady=(6, 0))
        unit = ctk.CTkLabel(card, text="avg FPS", text_color=TEXT_FAINT, height=14, font=(UI_FONT, 10))
        unit.grid(row=1, column=2, sticky="ne", padx=(4, 14), pady=(0, 8))
        for widget in (card, stripe, day, info, number, unit):
            widget.bind("<Button-1>", lambda _e, p=path: self.select_history_session(None if p == "__live__" else p, live=p == "__live__"))
        return card, stripe, number, color

    def select_history_session(self, path, live=False):
        self._selected_history_path = path
        self._perf_selected_live = live
        self._render_history_list()
        self._perf_show_selected()

    def _update_history_views(self, select_newest=False):
        if not hasattr(self, "perf_list"):
            return
        best = self._best_settings_text(self.benchmark_history_items)
        self.perf_best.configure(text=best)
        self.perf_best.grid() if best else self.perf_best.grid_remove()
        paths = [item.get("path") for item in self.benchmark_history_items]
        if select_newest or self._selected_history_path not in paths:
            self._selected_history_path = paths[0] if paths else None
            self._perf_selected_live = False
        self._render_history_list()
        self._perf_show_selected()

    def _update_insights_panel(self, force=False):
        """Kept for the live refresh: redraw the picked session (the live one updates as you play)."""
        if hasattr(self, "perf_list"):
            self._render_history_list()
            if getattr(self, "_perf_selected_live", False):
                self._perf_show_selected()

    # ----- right: the picked session -----
    def _perf_show_selected(self):
        live = self._live_session_summary() if getattr(self, "_perf_selected_live", False) else None
        summary = live or getattr(self, "benchmark_session_paths", {}).get(self._selected_history_path)
        if summary is None:
            self._perf_view = None
            self.perf_title.configure(text="No sessions yet", text_color=TEXT)
            self.perf_meta.configure(text="Play GTA VI from the Play page and Goop records how it ran.")
            self.perf_score.configure(text="")
        else:
            view = self._perf_view = self._perf_session_view(summary, live=live is not None)
            color = self._perf_color(view["rating"])
            self.perf_title.configure(text="Playing now" if view["live"] else self._friendly_date(summary.get("started_at", "")),
                                      text_color=color if view["rating"] != "none" else TEXT)
            label = "" if view["live"] else self._session_label(summary)
            meta = [f"“{label}”" if label else "", summary.get("port", "GTA VI"), self._short_duration(view["duration"]), view["setup"]]
            self.perf_meta.configure(text=" · ".join(part for part in meta if part))
            if view["avg"] is not None:
                self.perf_score.configure(text=f"{view['avg']:.0f} avg FPS  ·  {view['hitches']} stutter{'s' if view['hitches'] != 1 else ''}", text_color=color)
            else:
                self.perf_score.configure(text="no FPS readings", text_color=TEXT_FAINT)
        saved = summary is not None and live is None
        for button in (self.perf_delete_btn, self.perf_label_btn):
            button.grid() if saved else button.grid_remove()  # nothing saved to change (empty, or the live run)
        self.perf_changes.configure(text=self._perf_changes_text(summary) if saved else "")
        self._perf_draw_graph()
        self._perf_draw_meters()
        self._perf_update_goop()

    @staticmethod
    def _session_label(summary):
        session = (summary or {}).get("session") or {}
        label = session.get("label") if isinstance(session, dict) else None
        return label.strip() if isinstance(label, str) else ""

    def label_history_session(self):
        """Give the picked session your own short note, like "tried FSR". Saved in its file."""
        path = self._selected_history_path
        summary = getattr(self, "benchmark_session_paths", {}).get(path)
        if not path or summary is None or getattr(self, "_perf_selected_live", False):
            return
        current = self._session_label(summary)
        text = self._ask_text("Label session", "A short note for this session, like “tried FSR”. Leave it empty to remove the label.", current)
        if text is None:
            return  # cancelled
        text = " ".join(text.split())[:40]
        try:
            with open(path, "r", encoding="utf-8") as handle:
                session = json.load(handle)
            if text:
                session["label"] = text
            else:
                session.pop("label", None)
            temp = path + ".tmp"
            with open(temp, "w", encoding="utf-8") as handle:
                json.dump(session, handle, indent=2)
            os.chmod(temp, 0o600)
            os.replace(temp, path)
        except (OSError, ValueError) as exc:
            self.log(f"❌ Could not save the label: {exc}")
            return
        self.refresh_benchmark_history()

    # Settings compared between two sessions, with friendly names.
    PERF_CHANGE_FIELDS = (
        ("launch_configuration", "console", "Console"),
        ("launch_configuration", "resolution", "Resolution"),
        ("launch_configuration", "proton", "Proton"),
        ("launch_configuration", "launch_mode", "Launch mode"),
        ("launch_configuration", "gamemode_requested", "GameMode"),
        ("launch_configuration", "mangohud_requested", "MangoHud"),
        (None, "port", "Port"),
        (None, "port_version", "Port version"),
        ("hardware_identity", "gpu_model", "GPU"),
        ("hardware_identity", "gpu_driver", "GPU driver"),
        ("hardware_identity", "kernel", "Kernel"),
    )

    @staticmethod
    def _change_value(value):
        if isinstance(value, bool):
            return "on" if value else "off"
        if value in (None, ""):
            return "none"
        return re.sub(r"\s*\([A-Z0-9_]+\)$", "", str(value))  # "fsr (LARP_UPSCALER)" -> "fsr"

    def _session_changes(self, session, before):
        """Plain lines like "Proton 9 → 10" for what differs from the session before."""
        changes = []
        section = lambda data, name: (data.get(name) if name else data) or {}
        for group, key, title in self.PERF_CHANGE_FIELDS:
            old, new = section(before, group).get(key), section(session, group).get(key)
            if old != new and not (old is None and new is None):
                changes.append(f"{title} {self._change_value(old)} → {self._change_value(new)}")
        old_env = section(before, "launch_configuration").get("safe_environment") or {}
        new_env = section(session, "launch_configuration").get("safe_environment") or {}
        for name in sorted(set(old_env) | set(new_env)):
            if name not in old_env:
                changes.append(f"{name}={new_env[name]} added")
            elif name not in new_env:
                changes.append(f"{name} removed")
            elif old_env[name] != new_env[name]:
                changes.append(f"{name} {old_env[name]} → {new_env[name]}")
        old_game, new_game = section(before, "observed_game_settings"), section(session, "observed_game_settings")
        for name in sorted(set(old_game) | set(new_game)):
            if old_game.get(name) != new_game.get(name):
                title = name.replace("_", " ").capitalize()
                changes.append(f"{title} {self._change_value(old_game.get(name))} → {self._change_value(new_game.get(name))}")
        return changes

    def _best_settings_text(self, items):
        """Compare average FPS between the values of each setting, and name the biggest difference."""
        rated = [(item.get("session") or {}, self._safe_number(item.get("benchmark_fps_average"))) for item in items]
        rated = [(session, fps) for session, fps in rated if isinstance(session, dict) and fps]
        if not items:
            return ""
        if len(rated) < 3:
            return "Best settings: play a few sessions with different settings and Goop tells you which ran best."
        section = lambda data, name: (data.get(name) if name else data) or {}
        fields = [(group, key, title) for group, key, title in self.PERF_CHANGE_FIELDS if group != "hardware_identity"]
        game_keys = sorted({key for session, _fps in rated for key in section(session, "observed_game_settings")})
        fields += [("observed_game_settings", key, key.replace("_", " ").capitalize()) for key in game_keys]
        best, varied = None, False
        for group, key, title in fields:
            by_value = {}
            for session, fps in rated:
                value = section(session, group).get(key)
                if value is not None:
                    by_value.setdefault(self._change_value(value), []).append(fps)
            if len(by_value) < 2:
                continue
            varied = True
            means = sorted(((sum(v) / len(v), name, len(v)) for name, v in by_value.items()), reverse=True)
            (top, top_name, top_count), (low, low_name) = means[0], means[-1][:2]
            if top - low >= 3 and (best is None or top - low > best[0]):
                best = (top - low, title, top_name, top, low_name, top_count)
        if best is None:
            if not varied:
                return "Best settings: all your sessions used the same settings. Try a change and Goop compares them."
            return "Best settings: your settings changes haven't made a clear difference yet."
        gap, title, name, top, low_name, count = best
        return (f"Best settings so far: {title} {name} averaged {top:.0f} FPS, {gap:.0f} more than {low_name} "
                f"({count} session{'s' if count != 1 else ''}).")

    def _perf_changes_text(self, summary):
        items = getattr(self, "benchmark_history_items", [])
        index = next((i for i, item in enumerate(items) if item.get("path") == summary.get("path")), None)
        if index is None or index + 1 >= len(items):
            return ""  # the first session has nothing to compare with
        session, before = summary.get("session") or {}, items[index + 1].get("session") or {}
        if not isinstance(session, dict) or not isinstance(before, dict):
            return ""
        changes = self._session_changes(session, before)
        if not changes:
            return "Same settings as the session before."
        shown = changes[:5] + ([f"and {len(changes) - 5} more"] if len(changes) > 5 else [])
        return "Changed since the session before: " + " · ".join(shown)

    def delete_history_session(self):
        """Move the picked session to the Trash (or delete it) and drop it from the lists."""
        path = self._selected_history_path
        if not path or getattr(self, "_perf_selected_live", False) or not os.path.isfile(path):
            return
        summary = getattr(self, "benchmark_session_paths", {}).get(path) or {}
        when = self._friendly_date(summary.get("started_at", ""))
        if not messagebox.askyesno("Delete session", f"Delete the session from {when}?\n\n"
                                   "It goes to your Trash, so you can still get it back."):
            return
        gio = shutil.which("gio")
        moved = bool(gio) and subprocess.run([gio, "trash", "--", path], capture_output=True).returncode == 0
        if not moved:
            if not messagebox.askyesno("Delete permanently?", "Goop couldn't move the session to the Trash.\n\n"
                                       "Delete it permanently instead? This can't be undone."):
                return
            try:
                os.remove(path)
            except OSError as exc:
                self.log(f"❌ Could not delete the session: {exc}")
                return
        self.log(f"🗑️ Deleted the session from {when}.")
        self._selected_history_path = None
        self.refresh_benchmark_history()

    # The graph: stacked pixel blocks per time slice, an FPS scale, minutes, the average and the worst dip.
    def _perf_draw_graph(self):
        canvas = getattr(self, "perf_graph", None)
        if canvas is None:
            return
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        view = self._perf_view
        if width < 120 or height < 80:
            return
        font = _pixel_font((MONO_FONT, 11))
        if not view or len(view["fps"]) < 2:
            canvas.create_text(width / 2, height / 2, fill=TEXT_FAINT, font=_pixel_font((UI_FONT, 13)), justify="center",
                               text="No FPS readings for this session.\nShort sessions (under a minute or so) usually have none.")
            self._perf_cols = []
            return
        k = self.perf_title._get_widget_scaling()
        left, right, top, bottom = round(44 * k), width - round(10 * k), round(14 * k), height - round(26 * k)
        from tkinter import font as tkfont
        measure = tkfont.Font(root=self, font=font)
        tag_h = measure.metrics("linespace") + 4 * k
        fps = view["fps"]
        span = max(view["duration"], fps[-1][0], 1.0)
        peak = max(v for _t, v in fps)
        scale = 75 if peak <= 72 else (150 if peak <= 145 else (int(peak / 60) + 1) * 60)
        y_of = lambda v: bottom - (bottom - top) * min(v, scale) / scale
        for tick in [v for v in (0, 30, 60, 90, 120, 180, 240) if v <= scale]:
            y = round(y_of(tick))
            canvas.create_line(left, y, right, y, fill=_blend(INPUT_BG, TEXT_FAINT, 0.25), dash=() if tick == 0 else (3, 5))
            if tick:
                canvas.create_text(left - 8 * k, y, text=str(tick), anchor="e", fill=TEXT_FAINT, font=font)
        cols = max(12, min(90, int((right - left) // (14 * k))))
        col_w = (right - left) / cols
        buckets = [[] for _ in range(cols)]
        for t, v in fps:
            buckets[min(cols - 1, int(t / span * cols))].append(v)
        self._perf_cols = []
        warn_color = self.PERF_RATING_COLORS["rough"]
        last = None
        for index, bucket in enumerate(buckets):
            value = sum(bucket) / len(bucket) if bucket else last
            self._perf_cols.append((index, bucket))
            if value is None:
                continue
            last = value
            color = warn_color if value < 36 else ACCENT
            x0 = left + index * col_w + 1
            x1 = left + (index + 1) * col_w - 1
            step = max(5, round(6 * k))
            blocks = max(1, int((bottom - y_of(value)) // step))
            for b in range(blocks):
                shade = _blend(INPUT_BG, color, 0.3 + 0.7 * (b + 1) / blocks)
                y1 = bottom - b * step
                canvas.create_rectangle(x0, y1 - step + 1, x1, y1, fill=shade, outline="")
        if view["avg"] is not None:
            y = round(y_of(view["avg"]))
            canvas.create_line(left, y, right, y, fill=TEXT, width=2, dash=(8, 4))
            text = f"avg {view['avg']:.0f}"
            tag_w = measure.measure(text) + 12 * k
            canvas.create_rectangle(right - tag_w, y - 3 - tag_h, right, y - 3, fill=TEXT, outline="")
            canvas.create_text(right - tag_w / 2, y - 3 - tag_h / 2, text=text, fill=INPUT_BG, font=font)
        worst = min(((min(b), i) for i, b in enumerate(buckets) if b), default=None)
        if worst is not None:
            value, index = worst
            x = left + (index + 0.5) * col_w
            y = y_of(sum(buckets[index]) / len(buckets[index]))
            text = f"worst {value:.0f}"
            half = (measure.measure(text) + 12 * k) / 2
            x = min(max(x, left + half), right - half)
            canvas.create_rectangle(x - half, y - 6 * k - tag_h, x + half, y - 6 * k, fill=warn_color, outline="")
            canvas.create_text(x, y - 6 * k - tag_h / 2, text=text, fill=INPUT_BG, font=font)
        minutes = span / 60
        step = next((s for s in (1, 2, 5, 10, 15, 30, 60) if minutes / s <= 8), 120)
        for m in range(0, int(minutes) + 1, step):
            x = left + (right - left) * (m * 60) / span
            canvas.create_text(x, height - 12 * k, text=f"{m}m", fill=TEXT_FAINT, font=font, anchor="w" if m == 0 else "center")
        self._perf_geom = (left, right, top, bottom, col_w, span)

    def _perf_graph_hover(self, event):
        canvas = self.perf_graph
        canvas.delete("hover")
        view, cols = self._perf_view, getattr(self, "_perf_cols", None)
        if not view or not cols:
            return
        left, right, top, bottom, col_w, span = self._perf_geom
        if not left <= event.x <= right:
            return
        index = min(len(cols) - 1, int((event.x - left) / col_w))
        start = index * col_w / (right - left) * span
        end = (index + 1) * col_w / (right - left) * span
        # Detail for the minute around the pointer, so it reads like "minute 11".
        minute = int(((start + end) / 2) // 60)
        m0, m1 = minute * 60, minute * 60 + 60
        values = [v for t, v in view["fps"] if m0 <= t < m1]
        if not values:
            return
        num = self._safe_number
        hw = [item for item in view["hw"] if m0 <= (num(item.get("elapsed_seconds")) or -1) < m1]
        gpu = max((num(i.get("gpu_percent")) for i in hw if num(i.get("gpu_percent")) is not None), default=None)
        vram = max((num(i.get("vram_used_bytes")) for i in hw if num(i.get("vram_used_bytes")) is not None), default=None)
        hitches = sum(1 for v in values if v < view["hitch_line"])
        lines = [f"MINUTE {minute + 1}",
                 f"{min(values):.0f} to {max(values):.0f} FPS" if len(values) > 1 else f"{values[0]:.0f} FPS",
                 f"{hitches} stutter{'s' if hitches != 1 else ''}" + (f" · GPU {gpu:.0f}%" if gpu is not None else "")]
        if vram is not None:
            total = view["vram_total"]
            lines.append(f"video memory {vram / 1024 ** 3:.1f}" + (f" / {total:.0f} GB" if total else " GB"))
        x = event.x
        canvas.create_line(x, top, x, bottom, fill=TEXT, width=2, tags="hover")
        font = _pixel_font((UI_FONT, 11))
        k = self.perf_title._get_widget_scaling()
        line_h = 20 * k
        from tkinter import font as tkfont
        box_w = 24 * k + max(tkfont.Font(root=self, font=_pixel_font((UI_FONT, 11, "bold"))).measure(line) for line in lines)
        box_h = 16 * k + line_h * len(lines)
        bx = x + 14 if x + 14 + box_w < right else x - 14 - box_w
        by = top + 6
        canvas.create_rectangle(bx, by + 4, bx + box_w, by + box_h + 4, fill=_blend(INPUT_BG, "#000000", 0.4), outline="", tags="hover")
        canvas.create_rectangle(bx, by, bx + box_w, by + box_h, fill=TEXT, outline="", tags="hover")
        for i, line in enumerate(lines):
            canvas.create_text(bx + 12 * k, by + 8 * k + line_h * i, text=line, anchor="nw", fill=INPUT_BG,
                               font=_pixel_font((UI_FONT, 11, "bold")) if i == 0 else font, tags="hover")

    # What your PC was doing: Ports-style goo bars (pixel track, slime fill with light flecks).
    PERF_ICONS = {
        "gpu": ("........", "########", "#.####.#", "#.#..#.#", "#.####.#", "########", ".#.#.#..", "........"),
        "temp": ("...##...", "...##...", "...##...", "...##...", "..####..", ".######.", ".######.", "..####.."),
        "vram": ("........", "########", "#.#.#.##", "########", "########", "#.#.#.##", ".#.#.#.#", "........"),
        "cpu": (".#.#.#..", "########", "#......#", "#.####.#", "#.####.#", "#......#", "########", ".#.#.#.."),
        "ram": ("........", "########", "#.##.###", "########", "#.#.#.##", "########", "..#..#..", "........"),
    }

    def _perf_draw_meters(self):
        canvas = getattr(self, "perf_meters", None)
        if canvas is None:
            return
        canvas.delete("all")
        width = canvas.winfo_width()
        view = self._perf_view
        if width < 200:
            return
        rows = []
        if view:
            v = view
            rows = [
                ("gpu", "Graphics card", v["gpu"], 100, f"{v['gpu']:.0f}%" if v["gpu"] is not None else "—", 95),
                ("temp", "GPU heat", v["temp"], 100, f"{v['temp']:.0f}°C" if v["temp"] is not None else "—", 85),
                ("vram", "Video memory", v["vram"], v["vram_total"],
                 (f"{v['vram']:.1f} / {v['vram_total']:.0f} GB" if v["vram_total"] else f"{v['vram']:.1f} GB") if v["vram"] is not None else "—", None),
                ("cpu", "Processor", v["cpu"], 100, f"{v['cpu']:.0f}%" if v["cpu"] is not None else "—", 95),
                ("ram", "System memory", v["ram"], v["ram_total"],
                 (f"{v['ram']:.0f} / {v['ram_total']:.0f} GB" if v["ram_total"] else f"{v['ram']:.0f} GB") if v["ram"] is not None else "—", None),
            ]
        hot = self.PERF_RATING_COLORS["rough"]
        from tkinter import font as tkfont
        label_font = _pixel_font((UI_FONT, 11))
        value_font = _pixel_font((MONO_FONT, 11))
        measure_label = tkfont.Font(root=self, font=label_font)
        measure_value = tkfont.Font(root=self, font=value_font)
        u = max(3, round(3 * self.perf_title._get_widget_scaling()))
        pitch = max(30, measure_label.metrics("linespace") + 4 * u)
        if int(canvas.cget("height")) != pitch * 5:
            canvas.configure(height=pitch * 5)
        icon_w = 8 * u + 2 * u
        bar_x = icon_w + max([measure_label.measure(r[1]) for r in rows] or [0]) + 4 * u
        value_w = measure_value.measure("00.0 / 00 GB") + 4 * u
        bar_w = max(60, width - bar_x - value_w) // u * u
        for i, (icon, label, value, total, text, limit) in enumerate(rows):
            y = i * pitch + (pitch - 7 * u) // 2 - 2
            fraction = (value / total) if (value is not None and total) else None
            maxed = fraction is not None and (fraction >= 0.95 if limit is None else value >= limit)
            color = hot if maxed else ACCENT
            mid = y + 2 + 7 * u / 2
            for r, line in enumerate(self.PERF_ICONS[icon]):
                for c, ch in enumerate(line):
                    if ch == "#":
                        top = mid - 4 * u + r * u
                        canvas.create_rectangle(c * u, top, c * u + u, top + u, fill=color, outline="")
            canvas.create_text(icon_w, mid, text=label, anchor="w", fill=TEXT_FAINT, font=label_font)
            # Track: a lighter rim around a dark well, 5 pixel rows tall.
            rim = _blend(SURFACE_2, TEXT_FAINT, 0.3)
            canvas.create_rectangle(bar_x, y + 2, bar_x + bar_w, y + 2 + 7 * u, fill=rim, outline="")
            canvas.create_rectangle(bar_x + u, y + 2 + u, bar_x + bar_w - u, y + 2 + 6 * u, fill=SURFACE_2, outline="")
            if fraction:
                fill_w = int((bar_w - 2 * u) * min(1.0, fraction)) // u * u
                canvas.create_rectangle(bar_x + u, y + 2 + u, bar_x + u + fill_w, y + 2 + 6 * u, fill=color, outline="")
                fleck = _blend(color, "#ffffff", 0.55)
                rng = random.Random(i * 97 + int(fraction * 1000))
                for fx in range(bar_x + u, bar_x + u + fill_w - u, u):
                    if rng.random() < 0.35:
                        canvas.create_rectangle(fx, y + 2 + u, fx + u * rng.choice((1, 2)), y + 2 + 2 * u, fill=fleck, outline="")
            canvas.create_text(bar_x + bar_w + 3 * u, mid, text=text, anchor="w", fill=color if maxed else TEXT, font=value_font)

    # Goop: colored by the rating, says something about it in his own (grumpy when it ran badly) way.
    PERF_LINES = {
        "smooth": ("Smooth one! {avg} FPS.", "{avg} FPS. I'm basically a genius.", "Butter. Goo butter. {avg} FPS."),
        "okay": ("Eh. {avg} FPS. Fine, I guess.", "Not bad. Not great. Very medium.", "{avg} FPS. I've seen worse. -_-"),
        "rough": ("Ugh. {avg} FPS. My goo hurts.", "That was rough. {avg} FPS. >:(", "{avg} FPS? Really? >:("),
        "none": ("No FPS numbers for this one. Play a bit longer and I'll grade it.",),
    }

    def _perf_goop_line(self, view):
        rating = view["rating"]
        rng = random.Random(str(view["summary"].get("path") or view["summary"].get("started_at")))
        avg = f"{view['avg']:.0f}" if view["avg"] is not None else "?"
        parts = [rng.choice(self.PERF_LINES[rating]).format(avg=avg, hitches=view["hitches"])]
        if rating == "none":
            return parts[0]
        vram_full = view["vram"] and view["vram_total"] and view["vram"] / view["vram_total"] >= 0.95
        gpu_maxed = view["gpu"] is not None and view["gpu"] >= 95
        cpu_busy = view["cpu"] is not None and view["cpu"] >= 90
        hot = view["temp"] is not None and view["temp"] >= 85
        if rating == "smooth":
            if vram_full:
                parts.append("Video memory got tight though.")
            elif hot:
                parts.append(f"Your GPU got toasty ({view['temp']:.0f}°C).")
            return " ".join(parts)
        if gpu_maxed and vram_full:
            parts.append("Graphics card maxed, video memory stuffed.")
        elif vram_full:
            parts.append("Video memory was stuffed.")
        elif gpu_maxed:
            parts.append("Your graphics card was maxed.")
        elif cpu_busy:
            parts.append("Your processor was busy. Something else running?")
        if gpu_maxed or vram_full:
            parts.append("Try a lower Graphics preset." + (" Or don't." if rating == "rough" else ""))
        elif hot:
            parts.append(f"And your GPU hit {view['temp']:.0f}°C.")
        return " ".join(parts)

    def _perf_update_goop(self):
        view = self._perf_view
        rating = view["rating"] if view else "none"
        color = self._perf_color(rating)
        tint = _blend(SURFACE_2, color, 0.16) if rating != "smooth" else SURFACE_2
        text = self._perf_goop_line(view) if view else "Go play something. I'll be here. Judging."
        self.perf_say.configure(text=text, fg_color=tint, text_color=_blend(TEXT, color, 0.25) if rating in ("okay", "rough") else TEXT)
        for piece in self._perf_tail:
            piece.configure(bg=tint)
        pal = self.perf_pal
        if pal is not None:
            if getattr(pal, "_perf_color", None) != color:
                pal._perf_color = color
                pal._tint = color
                pal._cel = GooCel(color, BLACK)
                pal._pool_cel = GooCel(_blend(color, BLACK, 0.35), BLACK)
                pal._shown_key = None  # his frames are cached by shape; repaint now in the new color
                pal.__dict__.pop("_frames", None)
            pal.mood = {"smooth": "idle", "okay": "busy", "rough": "sad"}.get(rating, "idle")
            self._perf_pal_tick()

    def _perf_pal_tick(self):
        """Animate Goop only while the Performance page is on screen."""
        if self._perf_pal_after is not None:
            return
        def tick():
            self._perf_pal_after = None
            if self.closing or self.perf_pal is None or not self._in_view("📊 Performance"):
                return
            self.perf_pal.step(ANIM_DT)
            self.perf_pal.render()
            self._perf_pal_after = self.after(self.HERO_FRAME_MS, tick)
        self._perf_pal_after = self.after(self.HERO_FRAME_MS, tick)

    # ---------- Performance insights ----------

    @staticmethod
    def _compute_session_insights(summary, previous=None, live=False):
        """Turn one session summary into plain-language insights.

        Returns a list of (tone, title, detail) with tone in good/info/warn/bad.
        Only measured values are used; anything missing simply produces no insight.
        """
        num = GoopLauncher._safe_number
        previous = previous or []
        insights = []
        mango = summary.get("mangohud_summary") if isinstance(summary.get("mangohud_summary"), dict) else {}
        mango_ok = bool(mango.get("confidence_eligible")) and num(mango.get("fps_average")) is not None
        count = int(summary.get("fps_count") or 0)
        avg = num(summary.get("benchmark_fps_average"))
        if avg is None:
            avg = num(summary.get("fps_average"))
        median = num(summary.get("benchmark_fps_median"))
        if median is None:
            median = num(summary.get("fps_median"))
        environment = summary.get("safe_environment") if isinstance(summary.get("safe_environment"), dict) else {}
        try:
            cap = int(str(environment.get("LARP_FRAME_RATE") or "").strip())
            cap = cap if 1 <= cap <= 1000 else None
        except ValueError:
            cap = None
        gpu = num(summary.get("avg_gpu_percent"))
        enough_fps = avg is not None and (mango_ok or count >= 5)

        headline = None
        if not enough_fps:
            headline = ("info", "Collecting frame-rate data…" if live else "Not enough frame-rate data",
                        "FPS only appears when the port reports it, and the first warm-up seconds are skipped. "
                        + ("Keep playing for a few minutes." if live else "Play for a few minutes for FPS insights."))
        else:
            tone = "good" if avg >= 58 else "info" if avg >= 45 else "warn" if avg >= 30 else "bad"
            details = []
            if median is not None:
                details.append(f"median {median:.0f} FPS")
            below_30 = num(summary.get("fps_below_30_pct"))
            if below_30 is not None:
                details.append(f"below 30 FPS {below_30:.0f}% of the time" if below_30 >= 1 else "never dropped below 30 FPS")
            if mango_ok:
                details.append("measured per frame with MangoHud")
            text = "; ".join(details)
            headline = (tone, f"Averaging {avg:.0f} FPS", (text[:1].upper() + text[1:] + ".") if text else "")

        others = []
        if enough_fps:
            capped = cap is not None and median is not None and median >= cap * 0.95
            if capped:
                if gpu is not None and gpu < 80:
                    others.append(("info", f"Capped at {cap} FPS",
                                   f"LARP_FRAME_RATE limits the game to {cap} FPS and the GPU averaged only {gpu:.0f}% busy, so there is headroom. Raise the cap in Settings → Launch if your display can show more."))
                else:
                    others.append(("info", f"Running at the {cap} FPS cap",
                                   "LARP_FRAME_RATE is holding the frame rate at its cap. The GPU is busy too, so raising the cap may not add much."))
            elif gpu is not None and gpu >= 90:
                others.append(("info" if avg >= 58 else "warn", "Your GPU is the limit",
                               f"The GPU averaged {gpu:.0f}% busy. A stronger FSR mode (for example Balanced → Performance) or a lower resolution is the most effective way to gain FPS."))
            elif gpu is not None and gpu <= 65 and avg < 55:
                others.append(("warn", "The GPU isn't being fully used",
                               f"The GPU averaged only {gpu:.0f}% busy while FPS stayed below 55. The limit is more likely the CPU, shader compilation or the port itself, so lowering graphics settings may help less than expected."))

            low = num(summary.get("one_percent_low_fps"))
            dip = num(summary.get("fps_dip_pct"))
            if low is not None and avg > 0:
                ratio = low / avg
                if ratio < 0.5:
                    others.append(("warn", "Noticeable stutter",
                                   f"Your 1% low was {low:.0f} FPS against a {avg:.0f} FPS average. Stutter like this is often shader compilation (it usually improves on later runs) or video memory running out."))
                elif ratio >= 0.7:
                    others.append(("good", "Smooth frame pacing", f"Your 1% low stayed at {low:.0f} FPS, close to the {avg:.0f} FPS average."))
            elif dip is not None and count >= 10:
                if dip >= 10:
                    others.append(("warn", "Frequent FPS dips",
                                   f"FPS fell below 80% of the median in {dip:.0f}% of reports."))
                elif dip <= 3:
                    others.append(("good", "Steady frame rate", f"FPS stayed within 20% of the median in {100 - dip:.0f}% of reports."))
            p95 = num(summary.get("mean_reported_p95_ms"))
            if low is None and p95 is not None and median:
                typical_ms = 1000.0 / median
                if p95 >= typical_ms * 1.6:
                    others.append(("warn", "Uneven frame pacing",
                                   f"The slowest 5% of frames averaged {p95:.1f} ms against a typical {typical_ms:.1f} ms, which can feel like stutter even at a good average FPS."))

        temp = num(summary.get("max_gpu_temp_c"))
        if temp is not None:
            if temp >= 90:
                others.append(("warn", "GPU running hot",
                               f"It peaked at {temp:.0f} °C. Sustained heat can make the GPU lower its clocks; check case airflow and fan curves."))
            else:
                others.append(("good", "GPU temperature is fine", f"It peaked at {temp:.0f} °C."))

        identity = summary.get("hardware_identity") if isinstance(summary.get("hardware_identity"), dict) else {}
        vram_used = num(summary.get("max_vram_gib"))
        vram_total_bytes = num(identity.get("gpu_vram_bytes"))
        if vram_used is not None and vram_total_bytes:
            vram_total = vram_total_bytes / (1024 ** 3)
            if vram_total > 0 and vram_used / vram_total >= 0.92:
                others.append(("warn", "Video memory nearly full",
                               f"The game used up to {vram_used:.1f} of {vram_total:.1f} GB. When VRAM runs out, textures stream from system RAM and cause stutter; try lower texture quality or resolution."))
        ram_used = num(summary.get("max_system_ram_gib"))
        ram_total_bytes = num(identity.get("system_ram_bytes"))
        if ram_used is not None and ram_total_bytes:
            ram_total = ram_total_bytes / (1024 ** 3)
            if ram_total > 0 and ram_used / ram_total >= 0.9:
                others.append(("warn", "System RAM nearly full",
                               f"Your PC used up to {ram_used:.1f} of {ram_total:.1f} GB. Close background apps (browsers, launchers) before playing."))

        baseline_values = [
            num(item.get("benchmark_fps_average")) for item in previous
            if num(item.get("benchmark_fps_average")) is not None
        ]
        if enough_fps and baseline_values:
            baseline = statistics.median(baseline_values)
            if baseline > 0:
                delta = (avg - baseline) / baseline * 100.0
                latest = previous[0]
                settings_changed = (
                    (latest.get("safe_environment") or {}) != environment
                    or str(latest.get("resolution")) != str(summary.get("resolution"))
                    or str(latest.get("port_version")) != str(summary.get("port_version"))
                )
                reason = (" Your settings or port version changed since then, which may explain it." if settings_changed
                          else " Different areas of the map and weather also change FPS.")
                sessions = f"your last {len(baseline_values)} session" + ("s" if len(baseline_values) != 1 else "")
                if delta >= 5:
                    others.append(("good", f"{delta:.0f}% faster than usual", f"Compared with {sessions} ({baseline:.0f} FPS median).{reason}"))
                elif delta <= -5:
                    others.append(("warn", f"{abs(delta):.0f}% slower than usual", f"Compared with {sessions} ({baseline:.0f} FPS median).{reason}"))
                else:
                    others.append(("info", "In line with your usual performance", f"Within 5% of {sessions} ({baseline:.0f} FPS median)."))

        rank = {"bad": 0, "warn": 1, "info": 2, "good": 3}
        others.sort(key=lambda item: rank[item[0]])
        if headline:
            insights.append(headline)
        insights.extend(others)
        return insights

    def _previous_sessions_for(self, summary):
        """Up to five earlier sessions with the same port and GPU, newest first."""
        started = str(summary.get("started_at") or "")
        gpu = str((summary.get("hardware_identity") or {}).get("gpu_model") or "").casefold()
        result = []
        for item in self.benchmark_history_items:
            if item is summary or item.get("path") == summary.get("path"):
                continue
            if str(item.get("started_at") or "") >= started or item.get("port") != summary.get("port"):
                continue
            if gpu and str((item.get("hardware_identity") or {}).get("gpu_model") or "").casefold() != gpu:
                continue
            if int(item.get("benchmark_fps_count") or item.get("fps_count") or 0) < 5:
                continue
            result.append(item)
            if len(result) == 5:
                break
        return result

    def _live_session_summary(self):
        """Summarize the running session so insights can update while you play."""
        with self.perf_lock:
            session = self.perf_session
            if not session or not session.get("active"):
                return None
            snapshot = dict(session)
            snapshot["fps_samples"] = list(session.get("fps_samples", []))
            snapshot["frame_stats_samples"] = list(session.get("frame_stats_samples", []))
            snapshot["hardware_samples"] = list(self.perf_history)
            snapshot["duration_seconds"] = max(0.0, time.monotonic() - session.get("started_monotonic", time.monotonic()))
        summary = self._summarize_benchmark_session(snapshot)
        summary["path"] = None
        summary["session"] = snapshot
        return summary

    def build_compatibility_view(self, view):
        """Setup > Troubleshoot: system checks and the plain-English error explainer."""
        actions = self.section_header(view, "Troubleshoot", "Checks what GTA VI needs on Linux.")
        ctk.CTkButton(actions, text="Export report", width=120, height=40, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      font=(UI_FONT, 13, "bold"), command=self.export_diagnostic_report).pack(side="left", padx=(0, 8))
        self.diag_run_btn = ctk.CTkButton(actions, text="↻  Run checks", width=130, height=40, fg_color=ACCENT, text_color=BLACK,
                                          hover_color=ACCENT_HOVER, font=(UI_FONT, 13, "bold"), command=self.run_compatibility_check)
        self.diag_run_btn.pack(side="left")

        # One card: the verdict on top, then every check as a line.
        summary = self.create_card(view, None, 1)
        summary.grid_columnconfigure(0, weight=1)
        self.diag_score_label = ctk.CTkLabel(summary, text="Not checked yet", text_color=TEXT, anchor="w",
                                             font=ctk.CTkFont(family=UI_FONT, size=18, weight="bold"))
        self.diag_score_label.grid(row=0, column=0, sticky="w", padx=18, pady=(16, 0))
        self.diag_score_detail = ctk.CTkLabel(summary, text="Click Run checks to see if everything's ready.",
                                              text_color=TEXT_MUTED, anchor="w", font=(UI_FONT, 12))
        self.diag_score_detail.grid(row=1, column=0, sticky="w", padx=18, pady=(0, 8))
        self.diag_progress = ctk.CTkProgressBar(summary, height=12, corner_radius=3, fg_color=SURFACE_2, progress_color=ACCENT)
        self.diag_progress.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 8))
        self.diag_progress.set(0)
        self.diag_progress.grid_remove()  # shown once checks have run (an empty bar shows a stray dot)
        self.diag_grid = ctk.CTkFrame(summary, fg_color="transparent", height=1)
        self.diag_grid.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 10))
        self.diag_grid.grid_columnconfigure(1, weight=1)

        self.explain_toggle_btn = ctk.CTkButton(view, text="Explain an error message  ▸", width=10, height=30, fg_color="transparent",
                                                hover_color=HOVER_BG, text_color=TEXT_FAINT, font=(UI_FONT, 12),
                                                command=self._toggle_explainer)
        self.explain_toggle_btn.grid(row=2, column=0, sticky="w", pady=(0, 8))
        explain = self.create_card(view, None, 3)
        self.explain_card = explain
        explain.grid_columnconfigure(0, weight=1)
        self.compatibility_log_input = ctk.CTkTextbox(explain, height=110, fg_color=INPUT_BG, text_color=TEXT,
                                                      font=(MONO_FONT, 11), border_width=1, border_color=BORDER_COLOR, corner_radius=12)
        self.compatibility_log_input.grid(row=1, column=0, sticky="ew", padx=18, pady=(18, 10))
        buttons = ctk.CTkFrame(explain, fg_color="transparent")
        buttons.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 10))
        ctk.CTkButton(buttons, text="Explain", width=100, height=34, fg_color=ACCENT, text_color=BLACK, hover_color=ACCENT_HOVER,
                      font=(UI_FONT, 13, "bold"), command=self.diagnose_log_excerpt).pack(side="left")
        ctk.CTkButton(buttons, text="Read from activity log", width=130, height=34, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      command=self.diagnose_console_log).pack(side="left", padx=8)
        self.diag_explain_frame = ctk.CTkFrame(explain, fg_color="transparent", height=1)
        self.diag_explain_frame.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 14))
        self.diag_explain_frame.grid_columnconfigure(0, weight=1)
        explain.grid_remove()
        self._diag_has_run = False
        self._render_diag_tiles(None)

    def _toggle_explainer(self, show=None):
        show = not self.explain_card.winfo_manager() if show is None else show
        if show:
            self.explain_card.grid()
            self.explain_toggle_btn.configure(text="Explain an error message  ▾")
        else:
            self.explain_card.grid_remove()
            self.explain_toggle_btn.configure(text="Explain an error message  ▸")

    DIAG_STATUS_STYLE = {
        "ok": ("✓  Ready", SUCCESS),
        "warn": ("!  Attention", WARNING),
        "fail": ("✕  Fix needed", DANGER),
        "info": ("i  Info", TEXT_MUTED),
    }

    def _render_diag_tiles(self, items):
        """Each check as one line: status dot, name, what Goop found, and a fix when needed."""
        for widget in self.diag_grid.winfo_children():
            widget.destroy()
        if not items:
            return
        for index, item in enumerate(items):
            status = item.get("status")
            _label, color = self.DIAG_STATUS_STYLE.get(status, ("", TEXT_FAINT))
            ctk.CTkFrame(self.diag_grid, height=1, fg_color=DIVIDER).grid(row=index * 2, column=0, columnspan=3, sticky="ew")
            ctk.CTkLabel(self.diag_grid, text="●", width=14, text_color=color, font=(UI_FONT, 10)).grid(
                row=index * 2 + 1, column=0, sticky="nw", pady=(9, 0))
            ctk.CTkLabel(self.diag_grid, text=item["title"], text_color=TEXT, anchor="w", width=150,
                         font=ctk.CTkFont(family=UI_FONT, size=13, weight="bold")).grid(row=index * 2 + 1, column=1, sticky="nw", padx=(8, 0), pady=7)
            detail = item.get("detail") or ""
            if item.get("fix") and status in ("fail", "warn"):
                detail += "\n→ " + item["fix"]
            ctk.CTkLabel(self.diag_grid, text=detail, text_color=TEXT_MUTED if status not in ("fail", "warn") else TEXT,
                         anchor="w", justify="left", wraplength=430, font=(UI_FONT, 12)).grid(row=index * 2 + 1, column=2, sticky="w", padx=(12, 0), pady=7)

    def _apply_diag_results(self, items):
        scored = [item for item in items if item["status"] != "info"]
        passed = sum(1 for item in scored if item["status"] == "ok")
        fails = sum(1 for item in scored if item["status"] == "fail")
        warns = sum(1 for item in scored if item["status"] == "warn")
        if fails:
            title, color = f"{fails} thing{'s' if fails != 1 else ''} to fix before playing", DANGER
        elif warns:
            title, color = f"Almost ready · {warns} to look at", WARNING
        else:
            title, color = "All set · ready to play", SUCCESS
        self.diag_score_label.configure(text=title)
        self.diag_score_detail.configure(text=f"{passed} of {len(scored)} checks passed · checked at {datetime.now().strftime('%H:%M')}")
        self.diag_progress.configure(progress_color=color)
        self.diag_progress.grid()
        self._set_setup_state("troubleshoot", "bad" if fails else ("warn" if warns else "ok"))
        self.diag_progress.set(passed / len(scored) if scored else 0)
        self._render_diag_tiles(items)

    def _collect_system_identity(self):
        os_fields = {}
        os_release = self._read_text_file("/etc/os-release")
        for line in os_release.splitlines():
            if "=" not in line or line.lstrip().startswith("#"):
                continue
            key, raw_value = line.split("=", 1)
            key = key.strip()
            if not re.fullmatch(r"[A-Z0-9_]+", key):
                continue
            try:
                parsed_value = shlex.split(raw_value, posix=True)
                os_fields[key] = parsed_value[0] if parsed_value else ""
            except ValueError:
                os_fields[key] = raw_value.strip().strip('"').strip("'")
        os_name = os_fields.get("PRETTY_NAME") or os_fields.get("NAME") or "Unknown Linux distribution"
        os_id = os_fields.get("ID", "").strip().lower()
        os_version = os_fields.get("VERSION_ID", "").strip()
        cpu_model = "Unknown CPU"
        cpu_info = self._read_text_file("/proc/cpuinfo")
        for line in cpu_info.splitlines():
            if line.lower().startswith(("model name", "hardware")) and ":" in line:
                cpu_model = line.split(":", 1)[1].strip()
                break
        gpu = self._read_gpu_metrics(blocking=False)
        driver = (gpu or {}).get("driver") or "Unknown"
        if gpu and gpu.get("vendor") == "AMD" and driver == "Unknown":
            for card_path in glob.glob("/sys/class/drm/card[0-9]*"):
                device = os.path.join(card_path, "device")
                if self._read_text_file(os.path.join(device, "vendor")).lower() == "0x1002":
                    driver_link = os.path.join(device, "driver")
                    try:
                        driver = os.path.basename(os.path.realpath(driver_link)) or "Unknown"
                    except OSError:
                        pass
                    break
        _ram_used, ram_total, _ram_percent = self._read_memory_metrics()
        return {
            "os_family": "Linux",
            "os_id": os_id,
            "os_version": os_version,
            "os_name": os_name,
            "kernel": platform.release(),
            "architecture": platform.machine(),
            "cpu_model": cpu_model,
            "gpu_model": (gpu or {}).get("name", "Unknown GPU"),
            "gpu_vendor": (gpu or {}).get("vendor", "Unknown"),
            "gpu_driver": driver,
            "gpu_vram_bytes": (gpu or {}).get("vram_total"),
            "system_ram_bytes": ram_total,
        }

    def _gather_compat_inputs(self):
        """Read widget values on the UI thread; the checks themselves run in a worker."""
        return {
            "game_dir": os.path.expanduser(self.game_folder_entry.get().strip()),
            "game_exe": os.path.expanduser(self.game_exe_entry.get().strip() or self.detected_exe),
            "runner_file": os.path.expanduser(self.launch_file_entry.get().strip()),
            "prefix": os.path.expanduser(self.wineprefix_entry.get().strip()),
            "proton": self.proton_var.get(),
            "gamemode": bool(self.gamemode_var.get()),
            "mangohud": bool(self.mangohud_var.get()),
            "port": self.preset_var.get(),
            "env_text": self.env_box.get("1.0", "end"),
            "last_ntsync": next((item.get("session", {}).get("ntsync_active") for item in self.benchmark_history_items
                                 if "ntsync_active" in item.get("session", {})), None),
        }

    # ---- NTSYNC: the kernel's fast thread-sync for Windows games ----
    NTSYNC_DEVICE = "/dev/ntsync"
    NTSYNC_PROBE_SECONDS = 30  # how long into a game Goop checks whether it's in use

    @classmethod
    def _ntsync_in_use(cls):
        """True if any of this user's processes (i.e. the running game under Proton)
        has the NTSYNC device open. A direct check of the game, not a guess."""
        uid = os.getuid()
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                if os.stat(f"/proc/{pid}").st_uid != uid:
                    continue
                for fd in os.listdir(f"/proc/{pid}/fd"):
                    if os.readlink(f"/proc/{pid}/fd/{fd}") == cls.NTSYNC_DEVICE:
                        return True
            except OSError:
                continue  # the process ended or isn't readable
        return False

    def _ntsync_check(self, inputs):
        """(status, detail, fix) for the Troubleshoot list."""
        switched_off = re.search(r"^\s*PROTON_NO_NTSYNC\s*=\s*(?!0\s*$)\S", inputs.get("env_text", ""), re.M)
        if switched_off:
            return ("warn", "Switched off by PROTON_NO_NTSYNC in your environment variables",
                    "Remove the PROTON_NO_NTSYNC line in Settings → Advanced → Environment variables.")
        if not os.path.exists(self.NTSYNC_DEVICE):
            release = platform.release()
            numbers = [int(part) for part in re.findall(r"\d+", release)[:2]] + [0, 0]
            if tuple(numbers[:2]) < (6, 14):
                return ("info", f"Needs Linux 6.14 or newer (you have {release.split('-')[0]}). Games still run, just without it.",
                        "Update your system to a newer kernel to get it.")
            return ("warn", "Your kernel supports it, but the ntsync module isn't loaded",
                    "Run `sudo modprobe ntsync`. To load it on every boot: `echo ntsync | sudo tee /etc/modules-load.d/ntsync.conf`")
        if not os.access(self.NTSYNC_DEVICE, os.R_OK | os.W_OK):
            return ("warn", f"{self.NTSYNC_DEVICE} exists, but your user isn't allowed to use it",
                    "Update your system; current distros allow this by default. Otherwise add a udev rule giving your user access.")
        last = inputs.get("last_ntsync")
        if last is True:
            return ("ok", "Available, and the game used it last time you played", "")
        if last is False:
            return ("warn", "Available, but the game didn't use it last time you played",
                    "Use a newer Proton: GE-Proton 10 or newer turns it on by itself. LarpCity picks GE-Proton automatically on AMD when it's installed.")
        return ("ok", "Available. Goop confirms the game uses it the next time you play", "")

    def run_compatibility_check(self):
        """Run the checks in a thread: vulkaninfo can take seconds and froze the window."""
        if self._compat_running:
            return
        inputs = self._gather_compat_inputs()
        self._compat_running = True
        self._diag_has_run = True
        self.diag_run_btn.configure(state="disabled", text="Checking…")
        if self.diag_score_label.cget("text") == "Not checked yet":  # first run: say what's going on
            self.diag_score_label.configure(text="Checking…")
            self.diag_score_detail.configure(text="Looking at your system, this takes a few seconds.")

        def worker():
            try:
                items, report = self._compute_compatibility_checks(inputs)
            except Exception as exc:
                items = [{"status": "fail", "title": "Checks could not run", "detail": str(exc), "fix": ""}]
                report = None

            def done():
                self._compat_running = False
                self.diag_run_btn.configure(state="normal", text="↻  Run checks")
                if report:
                    self.last_diagnostic_report = report
                self._apply_diag_results(items)
                self.log("🛠 Diagnostics completed.")
            self._ui_call(done)
        threading.Thread(target=worker, daemon=True).start()

    def _compute_compatibility_checks(self, inputs):
        """Return (items, report). Touches no widgets, so it is safe in a thread.

        Each item is {"status": ok|warn|fail|info, "title", "detail", "fix"}.
        """
        game_dir = inputs["game_dir"]
        game_exe = inputs["game_exe"]
        runner_file = inputs["runner_file"]
        prefix = inputs["prefix"]
        proton = inputs["proton"]
        items = []

        def add(status, title, detail, fix=""):
            items.append({"status": status, "title": title, "detail": _scrub_home(str(detail)), "fix": fix if status != "ok" else ""})

        game_ok = bool(game_dir and os.path.isdir(game_dir))
        add("ok" if game_ok else "fail", "Game folder", game_dir or "Not selected", "Open Settings → Game and click Find automatically, or Browse to your GTA VI folder.")
        exe_ok = bool(game_exe and os.path.isfile(game_exe) and os.path.basename(game_exe).lower() == "game_scarlett_master.exe")
        add("ok" if exe_ok else "fail", "Game executable",
            os.path.basename(game_exe) if exe_ok else (f"{os.path.basename(game_exe)} is not game_scarlett_master.exe" if game_exe else "Not selected"),
            "Open Settings → Game and click Find automatically, or browse to game_scarlett_master.exe (not a launcher EXE).")
        runner_ok = bool(runner_file and os.path.isfile(runner_file))
        add("ok" if runner_ok else "fail", "Port launch file",
            f"{inputs.get('port', 'Port')} · {os.path.basename(runner_file)}" if runner_ok else (runner_file and "File not found") or "Not set up",
            "Open Settings → Port and click the setup button.")
        umu = shutil.which("umu-run")
        add("ok" if umu else "warn", "UMU launcher", umu or "umu-run is not on PATH",
            "Install umu-launcher, then restart Goop. LarpCity's Linux script needs it.")
        proton_ok = proton == "UMU default" or (bool(proton) and (not os.path.isabs(proton) or os.path.isdir(proton)))
        add("ok" if proton_ok else "fail", "Proton",
            "UMU picks its own Proton" if proton == "UMU default" else os.path.basename(proton.rstrip("/")) + ("" if proton_ok else " (folder missing)"),
            "Pick another Proton version in Settings → Launch, or click Rescan.")
        prefix_ok = bool(prefix and os.path.abspath(prefix) not in {"/", os.path.abspath(os.path.expanduser("~"))})
        prefix_detail = (prefix + (" · created" if os.path.isdir(prefix) else " · will be created on first launch")) if prefix else "Not set"
        add("ok" if prefix_ok else "fail", "Wine prefix", prefix_detail, "Set a dedicated WINEPREFIX folder in Settings → Launch.")
        gpu = self._read_gpu_metrics(blocking=False)
        add("ok" if gpu else "warn", "Graphics card",
            f"{gpu.get('name', 'GPU')} · {gpu.get('driver') or gpu.get('vendor', '')}".strip(" ·") if gpu else "Not detected through the driver",
            "Make sure your GPU driver is installed and loaded (check `lspci -k`).")
        vulkan = shutil.which("vulkaninfo")
        if vulkan:
            try:
                result = subprocess.run([vulkan, "--summary"], capture_output=True, text=True, timeout=8)
                output = result.stdout or ""
                devices = list(dict.fromkeys(name.strip() for name in re.findall(r"deviceName\s*=\s*(.+)", output)))
                if result.returncode == 0 and devices:
                    add("ok", "Vulkan", "; ".join(devices)[:160])
                elif result.returncode == 0:
                    add("warn", "Vulkan", "vulkaninfo ran but listed no GPUs", "Install the Vulkan driver for your GPU (Mesa for AMD/Intel).")
                else:
                    first_error = next((line.strip() for line in (result.stderr or output).splitlines() if line.strip() and not set(line.strip()) <= {"="}), "")
                    add("fail", "Vulkan", first_error[:160] or f"vulkaninfo exit code {result.returncode}",
                        "Install or repair your GPU's Vulkan driver, then reboot.")
            except (OSError, subprocess.TimeoutExpired) as exc:
                add("fail", "Vulkan", str(exc), "Run `vulkaninfo --summary` in a terminal to see the error.")
        else:
            add("info", "Vulkan", "vulkaninfo isn't installed, so Goop can't confirm Vulkan works",
                "Install it to enable this check: sudo dnf install vulkan-tools")
        free_targets = [path for path in (game_dir if game_ok else "", os.path.expanduser("~")) if path]
        lowest = None
        for path in dict.fromkeys(free_targets):
            try:
                free = shutil.disk_usage(path).free
            except OSError:
                continue
            if lowest is None or free < lowest[0]:
                lowest = (free, path)
        if lowest:
            free_gb = lowest[0] / (1024 ** 3)
            add("ok" if free_gb >= 10 else "warn", "Free disk space", f"{free_gb:.0f} GB free on the drive with {('the game' if lowest[1] == game_dir else 'your home folder')}",
                "Free up space: shader caches and saves need room, and a full disk crashes games.")
        audio = shutil.which("wpctl") or shutil.which("pactl")
        add("ok" if audio else "info", "Audio", "PipeWire / PulseAudio tools found" if audio else "wpctl and pactl not found",
            "Install wireplumber so Goop can help diagnose sound problems.")
        if inputs.get("gamemode"):
            add("ok" if shutil.which("gamemoderun") else "fail", "GameMode", "gamemoderun found" if shutil.which("gamemoderun") else "Turned on, but gamemoderun is missing",
                "Install it (sudo dnf install gamemode) or turn it off in Settings → Launch.")
        if inputs.get("mangohud"):
            add("ok" if shutil.which("mangohud") else "fail", "MangoHud", "mangohud found" if shutil.which("mangohud") else "Turned on, but mangohud is missing",
                "Install it (sudo dnf install mangohud) or turn it off in Settings → Launch.")
        ntsync_status, ntsync_detail, ntsync_fix = self._ntsync_check(inputs)
        add(ntsync_status, "Faster thread syncing (NTSYNC)", ntsync_detail, ntsync_fix)
        identity = self._collect_system_identity()
        replay, layer = self._find_fossilize_replay(), self._find_fossilize_layer()
        add("ok" if replay and layer else "info", "Shader pre-compiler",
            "Fossilize layer and fossilize-replay found" if replay and layer else
            "Fossilize isn't installed, so shaders can't be precompiled yet (the dedicated cache still works)",
            "Install Valve's Fossilize (layer + fossilize-replay) to enable precompiling.")
        add("info", "System", f"{identity.get('os_name', 'Linux')} · kernel {identity.get('kernel', 'unknown')}")
        marker = {"ok": "OK", "warn": "CHECK", "fail": "CHECK", "info": "INFO"}
        report = {
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "goop_version": GOOP_VERSION,
            "hardware": identity,
            "checks": [f"[{marker[item['status']]}] {item['title']}: {item['detail']}" for item in items],
            "items": items,
        }
        return items, report

    def diagnose_log_excerpt(self):
        text = self.compatibility_log_input.get("1.0", "end").strip()
        for widget in self.diag_explain_frame.winfo_children():
            widget.destroy()
        if not text:
            results = [("info", "Nothing to explain yet", "Paste part of a log above, or click Use activity log.", [])]
        else:
            found = _match_known_messages(text)
            if found:
                results = [
                    ("fail" if item["severity"] == "Error" else "warn" if item["severity"] == "Warning" else "info",
                     item["title"], item["details"], item["actions"]) for item in found
                ]
                order = {"fail": 0, "warn": 1, "info": 2}
                results.sort(key=lambda result: order[result[0]])
            else:
                results = [("info", "No known problem found",
                            "Goop doesn't guess. Look for the first error before the failure, and include the last 30-50 log lines and whether the game window appeared when asking for help.", [])]
        labels = {"fail": ("Error", DANGER), "warn": ("Warning", WARNING), "info": ("Info", ACCENT)}
        for index, (tone, title, detail, actions) in enumerate(results):
            label, color = labels[tone]
            card = ctk.CTkFrame(self.diag_explain_frame, fg_color=INPUT_BG, corner_radius=12)
            card.grid(row=index, column=0, sticky="ew", pady=(0, 8))
            card.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(card, text=label, height=24, width=74, corner_radius=12, fg_color=_blend(INPUT_BG, color, 0.18), text_color=color,
                         font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold")).grid(row=0, column=0, sticky="nw", padx=(14, 10), pady=12)
            ctk.CTkLabel(card, text=title, text_color=TEXT, anchor="w", font=ctk.CTkFont(family=UI_FONT, size=14, weight="bold")).grid(row=0, column=1, sticky="w", pady=(12, 0), padx=(0, 14))
            ctk.CTkLabel(card, text=detail, text_color=TEXT_MUTED, anchor="w", justify="left", wraplength=580,
                         font=(UI_FONT, 12)).grid(row=1, column=1, sticky="w", padx=(0, 14), pady=(2, 4 if actions else 12))
            for action_index, action in enumerate(actions):
                ctk.CTkLabel(card, text="→ " + action.replace("`", ""), text_color=TEXT, anchor="w", justify="left", wraplength=580,
                             font=(UI_FONT, 12)).grid(row=2 + action_index, column=1, sticky="w", padx=(0, 14),
                                                      pady=(2, 12 if action_index == len(actions) - 1 else 0))

    def diagnose_console_log(self):
        """Send the end of the activity log to Setup > Troubleshoot and explain it."""
        lines = self.log_box.get("1.0", "end").strip().splitlines()[-400:]
        if not lines:
            self.log("ℹ️ The activity log is empty; there is nothing to diagnose yet.")
            return
        self.compatibility_log_input.delete("1.0", "end")
        self.compatibility_log_input.insert("1.0", "\n".join(lines))
        self.switch_view("🛠 Compatibility")
        self._toggle_explainer(True)
        self.diagnose_log_excerpt()

    def _log_auto_diagnosis(self, lines):
        """After a failed run, point out known error signatures found in its output."""
        findings = [
            item for item in _match_known_messages("\n".join(lines or []))
            if not item["severity"].startswith("Informational")
        ]
        if findings:
            self.log("🔎 Goop recognized known problems in that run's output:")
            for item in findings:
                self.log(f"   • {item['title']} — {item['actions'][0]}")
            self.log("   Click Diagnose in the activity log, or open Settings → Troubleshoot, for details.")
        else:
            self.log("🔎 No known error signature matched that run. Click Diagnose to review the output, and look for the first error before the failure.")
        if not (getattr(self, "_cli_launch", False) and LAUNCH_OPTIONS["exit_on_close"]):  # Goop is about to close then
            self._ui_call(lambda: self._show_crash_help(findings))

    def _show_crash_help(self, findings, waited=0):
        """Right after a crash: what went wrong and what to try, in plain words."""
        try:
            hidden = self.state() == "iconic" or not self.winfo_viewable()
        except tkinter.TclError:
            return
        if hidden or self._pad_overlay_open():
            if waited < 600 and not self.closing:  # wait until Goop is back on screen
                self.after(1000, lambda: self._show_crash_help(findings, waited + 1))
            return
        if findings:
            tips = "\n\n".join(f"• {item['title']}\n   {item['actions'][0]}" for item in findings[:2])
            message = f"Goop found what probably went wrong:\n\n{tips}"
        else:
            message = ("Goop didn't recognize the error. Run checks looks for missing or broken parts, "
                       "and the activity log has the game's last messages.")
        choice = self._goop_dialog("The game crashed", message, ("See details", "Run checks", "Close"), default=0, cancel=2)
        if choice == 0:
            self.diagnose_console_log()
        elif choice == 1:
            self.switch_view("🧰 Setup", section="troubleshoot")

    def _pad_overlay_open(self):
        return bool(getattr(self, "_pad_overlays", None)) and self._pad_overlay() is not None

    def export_diagnostic_report(self):
        report = getattr(self, "last_diagnostic_report", None)
        if not report:
            try:
                _checks, report = self._compute_compatibility_checks(self._gather_compat_inputs())
            except Exception as exc:
                self.log(f"❌ Could not build the diagnostic report: {exc}")
                return
            self.last_diagnostic_report = report
        path = filedialog.asksaveasfilename(
            title="Export Goop diagnostic report", defaultextension=".json",
            initialfile="goop_gta_vi_diagnostics.json", filetypes=[("JSON files", "*.json")]
        )
        if not path:
            return
        try:
            # Home-folder paths are written as ~ so the file is safer to share.
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(_scrub_home(report), handle, indent=2)
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
            self.log(f"✅ Diagnostic report exported to {path}")
        except OSError as exc:
            self.log(f"❌ Could not export diagnostic report: {exc}")

    @staticmethod
    def _read_text_file(path):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                return handle.read().strip()
        except (OSError, UnicodeError):
            return ""

    @classmethod
    def _read_int_file(cls, path):
        raw = cls._read_text_file(path)
        try:
            return int(raw, 0) if raw.lower().startswith("0x") else int(raw)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _read_cpu_counters():
        try:
            with open("/proc/stat", "r", encoding="ascii") as handle:
                fields = handle.readline().split()
            if not fields or fields[0] != "cpu":
                return None
            values = [int(value) for value in fields[1:]]
            total = sum(values)
            idle = (values[3] if len(values) > 3 else 0) + (values[4] if len(values) > 4 else 0)
            return total, idle
        except (OSError, ValueError, IndexError):
            return None

    def _read_memory_metrics(self):
        values = {}
        try:
            with open("/proc/meminfo", "r", encoding="ascii") as handle:
                for line in handle:
                    if ":" not in line:
                        continue
                    key, rest = line.split(":", 1)
                    parts = rest.split()
                    if parts and key in {"MemTotal", "MemAvailable"}:
                        values[key] = int(parts[0]) * 1024
        except (OSError, ValueError):
            return None, None, None
        total = values.get("MemTotal")
        available = values.get("MemAvailable")
        if not total or available is None:
            return None, None, None
        used = max(0, total - available)
        return used, total, (used / total * 100.0 if total else None)

    def _read_process_group_metrics(self, pgid):
        if not pgid:
            return None, None
        ticks = 0
        rss_pages = 0
        found = False
        page_size = os.sysconf("SC_PAGE_SIZE")
        try:
            entries = os.listdir("/proc")
        except OSError:
            return None, None
        for entry in entries:
            if not entry.isdigit():
                continue
            stat_text = self._read_text_file(f"/proc/{entry}/stat")
            if not stat_text:
                continue
            # The comm field is parenthesized and may itself contain spaces or ')'.
            close_paren = stat_text.rfind(")")
            if close_paren < 0:
                continue
            fields = stat_text[close_paren + 1:].split()  # starts with field 3 (state)
            if len(fields) < 22:
                continue
            try:
                process_group = int(fields[2])  # stat field 5: pgrp
                if process_group != int(pgid):
                    continue
                ticks += int(fields[11]) + int(fields[12])  # utime + stime
                rss_pages += max(0, int(fields[21]))  # resident pages
                found = True
            except (ValueError, IndexError):
                continue
        if not found:
            return None, None
        return ticks, rss_pages * page_size

    def _amd_card_paths(self):
        """AMD cards in /sys/class/drm (cached for a minute; they don't change while running)."""
        cache = getattr(self, "_amd_cards_cache", None)
        if cache and time.monotonic() - cache[0] < 60:
            return cache[1]
        cards = [card for card in glob.glob("/sys/class/drm/card[0-9]*")
                 if "-" not in os.path.basename(card)  # skip connectors such as card1-DP-1
                 and self._read_text_file(os.path.join(card, "device", "vendor")).lower() == "0x1002"]
        self._amd_cards_cache = (time.monotonic(), cards)
        return cards

    def _amd_temp_sensor(self, device_path):
        """(sensor file, label) for the GPU temperature, found once per device."""
        cache = self.__dict__.setdefault("_amd_sensor_cache", {})
        if device_path in cache:
            return cache[device_path]
        found = (None, None)
        for hwmon in glob.glob(os.path.join(device_path, "hwmon", "hwmon*")):
            selected, selected_label = None, None
            for sensor_file in sorted(glob.glob(os.path.join(hwmon, "temp*_input"))):
                label = self._read_text_file(sensor_file[:-6] + "_label")
                if selected is None:
                    selected, selected_label = sensor_file, label or "AMD hwmon sensor"
                if label and any(term in label.lower() for term in ("edge", "gpu", "junction")):
                    selected, selected_label = sensor_file, label
                    break
            if selected:
                found = (selected, selected_label)
                break
        cache[device_path] = found
        return found

    def _read_amd_gpu_metrics(self):
        candidates = []
        for card_path in self._amd_card_paths():
            device_path = os.path.join(card_path, "device")
            total = self._read_int_file(os.path.join(device_path, "mem_info_vram_total"))
            used = self._read_int_file(os.path.join(device_path, "mem_info_vram_used"))
            busy = self._read_int_file(os.path.join(device_path, "gpu_busy_percent"))
            product = self._read_text_file(os.path.join(device_path, "product_name"))
            if not product:
                device_id = self._read_text_file(os.path.join(device_path, "device"))
                product = f"AMD GPU {device_id}" if device_id else os.path.basename(card_path)
            temperature = None
            temperature_label = "AMD hwmon sensor"
            sensor, sensor_label = self._amd_temp_sensor(device_path)
            if sensor:
                raw_temp = self._read_int_file(sensor)
                if raw_temp is not None:
                    temperature = raw_temp / 1000.0
                    temperature_label = sensor_label or temperature_label
            candidates.append({
                "name": product,
                "vendor": "AMD",
                "driver": "amdgpu",
                "vram_total": total,
                "vram_used": used,
                "busy": max(0, min(100, busy)) if busy is not None else None,
                "temperature": temperature,
                "temperature_label": temperature_label,
                "card": os.path.basename(card_path),
            })
        if not candidates:
            return None
        # Prefer the discrete AMD adapter with the largest exposed VRAM pool.
        return max(candidates, key=lambda item: item.get("vram_total") or 0)

    def _query_nvidia_gpu_metrics(self, timeout=1.5):
        executable = shutil.which("nvidia-smi")
        if not executable:
            return None
        query = [
            executable,
            "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total,driver_version",
            "--format=csv,noheader,nounits",
        ]
        result = subprocess.run(query, capture_output=True, text=True, timeout=timeout, check=False)
        if result.returncode != 0:
            raise RuntimeError((result.stderr or "nvidia-smi returned an error").strip())
        rows = []
        for line in result.stdout.splitlines():
            fields = [part.strip() for part in line.split(",")]
            if len(fields) < 6:
                continue

            def number(value):
                value = value.strip()
                if value.lower() in {"n/a", "[n/a]", "not supported", "[not supported]", ""}:
                    return None
                try:
                    parsed = float(value)
                    return parsed if math.isfinite(parsed) else None
                except ValueError:
                    return None

            used_mb, total_mb = number(fields[3]), number(fields[4])
            rows.append({
                "name": fields[0] or "NVIDIA GPU",
                "vendor": "NVIDIA",
                "driver": fields[5] or "Unknown",
                "busy": number(fields[1]),
                "temperature": number(fields[2]),
                "temperature_label": "NVIDIA GPU temperature",
                "vram_used": int(used_mb * 1024 * 1024) if used_mb is not None else None,
                "vram_total": int(total_mb * 1024 * 1024) if total_mb is not None else None,
            })
        return max(rows, key=lambda item: item.get("vram_total") or 0) if rows else None

    def _refresh_nvidia_gpu_cache(self):
        try:
            metrics = self._query_nvidia_gpu_metrics()
        except (OSError, subprocess.TimeoutExpired, RuntimeError):
            metrics = None
        with self._nvidia_gpu_lock:
            if metrics is not None:
                self._nvidia_gpu_cache = metrics
            self._nvidia_gpu_cache_time = time.monotonic()
            self._nvidia_gpu_refreshing = False

    def _read_nvidia_gpu_metrics(self, blocking=False):
        """Use nvidia-smi without blocking the one-second GUI refresh loop."""
        if not shutil.which("nvidia-smi"):
            return None
        if not hasattr(self, "_nvidia_gpu_lock"):
            self._nvidia_gpu_lock = threading.Lock()
            self._nvidia_gpu_cache = None
            self._nvidia_gpu_cache_time = 0.0
            self._nvidia_gpu_refreshing = False

        now = time.monotonic()
        with self._nvidia_gpu_lock:
            cache = dict(self._nvidia_gpu_cache) if self._nvidia_gpu_cache else None
            fresh = cache is not None and now - self._nvidia_gpu_cache_time < 2.0
            if not blocking and fresh:
                return cache
            if not blocking and not self._nvidia_gpu_refreshing and now - self._nvidia_gpu_cache_time >= 2.0:
                self._nvidia_gpu_refreshing = True
                threading.Thread(target=self._refresh_nvidia_gpu_cache, daemon=True).start()
                return cache

        if blocking:
            try:
                metrics = self._query_nvidia_gpu_metrics(timeout=2.5)
            except (OSError, subprocess.TimeoutExpired, RuntimeError):
                return cache
            if metrics is not None:
                with self._nvidia_gpu_lock:
                    self._nvidia_gpu_cache = metrics
                    self._nvidia_gpu_cache_time = time.monotonic()
                return dict(metrics)
        return cache

    def _read_sysfs_gpu_identity(self):
        """Fallback identity for Intel/NVIDIA/AMD adapters even without vendor tools."""
        vendor_names = {"0x1002": "AMD", "0x10de": "NVIDIA", "0x8086": "Intel"}
        candidates = []
        for card_path in glob.glob("/sys/class/drm/card[0-9]*"):
            device_path = os.path.join(card_path, "device")
            vendor_id = self._read_text_file(os.path.join(device_path, "vendor")).lower()
            vendor_name = vendor_names.get(vendor_id)
            if not vendor_name:
                continue
            product = self._read_text_file(os.path.join(device_path, "product_name"))
            device_id = self._read_text_file(os.path.join(device_path, "device"))
            if not product:
                product = f"{vendor_name} GPU {device_id}" if device_id else f"{vendor_name} GPU"
            try:
                driver = os.path.basename(os.path.realpath(os.path.join(device_path, "driver"))) or "Unknown"
            except OSError:
                driver = "Unknown"
            candidates.append({
                "name": product,
                "vendor": vendor_name,
                "driver": driver,
                "vram_total": self._read_int_file(os.path.join(device_path, "mem_info_vram_total")),
                "vram_used": self._read_int_file(os.path.join(device_path, "mem_info_vram_used")),
                "busy": self._read_int_file(os.path.join(device_path, "gpu_busy_percent")),
                "temperature": None,
                "temperature_label": "Driver temperature telemetry unavailable",
            })
        return max(candidates, key=lambda item: item.get("vram_total") or 0) if candidates else None

    def _read_gpu_metrics(self, blocking=False):
        """Choose the highest-memory visible adapter, with AMD, NVIDIA and sysfs support."""
        candidates = []
        amd = self._read_amd_gpu_metrics()
        if amd:
            candidates.append(amd)
        nvidia = self._read_nvidia_gpu_metrics(blocking=blocking)
        if nvidia:
            candidates.append(nvidia)
        if candidates:
            return max(candidates, key=lambda item: item.get("vram_total") or 0)
        return self._read_sysfs_gpu_identity()

    @staticmethod
    def _is_generic_gpu_name(value):
        name = str(value or "").strip().casefold()
        return not name or name in {"unknown gpu", "amd gpu", "nvidia gpu", "intel gpu"} or bool(
            re.fullmatch(r"(?:amd|nvidia|intel) gpu (?:0x)?[0-9a-f]+", name)
        )

    @staticmethod
    def _format_bytes_gib(value):
        if value is None:
            return "Unavailable"
        return f"{value / (1024 ** 3):.1f} GB"

    @staticmethod
    def _format_duration(seconds):
        seconds = max(0, int(seconds or 0))
        hours, remainder = divmod(seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    def _start_performance_session(self, runner_file, game_exe, benchmark_profile="", benchmark_scenario="", benchmark_warmup_seconds=60, launch_configuration=None):
        with self.perf_lock:
            self.perf_fps_samples.clear()
            self.perf_frame_samples.clear()
            self.perf_frame_stats = {}
            self.perf_history.clear()
            self.perf_runner_gpu_pct = None
            self.perf_runner_vram_used_mb = None
            self._group_cpu_previous = None
            self.perf_session = {
                "active": True,
                "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "started_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "started_monotonic": time.monotonic(),
                "port": self.preset_var.get(),
                "runner_file": runner_file,
                "game_exe": game_exe,
                "benchmark_profile": benchmark_profile.strip(),
                "benchmark_scenario": benchmark_scenario.strip(),
                "benchmark_warmup_seconds": benchmark_warmup_seconds,
                "launch_configuration": launch_configuration or {},
                "hardware_identity": self._collect_system_identity(),
                "observed_game_settings": {},
                "port_version": None,
                "pgid": None,
                "fps_samples": [],
                "frame_stats_samples": [],
                "mangohud_requested": bool(launch_configuration.get("mangohud_requested", False)) if isinstance(launch_configuration, dict) else False,
                "gamemode_requested": bool(launch_configuration.get("gamemode_requested", False)) if isinstance(launch_configuration, dict) else False,
                "mangohud_csv_dir": launch_configuration.get("mangohud_csv_dir") if isinstance(launch_configuration, dict) else None,
                "mangohud_summary": None,
            }
        self._ui_call(self._render_performance_metrics)

    # About two hours of once-per-second runner telemetry per session.
    SESSION_FPS_SAMPLE_CAP = 7200
    SESSION_FRAME_SAMPLE_CAP = 7200

    def _capture_runner_telemetry(self, message):
        clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", str(message))
        fps_match = re.search(r"(?P<fps>\d+(?:\.\d+)?)\s+fps,\s*(?P<ms>\d+(?:\.\d+)?)\s*ms/frame", clean, re.I)
        frame_match = re.search(
            r"median\s+(\d+(?:\.\d+)?).*?95th percentile\s+(\d+(?:\.\d+)?).*?99th\s+(\d+(?:\.\d+)?)",
            clean, re.I
        )
        gpu_match = re.search(r"card about\s+(\d+(?:\.\d+)?)%\s+busy", clean, re.I)
        vram_match = re.search(r"card's own in use\s+(\d+(?:\.\d+)?)\s+MB", clean, re.I)
        version_match = re.search(r"\blarp\s+build\s+(v?\d+(?:\.\d+){1,3}(?:[-+][A-Za-z0-9._-]+)?)", clean, re.I)
        adapter_match = re.search(
            r"selected high-performance adapter\s+adapter=(?P<name>.+?)\s+vendor=(?P<vendor>0x[0-9a-f]+).*?vram_mb=(?P<vram>\d+)",
            clean, re.I,
        )
        options_match = re.search(r"options set:\s*(?:\d+\s+of\s+\d+\s+options set:\s*)?([^;]+)", clean, re.I)
        fixed_match = re.search(r"fixed by the environment:\s*([^;]+)", clean, re.I)
        observed_settings = {}
        for captured in (options_match.group(1) if options_match else "", fixed_match.group(1) if fixed_match else ""):
            for fragment in captured.split(","):
                if "=" in fragment:
                    key, value = fragment.split("=", 1)
                    key = key.strip().lower()
                    value = value.strip()
                    if re.fullmatch(r"[a-z][a-z0-9_]*", key) and value:
                        observed_settings[key] = value
        with self.perf_lock:
            if fps_match:
                sample = {
                    "time": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "elapsed_seconds": max(0.0, time.monotonic() - self.perf_session.get("started_monotonic", time.monotonic())) if self.perf_session else 0.0,
                    "fps": float(fps_match.group("fps")),
                    "frame_ms": float(fps_match.group("ms")),
                }
                self.perf_fps_samples.append(sample)
                if self.perf_session and self.perf_session.get("active"):
                    self.perf_session["fps_samples"].append(sample)
                    # The old 600-sample cap silently dropped the start of any run
                    # longer than ~10 minutes, so long benchmarks only averaged their end.
                    if len(self.perf_session["fps_samples"]) > self.SESSION_FPS_SAMPLE_CAP:
                        del self.perf_session["fps_samples"][:-self.SESSION_FPS_SAMPLE_CAP]
            if frame_match:
                frame_sample = {
                    "time": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "elapsed_seconds": max(0.0, time.monotonic() - self.perf_session.get("started_monotonic", time.monotonic())) if self.perf_session else 0.0,
                    "median_ms": float(frame_match.group(1)),
                    "p95_ms": float(frame_match.group(2)),
                    "p99_ms": float(frame_match.group(3)),
                }
                self.perf_frame_stats = {key: value for key, value in frame_sample.items() if key != "time"}
                self.perf_frame_samples.append(frame_sample)
                if self.perf_session and self.perf_session.get("active"):
                    self.perf_session["frame_stats_samples"].append(frame_sample)
                    if len(self.perf_session["frame_stats_samples"]) > self.SESSION_FRAME_SAMPLE_CAP:
                        del self.perf_session["frame_stats_samples"][:-self.SESSION_FRAME_SAMPLE_CAP]
            if version_match and self.perf_session and self.perf_session.get("active"):
                self.perf_session["port_version"] = version_match.group(1)
            if adapter_match and self.perf_session and self.perf_session.get("active"):
                vendor_names = {"0x1002": "AMD", "0x10de": "NVIDIA", "0x8086": "Intel"}
                self.perf_session["observed_gpu_adapter"] = {
                    "name": adapter_match.group("name").strip(),
                    "vendor": vendor_names.get(adapter_match.group("vendor").lower(), "Unknown"),
                    "vendor_id": adapter_match.group("vendor").lower(),
                    "vram_bytes": int(adapter_match.group("vram")) * 1024 * 1024,
                }
            if observed_settings and self.perf_session and self.perf_session.get("active"):
                self.perf_session.setdefault("observed_game_settings", {}).update(observed_settings)
            if gpu_match:
                self.perf_runner_gpu_pct = float(gpu_match.group(1))
            if vram_match:
                self.perf_runner_vram_used_mb = float(vram_match.group(1))

    def _collect_performance_metrics(self):
        cpu_usage = None
        current_cpu = self._read_cpu_counters()
        if current_cpu and self._cpu_previous:
            total_delta = current_cpu[0] - self._cpu_previous[0]
            idle_delta = current_cpu[1] - self._cpu_previous[1]
            if total_delta > 0:
                cpu_usage = max(0.0, min(100.0, (total_delta - idle_delta) / total_delta * 100.0))
        if current_cpu:
            self._cpu_previous = current_cpu

        ram_used, ram_total, ram_percent = self._read_memory_metrics()
        gpu = self._read_gpu_metrics()
        with self.perf_lock:
            if self.perf_session and self.perf_session.get("active"):
                identity = self.perf_session.setdefault("hardware_identity", {})
                observed_adapter = self.perf_session.get("observed_gpu_adapter")
                if isinstance(observed_adapter, dict):
                    identity["gpu_model"] = observed_adapter.get("name") or identity.get("gpu_model")
                    identity["gpu_vendor"] = observed_adapter.get("vendor") or identity.get("gpu_vendor")
                    identity["gpu_vram_bytes"] = observed_adapter.get("vram_bytes") or identity.get("gpu_vram_bytes")
                elif gpu and self._is_generic_gpu_name(identity.get("gpu_model")) and not self._is_generic_gpu_name(gpu.get("name")):
                    # NVIDIA's nvidia-smi probe is asynchronous. Upgrade the early
                    # sysfs fallback once its exact adapter name becomes available.
                    identity["gpu_model"] = gpu.get("name")
                    identity["gpu_vendor"] = gpu.get("vendor") or identity.get("gpu_vendor")
                    identity["gpu_driver"] = gpu.get("driver") or identity.get("gpu_driver")
                    identity["gpu_vram_bytes"] = gpu.get("vram_total") or identity.get("gpu_vram_bytes")
            session = dict(self.perf_session) if self.perf_session else None
            fps_samples = list(self.perf_fps_samples)
            frame_stats = dict(self.perf_frame_stats)
            fallback_gpu_pct = self.perf_runner_gpu_pct
            fallback_vram = self.perf_runner_vram_used_mb
        process_cpu = None
        process_memory = None
        pgid = session.get("pgid") if session and session.get("active") else None
        if pgid:
            group_ticks, group_memory = self._read_process_group_metrics(pgid)
            process_memory = group_memory
            if group_ticks is not None and current_cpu and self._group_cpu_previous:
                group_delta = group_ticks - self._group_cpu_previous[0]
                total_delta = current_cpu[0] - self._group_cpu_previous[1]
                if total_delta > 0:
                    process_cpu = max(0.0, group_delta / total_delta * (os.cpu_count() or 1) * 100.0)
            if group_ticks is not None and current_cpu:
                self._group_cpu_previous = (group_ticks, current_cpu[0])
        else:
            self._group_cpu_previous = None

        fps_values = [sample["fps"] for sample in fps_samples if isinstance(sample, dict) and "fps" in sample]
        latest_fps = fps_values[-1] if fps_values else None
        average_fps = sum(fps_values) / len(fps_values) if fps_values else None
        active = bool(session and session.get("active"))
        elapsed = (time.monotonic() - session.get("started_monotonic", time.monotonic())) if active else (session.get("duration_seconds") if session else None)

        gpu_name = gpu.get("name") if gpu else "No supported GPU telemetry source found"
        gpu_busy = gpu.get("busy") if gpu else None
        gpu_temperature = gpu.get("temperature") if gpu else None
        gpu_temperature_label = gpu.get("temperature_label") if gpu else ""
        vram_used = gpu.get("vram_used") if gpu else None
        vram_total = gpu.get("vram_total") if gpu else None
        observed_adapter = (session or {}).get("observed_gpu_adapter") if isinstance(session, dict) else None
        if isinstance(observed_adapter, dict):
            # Prefer the adapter the game layer says it actually selected. The
            # host's largest-visible-GPU heuristic can be wrong on multi-GPU PCs.
            gpu_name = observed_adapter.get("name") or gpu_name
            if fallback_gpu_pct is not None:
                gpu_busy = fallback_gpu_pct
            if fallback_vram is not None:
                vram_used = int(fallback_vram * 1024 * 1024)
            vram_total = observed_adapter.get("vram_bytes") or vram_total
            detected_name = str((gpu or {}).get("name") or "").casefold()
            selected_name = str(observed_adapter.get("name") or "").casefold()
            if gpu_temperature is not None and detected_name and selected_name and detected_name != selected_name:
                gpu_temperature = None
                gpu_temperature_label = "Temperature telemetry belongs to a different detected adapter; game-selected adapter temperature is unavailable"
        else:
            if gpu_busy is None:
                gpu_busy = fallback_gpu_pct
            if vram_used is None and fallback_vram is not None:
                vram_used = int(fallback_vram * 1024 * 1024)
        if not vram_total and vram_used is not None:
            vram_total = None

        metrics = {
            "active": active,
            "session": session,
            "elapsed": elapsed,
            "fps": latest_fps,
            "fps_average": average_fps,
            "fps_count": len(fps_values),
            "frame_stats": frame_stats,
            "mangohud_summary": (session or {}).get("mangohud_summary") if isinstance(session, dict) else None,
            "cpu": cpu_usage,
            "process_cpu": process_cpu,
            "ram_used": ram_used,
            "ram_total": ram_total,
            "ram_percent": ram_percent,
            "process_memory": process_memory,
            "gpu_name": gpu_name,
            "gpu_busy": gpu_busy,
            "gpu_temperature": gpu_temperature,
            "gpu_temperature_label": gpu_temperature_label,
            "vram_used": vram_used,
            "vram_total": vram_total,
        }
        if active:
            with self.perf_lock:
                self.perf_history.append({
                    "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "elapsed_seconds": max(0.0, time.monotonic() - session.get("started_monotonic", time.monotonic())),
                    "cpu_percent": cpu_usage,
                    "game_cpu_percent": process_cpu,
                    "ram_used_bytes": ram_used,
                    "game_memory_bytes": process_memory,
                    "gpu_percent": gpu_busy,
                    "gpu_temp_c": metrics["gpu_temperature"],
                    "vram_used_bytes": vram_used,
                    "fps": latest_fps,
                })
        return metrics

    def _render_performance_metrics(self, metrics=None):
        """Once a second while the Performance page shows: keep the live session's card and view fresh."""
        if not hasattr(self, "perf_list"):
            return
        self._perf_live_tick = (self._perf_live_tick + 1) % 5
        if self._perf_live_tick == 0 or metrics is None:
            self._render_history_list()
            if getattr(self, "_perf_selected_live", False):
                self._perf_show_selected()
        if self.perf_pal is not None and self._in_view("📊 Performance"):
            self._perf_pal_tick()

    @staticmethod
    def _mangohud_number(value):
        if value is None:
            return None
        text_value = str(value).strip()
        if not text_value or text_value.casefold() in {"n/a", "na", "none", "-", "nan", "inf", "infinity"}:
            return None
        try:
            number = float(text_value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None

    @staticmethod
    def _percentile_nearest_rank(values, percentile):
        if not values:
            return None
        ordered = sorted(float(value) for value in values)
        index = max(0, min(len(ordered) - 1, math.ceil(percentile * len(ordered)) - 1))
        return ordered[index]

    @staticmethod
    def _build_mangohud_config(csv_dir):
        """Build a private MangoHud config with a standard, parseable CSV header."""
        return "\n".join([
            "autostart_log=1",
            "log_duration=0",
            "log_interval=0",
            f"output_folder={csv_dir}",
            # Keep the standard CSV format: log_versioning adds metadata rows
            # ahead of the column header and has varied across MangoHud versions.
            "benchmark_percentiles=99,AVG,1,0.1",
            "fps",
            "frametime",
            "gpu_stats",
            "gpu_temp",
            "cpu_stats",
            "cpu_temp",
            "vram",
            "ram",
            "",
        ])

    def _import_mangohud_csv(self, session):
        """Import one best-matching MangoHud CSV; never merge multiple process logs.

        Some MangoHud builds prepend version/system metadata before the CSV column
        header. Scan for the actual metric header rather than assuming it is row 1.
        """
        csv_dir = session.get("mangohud_csv_dir") if isinstance(session, dict) else None
        if not csv_dir or not os.path.isdir(csv_dir):
            return None

        frame_header_names = {"frametime", "frame_time", "frametime_ms"}
        fps_header_names = {"fps", "framerate"}
        candidates = []
        for path in glob.glob(os.path.join(csv_dir, "*.csv")):
            try:
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    header = None
                    row_reader = csv.reader(handle)
                    # Metadata/version rows are ignored until the real metric
                    # header is found. Requiring at least two fields avoids
                    # mistaking a one-cell note for a CSV header.
                    for row in row_reader:
                        normalized = {str(name).strip().casefold() for name in row if name is not None}
                        if len(row) >= 2 and (normalized & frame_header_names or normalized & fps_header_names):
                            header = row
                            break
                    if not header:
                        continue
                    names = {
                        str(name).strip().casefold(): name
                        for name in header if name is not None
                    }
                    frame_key = next((names[key] for key in frame_header_names if key in names), None)
                    fps_key = next((names[key] for key in fps_header_names if key in names), None)
                    if not frame_key and not fps_key:
                        continue

                    frame_times = []
                    fps_values = []
                    elapsed_ms = 0.0
                    warmup_ms = max(0, int(session.get("benchmark_warmup_seconds", 0) or 0)) * 1000
                    reader = csv.DictReader(handle, fieldnames=header)
                    for row in reader:
                        frame_ms = self._mangohud_number(row.get(frame_key)) if frame_key else None
                        fps = self._mangohud_number(row.get(fps_key)) if fps_key else None
                        if frame_ms is not None and 0 < frame_ms <= 10000:
                            # Exclude the frame that crosses the warm-up boundary;
                            # only frames that begin after warm-up enter the result.
                            after_warmup = elapsed_ms >= warmup_ms
                            elapsed_ms += frame_ms
                            if after_warmup:
                                frame_times.append(frame_ms)
                                if fps is not None and 0 < fps <= 1000:
                                    fps_values.append(fps)
                        elif frame_ms is None and fps is not None and 0 < fps <= 1000:
                            # FPS-only logs cannot be warm-up filtered accurately without
                            # a timestamp/frame-time column. Do not include them when a
                            # warm-up was requested.
                            if warmup_ms == 0:
                                fps_values.append(fps)

                if frame_times or fps_values:
                    basename = os.path.basename(path)
                    lower_name = basename.casefold()
                    if "game_scarlett_master" in lower_name:
                        game_name_score = 2
                    elif "larp" in lower_name:
                        game_name_score = 1
                    else:
                        game_name_score = 0
                    try:
                        modified = os.path.getmtime(path)
                    except OSError:
                        modified = 0.0
                    candidates.append({
                        "path": path,
                        "name": basename,
                        "frame_times": frame_times,
                        "fps_values": fps_values,
                        "game_name_score": game_name_score,
                        "modified": modified,
                    })
            except (OSError, csv.Error, UnicodeError):
                continue

        if not candidates:
            return None

        # Prefer the actual game executable's log, then the LARP host process,
        # then the richest remaining trace. Never merge logs from helper processes.
        selected = max(
            candidates,
            key=lambda item: (
                item["game_name_score"],
                len(item["frame_times"]),
                len(item["fps_values"]),
                item["modified"],
            ),
        )
        all_frame_ms = selected["frame_times"]
        fps_values = selected["fps_values"]
        if not all_frame_ms and not fps_values:
            return None

        result = {
            "source": "MangoHud CSV",
            "csv_file": selected["name"],
            "warmup_seconds": max(0, int(session.get("benchmark_warmup_seconds", 0) or 0)),
            "frame_time_samples": len(all_frame_ms),
            "fps_samples": len(fps_values),
            "fps_average": None,
            "fps_median": None,
            "one_percent_low_fps": None,
            "p95_frame_ms": None,
            "p99_frame_ms": None,
            "confidence_threshold": MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS,
            "confidence_eligible": len(all_frame_ms) >= MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS,
            "method": "per-frame frametime column" if all_frame_ms else "FPS column only; no 1% low computed",
            "candidate_csv_count": len(candidates),
        }
        if all_frame_ms:
            mean_frame = statistics.mean(all_frame_ms)
            median_frame = statistics.median(all_frame_ms)
            p95_frame = self._percentile_nearest_rank(all_frame_ms, 0.95)
            p99_frame = self._percentile_nearest_rank(all_frame_ms, 0.99)
            slowest_count = max(1, math.ceil(len(all_frame_ms) * 0.01))
            slowest_mean_ms = statistics.mean(sorted(all_frame_ms, reverse=True)[:slowest_count])
            result.update({
                "fps_average": 1000.0 / mean_frame if mean_frame > 0 else None,
                "fps_median": 1000.0 / median_frame if median_frame > 0 else None,
                "one_percent_low_fps": 1000.0 / slowest_mean_ms if slowest_mean_ms > 0 else None,
                "p95_frame_ms": p95_frame,
                "p99_frame_ms": p99_frame,
            })
        elif fps_values:
            result["fps_average"] = statistics.mean(fps_values)
            result["fps_median"] = statistics.median(fps_values)
        return result

    def _finish_performance_session(self, token):
        with self.perf_lock:
            session_before_finish = self.perf_session
        # A launch rejected before its session started must not re-import the
        # previous run's MangoHud CSV or log warnings about it.
        if not session_before_finish or not session_before_finish.get("active"):
            return
        mangohud_summary = self._import_mangohud_csv(session_before_finish) if session_before_finish.get("mangohud_requested") else None
        if session_before_finish.get("mangohud_requested"):
            if not mangohud_summary:
                self.log("⚠️ MangoHud was enabled, but no usable CSV was found. Check that the Vulkan MangoHud layer is installed and enabled.")
            elif mangohud_summary.get("frame_time_samples", 0) < MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS:
                self.log(
                    f"ℹ️ MangoHud captured {mangohud_summary.get('frame_time_samples', 0)} post-warm-up frame-time samples; "
                    f"{MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS:,} are required for a confident 1% low."
                )
        with self.perf_lock:
            session = self.perf_session
            if not session or not session.get("active"):
                return
            session["active"] = False
            session["mangohud_summary"] = mangohud_summary
            session["ended_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
            session["duration_seconds"] = max(0.0, time.monotonic() - session.get("started_monotonic", time.monotonic()))
            warmup = max(0, int(session.get("benchmark_warmup_seconds", 60) or 0))
            all_fps_samples = [item for item in session.get("fps_samples", []) if isinstance(item, dict) and isinstance(item.get("fps"), (int, float))]
            fps_samples = [item for item in all_fps_samples if float(item.get("elapsed_seconds", 0)) >= warmup]
            fps_values = [float(item["fps"]) for item in fps_samples]
            hardware_samples = [item for item in list(self.perf_history) if float(item.get("elapsed_seconds", 0)) >= warmup]
            session["all_fps_sample_count"] = len(all_fps_samples)
            session["fps_sample_count"] = len(fps_values)
            session["fps_average"] = (sum(fps_values) / len(fps_values)) if fps_values else None
            session["fps_min_sample"] = min(fps_values) if fps_values else None
            session["fps_max_sample"] = max(fps_values) if fps_values else None
            session["fps_median_sample"] = statistics.median(fps_values) if fps_values else None
            frame_samples = [item for item in session.get("frame_stats_samples", []) if float(item.get("elapsed_seconds", 0)) >= warmup]
            p95_values = [item.get("p95_ms") for item in frame_samples if isinstance(item.get("p95_ms"), (int, float))]
            p99_values = [item.get("p99_ms") for item in frame_samples if isinstance(item.get("p99_ms"), (int, float))]
            session["latest_frame_pacing_ms"] = dict(self.perf_frame_stats)
            session["frame_pacing_window_count"] = len(frame_samples)
            session["benchmark_hardware_sample_count"] = len(hardware_samples)
            session["mean_reported_p95_ms"] = (sum(p95_values) / len(p95_values)) if p95_values else None
            session["mean_reported_p99_ms"] = (sum(p99_values) / len(p99_values)) if p99_values else None
            session["max_reported_p95_ms"] = max(p95_values) if p95_values else None
            session["max_reported_p99_ms"] = max(p99_values) if p99_values else None
            proc = token.get("process") if token else None
            session["runner_exit_code"] = getattr(proc, "returncode", None)
            session["stopped_by_user"] = bool(token and token.get("cancel_requested"))
            session["end_status"] = "Stopped by user" if session["stopped_by_user"] else (f"Exited with code {session['runner_exit_code']}" if session["runner_exit_code"] is not None else "Ended")
            session["hardware_sample_count"] = len(hardware_samples)
            session["hardware_samples"] = hardware_samples
            session.pop("started_monotonic", None)
            self.perf_session = session
            serializable = dict(session)
            serializable["fps_samples"] = list(session.get("fps_samples", []))
            # Only real play goes in the history: launches that crashed, failed or were
            # closed before the game got going would only clutter it.
            discard = not self._session_was_played(serializable)
        if discard:
            self.log("ℹ️ This run ended before the game really got going (a crash or quick exit), so it isn't kept on the Performance page.")
            if session.get("runner_exit_code") not in (None, 0) and not session.get("stopped_by_user"):
                self._pal_crash_react()
            self._ui_call(self._render_performance_metrics)
            return
        history_dir = SESSIONS_DIR
        try:
            os.makedirs(history_dir, mode=0o700, exist_ok=True)
            try:
                os.chmod(history_dir, 0o700)
            except OSError:
                pass
            safe_port = re.sub(r"[^A-Za-z0-9_-]+", "_", session.get("port", "GTA_VI"))[:32]
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            final_path = os.path.join(history_dir, f"{stamp}_{safe_port}.json")
            temp_path = final_path + ".tmp"
            with open(temp_path, "w", encoding="utf-8") as handle:
                json.dump(serializable, handle, indent=2)
            try:
                os.chmod(temp_path, 0o600)
            except OSError:
                pass
            os.replace(temp_path, final_path)
            try:
                os.chmod(final_path, 0o600)
            except OSError:
                pass
            self.log(f"📊 Performance session saved: {final_path}")
            exit_code, avg = session.get("runner_exit_code"), session.get("fps_average")
            if exit_code not in (None, 0) and not session["stopped_by_user"]:
                self._pal_crash_react()
            elif isinstance(avg, (int, float)):
                self._pal_react("Welcome back!")
            self._ui_call(lambda: self.refresh_benchmark_history(select_newest=True))
        except (OSError, TypeError, ValueError) as exc:
            self.log(f"⚠️ Could not save performance session history: {exc}")
        self._ui_call(self._render_performance_metrics)

    def _schedule_performance_refresh(self):
        if self.closing:
            return
        try:
            self._perf_refresh_after = self.after(1000, self._performance_refresh_tick)
        except Exception:
            self._perf_refresh_after = None

    def _performance_refresh_tick(self):
        if self.closing:
            return
        try:
            # Sample while a game session runs (its history depends on it) or the
            # Performance page is open; otherwise skip the /proc and sysfs reads.
            with self.perf_lock:
                session_active = bool(self.perf_session and self.perf_session.get("active"))
            if session_active or self._in_view("📊 Performance"):
                metrics = self._collect_performance_metrics()
                self._last_perf_metrics = metrics
            else:
                metrics = self._last_perf_metrics or {}
            if not getattr(self, "_window_active", True):
                pass  # out of view: keep recording, skip all redrawing
            elif self._current_view == "📊 Performance":
                self._render_performance_metrics(metrics)
                if metrics.get("active"):
                    self._live_insights_tick = (self._live_insights_tick + 1) % 5
                    if self._live_insights_tick == 0:
                        self._update_insights_panel()
            elif self._current_view == "🏠 Dashboard":
                self._refresh_dashboard_hero()
            if getattr(self, "_window_active", True):
                self._refresh_status_bar()
        except Exception as exc:
            # Telemetry failures should not crash the launcher.
            self.log(f"⚠️ Performance monitor read failed: {exc}")
        self._schedule_performance_refresh()

    def open_performance_history(self):
        folder = SESSIONS_DIR
        os.makedirs(folder, mode=0o700, exist_ok=True)
        try:
            os.chmod(folder, 0o700)
        except OSError:
            pass
        self._open_with_desktop(folder)

    def _open_with_desktop(self, path):
        """Open a file or folder with the desktop's default app (xdg-open)."""
        opener = shutil.which("xdg-open")
        if not opener:
            self.log(f"❌ xdg-open is not installed. Open this path manually: {path}")
            return
        try:
            subprocess.Popen([opener, path], start_new_session=True,
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError as exc:
            self.log(f"❌ Could not open {path}: {exc}")

    # ==================== BENCHMARK HISTORY & COMPARISON ====================
    @staticmethod
    def _benchmark_history_directory():
        return SESSIONS_DIR

    @staticmethod
    def _safe_number(value):
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None

    @staticmethod
    def _one_percent_low(p99_ms, fps_values, mango=None):
        """Estimate the 1% low FPS, best source first: MangoHud's per-frame log, then the
        port's own frame-time reports (1000 / its 99th-percentile frame time), then the
        slowest 1% of the FPS readings. Returns (fps, source) or (None, None)."""
        mango = mango if isinstance(mango, dict) else {}
        if mango.get("confidence_eligible") and isinstance(mango.get("one_percent_low_fps"), (int, float)):
            return float(mango["one_percent_low_fps"]), "MangoHud"
        p99_ms = [value for value in p99_ms if value > 0]
        if p99_ms:
            return 1000.0 / (sum(p99_ms) / len(p99_ms)), "the port's frame times"
        if len(fps_values) >= 30:  # needs a little history to mean anything
            slowest = sorted(fps_values)[:max(1, len(fps_values) // 100)]
            return sum(slowest) / len(slowest), "FPS readings"
        return None, None

    def _summarize_benchmark_session(self, session):
        warmup = max(0, int(session.get("benchmark_warmup_seconds", 0) or 0))
        all_fps_samples = [
            item for item in session.get("fps_samples", [])
            if isinstance(item, dict) and self._safe_number(item.get("fps")) is not None
        ]
        fps_sample_items = [item for item in all_fps_samples if float(item.get("elapsed_seconds", 0)) >= warmup]
        fps_samples = [float(item["fps"]) for item in fps_sample_items]
        stored_frame_windows = session.get("frame_stats_samples", [])
        frame_windows = [
            item for item in stored_frame_windows
            if isinstance(item, dict) and float(item.get("elapsed_seconds", 0)) >= warmup
        ]
        # Legacy V5.7 sessions stored only the latest window; use that only when
        # there is no per-window history at all, never when warm-up filtered it out.
        if not stored_frame_windows and warmup == 0 and isinstance(session.get("latest_frame_pacing_ms"), dict):
            # A legacy V5.7 session did not timestamp frame-pacing windows. It is
            # only safe to use its one stored window when no warm-up must be cut.
            frame_windows = [session["latest_frame_pacing_ms"]]
        hardware = [
            item for item in session.get("hardware_samples", [])
            if isinstance(item, dict) and float(item.get("elapsed_seconds", 0)) >= warmup
        ]

        def values(key):
            return [float(item[key]) for item in hardware if self._safe_number(item.get(key)) is not None]

        def mean(items):
            return sum(items) / len(items) if items else None

        def maximum(items):
            return max(items) if items else None

        p95 = [float(item["p95_ms"]) for item in frame_windows if self._safe_number(item.get("p95_ms")) is not None]
        p99 = [float(item["p99_ms"]) for item in frame_windows if self._safe_number(item.get("p99_ms")) is not None]
        config = session.get("launch_configuration") if isinstance(session.get("launch_configuration"), dict) else {}
        duration = self._safe_number(session.get("duration_seconds"))
        fps_average = mean(fps_samples)
        if fps_average is None and not all_fps_samples:
            # Legacy sessions without raw sample records retain their saved
            # post-warm-up aggregate. Never fall back when raw samples exist
            # but every one of them was discarded as warm-up.
            fps_average = self._safe_number(session.get("fps_average"))
        mango = session.get("mangohud_summary") if isinstance(session.get("mangohud_summary"), dict) else None
        mango_frames = int((mango or {}).get("frame_time_samples") or 0)
        mango_is_confident = (
            mango_frames >= MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS
            and bool((mango or {}).get("confidence_eligible"))
            and self._safe_number((mango or {}).get("fps_average")) is not None
        )
        benchmark_fps_average = (mango.get("fps_average") if mango_is_confident else fps_average) if mango else fps_average
        benchmark_fps_median = (mango.get("fps_median") if mango_is_confident else (statistics.median(fps_samples) if fps_samples else self._safe_number(session.get("fps_median_sample")))) if mango else (statistics.median(fps_samples) if fps_samples else self._safe_number(session.get("fps_median_sample")))
        benchmark_fps_count = mango_frames if mango_is_confident else (len(fps_samples) if fps_samples else int(session.get("fps_sample_count", 0) or 0))
        benchmark_fps_source = "MangoHud per-frame CSV" if mango_is_confident else "LARP reported telemetry windows"
        fps_median_value = statistics.median(fps_samples) if fps_samples else None

        def share(predicate):
            return (sum(1 for value in fps_samples if predicate(value)) / len(fps_samples) * 100.0) if fps_samples else None

        one_low, one_low_source = self._one_percent_low(p99, fps_samples, mango if mango_is_confident else None)

        return {
            "started_at": session.get("started_at", "Unknown date"),
            "ended_at": session.get("ended_at", ""),
            "port": session.get("port", "Unknown port"),
            "port_version": session.get("port_version") or config.get("runner_version") or "Unknown version",
            "profile": str(session.get("benchmark_profile") or "").strip(),
            "scenario": str(session.get("benchmark_scenario") or "").strip(),
            "warmup_seconds": warmup,
            "observed_game_settings": session.get("observed_game_settings", {}) if isinstance(session.get("observed_game_settings"), dict) else {},
            "resolution": config.get("resolution", "Unknown"),
            "console": config.get("console", "Unknown"),
            "runtime": config.get("launch_mode", "Unknown"),
            "proton": config.get("proton", "Unknown"),
            "game_mode": bool(config.get("gamemode_requested", False)),
            "mangohud_requested": bool(config.get("mangohud_requested", False)),
            "safe_environment": config.get("safe_environment", {}) if isinstance(config.get("safe_environment"), dict) else {},
            "runner_file": os.path.basename(session.get("runner_file", "")),
            "duration_seconds": duration,
            "fps_count": len(fps_samples) if fps_samples else int(session.get("fps_sample_count", 0) or 0),
            "all_fps_count": len(all_fps_samples),
            "fps_average": fps_average,
            "fps_median": statistics.median(fps_samples) if fps_samples else self._safe_number(session.get("fps_median_sample")),
            "benchmark_fps_average": benchmark_fps_average,
            "benchmark_fps_median": benchmark_fps_median,
            "benchmark_fps_count": benchmark_fps_count,
            "benchmark_fps_source": benchmark_fps_source,
            "mangohud_frame_time_samples": mango_frames,
            "one_percent_low_fps": one_low,
            "one_percent_low_source": one_low_source,
            "fps_below_30_pct": share(lambda value: value < 30),
            "fps_below_60_pct": share(lambda value: value < 58),
            "fps_dip_pct": share(lambda value: value < fps_median_value * 0.8) if fps_median_value else None,
            "mangohud_summary": mango,
            "fps_min_sample": min(fps_samples) if fps_samples else self._safe_number(session.get("fps_min_sample")),
            "fps_max_sample": max(fps_samples) if fps_samples else self._safe_number(session.get("fps_max_sample")),
            "mean_reported_p95_ms": mean(p95) if p95 else self._safe_number(session.get("mean_reported_p95_ms")),
            "mean_reported_p99_ms": mean(p99) if p99 else self._safe_number(session.get("mean_reported_p99_ms")),
            "max_reported_p95_ms": maximum(p95) if p95 else self._safe_number(session.get("max_reported_p95_ms")),
            "max_reported_p99_ms": maximum(p99) if p99 else self._safe_number(session.get("max_reported_p99_ms")),
            "avg_gpu_percent": mean(values("gpu_percent")),
            "max_gpu_temp_c": maximum(values("gpu_temp_c")),
            "avg_system_cpu_percent": mean(values("cpu_percent")),
            "max_vram_gib": (maximum(values("vram_used_bytes")) / (1024 ** 3)) if values("vram_used_bytes") else None,
            "max_game_memory_gib": (maximum(values("game_memory_bytes")) / (1024 ** 3)) if values("game_memory_bytes") else None,
            "max_system_ram_gib": (maximum(values("ram_used_bytes")) / (1024 ** 3)) if values("ram_used_bytes") else None,
            "exit_status": session.get("end_status", "Unknown"),
            "stopped_by_user": bool(session.get("stopped_by_user", False)),
            "hardware_identity": session.get("hardware_identity", {}) if isinstance(session.get("hardware_identity"), dict) else {},
        }

    PLAYED_MIN_SECONDS = 120          # shorter runs are failed starts, crashes or quick checks
    PLAYED_MIN_GAME_MEMORY = 1024 ** 3  # GTA VI uses far more than this once it has loaded

    @classmethod
    def _session_was_played(cls, session):
        """True when the game really ran: long enough, and it rendered frames or loaded."""
        if (cls._safe_number(session.get("duration_seconds")) or 0) < cls.PLAYED_MIN_SECONDS:
            return False
        if any(isinstance(item, dict) and cls._safe_number(item.get("fps")) for item in session.get("fps_samples") or []):
            return True
        return any(isinstance(item, dict) and (cls._safe_number(item.get("game_memory_bytes")) or 0) >= cls.PLAYED_MIN_GAME_MEMORY
                   for item in session.get("hardware_samples") or [])

    def _load_benchmark_history(self):
        folder = self._benchmark_history_directory()
        os.makedirs(folder, exist_ok=True)
        items = []
        seen = set()
        # Summaries are cached by file modification time and size, so switching to
        # the Performance page does not re-parse every saved session each time.
        for path in glob.glob(os.path.join(folder, "*.json")):
            seen.add(path)
            signature = None
            try:
                file_stat = os.stat(path)
                signature = (file_stat.st_mtime_ns, file_stat.st_size)
                cached = self._benchmark_summary_cache.get(path)
                if cached and cached[0] == signature:
                    if cached[1] is not None:
                        items.append(cached[1])
                    continue
                with open(path, "r", encoding="utf-8") as handle:
                    session = json.load(handle)
                if not isinstance(session, dict):
                    self._benchmark_summary_cache[path] = (signature, None)
                    continue
                if not self._session_was_played(session):
                    # Saved by an older Goop before crashes and failed starts were left out.
                    self._benchmark_summary_cache[path] = (signature, None)
                    continue
                summary = self._summarize_benchmark_session(session)
                summary["path"] = path
                summary["session"] = session
                self._benchmark_summary_cache[path] = (signature, summary)
                items.append(summary)
            except Exception as exc:
                # One malformed file (e.g. a null field) must not abort the whole list.
                # Remember it so the same warning is not logged on every refresh.
                if signature is not None:
                    self._benchmark_summary_cache[path] = (signature, None)
                self.log(f"⚠️ Skipped unreadable benchmark history {os.path.basename(path)}: {exc}")
        for stale in [known for known in self._benchmark_summary_cache if known not in seen]:
            del self._benchmark_summary_cache[stale]
        items.sort(key=lambda item: str(item.get("started_at", "")), reverse=True)
        return items

    def refresh_benchmark_history(self, select_newest=False):
        """Reload saved sessions and redraw the history list, chart and insights."""
        try:
            self.benchmark_history_items = self._load_benchmark_history()
            self.benchmark_session_paths = {item["path"]: item for item in self.benchmark_history_items}
            self._update_history_views(select_newest=select_newest)
        except Exception as exc:
            self.log(f"⚠️ Could not refresh session history: {exc}")

    # ==================== GAME-RELATED FOLDERS ====================
    # Saves and Mods only ever work inside folders that belong to GTA VI, a port,
    # a Wine/Proton prefix or Goop itself, never Desktop, Documents, Downloads, etc.
    GAME_PATH_MARKERS = ("gta", "grand theft auto", "rockstar", "larp", "foxhound", "victory", "goop")

    def _game_related_roots(self):
        roots = [APP_ROOT, PORTS_DIR, RUNNERS_DIR, os.path.expanduser("~/.local/share/larp"),
                 os.path.expanduser("~/.local/share/GoopLauncher")]
        for entry_name in ("game_folder_entry", "path_entry", "wineprefix_entry"):
            entry = getattr(self, entry_name, None)
            value = entry.get().strip() if entry is not None else ""
            if value:
                roots.append(value)
        blocked = self._personal_folders()
        result = []
        for root in roots:
            root = os.path.abspath(os.path.expanduser(root))
            if root not in blocked and root not in result:
                result.append(root)
        return result

    @staticmethod
    def _personal_folders():
        """/, home and the standard personal folders are never treated as game folders."""
        home = os.path.abspath(os.path.expanduser("~"))
        names = ("Desktop", "Documents", "Downloads", "Pictures", "Music", "Videos", "Public", "Templates")
        return {"/", home, *(os.path.join(home, name) for name in names)}

    def _is_game_related_folder(self, folder):
        """True when folder is inside a game/port/prefix/Goop folder, or its own path
        (below your home folder) names GTA VI, Rockstar or a known port."""
        folder = os.path.abspath(os.path.expanduser(folder))
        home = os.path.abspath(os.path.expanduser("~"))
        if folder in self._personal_folders():
            return False
        for root in self._game_related_roots():
            try:
                if os.path.commonpath([folder, root]) == root:
                    return True
            except ValueError:
                continue
        parts = os.path.relpath(folder, home).split(os.sep) if os.path.commonpath([folder, home]) == home else folder.split(os.sep)
        if any("drive_c" == part.casefold() for part in parts):
            return True  # Somewhere inside a Wine/Proton prefix.
        compact = [part.casefold().replace(" ", "").replace("_", "").replace("-", "") for part in parts]
        return any(marker.replace(" ", "") in part for part in compact for marker in self.GAME_PATH_MARKERS)

    # ==================== VIEW: MODS ====================
    MOD_SCAN_FILE_LIMIT = 20000

    def build_mods_view(self):
        view = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent", corner_radius=0)
        self.views["🧩 Mods"] = view
        view.grid_columnconfigure(0, weight=1)

        header = ctk.CTkFrame(view, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text="Mods", font=ctk.CTkFont(family=UI_FONT, size=28, weight="bold"), text_color=TEXT, anchor="w").grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header, text="Add, switch off or remove mods.",
            font=(UI_FONT, 13), text_color=TEXT_MUTED, anchor="w"
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.grid(row=0, column=1, rowspan=2, sticky="e")
        ctk.CTkButton(actions, text="Add folder", width=110, height=40, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      font=(UI_FONT, 13, "bold"), command=lambda: self.add_mods(folder=True)).pack(side="left", padx=(0, 8))
        ctk.CTkButton(actions, text="+  Add mod files", width=150, height=40, fg_color=ACCENT, text_color=BLACK, hover_color=ACCENT_HOVER,
                      font=(UI_FONT, 13, "bold"), command=self.add_mods).pack(side="left")

        folder_card = self.create_card(view, None, 1)
        folder_card.grid_columnconfigure(0, weight=1)
        self.mods_path_entry = ctk.CTkEntry(folder_card, placeholder_text="Choose your mods folder…", fg_color=INPUT_BG, border_color=BORDER_COLOR, height=38)
        self.mods_path_entry.grid(row=1, column=0, padx=(18, 10), pady=(18, 10), sticky="ew")
        ctk.CTkButton(folder_card, text="Browse", width=90, height=38, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      command=self._browse_mods_folder).grid(row=1, column=1, padx=(0, 8), pady=(18, 10))
        ctk.CTkButton(folder_card, text="Open", width=76, height=38, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      command=lambda: self.open_custom_folder(self.mods_path_entry)).grid(row=1, column=2, padx=(0, 18), pady=(18, 10))
        facts = self.fact_row(folder_card, (("total", "Installed"), ("enabled", "Switched on"), ("size", "Total size")))
        facts.grid(row=2, column=0, sticky="w", padx=18, pady=(0, 16))
        self.mod_stats = facts.labels
        ctk.CTkButton(folder_card, text="Use Goop's folder", width=10, height=28, fg_color="transparent", hover_color=HOVER_BG,
                      text_color=TEXT_FAINT, font=(UI_FONT, 12), command=self._use_goop_mods_folder).grid(
                          row=2, column=1, columnspan=2, sticky="e", padx=(0, 14), pady=(0, 16))

        list_card = self.create_card(view, "Installed", 3)
        list_card.grid_columnconfigure(0, weight=1)
        # No textvariable: customtkinter hides the placeholder hint when one is set.
        self.mods_search_entry = ctk.CTkEntry(list_card, placeholder_text="Search mods…", width=260, height=34,
                                              fg_color=INPUT_BG, border_color=BORDER_COLOR)
        self.mods_search_entry.grid(row=0, column=0, sticky="e", padx=18, pady=(14, 6))
        self.mods_search_entry.bind("<KeyRelease>", lambda _event: self._render_mods())
        self.mods_list = ctk.CTkFrame(list_card, fg_color="transparent", height=1)
        self.mods_list.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 14))
        self.mods_list.grid_columnconfigure(0, weight=1)
        self._mods_items = []
        self._mods_scanning = False
        self._mods_busy = False

    def _browse_mods_folder(self):
        self._browse_game_folder_into(self.mods_path_entry, "Choose your GTA VI mods folder")
        self.refresh_mods()

    def _browse_game_folder_into(self, entry, title):
        """Folder picker that only accepts game/port/prefix/Goop folders."""
        start = next((root for root in self._game_related_roots() if os.path.isdir(root)), os.path.expanduser("~"))
        chosen = filedialog.askdirectory(title=title, initialdir=start)
        if not chosen:
            return False
        if not self._is_game_related_folder(chosen):
            messagebox.showwarning(
                "Not a GTA VI folder",
                f"{chosen} isn't part of GTA VI, a port, a Wine prefix or Goop.\n\n"
                "Goop only manages saves and mods inside game folders, so it never touches unrelated files.",
            )
            return False
        entry.delete(0, "end")
        entry.insert(0, chosen)
        self.save_config()
        return True

    def _mods_dirs(self):
        """Return (mods folder, disabled folder) or (None, reason) when unusable."""
        raw = self.mods_path_entry.get().strip()
        if not raw:
            return None, "Choose your mods folder first."
        folder = os.path.abspath(os.path.expanduser(raw))
        home = os.path.abspath(os.path.expanduser("~"))
        game_dir = os.path.abspath(os.path.expanduser(self.game_folder_entry.get().strip())) if self.game_folder_entry.get().strip() else ""
        if folder in {"/", home} or folder == game_dir or os.path.isfile(os.path.join(folder, "game_scarlett_master.exe")):
            # Switching mods off moves items; never do that in home, / or the game's own folder.
            return None, "Use a dedicated mods folder, not your home folder, / or the main game folder."
        if not self._is_game_related_folder(folder):
            return None, (f"{folder} isn't part of GTA VI, a port or Goop. Choose the mods folder inside your game "
                          "or port folder (for example …/mods) so Goop never touches unrelated files.")
        disabled = os.path.join(os.path.dirname(folder), os.path.basename(folder) + " (disabled)")
        return folder, disabled

    def _scan_mod_entry(self, path):
        try:
            info = os.lstat(path)
        except OSError:
            return None
        if stat.S_ISLNK(info.st_mode):
            size, kind = 0, "LINK"
        elif stat.S_ISDIR(info.st_mode):
            size, counted = 0, 0
            for current, _dirs, files in os.walk(path):
                for name in files:
                    counted += 1
                    if counted > self.MOD_SCAN_FILE_LIMIT:
                        break
                    try:
                        size += os.lstat(os.path.join(current, name)).st_size
                    except OSError:
                        pass
                if counted > self.MOD_SCAN_FILE_LIMIT:
                    break
            kind = "FOLDER"
        else:
            size = info.st_size
            ext = os.path.splitext(path)[1].lstrip(".").upper()
            kind = ext[:6] if ext else "FILE"
        return {"path": path, "name": os.path.basename(path), "size": size, "modified": info.st_mtime, "kind": kind}

    def refresh_mods(self):
        if not hasattr(self, "mods_list") or self._mods_scanning:
            return
        folder, disabled = self._mods_dirs()
        if folder is None:
            self._mods_items = []
            self._mods_message = disabled
            self._render_mods()
            return
        self._mods_scanning = True

        def worker():
            items = []
            for directory, enabled in ((folder, True), (disabled, False)):
                if not os.path.isdir(directory):
                    continue
                try:
                    names = sorted(os.listdir(directory), key=str.casefold)
                except OSError:
                    continue
                for name in names:
                    if name.startswith("."):
                        continue
                    if name == "README.txt" and os.path.abspath(directory) == os.path.abspath(GOOP_MODS_DIR):
                        continue  # Goop's own help file, not a mod.
                    entry = self._scan_mod_entry(os.path.join(directory, name))
                    if entry:
                        entry["enabled"] = enabled
                        items.append(entry)
            items.sort(key=lambda item: item["name"].casefold())
            message = None if os.path.isdir(folder) else f"The folder {folder} doesn't exist yet. It will be created when you add a mod."

            def done():
                self._mods_scanning = False
                self._mods_items = items
                self._mods_message = message
                self._render_mods()
            self._ui_call(done)
        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _human_size(size):
        size = float(size or 0)
        for unit in ("B", "KB", "MB", "GB"):
            if size < 1024 or unit == "GB":
                return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
            size /= 1024
        return f"{size:.1f} GB"

    def _render_mods(self):
        if not hasattr(self, "mods_list"):
            return
        for widget in self.mods_list.winfo_children():
            widget.destroy()
        items = self._mods_items
        enabled = [item for item in items if item["enabled"]]
        values = {"total": str(len(items)), "enabled": f"{len(enabled)} of {len(items)}" if items else "0",
                  "size": self._human_size(sum(item["size"] for item in items)) if items else "—"}
        for key, value in values.items():
            self.mod_stats[key].configure(text=value)
        query = self.mods_search_entry.get().strip().casefold()
        shown = [item for item in items if query in item["name"].casefold()] if query else items
        if not shown:
            message = getattr(self, "_mods_message", None) or (
                "No mods match your search." if query else "No mods yet. Click Add mod files to install one."
            )
            ctk.CTkLabel(self.mods_list, text=message, text_color=TEXT_FAINT, font=(UI_FONT, 13), wraplength=760, justify="left").grid(row=0, column=0, sticky="w", padx=6, pady=(6, 10))
            return
        for index, item in enumerate(shown):
            row = ctk.CTkFrame(self.mods_list, fg_color=INPUT_BG, corner_radius=12)
            row.grid(row=index, column=0, sticky="ew", pady=(0, 8))
            row.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(
                row, text=item["kind"], width=64, height=30, corner_radius=8, fg_color=SURFACE_2 if item["enabled"] else CARD_BG,
                text_color=ACCENT if item["enabled"] else TEXT_FAINT, font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold")
            ).grid(row=0, column=0, rowspan=2, padx=(12, 12), pady=12)
            ctk.CTkLabel(
                row, text=item["name"], anchor="w", text_color=TEXT if item["enabled"] else TEXT_FAINT,
                font=ctk.CTkFont(family=UI_FONT, size=14, weight="bold")
            ).grid(row=0, column=1, sticky="sw", pady=(10, 0))
            when = datetime.fromtimestamp(item["modified"]).strftime("%b %d, %Y")
            ctk.CTkLabel(
                row, text=f"{self._human_size(item['size'])}  ·  updated {when}" + ("" if item["enabled"] else "  ·  switched off"),
                anchor="w", text_color=TEXT_FAINT, font=(UI_FONT, 11)
            ).grid(row=1, column=1, sticky="nw", pady=(0, 10))
            switch = ctk.CTkSwitch(row, text="", width=46, progress_color=ACCENT, command=lambda it=item: self.toggle_mod(it))
            switch.grid(row=0, column=2, rowspan=2, padx=(8, 4))
            if item["enabled"]:
                switch.select()
            else:
                switch.deselect()
            ctk.CTkButton(
                row, text="Remove", width=82, height=32, fg_color="transparent", text_color=TEXT_MUTED,
                hover_color=DANGER_SOFT, border_width=1, border_color=CARD_BORDER, command=lambda it=item: self.remove_mod(it)
            ).grid(row=0, column=3, rowspan=2, padx=(8, 12))

    def toggle_mod(self, item):
        folder, disabled = self._mods_dirs()
        if folder is None:
            messagebox.showwarning("Mods folder", disabled)
            self._render_mods()
            return
        source = item["path"]
        target_dir = disabled if item["enabled"] else folder
        if os.path.dirname(source) not in {folder, disabled}:
            self._render_mods()
            return
        target = os.path.join(target_dir, item["name"])
        if os.path.lexists(target):
            messagebox.showwarning("Name already in use", f"Another item called \"{item['name']}\" is already in {target_dir}. Rename or remove one of them first.")
            self._render_mods()
            return
        try:
            os.makedirs(target_dir, exist_ok=True)
            os.replace(source, target)
            self.log(f"🧩 {'Switched off' if item['enabled'] else 'Switched on'} mod: {item['name']}")
        except OSError as exc:
            messagebox.showerror("Could not change the mod", str(exc))
        self.refresh_mods()

    def remove_mod(self, item):
        folder, disabled = self._mods_dirs()
        if folder is None or os.path.dirname(item["path"]) not in {folder, disabled}:
            return
        if not messagebox.askyesno("Remove mod", f"Remove \"{item['name']}\"?\n\nIt will be moved to your Trash, so you can still get it back."):
            return
        gio = shutil.which("gio")
        moved = False
        if gio:
            result = subprocess.run([gio, "trash", "--", item["path"]], capture_output=True, text=True)
            moved = result.returncode == 0
        if not moved:
            if not messagebox.askyesno("Delete permanently?", f"Goop couldn't move \"{item['name']}\" to the Trash.\n\nDelete it permanently instead? This can't be undone."):
                return
            try:
                if os.path.isdir(item["path"]) and not os.path.islink(item["path"]):
                    shutil.rmtree(item["path"])
                else:
                    os.remove(item["path"])
            except OSError as exc:
                messagebox.showerror("Could not remove the mod", str(exc))
                return
        self.log(f"🗑 Removed mod: {item['name']}")
        self.refresh_mods()

    def add_mods(self, folder=False):
        mods_folder, problem = self._mods_dirs()
        if mods_folder is None:
            messagebox.showwarning("Mods folder", problem)
            return
        if self._mods_busy:
            return
        if folder:
            chosen = filedialog.askdirectory(title="Choose a mod folder to add")
            sources = [chosen] if chosen else []
        else:
            sources = list(filedialog.askopenfilenames(title="Choose mod files to add"))
        if not sources:
            return
        plan = []
        for source in sources:
            name = os.path.basename(source.rstrip(os.sep))
            if source.lower().endswith(".zip") and os.path.isfile(source):
                answer = messagebox.askyesnocancel(
                    "Extract the archive?",
                    f"{name} is a ZIP archive.\n\nYes: extract it into its own folder (most mods expect this)\nNo: copy the .zip as it is",
                )
                if answer is None:
                    continue
                plan.append((source, "extract" if answer else "copy"))
            else:
                plan.append((source, "copy"))
        if not plan:
            return
        self._mods_busy = True

        def worker():
            added = []
            for source, action in plan:
                name = os.path.basename(source.rstrip(os.sep))
                try:
                    os.makedirs(mods_folder, exist_ok=True)
                    if action == "extract":
                        target = os.path.join(mods_folder, os.path.splitext(name)[0])
                        if os.path.lexists(target):
                            raise RuntimeError(f"{os.path.basename(target)} already exists in the mods folder")
                        self._safe_extract_zip(source, target)
                        # Many archives wrap everything in one folder; unwrap it.
                        inner = [entry for entry in os.listdir(target) if not entry.startswith("__MACOSX")]
                        if len(inner) == 1 and os.path.isdir(os.path.join(target, inner[0])):
                            wrapper = os.path.join(target, inner[0])
                            for entry in os.listdir(wrapper):
                                os.replace(os.path.join(wrapper, entry), os.path.join(target, entry))
                            os.rmdir(wrapper)
                    else:
                        target = os.path.join(mods_folder, name)
                        if os.path.lexists(target):
                            raise RuntimeError(f"{name} already exists in the mods folder")
                        if os.path.isdir(source):
                            shutil.copytree(source, target, symlinks=True)
                        else:
                            shutil.copy2(source, target)
                    added.append(os.path.basename(target))
                    self.log(f"🧩 Added mod: {os.path.basename(target)}")
                except Exception as exc:
                    self.log(f"❌ Could not add {name}: {exc}")
                    self._ui_call(lambda n=name, e=str(exc): messagebox.showerror("Could not add mod", f"{n}: {e}"))

            def done():
                self._mods_busy = False
                self.refresh_mods()
            self._ui_call(done)
        threading.Thread(target=worker, daemon=True).start()

    # ==================== VIEW: SAVES ====================
    SAVE_BACKUP_DIR = os.path.join(GOOP_SAVES_DIR, "Backups")
    AUTO_BACKUPS_KEPT = 10
    SAVE_BACKUP_MAX_BYTES = 2 * 1024 * 1024 * 1024

    def build_saves_view(self, view):
        """Setup > Saves: the game's save folder, recent saves and backups."""
        actions = self.section_header(view, "Saves", "Your progress, backed up.")
        ctk.CTkButton(actions, text="Open folder", width=110, height=40, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      font=(UI_FONT, 13, "bold"), command=self._open_goop_saves_folder).pack(side="left", padx=(0, 8))
        self.backup_now_btn = ctk.CTkButton(actions, text="Back up now", width=130, height=40, fg_color=ACCENT, text_color=BLACK,
                                            hover_color=ACCENT_HOVER, font=(UI_FONT, 13, "bold"), command=self.backup_saves_now)
        self.backup_now_btn.pack(side="left")

        folder_card = self.create_card(view, None, 1)
        folder_card.grid_columnconfigure(0, weight=1)
        self.save_path_entry = ctk.CTkEntry(folder_card, placeholder_text="Choose your save folder…", fg_color=INPUT_BG, border_color=BORDER_COLOR, height=38)
        self.save_path_entry.grid(row=1, column=0, padx=(18, 10), pady=(18, 10), sticky="ew")
        ctk.CTkButton(folder_card, text="Find", width=80, height=38, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      command=self.find_save_folder).grid(row=1, column=1, padx=(0, 8), pady=(18, 10))
        ctk.CTkButton(folder_card, text="Browse", width=90, height=38, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      command=self._browse_save_folder).grid(row=1, column=2, padx=(0, 18), pady=(18, 10))
        facts = self.fact_row(folder_card, (("files", "Save files"), ("last", "Last saved"), ("backups", "Backups")))
        facts.grid(row=2, column=0, columnspan=3, sticky="w", padx=18, pady=(0, 16))
        self.save_stats = facts.labels
        # Only used for problems (wrong folder, no saves yet).
        self.saves_list = ctk.CTkFrame(folder_card, fg_color="transparent", height=1)
        self.saves_list.grid(row=3, column=0, columnspan=3, sticky="ew", padx=12)
        self.saves_list.grid_columnconfigure(0, weight=1)

        head = ctk.CTkFrame(view, fg_color="transparent")
        head.grid(row=2, column=0, sticky="ew", pady=(6, 4))
        head.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(head, text="Backups", text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).grid(row=0, column=0, sticky="w")
        self.auto_backup_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(head, text="Back up when I press Play", variable=self.auto_backup_var, command=self.save_config,
                        fg_color=ACCENT, hover_color=ACCENT_HOVER).grid(row=0, column=1, sticky="e")
        self.backups_list = ctk.CTkFrame(view, fg_color="transparent", height=1)
        self.backups_list.grid(row=3, column=0, sticky="ew")
        self.backups_list.grid_columnconfigure(1, weight=1)
        self._saves_busy = False

    def _browse_save_folder(self):
        if self._browse_game_folder_into(self.save_path_entry, "Choose your GTA VI save folder"):
            self._update_saves_link(self._save_dir())
        self.refresh_saves()

    SAVE_FOLDER_NAMES = ("gtavi", "gta6", "grandtheftautovi")

    def _find_save_folder_candidates(self, current_prefix=None):
        """Look for a GTA VI save folder inside the Wine prefixes Goop and the ports use."""
        if current_prefix is None:
            current_prefix = self.wineprefix_entry.get().strip()
        prefixes = []
        for candidate in [current_prefix, "~/.local/share/larp/pfx",
                          *glob.glob(os.path.join(APP_ROOT, "prefixes", "*")),
                          *glob.glob(os.path.expanduser("~/.local/share/GoopLauncher/prefixes/*"))]:
            if candidate:
                path = os.path.abspath(os.path.expanduser(candidate))
                if os.path.isdir(os.path.join(path, "drive_c")) and path not in prefixes:
                    prefixes.append(path)
        found = []
        for prefix in prefixes:
            for user in glob.glob(os.path.join(prefix, "drive_c", "users", "*")):
                if os.path.basename(user).casefold() == "public":
                    continue
                for base in ("Documents", "My Documents", "Saved Games", os.path.join("AppData", "Local"), os.path.join("AppData", "Roaming")):
                    start = os.path.join(user, base)
                    if not os.path.isdir(start):
                        continue
                    for current, dirs, _files in os.walk(start):
                        depth = os.path.relpath(current, start).count(os.sep)
                        if depth >= 3:
                            dirs[:] = []
                        name = os.path.basename(current).casefold().replace(" ", "").replace("_", "").replace("-", "")
                        if any(marker in name for marker in self.SAVE_FOLDER_NAMES):
                            found.append(current)
                            dirs[:] = []
        found.sort(key=lambda path: os.path.getmtime(path), reverse=True)
        return self._port_save_folders() + [path for path in found if path not in self._port_save_folders()]

    @staticmethod
    def _port_save_folders():
        """Save folders ports keep outside the Wine prefix, e.g. LarpCity's
        ~/.local/share/larp/data/<title id>/saves (or $LARP_HOME/data/...)."""
        homes = [os.environ.get("LARP_HOME", ""), "~/.local/share/larp", os.path.join(PORTS_DIR, "VIctory-xmem", "local")]
        found = []
        for home in homes:
            if not home:
                continue
            for path in glob.glob(os.path.join(os.path.abspath(os.path.expanduser(home)), "data", "*", "saves")):
                if os.path.isdir(path) and not os.path.islink(path) and path not in found:
                    found.append(path)
        return found

    def find_save_folder(self):
        candidates = self._find_save_folder_candidates()
        if not candidates:
            messagebox.showinfo(
                "No save folder found yet",
                "Goop looked in the port's data folder (~/.local/share/larp/data) and inside your Wine prefixes "
                "(under Documents, Saved Games and AppData) and didn't find a GTA VI save folder.\n\n"
                "The game usually creates it the first time it saves. Play once, then try again, or use Browse.",
            )
            return
        self.save_path_entry.delete(0, "end")
        self.save_path_entry.insert(0, candidates[0])
        self.save_config()
        self.log(f"💾 Found GTA VI save folder: {candidates[0]}")
        self._update_saves_link(candidates[0])
        for other in candidates[1:4]:
            self.log(f"   Also found: {other}")
        self.refresh_saves()

    def _save_dir(self):
        """The save folder, or None when unset or not part of GTA VI/a port/Goop."""
        folder, _problem = self._save_dir_status()
        return folder

    def _save_dir_status(self):
        raw = self.save_path_entry.get().strip()
        if not raw:
            return None, "Click Find automatically, or Browse to your GTA VI save folder."
        folder = os.path.abspath(os.path.expanduser(raw))
        goop_saves = os.path.realpath(GOOP_SAVES_DIR)
        real = os.path.realpath(folder)
        if real == goop_saves or os.path.commonpath([real, os.path.realpath(self.SAVE_BACKUP_DIR)]) == os.path.realpath(self.SAVE_BACKUP_DIR):
            # Backups live in here, so backing it up would zip the backups into themselves.
            return None, ("That's Goop's own Saves folder, not the game's save folder. "
                          "Click Find automatically, or Browse to the GTA VI save folder inside your Wine prefix.")
        if not self._is_game_related_folder(folder):
            return None, (f"{folder} isn't a GTA VI save folder. Goop only backs up and lists saves inside the game, "
                          "a port, a Wine prefix or Goop. Click Find automatically or Browse to fix it.")
        return folder, None

    def backup_saves(self, kind="manual", folder=None):
        """Zip the save folder. Returns the backup path, or None when there is nothing to back up.
        Safe to call from a worker thread (it touches no widgets)."""
        folder = folder or self._save_dir()
        if not folder or not os.path.isdir(folder) or not self._is_game_related_folder(folder):
            return None
        files, total = [], 0
        for current, dirs, names in os.walk(folder):
            dirs[:] = [d for d in dirs if not d.startswith(".") and not os.path.islink(os.path.join(current, d))]
            for name in names:
                path = os.path.join(current, name)
                if name.startswith(".") or os.path.islink(path):
                    continue
                try:
                    total += os.path.getsize(path)
                except OSError:
                    continue
                if total > self.SAVE_BACKUP_MAX_BYTES:
                    raise RuntimeError("The save folder is larger than 2 GB. Check that it really is the save folder.")
                files.append(path)
        if not files:
            return None
        os.makedirs(self.SAVE_BACKUP_DIR, mode=0o700, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        final = os.path.join(self.SAVE_BACKUP_DIR, f"{kind}-{stamp}.zip")
        counter = 1
        while os.path.exists(final):
            counter += 1
            final = os.path.join(self.SAVE_BACKUP_DIR, f"{kind}-{stamp}-{counter}.zip")
        temp = final + ".part"
        try:
            with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for path in files:
                    archive.write(path, os.path.relpath(path, folder))
            os.chmod(temp, 0o600)
            os.replace(temp, final)
        finally:
            if os.path.exists(temp):
                os.remove(temp)
        if kind == "auto":
            autos = sorted(glob.glob(os.path.join(self.SAVE_BACKUP_DIR, "auto-*.zip")))
            for old in autos[:-self.AUTO_BACKUPS_KEPT]:
                try:
                    os.remove(old)
                except OSError:
                    pass
        return final

    def backup_saves_now(self):
        folder, problem = self._save_dir_status()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("Save folder", problem or f"{folder} doesn't exist.")
            return
        if self._saves_busy:
            return
        self._saves_busy = True
        self.backup_now_btn.configure(state="disabled", text="Backing up…")

        def worker():
            try:
                path = self.backup_saves("manual", folder)
                self.log(f"💾 Saves backed up: {path}" if path else "ℹ️ The save folder is empty; nothing to back up.")
                if path:
                    self._pal_react("Saves tucked in!")
            except Exception as exc:
                self.log(f"❌ Save backup failed: {exc}")
                self._ui_call(lambda e=str(exc): messagebox.showerror("Backup failed", e))

            def done():
                self._saves_busy = False
                self.backup_now_btn.configure(state="normal", text="Back up now")
                self.refresh_saves()
            self._ui_call(done)
        threading.Thread(target=worker, daemon=True).start()

    def restore_backup(self, backup):
        folder, problem = self._save_dir_status()
        if not folder:
            messagebox.showwarning("Save folder", problem)
            return
        if self._saves_busy:
            return
        with self.operation_lock:
            playing = self.active_operation is not None and self.active_operation.get("kind") == "launch"
        if playing:
            messagebox.showwarning("Game is running", "Close GTA VI before restoring saves.")
            return
        if not messagebox.askyesno(
            "Restore this backup?",
            f"Restore saves from {backup['label']}?\n\nFiles in the backup replace the ones with the same name in your save folder. "
            "Goop backs up your current saves first, so you can undo this.",
        ):
            return
        self._saves_busy = True

        def worker():
            try:
                safety = self.backup_saves("before-restore", folder)
                if safety:
                    self.log(f"💾 Current saves backed up first: {safety}")
                os.makedirs(folder, exist_ok=True)
                self._safe_extract_zip(backup["path"], folder)
                self.log(f"✅ Restored saves from {os.path.basename(backup['path'])}")
            except Exception as exc:
                self.log(f"❌ Restore failed: {exc}")
                self._ui_call(lambda e=str(exc): messagebox.showerror("Restore failed", e))

            def done():
                self._saves_busy = False
                self.refresh_saves()
            self._ui_call(done)
        threading.Thread(target=worker, daemon=True).start()

    def refresh_saves(self):
        if not hasattr(self, "saves_list"):
            return
        folder, problem = self._save_dir_status()

        def worker():
            saves = []
            if folder and os.path.isdir(folder):
                for current, dirs, names in os.walk(folder):
                    dirs[:] = [d for d in dirs if not d.startswith(".")]
                    for name in names:
                        if name.startswith("."):
                            continue  # Hidden helper files (.directory etc.) are not saves.
                        path = os.path.join(current, name)
                        try:
                            info = os.stat(path)
                        except OSError:
                            continue
                        saves.append({"name": os.path.relpath(path, folder), "size": info.st_size, "modified": info.st_mtime})
                    if len(saves) > 5000:
                        break
            saves.sort(key=lambda item: item["modified"], reverse=True)
            backups = []
            labels = {"auto": "Automatic", "manual": "Manual", "before-restore": "Before restore"}
            for path in glob.glob(os.path.join(self.SAVE_BACKUP_DIR, "*.zip")):
                try:
                    info = os.stat(path)
                except OSError:
                    continue
                kind = next((key for key in ("before-restore", "manual", "auto") if os.path.basename(path).startswith(key + "-")), "manual")
                when = datetime.fromtimestamp(info.st_mtime)
                backups.append({"path": path, "size": info.st_size, "modified": info.st_mtime, "kind": labels[kind],
                                "label": when.strftime("%b %d, %Y at %H:%M")})
            backups.sort(key=lambda item: item["modified"], reverse=True)
            self._ui_call(lambda: self._render_saves(folder, saves, backups, problem))
        threading.Thread(target=worker, daemon=True).start()

    def _render_saves(self, folder, saves, backups, problem=None):
        self._set_setup_state("saves", "ok" if folder and os.path.isdir(folder) else "warn")
        for widget in self.saves_list.winfo_children() + self.backups_list.winfo_children():
            widget.destroy()
        self.save_stats["files"].configure(text=str(len(saves)) if folder else "—")
        self.save_stats["last"].configure(text=datetime.fromtimestamp(saves[0]["modified"]).strftime("%b %d, %H:%M") if saves else "—")
        self.save_stats["backups"].configure(text=str(len(backups)))
        if not folder:
            message = problem or "Choose your save folder above to see your saves."
        elif not os.path.isdir(folder):
            message = f"{folder} doesn't exist. Check the path."
        elif not saves:
            message = "This folder has no save files yet."
        else:
            message = None
        if message:
            ctk.CTkLabel(self.saves_list, text=message, text_color=WARNING if problem and not folder and self.save_path_entry.get().strip() else TEXT_FAINT,
                         font=(UI_FONT, 12), wraplength=620, justify="left").grid(row=0, column=0, sticky="w", padx=6, pady=(0, 14))
        if not backups:
            ctk.CTkLabel(self.backups_list, text="None yet. Back up now, or just press Play.",
                         text_color=TEXT_FAINT, font=(UI_FONT, 13)).grid(row=0, column=0, columnspan=4, sticky="w", pady=9)
        for index, backup in enumerate(backups[:8]):
            ctk.CTkLabel(self.backups_list, text=backup["label"], anchor="w", text_color=TEXT,
                         font=(UI_FONT, 13)).grid(row=index * 2, column=0, sticky="w", pady=7)
            ctk.CTkLabel(self.backups_list, text=backup["kind"], anchor="w", text_color=TEXT_FAINT,
                         font=(UI_FONT, 12)).grid(row=index * 2, column=1, sticky="w", padx=18)
            ctk.CTkLabel(self.backups_list, text=self._human_size(backup["size"]), text_color=TEXT_FAINT,
                         font=(UI_FONT, 12)).grid(row=index * 2, column=2, padx=12)
            ctk.CTkButton(self.backups_list, text="Restore", width=80, height=30, fg_color="transparent", border_width=1,
                          border_color=BORDER_COLOR, text_color=TEXT_MUTED, hover_color=HOVER_BG,
                          command=lambda b=backup: self.restore_backup(b)).grid(row=index * 2, column=3, pady=7)
            ctk.CTkFrame(self.backups_list, height=1, fg_color=DIVIDER).grid(row=index * 2 + 1, column=0, columnspan=4, sticky="ew")

    # ==================== VIEW 4: PORT STATUS ====================
    def build_port_view(self):
        view = ctk.CTkFrame(self.content_area, fg_color="transparent")
        self.views["🌐 Port Status"] = view
        view.grid_columnconfigure(0, weight=1)
        view.grid_rowconfigure(1, weight=1)

        # Header with actions on the right (kept outside the scroll area, which is
        # cleared and redrawn on every fetch).
        header = ctk.CTkFrame(view, fg_color="transparent")
        # Right padding lines the buttons up with the scrolling pages (their scrollbar).
        header.grid(row=0, column=0, sticky="ew", padx=(0, 17), pady=(2, 16))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header, text="Port status", font=ctk.CTkFont(family=UI_FONT, size=28, weight="bold"),
            text_color=TEXT, anchor="w"
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header, text="The GTA VI ports that are working well right now, ranked by PortWatch's community test score.",
            font=(UI_FONT, 13), text_color=TEXT_MUTED, anchor="w"
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.grid(row=0, column=1, rowspan=2, sticky="e")
        ctk.CTkButton(
            actions, text="Open website", width=120, height=40, fg_color=SURFACE_2, text_color=TEXT,
            hover_color=HOVER_BG, font=(UI_FONT, 13, "bold"),
            command=lambda: webbrowser.open("https://portwatch-vi.xyz/")
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions, text="↻  Refresh", width=150, height=40, fg_color=ACCENT, text_color=BLACK,
            hover_color=ACCENT_HOVER, font=(UI_FONT, 13, "bold"), command=self.fetch_portwatch_data
        ).pack(side="left")

        self._pw_filter_var = ctk.StringVar(value="Tested on Linux")
        self._portwatch_data = None
        self.port_scroll = ctk.CTkScrollableFrame(view, fg_color="transparent", corner_radius=0)
        self.port_scroll.grid(row=1, column=0, sticky="nsew")
        self.port_scroll.grid_columnconfigure(0, weight=1)

        self.port_placeholder = ctk.CTkFrame(self.port_scroll, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
        self.port_placeholder.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(
            self.port_placeholder, text="No data loaded yet", text_color=TEXT,
            font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")
        ).pack(pady=(36, 4))
        ctk.CTkLabel(
            self.port_placeholder, text="Click Refresh to see which ports work best right now.",
            text_color=TEXT_MUTED, font=(UI_FONT, 13)
        ).pack(pady=(0, 36))

    # PortWatch publishes per-build Lab scores (0-100) that its own site uses as the
    # main progress bar. Goop shows only builds that are good and working right now.
    PORTWATCH_COMMUNITY_URL = "https://raw.githubusercontent.com/4lwayz/portwatch-vi/main/data/community.json"
    PORTWATCH_MIN_SCORE = 60          # Lower Lab scores are early or under-tested builds.
    PORTWATCH_MIN_WORKS_SHARE = 0.75  # At least 3 in 4 testers must say it works.
    PORTWATCH_MIN_LINUX_REPORTS = 5   # Before Goop shows a Linux FPS figure.

    @staticmethod
    def _pw_number(value):
        """Return a finite float, or None for missing/invalid PortWatch values."""
        if isinstance(value, bool) or value is None:
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None

    @classmethod
    def _portwatch_good_builds(cls, data):
        """Return (good builds best-first, number of builds in active testing)."""
        builds = data.get("builds") if isinstance(data.get("builds"), dict) else {}
        num = cls._pw_number
        good, active = [], 0
        for build_id, build in builds.items():
            if not isinstance(build, dict) or build.get("status") != "testing":
                continue
            active += 1
            modes = build.get("modes") if isinstance(build.get("modes"), dict) else {}
            candidates = [(rt, mode) for rt, mode in modes.items() if isinstance(mode, dict)]
            if not candidates and isinstance(build.get("lab"), dict):
                candidates = [(build.get("rt", "off"), build)]
            best = None
            best_linux = None  # Best Linux result among this build's qualifying modes.
            for rt, mode in candidates:
                lab = mode.get("lab") if isinstance(mode.get("lab"), dict) else {}
                score = num(lab.get("score"))
                works = num(mode.get("worksShare"))
                if lab.get("playable") is not True or score is None or score < cls.PORTWATCH_MIN_SCORE:
                    continue
                if works is None or works < cls.PORTWATCH_MIN_WORKS_SHARE:
                    continue
                linux = (mode.get("byOs") or {}).get("Linux") if isinstance(mode.get("byOs"), dict) else None
                linux = linux if isinstance(linux, dict) else {}
                linux_reports = int(num(linux.get("reports")) or 0)
                gta = mode.get("gta") if isinstance(mode.get("gta"), dict) else {}
                entry = {
                    "id": build_id,
                    "name": str(build.get("name") or build_id),
                    "repo": str(build.get("repo") or ""),
                    "rt": "on" if str(rt).lower() == "on" else "off",
                    "score": max(0.0, min(100.0, score)),
                    "works": works,
                    "crashes": num(mode.get("crashesPerHour")),
                    "fps": num(mode.get("fps")) if num(mode.get("fps")) is not None else num(gta.get("fps")),
                    "testers": int(num(mode.get("testers")) or 0),
                    "linux_reports": linux_reports,
                    "linux_fps": num(linux.get("fps")) if linux_reports >= cls.PORTWATCH_MIN_LINUX_REPORTS else None,
                }
                if best is None or (entry["score"], entry["works"]) > (best["score"], best["works"]):
                    best = entry
                if entry["linux_fps"] is not None and (best_linux is None or entry["linux_fps"] > best_linux[0]):
                    best_linux = (entry["linux_fps"], entry["linux_reports"], entry["rt"])
            if best:
                if best["linux_fps"] is None and best_linux:
                    best["linux_fps"], best["linux_reports"], best["linux_rt"] = best_linux
                good.append(best)
        good.sort(key=lambda item: (item["score"], item["works"], item["testers"]), reverse=True)
        return good, active

    def fetch_portwatch_data(self):
        if self._portwatch_fetching:
            return  # A double-click used to start two downloads racing to redraw the page.
        self._portwatch_fetching = True
        self.log("🔄 Fetching PortWatch results…")
        for widget in self.port_scroll.winfo_children():
            widget.destroy()
        loading = ctk.CTkFrame(self.port_scroll, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
        loading.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(loading, text="Loading the latest results from PortWatch…", text_color=TEXT_MUTED, font=(UI_FONT, 14)).pack(pady=40)

        def run_fetch():
            try:
                request = urllib.request.Request(
                    self.PORTWATCH_COMMUNITY_URL,
                    headers={"User-Agent": f"GoopLauncher/{GOOP_VERSION}", "Accept": "application/json"},
                )
                with urllib.request.urlopen(request, timeout=25) as response:
                    data = json.loads(response.read(8 * 1024 * 1024).decode("utf-8-sig"))
                if not isinstance(data, dict) or not isinstance(data.get("builds"), dict):
                    raise ValueError("PortWatch returned data in an unexpected format.")
                self._ui_call(lambda payload=data: self._finish_portwatch_fetch(lambda: self.render_portwatch_dashboard(payload)))
                self.log("✅ PortWatch results loaded.")
            except Exception as error:
                message = str(error)
                self._ui_call(lambda msg=message: self._finish_portwatch_fetch(lambda: self.show_portwatch_error(msg)))
                self.log(f"❌ PortWatch fetch error: {message}")

        threading.Thread(target=run_fetch, daemon=True).start()

    def _finish_portwatch_fetch(self, render):
        self._portwatch_fetching = False
        try:
            render()
        except Exception as exc:
            self.log(f"❌ Could not display PortWatch data: {exc}")

    def show_portwatch_error(self, err_msg):
        for widget in self.port_scroll.winfo_children():
            widget.destroy()
        card = ctk.CTkFrame(self.port_scroll, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
        card.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(card, text="Couldn't load PortWatch", text_color=DANGER, font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).pack(pady=(30, 4))
        ctk.CTkLabel(card, text=err_msg, text_color=TEXT_MUTED, font=(UI_FONT, 12), wraplength=760).pack(pady=(0, 30))

    def render_portwatch_dashboard(self, data):
        self._portwatch_data = data
        for widget in self.port_scroll.winfo_children():
            widget.destroy()
        good, active = self._portwatch_good_builds(data)
        linux_only = self._pw_filter_var.get() == "Tested on Linux"
        shown = [item for item in good if item["linux_fps"] is not None] if linux_only else good

        bar = ctk.CTkFrame(self.port_scroll, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        bar.grid_columnconfigure(0, weight=1)
        updated = str(data.get("updated") or "")
        try:
            updated_text = datetime.fromisoformat(updated.replace("Z", "+00:00")).astimezone().strftime("%b %d, %H:%M")
        except ValueError:
            updated_text = updated or "unknown"
        ctk.CTkLabel(bar, text=f"{len(good)} working ports  ·  out of {active} in testing  ·  updated {updated_text}",
                     text_color=TEXT_MUTED, font=(UI_FONT, 13), anchor="w").grid(row=0, column=0, sticky="w")
        ctk.CTkSegmentedButton(
            bar, values=["Working ports", "Tested on Linux"], variable=self._pw_filter_var, height=32,
            fg_color=CARD_BG, selected_color=HOVER_BG, selected_hover_color=HOVER_BG,
            unselected_color=CARD_BG, unselected_hover_color=SURFACE_2, text_color=TEXT,
            font=ctk.CTkFont(family=UI_FONT, size=12, weight="bold"),
            command=lambda _value: self.render_portwatch_dashboard(self._portwatch_data),
        ).grid(row=0, column=1, sticky="e")

        if not shown:
            empty = ctk.CTkFrame(self.port_scroll, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
            empty.grid(row=1, column=0, sticky="ew")
            ctk.CTkLabel(empty, text="No ports match right now" if good else "No ports meet the bar right now", text_color=TEXT,
                         font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).pack(pady=(30, 4))
            ctk.CTkLabel(empty, text="None of the working ports have enough Linux reports yet." if good else "Check back later; PortWatch updates as testers report in.",
                         text_color=TEXT_MUTED, font=(UI_FONT, 13)).pack(pady=(0, 30))
        for rank, item in enumerate(shown, start=1):
            card = ctk.CTkFrame(self.port_scroll, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
            card.grid(row=rank, column=0, sticky="ew", pady=(0, 12))
            card.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(card, text=f"#{rank}", width=46, text_color=ACCENT if rank <= 3 else TEXT_FAINT,
                         font=ctk.CTkFont(family=UI_FONT, size=20, weight="bold")).grid(row=0, column=0, rowspan=3, sticky="n", padx=(16, 4), pady=(16, 0))
            title_row = ctk.CTkFrame(card, fg_color="transparent")
            title_row.grid(row=0, column=1, sticky="ew", pady=(16, 0))
            ctk.CTkLabel(title_row, text=item["name"], text_color=TEXT, font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).pack(side="left")
            chips = [("Ray tracing on" if item["rt"] == "on" else "Ray tracing off", TEXT_MUTED)]
            if item["linux_fps"] is not None:
                other_mode = item.get("linux_rt") and item["linux_rt"] != item["rt"]
                chips.append((f"Linux · {item['linux_fps']:.0f} FPS" + (f" (RT {item['linux_rt']})" if other_mode else ""), SUCCESS))
            for text, color in chips:
                ctk.CTkLabel(title_row, text=f"  {text}  ", height=24, corner_radius=12, fg_color=SURFACE_2, text_color=color,
                             font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold")).pack(side="left", padx=(10, 0))
            score_box = ctk.CTkFrame(card, fg_color="transparent")
            score_box.grid(row=0, column=2, rowspan=2, sticky="ne", padx=18, pady=(14, 0))
            ctk.CTkLabel(score_box, text=f"{item['score']:.0f}", text_color=TEXT, font=ctk.CTkFont(family=UI_FONT, size=26, weight="bold")).pack(side="left")
            ctk.CTkLabel(score_box, text=" / 100", text_color=TEXT_FAINT, font=(UI_FONT, 12)).pack(side="left", anchor="s", pady=(0, 5))
            progress = ctk.CTkProgressBar(card, height=12, corner_radius=5, fg_color=SURFACE_2,
                                          progress_color=ACCENT if item["score"] >= 80 else _blend(ACCENT, WARNING, 0.5))
            progress.grid(row=1, column=1, sticky="ew", pady=(10, 6))
            progress._goo_phase = 0  # slime flows through the score bar (driven by _ceiling_tick)
            progress.set(item["score"] / 100.0)
            self._flow_bars.append(progress)
            facts = [f"Works for {item['works'] * 100:.0f}% of testers"]
            if item["crashes"] is not None:
                facts.append(f"{item['crashes']:.1f} crashes / hour")
            if item["fps"] is not None:
                facts.append(f"{item['fps']:.0f} FPS on PortWatch's test PC")
            facts.append(f"{item['testers']:,} testers")
            ctk.CTkLabel(card, text="  ·  ".join(facts), text_color=TEXT_MUTED, font=(UI_FONT, 12), anchor="w").grid(row=2, column=1, sticky="w", pady=(0, 16))
            if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", item["repo"]):
                ctk.CTkButton(card, text="View on GitHub", width=120, height=32, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                              command=lambda repo=item["repo"]: webbrowser.open(f"https://github.com/{repo}")).grid(row=2, column=2, sticky="e", padx=18, pady=(0, 16))
        reference = data.get("reference")
        ctk.CTkLabel(
            self.port_scroll,
            text=(f"Scores are PortWatch Lab results measured on {reference}. " if reference else "Scores are PortWatch Lab results. ")
            + f"Only builds that are playable, score {self.PORTWATCH_MIN_SCORE}+ and work for {self.PORTWATCH_MIN_WORKS_SHARE:.0%} of testers are shown.",
            text_color=TEXT_FAINT, font=(UI_FONT, 11), wraplength=860, justify="left", anchor="w",
        ).grid(row=len(shown) + 2, column=0, sticky="w", padx=4, pady=(4, 20))

    def detect_proton_versions(self):
        """Return installed Proton tool directories UMU can use."""
        home = os.path.expanduser("~")
        roots = [
            os.path.join(home, ".local/share/Steam/compatibilitytools.d"),
            os.path.join(home, ".steam/root/compatibilitytools.d"),
            os.path.join(home, ".steam/steam/compatibilitytools.d"),
            os.path.join(home, ".var/app/com.valvesoftware.Steam/.local/share/Steam/compatibilitytools.d"),
            os.path.join(home, ".local/share/Steam/steamapps/common"),
            "/usr/share/steam/compatibilitytools.d",
        ]
        found = []
        for root in roots:
            if not os.path.isdir(root):
                continue
            try:
                for name in sorted(os.listdir(root)):
                    path = os.path.join(root, name)
                    if not os.path.isdir(path):
                        continue
                    lower = name.lower()
                    looks_like_proton = "proton" in lower or lower.startswith("ge-")
                    if looks_like_proton and (os.path.isfile(os.path.join(path, "proton")) or os.path.isdir(os.path.join(path, "files"))):
                        if path not in found:
                            found.append(path)
            except OSError:
                continue
        # Newest first by version number ("Proton 9.0" before "Proton 8.0",
        # "GE-Proton10-1" before "GE-Proton9-27"), so the default pick is the newest.
        found.sort(key=lambda path: _natural_key(os.path.basename(path)), reverse=True)
        return found

    def refresh_proton_versions(self):
        """Rescan for Proton builds installed since Goop started."""
        current = self.proton_var.get()
        self.proton_options = ["UMU default"] + self.detect_proton_versions()
        self.proton_menu.configure(values=self.proton_options)
        if current not in self.proton_options:
            self.proton_var.set("UMU default")
        self.log(f"🔄 Found {len(self.proton_options) - 1} Proton installation(s).")

    # ==================== VIEW 5: SETTINGS ====================
    def build_settings_view(self):
        """Fills the Appearance, Launch and Advanced sections of the Setup/Settings page."""
        look = self.setup_sections["look"]
        self.section_header(look, "Appearance", "Goop's colors, text style and text size.")
        self.build_theme_card(look, 2)

        view = self.setup_sections["launch"]
        self.section_header(view, "Launch", "How the game starts. Changes are saved when you press Play or close Goop.")

        card1 = self.create_card(view, "Console & graphics", 2)
        card1.grid_columnconfigure(1, weight=1)
        card1.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(card1, text="Console", text_color=TEXT_MUTED).grid(row=1, column=0, padx=(15, 10), pady=10, sticky="w")
        self.console_var = ctk.StringVar(value="Series X")
        ctk.CTkOptionMenu(card1, values=CONSOLE_OPTIONS, variable=self.console_var, fg_color=INPUT_BG, button_color=SURFACE_2).grid(row=1, column=1, padx=(0, 20), pady=10, sticky="ew")

        ctk.CTkLabel(card1, text="Resolution", text_color=TEXT_MUTED).grid(row=1, column=2, padx=(10, 10), pady=10, sticky="w")
        self.res_var = ctk.StringVar(value="1440p")
        self.res_menu = ctk.CTkOptionMenu(card1, values=RESOLUTION_OPTIONS, variable=self.res_var, fg_color=INPUT_BG, button_color=SURFACE_2)
        self.res_menu.grid(row=1, column=3, padx=(0, 15), pady=10, sticky="ew")
        # Text depends on the selected port; filled in by _update_port_settings_hints().
        self.console_res_hint = ctk.CTkLabel(
            card1, text="", font=(UI_FONT, 11), text_color=TEXT_MUTED, wraplength=760, justify="left"
        )
        self.console_res_hint.grid(row=2, column=0, columnspan=4, padx=15, pady=(0, 12), sticky="w")

        profile_card = self.create_card(view, "Graphics preset", 3)
        profile_card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(
            profile_card, text="Preset", text_color=TEXT_MUTED
        ).grid(row=1, column=0, padx=(15, 10), pady=10, sticky="w")
        self.graphics_preset_var = ctk.StringVar(value=DEFAULT_GRAPHICS_PRESET)
        self.graphics_preset_menu = ctk.CTkOptionMenu(
            profile_card, values=list(GRAPHICS_PRESETS.keys()),
            variable=self.graphics_preset_var, fg_color=INPUT_BG, button_color=SURFACE_2, height=34,
            command=lambda _value: (self._update_graphics_preset_hint(), self.save_config()),
        )
        self.graphics_preset_menu.grid(row=1, column=1, padx=(0, 15), pady=10, sticky="ew")
        self.graphics_preset_hint = ctk.CTkLabel(
            profile_card, text="", font=(UI_FONT, 11), text_color=TEXT_MUTED, wraplength=760, justify="left"
        )
        self.graphics_preset_hint.grid(row=2, column=0, columnspan=2, padx=15, pady=(0, 12), sticky="w")
        self._update_graphics_preset_hint()

        card2 = self.create_card(view, "Proton & prefix", 4, "Proton lets Windows games run on Linux. The prefix is a private folder that "
                                 "holds the game's Windows files. The defaults work for most people.")
        card2.grid_columnconfigure(1, weight=1)
        card2.grid_columnconfigure(3, weight=1)

        ctk.CTkLabel(card2, text="Launch method", text_color=TEXT_MUTED).grid(row=1, column=0, padx=(15, 10), pady=10, sticky="w")
        self.launch_mode_var = ctk.StringVar(value="Auto")
        ctk.CTkOptionMenu(
            card2,
            values=LAUNCH_MODES,
            variable=self.launch_mode_var,
            fg_color=INPUT_BG,
            button_color=SURFACE_2,
        ).grid(row=1, column=1, padx=(0, 15), pady=10, sticky="ew")

        ctk.CTkLabel(card2, text="Game ID (UMU)", text_color=TEXT_MUTED).grid(row=1, column=2, padx=(10, 10), pady=10, sticky="w")
        self.gameid_entry = ctk.CTkEntry(card2, fg_color=INPUT_BG, border_color=BORDER_COLOR)
        self.gameid_entry.insert(0, "umu-default")
        self.gameid_entry.grid(row=1, column=3, padx=(0, 15), pady=10, sticky="ew")

        ctk.CTkLabel(card2, text="Proton version", text_color=TEXT_MUTED).grid(row=2, column=0, padx=(15, 10), pady=10, sticky="w")
        proton_options = ["UMU default"] + self.detect_proton_versions()
        self.proton_options = proton_options
        self.proton_var = ctk.StringVar(value=proton_options[1] if len(proton_options) > 1 else "UMU default")
        proton_row = ctk.CTkFrame(card2, fg_color="transparent")
        proton_row.grid(row=2, column=1, columnspan=3, padx=(0, 15), pady=10, sticky="ew")
        proton_row.grid_columnconfigure(0, weight=1)
        self.proton_menu = ctk.CTkOptionMenu(
            proton_row,
            values=proton_options,
            variable=self.proton_var,
            fg_color=INPUT_BG,
            button_color=SURFACE_2,
        )
        self.proton_menu.grid(row=0, column=0, sticky="ew", padx=(0, 10))
        ctk.CTkButton(
            proton_row, text="Rescan", width=90, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.refresh_proton_versions
        ).grid(row=0, column=1)

        ctk.CTkLabel(card2, text="Wine prefix", text_color=TEXT_MUTED).grid(row=3, column=0, padx=(15, 10), pady=(0, 15), sticky="w")
        f1 = ctk.CTkFrame(card2, fg_color="transparent")
        f1.grid(row=3, column=1, columnspan=3, padx=(0, 15), pady=(0, 15), sticky="ew")
        self.wineprefix_entry = ctk.CTkEntry(f1, fg_color=INPUT_BG, border_color=BORDER_COLOR)
        self.wineprefix_entry.insert(0, os.path.expanduser("~/.local/share/GoopLauncher/prefixes/default"))
        self.wineprefix_entry.pack(side="left", fill="x", expand=True, padx=(0, 10))
        ctk.CTkButton(f1, text="Create prefix", width=90, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.init_wineprefix).pack(side="right")

        tracking = self.create_card(view, "While you play", 5, "Goop can step aside and measure how the game runs. GameMode and MangoHud are off by default.")
        tracking.grid_columnconfigure(1, weight=1)
        self.gamemode_var = ctk.BooleanVar(value=False)
        self.mangohud_var = ctk.BooleanVar(value=False)
        self.minimize_var = ctk.BooleanVar(value=True)
        ctk.CTkCheckBox(
            tracking, text="Minimize Goop while playing", variable=self.minimize_var,
            command=self.save_config, fg_color=ACCENT, hover_color=ACCENT_HOVER
        ).grid(row=1, column=0, columnspan=3, padx=15, pady=(4, 0), sticky="w")
        ctk.CTkLabel(
            tracking, text="Goop gets out of the way once the game is running and comes back when it closes. Uses almost nothing while hidden.",
            font=(UI_FONT, 11), text_color=TEXT_FAINT, anchor="w"
        ).grid(row=2, column=0, columnspan=3, padx=(47, 15), pady=(0, 8), sticky="w")
        ctk.CTkCheckBox(
            tracking, text="Use GameMode while playing", variable=self.gamemode_var,
            command=self.save_config, fg_color=ACCENT, hover_color=ACCENT_HOVER
        ).grid(row=3, column=0, columnspan=3, padx=15, pady=(4, 0), sticky="w")
        ctk.CTkLabel(
            tracking, text="Lets Linux prioritize the game while it runs. Needs the gamemode package.",
            font=(UI_FONT, 11), text_color=TEXT_FAINT, anchor="w"
        ).grid(row=4, column=0, columnspan=3, padx=(47, 15), pady=(0, 8), sticky="w")
        ctk.CTkCheckBox(
            tracking, text="Measure every frame with MangoHud", variable=self.mangohud_var,
            command=self.save_config, fg_color=ACCENT, hover_color=ACCENT_HOVER
        ).grid(row=5, column=0, columnspan=3, padx=15, pady=(4, 0), sticky="w")
        ctk.CTkLabel(
            tracking, text="Shows an FPS overlay in-game and records every frame, which unlocks 1% lows and stutter insights. Needs the mangohud package.",
            font=(UI_FONT, 11), text_color=TEXT_FAINT, anchor="w", wraplength=760, justify="left"
        ).grid(row=6, column=0, columnspan=3, padx=(47, 15), pady=(0, 8), sticky="w")
        ctk.CTkLabel(tracking, text="Skip the first", text_color=TEXT_MUTED).grid(row=7, column=0, padx=(15, 8), pady=(4, 16), sticky="w")
        warmup_row = ctk.CTkFrame(tracking, fg_color="transparent")
        warmup_row.grid(row=7, column=1, columnspan=2, sticky="w", pady=(4, 16))
        self.benchmark_warmup_entry = ctk.CTkEntry(warmup_row, width=70, height=34, fg_color=INPUT_BG, border_color=BORDER_COLOR)
        self.benchmark_warmup_entry.insert(0, "60")
        self.benchmark_warmup_entry.pack(side="left")
        ctk.CTkLabel(
            warmup_row, text="seconds of each session in stats (loading screens skew the numbers).",
            text_color=TEXT_MUTED
        ).pack(side="left", padx=(8, 0))

        self.build_app_menu_card(view, 6)
        self.build_steam_card(view, 7)
        self._fold_cards(view, open_first=True)

        view = self.setup_sections["advanced"]
        self.section_header(view, "Advanced", "Rarely needed. Only change these if a port's guide tells you to.")
        card4 = self.create_card(view, "Port folder & build", 2)
        card4.grid_columnconfigure(1, weight=1)

        ctk.CTkLabel(card4, text="Port folder", text_color=TEXT_MUTED).grid(row=1, column=0, padx=(15, 10), pady=10, sticky="w")
        self.path_entry = ctk.CTkEntry(card4, fg_color=INPUT_BG, border_color=BORDER_COLOR)
        self.path_entry.grid(row=1, column=1, padx=(0, 10), pady=10, sticky="ew")
        ctk.CTkButton(card4, text="Browse", width=80, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.browse_runner_folder).grid(row=1, column=2, padx=(0, 15), pady=10)

        ctk.CTkLabel(card4, text="Build command", text_color=TEXT_MUTED).grid(row=2, column=0, padx=(15, 10), pady=10, sticky="w")
        self.build_cmd_entry = ctk.CTkEntry(card4, fg_color=INPUT_BG, border_color=BORDER_COLOR)
        self.build_cmd_entry.grid(row=2, column=1, columnspan=2, padx=(0, 15), pady=10, sticky="ew")

        card5 = self.create_card(view, "Environment variables", 3)
        card5.grid_columnconfigure(0, weight=1)
        self.env_box = ctk.CTkTextbox(card5, height=80, fg_color=INPUT_BG, border_color=BORDER_COLOR, border_width=1, font=(MONO_FONT, 12))
        self.env_box.grid(row=1, column=0, sticky="ew", padx=15, pady=(0, 10))
        self.env_box.insert("1.0", "# Optional environment variables; leave blank unless needed")

        f2 = ctk.CTkFrame(card5, fg_color="transparent")
        f2.grid(row=2, column=0, sticky="ew", padx=15, pady=(0, 15))
        ctk.CTkButton(f2, text="Check dependencies", fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.check_deps).pack(side="left", padx=(0, 8))
        ctk.CTkButton(f2, text="Install basic packages (Fedora)", fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.install_deps).pack(side="left")
        self._fold_cards(view)

    # ==================== HELPERS & LOGIC ====================
    # ---------- Theme picker ----------
    THEME_SWATCH_KEYS = ("ACCENT", "ACCENT_HOVER", "CARD_BG", "SURFACE_2", "SUCCESS", "WARNING", "DANGER")

    def build_theme_card(self, view, row):
        card = self.create_card(view, "Theme", row, "Changing it restarts Goop.")
        card.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(card, text="Color scheme", text_color=TEXT_MUTED).grid(row=2, column=0, padx=(15, 10), pady=(4, 6), sticky="w")
        self.theme_var = ctk.StringVar(value=ACTIVE_THEME)
        ctk.CTkOptionMenu(card, values=list(THEMES.keys()), variable=self.theme_var, command=self._on_theme_pick,
                          fg_color=INPUT_BG, button_color=SURFACE_2, height=34).grid(row=2, column=1, padx=(0, 10), pady=(4, 6), sticky="ew")
        self.theme_apply_btn = ctk.CTkButton(card, text="Apply & restart", width=140, height=34, fg_color=ACCENT,
                                             text_color=BLACK, hover_color=ACCENT_HOVER, command=self._apply_theme_and_restart)
        self.theme_apply_btn.grid(row=2, column=2, padx=(0, 15), pady=(4, 6))
        # Color chips previewing the selected scheme.
        swatches = ctk.CTkFrame(card, fg_color="transparent")
        swatches.grid(row=3, column=0, columnspan=3, padx=15, pady=(2, 14), sticky="w")
        self._theme_chips = [ctk.CTkFrame(swatches, width=34, height=20, corner_radius=6, border_width=1,
                                          border_color=CARD_BORDER) for _ in self.THEME_SWATCH_KEYS]
        for chip in self._theme_chips:
            chip.pack(side="left", padx=(0, 6))
        self.theme_note = ctk.CTkLabel(swatches, text="", font=(UI_FONT, 11), text_color=TEXT_FAINT)
        self.theme_note.pack(side="left", padx=(8, 0))
        self.pixel_text_var = ctk.BooleanVar(value=PIXEL_TEXT_SETTING)
        ctk.CTkCheckBox(card, text="Pixel text (turn off for plainer, easier-to-read text)",
                        variable=self.pixel_text_var, command=lambda: self._on_theme_pick(self.theme_var.get()),
                        text_color=TEXT_MUTED).grid(row=4, column=0, columnspan=3, padx=15, pady=(0, 10), sticky="w")
        ctk.CTkLabel(card, text="Text size", text_color=TEXT_MUTED).grid(row=5, column=0, padx=(15, 10), pady=(0, 14), sticky="w")
        self.ui_size_var = ctk.StringVar(value=UI_SIZE_SETTING)
        size_row = ctk.CTkFrame(card, fg_color="transparent")
        size_row.grid(row=5, column=1, columnspan=2, padx=(0, 15), pady=(0, 14), sticky="w")
        ctk.CTkSegmentedButton(size_row, values=list(UI_SIZES), variable=self.ui_size_var,
                               command=lambda _v: self._on_theme_pick(self.theme_var.get())).pack(side="left")
        ctk.CTkLabel(size_row, text="TV makes everything bigger, for playing from the couch.", font=(UI_FONT, 11),
                     text_color=TEXT_FAINT).pack(side="left", padx=(12, 0))
        self._on_theme_pick(ACTIVE_THEME)

    DESKTOP_ENTRY = os.path.expanduser("~/.local/share/applications/goop-launcher.desktop")

    def build_app_menu_card(self, view, row):
        card = self.create_card(view, "App menu", row, "Start Goop from your desktop's app launcher instead of a terminal.")
        card.grid_columnconfigure(0, weight=1)
        self.app_menu_note = ctk.CTkLabel(card, text="", font=(UI_FONT, 12), text_color=TEXT_MUTED, anchor="w")
        self.app_menu_note.grid(row=2, column=0, padx=15, pady=(4, 14), sticky="w")
        self.app_menu_btn = ctk.CTkButton(card, text="", width=170, height=34, fg_color=SURFACE_2, text_color=TEXT,
                                          hover_color=HOVER_BG, command=self.toggle_app_menu_entry)
        self.app_menu_btn.grid(row=2, column=1, padx=15, pady=(4, 14))
        self._refresh_app_menu_card()

    def _refresh_app_menu_card(self):
        added = os.path.isfile(self.DESKTOP_ENTRY)
        self.app_menu_note.configure(text="Goop is in your app menu." if added else "Goop isn't in your app menu yet.")
        self.app_menu_btn.configure(text="Remove from app menu" if added else "Add to app menu")

    def toggle_app_menu_entry(self):
        try:
            if os.path.isfile(self.DESKTOP_ENTRY):
                os.remove(self.DESKTOP_ENTRY)
                self.log("🗑 Removed Goop from the app menu.")
            else:
                script = os.path.abspath(__file__)
                icon = os.path.join(APP_ROOT, "assets", "goop_logo_256.png")
                quote = lambda text: '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
                os.makedirs(os.path.dirname(self.DESKTOP_ENTRY), exist_ok=True)
                with open(self.DESKTOP_ENTRY, "w", encoding="utf-8") as handle:
                    handle.write("[Desktop Entry]\nType=Application\nName=Goop Launcher\n"
                                 "Comment=Set up and play GTA VI ports on Linux\n"
                                 f"Exec={quote(sys.executable)} {quote(script)}\nPath={APP_ROOT}\nIcon={icon}\n"
                                 "Terminal=false\nCategories=Game;\nActions=play;\n\n"
                                 "[Desktop Action play]\nName=Play GTA VI\n"
                                 f"Exec={quote(sys.executable)} {quote(script)} --play\n")
                self.log("📌 Added Goop to the app menu. Look for Goop Launcher under Games.")
        except OSError as exc:
            self.log(f"❌ Couldn't change the app menu entry: {exc}")
        self._refresh_app_menu_card()

    def _on_theme_pick(self, name):
        theme = THEMES.get(name, THEMES[DEFAULT_THEME])
        for chip, key in zip(self._theme_chips, self.THEME_SWATCH_KEYS):
            chip.configure(fg_color=theme[key])
        current = name == ACTIVE_THEME
        text_changed = self._look_changed()
        self.theme_note.configure(text="Current theme" if current else f"Click Apply & restart to switch to {name}.")
        current = current and not text_changed
        if text_changed and name == ACTIVE_THEME:
            self.theme_note.configure(text="Click Apply & restart to see the change.")
        self.theme_apply_btn.configure(state="disabled" if current else "normal")

    def _look_changed(self):
        """True if the pixel-text or text-size setting differs from what's running."""
        pixel_var = getattr(self, "pixel_text_var", None)
        size_var = getattr(self, "ui_size_var", None)
        return ((pixel_var is not None and bool(pixel_var.get()) != PIXEL_TEXT_SETTING)
                or (size_var is not None and size_var.get() != UI_SIZE_SETTING))

    def _apply_theme_and_restart(self):
        name = self.theme_var.get()
        text_changed = self._look_changed()
        if name not in THEMES or (name == ACTIVE_THEME and not text_changed):
            return
        self._restart_after_exit = True
        self.on_closing()  # Saves config (with the new theme) and asks first if a game is running.
        if not getattr(self, "_exit_in_progress", False):
            self._restart_after_exit = False  # The user chose to keep the game running.

    def fact_row(self, parent, specs):
        """A quiet row of small facts (caption over value, thin dividers between),
        used instead of big stat tiles. Returns {key: value label}."""
        row = ctk.CTkFrame(parent, fg_color="transparent")
        labels = {}
        for index, (key, caption) in enumerate(specs):
            if index:
                ctk.CTkFrame(row, width=1, height=30, fg_color=CARD_BORDER).pack(side="left", padx=18)
            cell = ctk.CTkFrame(row, fg_color="transparent")
            cell.pack(side="left")
            ctk.CTkLabel(cell, text=caption, text_color=TEXT_FAINT, font=(UI_FONT, 11), anchor="w", height=16).pack(anchor="w")
            value = ctk.CTkLabel(cell, text="—", text_color=TEXT, anchor="w", height=20,
                                 font=ctk.CTkFont(family=UI_FONT, size=14, weight="bold"))
            value.pack(anchor="w")
            labels[key] = value
        row.labels = labels
        return row

    def create_card(self, parent, title, row, subtitle=None):
        """A flat rounded surface with a bold title (and optional caption)."""
        frame = ctk.CTkFrame(parent, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
        frame.grid(row=row, column=0, sticky="ew", pady=(0, 16))
        if title:
            heading = ctk.CTkFrame(frame, fg_color="transparent")
            heading.grid(row=0, column=0, sticky="w", padx=15, pady=(16, 6), columnspan=6)
            ctk.CTkLabel(
                heading, text=title, font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold"),
                text_color=TEXT, anchor="w"
            ).pack(anchor="w")
            if subtitle:
                ctk.CTkLabel(
                    heading, text=subtitle, font=(UI_FONT, 12), text_color=TEXT_FAINT, anchor="w"
                ).pack(anchor="w", pady=(1, 0))
            frame._goop_heading = heading
        return frame

    def _fold_cards(self, view, open_first=False):
        """Turn the titled cards of a section into dropdowns: click a title to open or close it."""
        cards = [w for w in view.winfo_children() if getattr(w, "_goop_heading", None) is not None]
        for index, card in enumerate(cards):
            self._make_foldable(card, opened=open_first and index == 0)

    def _make_foldable(self, card, opened=False):
        heading = card._goop_heading
        chevron = ctk.CTkLabel(card, text="", width=24, font=(UI_FONT, 16, "bold"), text_color=TEXT_MUTED, cursor="hand2")
        scale = card._get_widget_scaling()

        def paint(is_open):
            chevron.configure(text="▾" if is_open else "▸")
            title_h = sum(w.winfo_reqheight() for w in heading.winfo_children()) / scale + 1
            chevron.place(relx=1.0, x=-18, y=round((16 + title_h / 2) * scale), anchor="e")
            heading.grid_configure(pady=(16, 6 if is_open else 16))
            if is_open:
                for widget in card._goop_folded:
                    if widget.winfo_exists():
                        widget.grid()  # grid_remove kept its old options
                card._goop_folded = []
            else:
                card._goop_folded = [w for w in card.winfo_children()
                                     if w is not heading and w.winfo_manager() == "grid"]
                for widget in card._goop_folded:
                    widget.grid_remove()
            card._goop_open = is_open

        def toggle(_event=None):
            paint(not card._goop_open)

        for widget in (heading, chevron, *heading.winfo_children()):
            widget.configure(cursor="hand2")
            widget.bind("<Button-1>", toggle)
        card._goop_open, card._goop_folded = opened, []
        card.after_idle(lambda: paint(opened))  # the title's height is known once Tk has laid it out

    def page_header(self, view, title, subtitle, row=0):
        """Large page title plus a muted one-line description."""
        ctk.CTkLabel(
            view, text=title, font=ctk.CTkFont(family=UI_FONT, size=28, weight="bold"),
            text_color=TEXT, anchor="w"
        ).grid(row=row, column=0, sticky="w", pady=(2, 0))
        ctk.CTkLabel(
            view, text=subtitle, font=(UI_FONT, 13), text_color=TEXT_MUTED,
            anchor="w", justify="left", wraplength=860
        ).grid(row=row + 1, column=0, sticky="w", pady=(2, 18))

    @staticmethod
    def _os_pretty_name():
        try:
            with open("/etc/os-release", encoding="utf-8") as handle:
                for line in handle:
                    if line.startswith("PRETTY_NAME="):
                        return line.split("=", 1)[1].strip().strip('"').strip("'") or "Linux"
        except OSError:
            pass
        return "Linux"

    def _refresh_status_bar(self):
        """Bottom-bar indicator for what Goop is doing right now."""
        label = getattr(self, "status_activity_label", None)
        if label is None:
            return
        with self.operation_lock:
            token = self.active_operation
        if token is None:
            text, color = "● Idle", TEXT_FAINT
        elif token.get("kind") == "launch":
            with self.perf_lock:
                started = (self.perf_session or {}).get("started_monotonic")
            elapsed = self._format_duration(time.monotonic() - started) if started else ""
            text, color = f"● Playing GTA VI  {elapsed}".rstrip(), SUCCESS
        else:
            text, color = f"● {str(token.get('kind', 'Working')).capitalize()}…", ACCENT
        if label.cget("text") != text:
            label.configure(text=text, text_color=color)

    def toggle_log_console(self):
        self.log_expanded = not self.log_expanded
        if self.log_expanded:
            self.log_body.grid()
            self.log_toggle_btn.configure(text="▾  Activity log", text_color=TEXT)
        else:
            self.log_body.grid_remove()
            self.log_toggle_btn.configure(text="▴  Activity log", text_color=TEXT_MUTED)

    def clear_log(self):
        self.log_box.delete("1.0", "end")
        self._log_lines = 0
        self.log_summary_label.configure(text="Log cleared. The full history is still in the log file.")

    def copy_log_to_clipboard(self):
        text = self.log_box.get("1.0", "end").strip()
        if not text:
            self.log_summary_label.configure(text="The activity log is empty.")
            return
        try:
            self.clipboard_clear()
            self.clipboard_append(text)
            self.log_summary_label.configure(text=f"Copied {len(text.splitlines())} log lines to the clipboard.")
        except Exception as exc:
            self.log_summary_label.configure(text=f"Could not copy the log: {exc}")

    def open_log_file(self):
        with self._log_file_lock:
            if self._log_file:
                try:
                    self._log_file.flush()
                except OSError:
                    pass
        if os.path.isfile(LOG_FILE):
            self._open_with_desktop(LOG_FILE)
        else:
            self.log(f"ℹ️ No log file has been written yet ({LOG_FILE}).")

    def _init_log_file(self):
        """Open Goop's folder/logs/goop.log so the history survives a crash or Clear."""
        try:
            os.makedirs(LOG_DIR, mode=0o700, exist_ok=True)
            if os.path.isfile(LOG_FILE) and os.path.getsize(LOG_FILE) > LOG_FILE_MAX_START_BYTES:
                os.replace(LOG_FILE, LOG_FILE + ".1")
            # Line-buffered so the last lines before a crash are actually on disk.
            self._log_file = open(LOG_FILE, "a", encoding="utf-8", errors="replace", buffering=1)
            try:
                os.chmod(LOG_FILE, 0o600)
            except OSError:
                pass
            self._log_file.write(f"\n===== Goop Launcher {GOOP_VERSION} started {datetime.now().isoformat(timespec='seconds')} =====\n")
            self._log_file.flush()
        except OSError:
            self._log_file = None

    def _write_log_file(self, text):
        with self._log_file_lock:
            if not self._log_file:
                return
            try:
                line = f"{datetime.now().strftime('%H:%M:%S')} {text}\n"
                self._log_file.write(line)
                self._log_file_bytes += len(line)
                if self._log_file_bytes > LOG_FILE_MAX_SESSION_BYTES:
                    self._log_file.write("===== Log size limit reached for this run; further lines appear only on screen =====\n")
                    self._log_file.close()
                    self._log_file = None
            except (OSError, ValueError):
                self._log_file = None

    def log(self, message):
        """Thread-safe log entry; also extracts real FPS/frame telemetry when available.

        Lines are queued and drawn by the Tk main loop in batches, so worker
        threads never call Tk directly and a chatty game cannot flood the UI.
        """
        if self.closing:
            return
        text = str(message)
        try:
            self._capture_runner_telemetry(text)
        except Exception:
            pass
        self._write_log_file(text)
        self._log_queue.append(text)

    def _drain_log_queue(self):
        if self.closing:
            return
        active = getattr(self, "_window_active", True)
        batch = []
        try:
            # In view, draw in small batches so the log feels live. Out of view,
            # take everything at once; only the newest lines can be shown anyway.
            while self._log_queue and (len(batch) < 500 or not active):
                batch.append(self._log_queue.popleft())
            batch = batch[-LOG_CONSOLE_MAX_LINES:]
            if batch:
                self._log_ui_batch(batch)
        except Exception:
            pass
        # Check often only while lines are arriving; Goop idles quietly otherwise.
        delay = 1000 if not active else (100 if batch else 300)
        try:
            self._log_drain_after = self.after(delay, self._drain_log_queue)
        except Exception:
            self._log_drain_after = None

    def _log_ui_batch(self, lines):
        self.log_box.insert("end", "\n".join(lines) + "\n")
        self._log_lines += sum(line.count("\n") + 1 for line in lines)
        if self._log_lines > LOG_CONSOLE_MAX_LINES:
            # Keep the on-screen console fast during long sessions; the log file keeps everything.
            remove = self._log_lines - (LOG_CONSOLE_MAX_LINES - LOG_CONSOLE_TRIM_LINES)
            self.log_box.delete("1.0", f"{remove + 1}.0")
            self._log_lines -= remove
        self.log_box.see("end")
        compact = " ".join(lines[-1].split())
        if len(compact) > 105:
            compact = compact[:102] + "..."
        self.log_summary_label.configure(text=compact or "Activity logged.")

    def open_custom_folder(self, entry_widget):
        raw = entry_widget.get().strip()
        if not raw:
            self.log("❌ Choose a folder first with Browse.")
            return
        path = os.path.abspath(os.path.expanduser(raw))
        if os.path.exists(path):
            self._open_with_desktop(path)
        else:
            self.log(f"❌ Path does not exist: {path}")

    def save_config(self):
        """Write settings atomically so an interrupted save cannot corrupt config.json."""
        config_dir = os.path.dirname(CONFIG_FILE)
        try:
            os.makedirs(config_dir, exist_ok=True)
        except OSError as exc:
            self.log(f"❌ Could not create the settings folder: {exc}")
            return
        config = {
            "version": GOOP_VERSION,
            "game_folder": self.game_folder_entry.get().strip(),
            "game_exe": self.game_exe_entry.get().strip() or self.detected_exe,
            "launch_file": self.launch_file_entry.get().strip(),
            "runner_args": self.runner_args_entry.get().strip(),
            "launch_mode": self.launch_mode_var.get(),
            "gameid": self.gameid_entry.get().strip(),
            "proton": self.proton_var.get(),
            "wineprefix": self.wineprefix_entry.get().strip(),
            "env": self.env_box.get("1.0", "end").strip(),
            "console": self.console_var.get(),
            "res": self.res_var.get(),
            "save_path": self.save_path_entry.get().strip(),
            "mods_path": self.mods_path_entry.get().strip(),
            "path": self.path_entry.get().strip(),
            "build_cmd": self.build_cmd_entry.get().strip(),
            "custom_url": self.custom_url_entry.get().strip(),
            "preset": self.preset_var.get(),
            "larp_release_channel": self.release_channel_var.get(),
            "benchmark_warmup_seconds": self.benchmark_warmup_entry.get().strip(),
            "graphics_preset": self.graphics_preset_var.get(),
            "use_gamemode": bool(self.gamemode_var.get()),
            "minimize_while_playing": bool(self.minimize_var.get()),
            "use_mangohud": bool(self.mangohud_var.get()),
            "auto_backup_saves": bool(self.auto_backup_var.get()),
            "shader_cache": bool(self.shader_cache_var.get()),
            "shader_record": bool(self.shader_record_var.get()),
            "shader_auto_precompile": bool(self.shader_auto_var.get()),
            "shader_cache_gb": self.shader_size_entry.get().strip(),
            "theme": self.theme_var.get() if self.theme_var.get() in THEMES else ACTIVE_THEME,
            "pixel_text": bool(self.pixel_text_var.get()) if hasattr(self, "pixel_text_var") else PIXEL_TEXT_SETTING,
            "ui_size": self.ui_size_var.get() if hasattr(self, "ui_size_var") else UI_SIZE_SETTING,
            "window_geometry": self._current_window_geometry(),
            "setup_complete": bool(self.setup_complete),
            # Poked him 8+ times this run: he greets you coldly next time.
            "pal_grudge": getattr(self, "_pal_pokes", 0) >= 8,
        }
        temp_file = CONFIG_FILE + ".tmp"
        try:
            with open(temp_file, "w", encoding="utf-8") as handle:
                json.dump(config, handle, indent=2)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.chmod(temp_file, 0o600)
            except OSError:
                pass
            os.replace(temp_file, CONFIG_FILE)
            try:
                os.chmod(CONFIG_FILE, 0o600)
            except OSError:
                pass
        except OSError as exc:
            self.log(f"❌ Could not save settings: {exc}")
            try:
                if os.path.exists(temp_file):
                    os.remove(temp_file)
            except OSError:
                pass

    def _current_window_geometry(self):
        """Size and position to reopen at. While minimized (e.g. during play) keep the last normal one."""
        try:
            state = self.state()
            if state == "zoomed" or (state == "normal" and self.attributes("-zoomed")):
                return "zoomed"
            if state == "normal":
                self._saved_geometry = self.geometry()
        except Exception:
            pass
        return getattr(self, "_saved_geometry", "")

    def _restore_window_geometry(self, value):
        self._saved_geometry = value if isinstance(value, str) else ""
        try:
            if value == "zoomed":
                self.after(0, lambda: self.attributes("-zoomed", True))
                return
            match = re.fullmatch(r"(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)", value or "")
            if not match:
                return
            width, height, x, y = (int(group) for group in match.groups())
            screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
            width, height = max(980, min(width, screen_w)), max(660, min(height, screen_h))
            if 0 <= x < screen_w - 100 and 0 <= y < screen_h - 100:
                self.geometry(f"{width}x{height}+{x}+{y}")  # only if it lands on this screen
            else:
                self.geometry(f"{width}x{height}")
        except Exception:
            pass

    def load_config(self):
        if not os.path.exists(CONFIG_FILE):
            return
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            if not isinstance(cfg, dict):
                raise TypeError("config.json does not contain a settings object")

            self._restore_window_geometry(cfg.get("window_geometry"))
            self._pal_grudge = bool(cfg.get("pal_grudge", False))
            gf = cfg.get("game_folder", "")
            if gf:
                self.game_folder_entry.insert(0, gf)

            game_exe = cfg.get("game_exe", "")
            self.detected_exe = game_exe
            if game_exe and os.path.basename(game_exe).lower() == "game_scarlett_master.exe":
                self.game_exe_entry.insert(0, game_exe)
                self.game_status.configure(text="✅ GTA VI game executable selected", text_color=SUCCESS)
            elif game_exe:
                self.game_exe_entry.insert(0, game_exe)
                self.game_status.configure(text="⚠️ Selected EXE is not game_scarlett_master.exe", text_color=WARNING)
            elif gf:
                self.game_status.configure(text="⚠️ Game folder selected; choose the game EXE", text_color=WARNING)

            self.launch_file_entry.insert(0, cfg.get("launch_file", ""))
            self.runner_args_entry.insert(0, cfg.get("runner_args", ""))
            old_mode = "Wine" if cfg.get("wine", False) else "Auto"
            saved_mode = cfg.get("launch_mode", old_mode)
            # An unknown value used to make every launch fail with "Unsupported launch method".
            self.launch_mode_var.set(saved_mode if saved_mode in LAUNCH_MODES else "Auto")
            self.gameid_entry.delete(0, "end")
            self.gameid_entry.insert(0, cfg.get("gameid", "umu-default"))
            saved_proton = cfg.get("proton", "UMU default")
            proton_values = self.proton_options
            self.proton_var.set(saved_proton if saved_proton in proton_values else "UMU default")

            self.wineprefix_entry.delete(0, "end")
            self.wineprefix_entry.insert(0, cfg.get("wineprefix", os.path.expanduser("~/.local/share/GoopLauncher/prefixes/default")))
            saved_console = cfg.get("console", "Series X")
            self.console_var.set(saved_console if saved_console in CONSOLE_OPTIONS else "Series X")
            saved_res = cfg.get("res", "1440p")
            self.res_var.set(saved_res if saved_res in RESOLUTION_OPTIONS else "1440p")
            self.env_box.delete("1.0", "end")
            self.env_box.insert("1.0", cfg.get("env", "# Optional environment variables; leave blank unless needed"))
            self.save_path_entry.insert(0, cfg.get("save_path", ""))
            self.mods_path_entry.insert(0, cfg.get("mods_path", ""))
            self.path_entry.insert(0, cfg.get("path", ""))
            self.build_cmd_entry.insert(0, cfg.get("build_cmd", ""))
            self.custom_url_entry.insert(0, cfg.get("custom_url", ""))
            saved_preset = cfg.get("preset", "LarpCity (Linux)")
            if saved_preset == "LarpCity (source)":
                saved_preset = "LarpCity (Linux)"
            if saved_preset in PRESETS:
                self.preset_var.set(saved_preset)
                self.on_preset_change(saved_preset)
            self.release_channel_var.set(cfg.get("larp_release_channel", "Stable (recommended)"))
            self.benchmark_warmup_entry.delete(0, "end")
            self.benchmark_warmup_entry.insert(0, str(cfg.get("benchmark_warmup_seconds", "60")))
            # Older versions saved LarpCity presets such as "Balanced · FSR Balanced · 1440p".
            saved_preset = str(cfg.get("graphics_preset") or cfg.get("graphics_profile") or "").split(" · ")[0].strip()
            if saved_preset in GRAPHICS_PRESETS:
                self.graphics_preset_var.set(saved_preset)
            self._update_graphics_preset_hint()
            self.gamemode_var.set(bool(cfg.get("use_gamemode", False)))
            self.minimize_var.set(bool(cfg.get("minimize_while_playing", True)))
            self.mangohud_var.set(bool(cfg.get("use_mangohud", False)))
            self.auto_backup_var.set(bool(cfg.get("auto_backup_saves", True)))
            self.shader_cache_var.set(bool(cfg.get("shader_cache", True)))
            self.shader_record_var.set(bool(cfg.get("shader_record", True)))
            self.shader_auto_var.set(bool(cfg.get("shader_auto_precompile", True)))
            self.shader_size_entry.delete(0, "end")
            self.shader_size_entry.insert(0, str(cfg.get("shader_cache_gb", "10")))
            self.setup_complete = bool(cfg.get("setup_complete", True))
        except Exception as exc:  # A bad value must never stop Goop from opening.
            broken = CONFIG_FILE + ".broken"
            try:
                shutil.copy2(CONFIG_FILE, broken)
                kept = f" A copy was kept at {broken}."
            except OSError:
                kept = ""
            self.log(f"⚠️ Could not load all settings ({exc}).{kept}")

    @staticmethod
    def _describe_graphics_settings(env):
        """e.g. "FSR balanced · 2560x1440 · 60 FPS cap" from the LarpCity or VIctory-xmem settings in use."""
        parts = []
        if "VICTORY_FSR" in env or env.get("VICTORY_OUTPUT"):
            if "VICTORY_FSR" in env:
                fsr = str(env.get("VICTORY_FSR") or "").strip()
                parts.append(f"FSR {fsr}" if fsr else "No upscaler")
            if env.get("VICTORY_OUTPUT"):
                parts.append(str(env["VICTORY_OUTPUT"]).strip())
            try:
                interval = float(env.get("VICTORY_FRAME_INTERVAL_MS") or 0)
            except ValueError:
                interval = 0
            if interval > 0:
                parts.append(f"{round(1000 / interval)} FPS cap")
            return " · ".join(parts)
        upscaler = str(env.get("LARP_UPSCALER") or "").strip()
        scale = str(env.get("LARP_UPSCALER_SCALE") or "").strip()
        if upscaler.lower() == "off":
            parts.append("No upscaler")
        elif upscaler:
            parts.append(f"{upscaler.upper()} {scale}".strip())
        if env.get("LARP_RESOLUTION"):
            parts.append(str(env["LARP_RESOLUTION"]).strip())
        if env.get("LARP_FRAME_RATE"):
            parts.append(f"{str(env['LARP_FRAME_RATE']).strip()} FPS cap")
        return " · ".join(parts)

    def browse_game_folder(self):
        folder = filedialog.askdirectory(title="Select the GTA VI installation folder")
        if not folder:
            return
        folder = os.path.abspath(os.path.expanduser(folder))
        self.game_folder_entry.delete(0, "end")
        self.game_folder_entry.insert(0, folder)

        # This launcher targets GTA VI's actual game process, not a separate launcher EXE.
        detected = self._find_gta_executable(folder)

        if detected:
            self.detected_exe = detected
            self.game_exe_entry.delete(0, "end")
            self.game_exe_entry.insert(0, detected)
            self.game_status.configure(text=f"✅ Found {os.path.basename(detected)}", text_color=SUCCESS)
            self.log(f"✨ Found game executable: {detected}")
        else:
            self.game_exe_entry.delete(0, "end")
            self.detected_exe = ""
            self.game_status.configure(text="⚠️ Folder selected; locate game_scarlett_master.exe", text_color=WARNING)
            self.log("ℹ️ Could not find game_scarlett_master.exe. Use Browse beside Game EXE and select that exact file.")
        self.save_config()

    def install_runner(self):
        """Clone a runner source repo or fast-forward an existing Git checkout."""
        choice = self.preset_var.get()
        url = self.custom_url_entry.get().strip() if choice == "Custom URL" else PRESETS.get(choice, "")
        if not url:
            self.log("❌ Enter a Git repository URL first.")
            return
        if not shutil.which("git"):
            self.log("❌ Git is not installed or is not on PATH.")
            return

        repo_name = url.rstrip("/").split("/")[-1].split("?")[0].removesuffix(".git")
        repo_name = re.sub(r"[^A-Za-z0-9._-]+", "_", repo_name)
        if repo_name in {"", ".", ".."}:
            self.log("❌ Could not determine a safe repository folder name from that URL.")
            return
        dest_dir = os.path.join(RUNNERS_DIR, repo_name)
        token = self._begin_operation("port download")
        if token is None:
            self.log("⚠️ Something else is running. Stop it before starting another task.")
            return

        self.runner_status.configure(text=f"⏳ Getting {choice} source...", text_color=WARNING)
        self.log(f"📦 Preparing source checkout: {url}")

        def worker():
            try:
                if os.path.isdir(os.path.join(dest_dir, ".git")):
                    command = ["git", "-C", dest_dir, "pull", "--ff-only"]
                    action = "Updating"
                elif os.path.exists(dest_dir):
                    raise RuntimeError(f"{dest_dir} exists but is not a Git checkout. Move it or choose another repository name.")
                else:
                    command = ["git", "clone", "--progress", url, dest_dir]
                    action = "Cloning"

                self.log(f"{action} {choice}...")
                code = self._run_tracked_command(token, command, cwd=RUNNERS_DIR, env=os.environ.copy())
                if token["cancel_requested"]:
                    raise RuntimeError("Operation cancelled.")
                if code != 0:
                    raise RuntimeError(f"Git exited with code {code}.")
                entry = self.find_runner_entry(dest_dir)
                self._ui_call(lambda: self._runner_source_ready(dest_dir, entry))
                self.log("✅ Download complete. Check the port's instructions and build it if they say to.")
            except Exception as exc:
                message = str(exc)
                self.log(f"❌ Download failed: {message}")
                self._ui_call(lambda msg=message: self.runner_status.configure(text=f"❌ {msg[:90]}", text_color=DANGER))
            finally:
                self._finish_operation(token)

        threading.Thread(target=worker, daemon=True).start()

    # ==================== AUTOMATIC PORT SETUP ====================
    def auto_setup_selected_port(self):
        """Install a supported Linux package or configure a documented port recipe."""
        choice = self.preset_var.get()
        if choice in {"LarpCity (Linux)", "LarpCity (source)"} and self.release_channel_var.get() == "Latest Linux test (experimental)":
            confirmed = messagebox.askyesno(
                "Install experimental LarpCity build?",
                "This channel installs a pre-release Linux test build. It may be less stable than the recommended stable release.\n\nContinue?",
            )
            if not confirmed:
                return
        elif choice == "VIctory-xmem":
            confirmed = messagebox.askyesno(
                "Install VIctory-xmem?",
                "VIctory-xmem runs on AMD RX 6000 or newer cards only.\n\nGoop downloads it and runs its setup, which builds its own "
                "graphics driver, Direct3D 12 layer and VIctory itself, only for this game. The first build can take 30 minutes "
                "or more and needs several GB of disk space. Afterwards Goop prepares the game's shaders once.\n\nContinue?",
            )
            if not confirmed:
                return
        self._setup_game_folder = self.game_folder_entry.get().strip()
        self._setup_existing_game_exe = self.game_exe_entry.get().strip()
        self._setup_release_channel = self.release_channel_var.get()
        self._setup_custom_url = self.custom_url_entry.get().strip()
        self._setup_wineprefix = self.wineprefix_entry.get().strip()
        self._setup_proton = self.proton_var.get()
        self._setup_console = self.console_var.get()
        self._setup_gameid = self.gameid_entry.get().strip() or "umu-default"
        token = self._begin_operation("automatic port setup")
        if token is None:
            self.log("⚠️ Another setup, build, update or launch is already running.")
            return

        self.auto_setup_btn.configure(state="disabled", text="Setting up...")
        self.runner_status.configure(text=f"⏳ Preparing {choice} for Linux...", text_color=WARNING)
        self.log(f"🧰 Starting automatic setup for {choice}...")

        def worker():
            try:
                if choice in {"LarpCity (Linux)", "LarpCity (source)"}:
                    self._auto_setup_larp(token)
                elif choice == "VIctory-xmem":
                    self._auto_setup_xmem(token)
                elif choice == "Custom URL":
                    self._auto_setup_custom(token)
                else:
                    raise RuntimeError(f"No setup recipe exists for {choice}.")
            except Exception as exc:
                message = str(exc)
                self.log(f"❌ Automatic setup failed: {message}")
                self._ui_call(lambda msg=message: self.runner_status.configure(text=f"❌ Setup failed: {msg[:100]}", text_color=DANGER))
            finally:
                self._finish_operation(token)
                self._ui_call(lambda: self.auto_setup_btn.configure(state="normal", text=self._auto_setup_label(self.preset_var.get())))

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _http_json(url):
        request = urllib.request.Request(
            url,
            headers={"User-Agent": f"GoopLauncher/{GOOP_VERSION}", "Accept": "application/vnd.github+json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429) and exc.headers.get("X-RateLimit-Remaining") == "0":
                reset = exc.headers.get("X-RateLimit-Reset")
                when = ""
                if reset and reset.isdigit():
                    when = " Try again after " + datetime.fromtimestamp(int(reset)).strftime("%H:%M") + "."
                raise RuntimeError("GitHub's API rate limit for your network has been reached (60 requests per hour without sign-in)." + when) from None
            raise RuntimeError(f"GitHub answered HTTP {exc.code} for {url}.") from None
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Could not reach GitHub: {exc.reason}. Check your internet connection.") from None

    @staticmethod
    def _safe_extract_zip(archive_path, destination):
        """Extract a ZIP without path traversal or symlink writes."""
        destination = os.path.realpath(destination)
        os.makedirs(destination, exist_ok=True)
        total_uncompressed = 0
        with zipfile.ZipFile(archive_path, "r") as archive:
            infos = archive.infolist()
            if len(infos) > 50000:
                raise RuntimeError("The release archive contains an unexpectedly large number of files.")
            for info in infos:
                name = info.filename.replace("\\", "/")
                if not name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
                    raise RuntimeError(f"Unsafe path in ZIP archive: {info.filename}")
                target = os.path.realpath(os.path.join(destination, *name.split("/")))
                if os.path.commonpath([destination, target]) != destination:
                    raise RuntimeError(f"ZIP path escapes the install folder: {info.filename}")
                mode = (info.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode):
                    raise RuntimeError(f"The release archive contains a symlink; refusing unsafe extraction: {info.filename}")
                total_uncompressed += info.file_size
                if total_uncompressed > 4 * 1024 * 1024 * 1024:
                    raise RuntimeError("The release archive expands beyond Goop's 4 GB safety limit.")
                if info.is_dir():
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with archive.open(info, "r") as source, open(target, "wb") as output:
                    shutil.copyfileobj(source, output, length=1024 * 1024)
                if mode & 0o111 or target.lower().endswith((".sh", ".appimage")):
                    try:
                        os.chmod(target, 0o755)
                    except OSError:
                        pass

    @staticmethod
    def _hash_file(path):
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @staticmethod
    def _find_larp_linux_entry(root):
        candidates = []
        for current, dirs, files in os.walk(root):
            depth = os.path.relpath(current, root).count(os.sep)
            if depth >= 6:
                dirs[:] = []
            if "run.sh" in files:
                run_path = os.path.join(current, "run.sh")
                score = 0
                if os.path.isfile(os.path.join(current, "common.sh")):
                    score += 10
                if os.path.isfile(os.path.join(current, "config.example.env")):
                    score += 5
                if os.path.basename(current).lower() == "linux":
                    score += 4
                if os.path.isfile(os.path.join(current, "README-LINUX.txt")):
                    score += 2
                candidates.append((score, run_path))
        if not candidates:
            return ""
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1]

    @staticmethod
    def _find_gta_executable(game_dir):
        if not game_dir or not os.path.isdir(game_dir):
            return ""
        preferred = os.path.join(game_dir, "game_scarlett_master.exe")
        if os.path.isfile(preferred):
            return preferred
        # This title commonly keeps the actual executable in a child `game` folder.
        for child in ("game", "Game", "bin", "Bin"):
            candidate = os.path.join(game_dir, child, "game_scarlett_master.exe")
            if os.path.isfile(candidate):
                return candidate
        visited = 0
        for current, dirs, files in os.walk(game_dir):
            depth = os.path.relpath(current, game_dir).count(os.sep)
            dirs[:] = [d for d in dirs if d not in {".git", "cache", "shadercache", "__pycache__"}]
            if depth >= 5:
                dirs[:] = []
            visited += 1
            if visited > 1200:
                break
            if "game_scarlett_master.exe" in files:
                return os.path.join(current, "game_scarlett_master.exe")
        return ""

    @staticmethod
    def _release_is_linux_test(release):
        """Use the release title/tag as well as GitHub's prerelease flag.

        GitHub's prerelease flag is useful, but relying on it alone is brittle:
        upstream sometimes labels Linux test builds in the title/tag. Conversely,
        release notes can mention older tests, so the body is intentionally not
        used to decide the channel.
        """
        marker = " ".join(str(release.get(key) or "") for key in ("name", "tag_name")).lower()
        return bool(re.search(r"\btest\b|\bexperimental\b|\bpre[- ]?release\b|(?:^|[.\-_])rc(?:[.\-_]|$)|(?:^|[.\-_])beta(?:[.\-_]|$)", marker))

    def _select_larp_release(self, releases, channel):
        testing = channel == "Latest Linux test (experimental)"
        matches = []
        for release in releases:
            if not isinstance(release, dict) or release.get("draft"):
                continue

            marked_test = self._release_is_linux_test(release)
            # Select the release channel from upstream's actual title/tag, not
            # GitHub's boolean `prerelease` bit alone. The latter has not been a
            # reliable discriminator for this project's unified Linux releases.
            # This also prevents a regular stable tag from disappearing simply
            # because GitHub metadata marks it unexpectedly.
            if testing and not marked_test:
                continue
            if not testing and marked_test:
                continue

            for asset in release.get("assets") or []:
                if not isinstance(asset, dict):
                    continue
                raw_name = str(asset.get("name") or "")
                tokens = re.findall(r"[a-z0-9]+", raw_name.lower())
                is_linux = "linux" in tokens or "proton" in tokens and "linux" in tokens
                is_full = "full" in tokens
                is_update = "update" in tokens
                is_zip = raw_name.lower().endswith(".zip")
                if is_linux and is_full and not is_update and is_zip and asset.get("browser_download_url"):
                    # Prefer the most explicit Linux/Proton naming if a release
                    # happens to attach multiple matching archives.
                    score = 0
                    if "linux" in tokens:
                        score += 10
                    if "proton" in tokens:
                        score += 2
                    matches.append((score, release, asset))

        matches.sort(
            key=lambda item: (item[0], str(item[1].get("published_at") or "")),
            reverse=True,
        )
        return (matches[0][1], matches[0][2]) if matches else (None, None)

    @staticmethod
    def _describe_larp_releases(releases):
        """Compact diagnostic inventory used when upstream metadata changes."""
        lines = []
        for release in releases[:12]:
            if not isinstance(release, dict):
                continue
            title = release.get("name") or release.get("tag_name") or "(untitled release)"
            flags = "pre-release" if release.get("prerelease") else "stable flag"
            linux_assets = [
                str(asset.get("name")) for asset in (release.get("assets") or [])
                if isinstance(asset, dict) and "linux" in str(asset.get("name") or "").lower()
            ]
            lines.append(f"{title} [{flags}]: {', '.join(linux_assets) if linux_assets else 'no Linux-named assets'}")
        return lines

    def _auto_setup_larp(self, token):
        channel = getattr(self, "_setup_release_channel", "Stable (recommended)")
        self.log(f"🔎 Checking official LarpCity Linux releases ({channel})...")
        releases = self._http_json(LARP_RELEASES_API)
        if not isinstance(releases, list):
            raise RuntimeError("GitHub returned an unexpected release-feed response. Check the Activity Log and try again.")
        release, asset = self._select_larp_release(releases, channel)

        # GitHub's /releases endpoint and /releases/latest can briefly disagree
        # during publishing. For Stable only, consult the canonical latest tag
        # as a second source; it still has to contain a Linux FULL ZIP asset.
        if (not release or not asset) and channel != "Latest Linux test (experimental)":
            try:
                latest = self._http_json("https://api.github.com/repos/larpcity/larp/releases/latest")
                if isinstance(latest, dict):
                    release, asset = self._select_larp_release([latest] + releases, channel)
            except Exception as fallback_error:
                self.log(f"ℹ️ GitHub latest-release fallback unavailable: {fallback_error}")

        if not release or not asset:
            self.log(f"⚠️ GitHub returned {len(releases)} release entries, but none matched the selected channel and Linux FULL ZIP rules.")
            for diagnostic in self._describe_larp_releases(releases):
                self.log(f"   • {diagnostic}")
            raise RuntimeError("No matching official Linux FULL ZIP was found. The release feed may have changed; the Activity Log now lists the Linux assets Goop could see. No files were downloaded or changed.")

        tag = release.get("tag_name") or release.get("name") or "unknown"
        asset_name = os.path.basename(asset.get("name") or "larp-linux-FULL.zip")
        safe_tag = re.sub(r"[^A-Za-z0-9._-]+", "_", tag)
        install_parent = os.path.join(PORTS_DIR, "LarpCity")
        install_dir = os.path.join(install_parent, safe_tag)
        existing_entry = self._find_larp_linux_entry(install_dir) if os.path.isdir(install_dir) else ""
        if existing_entry:
            self.log(f"✅ LarpCity {tag} is already installed; reusing it without overwriting your files.")
        else:
            os.makedirs(install_parent, exist_ok=True)
            os.makedirs(DOWNLOADS_DIR, exist_ok=True)
            archive_path = os.path.join(DOWNLOADS_DIR, asset_name)
            part_path = archive_path + ".part"
            self.log(f"⬇ Downloading official LarpCity {tag} Linux package ({asset.get('size', 0) / (1024 * 1024):.1f} MiB)...")
            request = urllib.request.Request(asset["browser_download_url"], headers={"User-Agent": f"GoopLauncher/{GOOP_VERSION}"})
            try:
                with urllib.request.urlopen(request, timeout=60) as response, open(part_path, "wb") as output:
                    total = int(response.headers.get("Content-Length") or asset.get("size") or 0)
                    downloaded = 0
                    last_report = -10
                    while True:
                        if token.get("cancel_requested"):
                            raise RuntimeError("Download cancelled.")
                        chunk = response.read(1024 * 1024)
                        if not chunk:
                            break
                        output.write(chunk)
                        downloaded += len(chunk)
                        if total:
                            percent = int(downloaded * 100 / total)
                            if percent >= last_report + 10:
                                self.log(f"⬇ LarpCity package: {percent}%")
                                last_report = percent
                expected_size = int(asset.get("size") or 0)
                if expected_size and downloaded != expected_size:
                    raise RuntimeError(f"Download size mismatch: received {downloaded} bytes, expected {expected_size} bytes.")
                os.replace(part_path, archive_path)
            except Exception:
                try:
                    if os.path.exists(part_path):
                        os.remove(part_path)
                except OSError:
                    pass
                raise
        if not existing_entry:
            expected = (asset.get("digest") or "").lower().replace("sha256:", "").strip()
            if not expected:
                body = release.get("body") or ""
                match = re.search(re.escape(asset_name) + r"[^\n]{0,120}?([a-fA-F0-9]{64})", body, re.IGNORECASE)
                if match:
                    expected = match.group(1).lower()
            if expected:
                actual = self._hash_file(archive_path)
                if actual != expected:
                    try:
                        os.remove(archive_path)  # Never leave a corrupt/tampered archive in the cache.
                    except OSError:
                        pass
                    raise RuntimeError(f"SHA-256 verification failed for {asset_name}. The download was deleted and nothing was installed.")
                self.log("🔐 SHA-256 verified against the release metadata.")
            else:
                self.log("⚠️ This GitHub asset did not expose a SHA-256 digest; continuing with safe ZIP validation.")

            staging = tempfile.mkdtemp(prefix=".install-", dir=install_parent)
            try:
                self.log("📦 Extracting the LarpCity Linux package safely...")
                self._safe_extract_zip(archive_path, staging)
                staged_entry = self._find_larp_linux_entry(staging)
                if not staged_entry:
                    raise RuntimeError("The downloaded release did not contain a recognizable Linux run.sh script. Nothing was installed.")
                if os.path.exists(install_dir):
                    raise RuntimeError(f"The install folder already exists: {install_dir}. It was not overwritten.")
                os.replace(staging, install_dir)
                staging = ""
            finally:
                if staging and os.path.isdir(staging):
                    shutil.rmtree(staging, ignore_errors=True)
            # The FULL package is large and already extracted; don't let one copy
            # per release pile up in ~/.cache.
            try:
                os.remove(archive_path)
            except OSError:
                pass

        entry = self._find_larp_linux_entry(install_dir)
        if not entry:
            raise RuntimeError("Install completed, but the Linux run.sh entry point could not be found.")
        self.log(f"✅ LarpCity {tag} is ready at {install_dir}")
        console_arg = "series-x" if getattr(self, "_setup_console", "Series X") == "Series X" else "series-s"
        # LarpCity's Linux wrapper takes the game EXE first, then `--` before
        # arguments forwarded to its Windows-side larp executable.
        launch_args = f'"{{game_exe}}" -- --console {console_arg}'
        larp_prefix = self._get_setup_prefix("LarpCity", prefer_larp_default=True)
        self._apply_port_configuration(
            install_dir, entry, launch_args,
            "Script", f"LarpCity {tag} installed and configured",
            prefix=larp_prefix,
        )
        self._auto_detect_game_exe_for_setup()

        # LarpCity documents linux/setup.sh as a one-time setup step per Proton prefix.
        # Remember successful setup per prefix so repeated Update clicks do not rerun it.
        setup_script = ""
        for current, dirs, files in os.walk(install_dir):
            if "setup.sh" in files and os.path.basename(current).lower() == "linux":
                setup_script = os.path.join(current, "setup.sh")
                break
        prefix_identity = os.path.realpath(larp_prefix) + "\0" + getattr(self, "_setup_gameid", "umu-default")
        prefix_key = hashlib.sha256(prefix_identity.encode("utf-8")).hexdigest()[:20]
        setup_state_dir = os.path.expanduser("~/.local/share/GoopLauncher/state")
        setup_marker = os.path.join(setup_state_dir, f"larpcity-linux-setup-{prefix_key}.json")
        prefix_initialized = (
            os.path.isdir(larp_prefix)
            and os.path.isfile(os.path.join(larp_prefix, "system.reg"))
        )
        if setup_script and os.path.isfile(setup_marker) and prefix_initialized:
            self.log("✅ LarpCity's Linux setup is already recorded for this prefix; skipping the one-time setup step.")
        elif setup_script and shutil.which("umu-run"):
            setup_env = os.environ.copy()
            setup_env["WINEPREFIX"] = larp_prefix
            setup_env["GAMEID"] = getattr(self, "_setup_gameid", "umu-default")
            selected_proton = getattr(self, "_setup_proton", "UMU default")
            if selected_proton and selected_proton != "UMU default":
                setup_env["PROTONPATH"] = selected_proton
            else:
                setup_env.pop("PROTONPATH", None)
            os.makedirs(os.path.dirname(larp_prefix), exist_ok=True)
            self.log("⚙️ Running LarpCity's one-time linux/setup.sh for the selected prefix...")
            code = self._run_tracked_command(token, ["bash", setup_script], cwd=os.path.dirname(setup_script), env=setup_env)
            if token.get("cancel_requested"):
                raise RuntimeError("LarpCity prefix setup was cancelled.")
            if code != 0:
                raise RuntimeError(f"LarpCity prefix setup exited with code {code}. Review the console before launching.")
            os.makedirs(setup_state_dir, exist_ok=True)
            marker_tmp = setup_marker + ".tmp"
            with open(marker_tmp, "w", encoding="utf-8") as marker_file:
                json.dump({
                    "prefix": os.path.realpath(larp_prefix),
                    "gameid": getattr(self, "_setup_gameid", "umu-default"),
                    "completed_at": time.time(),
                    "release": tag,
                }, marker_file)
                marker_file.flush()
                os.fsync(marker_file.fileno())
            try:
                os.chmod(marker_tmp, 0o600)
            except OSError:
                pass
            os.replace(marker_tmp, setup_marker)
            self.log("✅ LarpCity Proton prefix setup completed and recorded.")
        elif not setup_script:
            self.log("⚠️ This package has no linux/setup.sh. Read its README-LINUX.txt before first launch.")
        else:
            self.log("⚠️ umu-run is missing, so the Linux prefix setup was skipped. Install UMU, then click Install / Update again.")

        if not shutil.which("umu-run"):
            self.log("⚠️ umu-run was not found. LarpCity's Linux script requires UMU/Proton on PATH.")
        elif not self.detect_proton_versions():
            self.log("ℹ️ No Steam Proton folder detected. UMU may still resolve its managed Proton runtime.")
        if "experimental" in channel.lower() or bool(release.get("prerelease")):
            self.log("⚠️ This is a pre-release Linux test build; upstream labels it experimental.")
        self._ui_call(lambda: self.runner_status.configure(text=f"✅ {tag} is installed and ready. Press Play to start.", text_color=SUCCESS))
        self._ui_call(lambda: self._notify_if_away("Port installed", f"{tag} is ready. Press Play in Goop to start GTA VI."))

    def _auto_detect_game_exe_for_setup(self):
        raw_game_dir = getattr(self, "_setup_game_folder", "")
        game_dir = os.path.abspath(os.path.expanduser(raw_game_dir)) if raw_game_dir else ""
        found = self._find_gta_executable(game_dir)
        current = getattr(self, "_setup_existing_game_exe", "")
        if found:
            self._ui_call(lambda p=found: self._set_game_exe_path(p))
            self.log(f"🎯 Selected actual GTA VI executable: {found}")
        elif current and os.path.basename(current).lower() != "game_scarlett_master.exe":
            self._ui_call(self._clear_invalid_game_exe)
            self.log("⚠️ The selected EXE is not game_scarlett_master.exe. Goop cleared it; browse to the actual game executable before launching.")
        else:
            self.log("⚠️ Could not locate game_scarlett_master.exe automatically. Use Browse beside Game EXE to select it.")

    def _set_game_exe_path(self, path):
        self.game_exe_entry.delete(0, "end")
        self.game_exe_entry.insert(0, path)
        self.detected_exe = path
        self.game_status.configure(text="✅ Actual GTA VI executable found", text_color=SUCCESS)
        self.save_config()

    def _clear_invalid_game_exe(self):
        self.game_exe_entry.delete(0, "end")
        self.detected_exe = ""
        self.game_status.configure(text="⚠️ Browse for game_scarlett_master.exe", text_color=WARNING)
        self.save_config()

    def _clone_or_update_repo(self, token, repo_url, destination):
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        if os.path.isdir(os.path.join(destination, ".git")):
            command = ["git", "-C", destination, "pull", "--ff-only"]
            action = "Updating"
        elif os.path.exists(destination):
            raise RuntimeError(f"{destination} exists but is not a Git checkout; Goop will not overwrite it.")
        else:
            command = ["git", "clone", "--progress", repo_url, destination]
            action = "Cloning"
        self.log(f"{action} {repo_url}...")
        code = self._run_tracked_command(token, command, cwd=os.path.dirname(destination), env=os.environ.copy())
        if token["cancel_requested"]:
            raise RuntimeError("Setup cancelled.")
        if code != 0:
            raise RuntimeError(f"Git {action.lower()} failed with exit code {code}.")

    def _get_setup_prefix(self, port_name, prefer_larp_default=False):
        """Keep each port's Proton prefix separate unless the user chose a custom one."""
        current = os.path.abspath(os.path.expanduser(getattr(self, "_setup_wineprefix", ""))) if getattr(self, "_setup_wineprefix", "") else ""
        generic_defaults = {
            os.path.abspath(os.path.expanduser("~/.local/share/GoopLauncher/prefixes/default")),
            os.path.abspath(os.path.expanduser("~/.wine-goop")),
        }
        larp_default = os.path.abspath(os.path.expanduser("~/.local/share/larp/pfx"))
        if current and current not in generic_defaults:
            if port_name != "LarpCity" or current != larp_default:
                return current
        if prefer_larp_default:
            return larp_default
        return os.path.abspath(os.path.join(APP_ROOT, "prefixes", port_name))

    def _apply_port_configuration(self, folder, entry, arguments, launch_mode, status, prefix=None):
        def apply():
            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, folder)
            self.launch_file_entry.delete(0, "end")
            self.launch_file_entry.insert(0, entry or "")
            self.runner_args_entry.delete(0, "end")
            self.runner_args_entry.insert(0, arguments or "")
            self.launch_mode_var.set(launch_mode)
            if prefix:
                self.wineprefix_entry.delete(0, "end")
                self.wineprefix_entry.insert(0, prefix)
            self.runner_status.configure(text=f"✅ {status}", text_color=SUCCESS)
            self.save_config()
        self._ui_call(apply)

    # Fedora packages for the programs VIctory-xmem's setup.sh asks for by name.
    XMEM_FEDORA_PACKAGES = {
        "glslangValidator": "glslang", "lld-link": "lld", "ld.lld": "lld", "x86_64-w64-mingw32-g++": "mingw64-gcc-c++",
        "x86_64-w64-mingw32-gcc": "mingw64-gcc", "widl": "mingw-w64-tools", "meson": "meson", "ninja": "ninja-build",
        "glslc": "glslc", "cargo": "rust cargo", "rustup": "rustup", "clang": "clang", "pkg-config": "pkgconf-pkg-config",
        "clang-cl": "clang", "llvm-lib": "llvm", "x86_64-w64-mingw32-strip": "mingw64-binutils",
        "python3": "python3", "curl": "curl", "xz": "xz", "git": "git", "wine": "wine", "unzip": "unzip", "make": "make",
    }

    @staticmethod
    def _is_xmem_runner(runner_file):
        """VIctory-xmem's ./run.sh sits at the top of its checkout, beside setup.sh and run.conf.default."""
        folder = os.path.dirname(runner_file or "")
        return (os.path.basename(runner_file or "").lower() == "run.sh"
                and os.path.isfile(os.path.join(folder, "setup.sh"))
                and os.path.isfile(os.path.join(folder, "run.conf.default")))

    def _xmem_step(self, token, folder, command, label):
        """Run one of VIctory-xmem's scripts; True when it finished cleanly."""
        self.log(label)
        code = self._run_tracked_command(token, ["bash", *command], cwd=folder, env=os.environ.copy())
        if token["cancel_requested"]:
            raise RuntimeError("VIctory-xmem setup cancelled.")
        return code == 0

    def _auto_setup_xmem(self, token):
        if not shutil.which("git"):
            raise RuntimeError("Git is required. Install it (sudo dnf install git), then try again.")
        if not shutil.which("systemd-run"):
            raise RuntimeError("VIctory-xmem needs systemd (systemd-run) to build and run the game.")
        folder = os.path.join(PORTS_DIR, "VIctory-xmem")
        self._clone_or_update_repo(token, PRESETS["VIctory-xmem"], folder)
        entry = os.path.join(folder, "run.sh")
        if not self._is_xmem_runner(entry):
            raise RuntimeError("This VIctory-xmem download has no run.sh, setup.sh and run.conf.default. Nothing else was changed.")

        # run.conf: the game folder, then run.conf.default's settings commented out (what run.sh itself writes on
        # a first start). Goop passes its own settings after `play`, so they don't need to be in here.
        self._auto_detect_game_exe_for_setup()
        game_exe = self._find_gta_executable(os.path.abspath(os.path.expanduser(getattr(self, "_setup_game_folder", "") or ""))) \
            or getattr(self, "_setup_existing_game_exe", "")
        conf = os.path.join(folder, "run.conf")
        if game_exe and os.path.isfile(game_exe):
            game_line = f"GAME={shlex.quote(os.path.dirname(os.path.abspath(game_exe)))}"
            if os.path.isfile(conf):
                with open(conf, encoding="utf-8") as handle:
                    lines = handle.read().splitlines()
                lines = [game_line if line.startswith("GAME=") else line for line in lines]
                if game_line not in lines:
                    lines.insert(0, game_line)
            else:
                with open(os.path.join(folder, "run.conf.default"), encoding="utf-8") as handle:
                    defaults = [re.sub(r"^([A-Za-z0-9_]+=)", r"#\1", line) for line in handle.read().splitlines()]
                lines = [game_line, ""] + defaults
            with open(conf, "w", encoding="utf-8") as handle:
                handle.write("\n".join(lines) + "\n")
            self.log(f"📝 VIctory-xmem's run.conf points at your game: {os.path.dirname(game_exe)}")
        elif not os.path.isfile(conf):
            raise RuntimeError("Goop couldn't find game_scarlett_master.exe. Choose your game folder under Settings → Game, then try again.")

        saves = os.path.join(folder, "local", "data", "7952987A", "saves")
        os.makedirs(saves, exist_ok=True)
        self._apply_port_configuration(folder, entry, "play", "Script", "VIctory-xmem downloaded; building it next",
                                       prefix=os.path.join(folder, "local", "prefix"))
        self._ui_call(lambda: self._set_build_command(""))

        def set_saves():
            self.save_path_entry.delete(0, "end")
            self.save_path_entry.insert(0, saves)
            self.save_config()
            self._update_saves_link(saves)
        self._ui_call(set_saves)

        if not self._xmem_step(token, folder, ["./setup.sh"],
                               "🔨 Building VIctory-xmem: its graphics driver, Direct3D 12 layer and the game runtime. "
                               "The first build can take 30 minutes or more…"):
            tail = "\n".join(self.last_command_tail or [])
            needed = re.findall(r"install first[^:]*: (.+)", tail)
            if needed:
                self.log("📦 VIctory-xmem needs some programs installed first: " + "; ".join(needed))
                tools = [name for line in needed for name in line.split() if re.fullmatch(r"[\w.+-]+", name)]
                libraries = any(">=" in line or "xcb" in line or "wayland" in line for line in needed)
                if shutil.which("dnf"):
                    packages = sorted({self.XMEM_FEDORA_PACKAGES.get(name, name) for name in tools})
                    commands = []
                    if packages:
                        commands.append("sudo dnf install " + " ".join(packages))
                    if libraries:
                        commands.append("sudo dnf builddep mesa")
                    self.log("   Install them with: " + " && ".join(commands))
                else:
                    self.log("   Install them with your package manager (these are program names; package names may differ).")
                self.log("   Then click Install & build again. Goop picks up where it stopped.")
            self._ui_call(lambda: self.runner_status.configure(
                text="⚠️ VIctory-xmem isn't built yet. See the activity log, then click Install & build again.", text_color=WARNING))
            raise RuntimeError("VIctory-xmem's setup stopped before it finished. Its last lines in the activity log say why.")
        if not self._xmem_step(token, folder, ["./setup.sh", "fsr4"], "⬇ Adding FSR 4 upscaling (used by the FSR graphics presets)…"):
            self.log("⚠️ FSR 4 couldn't be added. Choose the Native or Port default graphics preset until it is.")
        for mode, label in (("shaders", "🧱 Translating the game's shaders (once, can take a while)…"),
                            ("warm", "🧱 Preparing graphics pipelines (once, can take a while)…")):
            if not self._xmem_step(token, folder, ["./run.sh", mode], label):
                self.log(f"⚠️ `./run.sh {mode}` didn't finish. The game prepares what's missing when you press Play, "
                         "so its first start will take longer.")
        self.log(f"✅ VIctory-xmem is built and ready at {folder}")
        self.log("ℹ️ Its saves live in VIctory-xmem/local/data inside Goop's ports folder.")
        self._ui_call(lambda: self.runner_status.configure(text="✅ VIctory-xmem is built and ready. Press Play to start.", text_color=SUCCESS))

    def _set_build_command(self, command):
        self.build_cmd_entry.delete(0, "end")
        self.build_cmd_entry.insert(0, command)

    def _auto_setup_custom(self, token):
        url = getattr(self, "_setup_custom_url", "")
        if not url or not re.match(r"^https://", url, re.IGNORECASE):
            raise RuntimeError("Enter an HTTPS Git repository URL first.")
        if not shutil.which("git"):
            raise RuntimeError("Git is required. Install it (sudo dnf install git), then try again.")
        name = url.rstrip("/").split("/")[-1].split("?")[0].removesuffix(".git")
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", name) or "CustomPort"
        folder = os.path.join(PORTS_DIR, name)
        self._clone_or_update_repo(token, url, folder)
        entry = self.find_runner_entry(folder)
        mode = "Auto"
        if entry.lower().endswith((".sh", ".bash")):
            mode = "Script"
        elif entry.lower().endswith(".ps1"):
            mode = "PowerShell"
        elif entry.lower().endswith(".exe") and shutil.which("umu-run"):
            mode = "UMU / Proton"
        self._apply_port_configuration(folder, entry, "", mode, "Custom source downloaded; review launch options")
        self._auto_detect_game_exe_for_setup()
        self.log("ℹ️ Custom source is downloaded and entry-point detection has run. Goop has not assumed its build or launch syntax.")

    def _runner_source_ready(self, folder, entry):
        self.path_entry.delete(0, "end")
        self.path_entry.insert(0, folder)
        if entry:
            self.launch_file_entry.delete(0, "end")
            self.launch_file_entry.insert(0, entry)
            self.runner_status.configure(text=f"✅ Source ready — found {os.path.basename(entry)}", text_color=SUCCESS)
        else:
            self.runner_status.configure(text="✅ Source ready — choose its launch file / build command", text_color=SUCCESS)
        self.save_config()

    def find_runner_entry(self, folder):
        candidates = [
            os.path.join(folder, "linux", "run.sh"),
            os.path.join(folder, "run.sh"),
            os.path.join(folder, "run.sh"),
            os.path.join(folder, "scripts", "play-foxhound.sh"),
            os.path.join(folder, "scripts", "play-foxhound.ps1"),
            os.path.join(folder, "bin", "larp.exe"),
            os.path.join(folder, "foxhound.exe"),
            os.path.join(folder, "Foxhound.exe"),
            os.path.join(folder, "larp.exe"),
            os.path.join(folder, "target", "x86_64-pc-windows-msvc", "release", "foxhound.exe"),
            os.path.join(folder, "target", "x86_64-pc-windows-msvc", "release", "victory.exe"),
            os.path.join(folder, "target", "release", "foxhound.exe"),
            os.path.join(folder, "target", "release", "victory"),
        ]
        return next((path for path in candidates if os.path.isfile(path)), "")

    def find_runner_binary(self, folder, preferred_name=""):
        """Find common runner build outputs."""
        names = []
        if preferred_name:
            names.append(preferred_name)
        names.extend(["foxhound.exe", "Foxhound.exe", "victory.exe", "victory", "larp.exe"])
        seen = set()
        paths = []
        for name in names:
            if name in seen:
                continue
            seen.add(name)
            paths.extend([
                os.path.join(folder, name),
                os.path.join(folder, "bin", name),
                os.path.join(folder, "target", "x86_64-pc-windows-msvc", "release", name),
                os.path.join(folder, "target", "release", name),
            ])
        return next((path for path in paths if os.path.isfile(path)), "")

    def build_runner(self):
        folder = os.path.abspath(os.path.expanduser(self.path_entry.get().strip()))
        command_text = self.build_cmd_entry.get().strip()
        if not folder or not os.path.isdir(folder):
            self.log("❌ Set the port folder in Settings → Advanced before building.")
            return
        if not command_text:
            self.log("❌ Enter a build command in Settings → Advanced first. Different GTA VI ports need their own documented build commands.")
            return
        try:
            command = shlex.split(command_text)
        except ValueError as exc:
            self.log(f"❌ Invalid build command: {exc}")
            return
        if not command:
            self.log("❌ Build command is empty.")
            return
        command[0] = os.path.expanduser(command[0])
        token = self._begin_operation("port build")
        if token is None:
            self.log("⚠️ Something else is running. Stop it before starting a build.")
            return

        self.runner_status.configure(text="🔨 Building the port…", text_color=WARNING)
        self.log(f"🔨 Building in {folder}...")

        def worker():
            try:
                code = self._run_tracked_command(token, command, cwd=folder, env=os.environ.copy())
                cancelled = token["cancel_requested"]
                if cancelled:
                    self.log("⏹ Build cancelled.")
                    self._ui_call(lambda: self.runner_status.configure(text="⏹ Build cancelled", text_color=TEXT_MUTED))
                elif code == 0:
                    entry = self.find_runner_entry(folder)
                    self._ui_call(lambda: self._build_finished(True, entry))
                    self.log("✅ Build command completed successfully.")
                    if not entry:
                        self.log("ℹ️ Goop couldn't find a launch file automatically. Choose it under Settings → Port → Advanced options.")
                else:
                    self._ui_call(lambda: self._build_finished(False, ""))
                    self.log(f"❌ Build failed with exit code {code}.")
            except Exception as exc:
                message = str(exc)
                self.log(f"❌ Build could not start: {message}")
                self._ui_call(lambda: self.runner_status.configure(text="❌ Build failed. See the activity log.", text_color=DANGER))
            finally:
                self._finish_operation(token)

        threading.Thread(target=worker, daemon=True).start()

    def _build_finished(self, success, entry):
        if success:
            if entry:
                self.launch_file_entry.delete(0, "end")
                self.launch_file_entry.insert(0, entry)
            self.runner_status.configure(text="✅ Build finished", text_color=SUCCESS)
            self.save_config()
        else:
            self.runner_status.configure(text="❌ Build failed. See the activity log.", text_color=DANGER)

    def run_runner(self):
        """Validate the GTA VI setup and start the selected port in a managed process group."""
        runner_file = os.path.expanduser(self.launch_file_entry.get().strip())
        runner_dir = os.path.abspath(os.path.expanduser(self.path_entry.get().strip())) if self.path_entry.get().strip() else ""
        game_dir = os.path.abspath(os.path.expanduser(self.game_folder_entry.get().strip())) if self.game_folder_entry.get().strip() else ""
        game_exe = os.path.abspath(os.path.expanduser(self.game_exe_entry.get().strip() or self.detected_exe)) if (self.game_exe_entry.get().strip() or self.detected_exe) else ""
        args_text = self.runner_args_entry.get().strip()
        launch_mode = self.launch_mode_var.get()
        prefix_input = self.wineprefix_entry.get().strip()
        proton = self.proton_var.get()
        gameid = self.gameid_entry.get().strip() or "umu-default"
        env_text = self.env_box.get("1.0", "end").strip()

        with self.operation_lock:
            busy = self.active_operation is not None
        if busy:
            # Checked up front so a rejected launch doesn't leave an empty MangoHud folder behind.
            self.log("⚠️ Something else is running (or the game already is). Stop it before launching again.")
            return
        if not game_dir or not os.path.isdir(game_dir):
            self.log("❌ GTA VI wasn't found. Open Settings → Game and click Find automatically.")
            return
        if not game_exe:
            self.log("❌ Choose the game executable (game_scarlett_master.exe) under Settings → Game.")
            return
        if not os.path.isfile(game_exe):
            self.log(f"❌ The selected game executable no longer exists: {game_exe}")
            return
        if os.path.basename(game_exe).lower() != "game_scarlett_master.exe":
            self.log("❌ The selected file is not game_scarlett_master.exe. Goop will not pass a launcher EXE to a GTA VI port.")
            return
        try:
            if os.path.commonpath([game_dir, game_exe]) != game_dir:
                self.log("❌ The selected game executable is outside the selected GTA VI folder. Select the correct folder or EXE.")
                return
        except ValueError:
            self.log("❌ The selected game executable does not belong to the selected GTA VI folder.")
            return
        if not runner_file and runner_dir and os.path.isdir(runner_dir):
            runner_file = self.find_runner_entry(runner_dir)
            if runner_file:
                self.launch_file_entry.delete(0, "end")
                self.launch_file_entry.insert(0, runner_file)
        if not runner_file:
            self.log("❌ The port isn't set up yet. Open Settings → Port and click its setup button.")
            return
        if not os.path.isabs(runner_file) and runner_dir:
            candidate = os.path.join(runner_dir, runner_file)
            if os.path.isfile(candidate):
                runner_file = candidate
        runner_file = os.path.abspath(os.path.expanduser(runner_file))
        if not os.path.isfile(runner_file):
            self.log(f"❌ The port's launch file is missing: {runner_file}. Run the port setup again.")
            return
        if not os.access(runner_file, os.R_OK):
            self.log(f"❌ Goop can't read the port's launch file: {runner_file}")
            return

        try:
            raw_args = shlex.split(args_text)
        except ValueError as exc:
            self.log(f"❌ Couldn't read the launch arguments: {exc}")
            return

        runner_binary = self.find_runner_binary(runner_dir) if runner_dir and os.path.isdir(runner_dir) else ""
        lower_runner = runner_file.lower()
        default_args = ""
        if lower_runner.endswith("play-foxhound.ps1") and not args_text and game_exe:
            default_args = '-Exe "{game_exe}"'
        if default_args:
            args_text = default_args
            self.runner_args_entry.delete(0, "end")
            self.runner_args_entry.insert(0, args_text)
            raw_args = shlex.split(args_text)

        # LarpCity's args are written once at setup ("--console series-x"). Keep them
        # in sync with the Console setting so changing it in Settings actually applies.
        console_arg = "series-x" if self.console_var.get() == "Series X" else "series-s"
        for index in range(len(raw_args) - 1):
            if raw_args[index] == "--console" and raw_args[index + 1] in {"series-x", "series-s"} and raw_args[index + 1] != console_arg:
                raw_args[index + 1] = console_arg
                synced = shlex.join(raw_args).replace("'{game_exe}'", '"{game_exe}"')
                self.runner_args_entry.delete(0, "end")
                self.runner_args_entry.insert(0, synced)
                self.log(f"ℹ️ Launch arguments updated to --console {console_arg} to match the Console setting.")

        substitutions = {
            "{game_exe}": game_exe,
            "{game_dir}": game_dir,
            "{runner_dir}": runner_dir or os.path.dirname(runner_file),
            "{runner_exe}": runner_file,
            "{runner_binary}": runner_binary,
        }
        args = []
        for arg in raw_args:
            for token, value in substitutions.items():
                arg = arg.replace(token, value)
            args.append(arg)
        if "{game_exe}" in args_text and not game_exe:
            self.log("❌ Your arguments use {game_exe}, but no game EXE is selected.")
            return
        if "{runner_binary}" in args_text and not runner_binary:
            self.log("❌ Your arguments use {runner_binary}, but the port hasn't been built yet.")
            return

        extension = os.path.splitext(runner_file)[1].lower()
        if launch_mode == "Auto":
            if extension in {".sh", ".bash"}:
                launch_mode = "Script"
            elif extension == ".py":
                launch_mode = "Python"
            elif extension == ".ps1":
                launch_mode = "PowerShell"
            elif extension == ".exe":
                launch_mode = "UMU / Proton" if shutil.which("umu-run") else "Wine"
            else:
                launch_mode = "Native"

        # Parse user-specified variables first. Runtime-critical UMU/Wine values below
        # intentionally take precedence so stale shell variables cannot hijack a launch.
        # KEY="value" and `export KEY=value` are accepted; surrounding quotes used to
        # be passed through literally (e.g. LARP_UPSCALER="fsr" became '"fsr"').
        env = os.environ.copy()
        user_env, env_warnings = _parse_env_text(env_text)
        for warning in env_warnings:
            self.log(f"⚠️ {warning}")
        env.update(user_env)

        runner_name = os.path.basename(runner_file).lower()
        if runner_name in {"victory.exe", "victory", "foxhound.exe", "foxhound"}:
            env["XCL_DEVICE_TYPE"] = "anaconda" if self.console_var.get() == "Series X" else "lockhart"
            env["VICTORY_RESOLUTION"] = {
                "720p": "1280x720",
                "1080p": "1920x1080",
                "1440p": "2560x1440",
                "4K": "3840x2160",
            }.get(self.res_var.get(), "2560x1440")

        prefix = os.path.abspath(os.path.expanduser(prefix_input or "~/.local/share/GoopLauncher/prefixes/default"))
        if prefix in {"/", os.path.expanduser("~")} or prefix == game_dir:
            self.log("❌ Choose a dedicated WINEPREFIX folder, not the filesystem root, home folder, or GTA VI folder.")
            return

        is_larp_linux_wrapper = os.path.basename(runner_file).lower() == "run.sh" and (
            os.path.basename(os.path.dirname(runner_file)).lower() == "linux"
            or "larpcity" in (runner_dir or "").lower()
        )
        is_xmem = self._is_xmem_runner(runner_file)
        if is_larp_linux_wrapper or runner_name in {"larp.exe", "larp"} or is_xmem:
            if is_xmem:
                graphics = self._graphics_settings_for_xmem(self.graphics_preset_var.get(), self.res_var.get(), self.console_var.get())
                if proton and proton != "UMU default" and os.path.isdir(proton):
                    graphics["PROTON"] = proton
            else:
                graphics = self._graphics_env_for_port("LARP", self.graphics_preset_var.get(), self.res_var.get())
            for key, value in graphics.items():
                if key not in user_env:
                    env[key] = value
                    if is_xmem:
                        # run.conf beats the environment; a setting after `play` beats run.conf.
                        args = [arg for arg in args if not arg.startswith(f"{key}=")] + [f"{key}={value}"]
            overridden = sorted(set(graphics) & set(user_env))
            self.log(f"🎨 Graphics: {self.graphics_preset_var.get()} preset · {self._describe_graphics_settings(env)}"
                     + (f" (your Environment variables set {', '.join(overridden)})" if overridden else ""))
        if is_larp_linux_wrapper:
            env["WINEPREFIX"] = prefix
            env["GAMEID"] = gameid
            if proton and proton != "UMU default":
                if os.path.isabs(proton) and not os.path.isdir(proton):
                    self.log(f"❌ Selected Proton folder no longer exists: {proton}")
                    return
                env["PROTONPATH"] = proton
            else:
                # LarpCity performs its own selection when PROTONPATH is absent.
                env.pop("PROTONPATH", None)

        if launch_mode == "Script":
            if not shutil.which("bash"):
                self.log("❌ bash was not found.")
                return
            command = [shutil.which("bash"), runner_file, *args]
        elif launch_mode == "PowerShell":
            powershell = shutil.which("pwsh")
            if not powershell:
                self.log("❌ PowerShell 7 (pwsh) was not found. Install it or choose another launch method.")
                return
            command = [powershell, "-NoProfile", "-File", runner_file, *args]
        elif launch_mode == "Python":
            command = [sys.executable, runner_file, *args]
        elif launch_mode == "Native":
            if extension == ".exe":
                self.log("❌ A Windows .exe can't run directly on Linux. Set Launch method to UMU / Proton or Wine (Settings → Launch).")
                return
            if not os.access(runner_file, os.X_OK):
                self.log(f"❌ {runner_file} is not executable. Try: chmod +x {shlex.quote(runner_file)}")
                return
            command = [runner_file, *args]
        elif launch_mode == "Wine":
            wine = shutil.which("wine")
            if not wine:
                self.log("❌ Wine is not installed or not on PATH.")
                return
            if extension != ".exe":
                self.log("❌ The Wine launch method needs a Windows .exe launch file.")
                return
            env["WINEPREFIX"] = prefix
            command = [wine, runner_file, *args]
        elif launch_mode == "UMU / Proton":
            umu = shutil.which("umu-run")
            if not umu:
                self.log("❌ umu-run wasn't found. Install UMU (sudo dnf install umu-launcher) or choose another launch method.")
                return
            if extension != ".exe":
                self.log("❌ The UMU / Proton launch method needs a Windows .exe launch file.")
                return
            env["WINEPREFIX"] = prefix
            env["GAMEID"] = gameid
            if proton and proton != "UMU default":
                if os.path.isabs(proton) and not os.path.isdir(proton):
                    self.log(f"❌ Selected Proton folder no longer exists: {proton}")
                    return
                env["PROTONPATH"] = proton
            else:
                env.pop("PROTONPATH", None)
            command = [umu, runner_file, *args]
        else:
            self.log(f"❌ Unsupported launch method: {launch_mode}")
            return

        gamemode_enabled = bool(self.gamemode_var.get())
        mangohud_enabled = bool(self.mangohud_var.get())
        if gamemode_enabled:
            gamemoderun = shutil.which("gamemoderun")
            if not gamemoderun:
                self.log("❌ GameMode is enabled but gamemoderun was not found. Install GameMode or turn the option off.")
                return
            command = [gamemoderun, *command]
        mangohud_csv_dir = None
        mangohud_config_path = None
        if mangohud_enabled:
            if not shutil.which("mangohud"):
                self.log("❌ MangoHud is enabled but the mangohud package was not found. Install MangoHud or turn the option off.")
                return
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "_" + uuid.uuid4().hex[:8]
            session_root = os.path.join(APP_ROOT, "performance", "mangohud", stamp)
            mangohud_csv_dir = os.path.join(session_root, "csv")
            mangohud_config_path = os.path.join(session_root, "MangoHud.conf")
            try:
                os.makedirs(mangohud_csv_dir, mode=0o700, exist_ok=False)
                os.chmod(session_root, 0o700)
                os.chmod(mangohud_csv_dir, 0o700)
                config_text = self._build_mangohud_config(mangohud_csv_dir)
                with open(mangohud_config_path, "x", encoding="utf-8") as handle:
                    handle.write(config_text)
                os.chmod(mangohud_config_path, 0o600)
            except OSError as exc:
                self.log(f"❌ Could not prepare MangoHud's private CSV capture folder: {exc}")
                return
            env["MANGOHUD"] = "1"
            env["MANGOHUD_CONFIGFILE"] = mangohud_config_path

        working_dir = runner_dir if runner_dir and os.path.isdir(runner_dir) else os.path.dirname(runner_file)
        if not os.path.isdir(working_dir):
            self.log(f"❌ The port's folder no longer exists: {working_dir}")
            return
        try:
            os.makedirs(os.path.dirname(prefix), exist_ok=True)
        except OSError as exc:
            self.log(f"❌ Could not prepare the WINEPREFIX parent folder: {exc}")
            return

        # Validate the warm-up before the launch slot is claimed.
        try:
            benchmark_warmup_seconds = int(self.benchmark_warmup_entry.get().strip() or "60")
            if benchmark_warmup_seconds < 0 or benchmark_warmup_seconds > 1800:
                raise ValueError("warm-up must be between 0 and 1800 seconds")
        except ValueError as exc:
            self.log(f"❌ Invalid benchmark warm-up: {exc}")
            if mangohud_config_path:
                shutil.rmtree(os.path.dirname(mangohud_config_path), ignore_errors=True)
            return
        self.save_config()
        token = self._begin_operation("launch")
        if token is None:
            self.log("⚠️ Something else is running (or the game already is). Stop it before launching again.")
            return
        benchmark_profile = self._describe_graphics_settings(env)
        benchmark_scenario = ""
        safe_env_names = {
            "LARP_FRAME_RATE", "LARP_UPSCALER", "LARP_UPSCALER_SCALE", "LARP_RESOLUTION", "LARP_LINUX_GPU",
            "VICTORY_FSR", "VICTORY_OUTPUT", "VICTORY_FRAME_INTERVAL_MS", "CONSOLE",
            "DXVK_ASYNC", "WINEESYNC", "WINEFSYNC", "DXVK_HUD",
        }
        # Record the resolution the port will actually use: LARP_RESOLUTION overrides
        # the Settings dropdown for LarpCity, so benchmarks must not be mislabeled.
        effective_resolution = self.res_var.get()
        larp_resolution = str(env.get("LARP_RESOLUTION") or "").strip().lower()
        uses_victory_resolution = runner_name in {"victory.exe", "victory", "foxhound.exe", "foxhound"}
        if larp_resolution and not uses_victory_resolution:
            effective_resolution = RESOLUTION_LABELS.get(larp_resolution, larp_resolution)
        launch_configuration = {
            "resolution": effective_resolution,
            "console": self.console_var.get(),
            "launch_mode": launch_mode,
            "gameid": gameid,
            "proton": os.path.basename(proton.rstrip("/")) if proton and proton != "UMU default" else proton,
            "prefix_name": os.path.basename(prefix.rstrip("/")),
            "runner_entry": os.path.basename(runner_file),
            "safe_environment": {key: env[key] for key in sorted(safe_env_names) if key in env},
            "gamemode_requested": gamemode_enabled,
            "mangohud_requested": mangohud_enabled,
            "mangohud_csv_dir": mangohud_csv_dir,
        }
        self._start_performance_session(
            runner_file, game_exe,
            benchmark_profile=benchmark_profile,
            benchmark_scenario=benchmark_scenario,
            benchmark_warmup_seconds=benchmark_warmup_seconds,
            launch_configuration=launch_configuration,
        )
        self.runner_status.configure(text="🚀 Starting GTA VI…", text_color=WARNING)
        self.log(f"🚀 Launching via {launch_mode}: {shlex.join(command)}")
        self.log(f"📁 WINEPREFIX: {prefix}")
        if launch_mode == "UMU / Proton":
            self.log(f"🧩 UMU GAMEID: {gameid} | Proton: {proton}")
        if gamemode_enabled:
            self.log("⚡ GameMode enabled for this launch.")
        if mangohud_enabled:
            self.log(f"📈 MangoHud overlay and per-frame CSV logging enabled. Session CSV folder: {mangohud_csv_dir}")

        auto_backup_folder = self._save_dir() if self.auto_backup_var.get() else None  # None if not a game folder
        shader_env = self._apply_shader_launch_env(env, user_env)
        if shader_env:
            self.log("🧱 Shader cache: " + ("dedicated GTA VI cache" if "MESA_SHADER_CACHE_DIR" in shader_env else "system default")
                     + (" · recording shaders with Fossilize" if "FOSSILIZE_DUMP_PATH" in shader_env else ""))
        precompile_files = self._pending_recordings() if (self.shader_auto_var.get() and self._find_fossilize_replay()) else []
        minimize = bool(self.minimize_var.get())

        def worker():
            try:
                if precompile_files and not token["cancel_requested"]:
                    self.log(f"🧱 Precompiling {len(precompile_files)} new shader recording(s) before GTA VI starts…")
                    compiled, failed = self._run_precompile(token, precompile_files)
                    self.log(f"🧱 Shaders ready ({compiled} compiled" + (f", {failed} failed" if failed else "") + ").")
                    with self.perf_lock:
                        # Session time starts when the game does, not when precompiling began.
                        if self.perf_session and self.perf_session.get("active"):
                            self.perf_session["started_monotonic"] = time.monotonic()
                            self.perf_session["started_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
                        self.perf_history.clear()
                    if token["cancel_requested"]:
                        raise RuntimeError("Launch cancelled while precompiling shaders.")
                if auto_backup_folder:
                    try:
                        backup = self.backup_saves("auto", auto_backup_folder)
                        if backup:
                            self.log(f"💾 Saves backed up before launch: {os.path.basename(backup)}")
                    except Exception as exc:
                        self.log(f"⚠️ Automatic save backup skipped: {exc}")
                if os.path.exists(self.NTSYNC_DEVICE):
                    probe = threading.Timer(self.NTSYNC_PROBE_SECONDS, self._record_ntsync_use, args=(token,))
                    probe.daemon = True
                    probe.start()
                if minimize:
                    # Wait a few seconds first, so a launch that fails right away stays visible.
                    self._ui_call(lambda: self.after(6000, lambda: self._minimize_for_game(token)))
                code = self._run_tracked_command(token, command, cwd=working_dir, env=env)
                if token["cancel_requested"]:
                    self.log("⏹ Launch process stopped.")
                    self._ui_call(lambda: self.runner_status.configure(text="⏹ Stopped", text_color=TEXT_MUTED))
                else:
                    self.log(("⏹ The game closed." if code == 0 else f"⏹ The game closed with exit code {code}."))
                    self._auto_find_save_folder()  # The first save may have just been created.
                    color = SUCCESS if code == 0 else DANGER
                    self._ui_call(lambda c=code, col=color: self.runner_status.configure(text=("Game closed" if c == 0 else f"Game closed with an error (code {c})"), text_color=col))
                    if code != 0:
                        self._log_auto_diagnosis(self.last_command_tail)
            except Exception as exc:
                message = str(exc)
                token["failed"] = True
                self.log(f"❌ Couldn't start the game: {message}")
                self._ui_call(lambda: self.runner_status.configure(text="❌ Couldn't start the game. See the activity log.", text_color=DANGER))
            finally:
                self._finish_operation(token)
                self._ui_call(lambda: self._restore_after_game(token))

        threading.Thread(target=worker, daemon=True).start()

    def _record_ntsync_use(self, token):
        """Runs in a timer thread a little after the game starts."""
        with self.operation_lock:
            if self.active_operation is not token or token.get("cancel_requested"):
                return
        used = self._ntsync_in_use()
        with self.perf_lock:
            if self.perf_session and self.perf_session.get("active"):
                self.perf_session["ntsync_active"] = used
        self.log("⚡ NTSYNC is on: Windows thread syncing runs in the kernel, which helps CPU-heavy scenes."
                 if used else "ℹ️ The game isn't using NTSYNC. Settings → Troubleshoot explains how to turn it on.")

    def _minimize_for_game(self, token):
        with self.operation_lock:
            still_playing = self.active_operation is token and not token.get("cancel_requested")
        if still_playing and not self.closing:
            self._minimized_for_game = True
            self.iconify()

    def _restore_after_game(self, token=None):
        console = getattr(self, "_cli_saved_console", None)
        if console is not None:  # --console only applies to that one start
            self._cli_saved_console = None
            self.console_var.set(console)
        if (token is not None and getattr(self, "_cli_launch", False) and LAUNCH_OPTIONS["exit_on_close"]
                and not token.get("failed") and not token.get("cancel_requested") and not self.closing):
            self.on_closing()  # started from Steam or a shortcut: close so Steam sees the game end
            return
        if getattr(self, "_minimized_for_game", False) and not self.closing:
            self._minimized_for_game = False
            self.deiconify()
            self.lift()

    # ---------- Starting from Steam or a shortcut (--play) ----------
    def _cli_play(self):
        """GoopLauncher.py --play: press Play right away, like a Steam or desktop shortcut expects."""
        if not self.setup_complete:
            self.log("⚠️ Goop was started with --play, but setup isn't finished yet. Finish it here first.")
            return
        console = LAUNCH_OPTIONS["console"]
        if console:
            self._cli_saved_console = self.console_var.get()
            self.console_var.set(console)
        self.log("▶ Started with --play: launching the game.")
        self._cli_launch = True
        self.switch_view("🏠 Dashboard")
        self._hero_primary_action()
        with self.operation_lock:
            started = self.active_operation is not None
        if not started:  # the launch was refused
            self.log("⚠️ The game couldn't start from --play. Check the messages above, or Setup for anything missing.")
            self._cli_launch = False
            self._restore_after_game()

    STEAM_LAUNCH_OPTIONS = "--play --exit-on-close"

    def build_steam_card(self, view, row):
        card = self.create_card(view, "Play from Steam", row,
                                "Add Goop to Steam to use the Steam overlay, controller settings and Remote Play.")
        card.grid_columnconfigure(0, weight=1)
        steps = ("1. Add Goop to your app menu (above).\n"
                 "2. In Steam: Games → Add a Non-Steam Game to My Library, tick Goop Launcher.\n"
                 "3. Right-click it in Steam → Properties, and paste this into Launch Options:")
        ctk.CTkLabel(card, text=steps, font=(UI_FONT, 12), text_color=TEXT_MUTED, anchor="w",
                     justify="left").grid(row=2, column=0, columnspan=2, padx=15, pady=(4, 6), sticky="w")
        ctk.CTkLabel(card, text=self.STEAM_LAUNCH_OPTIONS, font=(MONO_FONT, 13), text_color=TEXT,
                     anchor="w").grid(row=3, column=0, padx=15, pady=(0, 14), sticky="w")
        ctk.CTkButton(card, text="Copy", width=110, height=34, fg_color=SURFACE_2, text_color=TEXT,
                      hover_color=HOVER_BG, command=self._copy_steam_options).grid(row=3, column=1, padx=15, pady=(0, 14))

    def _copy_steam_options(self):
        self.clipboard_clear()
        self.clipboard_append(self.STEAM_LAUNCH_OPTIONS)
        self.log("📋 Copied the Steam launch options. Steam starts the game right away and Goop closes with it. "
                 "Add --console s or --console x to pick the console for that start.")

    # ---------- Controller ----------
    # A gamepad can drive all of Goop from the couch (see "Controller: a highlight" below).
    # It reads Linux's joystick devices (/dev/input/js*) and only listens while Goop is the
    # window in front, so the game never shares the pad with it.
    GAMEPAD_PAGES = ("🏠 Dashboard", "📊 Performance", "🧩 Mods", "🌐 Port Status", "🧰 Setup")
    # Linux key codes of gamepad buttons (input-event-codes.h).
    PAD_A, PAD_B, PAD_LB, PAD_RB, PAD_BACK, PAD_START = 0x130, 0x131, 0x136, 0x137, 0x13A, 0x13B
    JSIOCGAXMAP, JSIOCGBTNMAP = 0x80406A32, 0x84006A34

    def _start_gamepad_watch(self):
        if not sys.platform.startswith("linux") or getattr(self, "_gamepads", None) is not None:
            return
        self._gamepads = {}  # device path -> name, while it is open
        threading.Thread(target=self._gamepad_scan_loop, daemon=True).start()

    def _gamepad_scan_loop(self):
        """Look for newly plugged-in controllers every few seconds. Worker thread."""
        while not self.closing:
            for path in [p for p, name in list(self._gamepads.items()) if name is None and not os.path.exists(p)]:
                self._gamepads.pop(path, None)  # skipped device unplugged: its number may come back as a pad
            for path in sorted(glob.glob("/dev/input/js*")):
                if path not in self._gamepads:
                    self._open_gamepad(path)
            time.sleep(3)

    def _open_gamepad(self, path):
        import fcntl
        import struct
        try:
            handle = open(path, "rb", buffering=0)
        except OSError:
            self._gamepads[path] = None  # no permission: don't retry every scan
            return
        try:
            axes = bytearray(64)
            fcntl.ioctl(handle, self.JSIOCGAXMAP, axes)
            buttons = bytearray(1024)
            fcntl.ioctl(handle, self.JSIOCGBTNMAP, buttons)
            button_codes = struct.unpack("512H", bytes(buttons))
        except OSError:
            handle.close()
            self._gamepads[path] = None
            return
        if self.PAD_A not in button_codes:
            # Not a gamepad (a drawing tablet's buttons, a wheel, a joystick): leave it alone.
            handle.close()
            self._gamepads[path] = None
            return
        try:
            with open(f"/sys/class/input/{os.path.basename(path)}/device/name", encoding="utf-8") as name_file:
                name = name_file.read().strip()
        except OSError:
            name = "Controller"
        self._gamepads[path] = name
        self._ui_call(lambda: self._gamepad_connected(name))
        threading.Thread(target=self._gamepad_read_loop, args=(path, handle, bytes(axes), button_codes), daemon=True).start()

    def _gamepad_connected(self, name):
        if not getattr(self, "_gamepad_hint_shown", False):
            self._gamepad_hint_shown = True
            self.log(f"🎮 {name} connected. Move with the D-pad or stick, A selects, B goes back, LB/RB switch pages.")
        else:
            self.log(f"🎮 {name} connected.")

    def _gamepad_read_loop(self, path, handle, axis_codes, button_codes):
        import struct
        held = {}  # axis code -> -1, 0 or 1, so a held direction counts once
        try:
            while not self.closing:
                data = handle.read(8)
                if not data or len(data) < 8:
                    break
                _time, value, kind, number = struct.unpack("IhBB", data)
                if kind & 0x80:
                    continue  # the starting state the driver sends on open, not a press
                if kind == 0x01 and value == 1 and number < len(button_codes):
                    code = button_codes[number]
                    self._ui_call(lambda c=code: self._gamepad_button(c))
                elif kind == 0x02 and number < len(axis_codes):
                    code = axis_codes[number]
                    direction = -1 if value < -20000 else (1 if value > 20000 else 0)
                    if direction != held.get(code, 0):
                        held[code] = direction  # releases (0) are sent too, to stop the hold-repeat
                        self._ui_call(lambda c=code, d=direction: self._gamepad_axis(c, d))
        except OSError:
            pass  # unplugged
        finally:
            handle.close()
            name = self._gamepads.pop(path, None)
            if name and not self.closing:
                self._ui_call(lambda: self.log(f"🎮 {name} disconnected."))

    def _gamepad_active(self, key):
        """Only when Goop is the window in front (not while you play). Steam can show one pad
        twice (the real one and its Steam Input copy), so a repeat within 0.12 s is dropped."""
        now, last = time.monotonic(), getattr(self, "_gamepad_last", {})
        self._gamepad_last = last
        if now - last.get(key, -1.0) < 0.12:
            return False
        last[key] = now
        try:
            return self.focus_displayof() is not None and self.state() != "iconic"
        except (tkinter.TclError, KeyError):
            return False

    # ----- Controller: a highlight you move with the D-pad, like on a console -----
    # D-pad / left stick move the highlight, A selects, B goes back, LB/RB switch pages,
    # the right stick scrolls. Everything else is reached with the highlight. Text boxes open an
    # on-screen keyboard, menus open a list, and Browse opens a folder browser. Moving the
    # mouse hides the highlight again.
    PAD_X, PAD_Y = 0x133, 0x134  # Xbox layout (Steam's virtual pad too); PlayStation swaps square and triangle
    PAD_HINTS = {
        "main": "A  Select     B  Back     LB / RB  Pages",
        "list": "A  Choose     B  Cancel",
        "keys": "A  Type     X  Delete     Y  Space     LB  Shift     Start  Done     B  Cancel",
        "browse": "A  Open     B  Cancel",
    }

    def _pad_state(self):
        if not hasattr(self, "_pad_overlays"):
            self._pad_overlays = []    # open controller popups, topmost last
            self._pad_mode = False     # True while the highlight is showing
            self._pad_focused = None
            self._pad_point = None     # where the highlight was, to find the nearest control after a redraw
            self._pad_by_view = {}
            self._pad_held = {}
            self._pad_rings = {}
            self._pad_mouse = None
            self.bind_all("<Motion>", self._pad_mouse_moved, add="+")
            self.bind_all("<Escape>", lambda _e: self._pad_overlay() is not None and self._pad_overlay().pad_cancel(), add="+")
            self.bind_all("<Return>", lambda _e: getattr(self._pad_overlay(), "pad_return", None) and self._pad_overlay().pad_return(), add="+")

    def _pad_overlay(self):
        overlays = getattr(self, "_pad_overlays", [])
        while overlays and not overlays[-1].winfo_exists():
            overlays.pop()
        return overlays[-1] if overlays else None

    def _pad_set_mode(self, on):
        self._pad_state()
        if on == self._pad_mode:
            return
        self._pad_mode, self._pad_mouse = on, None
        if on:
            self._pad_tick()
        self._pad_refresh_ring()

    def _pad_mouse_moved(self, event):
        if not getattr(self, "_pad_mode", False):
            return
        if self._pad_mouse is None:
            self._pad_mouse = (event.x_root, event.y_root)
        elif abs(event.x_root - self._pad_mouse[0]) + abs(event.y_root - self._pad_mouse[1]) > 12:
            self._pad_set_mode(False)  # the mouse is back: hide the highlight

    def _pad_tick(self):
        """Keep the highlight on its control while pages scroll, resize or redraw."""
        if not self._pad_mode or self.closing:
            return
        try:
            away = self.focus_displayof() is None or self.state() == "iconic"
        except (tkinter.TclError, KeyError):
            away = True
        if away and self._pad_overlay() is None:
            return self._pad_set_mode(False)  # you went to play: stop, so Goop uses no CPU meanwhile
        self._pad_refresh_ring()
        self.after(150, self._pad_tick)

    # --- which controls can be highlighted ---
    @staticmethod
    def _pad_click_part(widget):
        """The part of a custom clickable widget (a session card, a Setup section) that takes clicks."""
        for part in (widget, getattr(widget, "_canvas", None), getattr(widget, "_label", None)):
            if isinstance(part, tkinter.Misc):
                try:
                    if part.tk.call("bind", part._w, "<Button-1>"):
                        return part
                except tkinter.TclError:
                    pass
        return None

    def _pad_kind(self, widget):
        if getattr(widget, "_pad_skip", False):
            return "skip"
        kinds = ((ctk.CTkButton, "button"), (ctk.CTkSwitch, "toggle"), (ctk.CTkCheckBox, "toggle"),
                 (ctk.CTkRadioButton, "radio"), (ctk.CTkOptionMenu, "choice"), (ctk.CTkComboBox, "choice"),
                 (ctk.CTkSlider, "slider"), (ctk.CTkEntry, "entry"), (ctk.CTkTextbox, "text"),
                 (ctk.CTkScrollbar, "skip"), (ctk.CTkProgressBar, "skip"))
        for cls, kind in kinds:
            if isinstance(widget, cls):
                return kind
        if isinstance(widget, ctk.CTkSegmentedButton):
            return None  # look inside: each of its buttons is a CTkButton
        if self._pad_click_part(widget) is not None:
            return "click"
        return "skip" if isinstance(widget, ctk.CTkLabel) else None

    @staticmethod
    def _pad_enabled(widget, kind):
        try:
            state = widget.cget("state")
        except (ValueError, tkinter.TclError, AttributeError):
            return True
        return state not in ("disabled", "readonly") or kind == "click"

    def _pad_targets(self):
        scope = self._pad_overlay() or self
        found = []

        def walk(widget):
            for child in widget.winfo_children():
                try:
                    if not child.winfo_ismapped():
                        continue
                except tkinter.TclError:
                    continue
                kind = self._pad_kind(child)
                if kind:
                    if kind != "skip" and child.winfo_width() > 4 and child.winfo_height() > 4 and self._pad_enabled(child, kind):
                        found.append(child)
                    continue
                walk(child)
        walk(scope)
        return found

    @staticmethod
    def _pad_rect(widget):
        x, y = widget.winfo_rootx(), widget.winfo_rooty()
        return x, y, x + widget.winfo_width(), y + widget.winfo_height()

    def _pad_current(self):
        widget = self._pad_focused
        try:
            if widget is not None and widget.winfo_exists() and widget.winfo_ismapped():
                scope = self._pad_overlay()
                if scope is None or str(widget).startswith(str(scope) + "."):
                    return widget
        except tkinter.TclError:
            pass
        return None

    def _pad_default(self, targets=None):
        targets = self._pad_targets() if targets is None else targets
        if not targets:
            return None
        overlay = self._pad_overlay()
        if overlay is not None:
            wanted = getattr(overlay, "pad_default", None)
            if wanted is not None and wanted in targets:
                return wanted
        elif self._pad_point is not None:
            # The highlighted control was redrawn (a list refreshed): take the closest one.
            px, py = self._pad_point
            return min(targets, key=lambda t: abs((t.winfo_rootx() + t.winfo_width() / 2) - px)
                       + abs((t.winfo_rooty() + t.winfo_height() / 2) - py))
        else:
            remembered = self._pad_by_view.get(self._current_view)
            if remembered in targets:
                return remembered
            if self._current_view == "🏠 Dashboard" and getattr(self, "hero_play_btn", None) in targets:
                return self.hero_play_btn
            cards = [entry[0] for entry in getattr(self, "_perf_cards", {}).values()]
            if self._current_view == "📊 Performance" and cards and cards[0] in targets:
                return cards[0]  # the newest session
            view = self.views.get(self._current_view)
            inside = [t for t in targets if view is not None and str(t).startswith(str(view) + ".")]
            targets = inside or targets
        return min(targets, key=lambda t: (t.winfo_rooty() // 20, t.winfo_rootx()))

    def _pad_focus(self, widget):
        self._pad_focused = widget
        if widget is None:
            return self._pad_refresh_ring()
        if self._pad_overlay() is None:
            self._pad_by_view[self._current_view] = widget
        self._pad_scroll_into_view(widget)
        x0, y0, x1, y1 = self._pad_rect(widget)
        self._pad_point = ((x0 + x1) / 2, (y0 + y1) / 2)
        self._pad_refresh_ring()

    @staticmethod
    def _pad_scrollable(widget):
        """The scrolling page or list a control sits in, if any."""
        parent = widget.master
        while parent is not None:
            if hasattr(parent, "_parent_canvas"):
                return parent
            parent = parent.master
        return None

    def _pad_scroll_into_view(self, widget):
        frame = self._pad_scrollable(widget)
        if frame is None:
            return
        canvas = frame._parent_canvas
        total, view_h = max(1, frame.winfo_height()), canvas.winfo_height()
        if total <= view_h:
            return
        y = widget.winfo_rooty() - frame.winfo_rooty()
        h, top, margin = widget.winfo_height(), canvas.yview()[0] * total, 24
        if y < top + margin:
            canvas.yview_moveto(max(0.0, (y - margin) / total))
        elif y + h > top + view_h - margin:
            canvas.yview_moveto(min(1.0, (y + h + margin - view_h) / total))
        else:
            return
        canvas.update_idletasks()

    def _pad_refresh_ring(self):
        widget = self._pad_current() if getattr(self, "_pad_mode", False) else None
        if getattr(self, "_pad_mode", False) and widget is None:
            widget = self._pad_default()  # just switched on, or it was redrawn: move to the nearest control
            if widget is not None:
                self._pad_focused = widget
        top = widget.winfo_toplevel() if widget is not None else None
        for owner, parts in list(self._pad_rings.items()):
            if owner is not top:
                for part in parts:
                    part.place_forget()
        self._pad_show_hints(widget is not None or self._pad_mode)
        if widget is None:
            return
        parts = self._pad_rings.get(top)
        if not parts or not parts[0].winfo_exists():
            parts = [tkinter.Frame(top, bg=ACCENT, borderwidth=0, highlightthickness=0) for _ in range(4)]
            for part in parts:
                part._pad_skip = True
            self._pad_rings[top] = parts
        x0, y0, x1, y1 = self._pad_rect(widget)
        # Keep it inside the visible part of a scrolling page.
        frame = self._pad_scrollable(widget)
        if frame is not None:
            canvas = frame._parent_canvas
            cy0, cy1 = canvas.winfo_rooty(), canvas.winfo_rooty() + canvas.winfo_height()
            y0, y1 = max(y0, cy0 - 3), min(y1, cy1 + 3)
            if y1 - y0 < 6:
                for part in parts:
                    part.place_forget()
                return
        ox, oy = top.winfo_rootx(), top.winfo_rooty()
        gap, t = 4, 3
        x0, y0, x1, y1 = x0 - ox - gap, y0 - oy - gap, x1 - ox + gap, y1 - oy + gap
        for part, (x, y, w, h) in zip(parts, ((x0, y0, x1 - x0, t), (x0, y1 - t, x1 - x0, t),
                                               (x0, y0, t, y1 - y0), (x1 - t, y0, t, y1 - y0))):
            part.configure(bg=ACCENT)
            part.place(x=x, y=y, width=max(1, w), height=max(1, h))
            part.lift()

    def _pad_show_hints(self, show):
        bar = getattr(self, "_pad_hint_bar", None)
        if bar is None or not bar.winfo_exists():
            if not show:
                return
            bar = self._pad_hint_bar = ctk.CTkLabel(self, text="", fg_color=INPUT_BG, corner_radius=10, height=36,
                                                     text_color=TEXT_MUTED, font=(UI_FONT, 13))
            bar._pad_skip = True
        if not show:
            bar.place_forget()
            return
        overlay = self._pad_overlay()
        bar.configure(text="   " + self.PAD_HINTS[getattr(overlay, "pad_hints", "main") if overlay is not None else "main"] + "   ")
        settings = self.nav_buttons.get("🧰 Setup")
        if settings is not None and settings.winfo_ismapped():
            bar.place(in_=settings, relx=0.0, rely=0.5, x=-8, anchor="e")  # just left of Settings
        else:
            bar.place(in_=self.topbar, relx=1.0, rely=0.5, x=-120, anchor="e")
        bar.lift()

    # --- moving and pressing ---
    def _pad_move(self, dx, dy):
        current = self._pad_current()
        if current is None:
            return self._pad_focus(self._pad_default())
        if dx and self._pad_kind(current) == "slider":
            return self._pad_nudge_slider(current, dx)
        x0, y0, x1, y1 = self._pad_rect(current)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        best, best_score = None, None
        for target in self._pad_targets():
            if target is current:
                continue
            a0, b0, a1, b1 = self._pad_rect(target)
            tx, ty = (a0 + a1) / 2, (b0 + b1) / 2
            if dy:
                if (ty - cy) * dy <= 4:
                    continue
                along = max(0, (b0 - y1) if dy > 0 else (y0 - b1))
                across = max(0, a0 - x1, x0 - a1)  # 0 when they overlap side by side
                score = along + 3 * across + 0.05 * abs(tx - cx)
            else:
                if (tx - cx) * dx <= 4:
                    continue
                along = max(0, (a0 - x1) if dx > 0 else (x0 - a1))
                across = max(0, b0 - y1, y0 - b1)
                score = along + 4 * across + 0.05 * abs(ty - cy)
            if best_score is None or score < best_score:
                best, best_score = target, score
        if best is not None:
            self._pad_focus(best)
        elif dy:
            self._pad_scroll(dy)  # nothing further that way: show the rest of the page

    def _pad_scroll(self, direction):
        current = self._pad_current()
        frame = self._pad_scrollable(current) if current is not None else None
        if frame is None and self._pad_overlay() is None:
            frame = self.views.get(self._current_view)
        canvas = getattr(frame, "_parent_canvas", None)
        if canvas is not None:
            canvas.yview_scroll(direction * 3, "units")
            self._pad_refresh_ring()

    def _pad_nudge_slider(self, slider, direction):
        try:
            low, high = float(slider.cget("from_")), float(slider.cget("to"))
            steps = slider.cget("number_of_steps") or 20
        except (ValueError, tkinter.TclError):
            return
        value = min(max(low, high), max(min(low, high), slider.get() + direction * (high - low) / steps))
        slider.set(value)
        if getattr(slider, "_command", None):
            slider._command(slider.get())

    def _pad_activate(self):
        widget = self._pad_current()
        if widget is None:
            return self._pad_focus(self._pad_default())
        kind = self._pad_kind(widget)
        if kind == "button":
            widget.invoke()
        elif kind == "toggle":
            widget.toggle()
        elif kind == "radio":
            widget.invoke()
        elif kind == "choice":
            self._pad_pick_value(widget)
        elif kind == "entry":
            self._pad_edit_entry(widget)
        elif kind == "text":
            self._pad_edit_textbox(widget)
        elif kind == "click":
            part = self._pad_click_part(widget)
            if part is not None:
                x, y = part.winfo_width() // 2, part.winfo_height() // 2
                part.event_generate("<Button-1>", x=x, y=y)
                part.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.after(60, self._pad_refresh_ring)

    def _gamepad_button(self, code):
        if not self._gamepad_active(code):
            return
        self._pad_state()
        if not self._pad_mode and code == self.PAD_A:
            return self._pad_set_mode(True)  # the first press only shows where you are
        self._pad_set_mode(True)
        overlay = self._pad_overlay()
        if overlay is not None:
            action = overlay.pad_keys.get(code)
            if action is not None:
                action()
            elif code == self.PAD_A:
                self._pad_activate()
            elif code == self.PAD_B:
                overlay.pad_cancel()
            return
        if code == self.PAD_A:
            self._pad_activate()
        elif code == self.PAD_B:
            if self._current_view != "🏠 Dashboard":
                self._pad_switch("🏠 Dashboard")
        elif code in (self.PAD_LB, self.PAD_RB):
            self._gamepad_page(-1 if code == self.PAD_LB else 1)

    def _gamepad_axis(self, code, direction):
        """Called on every change of a stick or D-pad direction, release (0) included."""
        self._pad_state()
        if not direction:
            self._pad_held.pop(code, None)
            return
        if not self._gamepad_active((code, direction)):
            return
        token = object()
        self._pad_held[code] = (direction, token)
        self._pad_axis_step(code, direction, token, first=True)

    def _pad_axis_step(self, code, direction, token, first=False):
        """One step, then repeat while the direction is held (like holding an arrow key)."""
        if self._pad_held.get(code, (None, None))[1] is not token or self.closing:
            return
        if code in (0x03, 0x04):  # right stick: scroll
            if code == 0x04:
                self._pad_set_mode(True)
                self._pad_scroll(direction)
        elif not self._pad_mode:
            return self._pad_set_mode(True)  # the first press only shows where you are
        elif code in (0x00, 0x10):
            self._pad_move(direction, 0)
        elif code in (0x01, 0x11):
            self._pad_move(0, direction)
        self.after(380 if first else 110, self._pad_axis_step, code, direction, token)

    def _pad_switch(self, name):
        self.switch_view(name)
        self._pad_point = None
        self.after(80, lambda: self._pad_focus(self._pad_default()))

    def _gamepad_page(self, step):
        pages = self.GAMEPAD_PAGES
        current = pages.index(self._current_view) if self._current_view in pages else 0
        self._pad_switch(pages[(current + step) % len(pages)])

    # ----- popups that work with a controller, a mouse and a keyboard -----
    def _pad_open_overlay(self, title, hints="list"):
        self._pad_state()
        frame = ctk.CTkFrame(self, fg_color=CARD_BG, corner_radius=16, border_width=2, border_color=ACCENT)
        frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(frame, text=title, text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=18, weight="bold")).grid(row=0, column=0, sticky="ew", padx=22, pady=(18, 6))
        frame.pad_keys, frame.pad_hints, frame.pad_default, frame.pad_return = {}, hints, None, None
        frame.pad_cancel = lambda: None
        frame._pad_prev = (self._pad_focused, self._pad_point)
        frame.place(relx=0.5, rely=0.5, anchor="center")
        frame.lift()
        self._pad_overlays.append(frame)
        return frame

    def _pad_close_overlay(self, frame):
        if frame in self._pad_overlays:
            self._pad_overlays.remove(frame)
        self._pad_focused, self._pad_point = getattr(frame, "_pad_prev", (None, None))
        try:
            frame.grab_release()
            frame.destroy()
        except tkinter.TclError:
            pass
        below = self._pad_overlay()
        if below is not None:
            try:
                below.grab_set()
            except tkinter.TclError:
                pass
        self._pad_refresh_ring()

    def _pad_start_overlay(self, frame):
        """Show it and put the highlight on its default control."""
        frame.update_idletasks()
        try:
            frame.grab_set()  # the page behind can't be clicked while it's open
        except tkinter.TclError:
            pass
        if getattr(self, "_pad_mode", False):
            self._pad_focused = None
            self._pad_focus(self._pad_default())
        else:
            self._pad_refresh_ring()

    def _goop_dialog(self, title, message, buttons, default=0, cancel=None):
        """A Goop-styled message box. Returns the index of the button pressed."""
        frame = self._pad_open_overlay(title)
        ctk.CTkLabel(frame, text=message, text_color=TEXT_MUTED, anchor="w", justify="left", wraplength=480,
                     font=(UI_FONT, 14)).grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 16))
        row = ctk.CTkFrame(frame, fg_color="transparent")
        row.grid(row=2, column=0, sticky="e", padx=18, pady=(0, 18))
        answer = tkinter.StringVar(value="")
        made = []
        for index, label in enumerate(buttons):
            primary = index == default
            button = ctk.CTkButton(row, text=label, width=96, height=36, corner_radius=10,
                                   fg_color=ACCENT if primary else "transparent", hover_color=ACCENT_HOVER if primary else HOVER_BG,
                                   text_color=BLACK if primary else TEXT, border_width=0 if primary else 1, border_color=CARD_BORDER,
                                   command=lambda i=index: answer.set(str(i)))
            button.pack(side="left", padx=4)
            made.append(button)
        frame.pad_default = made[default]
        frame.pad_cancel = lambda: answer.set(str(default if cancel is None else cancel))
        frame.pad_return = lambda: answer.set(str(default))
        self._pad_start_overlay(frame)
        if not getattr(self, "_pad_mode", False):
            made[default].focus_set()
        self.wait_variable(answer)
        self._pad_close_overlay(frame)
        return int(answer.get())

    def _install_goop_dialogs(self):
        """Message boxes and Browse windows that a controller can use too."""
        if getattr(self, "_goop_dialogs_installed", False):
            return
        self._goop_dialogs_installed = True
        native = {name: getattr(messagebox, name) for name in
                  ("askyesno", "askyesnocancel", "askokcancel", "showinfo", "showwarning", "showerror")}
        app = self

        def ready():
            try:
                return not app.closing and app.winfo_viewable()
            except tkinter.TclError:
                return False

        def make(name, buttons, convert, cancel=None):
            def ask(title=None, message=None, **options):
                if not ready():
                    return native[name](title, message, **options)
                return convert(app._goop_dialog(title or "Goop", message or "", buttons, cancel=cancel))
            return ask
        messagebox.askyesno = make("askyesno", ("Yes", "No"), lambda i: i == 0, cancel=1)
        messagebox.askokcancel = make("askokcancel", ("OK", "Cancel"), lambda i: i == 0, cancel=1)
        messagebox.askyesnocancel = make("askyesnocancel", ("Yes", "No", "Cancel"), lambda i: (True, False, None)[i], cancel=2)
        for name in ("showinfo", "showwarning", "showerror"):
            setattr(messagebox, name, make(name, ("OK",), lambda _i: "ok"))

        files = {name: getattr(filedialog, name) for name in
                 ("askdirectory", "askopenfilename", "askopenfilenames", "asksaveasfilename")}

        def browse(name, mode):
            def ask(**options):
                if not getattr(app, "_pad_mode", False) or not ready():
                    return files[name](**options)  # mouse and keyboard: the usual file window
                return app._pad_browse(mode, **options)
            return ask
        filedialog.askdirectory = browse("askdirectory", "dir")
        filedialog.askopenfilename = browse("askopenfilename", "file")
        filedialog.askopenfilenames = browse("askopenfilenames", "files")
        filedialog.asksaveasfilename = browse("asksaveasfilename", "save")

    PAD_KEY_ROWS = ("1234567890", "qwertyuiop", "asdfghjkl'", "zxcvbnm,.-", "/_:=~+@()\"")

    def _ask_text(self, title, prompt="", initial="", multiline=False):
        """Ask for text. With a controller it shows an on-screen keyboard. Returns None if cancelled."""
        self._pad_state()
        frame = self._pad_open_overlay(title, hints="keys")
        if prompt:
            ctk.CTkLabel(frame, text=prompt, text_color=TEXT_MUTED, anchor="w", justify="left", wraplength=560,
                         font=(UI_FONT, 13)).grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 8))
        if multiline:
            box = ctk.CTkTextbox(frame, width=600, height=130, fg_color=INPUT_BG, border_width=1, border_color=BORDER_COLOR,
                                 font=(MONO_FONT, 13))
            box.insert("1.0", initial)
            text_of = lambda: box.get("1.0", "end-1c")
            insert = lambda s: box.insert("insert", s)
            backspace = lambda: box.delete("insert-1c")
        else:
            box = ctk.CTkEntry(frame, width=600, height=38, fg_color=INPUT_BG, border_color=BORDER_COLOR, font=(MONO_FONT, 14))
            box.insert(0, initial)
            text_of = box.get
            insert = lambda s: box.insert("insert", s)
            backspace = lambda: box.index("insert") and box.delete(box.index("insert") - 1)
        box._pad_skip = True  # typed into with the keys below, not highlighted itself
        box.grid(row=2, column=0, sticky="ew", padx=22, pady=(0, 10))
        answer = tkinter.StringVar(value="")
        done = lambda: answer.set("done")
        frame.pad_cancel = lambda: answer.set("cancel")
        letters = []
        shift = [False]

        def flip_shift():
            shift[0] = not shift[0]
            for button, char in letters:
                button.configure(text=char.upper() if shift[0] else char)
        if getattr(self, "_pad_mode", False):
            keys = ctk.CTkFrame(frame, fg_color="transparent")
            keys.grid(row=3, column=0, padx=22, pady=(0, 8))
            first = None
            for r, row_keys in enumerate(self.PAD_KEY_ROWS):
                for c, char in enumerate(row_keys):
                    button = ctk.CTkButton(keys, text=char, width=50, height=38, corner_radius=8, fg_color=INPUT_BG,
                                           hover_color=HOVER_BG, text_color=TEXT, font=(MONO_FONT, 15),
                                           command=lambda ch=char: insert(ch.upper() if shift[0] else ch))
                    button.grid(row=r, column=c, padx=2, pady=2)
                    if char.isalpha():
                        letters.append((button, char))
                    if char == "q":
                        first = button
            frame.pad_default = first
        controls = ctk.CTkFrame(frame, fg_color="transparent")
        controls.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 18))
        actions = [("Shift", flip_shift), ("Space", lambda: insert(" ")), ("Delete", backspace)]
        if multiline:
            actions.append(("New line", lambda: insert("\n")))
        actions += [("Clear", lambda: box.delete("1.0", "end") if multiline else box.delete(0, "end")),
                    ("Cancel", frame.pad_cancel), ("Done", done)]
        for label, command in actions:
            primary = label == "Done"
            ctk.CTkButton(controls, text=label, width=74, height=36, corner_radius=10,
                          fg_color=ACCENT if primary else "transparent", hover_color=ACCENT_HOVER if primary else HOVER_BG,
                          text_color=BLACK if primary else TEXT, border_width=0 if primary else 1, border_color=CARD_BORDER,
                          command=command).pack(side="left", padx=3)
        frame.pad_keys = {self.PAD_X: backspace, self.PAD_Y: lambda: insert(" "),
                          self.PAD_START: done, self.PAD_LB: flip_shift}
        if not multiline:
            frame.pad_return = done
        self._pad_start_overlay(frame)
        if not getattr(self, "_pad_mode", False):
            box.focus_set()
        self.wait_variable(answer)
        text = text_of()
        self._pad_close_overlay(frame)
        return text if answer.get() == "done" else None

    def _pad_edit_entry(self, entry):
        hint = ""
        try:
            hint = entry.cget("placeholder_text") or ""
        except (ValueError, tkinter.TclError):
            pass
        text = self._ask_text("Type", hint, entry.get())
        if text is None:
            return
        entry.delete(0, "end")
        entry.insert(0, text)
        for event in ("<KeyRelease>", "<FocusOut>"):
            entry._entry.event_generate(event)  # what typing would have set off (search, saving)

    def _pad_edit_textbox(self, box):
        text = self._ask_text("Type", "", box.get("1.0", "end-1c"), multiline=True)
        if text is None:
            return
        box.delete("1.0", "end")
        box.insert("1.0", text)
        for event in ("<KeyRelease>", "<FocusOut>"):
            box._textbox.event_generate(event)

    def _pad_pick_value(self, widget):
        values = [str(v) for v in (widget.cget("values") or [])]
        current = widget.get()
        frame = self._pad_open_overlay("Choose")
        answer = tkinter.StringVar(value="")
        holder = ctk.CTkScrollableFrame(frame, width=420, height=min(360, 44 * max(1, len(values)) + 8), fg_color="transparent")
        holder.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 8))
        for value in values:
            chosen = value == current
            button = ctk.CTkButton(holder, text=("✓  " if chosen else "     ") + value, anchor="w", height=38, corner_radius=8,
                                   fg_color=ACCENT_SOFT if chosen else "transparent", hover_color=HOVER_BG, text_color=TEXT,
                                   command=lambda v=value: answer.set("=" + v))
            button.pack(fill="x", pady=2)
            if chosen:
                frame.pad_default = button
        if isinstance(widget, ctk.CTkComboBox):
            ctk.CTkButton(holder, text="     Type your own…", anchor="w", height=38, corner_radius=8, fg_color="transparent",
                          hover_color=HOVER_BG, text_color=TEXT_MUTED, command=lambda: answer.set("type")).pack(fill="x", pady=2)
        frame.pad_cancel = lambda: answer.set("cancel")
        ctk.CTkButton(frame, text="Cancel", width=96, height=34, fg_color="transparent", border_width=1, border_color=CARD_BORDER,
                      hover_color=HOVER_BG, text_color=TEXT, command=frame.pad_cancel).grid(row=2, column=0, sticky="e", padx=20, pady=(0, 16))
        self._pad_start_overlay(frame)
        self.wait_variable(answer)
        self._pad_close_overlay(frame)
        result = answer.get()
        if result == "type":
            typed = self._ask_text("Type", "", current)
            result = "=" + typed if typed is not None else "cancel"
        if result.startswith("="):
            widget.set(result[1:])
            if getattr(widget, "_command", None):
                widget._command(result[1:])

    def _pad_browse(self, mode, title=None, initialdir=None, filetypes=None, initialfile=None, defaultextension="", **_options):
        """A folder browser for the controller. mode: dir, file, files or save."""
        home = os.path.expanduser("~")
        folder = initialdir if initialdir and os.path.isdir(initialdir) else home
        patterns = []
        for _label, spec in (filetypes or [])[:1]:
            patterns = [p for p in str(spec).split() if p not in ("*", "*.*")]
        name = [initialfile or ""]
        show_hidden = [False]
        frame = self._pad_open_overlay(title or "Choose a folder", hints="browse")
        where = ctk.CTkLabel(frame, text="", text_color=TEXT_MUTED, anchor="w", font=(MONO_FONT, 12))
        where.grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 6))
        places = ctk.CTkFrame(frame, fg_color="transparent")
        places.grid(row=2, column=0, sticky="w", padx=18, pady=(0, 6))
        holder = ctk.CTkScrollableFrame(frame, width=600, height=330, fg_color=INPUT_BG)
        holder.grid(row=3, column=0, sticky="nsew", padx=18, pady=(0, 8))
        bottom = ctk.CTkFrame(frame, fg_color="transparent")
        bottom.grid(row=4, column=0, sticky="ew", padx=18, pady=(0, 16))
        answer = tkinter.StringVar(value="")
        frame.pad_cancel = lambda: answer.set("cancel")

        def small(parent, text, command, primary=False):
            return ctk.CTkButton(parent, text=text, height=34, width=10, corner_radius=10,
                                 fg_color=ACCENT if primary else "transparent", hover_color=ACCENT_HOVER if primary else HOVER_BG,
                                 text_color=BLACK if primary else TEXT, border_width=0 if primary else 1, border_color=CARD_BORDER,
                                 command=command)

        def show(path):
            nonlocal folder
            folder = path
            where.configure(text=path)
            for child in holder.winfo_children():
                child.destroy()
            try:
                names = sorted(os.listdir(path), key=str.lower)
            except OSError as exc:
                names = []
                ctk.CTkLabel(holder, text=f"Can't open this folder: {exc.strerror}", text_color=WARNING).pack(anchor="w", pady=6)
            rows = []
            if os.path.dirname(path) != path:
                rows.append(("⬆   Up one folder", lambda: show(os.path.dirname(path)), TEXT_MUTED))
            for entry in names:
                if entry.startswith(".") and not show_hidden[0]:
                    continue
                full = os.path.join(path, entry)
                if os.path.isdir(full):
                    rows.append(("▸   " + entry, lambda f=full: show(f), TEXT))
                elif mode in ("file", "files") and (not patterns or any(fnmatch.fnmatch(entry.lower(), p.lower()) for p in patterns)):
                    rows.append(("     " + entry, lambda f=full: answer.set("=" + f), ACCENT))
            frame.pad_default = None
            for text, command, color in rows[:400]:
                button = ctk.CTkButton(holder, text=text, anchor="w", height=34, corner_radius=8, fg_color="transparent",
                                       hover_color=HOVER_BG, text_color=color, font=(UI_FONT, 13), command=command)
                button.pack(fill="x", pady=1)
                frame.pad_default = frame.pad_default or button
            holder._parent_canvas.yview_moveto(0)
            self._pad_focused = None
            self.after(40, lambda: getattr(self, "_pad_mode", False) and self._pad_focus(self._pad_default()))

        def toggle_hidden():
            show_hidden[0] = not show_hidden[0]
            show(folder)

        def rename():
            typed = self._ask_text("File name", "", name[0])
            if typed:
                name[0] = typed
                save_button.configure(text=f"Save as {typed}")
        spots = [("Home", home), ("Steam games", os.path.join(home, ".local", "share", "Steam", "steamapps", "common")),
                 ("Drives", f"/run/media/{os.environ.get('USER', '')}"), ("Computer", "/")]
        for label, path in spots:
            if os.path.isdir(path):
                small(places, label, lambda p=path: show(p)).pack(side="left", padx=3)
        small(places, "Hidden folders", toggle_hidden).pack(side="left", padx=3)
        small(bottom, "Cancel", frame.pad_cancel).pack(side="right", padx=3)
        save_button = None
        if mode == "dir":
            small(bottom, "Choose this folder", lambda: answer.set("=" + folder), primary=True).pack(side="right", padx=3)
        elif mode == "save":
            save_button = small(bottom, f"Save as {name[0]}", lambda: answer.set("=" + os.path.join(folder, name[0])), primary=True)
            save_button.pack(side="right", padx=3)
            small(bottom, "Rename", rename).pack(side="right", padx=3)
        show(folder)
        self._pad_start_overlay(frame)
        self.wait_variable(answer)
        self._pad_close_overlay(frame)
        result = answer.get()
        path = result[1:] if result.startswith("=") else ""
        if path and mode == "save" and defaultextension and not os.path.splitext(path)[1]:
            path += defaultextension
        return (path,) if mode == "files" and path else (() if mode == "files" else path)

    # ---------- Port update notice ----------
    def _start_port_update_check(self):
        """Look for a newer version of the installed port, once per start (on the UI thread)."""
        choice = self.preset_var.get()
        port_path = self.path_entry.get().strip()
        channel = self.release_channel_var.get()
        if choice == "LarpCity (Linux)":
            parent = os.path.join(PORTS_DIR, "LarpCity")
            relative = os.path.relpath(port_path, parent) if port_path else ".."
            if relative.startswith(".."):
                return  # not a Goop-installed LarpCity release
            installed = relative.split(os.sep)[0]
            threading.Thread(target=self._check_larp_update, args=(installed, channel), daemon=True).start()
        elif choice in PRESETS and choice != "Custom URL" and os.path.isdir(os.path.join(port_path, ".git")) and shutil.which("git"):
            threading.Thread(target=self._check_git_port_update, args=(choice, port_path), daemon=True).start()

    def _check_larp_update(self, installed, channel):
        try:
            releases = self._http_json(LARP_RELEASES_API)
            release, asset = self._select_larp_release(releases if isinstance(releases, list) else [], channel)
        except Exception:
            return  # offline or GitHub busy: try again next start
        if not release or not asset:
            return
        tag = release.get("tag_name") or release.get("name") or ""
        number = lambda text: tuple(int(part) for part in re.findall(r"\d+", text))
        if tag and number(tag) and number(installed) and number(tag) > number(installed):  # never offer an older one
            self._port_update = {"port": "LarpCity", "version": tag, "kind": "release"}
            self.log(f"⬆️ LarpCity {tag} is out (you have {installed}). Update it from Next up on the Play page.")

    def _check_git_port_update(self, choice, folder):
        try:
            local = subprocess.run(["git", "-C", folder, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
            remote = subprocess.run(["git", "-C", folder, "ls-remote", "origin", "HEAD"], capture_output=True, text=True, timeout=20,
                                    env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
        except (OSError, subprocess.SubprocessError):
            return
        newest = remote.stdout.split()[0] if remote.returncode == 0 and remote.stdout.split() else ""
        if local.returncode == 0 and newest and newest != local.stdout.strip():
            self._port_update = {"port": choice, "version": "A new version", "kind": "git"}
            self.log(f"⬆️ {choice} has new changes. Update it from Next up on the Play page.")

    def _play_port_update(self):
        update = getattr(self, "_port_update", None)
        if not update:
            return self.switch_view("🧰 Setup", section="port")
        with self.operation_lock:
            if self.active_operation is not None:
                return self.log("⚠️ Something else is running. Try the port update when it's done.")
        self.switch_view("🧰 Setup", section="port")
        self._port_update = None  # the install below shows its own progress and result
        if update["kind"] == "release":
            self.auto_setup_selected_port()  # installs the newest release next to the old one
        else:
            self.install_runner()  # git pull

    # ---------- Goop update notice ----------
    def _start_update_check(self):
        if os.path.isdir(os.path.join(APP_ROOT, ".git")) and shutil.which("git"):
            threading.Thread(target=self._check_for_goop_update, daemon=True).start()

    @staticmethod
    def _git(*args, timeout=30):
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="", SSH_ASKPASS="",
                   GIT_SSH_COMMAND="ssh -o BatchMode=yes")
        return subprocess.run(["git", "-C", APP_ROOT, *args], capture_output=True, text=True,
                              timeout=timeout, env=env, stdin=subprocess.DEVNULL)

    def _check_for_goop_update(self):
        """Runs in a thread at startup: fetch quietly and count commits Goop doesn't have yet."""
        try:
            if self._git("fetch", "--quiet").returncode != 0:
                return  # offline or no access: stay quiet
            result = self._git("rev-list", "--count", "HEAD..@{u}")
            count = int(result.stdout.strip() or 0) if result.returncode == 0 else 0
        except (OSError, ValueError, subprocess.SubprocessError):
            return
        if count:
            self._goop_update_count = count
            self.log(f"⬆️ A Goop update is available ({count} new change{'s' if count != 1 else ''}). "
                     "Click Update Goop on the Play page.")
            self._ui_call(lambda: self.status_version_label.configure(
                text=f"Goop {GOOP_VERSION}  ·  update available"))

    def update_goop(self):
        with self.operation_lock:
            busy = self.active_operation is not None
        if busy:
            self.log("⚠️ Wait until the game or task is finished, then update Goop.")
            return
        if getattr(self, "_goop_updating", False):
            return
        self._goop_updating = True
        self.log("⬆️ Updating Goop…")

        def worker():
            try:
                result = self._git("pull", "--ff-only", "--quiet", timeout=120)
            except (OSError, subprocess.SubprocessError) as exc:
                result, error = None, str(exc)
            self._goop_updating = False
            if result is not None and result.returncode == 0:
                self.log("✅ Goop is up to date. Restarting…")
                self._goop_update_count = 0

                def restart():
                    self._restart_after_exit = True
                    self.on_closing()
                self._ui_call(lambda: self.after(1200, restart))
            else:
                detail = (result.stderr.strip().splitlines() or [""])[-1] if result is not None else error
                self.log(f"❌ Couldn't update Goop automatically: {detail}\n"
                         f"   Run this in a terminal instead: cd {shlex.quote(APP_ROOT)} && git pull")

        threading.Thread(target=worker, daemon=True).start()

    def stop_runner(self):
        with self.operation_lock:
            token = self.active_operation
        if token is None:
            self.log("ℹ️ Nothing is running right now.")
            return
        self._request_operation_stop(token, announce=True)
        kind = token.get("kind", "operation")
        self.runner_status.configure(text=f"⏹ Stopping {kind}...", text_color=WARNING)

    def init_wineprefix(self):
        prefix = os.path.abspath(os.path.expanduser(self.wineprefix_entry.get().strip()))
        if not self.wineprefix_entry.get().strip():
            self.log("❌ Enter a WINEPREFIX path first.")
            return
        if prefix in {"/", os.path.expanduser("~")}:
            self.log("❌ Use a dedicated prefix folder, not / or your home folder.")
            return
        env = os.environ.copy()
        env["WINEPREFIX"] = prefix
        gameid = self.gameid_entry.get().strip() or "umu-default"
        selected_mode = self.launch_mode_var.get()
        use_umu = selected_mode == "UMU / Proton" or (selected_mode == "Auto" and shutil.which("umu-run") is not None)

        try:
            os.makedirs(os.path.dirname(prefix), exist_ok=True)
        except OSError as exc:
            self.log(f"❌ Could not create the prefix parent folder: {exc}")
            return

        if use_umu:
            umu = shutil.which("umu-run")
            if not umu:
                self.log("❌ umu-run wasn't found. Install UMU first (sudo dnf install umu-launcher).")
                return
            env["GAMEID"] = gameid
            proton = self.proton_var.get()
            if proton and proton != "UMU default":
                if os.path.isabs(proton) and not os.path.isdir(proton):
                    self.log(f"❌ Selected Proton folder no longer exists: {proton}")
                    return
                env["PROTONPATH"] = proton
            else:
                env.pop("PROTONPATH", None)
            # UMU documents `umu-run ""` as the command to create a prefix.
            command = [umu, ""]
            operation_name = "UMU prefix initialization"
        else:
            wineboot = shutil.which("wineboot")
            if not wineboot:
                self.log("❌ wineboot was not found. Install Wine or select UMU / Proton.")
                return
            command = [wineboot, "--init"]
            operation_name = "Wine prefix initialization"

        token = self._begin_operation("prefix initialization")
        if token is None:
            self.log("⚠️ Something else is running. Stop it before creating a prefix.")
            return
        self.log(f"⚙️ Initializing prefix with {operation_name}: {prefix}")

        def worker():
            try:
                code = self._run_tracked_command(token, command, cwd=os.path.dirname(prefix), env=env)
                if token["cancel_requested"]:
                    self.log("⏹ Prefix initialization cancelled.")
                elif code == 0:
                    self.log("✅ Prefix initialization completed.")
                else:
                    self.log(f"❌ Prefix initialization failed with exit code {code}.")
            except Exception as exc:
                self.log(f"❌ Prefix initialization could not start: {exc}")
            finally:
                self._finish_operation(token)

        threading.Thread(target=worker, daemon=True).start()

    def check_deps(self):
        self.log("🔍 Checking GTA VI port dependencies on this Linux system...")
        checks = [
            ("git", "Downloading and updating ports"),
            ("cargo", "Building Rust-based ports"),
            ("rustup", "Rust toolchain management"),
            ("wine", "Direct Wine launch backend"),
            ("wineboot", "Wine prefix initialization"),
            ("umu-run", "Recommended Proton launch backend"),
            ("pwsh", "PowerShell-based port wrappers"),
            ("vulkaninfo", "Vulkan diagnostics"),
            ("gamemoderun", "Optional GameMode integration"),
            ("mangohud", "Optional performance overlay"),
        ]
        for command, purpose in checks:
            location = shutil.which(command)
            if location:
                self.log(f"✅ {command}: {location} — {purpose}")
            else:
                optional = command in {"gamemoderun", "mangohud", "pwsh", "vulkaninfo"}
                marker = "ℹ️ Optional" if optional else "❌ Missing"
                self.log(f"{marker} {command} — {purpose}")
        dxc = os.environ.get("DXC") or shutil.which("dxc")
        self.log(f"{'✅' if dxc else 'ℹ️ Optional'} DXC: {dxc or 'not found'}")
        self.log("ℹ️ Missing tools are reported only; Goop will not install packages or change drivers automatically.")

    def install_deps(self):
        dnf = shutil.which("dnf")
        if not dnf:
            self.log("❌ dnf was not found. This package helper is intended for Fedora Linux.")
            return
        pkexec = shutil.which("pkexec")
        if pkexec:
            command = [pkexec, dnf, "install", "-y", "git", "cargo", "wine"]
        else:
            # sudo needs a terminal for its password prompt. Launch a real terminal
            # instead of silently starting a detached process with no usable TTY.
            terminal = shutil.which("konsole") or shutil.which("gnome-terminal") or shutil.which("xterm")
            if not terminal:
                self.log("❌ Neither pkexec nor a supported terminal was found. Run manually: sudo dnf install -y git cargo wine")
                return
            shell_command = "sudo dnf install -y git cargo wine; echo; read -r -p 'Press Enter to close this window...'"
            if os.path.basename(terminal) == "gnome-terminal":
                command = [terminal, "--", "bash", "-lc", shell_command]
            else:
                command = [terminal, "-e", "bash", "-lc", shell_command]
        try:
            subprocess.Popen(command, start_new_session=True)
            self.log("📦 Started Fedora package installation for Git, Cargo and Wine. UMU/Proton and GPU drivers are not changed by this action.")
        except OSError as exc:
            self.log(f"❌ Could not start dependency installer: {exc}")

LAUNCH_OPTIONS = {"play": False, "console": None, "exit_on_close": False}


def _parse_launch_options(argv):
    """Options for starting from Steam or a shortcut. Unknown ones are ignored."""
    import argparse
    parser = argparse.ArgumentParser(prog="GoopLauncher.py", description="Goop Launcher")
    parser.add_argument("--play", action="store_true", help="press Play as soon as Goop opens")
    parser.add_argument("--console", choices=("s", "x"), help="Series S or X for this start only")
    parser.add_argument("--exit-on-close", action="store_true", help="close Goop when the game closes")
    args, _unknown = parser.parse_known_args(argv)
    return {"play": args.play, "console": {"s": "Series S", "x": "Series X"}.get(args.console),
            "exit_on_close": args.exit_on_close}


def _claim_single_instance():
    """Allow one Goop at a time: two would fight over settings and could both start
    the game. A theme restart briefly overlaps the old copy, so wait a few seconds."""
    import fcntl
    handle = open(os.path.join(APP_ROOT, ".goop.lock"), "w")
    for _attempt in range(25):
        try:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            return handle  # keep it open for as long as Goop runs
        except OSError:
            time.sleep(0.2)
    root = tkinter.Tk()
    root.withdraw()
    messagebox.showinfo("Goop is already open", "Goop is already running. Look for its window in your taskbar.")
    root.destroy()
    return None


if __name__ == "__main__":
    LAUNCH_OPTIONS.update(_parse_launch_options(sys.argv[1:]))
    _instance_lock = _claim_single_instance()
    if _instance_lock is not None:
        app = GoopLauncher()
        app.mainloop()
