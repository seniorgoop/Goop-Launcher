"""Shared setup: imports, paths, themes, fonts and small helpers used everywhere."""
import customtkinter as ctk
import os
import json
import shutil
import sys
import time
from goop_app.system import IS_LINUX, IS_WINDOWS, cache_dir, load_private_fonts
import re
try:
    from PIL import Image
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


def _open_dropdown_over_button(self):
    """Open a drop-down list right under the button, as wide as it and with the same rounded look,
    listing every choice but the one already picked. A second click on the button closes it."""
    # If the panel is already open, close it and toggle off
    if getattr(self, "_goop_drop", None) and self._goop_drop.winfo_exists():
        self._goop_drop_close()
        return

    # Determine values to show
    values = [v for v in self._values if v != self._current_value]
    if not values:
        return

    # Create the dropdown Toplevel
    top = ctk.CTkToplevel(self)
    top.withdraw()
    top.overrideredirect(True)
    # The window's own corners show behind the rounded frame: give them the page's color.
    top.configure(fg_color=self._apply_appearance_mode(self._bg_color))
    root = self.winfo_toplevel()
    binds = []
    self._goop_drop = top

    # Frame inside the Toplevel
    frame = ctk.CTkFrame(
        top,
        fg_color=CARD_BG,
        border_width=1,
        border_color=BORDER_COLOR,
        corner_radius=8,
    )
    frame.pack(fill="both", expand=True)

    # Helper to close the dropdown safely
    def close():
        nonlocal top
        if top and top.winfo_exists():
            top.destroy()
            self._goop_drop = None
            # Unbind root handlers
            for seq, funcid in binds:
                try:
                    root.unbind(seq, funcid)
                except Exception:
                    pass
            binds.clear()
            top = None
        self._goop_drop = None

    self._goop_drop_close = close

    # Create buttons for each value
    for i, v in enumerate(values):
        first = i == 0
        last = i == len(values) - 1
        btn = ctk.CTkButton(
            frame,
            text=v,
            anchor="w",
            height=30,
            corner_radius=6,
            fg_color="transparent",
            hover_color=HOVER_BG,
            text_color=TEXT,
            font=self._font,
            command=lambda val=v: (close(), self._dropdown_callback(val)),
        )
        btn.pack(fill="x", padx=4, pady=(4 if first else 0, 4 if last else 0))

    # Bind root events to close when the main window moves or is clicked
    def focus_left():
        try:
            if root.focus_get() is None:  # Goop is no longer the active window
                close()
        except Exception:  # focus_get fails on some popup widgets
            pass

    def bind_root():
        # After the click that opened the list, or that same click would close it again.
        # The list never takes the focus itself (the window manager hands it straight back
        # to Goop's window), so everything that closes it is watched on Goop's window.
        if top is None:
            return
        for seq, handler in (
            ("<Configure>", lambda e: close() if e.widget is root else None),  # window moved or resized
            ("<Button-1>", lambda e: close()),
            ("<Escape>", lambda e: close()),
            ("<MouseWheel>", lambda e: close()),  # the page scrolls away under the list
            ("<Button-4>", lambda e: close()),
            ("<Button-5>", lambda e: close()),
            ("<FocusOut>", lambda e: root.after(100, focus_left) if e.widget is root else None),
        ):
            binds.append((seq, root.bind(seq, handler, add="+")))

    self.after_idle(bind_root)
    # Goop scrolls the page wherever the wheel turns, so a scroll over the list closes it too.
    for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
        top.bind(seq, lambda e: close(), add="+")

    # Position the dropdown
    w = self.winfo_width()
    top.update_idletasks()
    h = top.winfo_reqheight()
    x = self.winfo_rootx()
    y = self.winfo_rooty() + self.winfo_height() + 2
    if y + h > top.winfo_screenheight():
        y = self.winfo_rooty() - h - 2

    import tkinter as tk
    tk.Wm.wm_geometry(top, f"{w}x{h}+{x}+{y}")

    # Show the dropdown
    top.deiconify()
    top.lift()

    # Reset click flag
    self._close_on_next_click = False


ctk.CTkOptionMenu._open_dropdown_menu = _open_dropdown_over_button


def _resolve_fonts(root):
    """Pick the first installed UI and monospace fonts (Tk silently falls back to
    an old-looking default when a family such as "Inter" is missing)."""
    global UI_FONT, MONO_FONT
    try:
        from tkinter import font as tkfont
        installed = {name.casefold(): name for name in tkfont.families(root)}
    except Exception:
        _note_error()
        return
    UI_FONT = next((installed[c.casefold()] for c in UI_FONT_CANDIDATES if c.casefold() in installed), UI_FONT)
    MONO_FONT = next((installed[c.casefold()] for c in MONO_FONT_CANDIDATES if c.casefold() in installed), MONO_FONT)
    # Widgets created without a font (entries, dropdowns) use the theme's default family.
    if isinstance(ctk.ThemeManager.theme.get("CTkFont"), dict):
        ctk.ThemeManager.theme["CTkFont"]["family"] = UI_FONT
    global PIXEL_FONTS
    PIXEL_FONTS = PIXEL_FONTS and all(f.casefold() in installed for f in ("Pixelify Sans", "Jersey 10", "VT323"))
    # Every Goop module imported these names, so hand them the picked values too.
    for module in list(sys.modules.values()):
        if os.path.abspath(getattr(module, "__file__", "") or "").startswith(APP_ROOT + os.sep):
            for name in ("UI_FONT", "MONO_FONT", "PIXEL_FONTS"):
                if hasattr(module, name):
                    setattr(module, name, globals()[name])


# --- 8-bit text ---
# Goop ships three open-source pixel fonts in assets/fonts (SIL OFL, see OFL.txt).
# They are loaded for this process only (nothing is installed), and every font
# request for UI_FONT / MONO_FONT is swapped for a pixel one in _pixel_font:
# big text gets chunky Pixelify Sans, small text the compact and very legible
# Jersey 10, logs VT323. Settings > Appearance can switch back to plain text.
PIXEL_FONTS = False


def _load_pixel_fonts(enabled):
    """Load the bundled fonts for this process (fontconfig on Linux, GDI on Windows). Must run
    before the first window is created."""
    global PIXEL_FONTS
    if not enabled:
        return
    folder = os.path.join(APP_ROOT, "assets", "fonts")
    PIXEL_FONTS = load_private_fonts([os.path.join(folder, name) for name in
                                      ("PixelifySans.ttf", "Jersey10-Regular.ttf", "VT323-Regular.ttf")])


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


FREE_SPACE_MARGIN = 200 * 1024 * 1024  # room left over for the system and logs


def _size_text(size):
    """'1.4 GB' or '230 MB'."""
    return f"{size / 1024 ** 3:.1f} GB" if size >= 1024 ** 3 else f"{max(1, round(size / 1024 ** 2))} MB"


def require_free_space(folder, needed, what):
    """Raise a plain-language RuntimeError when the drive holding folder can't fit needed bytes.
    Goes up to the nearest folder that exists; does nothing if the drive can't be read."""
    path = os.path.abspath(folder)
    while not os.path.isdir(path) and os.path.dirname(path) != path:
        path = os.path.dirname(path)
    try:
        free = shutil.disk_usage(path).free
    except OSError:
        return
    if needed and free < needed + FREE_SPACE_MARGIN:
        raise RuntimeError(f"Not enough free space for {what}: it needs about {_size_text(needed + FREE_SPACE_MARGIN)}, "
                           f"but the drive with {path} has only {_size_text(free)} free. Free up some space, then try again.")


def _blend(color_a, color_b, amount):
    """Mix two #rrggbb colors; amount 0 gives color_a, 1 gives color_b."""
    a = [int(color_a[i:i + 2], 16) for i in (1, 3, 5)]
    b = [int(color_b[i:i + 2], 16) for i in (1, 3, 5)]
    return "#" + "".join(f"{round(x + (y - x) * amount):02x}" for x, y in zip(a, b))


# --- Small Pillow helpers (Pillow's ImageTk isn't available here) ---
def _rgb(hex_color, alpha=255):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5)) + (alpha,)


# Goop keeps everything next to this file, so it runs from wherever it was downloaded.
APP_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
# Personal data (settings, library, saves, downloads) lives in DATA_ROOT: Goop's own folder, except in
# the AppImage, whose folder is read-only, where it is ~/.local/share/goop. GOOP_DATA_DIR overrides both.
IS_APPIMAGE = bool(os.environ.get("APPDIR")) and APP_ROOT.startswith(os.environ["APPDIR"].rstrip("/") + "/")
DATA_ROOT = os.environ.get("GOOP_DATA_DIR") or (
    os.path.join(os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share"), "goop")
    if IS_APPIMAGE else APP_ROOT)
GOOP_SCRIPT = os.path.join(APP_ROOT, "GoopLauncher.py")


def goop_command():
    """[program, script] that starts Goop again (restarts, menu entries, link handlers). In the
    AppImage that's the .AppImage file alone: its mount path changes every run."""
    if IS_APPIMAGE and os.environ.get("APPIMAGE"):
        return [os.environ["APPIMAGE"], ""]
    return [sys.executable, GOOP_SCRIPT]


def goop_icon():
    """Goop's 256 px logo at a path that stays put (the AppImage's own copy goes away when it closes)."""
    icon = os.path.join(APP_ROOT, "assets", "goop_logo_256.png")
    if not IS_APPIMAGE:
        return icon
    kept = os.path.join(DATA_ROOT, "assets", "goop_logo_256.png")
    try:
        os.makedirs(os.path.dirname(kept), exist_ok=True)
        shutil.copy2(icon, kept)
    except OSError:
        return icon
    return kept
LOG_DIR = os.path.join(DATA_ROOT, "logs")
LOG_FILE = os.path.join(LOG_DIR, "goop.log")
# Errors Goop catches and carries on from are noted here, once per spot per run.
_NOTED_ERRORS = set()
HIDDEN_ERRORS_FILE = os.path.join(LOG_DIR, 'hidden-errors.log')

class GitHubUnreachable(ConnectionError):
    """GitHub couldn't be reached (offline, DNS, timeout). An OSError, so quiet retries catch it."""


class GitHubHTTPError(RuntimeError):
    """GitHub answered with an HTTP error; .code holds the status (404, 403, ...)."""

    def __init__(self, message, code):
        super().__init__(message)
        self.code = code


def _note_error():
    """Note the error being handled in logs/hidden-errors.log, so problems Goop carries on from still leave a trace."""
    exc_type, exc_value, tb = sys.exc_info()
    if exc_type is None or tb is None:
        return
    import traceback
    frames = traceback.extract_tb(tb)
    if not frames:
        return
    filename, lineno = frames[0].filename, frames[0].lineno  # the line in Goop that caught it
    file_rel = os.path.relpath(filename, APP_ROOT)
    key = (file_rel, lineno, exc_type.__name__)
    if len(_NOTED_ERRORS) >= 500:
        return
    if key in _NOTED_ERRORS:
        return
    _NOTED_ERRORS.add(key)
    try:
        os.makedirs(LOG_DIR, mode=0o700, exist_ok=True)
        if os.path.exists(HIDDEN_ERRORS_FILE) and os.path.getsize(HIDDEN_ERRORS_FILE) > 256 * 1024:
            mode = 'w'
        else:
            mode = 'a'
        with open(HIDDEN_ERRORS_FILE, mode, encoding='utf-8') as f:
            timestamp = time.strftime('%Y-%m-%d %H:%M:%S')
            from goop_app import vault
            exc_str = vault.redact(str(exc_value))[:300]
            line = f"{timestamp} | {file_rel}:{lineno} | {exc_type.__name__} | {exc_str}\n"
            f.write(line)
    except OSError:
        pass


CONFIG_FILE = os.path.join(DATA_ROOT, "config.json")
RUNNERS_DIR = os.path.join(DATA_ROOT, "runners")
PORTS_DIR = os.path.join(DATA_ROOT, "ports")
SESSIONS_DIR = os.path.join(DATA_ROOT, "performance", "sessions")
DOWNLOADS_DIR = os.path.join(cache_dir(), "downloads")

# Require at least 3,000 post-warm-up frame times (roughly 50 seconds at 60 FPS)
# before using MangoHud results for public submissions or automatic winners.
MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS = 3000
LARP_RELEASES_API = "https://api.github.com/repos/larpcity/larp/releases?per_page=100"

PRESETS = {
    "LarpCity (Linux)": "https://github.com/larpcity/larp.git",
    "VIctory-xmem": "https://github.com/lobomfz/VIctory-xmem.git",
    "Custom URL": "CUSTOM"
}
# The ports Goop offers depend on the system: VIctory-xmem is Linux-only, and Vodka and
# FoxHound are Windows-only (Vodka crashed under Proton on Linux, FoxHound is untested there).
LARP_PRESET = "LarpCity (Windows)" if IS_WINDOWS else "LarpCity (Linux)"
TEST_CHANNEL = "Latest test (experimental)" if IS_WINDOWS else "Latest Linux test (experimental)"
FRAME_RECORDER = "PresentMon" if IS_WINDOWS else "MangoHud"  # records every frame, for 1% lows and stutter
GAME_BOOST = "High priority" if IS_WINDOWS else "GameMode"  # lets the system put the game first
if IS_WINDOWS:
    PRESETS = {
        LARP_PRESET: "https://github.com/larpcity/larp.git",
        "Vodka": "https://github.com/skuza-oss/vodka.git",
        "FoxHound": "https://github.com/readmet3xt-lab/foxhound.git",
        "Custom URL": "CUSTOM",
    }

# --- GLOBAL ENVIRONMENT SETUP ---
local_bin = os.path.expanduser("~/.local/bin")
cargo_bin = os.path.expanduser("~/.cargo/bin")

# Build PATH from non-empty entries only (an empty entry means "current directory"),
# and compare whole entries rather than substrings. Linux only: Windows uses its own PATH as is.
if IS_LINUX:
    _path_parts = [part for part in os.environ.get("PATH", "").split(":") if part]
    for _extra in (local_bin, cargo_bin):
        if _extra not in _path_parts:
            _path_parts.insert(0, _extra)
    os.environ["PATH"] = ":".join(_path_parts)

dxc_root = os.path.expanduser("~/.local/share/dxc")
if IS_LINUX and os.path.exists(os.path.join(dxc_root, "bin/dxc")):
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
    return name if isinstance(name, str) and name in THEMES else DEFAULT_THEME


ACTIVE_THEME = _saved_theme_name()


def _saved_pixel_text():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            value = json.load(f).get("pixel_text", True)
    except (OSError, ValueError, AttributeError):
        return True
    if isinstance(value, str):  # a hand-edited "false" must mean off
        return value.strip().lower() not in ("false", "no", "off", "0", "")
    return bool(value)


PIXEL_TEXT_SETTING = _saved_pixel_text()

# Text size (Settings > Appearance). "TV" is for the couch, with a controller.
UI_SIZES = {"Normal": 1.0, "Large": 1.2, "TV": 1.45}


def _saved_ui_size():
    try:
        with open(CONFIG_FILE, "r", encoding="utf-8") as f:
            name = json.load(f).get("ui_size", "Normal")
    except (OSError, ValueError, AttributeError):
        return "Normal"
    return name if isinstance(name, str) and name in UI_SIZES else "Normal"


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

GOOP_VERSION = "2.10.2"
GOOP_RELEASE_API = "https://api.github.com/repos/seniorgoop/Goop-Launcher/releases/latest"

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
    out_dir = os.path.join(DATA_ROOT, "assets", "themed", ACTIVE_THEME.replace(" ", "_"))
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
        _note_error()
        return originals

# Goop's own, easy-to-find folders. Created automatically at startup.
#   Goop's folder/Saves/Game Saves -> link to the game's real save folder (auto-detected)
#   Goop's folder/Saves/Backups    -> save backups
#   Goop's folder/Mods             -> default mods folder
GOOP_SAVES_DIR = os.path.join(DATA_ROOT, "Saves")
GOOP_SAVES_LINK = os.path.join(GOOP_SAVES_DIR, "Game Saves")
GOOP_MODS_DIR = os.path.join(DATA_ROOT, "Mods")
LEGACY_SAVE_BACKUP_DIR = os.path.join(DATA_ROOT, "backups", "saves")

# Persistent activity log and on-screen console limits.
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
# Anything set under GTA VI settings → Advanced → Environment variables still wins.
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
            "Install the newest driver from your graphics card maker (AMD, NVIDIA or Intel) and restart the PC." if IS_WINDOWS else
            "Run `vulkaninfo --summary` in a terminal. If it also fails, install your GPU's Vulkan driver (Mesa/RADV for AMD, the proprietary driver for NVIDIA) and reboot.",
            "On a PC with two graphics cards, set GTA VI to the one you expect in Windows Settings → Display → Graphics." if IS_WINDOWS else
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
            "Open This PC in File Explorer and check the free space on the drive holding the game and on C:." if IS_WINDOWS else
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
            "Install UMU (umu-launcher) from your distribution or the upstream project, then click Check dependencies in GTA VI settings → Advanced.",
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
            "Try a lighter graphics profile and an up-to-date " + ("graphics driver" if IS_WINDOWS else "Proton/driver")
            + "; include the log when reporting it to the port's maintainers.",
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


LAUNCH_OPTIONS = {"play": False, "game": None, "nxm": None, "console": None, "exit_on_close": False, "big_screen": False}


def _parse_launch_options(argv):
    """Options for starting from Steam or a shortcut. Unknown ones are ignored."""
    import argparse
    parser = argparse.ArgumentParser(prog="GoopLauncher.py", description="Goop Launcher")
    parser.add_argument("--play", action="store_true", help="press Play as soon as Goop opens")
    parser.add_argument("--game", metavar="ID", help="start this Library game as soon as Goop opens")
    parser.add_argument("--nxm", metavar="URL", help="download this Nexus Mods link (nxm://...)")
    parser.add_argument("--console", choices=("s", "x"), help="Series S or X for this start only")
    parser.add_argument("--big-screen", action="store_true", help="open in big screen mode (for a TV and a controller)")
    parser.add_argument("--exit-on-close", action="store_true", help="close Goop when the game closes")
    args, _unknown = parser.parse_known_args(argv)
    return {"play": args.play, "game": args.game, "nxm": args.nxm, "console": {"s": "Series S", "x": "Series X"}.get(args.console),
            "exit_on_close": args.exit_on_close, "big_screen": args.big_screen}
