"""Settings cards, themes, the log and config.json. Part of the GoopLauncher window class."""
from goop_app import vault
import customtkinter as ctk
import json
import os
import platform
import re
import shutil
import threading
import webbrowser
import time
from tkinter import messagebox
from datetime import datetime
from goop_app.common import (
    FRAME_RECORDER,
    _note_error,
    GOOP_SCRIPT,
    ACCENT,
    ACCENT_HOVER,
    DANGER,
    DANGER_SOFT,
    ACTIVE_THEME,
    APP_ROOT,
    DATA_ROOT,
    goop_command,
    goop_icon,
    BLACK,
    BORDER_COLOR,
    CARD_BG,
    CARD_BORDER,
    CONFIG_FILE,
    CONSOLE_OPTIONS,
    DEFAULT_GRAPHICS_PRESET,
    DEFAULT_THEME,
    GOOP_VERSION,
    GRAPHICS_PRESETS,
    HOVER_BG,
    INPUT_BG,
    LAUNCH_MODES,
    LOG_CONSOLE_MAX_LINES,
    LOG_CONSOLE_TRIM_LINES,
    LOG_DIR,
    LOG_FILE,
    LOG_FILE_MAX_SESSION_BYTES,
    LOG_FILE_MAX_START_BYTES,
    MONO_FONT,
    PIXEL_TEXT_SETTING,
    PRESETS,
    RESOLUTION_OPTIONS,
    SUCCESS,
    SURFACE_2,
    TEXT,
    TEXT_FAINT,
    TEXT_MUTED,
    THEMES,
    UI_FONT,
    UI_SIZES,
    UI_SIZE_SETTING,
    WARNING,
)
from goop_app.common import LARP_PRESET
from goop_app import runners, stores, nexus, github_auth
from goop_app.system import IS_WINDOWS
from goop_app.system import create_windows_shortcut, start_menu_shortcut, windowless_python



# Settings a hand-edited or damaged config.json can get wrong: each must have the right type,
# or a single bad value (like "game_exe": null) would stop Goop from opening.
CONFIG_TEXT_KEYS = ("version", "game_folder", "game_exe", "launch_file", "runner_args", "launch_mode", "gameid", "proton",
                    "wineprefix", "env", "console", "res", "save_path", "mods_path", "path", "build_cmd", "custom_url",
                    "preset", "larp_release_channel", "graphics_preset", "graphics_profile", "theme", "ui_size",
                    "window_geometry")
CONFIG_NUMBER_TEXT_KEYS = ("benchmark_warmup_seconds", "shader_cache_gb")
CONFIG_BOOL_KEYS = ("use_gamemode", "minimize_while_playing", "use_mangohud", "auto_backup_saves", "shader_cache",
                    "shader_record", "shader_auto_precompile", "pixel_text", "setup_complete", "pal_grudge", "wine")


def _clean_config(cfg):
    """A copy of the loaded settings with wrongly typed values dropped (or read as on/off), so defaults fill in."""
    cleaned = {}
    true_values = {"true", "yes", "on", "1"}
    false_values = {"false", "no", "off", "0", ""}
    for key, value in cfg.items():
        if key in CONFIG_TEXT_KEYS:
            if isinstance(value, str):
                cleaned[key] = value.replace("\x00", "")
        elif key in CONFIG_NUMBER_TEXT_KEYS:
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                cleaned[key] = str(value)
            elif isinstance(value, str):
                cleaned[key] = value
        elif key in CONFIG_BOOL_KEYS:
            if isinstance(value, bool):
                cleaned[key] = value
            elif isinstance(value, int) and value in (0, 1):
                cleaned[key] = bool(value)
            elif isinstance(value, str):
                val = value.strip().lower()
                if val in true_values:
                    cleaned[key] = True
                elif val in false_values:
                    cleaned[key] = False
        else:
            cleaned[key] = value
    return cleaned

class SettingsAndLog:
    # ==================== VIEW 5: SETTINGS ====================
    def build_settings_view(self):
        """Fills the Appearance, Launch and Advanced sections of the Setup/Settings page."""
        look = self.setup_sections["look"]
        self.section_header(look, "Appearance", "Goop's colors, text style and text size.")
        self.build_theme_card(look, 2)

        view = self.setup_sections["launch"]
        self.section_header(view, "Launch", "How GTA VI starts. Changes are saved when you press Play or close Goop.")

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

        if IS_WINDOWS:
            card2.grid_remove()  # Proton and Wine prefixes are how Linux runs Windows games
        playing = self.setup_sections["playing"]
        self.section_header(playing, "Playing", "These apply to every game you start from Goop, GTA VI included.")
        tracking = self.create_card(playing, "While you play", 1, "Goop can step aside and measure how the game runs. High priority and PresentMon are off by default." if IS_WINDOWS else
                                    "Goop can step aside and measure how the game runs. GameMode and MangoHud are off by default.")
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
            tracking, text="Run the game at high priority" if IS_WINDOWS else "Use GameMode while playing", variable=self.gamemode_var,
            command=self.save_config, fg_color=ACCENT, hover_color=ACCENT_HOVER
        ).grid(row=3, column=0, columnspan=3, padx=15, pady=(4, 0), sticky="w")
        ctk.CTkLabel(
            tracking, text=("Windows gives the game's work first turn on the processor while it runs." if IS_WINDOWS else
                            "Lets Linux prioritize the game while it runs. Needs the gamemode package."),
            font=(UI_FONT, 11), text_color=TEXT_FAINT, anchor="w"
        ).grid(row=4, column=0, columnspan=3, padx=(47, 15), pady=(0, 8), sticky="w")
        ctk.CTkCheckBox(
            tracking, text=f"Measure every frame with {FRAME_RECORDER}", variable=self.mangohud_var,
            command=self._frame_recording_toggled, fg_color=ACCENT, hover_color=ACCENT_HOVER
        ).grid(row=5, column=0, columnspan=3, padx=15, pady=(4, 0), sticky="w")
        ctk.CTkLabel(
            tracking, text=("Records every frame, which unlocks 1% lows and stutter insights. Goop downloads PresentMon the first time, "
                            "and Windows asks once to allow it." if IS_WINDOWS else
                            "Shows an FPS overlay in-game and records every frame, which unlocks 1% lows and stutter insights. Needs the mangohud package."),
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

        if not IS_WINDOWS:
            self.build_ge_proton_card(playing, 2)
        self.build_app_menu_card(view, 6)
        self.build_steam_card(view, 7)
        self.build_logins_card(view, 8)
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
        if not IS_WINDOWS:  # dnf only exists on Linux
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

    DESKTOP_ENTRY = start_menu_shortcut() if IS_WINDOWS else os.path.expanduser("~/.local/share/applications/goop-launcher.desktop")

    def _frame_recording_toggled(self):
        """Windows only lets admins and Performance Log Users record frames: ask once when it's turned on."""
        self.save_config()
        if IS_WINDOWS and self.mangohud_var.get() and not self._presentmon_allowed():
            self._allow_presentmon()

    def build_logins_card(self, view, row):
        card = self.create_card(
            view,
            "Saved logins",
            row,
            "Your Epic, GOG, Nexus Mods and GitHub logins are kept in your system's keyring (KWallet / GNOME Keyring, Windows Credential Manager or macOS Keychain), never in Goop's folder, and Goop talks to those sites directly."
        )
        card.grid_columnconfigure(0, weight=1)
        self._logins_status = ctk.CTkLabel(
            card,
            text="",
            font=(UI_FONT, 12),
            text_color=TEXT_MUTED,
            anchor="w",
            justify="left",
            wraplength=620,
        )
        self._logins_status.grid(
            row=2,
            column=0,
            padx=15,
            pady=(4, 14),
            sticky="w",
        )
        # Looking for the keyring can take a second or more (Windows especially): do it
        # off the main thread so Goop opens without waiting for it.
        self._logins_status.configure(text="Looking for your system's keyring…")

        def find_keyring():
            text = "Keyring found: logins stay saved between starts." if vault.available() else vault.why_not()
            self._ui_call(lambda: self._logins_status.configure(text=text))
        threading.Thread(target=find_keyring, daemon=True).start()
        self._logins_btn = ctk.CTkButton(
            card,
            text="Log out everywhere",
            width=170,
            height=34,
            fg_color=DANGER_SOFT,
            text_color=DANGER,
            hover_color=SURFACE_2,
            border_width=1,
            border_color=DANGER,
            command=self._log_out_everywhere,
        )
        self._logins_btn.grid(
            row=2,
            column=1,
            padx=15,
            pady=(4, 14),
        )
        ctk.CTkLabel(card, text="Epic and GOG: log in so the games you own show up in the Library, and pick where they install.",
                     font=(UI_FONT, 12), text_color=TEXT_MUTED, anchor="w", justify="left", wraplength=620,
                     ).grid(row=4, column=0, padx=15, pady=(0, 14), sticky="w")
        ctk.CTkButton(card, text="Epic & GOG logins", width=170, height=34, fg_color=SURFACE_2, text_color=TEXT,
                      hover_color=HOVER_BG, command=self.show_store).grid(row=4, column=1, padx=15, pady=(0, 14))
        self._build_github_login(card)
        return card

    def _log_out_everywhere(self):
        choice = self._goop_dialog(
            "Log out everywhere",
            "Goop forgets your Epic, GOG, Nexus Mods and GitHub logins and wipes them from the keyring. Installed games and mods stay.",
            ("Log out", "Cancel"),
            default=1,
            cancel=1,
        )
        if choice != 0:
            return
        self._logins_btn.configure(state="disabled", text="Logging out…")

        def _logout_thread():
            for action in (
                stores.epic_logout,
                stores.gog_logout,
                nexus.clear_key,
                github_auth.logout,
                vault.clear_all,
            ):
                try:
                    action()
                except Exception as exc:
                    self.log("⚠️ Couldn't fully log out: " + str(exc))
            def _ui_update():
                self._logins_btn.configure(state="normal", text="Log out everywhere")
                self._logins_status.configure(text="Logged out of everything.")
                self.log("🔒 Logged out of Epic, GOG, Nexus Mods and GitHub.")
                if hasattr(self, "_store_cache"):
                    self._store_cache.clear()
                self._gh_refresh()
                if hasattr(self, "_nx_refresh"):
                    try:
                        self._nx_refresh()
                    except Exception:
                        _note_error()
            self._ui_call(_ui_update)

        threading.Thread(target=_logout_thread, daemon=True).start()

    def _build_github_login(self, card):
        if not github_auth.enabled():
            return
        self._gh_status = ctk.CTkLabel(
            card,
            text="",
            font=(UI_FONT, 12),
            text_color=TEXT_MUTED,
            anchor="w",
            justify="left",
            wraplength=620,
        )
        self._gh_status.grid(row=3, column=0, padx=15, pady=(0, 14), sticky="w")
        self._gh_btn = ctk.CTkButton(
            card,
            text="",
            width=170,
            height=34,
            command=self._gh_click,
        )
        self._gh_btn.grid(row=3, column=1, padx=15, pady=(0, 14))
        self._gh_cancel = None
        self._gh_refresh()

    def _gh_refresh(self):
        if not hasattr(self, "_gh_btn"):
            return
        self._gh_cancel = None
        if github_auth.logged_in():
            self._gh_status.configure(
                text="GitHub: logged in. Goop can check for updates more often."
            )
            self._gh_btn.configure(text="Log out of GitHub")
            def fetch_name():
                name = github_auth.account()
                if name:
                    self._ui_call(
                        lambda: self._gh_status.configure(
                            text=f"GitHub: logged in as {name}. Goop can check for updates more often."
                        )
                    )
            threading.Thread(target=fetch_name, daemon=True).start()
        else:
            self._gh_status.configure(
                text="GitHub (optional): log in so Goop never hits GitHub's hourly limit when checking for updates."
            )
            self._gh_btn.configure(text="Log in with GitHub")
        self._gh_btn.configure(state="normal")

    def _gh_click(self):
        if self._gh_cancel is not None:
            self._gh_cancel["stop"] = True
            return
        if github_auth.logged_in():
            github_auth.logout()
            self.log(
                "🔒 Logged out of GitHub. To remove Goop's access completely, revoke it at github.com/settings/applications."
            )
            self._gh_refresh()
            return
        flag = {"stop": False}
        self._gh_cancel = flag
        self._gh_btn.configure(text="Cancel")
        self._gh_status.configure(text="Asking GitHub for a code…")

        def worker():
            try:
                start = github_auth.start_login()

                def copy_and_open():
                    if flag["stop"]:
                        return
                    self.clipboard_clear()
                    self.clipboard_append(start["user_code"])
                    self._gh_status.configure(
                        text=f"Enter the code {start['user_code']} on the GitHub page that just opened (it is copied already)."
                    )
                    webbrowser.open(start["verification_uri"])

                self._ui_call(copy_and_open)

                tok = github_auth.finish_login(start, lambda: flag["stop"])
                self._ui_call(self._gh_refresh)
                if tok:
                    self._ui_call(lambda: self.log("🔑 Logged in to GitHub."))
            except RuntimeError as exc:
                msg = str(exc)

                def error():
                    self._gh_refresh()
                    self._gh_status.configure(text=msg)

                self._ui_call(error)

        threading.Thread(target=worker, daemon=True).start()

    def build_ge_proton_card(self, view, row):
        card = self.create_card(
            view,
            "GE-Proton",
            row,
            "A community build of Proton that fixes many games that the regular Proton struggles with. Goop and Steam can both use it.",
        )
        card.grid_columnconfigure(0, weight=1)
        self._ge_list = ctk.CTkFrame(card, fg_color="transparent")
        self._ge_list.grid(row=2, column=0, columnspan=2, sticky="ew", padx=15)
        self._ge_status = ctk.CTkLabel(
            card,
            text="",
            font=(UI_FONT, 12),
            text_color=TEXT_MUTED,
            anchor="w",
        )
        self._ge_status.grid(row=3, column=0, padx=15, pady=(4, 14), sticky="w")
        self._ge_btn = ctk.CTkButton(
            card,
            text="Get the newest",
            width=170,
            height=34,
            fg_color=ACCENT,
            text_color=BLACK,
            hover_color=ACCENT_HOVER,
            command=self._ge_get_newest,
        )
        self._ge_btn.grid(row=3, column=1, padx=15, pady=(4, 14))
        self._ge_bar = ctk.CTkProgressBar(card, height=10, corner_radius=3)
        self._ge_cancel = False
        self._ge_busy = False
        self._ge_refresh()
        return card

    def _ge_refresh(self):
        for child in self._ge_list.winfo_children():
            child.destroy()
        for name, path in runners.installed_ge():
            row_frame = ctk.CTkFrame(self._ge_list, fg_color="transparent")
            row_frame.pack(fill="x", pady=2)
            ctk.CTkLabel(
                row_frame,
                text=name,
                text_color=TEXT,
                anchor="w",
            ).pack(side="left", fill="x", expand=True)
            ctk.CTkButton(
                row_frame,
                text="Remove",
                width=80,
                height=28,
                fg_color=SURFACE_2,
                text_color=TEXT,
                hover_color=HOVER_BG,
                command=lambda p=path, n=name: self._ge_remove(p, n),
            ).pack(side="right")
        if not self._ge_list.winfo_children():
            ctk.CTkLabel(
                    self._ge_list,
                text="None yet.",
                text_color=TEXT_FAINT,
                anchor="w",
            ).pack(anchor="w")
        if not self._ge_busy:
            self._ge_status.configure(text="")

    def _ge_changed(self):
        """A build came or went: redraw the list and the GTA VI Proton picker."""
        self._ge_refresh()
        if hasattr(self, "proton_menu"):
            self.refresh_proton_versions()

    def _ge_get_newest(self):
        if self._ge_busy:
            self._ge_cancel = True
            self._ge_status.configure(text="Stopping…")
            return
        self._ge_busy = True
        self._ge_cancel = False
        self._ge_btn.configure(text="Cancel", fg_color=SURFACE_2, text_color=TEXT)
        self._ge_status.configure(text="Looking for the newest version…")
        self._ge_bar.set(0)
        self._ge_bar.grid(
            row=4, column=0, columnspan=2, sticky="ew", padx=15, pady=(0, 14)
        )

        def worker():
            final_status = ""
            try:
                releases = runners.ge_releases(1)
                if not releases:
                    raise RuntimeError("GitHub listed no GE-Proton versions.")
                release = releases[0]
                name = release["name"]
                if runners.installed_path(name):
                    final_status = f"{name} is the newest and you have it."
                else:
                    def progress(done, total):
                        def ui():
                            if total:
                                self._ge_bar.set(done / total)
                                self._ge_status.configure(
                                    text=f"Downloading {name}… {done/1048576:.0f} of {total/1048576:.0f} MB"
                                )
                        self._ui_call(ui)

                    runners.install_ge(
                        release,
                        progress=progress,
                        cancelled=lambda: self._ge_cancel,
                    )
                    final_status = (
                        f"{name} is ready. Pick it in a game's Edit window under Proton version."
                    )
                    self.log("✅ Installed " + name)
            except RuntimeError as exc:
                final_status = str(exc)
            except OSError as exc:
                final_status = f"Could not install: {exc}"
            finally:
                def ui_finish():
                    self._ge_busy = False
                    self._ge_cancel = False
                    self._ge_bar.grid_remove()
                    self._ge_btn.configure(
                        text="Get the newest", fg_color=ACCENT, text_color=BLACK
                    )
                    self._ge_changed()
                    self._ge_status.configure(text=final_status)

                self._ui_call(ui_finish)

        threading.Thread(target=worker, daemon=True).start()

    def _ge_remove(self, path, name):
        games = self.library_games
        users = runners.games_using(path, games)
        msg = f"Remove {name}?"
        if users:
            msg += (
                "\n\nThese games use it and will go back to the automatic Proton: "
                + ", ".join(users)
            )
        if not messagebox.askyesno("Remove GE-Proton", msg):
            return
        try:
            runners.remove_ge(path)
        except (OSError, ValueError) as exc:
            messagebox.showerror("Remove GE-Proton", f"Could not remove it: {exc}")
            return
        if users:
            for g in games:
                proton_path = g.get("proton") or ""
                if os.path.realpath(proton_path) == os.path.realpath(path):
                    g["proton"] = ""
            self._save_library()
        self.log("🗑 Removed " + name)
        self._ge_changed()

    def build_app_menu_card(self, view, row):
        card = self.create_card(view, "Start menu" if IS_WINDOWS else "App menu", row,
                                "Start Goop from the Start menu instead of a terminal." if IS_WINDOWS else
                                "Start Goop from your desktop's app launcher instead of a terminal.")
        card.grid_columnconfigure(0, weight=1)
        self.app_menu_note = ctk.CTkLabel(card, text="", font=(UI_FONT, 12), text_color=TEXT_MUTED, anchor="w")
        self.app_menu_note.grid(row=2, column=0, padx=15, pady=(4, 14), sticky="w")
        self.app_menu_btn = ctk.CTkButton(card, text="", width=170, height=34, fg_color=SURFACE_2, text_color=TEXT,
                                          hover_color=HOVER_BG, command=self.toggle_app_menu_entry)
        self.app_menu_btn.grid(row=2, column=1, padx=15, pady=(4, 14))
        self._refresh_app_menu_card()

    def _refresh_app_menu_card(self):
        added = os.path.isfile(self.DESKTOP_ENTRY)
        menu = "Start menu" if IS_WINDOWS else "app menu"
        self.app_menu_note.configure(text=f"Goop is in your {menu}." if added else f"Goop isn't in your {menu} yet.")
        self.app_menu_btn.configure(text=f"Remove from {menu}" if added else f"Add to {menu}")

    def toggle_app_menu_entry(self):
        try:
            if os.path.isfile(self.DESKTOP_ENTRY):
                os.remove(self.DESKTOP_ENTRY)
                self.log("🗑 Removed Goop from the Start menu." if IS_WINDOWS else "🗑 Removed Goop from the app menu.")
            elif IS_WINDOWS:
                problem = create_windows_shortcut(self.DESKTOP_ENTRY, windowless_python(), f'"{GOOP_SCRIPT}"', APP_ROOT,
                                                  os.path.join(APP_ROOT, "assets", "goop_logo_256.png"))
                self.log(f"❌ Couldn't add Goop to the Start menu: {problem}" if problem else
                         "📌 Added Goop to the Start menu. Look for Goop Launcher.")
            else:
                icon = goop_icon()
                quote = lambda text: '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
                command = " ".join(quote(part) for part in goop_command() if part)
                os.makedirs(os.path.dirname(self.DESKTOP_ENTRY), exist_ok=True)
                with open(self.DESKTOP_ENTRY, "w", encoding="utf-8") as handle:
                    handle.write("[Desktop Entry]\nType=Application\nName=Goop Launcher\n"
                                 "Comment=Set up and play GTA VI ports on Linux\n"
                                 f"Exec={command}\nPath={DATA_ROOT}\nIcon={icon}\n"
                                 "Terminal=false\nCategories=Game;\nActions=play;\n\n"
                                 "[Desktop Action play]\nName=Play GTA VI\n"
                                 f"Exec={command} --play\n")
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

    @staticmethod
    def _os_pretty_name():
        if IS_WINDOWS:
            return f"Windows {platform.release()}"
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
            _note_error()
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

    _SETTINGS_HINT = re.compile(r"(?<!Windows )\bSettings(?= →)")

    def _tab_named(self, text):
        """Hints say "Settings → …", but on first run that tab is labeled Setup: use the name it has now."""
        return text if getattr(self, "setup_complete", True) else self._SETTINGS_HINT.sub("Setup", text)

    def log(self, message):
        """Thread-safe log entry; also extracts real FPS/frame telemetry when available.

        Lines are queued and drawn by the Tk main loop in batches, so worker
        threads never call Tk directly and a chatty game cannot flood the UI.
        """
        if self.closing:
            return
        text = vault.redact(self._tab_named(str(message)))
        try:
            self._capture_runner_telemetry(text)
        except Exception:
            _note_error()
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
            _note_error()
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
            # GTA VI's own folders, even while Mods/Saves show another game.
            "save_path": self.gta_path("save"),
            "mods_path": self.gta_path("mods"),
            "path": self.path_entry.get().strip(),
            "build_cmd": self.build_cmd_entry.get().strip(),
            "custom_url": self.custom_url_entry.get().strip(),
            "preset": self.preset_var.get(),
            "port_setups": getattr(self, "_port_setups", {}),  # each port's own folder and launch file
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
            "gta_launch": self.gta_launch,
            "epic_install_dir": getattr(self, "epic_install_dir", ""),
            "gog_install_dir": getattr(self, "gog_install_dir", ""),
            "cloud_saves_dir": getattr(self, "cloud_saves_dir", ""),
            "library_view": {"show": self.library_show_var.get(), "sort": self.library_sort_var.get()}
            if hasattr(self, "library_sort_var") else getattr(self, "_library_view_prefs", {}),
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
            if state == "zoomed" or (state == "normal" and not IS_WINDOWS and self.attributes("-zoomed")):
                return "zoomed"
            if state == "normal":
                self._saved_geometry = self.geometry()
        except Exception:
            _note_error()
            pass
        return getattr(self, "_saved_geometry", "")

    def _maximize_window(self):
        self.state("zoomed") if IS_WINDOWS else self.attributes("-zoomed", True)

    def _restore_window_geometry(self, value):
        self._saved_geometry = value if isinstance(value, str) else ""
        try:
            if value == "zoomed":
                # Windows maximizes through the window state; Linux (X11) through -zoomed.
                # While the loading splash is up, _finish_loading maximizes it when it shows.
                self.after(0, lambda: self.state() == "withdrawn" or self._maximize_window())
                return
            match = re.fullmatch(r"(\d+)x(\d+)([+-]-?\d+)([+-]-?\d+)", value or "")
            if not match:
                return
            width, height, x, y = (int(group.replace("+-", "-").lstrip("+")) for group in match.groups())  # "+-500": left of the screen
            screen_w, screen_h = self.winfo_screenwidth(), self.winfo_screenheight()
            width, height = max(980, min(width, screen_w)), max(660, min(height, screen_h))
            if 0 <= x < screen_w - 100 and 0 <= y < screen_h - 100:
                self.geometry(f"{width}x{height}+{x}+{y}")  # only if it lands on this screen
            else:
                self.geometry(f"{width}x{height}")
        except Exception:
            _note_error()
            pass

    def load_config(self):
        if not os.path.exists(CONFIG_FILE):
            return
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                cfg = json.load(f)
            if not isinstance(cfg, dict):
                raise TypeError("config.json does not contain a settings object")
            cfg = _clean_config(cfg)

            self._restore_window_geometry(cfg.get("window_geometry"))
            self._pal_grudge = bool(cfg.get("pal_grudge", False))
            if isinstance(cfg.get("epic_install_dir"), str):
                self.epic_install_dir = cfg["epic_install_dir"]
            if isinstance(cfg.get("gog_install_dir"), str):
                self.gog_install_dir = cfg["gog_install_dir"]
            if isinstance(cfg.get("cloud_saves_dir"), str):
                self.cloud_saves_dir = cfg["cloud_saves_dir"]
            if cfg.get("gta_launch") in ("Port", "Steam"):
                self.gta_launch = cfg["gta_launch"]
            prefs = cfg.get("library_view")
            if isinstance(prefs, dict):
                self._library_view_prefs = prefs
                if hasattr(self, "library_sort_var"):
                    if prefs.get("show") in self.LIBRARY_SHOW:
                        self.library_show_var.set(prefs["show"])
                    if prefs.get("sort") in self.LIBRARY_SORT:
                        self.library_sort_var.set(prefs["sort"])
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
            setups = cfg.get("port_setups")
            self._port_setups = {str(name): slot for name, slot in setups.items() if isinstance(slot, dict)} if isinstance(setups, dict) else {}
            saved_preset = cfg.get("preset", LARP_PRESET)
            if saved_preset in ("LarpCity (source)", "LarpCity (Linux)", "LarpCity (Windows)"):
                saved_preset = LARP_PRESET  # also when a config moves between Linux and Windows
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
            if hasattr(self, "library_grid"):
                self.refresh_library()  # the GTA VI tile shows the chosen port, Steam, filter and sort
        except Exception as exc:  # A bad value must never stop Goop from opening.
            broken = CONFIG_FILE + ".broken"
            try:
                shutil.copy2(CONFIG_FILE, broken)
                kept = f" A copy was kept at {broken}."
            except OSError:
                kept = ""
            self.log(f"⚠️ Could not load all settings ({exc}).{kept}")
