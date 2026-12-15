"""The Library page: every game Goop can start, as a grid of covers."""
import base64
import io
import json
import os
import random
import shutil
import uuid
import subprocess
import threading
import zlib
import time
import tkinter
from tkinter import filedialog
from datetime import datetime

import customtkinter as ctk
from goop_app.common import (
    ACCENT,
    ACCENT_HOVER,
    BLACK,
    CARD_BG,
    CARD_BORDER,
    HOVER_BG,
    INPUT_BG,
    BORDER_COLOR,
    SURFACE_2,
    TEXT,
    TEXT_FAINT,
    TEXT_MUTED,
    MONO_FONT,
    UI_FONT,
    Image,
    _note_error,
    _blend,
    _pixel_font,
)
from goop_app.system import IS_LINUX, IS_WINDOWS, open_path
from goop_app.system import create_windows_shortcut, windowless_python
from goop_app.common import APP_ROOT, DATA_ROOT, GOOP_SCRIPT, goop_command, goop_icon
from goop_app import library
from goop_app import stores
from goop_app.goo import cover_goo_frames



OWNED_CACHE = os.path.join(library.DATA_ROOT, "owned-games.json")


def _load_owned_cache() -> list:
    """Owned-but-not-installed Epic/GOG games from the last run, so their tiles show right away."""
    try:
        with open(OWNED_CACHE, encoding="utf-8") as f:
            data = json.load(f)
        return [g for g in data if isinstance(g, dict) and g.get("app") and g.get("name")]
    except (OSError, ValueError, TypeError):
        return []


def _save_owned_cache(owned) -> None:
    try:
        tmp = OWNED_CACHE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(owned, f)
        os.replace(tmp, OWNED_CACHE)
    except (OSError, TypeError, ValueError):
        pass

class LibraryPage:
    TILE_W = 180
    COVER_H = 240
    LIBRARY_SHOW = ["All games", "Favorites", "Steam", "Epic", "GOG", "itch.io", "Other", "Hidden"]
    LIBRARY_SORT = ["Recently played", "Name", "Play time", "Recently added"]
    LIBRARY_VIEW = "📚 Library"
    DETAIL_VIEW = "🎮 Game"  # one game's page (no tab of its own)

    def build_library_view(self):
        self.library_games = library.load_library()
        self._library_covers = {}
        self._library_images = []
        self._library_running = None
        self._library_cols = 0

        view = ctk.CTkScrollableFrame(
            self.content_area, fg_color="transparent", corner_radius=0
        )
        self.views[self.LIBRARY_VIEW] = view
        view.grid_columnconfigure(0, weight=1)

        # Header
        header_frame = ctk.CTkFrame(view, fg_color="transparent")
        header_frame.grid(row=0, column=0, sticky="ew", pady=(0, 16))
        header_frame.grid_columnconfigure(0, weight=1)

        title_label = ctk.CTkLabel(
            header_frame,
            text="Library",
            font=ctk.CTkFont(family=UI_FONT, size=28, weight="bold"),
            text_color=TEXT,
            anchor="w",
        )
        title_label.grid(row=0, column=0, sticky="w")

        subtitle_label = ctk.CTkLabel(
            header_frame,
            text="Every game you play, in one place.",
            font=(UI_FONT, 13),
            text_color=TEXT_MUTED,
            anchor="w",
        )
        subtitle_label.grid(row=1, column=0, sticky="w")

        actions_frame = ctk.CTkFrame(header_frame, fg_color="transparent", width=1, height=1)  # empty until Update Goop shows
        actions_frame.grid(row=0, column=1, rowspan=2, sticky="e")

        # Shown once Goop knows there's a newer version (see updates.py).
        self.library_update_btn = ctk.CTkButton(
            actions_frame, text="Update Goop", width=130, height=40, fg_color="transparent",
            text_color=ACCENT, hover_color=HOVER_BG, border_width=1, border_color=ACCENT,
            font=(UI_FONT, 13, "bold"), command=self.update_goop)

        # Search, filter and sort
        filter_row = ctk.CTkFrame(view, fg_color="transparent")
        filter_row.grid(row=1, column=0, sticky="w", pady=(0, 14))
        self.library_search = ctk.CTkEntry(
            filter_row,
            placeholder_text="Search your games…",
            width=280,
            height=34,
            fg_color=INPUT_BG,
            border_color=BORDER_COLOR,
        )
        self.library_search.pack(side="left")
        self.library_search.bind("<KeyRelease>", lambda e: self.refresh_library())
        saved = getattr(self, "_library_view_prefs", {})
        self.library_show_var = ctk.StringVar(value=saved.get("show", "All games"))
        self.library_sort_var = ctk.StringVar(value=saved.get("sort", "Recently played"))
        for var, values, width in (
            (self.library_show_var, self.LIBRARY_SHOW, 130),
            (self.library_sort_var, self.LIBRARY_SORT, 160),
        ):
            ctk.CTkOptionMenu(
                filter_row, variable=var, values=values, width=width, height=34, fg_color=INPUT_BG,
                button_color=SURFACE_2, command=lambda _v: (self.refresh_library(), self.save_config()),
            ).pack(side="left", padx=(10, 0))

        # Sync games: its own section, one button that scans every store
        sync = ctk.CTkFrame(view, fg_color=CARD_BG, corner_radius=12, border_width=1, border_color=CARD_BORDER)
        sync.grid(row=2, column=0, sticky="ew", pady=(0, 14))
        sync.grid_columnconfigure(1, weight=1)

        sync_sync_btn = ctk.CTkButton(
            sync,
            text="🔄  Sync games",
            width=160,
            height=38,
            fg_color=ACCENT,
            text_color=BLACK,
            hover_color=ACCENT_HOVER,
            font=(UI_FONT, 14, "bold"),
            command=self.sync_games,
        )
        sync_sync_btn.grid(row=0, column=0, padx=(14, 12), pady=12)

        self._sync_label = ctk.CTkLabel(
            sync,
            text="Goop syncs your Steam, Epic, GOG and itch.io games by itself: games you install show up, ones you uninstall go grey.",
            font=(UI_FONT, 12),
            text_color=TEXT_MUTED,
            anchor="w",
            justify="left",
            wraplength=520,
        )
        self._sync_label.grid(row=0, column=1, sticky="w")

        # Grid
        self.library_grid = ctk.CTkFrame(view, fg_color="transparent")
        self.library_grid.grid(row=3, column=0, sticky="nsew")
        # add="+": the scrollable frame keeps its own <Configure> handler for the scroll area.
        view.bind("<Configure>", self._library_resized, add="+")

        self._library_owned = _load_owned_cache()  # last known owned games, shown at once
        self.refresh_library()
        self._start_auto_sync()  # installed games in, uninstalled out, owned as grey tiles; every minute
        if any(g.get("steam_appid") and not g.get("install_dir") for g in self.library_games):
            self.after(3000, self._fill_steam_folders)

    def sync_games(self):
        """Sync right now, with a summary (Goop also syncs by itself, see _auto_sync)."""
        self._sync_last_scan = self._sync_last_owned = time.time()
        self.find_store_games(quiet=False)
        self._fetch_owned_games()

    def _uninstall_library_game(self, game):
        """Uninstall or remove a game from the library."""
        if game.get("epic_app") or game.get("gog_app"):
            kind = "epic" if game.get("epic_app") else "gog"
            self._store_uninstall({"app": game.get(kind + "_app"), "name": game["name"], "store": kind})
            return
        elif game.get("steam_appid"):
            if self._goop_dialog(
                "Uninstall?",
                f"Steam will ask to uninstall {game['name']}. When it is done, press Sync games.",
                ("Open Steam", "Cancel"),
                default=1,
            ) != 0:
                return
            command = library.build_command(
                {"run_with": "Steam", "steam_appid": game["steam_appid"]}
            )[0]
            command[-1] = f"steam://uninstall/{game['steam_appid']}"
            subprocess.Popen(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            self.log(
                f"🗑 Steam is uninstalling {game['name']}. Press Sync games once it is done."
            )
        else:
            if self._goop_dialog(
                "Remove game?",
                f"Remove {game['name']} from your library? Its files stay where they are.",
                ("Remove", "Cancel"),
                default=1,
            ) != 0:
                return
            if game in self.library_games:
                self.library_games.remove(game)
                self._save_library()
                self.refresh_library()
                self.switch_view(self.LIBRARY_VIEW)

    def _start_auto_sync(self):
        """Keep the Library in step with the stores without anyone pressing Sync."""
        # Startup gets the window focus at once: hold the first sync off until Goop has settled,
        # so opening Goop stays quick (the cached tiles are already showing).
        self._sync_last_scan = time.time() - 15  # _auto_sync waits 20 s between scans: none for 5 s
        self._sync_last_owned = 0.0
        self.bind("<FocusIn>", lambda e: self._auto_sync(owned_every=30), add="+")  # back from Steam etc.
        self.after(6000, self._auto_sync_tick)

    def _auto_sync_tick(self):
        """Periodic tick that triggers auto sync."""
        self._auto_sync()
        self.after(60000, self._auto_sync_tick)

    def _auto_sync(self, force=False, owned_every=300):
        """Synchronize installed and owned games, optionally forcing a refresh."""
        now = time.time()
        if not force and now - self._sync_last_scan < 20:
            return
        self._sync_last_scan = now
        self.find_store_games(quiet=True)

        if force or now - self._sync_last_owned > owned_every:
            self._sync_last_owned = now
            self._fetch_owned_games()
            self._check_game_updates()

        if getattr(self, "_sync_label", None) is not None and self._sync_label.winfo_exists():
            self._sync_label.configure(
                text=f"Goop syncs your Steam, Epic, GOG and itch.io games by itself (last {datetime.now():%H:%M}). "
                     f"Press Sync games to do it right now."
            )

    def _check_game_updates(self):
        if getattr(self, '_updates_checking', False):
            return
        self._updates_checking = True

        old = dict(getattr(self, '_game_updates', {}))
        old_store = getattr(self, '_game_update_store', {})  # app -> "epic"/"gog"

        def worker():
            updates, store_of = {}, {}
            checks = (("epic", stores.legendary_path, stores.epic_account, stores.epic_updates),
                      ("gog", stores.gogdl_path, stores.gog_account, stores.gog_updates))
            for store, tool, account, check in checks:
                if not tool():
                    continue
                try:
                    found = check() if account() else None  # no account: offline or logged out
                except Exception:
                    found = None
                if found is None:
                    # Offline or the tool failed: keep what this store said last time.
                    found = {app: v for app, v in old.items() if old_store.get(app) == store}
                # A game that couldn't be checked keeps its last answer.
                found = {app: (old.get(app) if v is None else v) for app, v in found.items()}
                found = {app: v for app, v in found.items() if v is not None}
                updates.update(found)
                store_of.update(dict.fromkeys(found, store))

            def ui():
                self._updates_checking = False
                old_updates = getattr(self, '_game_updates', {})
                new_keys = set(updates.keys()) - set(old_updates.keys())
                self._game_updates = updates
                self._game_update_store = store_of
                for g in getattr(self, 'library_games', []):
                    epic_app = g.get('epic_app')
                    gog_app = g.get('gog_app')
                    if epic_app in new_keys or gog_app in new_keys:
                        self.log(f"⬆ An update for {g['name']} is ready. Open its page to get it.")
                if updates != old_updates:
                    self._refresh_game_detail()

            self._ui_call(ui)

        threading.Thread(target=worker, daemon=True).start()

    def _fill_steam_folders(self):
        """Steam games added by Goop 2.0.0 lack their folder (Mods and Saves need it): look it up quietly."""
        def worker():
            folders = {f["appid"]: f["install_dir"] for f in library.scan_steam()}

            def apply():
                changed = False
                for game in self.library_games:
                    folder = folders.get(game.get("steam_appid"))
                    if folder and not game.get("install_dir"):
                        game["install_dir"], changed = folder, True
                if changed:
                    self._save_library()
            self._ui_call(apply)
        threading.Thread(target=worker, daemon=True).start()

    def _library_resized(self, event):
        # Real on-screen size: with Windows display scaling (125%, 150%) the cards and gaps grow.
        k = self.library_grid._get_widget_scaling()
        cols = max(1, int((event.width - 10) // (self.TILE_W * max(1.0, k) + 16 * k)))
        if cols != self._library_cols:
            self._library_cols = cols
            self.refresh_library()

    def _tile_key(self, kind, game):
        """Everything a card shows: a card whose key is unchanged is kept as it is, not rebuilt."""
        if kind == "builtin":
            return (kind, self.gta_launch, self._active_port_name(), self._gta_running())
        if kind == "game":
            running = bool(self._library_running and self._library_running[0] == game["id"])
            return (kind, json.dumps(game, sort_keys=True, default=str), running)
        if kind == "owned":
            return (kind, json.dumps(game, sort_keys=True, default=str),
                    self._store_job == game["app"], bool(self._store_job))
        return (kind,)

    def refresh_library(self):
        # Building a card takes ~10 ms, and this runs on every resize, search key and sync, so
        # cards whose game didn't change are kept and only moved; the rest are made again.
        old_tiles = getattr(self, "_library_tile_cache", {})
        kept_widgets = set(old_tiles.values())
        for child in self.library_grid.winfo_children():
            if child not in kept_widgets:
                child.destroy()

        cols = self._library_cols or 4
        # Equal columns that share the whole width, so leftover space spreads out between
        # the cards instead of piling up on the right.
        for column in range(max(cols, self.library_grid.grid_size()[0])):
            self.library_grid.grid_columnconfigure(column, weight=1 if column < cols else 0,
                                                   uniform="tile" if column < cols else "")
        query = self.library_search.get().strip().lower()

        show = self.library_show_var.get()
        tiles = []
        gta_shows = show in ("All games", "Steam" if self.gta_launch == "Steam" else "Other")
        if gta_shows and (not query or query in "gta vi grand theft auto"):
            tiles.append(("builtin", None))
        for g in library.filter_games(self.library_games, query, show, self.library_sort_var.get()):
            tiles.append(("game", g))
        if show in ("All games", "Epic", "GOG", "Steam"):  # owned on Epic/GOG/Steam but not installed: greyed tiles with Install
            have = set()  # the Epic launcher's ids look like ns:item:Fortnite, Legendary's like Fortnite
            for g in self.library_games:
                if g.get("epic_app"):
                    have.update((g["epic_app"], g["epic_app"].rsplit(":", 1)[-1], g["name"].casefold()))
                if g.get("gog_app"):
                    have.update((g["gog_app"], g["name"].casefold()))
                if g.get("steam_appid"):
                    have.update((str(g["steam_appid"]), g["name"].casefold()))
            for g in sorted(getattr(self, "_library_owned", []), key=lambda g: g["name"].casefold()):
                if show != "All games" and show.lower() != g.get("store", "epic"):
                    continue
                name = library.clean_name(g["name"])
                if not {g["app"], name.casefold()} & have and (not query or query in name.lower()):
                    tiles.append(("owned", dict(g, name=name)))
        if not query and show in ("All games", "Other"):
            tiles.append(("add", None))

        if not self.library_games:
            no_games_lbl = ctk.CTkLabel(
                self.library_grid,
                text="Click + to add a game. Goop brings in your Steam, Epic, GOG and itch.io games by itself.",
                font=(UI_FONT, 13),
                text_color=TEXT_MUTED,
            )
            no_games_lbl.grid(row=99, column=0, columnspan=cols, pady=18, sticky="w")
        elif not any(kind != "add" for kind, _ in tiles):
            ctk.CTkLabel(
                self.library_grid, text="No games match. Try another search or set the filter to All games.",
                font=(UI_FONT, 13), text_color=TEXT_MUTED,
            ).grid(row=99, column=0, columnspan=cols, pady=18, sticky="w")

        self._library_tiles = []
        new_cache = {}
        for index, (kind, game) in enumerate(tiles):
            key = self._tile_key(kind, game)
            tile = old_tiles.pop(key, None)
            if tile is None or not tile.winfo_exists():
                images_before = len(self._library_images)
                tile = self._make_tile(kind, game)
                tile._images = self._library_images[images_before:]  # its images live as long as it does
                del self._library_images[images_before:]
            new_cache[key] = tile
            tile.grid(
                row=index // cols,
                column=index % cols,
                padx=(0, 16),
                pady=(0, 18),
                sticky="ns",  # tiles in a row share one height
            )
            self._library_tiles.append(tile)
        for tile in old_tiles.values():  # cards no longer shown (or whose game changed)
            tile.destroy()
        self._library_tile_cache = new_cache

        self._load_library_covers()
        if hasattr(self, "_game_menus"):
            self.refresh_game_pickers()  # games may have been added, renamed or removed
        self._refresh_game_detail()

    def gta_edit_dialog(self):
        """Choose how GTA VI starts: through a port, or through Steam once it is out there."""
        frame = self._pad_open_overlay("Edit GTA VI")
        body = ctk.CTkFrame(frame, fg_color="transparent")
        body.grid(row=1, sticky="ew", padx=22)

        label = ctk.CTkLabel(body, text="Start GTA VI with", font=(UI_FONT, 13, "bold"), text_color=TEXT)
        label.pack(anchor="w")

        var = ctk.StringVar(value=self.gta_launch)
        seg_btn = ctk.CTkSegmentedButton(body, values=["Port", "Steam"], variable=var)
        seg_btn.pack(fill="x", pady=(6, 4))

        muted = ctk.CTkLabel(body,
                             text="Port: plays through LarpCity or VIctory-xmem, set up in Settings.\nSteam: starts GTA VI from your Steam library once it is installed there.",
                             font=(UI_FONT, 12),
                             text_color=TEXT_MUTED,
                             wraplength=420,
                             justify="left")
        muted.pack(anchor="w", pady=(4, 0))

        port_btn = ctk.CTkButton(body,
                                 text="Port settings…",
                                 fg_color="transparent",
                                 border_width=1,
                                 border_color=CARD_BORDER,
                                 text_color=TEXT,
                                 hover_color=HOVER_BG,
                                 height=34,
                                 command=lambda: answer.set("port"))
        port_btn.pack(anchor="w", pady=(6, 0))

        buttons_frame = ctk.CTkFrame(frame, fg_color="transparent")
        buttons_frame.grid(row=2, sticky="e", padx=22, pady=(14, 18))

        answer = tkinter.StringVar(value="")

        cancel_btn = ctk.CTkButton(buttons_frame,
                                   text="Cancel",
                                   fg_color="transparent",
                                   border_width=1,
                                   border_color=CARD_BORDER,
                                   text_color=TEXT,
                                   hover_color=HOVER_BG,
                                   width=96,
                                   height=36,
                                   command=lambda: answer.set("cancel"))
        cancel_btn.grid(row=0, column=0, padx=(0, 8))

        save_btn = ctk.CTkButton(buttons_frame,
                                 text="Save",
                                 fg_color=ACCENT,
                                 text_color=BLACK,
                                 hover_color=ACCENT_HOVER,
                                 width=96,
                                 height=36,
                                 command=lambda: answer.set("save"))
        save_btn.grid(row=0, column=1)

        frame.pad_cancel = lambda: answer.set("cancel")
        frame.pad_default = save_btn

        self._pad_start_overlay(frame)
        frame.wait_variable(answer)
        self._pad_close_overlay(frame)

        if answer.get() == "save":
            self.gta_launch = var.get()
            self.save_config()
            self.refresh_library()
            self.log(f"🎮 GTA VI now starts with {self.gta_launch}.")
        elif answer.get() == "port":
            self.switch_view("🧰 Setup", section="port")

    def play_gta(self):
        """Play GTA VI the way the player chose (Edit GTA VI): a port, or Steam."""
        if self.gta_launch != "Steam":
            self._hero_primary_action()
            return

        self.log("🔎 Looking for GTA VI in Steam…")

        def worker():
            appid = library.find_gta_steam_appid()
            self._ui_call(lambda: done(appid))

        def done(appid):
            if not appid:
                self.log("⚠️ GTA VI isn't installed in Steam yet. Install it there, or switch Edit GTA VI back to Port.")
                return
            command, env, _cwd, error = library.build_command(
                {"run_with": "Steam", "steam_appid": appid, "args": "", "env": ""}
            )
            if error:
                self.log("⚠️ " + error)
                return
            try:
                subprocess.Popen(command,
                                 stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL,
                                 start_new_session=True)
            except OSError as exc:
                self.log(f"❌ Couldn't start Steam: {exc}")
                return
            self.log("▶ Starting GTA VI through Steam.")

        thread = threading.Thread(target=worker, daemon=True)
        thread.start()

    def _gta_running(self):
        with self.operation_lock:
            token = self.active_operation
        return token is not None and token.get("kind") == "launch"

    def _active_port_name(self):
        name = self.preset_var.get() if hasattr(self, "preset_var") else "LarpCity"
        if name == "Custom URL":
            url = self.custom_url_entry.get().strip().rstrip("/") if hasattr(self, "custom_url_entry") else ""
            name = url.rsplit("/", 1)[-1].removesuffix(".git") or "Custom port"
        return name.replace(" (Linux)", "").replace(" (Windows)", "")

    def _toggle_game_flag(self, game, key):
        """Favorite/unfavorite or hide/unhide a game from its game page."""
        game[key] = not game.get(key)
        self._save_library()
        self.refresh_library()  # also redraws the game page

    def _show_shortcut_menu(self, game, button):
        """Shortcut ▾ on the game page: add or remove it on the desktop and in the app menu."""
        menu = tkinter.Menu(self, tearoff=0, bg=SURFACE_2, fg=TEXT,
                            activebackground=HOVER_BG, activeforeground=TEXT,
                            font=(UI_FONT, 12))
        paths = library.game_shortcut_paths(game)
        menu_name = "Start menu" if IS_WINDOWS else "app menu"
        for where, label in (("desktop", "desktop"), ("menu", menu_name)):
            text = f"Remove from {label}" if os.path.isfile(paths[where]) else f"Add to {label}"
            menu.add_command(label=text, command=lambda w=where: self._toggle_game_shortcut(game, w))
        try:
            menu.tk_popup(button.winfo_rootx(), button.winfo_rooty() + button.winfo_height())
        finally:
            menu.grab_release()

    def _toggle_game_shortcut(self, game, where):
        """Add or remove a desktop or app menu shortcut that starts this game through Goop."""
        path = library.game_shortcut_paths(game)[where]
        place = "desktop" if where == "desktop" else ("Start menu" if IS_WINDOWS else "app menu")
        if os.path.isfile(path):
            try:
                os.remove(path)
            except OSError as exc:
                self.log(f"❌ Couldn't remove the shortcut: {exc}")
                return
            self.log(f"🗑 Removed {game['name']} from the {place}.")
            return
        icon = game.get("cover") or ""
        if not os.path.isfile(icon):
            icon = goop_icon()
        if IS_WINDOWS:
            problem = create_windows_shortcut(path, windowless_python(),
                                              f"\"{GOOP_SCRIPT}\" --game {game['id']} --exit-on-close",
                                              APP_ROOT, icon,
                                              "game-" + library.safe_slug(game["name"]) + "-" + game["id"][:6] + ".ico")
            if problem:
                self.log(f"❌ Couldn't add the shortcut: {problem}")
                return
        else:
            try:
                library.write_game_desktop_entry(path, game, *goop_command(), DATA_ROOT, icon)
            except OSError as exc:
                self.log(f"❌ Couldn't add the shortcut: {exc}")
                return
        self.log(f"📌 Added {game['name']} to the {place}. It starts the game and closes Goop when you quit.")

    def _make_add_tile(self):
        frame = ctk.CTkFrame(
            self.library_grid,
            fg_color=CARD_BG,
            corner_radius=14,
            border_width=1,
            border_color=CARD_BORDER,
            width=self.TILE_W,
        )
        blank = tkinter.PhotoImage(width=self.TILE_W - 16, height=self.COVER_H)
        self._library_images.append(blank)
        cover = tkinter.Label(
            frame,
            bg=SURFACE_2,
            fg=TEXT_FAINT,
            width=self.TILE_W - 16,
            height=self.COVER_H,
            image=blank,
            compound="center",
            text="+",
            font=(UI_FONT, 64, "bold"),
            borderwidth=0,
            highlightthickness=0,
            cursor="hand2",
        )
        cover.grid(row=0, padx=8, pady=(8, 6))
        ctk.CTkLabel(
            frame,
            text="Add a game",
            font=(UI_FONT, 13, "bold"),
            text_color=TEXT,
            anchor="w",
            width=self.TILE_W - 20,
        ).grid(row=1, padx=10, sticky="w")
        ctk.CTkLabel(
            frame,
            text="Any program on this PC",
            font=(UI_FONT, 11),
            text_color=TEXT_FAINT,
            anchor="w",
        ).grid(row=2, padx=10, pady=(0, 10), sticky="w")
        cover.bind("<Button-1>", lambda e: self.add_game_dialog())
        frame.bind("<Button-1>", lambda e: self.add_game_dialog())
        frame.cover = cover
        frame.cover_path = ""
        data = self._plus_cover_png(self.TILE_W - 16, self.COVER_H)
        if data:
            self._apply_cover_results([(frame, data, None)])  # a picture, so it oozes goo on hover like covers
        return frame

    @staticmethod
    def _plus_cover_png(width, height):
        """A flat pixel '+' on the empty-cover color, as base64 PNG."""
        if Image is None:
            return None
        try:
            img = Image.new("RGB", (width, height), SURFACE_2)
            arm, half = width // 6, max(4, width // 24)
            cx, cy = width // 2, height // 2
            img.paste(TEXT_FAINT, (cx - arm, cy - half, cx + arm, cy + half))
            img.paste(TEXT_FAINT, (cx - half, cy - arm, cx + half, cy + arm))
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return base64.b64encode(buf.getvalue())
        except Exception:
            _note_error()
            return None

    def _make_tile(self, kind, game):
        if kind == "add":
            return self._make_add_tile()
        if kind == "owned":
            return self._make_owned_tile(game)
        frame = ctk.CTkFrame(
            self.library_grid,
            fg_color=CARD_BG,
            corner_radius=14,
            border_width=1,
            border_color=CARD_BORDER,
            width=self.TILE_W,
        )

        cover_text = "VI" if kind == "builtin" else game["name"][0].upper()
        blank = tkinter.PhotoImage(width=self.TILE_W - 16, height=self.COVER_H)
        self._library_images.append(blank)
        cover = tkinter.Label(
            frame,
            bg=SURFACE_2,
            fg=TEXT_FAINT,
            width=self.TILE_W - 16,
            height=self.COVER_H,
            image=blank,
            compound="center",
            text=cover_text,
            font=(UI_FONT, 40, "bold"),
            borderwidth=0,
            highlightthickness=0,
            cursor="hand2",
        )
        cover.grid(row=0, padx=8, pady=(8, 6))
        frame.cover = cover

        name_text = "GTA VI" if kind == "builtin" else ("★ " if game.get("favorite") else "") + game["name"]
        name_label = ctk.CTkLabel(
            frame,
            text=name_text,
            font=(UI_FONT, 13, "bold"),
            text_color=TEXT,
            anchor="w",
            justify="left",
            wraplength=self.TILE_W - 20,
            width=self.TILE_W - 20,
        )
        name_label.grid(row=1, sticky="ew", padx=10)

        if kind == "builtin":
            info_text = "Steam" if self.gta_launch == "Steam" else "Port: " + self._active_port_name()
        else:
            info_text = library.format_play_time(game["play_seconds"])
            if game["run_with"] in library.STORE_RUNS:
                info_text += " · " + game["run_with"]
        info_label = ctk.CTkLabel(
            frame,
            text=info_text,
            font=(UI_FONT, 11),
            text_color=TEXT_FAINT,
            anchor="w",
            width=self.TILE_W - 20,
        )
        info_label.grid(row=2, sticky="ew", padx=10)

        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=3, column=0, sticky="sew", padx=8, pady=(6, 10))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(3, weight=1)  # buttons sit at the bottom when a long name wraps

        if kind == "builtin":
            running = self._gta_running()
        else:
            running = (
                self._library_running
                and self._library_running[0] == game["id"]
            )
        if True:
            play_text = "Stop" if running else "Play"
            play_fg = SURFACE_2 if running else ACCENT
            play_text_color = TEXT if running else BLACK
            play_btn = ctk.CTkButton(
                btn_frame,
                text=play_text,
                width=self.TILE_W - 16 - 62,
                fg_color=play_fg,
                text_color=play_text_color,
                height=32,
                font=(UI_FONT, 12, "bold"),
                command=(lambda: self.stop_runner() if self._gta_running() else self.play_gta()) if kind == "builtin"
                else (lambda gid=game["id"]: self.play_library_game(gid)),
            )
            play_btn.grid(row=0, column=0, sticky="ew", padx=(0, 6))
            edit_btn = ctk.CTkButton(
                btn_frame,
                text="Edit",
                width=56,
                height=32,
                fg_color="transparent",
                border_width=1,
                border_color=CARD_BORDER,
                text_color=TEXT,
                hover_color=HOVER_BG,
                command=self.gta_edit_dialog if kind == "builtin" else (lambda g=game: self.add_game_dialog(g)),
            )
            edit_btn.grid(row=0, column=1, sticky="ew")

        if kind == "builtin":
            cover.bind("<Button-1>", lambda e: self._open_gta())
        else:
            cover.bind("<Button-1>", lambda e, gid=game["id"]: self.show_game_detail(gid))

        frame.cover_path = game["cover"] if kind == "game" else ""
        # Every tile oozes on hover: a plain backing until (or unless) its cover art loads.
        blank_cover = self._blank_cover_png()
        if blank_cover:
            self._bind_cover_hover(frame, blank_cover)
        return frame

    def _blank_cover_png(self):
        """The empty cover backing (SURFACE_2) as PNG data, made once."""
        if getattr(self, "_blank_cover_data", None) is None and Image is not None:
            buf = io.BytesIO()
            Image.new("RGB", (self.TILE_W - 16, self.COVER_H), SURFACE_2).save(buf, format="PNG")
            self._blank_cover_data = base64.b64encode(buf.getvalue())
        return getattr(self, "_blank_cover_data", None)

    def _make_owned_tile(self, game):
        frame = ctk.CTkFrame(
            self.library_grid,
            fg_color=CARD_BG,
            corner_radius=14,
            border_width=1,
            border_color=CARD_BORDER,
            width=self.TILE_W,
        )

        blank = tkinter.PhotoImage(width=self.TILE_W - 16, height=self.COVER_H)
        self._library_images.append(blank)
        cover = tkinter.Label(
            frame,
            bg=SURFACE_2,
            fg=TEXT_FAINT,
            width=self.TILE_W - 16,
            height=self.COVER_H,
            image=blank,
            compound="center",
            text=game["name"][0].upper(),
            font=(UI_FONT, 40, "bold"),
            borderwidth=0,
            highlightthickness=0,
        )
        cover.grid(row=0, padx=8, pady=(8, 6))
        frame.cover = cover

        name_lbl = ctk.CTkLabel(
            frame,
            text=game["name"],
            font=(UI_FONT, 13, "bold"),
            text_color=TEXT_MUTED,
            anchor="w",
            justify="left",
            wraplength=self.TILE_W - 20,
            width=self.TILE_W - 20,
        )
        name_lbl.grid(row=1, sticky="ew", padx=10)

        info_lbl = ctk.CTkLabel(
            frame,
            text={"gog": "GOG", "steam": "Steam"}.get(game.get("store"), "Epic") + " · not installed",
            font=(UI_FONT, 11),
            text_color=TEXT_FAINT,
            anchor="w",
            width=self.TILE_W - 20,
        )
        info_lbl.grid(row=2, sticky="ew", padx=10)

        btn_frame = ctk.CTkFrame(frame, fg_color="transparent")
        btn_frame.grid(row=3, column=0, sticky="sew", padx=8, pady=(6, 10))
        frame.grid_columnconfigure(0, weight=1)
        frame.grid_rowconfigure(3, weight=1)
        btn_frame.grid_columnconfigure(0, weight=1)

        if self._store_job == game["app"]:
            self._store_percent_lbl = ctk.CTkLabel(
                btn_frame,
                text=f"Installing… {self._store_percent}",
                font=(UI_FONT, 12),
                text_color=TEXT_MUTED,
                anchor="w",
            )
            self._store_percent_lbl.grid(row=0, column=0, sticky="ew")

            cancel_btn = ctk.CTkButton(
                btn_frame,
                text="Cancel",
                width=64,
                height=32,
                fg_color=SURFACE_2,
                text_color=TEXT,
                hover_color=HOVER_BG,
                command=lambda: setattr(self, "_store_cancel", True),
            )
            cancel_btn.grid(row=0, column=1)
        else:
            install_btn = ctk.CTkButton(
                btn_frame,
                text="⬇ Install",
                height=32,
                fg_color=ACCENT,
                text_color=BLACK,
                hover_color=ACCENT_HOVER,
                font=(UI_FONT, 12, "bold"),
                command=lambda g=game: self._store_install(g),
            )
            install_btn.grid(row=0, column=0, sticky="ew")
            if self._store_job:
                install_btn.configure(state="disabled")

        frame.cover_path = game.get("cover", "")
        frame.cover_grey = True
        return frame

    def _fetch_owned_games(self):
        if getattr(self, "_owned_fetching", False):
            return
        self._owned_fetching = True

        def worker():
            owned = None
            try:
                owned = []
                if stores.gogdl_path() and stores.gog_account():
                    for g in stores.gog_owned():
                        url = g.get("cover_url")
                        name = f"gogv-{library.safe_slug(g['name'])}-{library.safe_slug(g['app'])}"
                        owned.append(dict(g, store="gog", cover=library.download_cover(url, name) if url else ""))
                if stores.legendary_path() and stores.epic_account():
                    epic = [dict(g, store="epic") for g in stores.epic_owned()]
                    urls = library.epic_cover_urls()
                    owned += epic
                    for g in epic:
                        url = urls.get(g["app"])
                        if url:
                            slug = library.safe_slug(g["name"])
                            crc = zlib.crc32(g["app"].encode())
                            filename = f"epic-{slug}-{crc:08x}"
                            g["cover"] = library.download_cover(url, filename)
                        else:
                            g["cover"] = ""
                for g in library.steam_owned():
                    cover = library.steam_cover(g["app"]) or library.download_cover(
                        f"https://shared.cloudflare.steamstatic.com/store_item_assets/steam/apps/{g['app']}/library_600x900.jpg",
                        f"steam-{g['app']}")
                    owned.append(dict(g, store="steam", cover=cover))
            except Exception:
                _note_error()
                owned = None

            def done():
                self._owned_fetching = False
                if owned is not None:
                    _save_owned_cache(owned)
                    if owned != getattr(self, "_library_owned", None):
                        self._library_owned = owned
                        self.refresh_library()

            self._ui_call(done)

        t = threading.Thread(target=worker, daemon=True)
        t.start()

    def _gta_detail_game(self):
        """Return a dict with GTA VI game details for the library."""
        # Filter GTA sessions
        sessions = []
        if self.benchmark_history_items:
            for item in self.benchmark_history_items:
                game = item.get("game") or "gta"
                if game.lower() == "gta":
                    sessions.append(item)
        # Sort newest first
        sessions.sort(key=lambda x: x.get("started_at") or "", reverse=True)

        # Compute play_seconds
        play_seconds = 0
        for s in sessions:
            dur = s.get("duration_seconds")
            if isinstance(dur, (int, float)):
                play_seconds += int(dur)

        # Last played and FPS
        if sessions:
            last_session = sessions[0]
            last_played = last_session.get("started_at") or ""
            last_fps = last_session.get("benchmark_fps_average")
        else:
            last_played = ""
            last_fps = None

        # Play days per local date
        play_days = {}
        for s in sessions:
            dur = s.get("duration_seconds")
            if not isinstance(dur, (int, float)):
                continue
            started_at = s.get("started_at")
            if not started_at:
                continue
            try:
                dt = datetime.fromisoformat(str(started_at).replace("Z", "+00:00"))
                if dt.tzinfo:
                    dt = dt.astimezone()
                date_str = dt.strftime("%Y-%m-%d")
                play_days[date_str] = play_days.get(date_str, 0) + int(dur)
            except Exception:
                continue

        run_with = (
            "Steam" if self.gta_launch == "Steam" else f"Port: {self._active_port_name()}"
        )

        return {
            "id": self.GTA_ID,
            "name": "Grand Theft Auto VI",
            "cover": "",
            "added": 0,
            "favorite": False,
            "hidden": False,
            "run_with": run_with,
            "play_seconds": play_seconds,
            "last_played": last_played,
            "last_fps": last_fps,
            "play_days": play_days,
        }

    def _gta_detail_buttons(self, add_secondary):
        """Add GTA VI specific buttons to the game page."""
        add_secondary("Edit", self.gta_edit_dialog)
        if self.gta_launch != "Steam":
            port_update = getattr(self, "_port_update", None)
            if port_update:
                add_secondary(f"⬆ Update {port_update['port']}", self._play_port_update)
            add_secondary("Port settings", lambda: self.switch_view("🧰 Setup", section="port"))
            add_secondary("Port status", lambda: self.switch_view("🌐 Port Status"))
        add_secondary("Game settings", lambda: self.switch_view("🧰 Setup", section="game"))
        if IS_LINUX and self.gta_launch != "Steam":
            add_secondary("Shaders", self._play_shaders)
        add_secondary("Mods", lambda: self._detail_open(self.GTA_ID, "🧩 Mods"))
        add_secondary("Saves", lambda: self._detail_open(self.GTA_ID, "💾 Saves"))
        add_secondary("Fix problems", lambda: self._detail_open(self.GTA_ID, "🛠 Compatibility"))

    def show_game_detail(self, game_id):
        is_gta = game_id == self.GTA_ID  # GTA VI gets the same page, with its port things as buttons
        if is_gta:
            if not self.is_gta_active():
                self.switch_active_game(self.GTA_ID)
            if hasattr(self, "hero_play_btn"):
                self._refresh_dashboard_hero()  # works out the ready/setup status line
        game = self._gta_detail_game() if is_gta else library.find_game(self.library_games, game_id)
        if not game:
            self.switch_view(self.LIBRARY_VIEW)
            return
        self._detail_game_id = game_id

        # Create or reuse the detail view frame
        frame = self.views.get(self.DETAIL_VIEW)
        if not frame:
            frame = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent", corner_radius=0)
            self.views[self.DETAIL_VIEW] = frame
            frame.grid_columnconfigure(0, weight=1)
        else:
            for child in frame.winfo_children():
                child.destroy()

        # Back button
        back_btn = ctk.CTkButton(
            frame,
            text="‹  Library",
            fg_color="transparent",
            text_color=TEXT_MUTED,
            hover_color=HOVER_BG,
            width=100,
            height=30,
            anchor="w",
            command=lambda: self.switch_view(self.LIBRARY_VIEW)
        )
        back_btn.grid(row=0, column=0, sticky="w", pady=(0, 10))

        # Main content frame
        main_frame = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        main_frame.grid(row=1, column=0, sticky="ew")
        main_frame.grid_columnconfigure(1, weight=1)

        # Cover image
        self._detail_images = []
        cover_img = tkinter.PhotoImage(width=240, height=320)
        self._detail_images.append(cover_img)
        cover_lbl = tkinter.Label(
            main_frame,
            image=cover_img,
            text="VI" if is_gta else game["name"][0].upper(),
            bg=SURFACE_2,
            fg=TEXT_FAINT,
            compound="center",
            font=(UI_FONT, 56, "bold"),
            borderwidth=0,
            highlightthickness=0
        )
        cover_lbl.grid(row=0, column=0, padx=16, pady=16, sticky="n")

        if game.get("cover"):
            def worker():
                data = self._library_cover_png(game["cover"], 240, 320)
                if data:
                    def update():
                        if cover_lbl.winfo_exists():
                            img = tkinter.PhotoImage(data=data)
                            self._detail_images.append(img)
                            cover_lbl.configure(image=img, text="")
                    self._ui_call(update)
            threading.Thread(target=worker, daemon=True).start()

        # Info frame
        info_frame = ctk.CTkFrame(main_frame, fg_color="transparent")
        info_frame.grid(row=0, column=1, sticky="nsew", padx=(4, 16), pady=16)
        info_frame.grid_columnconfigure(0, weight=1)

        # Game name
        name_lbl = ctk.CTkLabel(
            info_frame,
            text=game["name"],
            font=(UI_FONT, 28, "bold"),
            text_color=TEXT,
            anchor="w",
            wraplength=520
        )
        name_lbl.grid(row=0, column=0, sticky="w")

        # Source line
        run_with = game.get("run_with", "")
        if run_with in library.STORE_RUNS:
            source_text = f"From {run_with}"
            if library.store_name(game) != run_with:
                source_text += f" · started by {library.store_name(game)}"
        else:
            source_text = f"Runs with {run_with}"
        source_color = TEXT_MUTED
        if is_gta and getattr(self, "_banner_text", None) and self._banner_text[1]:
            _title, source_text, source_color = self._banner_text  # e.g. "Ready  ·  LarpCity"
        source_lbl = ctk.CTkLabel(
            info_frame,
            text=source_text,
            font=(UI_FONT, 13),
            text_color=source_color,
            anchor="w"
        )
        source_lbl.grid(row=1, column=0, sticky="w", pady=(4, 8))

        # Stats grid
        stats = [
            ("PLAY TIME", library.format_play_time(game.get("play_seconds", 0))),
            ("LAST PLAYED", self._format_last_played(game.get("last_played", ""))),
            ("LAST AVERAGE", f"{game['last_fps']:.0f} FPS" if isinstance(game.get("last_fps"), (int, float)) else "—")
            if is_gta else ("ADDED", self._format_added(game.get("added", 0)))
        ]
        stats_frame = ctk.CTkFrame(info_frame, fg_color="transparent")
        stats_frame.grid(row=2, column=0, sticky="w", pady=(4, 0))
        for i, (label, value) in enumerate(stats):
            ctk.CTkLabel(stats_frame, text=label, font=(UI_FONT, 11), text_color=TEXT_FAINT,
                         anchor="w").grid(row=0, column=i, sticky="w", padx=(0, 32))
            ctk.CTkLabel(stats_frame, text=value, font=(UI_FONT, 15, "bold"), text_color=TEXT,
                         anchor="w").grid(row=1, column=i, sticky="w", padx=(0, 32))

        # Folder info
        folder = game.get("install_dir") or (os.path.dirname(game.get("exe", "")) if game.get("exe") else "")
        if folder:
            folder_lbl = ctk.CTkLabel(
                info_frame,
                text=f"Folder: {folder}",
                font=(UI_FONT, 11),
                text_color=TEXT_FAINT,
                anchor="w",
                wraplength=520
            )
            folder_lbl.grid(row=3, column=0, sticky="w", pady=(8, 0))

        # Button row
        btn_row = ctk.CTkFrame(info_frame, fg_color="transparent")
        btn_row.grid(row=4, column=0, pady=(18, 0), sticky="w")

        running = self._gta_running() if is_gta else (self._library_running and self._library_running[0] == game_id)
        play_text = "■  Stop" if running else "▶  Play"
        if is_gta and not running and hasattr(self, "hero_play_btn") and self.hero_play_btn.cget("text").endswith("Finish setup"):
            play_text = "Finish setup"
        play_btn = ctk.CTkButton(
            btn_row,
            text=play_text,
            fg_color=SURFACE_2 if running else ACCENT,
            text_color=TEXT if running else BLACK,
            hover_color=HOVER_BG if running else ACCENT_HOVER,
            width=150,
            height=44,
            font=(UI_FONT, 15, "bold"),
            command=(lambda: self.stop_runner() if self._gta_running() else self.play_gta()) if is_gta
            else (lambda: self.play_library_game(game_id))
        )
        play_btn.pack(side="left")
        self._detail_running = bool(running)

        def add_secondary(text, cmd):
            btn = ctk.CTkButton(
                btn_row,
                text=text,
                fg_color="transparent",
                border_width=1,
                border_color=CARD_BORDER,
                text_color=TEXT,
                hover_color=HOVER_BG,
                height=44,
                width=110,
                font=(UI_FONT, 13),
                command=cmd
            )
            btn.pack(side="left", padx=(8, 0))
            return btn

        upd_kind, upd_app = (("epic", game.get("epic_app")) if game.get("epic_source") == "legendary"
                             else ("gog", game.get("gog_app")) if game.get("gog_source") == "gogdl" else (None, None))
        if upd_app and (upd_app in getattr(self, "_game_updates", {}) or self._store_job == upd_app):
            busy = self._store_job == upd_app
            upd_btn = ctk.CTkButton(
                btn_row, text=f"Updating… {self._store_percent}" if busy else "⬆ Update",
                fg_color=SURFACE_2 if busy else ACCENT, text_color=TEXT if busy else BLACK,
                hover_color=HOVER_BG if busy else ACCENT_HOVER, height=44, width=150, font=(UI_FONT, 15, "bold"),
                state="disabled" if self._store_job else "normal",
                command=lambda: self._store_update(game, upd_kind, upd_app))
            upd_btn.pack(side="left", padx=(8, 0))
            if busy:
                self._store_percent_lbl = upd_btn
        if is_gta:
            self._gta_detail_buttons(add_secondary)
        else:
            add_secondary("Edit", lambda: self.add_game_dialog(game))
            add_secondary("★ Favorite" if game.get("favorite") else "☆ Favorite",
                          lambda: self._toggle_game_flag(game, "favorite"))
            add_secondary("Unhide" if game.get("hidden") else "Hide", lambda: self._toggle_game_flag(game, "hidden"))
            add_secondary("Mods", lambda: self._detail_open(game_id, "🧩 Mods"))
            add_secondary("Saves", lambda: self._detail_open(game_id, "💾 Saves"))
            add_secondary("Fix problems", lambda: self._detail_open(game_id, "🛠 Compatibility"))
            shortcut_btn = add_secondary("Shortcut ▾", lambda: self._show_shortcut_menu(game, shortcut_btn))
            store_game = game.get("epic_app") or game.get("gog_app") or game.get("steam_appid")
            add_secondary("🗑 Uninstall" if store_game else "🗑 Remove", lambda: self._uninstall_library_game(game))
        if folder and os.path.isdir(folder):
            def open_folder():
                err = open_path(folder)
                if err:
                    self.log("⚠️ " + err)
            add_secondary("Open folder", open_folder)

        # Play time: the last 30 days as 8-bit blocks
        days = library.play_time_days(game, 30)
        week = sum(s for _d, s in days[-7:])
        month = sum(s for _d, s in days)
        play_lbl = ctk.CTkLabel(
            frame,
            text=f"Play time  ·  this week {library.format_play_time(week) if week else 'none'}"
                 f"  ·  last 30 days {library.format_play_time(month) if month else 'none'}",
            font=(UI_FONT, 16, "bold"),
            text_color=TEXT,
            anchor="w"
        )
        play_lbl.grid(row=2, column=0, sticky="w", pady=(20, 8))
        play_card = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10)
        play_card.grid(row=3, column=0, sticky="ew")
        play_canvas = tkinter.Canvas(play_card, height=round(120 * play_card._get_widget_scaling()),
                                     bg=CARD_BG, highlightthickness=0)
        play_canvas.pack(fill="x", padx=10, pady=8)
        self._draw_play_chart(play_canvas, days)

        # Achievements: Steam keeps them in local files, no account key needed
        achievements = library.steam_achievements(game["steam_appid"]) if game.get("steam_appid") else None
        if achievements:
            got = sorted((a for a in achievements if a["unlocked"]), key=lambda a: -a["time"])
            ordered = got + [a for a in achievements if not a["unlocked"]]
            ach_lbl = ctk.CTkLabel(frame, text=f"Achievements  ·  {len(got)} of {len(achievements)}"
                                   f"  ({len(got) * 100 // len(achievements)}%)",
                                   font=(UI_FONT, 16, "bold"), text_color=TEXT, anchor="w")
            ach_lbl.grid(row=4, column=0, sticky="w", pady=(20, 8))
            ach_card = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10)
            ach_card.grid(row=5, column=0, sticky="ew")
            k = ach_card._get_widget_scaling()
            bar = tkinter.Canvas(ach_card, height=round(14 * k), bg=CARD_BG, highlightthickness=0)
            bar.pack(fill="x", padx=18, pady=(12, 2))

            def draw_bar(_e=None, n=40):
                bar.delete("all")
                w = bar.winfo_width()
                filled = round(n * len(got) / len(achievements))
                for b in range(n):
                    x0 = b * w / n
                    bar.create_rectangle(x0 + 1, 0, x0 + w / n - 1, bar.winfo_height(), outline="",
                                         fill=ACCENT if b < filled else _blend(CARD_BG, TEXT_FAINT, 0.25))
            bar.bind("<Configure>", draw_bar)
            ach_canvas = tkinter.Canvas(ach_card, bg=CARD_BG, highlightthickness=0)
            ach_canvas.pack(fill="x", padx=10, pady=(6, 8))
            ach_state = {"all": False}

            def show_achievements():
                self._draw_achievements(ach_canvas, ordered if ach_state["all"] else ordered[:5])
                ach_more.configure(text="Show fewer ‹" if ach_state["all"] else f"Show all {len(ordered)} ›")
            ach_more = ctk.CTkLabel(frame, text="", font=(UI_FONT, 12), text_color=TEXT_MUTED,
                                    anchor="e", cursor="hand2")
            ach_more.grid(row=4, column=0, sticky="e", pady=(20, 8))
            ach_more.bind("<Button-1>", lambda _e: (ach_state.update(all=not ach_state["all"]), show_achievements()))
            show_achievements()
            if len(ordered) <= 5:
                ach_more.grid_remove()

        # Recent sessions heading
        heading_lbl = ctk.CTkLabel(
            frame,
            text="Recent sessions",
            font=(UI_FONT, 16, "bold"),
            text_color=TEXT,
            anchor="w"
        )
        heading_lbl.grid(row=6, column=0, sticky="w", pady=(20, 8))
        perf_link = ctk.CTkLabel(frame, text="All in Performance ›", font=(UI_FONT, 12), text_color=TEXT_MUTED,
                                 anchor="e", cursor="hand2")
        perf_link.grid(row=6, column=0, sticky="e", pady=(20, 8))
        perf_link.bind("<Button-1>", lambda _e: self.open_session_in_performance(game_id))

        # Sessions list
        sessions = [i for i in (self.benchmark_history_items or []) if (i.get("game") or self.GTA_ID) == game_id]
        sessions.sort(key=lambda x: x.get("started_at", ""), reverse=True)
        sessions = sessions[:8]

        if sessions:
            for n, sess in enumerate(sessions):
                sess_frame = ctk.CTkFrame(frame, fg_color=CARD_BG, corner_radius=10, cursor="hand2")
                sess_frame.grid(row=7 + n, column=0, sticky="ew", pady=4)
                sess_frame.grid_columnconfigure(0, weight=1)

                try:
                    dt = datetime.fromisoformat(sess.get("started_at", ""))
                    date_str = f"{dt.day} {dt:%b %Y, %H:%M}"
                except Exception:
                    date_str = sess.get("started_at", "")

                date_lbl = ctk.CTkLabel(
                    sess_frame,
                    text=date_str,
                    font=(UI_FONT, 12),
                    text_color=TEXT,
                    anchor="w"
                )
                date_lbl.grid(row=0, column=0, sticky="w", padx=8, pady=4)

                duration = library.format_play_time(sess.get("duration_seconds") or 0)
                dur_lbl = ctk.CTkLabel(
                    sess_frame,
                    text=duration,
                    font=(UI_FONT, 12),
                    text_color=TEXT,
                    anchor="w"
                )
                dur_lbl.grid(row=0, column=1, sticky="w", padx=8, pady=4)

                fps = sess.get("benchmark_fps_average")
                fps_text = f"{int(fps)} FPS avg" if fps else ""
                fps_lbl = ctk.CTkLabel(
                    sess_frame,
                    text=fps_text,
                    font=(UI_FONT, 12),
                    text_color=TEXT,
                    anchor="w"
                )
                fps_lbl.grid(row=0, column=2, sticky="w", padx=8, pady=4)
                # Click a session to see its graph, stutters and tips on the Performance page.
                for w in (sess_frame, date_lbl, dur_lbl, fps_lbl):
                    w.bind("<Button-1>", lambda _e, p=sess.get("path"): self.open_session_in_performance(game_id, p))
        else:
            no_lbl = ctk.CTkLabel(
                frame,
                text="No sessions yet. Play the game and they show up here.",
                font=(UI_FONT, 12),
                text_color=TEXT_MUTED,
                anchor="w"
            )
            no_lbl.grid(row=7, column=0, sticky="w", pady=4)

        self.switch_view(self.DETAIL_VIEW)

    def _draw_achievements(self, canvas, items):
        k = getattr(canvas, "_get_widget_scaling", lambda: 1.0)()
        row_h = round(60 * k)
        icon = round(44 * k)
        canvas.configure(height=max(1, len(items)) * row_h)

        photos = {}
        canvas._ach_photos = photos

        def draw(event=None):
            canvas.delete("all")
            width = canvas.winfo_width()
            for i, item in enumerate(items):
                y = i * row_h
                if i > 0:
                    sep_color = _blend(CARD_BG, TEXT_FAINT, 0.25)
                    canvas.create_line(0, y, width, y, fill=sep_color)
                x_icon = 8 * k
                y_icon = y + (row_h - icon) / 2
                photo = photos.get(i)
                if photo:
                    canvas.create_image(x_icon, y_icon, anchor='nw', image=photo)
                else:
                    canvas.create_rectangle(x_icon, y_icon, x_icon + icon, y_icon + icon,
                                            fill=SURFACE_2, outline='')
                # Determine title and description
                if item.get("hidden") and not item.get("unlocked"):
                    title = "Hidden achievement"
                    desc = "Keep playing to find out."
                    unlocked = False
                else:
                    title = item.get("name", "")
                    desc = item.get("desc", "")
                    unlocked = item.get("unlocked", False)
                title_color = TEXT if unlocked else TEXT_MUTED
                canvas.create_text(x_icon + icon + 12 * k, y + 18 * k,
                                   text=title, font=_pixel_font((UI_FONT, -round(14 * k), "bold")),
                                   fill=title_color, anchor='w')
                desc_color = TEXT_MUTED if unlocked else TEXT_FAINT
                x_desc = x_icon + icon + 12 * k
                chars = max(10, int((width - x_desc - 130 * k) / (6 * k)))
                if len(desc) > chars:
                    desc = desc[:chars - 1] + "…"
                canvas.create_text(x_desc, y + 40 * k,
                                   text=desc, font=_pixel_font((UI_FONT, -round(12 * k))),
                                   fill=desc_color, anchor='w')
                x_right = width - 10 * k
                if unlocked:
                    if item.get("time"):
                        try:
                            import datetime
                            d = datetime.datetime.fromtimestamp(item["time"])
                            right_text = f"{d.day} {d:%b %Y}"
                        except Exception:
                            right_text = "Unlocked"
                    else:
                        right_text = "Unlocked"
                    right_color = TEXT_FAINT
                else:
                    right_text = "Locked"
                    right_color = TEXT_FAINT
                canvas.create_text(x_right, y + row_h / 2,
                                   text=right_text, font=_pixel_font((UI_FONT, -round(12 * k))),
                                   fill=right_color, anchor='e')

        canvas.bind("<Configure>", draw)
        draw()

        # Load icons in background
        import concurrent.futures
        from PIL import Image

        def worker(idx, item):
            try:
                if item.get("unlocked"):
                    url = item.get("icon", "")
                else:
                    url = item.get("icon_gray") or item.get("icon", "")
                if not url:
                    return None
                name = f"ach_{zlib.crc32(url.encode()):08x}"
                path = library.download_cover(url, name)
                if not path:
                    return None
                with Image.open(path) as im:
                    im = im.convert("RGBA").resize((icon, icon), Image.LANCZOS)
                    buf = io.BytesIO()
                    im.save(buf, format="PNG")
                    return (idx, base64.b64encode(buf.getvalue()).decode())
            except Exception:
                return None

        def apply(batch):
            try:
                if not canvas.winfo_exists():
                    return
                for idx, data in batch:
                    photos[idx] = tkinter.PhotoImage(data=data, master=canvas)
                draw()
            except Exception:
                pass

        def load_all():
            batch = []
            with concurrent.futures.ThreadPoolExecutor(max_workers=6) as executor:
                futures = [executor.submit(worker, i, item) for i, item in enumerate(items)
                           if not (item.get("hidden") and not item.get("unlocked"))]
                for fut in concurrent.futures.as_completed(futures):
                    result = fut.result()
                    if result:
                        batch.append(result)
                        if len(batch) >= 12:
                            self._ui_call(lambda b=batch: apply(b))
                            batch = []
            if batch:
                self._ui_call(lambda b=batch: apply(b))

        threading.Thread(target=load_all, daemon=True).start()

    def _draw_play_chart(self, canvas, days):
        def draw(event=None):
            canvas.delete('all')
            width, height = canvas.winfo_width(), canvas.winfo_height()
            if width < 120:
                return
            k = getattr(canvas, '_get_widget_scaling', lambda: 1.0)()
            font = _pixel_font((MONO_FONT, 10))

            left, right = 8 * k, width - 8 * k
            top, bottom = 22 * k, height - 20 * k
            col_w = (right - left) / len(days)

            # peak seconds for scaling
            secs_list = [secs for _, secs in days]
            peak = max(max(secs_list), 3600)

            step = max(5, round(6 * k))

            # draw bars
            for i, (d, secs) in enumerate(days):
                x0 = left + i * col_w + 1
                x1 = x0 + col_w - 2
                if secs > 0:
                    blocks = round((bottom - top) * secs / peak / step)
                    if blocks < 1:
                        blocks = 1
                    color = TEXT if i == len(days) - 1 else ACCENT
                    for b in range(blocks):
                        shade = _blend(CARD_BG, color,
                                       0.3 + 0.7 * (b + 1) / blocks)
                        y1 = bottom - b * step
                        canvas.create_rectangle(
                            x0, y1 - step + 1, x1, y1,
                            fill=shade, outline='')
                else:
                    # 1px line at bottom
                    canvas.create_line(
                        x0, bottom, x1, bottom,
                        fill=_blend(CARD_BG, TEXT_FAINT, 0.35), width=1)

            # x labels
            label_y = height - 9 * k
            for i, (d, _) in enumerate(days):
                if (len(days) - 1 - i) % 7 == 0:
                    if i == len(days) - 1:
                        txt = 'today'
                        anchor = 'e'
                    else:
                        txt = f'{d.day} {d:%b}'
                        anchor = 'center'
                    canvas.create_text(
                        right if anchor == 'e' else left + i * col_w + col_w / 2,
                        label_y,
                        text=txt,
                        fill=TEXT_FAINT,
                        font=font,
                        anchor=anchor)

            # default hover text
            canvas.create_text(
                left, 10 * k,
                text='Hover a day',
                fill=TEXT_FAINT,
                font=font,
                anchor='w',
                tags='default')

            def on_motion(e):
                # find column under cursor
                x = e.x
                if x < left or x > right:
                    return
                idx = int((x - left) / col_w)
                if idx < 0 or idx >= len(days):
                    return
                d, secs = days[idx]
                canvas.itemconfigure('default', state='hidden')
                hover_text = f'{d:%a} {d.day} {d:%b} · '
                hover_text += library.format_play_time(secs) if secs else 'not played'
                canvas.delete('hover')
                canvas.create_text(
                    left, 10 * k,
                    text=hover_text,
                    fill=TEXT,
                    font=font,
                    anchor='w',
                    tags='hover')

            def on_leave(e):
                canvas.delete('hover')
                canvas.itemconfigure('default', state='normal')

            canvas.bind('<Motion>', on_motion)
            canvas.bind('<Leave>', on_leave)

        canvas.bind('<Configure>', draw)
        draw()

    def _refresh_game_detail(self):
        if getattr(self, "_current_view", None) == self.DETAIL_VIEW and getattr(self, "_detail_game_id", None):
            if self._detail_game_id == self.GTA_ID or library.find_game(self.library_games, self._detail_game_id):
                self.show_game_detail(self._detail_game_id)
            else:
                self.switch_view(self.LIBRARY_VIEW)

    @staticmethod
    def _format_last_played(iso_str):
        if not iso_str:
            return "Never"
        try:
            dt = datetime.fromisoformat(iso_str)
            return f"{dt.day} {dt:%b %Y}"
        except Exception:
            return "Never"

    @staticmethod
    def _format_added(ts):
        try:
            dt = datetime.fromtimestamp(ts)
            return f"{dt.day} {dt:%b %Y}"
        except Exception:
            return "—"

    def _detail_open(self, game_id, view):
        """Open Mods, Saves or Fix problems for this game."""
        self.switch_active_game(game_id)
        self.switch_view(view)

    def show_library_update(self):
        """Put the Update Goop button in the Library header (a newer Goop is out)."""
        if not self.library_update_btn.winfo_ismapped():
            self.library_update_btn.pack(side="left")

    def _open_gta(self):
        """GTA VI's game page is its port page; until a port is set up, open Setup instead."""
        if self.setup_complete or self.gta_launch == "Steam":
            self.show_game_detail(self.GTA_ID)
        else:
            self.switch_view("🧰 Setup", section="game")

    @staticmethod
    def _library_cover_png(path, width, height):
        if Image is None or not path or not os.path.isfile(path):
            return None
        try:
            with Image.open(path) as img:
                img = img.convert("RGB")
                w, h = img.size
                ratio = max(width / w, height / h)
                new_w, new_h = int(w * ratio), int(h * ratio)
                img = img.resize((new_w, new_h), Image.LANCZOS)
                left = (new_w - width) // 2
                top = (new_h - height) // 2
                img = img.crop((left, top, left + width, top + height))
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                return base64.b64encode(buf.getvalue())
        except Exception:
            _note_error()
            return None

    @staticmethod
    def _grey_cover(data):
        """Washed-out grey version of a cover (for games that aren't installed)."""
        try:
            img = Image.open(io.BytesIO(base64.b64decode(data))).convert("L").convert("RGB")
            img = Image.blend(img, Image.new("RGB", img.size, SURFACE_2), 0.45)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return base64.b64encode(buf.getvalue())
        except Exception:
            _note_error()
            return data

    def _load_library_covers(self):
        """Resize cover art in the background (a big JPEG takes a moment), then show it."""
        tasks = [(frame, frame.cover_path) for frame in getattr(self, "_library_tiles", [])
                 if getattr(frame, "cover_path", "")]
        if not tasks:
            return

        def worker():
            results = []
            for frame, path in tasks:
                try:
                    key = (path, os.path.getmtime(path))
                except OSError:
                    continue
                if getattr(frame, "_cover_key", None) == key:
                    continue  # a kept card already shows this cover
                data = self._library_covers.get(key)
                if data is None:
                    data = self._library_cover_png(path, self.TILE_W - 16, self.COVER_H)
                    self._library_covers[key] = data
                if data and getattr(frame, "cover_grey", False):
                    data = self._grey_cover(data)
                if data:
                    results.append((frame, data, key))
            self._ui_call(lambda: self._apply_cover_results(results))

        threading.Thread(target=worker, daemon=True).start()

    def _bind_cover_hover(self, frame, data):
        frame._cover_data = data
        frame._cover_frames = None
        if getattr(frame, "_cover_bound", False):
            return  # already oozing; just swap in the new art
        frame._cover_bound = True
        frame._cover_step = 0
        frame._cover_target = 0
        frame._cover_job = None

        def _on_enter(event):
            # Every hover drips a fresh pattern: the old drips snap back in and new ones run out.
            frame._cover_seed = random.getrandbits(32)
            frame._cover_frames = None
            frame._cover_step = 0
            frame._cover_target = 10  # cover_goo_frames' last step
            if frame._cover_job is None:
                self._animate_cover(frame)

        def _on_leave(event):
            frame._cover_target = 0
            if frame._cover_job is None:
                self._animate_cover(frame)

        frame.cover.bind("<Enter>", _on_enter, add="+")
        frame.cover.bind("<Leave>", _on_leave, add="+")

    def _animate_cover(self, frame):
        if frame._cover_frames is None:
            try:
                img = Image.open(io.BytesIO(base64.b64decode(frame._cover_data))).convert("RGB")
                frames = cover_goo_frames(img, ACCENT, seed=getattr(frame, "_cover_seed", 0))
                photo_frames = []
                for f in frames:
                    buf = io.BytesIO()
                    f.save(buf, format="PNG")
                    photo_frames.append(tkinter.PhotoImage(data=base64.b64encode(buf.getvalue())))
                frame._cover_frames = photo_frames
            except Exception:
                _note_error()
                return

        frame._cover_job = None
        if not frame.winfo_exists():
            return

        if frame._cover_step < frame._cover_target:
            frame._cover_step += 1
        elif frame._cover_step > frame._cover_target:
            frame._cover_step -= 1

        frame.cover.configure(image=frame._cover_frames[frame._cover_step])

        if frame._cover_step != frame._cover_target:
            frame._cover_job = frame.after(30, self._animate_cover, frame)

    def _apply_cover_results(self, results):
        for frame, data, key in results:
            if frame.winfo_exists():  # the grid may have been redrawn meanwhile
                img = tkinter.PhotoImage(data=data)
                frame._cover_image = img  # kept with the card (Tk drops an image nothing holds)
                frame._cover_key = key
                frame.cover.configure(image=img, text="")
                self._bind_cover_hover(frame, data)

    def play_library_game(self, game_id):
        game = library.find_game(self.library_games, game_id)
        if game is None:
            return

        if self._library_running and self._library_running[0] == game_id:
            self._request_operation_stop(self._library_running[1], announce=True)
            return

        self.switch_active_game(game_id)  # Saves (auto backups) and Mods follow the game being played
        cloud_folder = self._save_dir()
        self._cloud_pull_before_play(game["name"], cloud_folder)
        command, env_updates, cwd, error = library.build_command(game)
        if error:
            self._goop_dialog(
                f"Can't start {game['name']}",
                error,
                ("OK",),
            )
            return

        if game["run_with"] in library.STORE_RUNS:
            try:
                from goop_app.stores import start_with_login
                if "WINEPREFIX" in env_updates:
                    os.makedirs(env_updates["WINEPREFIX"], exist_ok=True)
                start_with_login(command, {**os.environ, **env_updates})
            except OSError as exc:
                self._goop_dialog(
                    f"Can't start {game['name']}",
                    str(exc),
                    ("OK",),
                )
                return
            game["last_played"] = datetime.now().isoformat(timespec="seconds")
            self._save_library()
            self.log(f"🚀 Asked {library.store_name(game)} to start {game['name']}.")
            self.refresh_library()
            return

        token = self._begin_operation("launch")
        if token is None:
            self._goop_dialog(
                "Something is already running",
                "Stop the game or task that's running first.",
                ("OK",),
            )
            return

        env = os.environ.copy()
        env.update(env_updates)
        if "WINEPREFIX" in env_updates:
            try:
                os.makedirs(env_updates["WINEPREFIX"], exist_ok=True)
            except OSError as exc:
                self.log(f"❌ Couldn't create the game's Proton folder: {exc}")
                self._finish_operation(token)
                return
        extras = self._library_launch_extras(command, env)
        if extras is None:
            self._finish_operation(token)
            return
        command, boost, csv_dir = extras
        shader_env = self._apply_library_shader_cache(game, env)
        if shader_env:
            self.log("🧱 Shader cache: " + ("reusing the shaders Steam already built" if "_steam" in shader_env else "dedicated cache for this game"))
        token["backup_dir"] = self.SAVE_BACKUP_DIR
        save_folder = self._save_dir() if self.auto_backup_var.get() else None

        self._start_performance_session(
            game["exe"],
            game["exe"],
            launch_configuration={
                "launch_mode": game["run_with"],
                "runner_entry": os.path.basename(game["exe"]),
                "gamemode_requested": boost,
                "mangohud_requested": csv_dir is not None,
                "mangohud_csv_dir": csv_dir,
            },
        )
        with self.perf_lock:
            if self.perf_session:
                self.perf_session["port"] = game["name"]
                self.perf_session["game"] = game["id"]

        self._library_running = (game_id, token)
        self.refresh_library()
        self.log(f"🚀 Starting {game['name']} ({game['run_with']})…")

        if self.minimize_var.get():
            self.after(6000, lambda: self._minimize_for_game(token))

        def worker():
            if save_folder:
                try:
                    backup = self.backup_saves("auto", save_folder, backup_dir=token["backup_dir"])
                    if backup:
                        self.log(f"💾 Saves backed up before launch: {os.path.basename(backup)}")
                except Exception as exc:
                    self.log(f"⚠️ Automatic save backup skipped: {exc}")
                threading.Thread(target=self._backup_while_playing, args=(token, save_folder), daemon=True).start()
            recorder = None
            if csv_dir and IS_WINDOWS:
                recorder = self._start_presentmon(token, csv_dir, {os.path.basename(game["exe"])})
            priority_stop = threading.Event()
            if boost and IS_WINDOWS:
                threading.Thread(target=self._keep_game_high_priority, args=(token, priority_stop), daemon=True).start()
            started = time.monotonic()
            try:
                try:
                    code = self._run_tracked_command(token, command, cwd=cwd, env=env)
                finally:
                    priority_stop.set()
                    self._stop_presentmon(recorder)
                if code == 0:
                    self.log(f"⏹ {game['name']} closed.")
                else:
                    self.log(
                        f"⏹ {game['name']} closed with exit code {code}."
                    )
                    if not token["cancel_requested"]:
                        self._log_auto_diagnosis(self.last_command_tail, game["name"])
            except Exception as exc:
                token["failed"] = True
                self.log(f"❌ Couldn't start {game['name']}: {exc}")
            finally:
                library.add_play_time(game, time.time() - (time.monotonic() - started), time.time())
                game["last_played"] = datetime.now().isoformat(timespec="seconds")
                self._cloud_push_after_play(game["name"], cloud_folder)
                self._finish_operation(token)
                self._ui_call(lambda: self._library_game_closed(token))

        threading.Thread(target=worker, daemon=True).start()

    def _library_launch_extras(self, command, env):
        """The Settings → Playing options that suit any game: GameMode (high priority on Windows) and
        frame recording with MangoHud (PresentMon on Windows). Returns (command, boost, csv folder),
        or None after logging why the launch can't go ahead."""
        boost = bool(self.gamemode_var.get())
        if boost and IS_LINUX:
            gamemoderun = shutil.which("gamemoderun")
            if not gamemoderun:
                self.log("❌ GameMode is on but isn't installed. Install GameMode or turn it off in Settings → Playing.")
                return None
            command = [gamemoderun, *command]
        csv_dir = None
        if self.mangohud_var.get():
            if IS_LINUX and not shutil.which("mangohud"):
                self.log("❌ FPS recording (MangoHud) is on but isn't installed. Install MangoHud or turn it off in Settings → Playing.")
                return None
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "_" + uuid.uuid4().hex[:8]
            session_root = os.path.join(DATA_ROOT, "performance", "mangohud", stamp)
            csv_dir = os.path.join(session_root, "csv")
            try:
                os.makedirs(csv_dir, mode=0o700)
                if not IS_WINDOWS:
                    config = os.path.join(session_root, "MangoHud.conf")
                    with open(config, "x", encoding="utf-8") as handle:
                        handle.write(self._build_mangohud_config(csv_dir))
                    env["MANGOHUD"] = "1"
                    env["MANGOHUD_CONFIGFILE"] = config
            except OSError as exc:
                self.log(f"❌ Couldn't prepare the FPS recording folder: {exc}")
                return None
        return command, boost, csv_dir

    def _library_game_closed(self, token):
        if self._library_running and self._library_running[1] is token:
            self._library_running = None
        self._save_library()
        self.refresh_library()
        self._big_refresh()
        self._restore_after_game(token)

    def _save_library(self):
        try:
            library.save_library(self.library_games)
        except OSError as exc:
            self.log(f"⚠️ Couldn't save your library: {exc}")

    def add_game_dialog(self, game=None):
        """Add a game to the library, or change or remove one (game given)."""
        editing = game is not None
        frame = self._pad_open_overlay("Edit game" if editing else "Add a game")
        body = ctk.CTkFrame(frame, fg_color="transparent")
        body.grid(row=1, sticky="ew", padx=22)
        body.grid_columnconfigure(1, weight=1)

        def add_row(label_text, widget):
            nonlocal row
            lbl = ctk.CTkLabel(body, text=label_text, font=(UI_FONT, 13),
                               text_color=TEXT_MUTED, anchor="w")
            lbl.grid(row=row, column=0, sticky="w", padx=(0, 12), pady=5)
            widget.grid(row=row, column=1, sticky="ew", pady=5)
            row += 1
            return lbl

        row = 0
        name_entry = ctk.CTkEntry(body, width=380, height=34,
                                  fg_color=INPUT_BG, border_color=BORDER_COLOR)
        if editing:
            name_entry.insert(0, game["name"])
        add_row("Name", name_entry)

        program_frame = ctk.CTkFrame(body, fg_color="transparent")
        program_entry = ctk.CTkEntry(program_frame, width=380, height=34,
                                     fg_color=INPUT_BG, border_color=BORDER_COLOR)
        program_entry.pack(side="left", fill="x", expand=True)
        if editing:
            program_entry.insert(0, game.get("exe", ""))
        def browse_program():
            path = filedialog.askopenfilename(title="Choose the game's program")
            if path:
                program_entry.delete(0, "end")
                program_entry.insert(0, path)
                if not name_entry.get():
                    name_entry.insert(0, os.path.splitext(os.path.basename(path))[0])
                if not editing:
                    run_var.set(library.guess_run_with(path))
                    update_proton_row()
        browse_button = ctk.CTkButton(program_frame, text="Browse", width=80, height=34,
                                      fg_color=SURFACE_2, text_color=TEXT,
                                      hover_color=HOVER_BG, command=browse_program)
        browse_button.pack(side="right", padx=(8, 0))
        program_label = add_row("Program", program_frame)

        run_var = ctk.StringVar(value=game["run_with"] if editing else "Native")
        run_options = ["Native", "Proton", "Wine"]
        if editing and game["run_with"] in library.STORE_RUNS:
            run_options.insert(0, game["run_with"])
        run_menu = ctk.CTkOptionMenu(body, variable=run_var, values=run_options,
                                     fg_color=INPUT_BG, button_color=SURFACE_2,
                                     button_hover_color=HOVER_BG, text_color=TEXT,
                                     command=lambda _v: update_proton_row())
        add_row("Run with", run_menu)

        protons = library.proton_versions()
        proton_labels = ["Newest (automatic)"] + [label for label, _ in protons]
        proton_var = ctk.StringVar()
        if editing:
            proton_path = game.get("proton", "")
            proton_label = next((label for label, path in protons if path == proton_path), "Newest (automatic)")
            proton_var.set(proton_label)
        else:
            proton_var.set("Newest (automatic)")
        proton_menu = ctk.CTkOptionMenu(body, variable=proton_var, values=proton_labels,
                                        fg_color=INPUT_BG, button_color=SURFACE_2,
                                        button_hover_color=HOVER_BG, text_color=TEXT)
        proton_label_widget = ctk.CTkLabel(body, text="Proton version", font=(UI_FONT, 13),
                                          text_color=TEXT_MUTED, anchor="w")
        proton_row = row  # kept free for the Proton picker, shown only when Run with is Proton
        row += 1

        def update_proton_row():
            for widget in (program_label, program_frame):
                widget.grid_remove() if run_var.get() in library.STORE_RUNS else widget.grid()
            if run_var.get() == "Proton":
                proton_label_widget.grid(row=proton_row, column=0, sticky="w", padx=(0, 12), pady=5)
                proton_menu.grid(row=proton_row, column=1, sticky="ew", pady=5)
            else:
                proton_label_widget.grid_remove()
                proton_menu.grid_remove()

        args_entry = ctk.CTkEntry(body, width=380, height=34,
                                  placeholder_text="Extra options passed to the game (optional)",
                                  fg_color=INPUT_BG, border_color=BORDER_COLOR)
        if editing:
            args_entry.insert(0, game.get("args", ""))
        add_row("Launch options", args_entry)

        env_textbox = ctk.CTkTextbox(body, height=60, fg_color=INPUT_BG, border_width=1, border_color=BORDER_COLOR)
        if editing and game.get("env"):
            env_textbox.insert("1.0", game["env"])
        add_row("Environment", env_textbox)

        env_caption = ctk.CTkLabel(body, text="One NAME=value per line (optional).",
                                   font=(UI_FONT, 11), text_color=TEXT_FAINT, anchor="w")
        env_caption.grid(row=row, column=1, sticky="w", pady=(0, 8))
        row += 1

        cover_var = tkinter.StringVar(value=game.get("cover", "") if editing else "")
        cover_frame = ctk.CTkFrame(body, fg_color="transparent")
        initial_text = os.path.basename(cover_var.get()) if cover_var.get() else "No cover yet"
        cover_status = ctk.CTkLabel(cover_frame, text=initial_text, font=(UI_FONT, 12),
                                    text_color=TEXT_MUTED, anchor="w")
        cover_status.pack(side="left", fill="x", expand=True)

        def choose_image():
            path = filedialog.askopenfilename(title="Choose a cover image",
                                              filetypes=[("Images", "*.png *.jpg *.jpeg *.webp *.gif *.bmp"),
                                                         ("All files", "*")])
            if path:
                new = library.import_cover(path, game["id"] if editing else "new_" + str(int(time.time())))
                if new:
                    cover_var.set(new)
                    cover_status.configure(text=os.path.basename(new))
                else:
                    cover_status.configure(text="That file can't be used as a cover.")

        choose_btn = ctk.CTkButton(cover_frame, text="Choose image", command=choose_image,
                                   width=110, height=34, fg_color=SURFACE_2,
                                   text_color=TEXT, hover_color=HOVER_BG)
        choose_btn.pack(side="right", padx=(8, 0))

        def find_online():
            name = name_entry.get().strip()
            if not name:
                cover_status.configure(text="Type the game's name first.")
                return
            find_btn.configure(state="disabled")
            cover_status.configure(text="Looking for a cover…")

            def worker():
                path = library.find_cover_online(name)
                def ui_callback():
                    if not cover_frame.winfo_exists():
                        return
                    find_btn.configure(state="normal")
                    if path:
                        cover_var.set(path)
                        cover_status.configure(text="Found: " + os.path.basename(path))
                    else:
                        cover_status.configure(text="No cover found online for that name.")
                self._ui_call(ui_callback)

            threading.Thread(target=worker, daemon=True).start()

        find_btn = ctk.CTkButton(cover_frame, text="Find online", command=find_online,
                                 width=110, height=34, fg_color=SURFACE_2,
                                 text_color=TEXT, hover_color=HOVER_BG)
        find_btn.pack(side="right", padx=(8, 0))

        add_row("Cover", cover_frame)
        if editing and game["run_with"] not in library.STORE_RUNS:
            options = f"--game {game['id']} --exit-on-close"
            shortcut_frame = ctk.CTkFrame(body, fg_color="transparent")
            label = ctk.CTkLabel(
                shortcut_frame,
                text=options,
                font=(MONO_FONT, 12),
                text_color=TEXT,
                anchor="w",
            )
            label.pack(side="left", fill="x", expand=True)
            copy_btn = ctk.CTkButton(
                shortcut_frame,
                text="Copy",
                width=70,
                height=30,
                fg_color=SURFACE_2,
                text_color=TEXT,
                hover_color=HOVER_BG,
                command=lambda: (
                    self.clipboard_clear(),
                    self.clipboard_append(options),
                    self.log(
                        f"📋 Copied the Steam launch options for {game['name']}. "
                        "Paste them into the Launch Options of a Goop shortcut in Steam."
                    ),
                ),
            )
            copy_btn.pack(side="right", padx=(8, 0))
            add_row("Steam shortcut", shortcut_frame)
            caption = ctk.CTkLabel(
                body,
                text="Paste into a Goop shortcut's Launch Options in Steam to start this game from Steam.",
                font=(UI_FONT, 11),
                text_color=TEXT_FAINT,
                anchor="w",
            )
            caption.grid(row=row, column=1, sticky="w", pady=(0, 8))
            row += 1

        buttons_frame = ctk.CTkFrame(frame, fg_color="transparent")
        buttons_frame.grid(row=2, sticky="ew", padx=18, pady=(8, 18))
        buttons_frame.grid_columnconfigure(0, weight=1)

        answer = tkinter.StringVar(value="")

        if editing:
            remove_btn = ctk.CTkButton(buttons_frame, text="Remove", width=96, height=36,
                                       fg_color="transparent", text_color="#FF5C6C",
                                       hover_color=HOVER_BG, border_width=1,
                                       border_color=CARD_BORDER, command=lambda: answer.set("remove"))
            remove_btn.grid(row=0, column=0, sticky="w")
        save_btn = ctk.CTkButton(buttons_frame, text="Save", width=96, height=36,
                                 fg_color=ACCENT, text_color=BLACK,
                                 hover_color=ACCENT_HOVER, command=lambda: answer.set("save"))
        save_btn.grid(row=0, column=2, sticky="e")
        cancel_btn = ctk.CTkButton(buttons_frame, text="Cancel", width=96, height=36,
                                   fg_color="transparent", text_color=TEXT,
                                   border_width=1, border_color=CARD_BORDER,
                                   hover_color=HOVER_BG, command=lambda: answer.set("cancel"))
        cancel_btn.grid(row=0, column=1, sticky="e", padx=(0, 8))

        frame.pad_cancel = lambda: answer.set("cancel")
        frame.pad_default = save_btn

        update_proton_row()
        self._pad_start_overlay(frame)
        name_entry.focus_set()

        error_label = None
        while True:
            self.wait_variable(answer)
            a = answer.get()
            if a == "cancel":
                self._pad_close_overlay(frame)
                return
            if a == "remove":
                self._pad_close_overlay(frame)
                if self._goop_dialog("Remove game?",
                                     f"Remove {game['name']} from your library? Its files stay where they are.",
                                     ("Remove", "Cancel"), default=1) == 0:
                    self.library_games.remove(game)
                    self._save_library()
                    self.refresh_library()
                return
            if a == "save":
                name = name_entry.get().strip()
                exe = os.path.expanduser(program_entry.get().strip())
                run_with = run_var.get()
                problem = ("Give the game a name." if not name else
                           "Choose the game's program with Browse." if run_with not in library.STORE_RUNS and not os.path.isfile(exe) else "")
                if problem:
                    if error_label is None:
                        error_label = ctk.CTkLabel(frame, text="", text_color="#FF5C6C", font=(UI_FONT, 12), anchor="w")
                        error_label.grid(row=3, column=0, sticky="w", padx=22, pady=(0, 12))
                    error_label.configure(text=problem)
                    answer.set("")
                    continue
                target = game if editing else library.new_game(name, exe, run_with)
                target["name"] = name
                target["exe"] = exe
                target["run_with"] = run_with
                target["args"] = args_entry.get().strip()
                target["env"] = env_textbox.get("1.0", "end").strip()
                proton_path = ""
                if proton_var.get() != "Newest (automatic)":
                    proton_path = next((path for label, path in protons if label == proton_var.get()), "")
                target["proton"] = proton_path
                target["cover"] = cover_var.get()
                if not editing:
                    self.library_games.append(target)
                self._pad_close_overlay(frame)
                self._save_library()
                self.refresh_library()
                self.log(f"📚 {'Saved' if editing else 'Added'} {name}.")
                return

    def find_steam_games(self, quiet=False, on_done=None):
        """Add every installed Steam game that isn't in the library yet (they start through Steam)."""
        if not quiet:
            self.log("🔎 Looking for Steam games…")
        def worker():
            found = library.scan_steam()
            covers = {g["appid"]: library.steam_cover(g["appid"]) for g in found}
            self._ui_call(lambda: done(found, covers))
        def done(found, covers):
            dialog = (lambda *a: None) if quiet else self._goop_dialog
            known = {g.get("steam_appid") for g in self.library_games}
            added = 0
            for f in found:
                if f["appid"] not in known and not library.is_gta_vi(f["name"]):  # GTA VI has its own tile
                    game = library.new_game(f["name"], "", "Steam")
                    game["steam_appid"] = f["appid"]
                    game["cover"] = covers.get(f["appid"], "")
                    game["install_dir"] = f["install_dir"]
                    self.library_games.append(game)
                    added += 1
            folders = {f["appid"]: f["install_dir"] for f in found}
            if found:  # drop Steam games that were uninstalled (they come back as grey owned tiles)
                gone = [g for g in self.library_games if g.get("steam_appid") and g["steam_appid"] not in folders]
                for g in gone:
                    self.library_games.remove(g)
                    self.log(f"🗑 {g['name']} is no longer installed in Steam.")
                if gone:
                    self.refresh_library()
            for g in self.library_games:
                if g.get("steam_appid") in covers and not g.get("cover"):
                    g["cover"] = covers[g["steam_appid"]]
                if g.get("steam_appid") in folders:
                    g["install_dir"] = folders[g["steam_appid"]]  # Steam may have moved it
            if found:
                self._save_library()
            if added:
                self.refresh_library()
                games = f"{added} game" + ("s" if added != 1 else "")
                self.log(f"📚 Added {games} from Steam.")
                dialog("Steam games added",
                                  f"Added {games} from Steam. They start through Steam, so Steam must be running or installed.",
                                  ("OK",))
            elif found:
                dialog("Nothing new",
                                  "All your installed Steam games are already in the library.",
                                  ("OK",))
            else:
                dialog("No Steam games found",
                                  "Goop couldn't find Steam or any installed Steam games on this computer.",
                                  ("OK",))
            if on_done:
                on_done(added)
        threading.Thread(target=worker, daemon=True).start()

    def find_epic_games(self, quiet=False, on_done=None):
        """Add every installed Epic game that isn't in the library yet (they start through Epic)."""
        if not quiet:
            self.log("🔎 Looking for Epic games…")
        def worker():
            found = library.scan_epic()
            urls = library.epic_cover_urls()
            covers = {}
            for f in found:
                url = urls.get(f["app"]) or urls.get(f["app"].split(":")[1] if f["app"].count(":") == 2 else "")
                if url:
                    covers[f["app"]] = library.download_cover(url, f"epic-{library.safe_slug(f['name'])}-{zlib.crc32(f['app'].encode()):08x}")
            self._ui_call(lambda: done(found, covers))
        def done(found, covers):
            dialog = (lambda *a: None) if quiet else self._goop_dialog
            known = {g.get("epic_app") for g in self.library_games}
            added = 0
            for f in found:
                if f["app"] not in known:
                    game = library.new_game(f["name"], "", "Epic")
                    game["epic_app"] = f["app"]
                    game["epic_source"] = f["source"]
                    game["epic_platform"] = f.get("platform", "Windows")
                    game["install_dir"] = f["install_dir"]
                    game["cover"] = covers.get(f["app"], "")
                    self.library_games.append(game)
                    added += 1
            # refresh install_dir and epic_source of known Epic games
            found_map = {f["app"]: f for f in found}
            added_cover = False
            for g in self.library_games:
                if g.get("epic_app") in found_map:
                    g["install_dir"] = found_map[g["epic_app"]]["install_dir"]
                    g["epic_source"] = found_map[g["epic_app"]]["source"]
                    if not g.get("cover") and covers.get(g["epic_app"]):
                        g["cover"] = covers[g["epic_app"]]
                        added_cover = True
            if found:
                self._save_library()
            if added or added_cover:
                self.refresh_library()
            if added:
                games = f"{added} game" + ("s" if added != 1 else "")
                self.log(f"📚 Added {games} from Epic.")
                dialog("Epic games added",
                                  f"Added {games} from Epic. They start through " + ("the Epic Games Launcher" if IS_WINDOWS else "the Epic Games Launcher, Heroic or Legendary") + ", which must be installed.",
                                  ("OK",))
            elif found:
                dialog("Nothing new",
                                  "All your installed Epic games are already in the library.",
                                  ("OK",))
            else:
                dialog("No Epic games found",
                                  ("Goop couldn't find any games installed with the Epic Games Launcher." if IS_WINDOWS else "Goop couldn't find any Epic games installed with the Epic Games Launcher, Heroic or Legendary. Install them there first."),
                                  ("OK",))
            if on_done:
                on_done(added)
        threading.Thread(target=worker, daemon=True).start()

    def find_gog_games(self, quiet=False, on_done=None):
        """Add every installed GOG game that isn't in the library yet (they start through Heroic or GOG Galaxy)."""
        if not quiet:
            self.log("🔎 Looking for GOG games…")
        def worker():
            found = library.scan_gog()
            covers = {}
            for f in found:
                url = stores.gog_vertical_cover(f["app"]) or f.get("cover_url")
                if url:
                    covers[f["app"]] = library.download_cover(url, f"gogv-{library.safe_slug(f['name'])}-{library.safe_slug(f['app'])}")
            self._ui_call(lambda: done(found, covers))
        def done(found, covers):
            dialog = (lambda *a: None) if quiet else self._goop_dialog
            known = {g.get("gog_app") for g in self.library_games}
            added = 0
            for f in found:
                if f["app"] not in known:
                    game = library.new_game(f["name"], "", "GOG")
                    game["gog_app"] = f["app"]
                    game["gog_source"] = f["source"]
                    game["install_dir"] = f["install_dir"]
                    game["cover"] = covers.get(f["app"], "")
                    self.library_games.append(game)
                    added += 1
            # refresh install_dir and gog_source of known GOG games
            found_map = {f["app"]: f for f in found}
            added_cover = False
            for g in self.library_games:
                if g.get("gog_app") in found_map:
                    g["install_dir"] = found_map[g["gog_app"]]["install_dir"]
                    g["gog_source"] = found_map[g["gog_app"]]["source"]
                    old = os.path.basename(g.get("cover") or "")
                    if (not old or old.startswith("gog-")) and covers.get(g["gog_app"]):  # gog-: old wide image
                        g["cover"] = covers[g["gog_app"]]
                        added_cover = True
            if found:
                self._save_library()
            if added or added_cover:
                self.refresh_library()
            if added:
                games = f"{added} game" + ("s" if added != 1 else "")
                self.log(f"📚 Added {games} from GOG.")
                dialog("GOG games added",
                                  f"Added {games} from GOG. They start through " + ("GOG Galaxy or Heroic" if IS_WINDOWS else "Heroic") + ", which must be installed.",
                                  ("OK",))
            elif found:
                dialog("Nothing new",
                                  "All your installed GOG games are already in the library.",
                                  ("OK",))
            else:
                dialog("No GOG games found",
                                  ("Goop couldn't find any GOG games installed with GOG Galaxy or Heroic." if IS_WINDOWS else "Goop couldn't find any GOG games installed with Heroic. Install them there first."),
                                  ("OK",))
            if on_done:
                on_done(added)
        threading.Thread(target=worker, daemon=True).start()

    def find_itch_games(self, quiet=False, on_done=None):
        """Add every installed itch.io game that isn't in the library yet (Goop starts them from their folder)."""
        if not quiet:
            self.log("🔎 Looking for itch.io games…")
        def worker():
            found = library.scan_itch()
            covers = {}
            for f in found:
                url = f.get("cover_url")
                if url:
                    covers[f["cave"]] = library.download_cover(
                        url,
                        f"itch-{library.safe_slug(f['name'])}-{library.safe_slug(f['cave'])}"
                    )
            self._ui_call(lambda: done(found, covers))
        def done(found, covers):
            dialog = (lambda *a: None) if quiet else self._goop_dialog
            known = {g.get("itch_cave") for g in self.library_games}
            added = 0
            for f in found:
                if f["cave"] not in known:
                    game = library.new_game(f["name"], f["exe"])
                    game["itch_cave"] = f["cave"]
                    game["install_dir"] = f["install_dir"]
                    game["cover"] = covers.get(f["cave"], "")
                    self.library_games.append(game)
                    added += 1
            # refresh exe and install_dir of known itch games
            found_map = {f["cave"]: f for f in found}
            added_cover = False
            for g in self.library_games:
                if g.get("itch_cave") in found_map:
                    g["install_dir"] = found_map[g["itch_cave"]]["install_dir"]
                    g["exe"] = found_map[g["itch_cave"]]["exe"]
                    old = os.path.basename(g.get("cover") or "")
                    if not old and covers.get(g["itch_cave"]):
                        g["cover"] = covers[g["itch_cave"]]
                        added_cover = True
            # uninstalled in the itch app: its program is gone, so it leaves the library
            gone = [g for g in self.library_games if g.get("itch_cave") and g["itch_cave"] not in found_map
                    and not os.path.isfile(g.get("exe") or "")]
            for g in gone:
                self.library_games.remove(g)
            if gone:
                self._save_library()
                added_cover = True
            if found:
                self._save_library()
            if added or added_cover:
                self.refresh_library()
            if added:
                games = f"{added} game" + ("s" if added != 1 else "")
                self.log(f"📚 Added {games} from itch.io.")
                dialog(
                    "itch.io games added",
                    f"Added {games} from itch.io. Goop starts them straight from their folder.",
                    ("OK",),
                )
            elif found:
                dialog(
                    "Nothing new",
                    "All your installed itch.io games are already in the library.",
                    ("OK",),
                )
            else:
                dialog(
                    "No itch.io games found",
                    "Goop couldn't find any games installed with the itch app. Install them there first.",
                    ("OK",),
                )
            if on_done:
                on_done(added)
        threading.Thread(target=worker, daemon=True).start()

    def find_store_games(self, quiet=True, on_done=None):
        """Look for Steam, Epic, GOG and itch.io games together; with quiet=False, one summary when all are done."""
        if getattr(self, "_store_scan_running", False):
            if on_done:
                on_done()
            return
        self._store_scan_running = True
        results = {"Steam": 0, "Epic": 0, "GOG": 0, "itch.io": 0}
        completed = 0

        def make_cb(store):
            def cb(added):
                nonlocal completed
                results[store] = added
                completed += 1
                if completed == len(results):
                    self._store_scan_running = False
                    if on_done:
                        on_done()
                    if not quiet:
                        total = sum(results.values())
                        if total > 0:
                            title = "Games added"
                            listing = " · ".join(
                                f"{s} {n}" for s, n in results.items() if n > 0
                            )
                            message = f"Added {total} game" + ("s" if total != 1 else "") + f" from your stores ({listing})."
                        else:
                            title = "Nothing new"
                            message = (
                                "Goop found no new Steam, Epic, GOG or itch.io games on this computer."
                            )
                        self._goop_dialog(title, message, ("OK",))
            return cb

        self.find_steam_games(quiet=True, on_done=make_cb("Steam"))
        self.find_epic_games(quiet=True, on_done=make_cb("Epic"))
        self.find_gog_games(quiet=True, on_done=make_cb("GOG"))
        self.find_itch_games(quiet=True, on_done=make_cb("itch.io"))
