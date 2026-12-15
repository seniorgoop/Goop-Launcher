import os
import sys
import time
_STARTED_AT = time.perf_counter()  # for the "Goop opened in …" line

# Goop's code lives in goop_app/ next to this file.
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from goop_app.play import PlayPage  # noqa: E402
from goop_app.library_page import LibraryPage  # noqa: E402
from goop_app.store_page import StorePage  # noqa: E402
from goop_app.thunder_page import ThunderPage  # noqa: E402
from goop_app.nexus_page import NexusPage  # noqa: E402
from goop_app.game_context import GameContext  # noqa: E402
from goop_app.shaders import Shaders  # noqa: E402
from goop_app.setup import SetupPage  # noqa: E402
from goop_app.banner import PlayBanner  # noqa: E402
from goop_app.performance import PerformancePage  # noqa: E402
from goop_app.troubleshoot import Troubleshoot  # noqa: E402
from goop_app.metrics import Metrics  # noqa: E402
from goop_app.mods_saves import ModsAndSaves  # noqa: E402
from goop_app.ports import PortsPage  # noqa: E402
from goop_app.settings import SettingsAndLog  # noqa: E402
from goop_app.install import Installing  # noqa: E402
from goop_app.launch import Launching  # noqa: E402
from goop_app.controller import Controller  # noqa: E402
from goop_app.big_screen import BigScreen  # noqa: E402
from goop_app.updates import Updates  # noqa: E402
from goop_app.winports import WindowsPorts  # noqa: E402
from goop_app.presentmon import PresentMon  # noqa: E402

import customtkinter as ctk
import shlex
import shutil
import subprocess
import threading
import time
import tkinter
from collections import deque
from tkinter import messagebox
try:
    from PIL import Image
except ImportError:  # the banner falls back to a still picture
    Image = None
from goop_app.common import (
    _note_error,
    ACCENT,
    ACCENT_HOVER,
    DATA_ROOT,
    goop_command,
    BLACK,
    CARD_BG,
    CARD_BORDER,
    CONFIG_FILE,
    DANGER_SOFT,
    DIVIDER,
    GOOP_MODS_DIR,
    GOOP_SAVES_DIR,
    GOOP_SAVES_LINK,
    GOOP_VERSION,
    HOVER_BG,
    INPUT_BG,
    LAUNCH_OPTIONS,
    LEGACY_SAVE_BACKUP_DIR,
    MONO_FONT,
    LOG_DIR,
    PORTS_DIR,
    RUNNERS_DIR,
    SURFACE_2,
    TEXT,
    TEXT_FAINT,
    TEXT_MUTED,
    UI_FONT,
    _install_pixel_text,
    _parse_launch_options,
    _resolve_fonts,
    _themed_logo_files,
)
from goop_app.goo import (
    _goo_paint_progressbar,
    _install_auto_scrollbars,
    _install_goo_skin,
)
from goop_app.system import lock_single_instance, new_group_kwargs, signal_group
from goop_app.system import link_folder
from goop_app.splash import LoadingSplash  # noqa: E402


class GoopLauncher(LibraryPage, StorePage, ThunderPage, NexusPage, GameContext, PlayPage, Shaders, SetupPage, PlayBanner, PerformancePage, Troubleshoot, Metrics, ModsAndSaves, PortsPage, SettingsAndLog, Installing, Launching, Controller, BigScreen, Updates, WindowsPorts, PresentMon, ctk.CTk):
    def __init__(self):
        _install_goo_skin()
        _install_auto_scrollbars()
        super().__init__()
        # Keep the window hidden while the pages are built and the games are found, so it never
        # shows half-drawn or jumping around. A small goo loading window shows instead.
        tkinter.Tk.withdraw(self)
        _resolve_fonts(self)
        self._splash = LoadingSplash(self, next((p for p in _themed_logo_files() if p.endswith("_80.png")), None))
        _install_pixel_text()
        self._init_game_context()

        self.title("Goop Launcher")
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

        try:
            os.makedirs(RUNNERS_DIR, exist_ok=True)
            os.makedirs(PORTS_DIR, exist_ok=True)
        except OSError:
            _note_error()  # _goop_folder_problem() already told the user at startup
        self.protocol("WM_DELETE_WINDOW", self.on_closing)

        self.grid_columnconfigure(0, weight=1)
        # Rows: top bar, hairline, page content, (collapsible log), hairline, status bar.
        self.grid_rowconfigure(2, weight=1)

        # --- TOP NAVIGATION BAR ---
        nav_items = [
            ("📚 Library", "Library"),
            ("📊 Performance", "Performance"),
            ("🧩 Mods", "Mods"),
        ]
        self._nav_frame = None
        self.nav_marker = None
        self._flow_bars = []  # Ports score bars with slime flowing through them
        self._nav_marker_after = None
        self.slime_ceiling, self._ceiling_after = None, None
        self._slime_topbar = Image is not None
        if self._slime_topbar:
            # A thin slime line along the top with the tabs hanging from it as lobes of goo.
            from goop_app.topbar import SlimeTopBar
            self.topbar = SlimeTopBar(
                self, nav_items, ("🧰 Setup", "Settings"), self._topbar_logo if self._apply_logo(None) else None,
                on_click=lambda name: self._open_settings_with_splash(name) if name == "🧰 Setup" else self.switch_view(name),
                floor=lambda: self.content_area.winfo_y() + self.content_area.winfo_height(),
                on_tv=self.open_big_screen)
            self.topbar.grid(row=0, column=0, sticky="ew")
            self.slime_ceiling = self.topbar  # animated by _ceiling_tick
        else:
            self._build_plain_topbar(nav_items)

        # --- CONTENT AREA ---
        self.content_area = ctk.CTkFrame(self, fg_color="transparent")
        self.content_area.grid(row=2, column=0, sticky="nsew", padx=(28, 22), pady=(18, 8))
        self.content_area.grid_rowconfigure(0, weight=1)
        self.content_area.grid_columnconfigure(0, weight=1)

        # Build every page, timing each one so a slow start can be traced (see the log).
        self._startup_times = []
        builds = (self.build_library_view, self.build_dashboard_view,
                      self.build_setup_view,  # also builds the Saves and Troubleshoot sections
                      self.build_performance_view, self.build_mods_view, self.build_port_view,
                      self.build_settings_view, lambda: self.on_preset_change(self.preset_var.get()),
                      self._build_play_quick_settings)
        # GTA VI's own pages build quietly: the status line keeps whatever it said last.
        words = {"library_view": "Library", "setup_view": "Settings", "performance_view": "Performance",
                 "mods_view": "Mods", "settings_view": "Settings"}
        for number, build in enumerate(builds):
            name = getattr(build, "__name__", "").replace("build_", "")
            word = words.get(name)
            self._splash.step(f"Setting up {word}…" if word else None, number / len(builds) * 0.7)
            started = time.perf_counter()
            build()
            self._startup_times.append((getattr(build, "__name__", "presets").replace("build_", "").strip("_"),
                                        time.perf_counter() - started))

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

        self.switch_view("📚 Library")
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
            # Goop opens on the Library; GTA VI setup starts when the player opens GTA VI.
            self._suggest_graphics_preset()
        self._install_mouse_wheel()
        self._install_shortcuts()
        self._track_window_activity()
        # Text boxes re-check whether they need scrollbars 5 times a second by default.
        for box in (self.log_box, self.compatibility_log_input, self.env_box):
            box._scrollbar_update_time = 1000
        self._schedule_performance_refresh()
        self.after(1000, self._start_gamepad_watch)
        self._install_goop_dialogs()
        self._start_nexus()
        if LAUNCH_OPTIONS.get("big_screen"):
            self.after(800, self.open_big_screen)
        if LAUNCH_OPTIONS["play"] or LAUNCH_OPTIONS["game"]:
            self.after(1500, self._cli_play)
        else:
            self.after(5000, self._start_update_check)
            self.after(9000, self._start_port_update_check)
            # Load and build the Ports page in the background now, so opening it later is instant
            # (fetching and building it on first open froze Goop for a moment).
            self.after(2500, self._prefetch_ports)
        self._finish_loading()
        total = time.perf_counter() - _STARTED_AT
        slowest = ", ".join(f"{name} {sec:.1f}s" for name, sec in sorted(self._startup_times, key=lambda t: -t[1])[:3])
        self.log(f"🕒 Goop opened in {total:.1f}s (slowest: {slowest}).")

    def _finish_loading(self):
        """Pages are built: find the games now, then show the window once the Library has settled."""
        self._splash.step("Finding your games…", 0.8)
        self._sync_last_scan = time.time()  # this is the first sync, so the auto sync waits
        done = []

        def reveal():
            if done:
                return
            done.append(True)
            self._splash.step("Ready!", 1.0)
            self.deiconify()
            if getattr(self, "_saved_geometry", "") == "zoomed":
                self._maximize_window()
            self.after(60, lambda: self._splash.center_on(self))  # sits over the window, on its monitor
            # The Library redraws once more for the real window size: keep the splash up meanwhile.
            self.after(450, self._splash.close)

        self.find_store_games(quiet=True, on_done=lambda: self.after(150, reveal))
        self.after(6000, reveal)  # a slow store never keeps Goop hidden for long

    def _prefetch_ports(self):
        if hasattr(self, "port_scroll") and self._portwatch_data is None and not self._portwatch_fetching:
            self.fetch_portwatch_data()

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
                _note_error()
                scaling = 1.0
            self._topbar_logo = self._window_icons[1] if scaling >= 1.5 else self._window_icons[2]
        except (tkinter.TclError, OSError):
            return False
        if parent is not None:
            tkinter.Label(parent, image=self._topbar_logo, bg=BLACK, bd=0, highlightthickness=0).pack(side="left")
        return True

    def _build_plain_topbar(self, nav_items):
        """The plain top bar with button tabs, used when Pillow is missing (no goo drawing)."""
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

        utility = ctk.CTkFrame(self.topbar, fg_color="transparent")
        utility.grid(row=0, column=3, padx=(10, 22), pady=12, sticky="e")
        ctk.CTkButton(  # big screen mode
            utility, text="📺", width=40, height=36, corner_radius=10, fg_color="transparent",
            text_color=TEXT_MUTED, hover_color=CARD_BG, command=self.open_big_screen,
        ).pack(side="left")
        # One button: "Setup" until the first run is finished, "Settings" afterwards (same page).
        for view_name, label in (("🧰 Setup", "Settings"),):
            btn = ctk.CTkButton(
                utility, text=label, width=10, height=36, corner_radius=10,
                font=ctk.CTkFont(family=UI_FONT, size=13, weight="bold"),
                fg_color="transparent", text_color=TEXT_MUTED, hover_color=CARD_BG,
                border_width=1, border_color=CARD_BORDER,
                command=lambda name=view_name: self._open_settings_with_splash(name)
            )
            btn.pack(side="left", padx=(8, 0))
            self.nav_buttons[view_name] = btn

        ctk.CTkFrame(self, height=1, corner_radius=0, fg_color=DIVIDER).grid(row=1, column=0, sticky="ew")


    # ---------- Goop's own Saves and Mods folders ----------
    GOOP_FOLDER_README = {
        GOOP_SAVES_DIR: (
            "Goop Launcher - Saves\n"
            "=====================\n\n"
            "Game Saves  -> a shortcut to GTA VI's real save folder (wherever your port keeps it).\n"
            + "               Goop finds it for you and re-checks every time the game closes.\n"
            "               It appears after the game has saved at least once.\n"
            "Backups     -> zip backups of your saves (made automatically each time you press Play,\n"
            "               and whenever you click 'Back up now'). Restore them in Goop under Settings → Saves.\n"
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
                if not self.is_gta_active():
                    return  # the Saves page shows another game; GTA VI is checked again next time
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
        result = link_folder(GOOP_SAVES_LINK, target)
        if result == "made":
            self.log(f"🔗 {GOOP_SAVES_LINK} now opens your game saves.")
        elif result not in ("same", "not ours"):
            self.log(f"⚠️ Could not create the Game Saves shortcut: {result}")

    def _use_goop_mods_folder(self):
        folder = self.default_mods_folder()
        self.mods_path_entry.delete(0, "end")
        self.mods_path_entry.insert(0, folder)
        os.makedirs(folder, exist_ok=True)
        self._stash_active_paths() if not self.is_gta_active() else self.save_config()
        self.refresh_mods()

    def _open_goop_saves_folder(self):
        os.makedirs(GOOP_SAVES_DIR, exist_ok=True)
        if self.is_gta_active():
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
                        _note_error()
                        pass
                    for part in (widget, canvas, getattr(widget, "_parent_frame", None), getattr(widget, "_scrollbar", None)):
                        if part is not None:
                            self._wheel_targets[str(part)] = canvas
            try:
                pending.extend(widget.winfo_children())
            except Exception:
                _note_error()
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
                _note_error()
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
        state["job"] = "drawing"  # a wheel notch arriving while we draw must not start a 2nd glide
        self._repaint_scrolled(canvas)
        state["job"] = self.after(self.SCROLL_FRAME_MS, self._glide_tick, canvas, state)

    @staticmethod
    def _repaint_scrolled(canvas):
        """Draw the moved page right now. On Windows every card is its own little window;
        moved windows kept their old pixels (smeared copies) until Windows got around to
        repainting them. So ask Windows to repaint the page and all its cards at once,
        then let Tk handle those paint requests before the next glide step."""
        try:
            if sys.platform == "win32":
                import ctypes
                # RDW_INVALIDATE | RDW_ERASE | RDW_ALLCHILDREN | RDW_UPDATENOW
                ctypes.windll.user32.RedrawWindow(canvas.winfo_id(), None, None, 0x1 | 0x4 | 0x80 | 0x100)
                canvas.update()
            else:
                canvas.update_idletasks()
        except Exception:
            _note_error()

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
            _note_error()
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
            what = "A game is still running" if kind == "launch" else f"A {kind} is still running"
            try:
                if not messagebox.askyesno("Exit Goop Launcher", f"{what}.\n\nStop it and exit?"):
                    return
            except Exception:
                _note_error()
                pass
        self._exit_in_progress = True
        try:
            self.save_config()  # Keep settings typed since the last save.
        except Exception:
            _note_error()
            pass
        if self._perf_refresh_after is not None:
            try:
                self.after_cancel(self._perf_refresh_after)
            except Exception:
                _note_error()
                pass
            self._perf_refresh_after = None
        if token is None:
            self._final_destroy()
            return
        try:
            self.withdraw()  # Hide the window while children are being stopped.
        except Exception:
            _note_error()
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
            self._signal_process_group(token.get("pgid"), "kill")
            self._exit_killed = True
        if done or elapsed >= 12.0:
            self._final_destroy()
            return
        try:
            self.after(100, lambda: self._wait_for_exit(token))
        except Exception:
            _note_error()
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
            _note_error()
            pass
        if getattr(self, "_restart_after_exit", False):
            # Start a fresh Goop so every widget picks up the new theme.
            try:
                subprocess.Popen([part for part in goop_command() if part], **new_group_kwargs(),
                                 cwd=DATA_ROOT, stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            except OSError as exc:
                print(f"Could not restart Goop Launcher: {exc}", file=sys.stderr)

    def _install_shortcuts(self):
        """Ctrl+1–3 switch tabs, Ctrl+, opens Settings, Ctrl+L shows the activity log."""
        tabs = ("📚 Library", "📊 Performance", "🧩 Mods")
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
            _note_error()
            shown = True
        try:
            focused = self.focus_displayof() is not None
        except Exception:
            _note_error()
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
        if getattr(self, "hero_art", None) is not None and self._hero_anim_after is None and self._in_view("🏠 Dashboard"):
            self._hero_anim_after = self.after(self.HERO_FRAME_MS, self._hero_tick)
        if getattr(self, "slime_ceiling", None) is not None and self._ceiling_after is None and self._ceiling_shown():
            self._ceiling_after = self.after(self.CEILING_FRAME_MS, self._ceiling_tick)

    CEILING_FRAME_MS = 50   # 20 fps; the physics step by ANIM_DT

    def _open_settings_with_splash(self, name):
        """Open Settings (the old goo splash on click is gone)."""
        self.switch_view(name)

    def _ceiling_shown(self):
        return (not self.closing and getattr(self, "_window_active", True) and not self._big_alive()
                and self._current_view is not None and (self._slime_topbar or self._current_view != "🏠 Dashboard"))

    def _ceiling_tick(self):
        self._ceiling_after = None
        if not self._ceiling_shown():
            return  # stopped; _resume_animations starts it again
        try:
            if self._slime_topbar:
                self.topbar.frame()
            else:
                self.slime_ceiling.step()
                self.slime_ceiling.render()
            self._ceiling_frames = getattr(self, "_ceiling_frames", 0) + 1
            # The Ports score bars flow at 10 fps (every other frame): same speed as before, half the repaints.
            if self._current_view == "🌐 Port Status" and self._flow_bars and self._ceiling_frames % 2 == 0:
                self._flow_bars = [bar for bar in self._flow_bars if bar.winfo_exists()]
                for bar in self._flow_bars:
                    bar._goo_phase = (bar._goo_phase + 1) % 16
                    _goo_paint_progressbar(bar)
            elif self._current_view == "📊 Performance" and self._ceiling_frames % 2 == 0 and getattr(self, "_perf_flow_rows", None):
                self._perf_flow_meters(step=1)
        except Exception:
            _note_error()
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
            _note_error()
            pass

    def _ui_call(self, callback):
        """Schedule a UI update safely; workers may finish as the window closes."""
        if self.closing:
            return
        try:
            self.after(0, callback)
        except Exception:
            _note_error()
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
            self._signal_process_group(proc.pid, "stop")
            self._start_stop_escalator(token)

    @staticmethod
    def _signal_process_group(pgid, mode):
        """mode is "check", "stop" or "kill"; see goop_app.system.signal_group."""
        return signal_group(pgid, mode)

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
            if cancelled and pgid and self._signal_process_group(pgid, "check"):
                if self._signal_process_group(pgid, "kill"):
                    self.log("⚠️ Process group did not exit after 4 seconds; force-stopped remaining children.")
        threading.Thread(target=escalate, daemon=True).start()

    def _request_operation_stop(self, token, announce=True):
        with self.operation_lock:
            if self.active_operation is not token:
                return False
            if token.get("cancel_requested"):
                return True  # Stop pressed again: the first request is already being handled
            token["cancel_requested"] = True
            pgid = token.get("pgid")
            kind = token.get("kind", "operation")
        if announce:
            self.log(f"⏹ Cancellation requested: {kind}.")
        if pgid:
            self._signal_process_group(pgid, "stop")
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
            **new_group_kwargs(),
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
        if name == "🏠 Dashboard" and hasattr(self, "show_game_detail"):
            return self.show_game_detail(self.GTA_ID)  # GTA VI has a normal game page now
        if name == "🧰 Setup" and section in self.GTA_SETUP_KEYS:
            name = self.GTA_SETTINGS_VIEW  # GTA VI's own settings have their own page
        if name in ("🏠 Dashboard", "🌐 Port Status", self.GTA_SETTINGS_VIEW) and not self.is_gta_active():
            # Ports (and PortWatch) are only for GTA VI: these pages always bring GTA VI into focus.
            self.switch_active_game(self.GTA_ID)
        if name == "🏠 Dashboard" and getattr(self, "port_status_link", None) is not None:
            # Ports don't matter when GTA VI starts through Steam.
            self.port_status_link.grid_remove() if self.gta_launch == "Steam" else self.port_status_link.grid()
        if name == "🧰 Setup" and hasattr(self, "setup_sections"):
            self.show_setup_section(section or self._setup_section or "playing")
        if name == self.GTA_SETTINGS_VIEW and hasattr(self, "gta_scroll"):
            self.show_gta_section(section or self._gta_section or "game")
        for btn_name, btn in self.nav_buttons.items():
            # Active tab: raised pill with bright text (Epic-style); others stay flat.
            btn.configure(fg_color=SURFACE_2, text_color=TEXT) if btn_name == (self.LIBRARY_VIEW if name in (self.DETAIL_VIEW, "🏠 Dashboard", self.GTA_SETTINGS_VIEW) else "🧩 Mods" if name == self.TS_VIEW else name) else btn.configure(fg_color="transparent", text_color=TEXT_MUTED)
        for view_name, frame in self.views.items():
            frame.grid(row=0, column=0, sticky="nsew") if view_name == name else frame.grid_forget()
        self._current_view = name
        self._glide_nav_marker()
        if self._slime_topbar:
            self.topbar.set_active(self.LIBRARY_VIEW if name in (self.DETAIL_VIEW, "🏠 Dashboard", self.GTA_SETTINGS_VIEW) else "🧩 Mods" if name == self.TS_VIEW else name)
        elif getattr(self, "slime_ceiling", None) is not None:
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
        if name in ("🧰 Setup", "🏠 Dashboard", self.GTA_SETTINGS_VIEW) and hasattr(self, "shader_stats") \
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
                _note_error()
                pass


def _goop_folder_problem():
    """Goop keeps its settings, ports and logs next to GoopLauncher.py, so it must be able to write
    there. Returns what's wrong, in plain words, or None."""
    try:
        for folder in (RUNNERS_DIR, PORTS_DIR, LOG_DIR):
            os.makedirs(folder, exist_ok=True)
        probe = os.path.join(DATA_ROOT, ".goop-write-test")
        with open(probe, "w", encoding="utf-8"):
            pass
        os.remove(probe)
    except OSError as exc:
        where = exc.filename or DATA_ROOT
        why = ("a file is in the way where Goop needs a folder" if isinstance(exc, FileExistsError)
               else "Goop isn't allowed to save files there" if isinstance(exc, PermissionError)
               else exc.strerror or str(exc))
        if isinstance(exc, FileExistsError):
            fix = "Rename or delete that file, then open Goop again."
        else:
            fix = ("Goop keeps its settings, ports and logs next to GoopLauncher.py, so it needs a folder you own. "
                   "Move the Goop folder into your home folder and open it from there.")
        return f"Goop can't save files in its folder:\n\n{where}\n\n({why})\n\n{fix}"
    return None


def _claim_single_instance():
    """Allow one Goop at a time: two would fight over settings and could both start
    the game. A theme restart briefly overlaps the old copy, so wait a few seconds."""
    for attempt in range(25):
        handle = lock_single_instance(os.path.join(DATA_ROOT, ".goop.lock"))
        if handle is not None:
            return handle  # keep it open for as long as Goop runs
        time.sleep(0.2)
        if attempt == 2 and (LAUNCH_OPTIONS.get("nxm") or LAUNCH_OPTIONS.get("game") or LAUNCH_OPTIONS.get("big_screen")):
            break  # a link or shortcut while Goop is open: hand it over instead of waiting
    if LAUNCH_OPTIONS.get("nxm") or LAUNCH_OPTIONS.get("game") or LAUNCH_OPTIONS.get("big_screen"):
        from goop_app import inbox
        inbox.post({key: LAUNCH_OPTIONS.get(key) for key in ("nxm", "game", "big_screen")})
        return None
    root = tkinter.Tk()
    root.withdraw()
    messagebox.showinfo("Goop is already open", "Goop is already running. Look for its window in your taskbar.")
    root.destroy()
    return None


if __name__ == "__main__":
    LAUNCH_OPTIONS.update(_parse_launch_options(sys.argv[1:]))
    _problem = _goop_folder_problem()
    if _problem:
        _root = tkinter.Tk()
        _root.withdraw()
        messagebox.showerror("Goop can't start", _problem)
        _root.destroy()
        sys.exit(1)
    _instance_lock = _claim_single_instance()
    if _instance_lock is not None:
        app = GoopLauncher()
        app.mainloop()
