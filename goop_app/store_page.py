import os
import subprocess
import threading
import webbrowser
from tkinter import filedialog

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
    TEXT_MUTED,
    UI_FONT,
)
from goop_app import library, stores

# What differs between the stores Goop installs from.
STORE_KINDS = {
    "epic": dict(
        label="Epic", tool="Legendary", size="about 30 MB", login_url=stores.EPIC_LOGIN_URL,
        tool_path=stores.legendary_path, get_tool=stores.get_legendary, account=stores.epic_account,
        login=stores.epic_login, logout=stores.epic_logout, installed=stores.epic_installed,
        uninstall=stores.epic_uninstall, update=stores.epic_update, dir_attr="epic_install_dir", app_key="epic_app",
        owned=lambda: [dict(g, store="epic") for g in stores.epic_owned()],
        install=lambda g, d, **kw: stores.epic_install(g["app"], d, **kw),
        find="find_epic_games", subtitle="Goop uses Legendary, a free Epic client, to do it.",
        steps=["1. Open the Epic login page and log in.",
               "2. The page then shows a line of text. Copy the code after \"authorizationCode\" (or copy all of it).",
               "3. Paste it here and press Log in."],
        paste="Paste the code here"),
    "gog": dict(
        label="GOG", tool="gogdl", size="about 20 MB", login_url=stores.GOG_LOGIN_URL,
        tool_path=stores.gogdl_path, get_tool=stores.get_gogdl, account=stores.gog_account,
        login=stores.gog_login, logout=stores.gog_logout, installed=stores.gog_installed,
        uninstall=stores.gog_uninstall, update=stores.gog_update, dir_attr="gog_install_dir", app_key="gog_app",
        owned=lambda: [dict(g, store="gog") for g in stores.gog_owned()],
        install=lambda g, d, **kw: stores.gog_install(g["app"], g["name"], d, cover_url=g.get("cover_url", ""), **kw),
        find="find_gog_games", subtitle="Goop uses gogdl, the free GOG downloader from Heroic, to do it.",
        steps=["1. Open the GOG login page and log in.",
               "2. GOG then shows an almost empty page. Copy its whole address from the address bar.",
               "3. Paste it here and press Log in."],
        paste="Paste the address here"),
}


class StorePage:
    """Mixin for the Store page."""

    STORE_VIEW = "🛒 Store"
    _store_job = None  # app id being installed (from this page or a Library tile)
    _store_cancel = False
    _store_percent = ""
    _store_kind = "epic"  # store shown on the Epic & GOG logins page

    def _store_k(self, kind=None):
        return STORE_KINDS[kind or self._store_kind]

    def _store_color_tabs(self):
        for label, btn in self._store_tabs.items():
            on = label == self._store_k()["label"]
            btn.configure(fg_color=ACCENT if on else SURFACE_2, text_color=BLACK if on else TEXT,
                          hover_color=ACCENT_HOVER if on else HOVER_BG)

    def _store_pick(self, label):
        """Epic/GOG switch on the Epic & GOG logins page."""
        kind = "gog" if label == "GOG" else "epic"
        if kind == self._store_kind:
            return
        self._store_cache[self._store_kind] = (self._store_owned, self._store_installed)
        self._store_kind = kind
        self._store_color_tabs()
        self._store_owned, self._store_installed = self._store_cache.get(kind, (None, {}))
        self._store_sub.configure(text=f"Log in so the games you own on {self._store_k()['label']} show up in the Library. " + self._store_k()["subtitle"])
        self._store_games_frame = None
        self._store_refresh()

    def show_store(self):
        """Open the store page (made once; an install keeps running while you're elsewhere)."""
        if self.STORE_VIEW in self.views:
            self.switch_view(self.STORE_VIEW)
            if not self._store_job:
                self._store_refresh()
            return
        view = ctk.CTkScrollableFrame(
            self.content_area, fg_color="transparent", corner_radius=0
        )
        view.grid_columnconfigure(0, weight=1)
        self.views[self.STORE_VIEW] = view

        # ‹ Library button
        lib_btn = ctk.CTkButton(
            view,
            text="‹  Settings",
            fg_color="transparent",
            text_color=TEXT_MUTED,
            hover_color=HOVER_BG,
            width=100,
            height=30,
            anchor="w",
            command=lambda: self.switch_view("🧰 Setup", "logins"),
        )
        lib_btn.grid(row=0, column=0, sticky="w", padx=10, pady=10)

        # Title
        title_lbl = ctk.CTkLabel(
            view,
            text="Epic & GOG logins",
            font=ctk.CTkFont(family=UI_FONT, size=28, weight="bold"),
            text_color=TEXT,
        )
        title_lbl.grid(row=1, column=0, sticky="w", padx=10)

        # Subtitle
        switch = ctk.CTkFrame(view, fg_color="transparent")
        switch.grid(row=2, column=0, sticky="w", padx=10, pady=(8, 4))
        self._store_tabs = {}
        for i, label in enumerate(("Epic", "GOG")):
            btn = ctk.CTkButton(switch, text=label, width=80, height=30, font=(UI_FONT, 13, "bold"),
                                command=lambda l=label: self._store_pick(l))
            btn.grid(row=0, column=i, padx=(0, 6))
            self._store_tabs[label] = btn
        self._store_color_tabs()

        sub_lbl = ctk.CTkLabel(
            view,
            text=f"Log in so the games you own on {self._store_k()['label']} show up in the Library. " + self._store_k()["subtitle"],
            font=(UI_FONT, 13),
            text_color=TEXT_MUTED,
        )
        sub_lbl.grid(row=3, column=0, sticky="w", padx=10)
        self._store_sub = sub_lbl

        # Body
        self._store_body = ctk.CTkFrame(
            view,
            fg_color=CARD_BG,
            corner_radius=14,
            border_width=1,
            border_color=CARD_BORDER,
        )
        self._store_body.grid(row=4, column=0, sticky="ew", pady=(16, 0))
        self._store_body.grid_columnconfigure(0, weight=1)

        # Initialise state
        self._store_owned = None
        self._store_installed = {}
        self._store_cache = {}

        self.switch_view(self.STORE_VIEW)
        self._store_refresh()

    def _store_clear(self):
        """Destroy all children of the store body."""
        for child in self._store_body.winfo_children():
            child.destroy()

    def _store_note(self, text):
        """Show a muted note in the store body."""
        self._store_clear()
        note_lbl = ctk.CTkLabel(
            self._store_body,
            text=text,
            font=(UI_FONT, 13),
            text_color=TEXT_MUTED,
            wraplength=700,
            justify="left",
        )
        note_lbl.grid(row=0, column=0, padx=18, pady=18, sticky="w")

    def _store_refresh(self):
        """Refresh the store view."""
        k = self._store_k()
        self._store_note(f"Checking your {k['label']} account…")

        def worker():
            try:
                path = k["tool_path"]()
                account = k["account"]() if path else ""
            except Exception:
                path = None
                account = None
            self._ui_call(lambda: self._store_show(path, account) if self._store_k() is k else None)

        threading.Thread(target=worker, daemon=True).start()

    def _store_show(self, path, account):
        """Show Get tool / Log in / the games list for the shown store."""
        self._store_clear()
        k = self._store_k()
        if not path:
            # No Legendary / gogdl
            lbl = ctk.CTkLabel(
                self._store_body,
                text=f"Goop needs {k['tool']} to download {k['label']} games. It's a small free program ({k['size']}).",
                font=(UI_FONT, 13),
                text_color=TEXT_MUTED,
            )
            lbl.grid(row=0, column=0, padx=18, pady=(14, 6), sticky="w")

            status_lbl = ctk.CTkLabel(
                self._store_body,
                text="",
                font=(UI_FONT, 13),
                text_color=TEXT_MUTED,
            )
            status_lbl.grid(row=2, column=0, padx=18, pady=(0, 10), sticky="w")

            get_btn = ctk.CTkButton(
                self._store_body,
                text=f"Get {k['tool']}",
                fg_color=ACCENT,
                text_color=BLACK,
                hover_color=ACCENT_HOVER,
                width=170,
                height=34,
                command=lambda: self._store_get_legendary(get_btn, status_lbl),
            )
            get_btn.grid(row=1, column=0, padx=18, pady=5, sticky="w")
        elif not account:
            # Not logged in
            for i, txt in enumerate(k["steps"]):
                lbl = ctk.CTkLabel(
                    self._store_body,
                    text=txt,
                    font=(UI_FONT, 13),
                    text_color=TEXT_MUTED,
                )
                lbl.grid(row=i, column=0, padx=18, pady=((14 if i == 0 else 4), 4), sticky="w")

            login_btn = ctk.CTkButton(
                self._store_body,
                text=f"Open the {k['label']} login page",
                fg_color=SURFACE_2,
                text_color=TEXT,
                hover_color=HOVER_BG,
                command=lambda: webbrowser.open(k["login_url"]),
            )
            login_btn.grid(row=3, column=0, padx=18, pady=5, sticky="w")

            code_row = ctk.CTkFrame(self._store_body, fg_color="transparent")
            code_row.grid(row=4, column=0, padx=18, pady=(5, 0), sticky="w")
            entry = ctk.CTkEntry(
                code_row,
                placeholder_text=k["paste"],
                width=420,
                height=34,
                fg_color=INPUT_BG,
                border_color=BORDER_COLOR,
            )
            entry.grid(row=0, column=0, sticky="w")

            err_lbl = ctk.CTkLabel(
                self._store_body,
                text="",
                font=(UI_FONT, 13),
                text_color="#FF5C6C",
            )
            err_lbl.grid(row=5, column=0, padx=18, pady=(0, 10), sticky="w")

            login_btn = ctk.CTkButton(
                code_row,
                text="Log in",
                fg_color=ACCENT,
                text_color=BLACK,
                hover_color=ACCENT_HOVER,
                width=96,
                height=34,
                command=lambda: self._store_login(entry, login_btn, err_lbl),
            )
            login_btn.grid(row=0, column=1, padx=(8, 0), sticky="w")
        else:
            # Logged in
            self._store_list(account)

    def _store_login(self, entry, button, error_label):
        """Log in to the shown store."""
        button.configure(state="disabled")
        k = self._store_k()

        def worker():
            try:
                name = k["login"](entry.get())
                self._ui_call(lambda: self.log(f"✅ Logged in to {k['label']} as {name}."))
                self._ui_call(self._store_refresh)
                self._ui_call(self._fetch_owned_games)
            except RuntimeError as err:
                e = err
                self._ui_call(lambda: error_label.configure(text=str(e)))
                self._ui_call(lambda: button.configure(state="normal"))
            except Exception as err:
                e = err
                self._ui_call(lambda: error_label.configure(text=str(e)))
                self._ui_call(lambda: button.configure(state="normal"))

        threading.Thread(target=worker, daemon=True).start()

    def _store_get_legendary(self, button, status):
        """Download Legendary."""
        button.configure(state="disabled")
        k = self._store_k()

        def worker():
            try:
                k["get_tool"](
                    progress=lambda done, total: self._ui_call(
                        lambda: status.configure(
                            text=f"Downloading {k['tool']}… {done/1048576:.0f} of {total/1048576:.0f} MB"
                        )
                    ),
                    cancelled=lambda: False,
                )
                self._ui_call(self._store_refresh)
            except RuntimeError as err:
                e = err
                self._ui_call(lambda: status.configure(text=str(e)))
                self._ui_call(lambda: button.configure(state="normal"))
            except Exception as err:
                e = err
                self._ui_call(lambda: status.configure(text=str(e)))
                self._ui_call(lambda: button.configure(state="normal"))

        threading.Thread(target=worker, daemon=True).start()

    def _store_dir(self, kind=None):
        """Return the install folder for a store (default ~/Games/Epic or ~/Games/GOG)."""
        k = self._store_k(kind)
        return getattr(self, k["dir_attr"], "") or os.path.join(
            os.path.expanduser("~"), "Games", k["label"]
        )

    def _store_list(self, account):
        """Show the list of owned games."""
        self._store_clear()
        self._store_account = account

        # Header
        header = ctk.CTkFrame(self._store_body, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 5))
        header.grid_columnconfigure(0, weight=1)

        lbl = ctk.CTkLabel(
            header,
            text=f"Logged in to {self._store_k()['label']} as {account}",
            font=(UI_FONT, 13),
            text_color=TEXT,
        )
        lbl.grid(row=0, column=0, sticky="w")

        logout_btn = ctk.CTkButton(
            header,
            text="Log out",
            fg_color=SURFACE_2,
            text_color=TEXT,
            hover_color=HOVER_BG,
            width=90,
            height=28,
            command=lambda: self._store_logout(),
        )
        logout_btn.grid(row=0, column=1, sticky="e")

        # Folder selector
        folder_frame = ctk.CTkFrame(self._store_body, fg_color="transparent")
        folder_frame.grid(row=1, column=0, sticky="ew", padx=18, pady=5)
        folder_frame.grid_columnconfigure(1, weight=1)

        folder_lbl = ctk.CTkLabel(
            folder_frame,
            text="Install into",
            font=(UI_FONT, 13),
            text_color=TEXT_MUTED,
        )
        folder_lbl.grid(row=0, column=0, sticky="w", padx=(0, 10))

        dir_lbl = ctk.CTkLabel(
            folder_frame,
            text=self._store_dir(),
            font=(UI_FONT, 13),
            text_color=TEXT,
        )
        dir_lbl.grid(row=0, column=1, sticky="w")

        change_btn = ctk.CTkButton(
            folder_frame,
            text="Change",
            fg_color=SURFACE_2,
            text_color=TEXT,
            hover_color=HOVER_BG,
            width=80,
            height=28,
            command=lambda: self._store_change_dir(dir_lbl),
        )
        change_btn.grid(row=0, column=2, sticky="e")

        ctk.CTkLabel(
            self._store_body,
            text=f"Your {self._store_k()['label']} games show up in the Library: install, play and uninstall them there.",
            font=(UI_FONT, 13), text_color=TEXT_MUTED, anchor="w",
        ).grid(row=2, column=0, padx=18, pady=(5, 18), sticky="w")
        self._fetch_owned_games()  # a fresh login brings its games into the Library

    def _store_change_dir(self, dir_label):
        """Change the install directory."""
        path = filedialog.askdirectory(initialdir=self._store_dir())
        if path:
            setattr(self, self._store_k()["dir_attr"], path)
            self.save_config()
            dir_label.configure(text=path)

    def _store_logout(self):
        """Log out of the shown store."""
        k = self._store_k()

        def worker():
            try:
                k["logout"]()
                self._ui_call(lambda: setattr(self, "_store_owned", None))
                self._ui_call(self._store_refresh)
                self._ui_call(self._fetch_owned_games)
            except RuntimeError as err:
                e = err
                self._ui_call(lambda: self._goop_dialog("Logout failed", str(e), ("OK",)))

        threading.Thread(target=worker, daemon=True).start()

    def _store_install(self, game):
        """Install a game from Epic or GOG (game["store"])."""
        if game.get("store") == "steam":  # Steam installs it in its own window
            command = library.build_command({"run_with": "Steam", "steam_appid": game["app"]})[0]
            command[-1] = f"steam://install/{game['app']}"
            subprocess.Popen(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)
            self.log(f"⬇ Steam is opening the install for {game['name']}. Goop adds it by itself once it's done.")
            return
        if self._store_job:
            return
        kind = game.get("store", self._store_kind)
        k = self._store_k(kind)
        self._store_job = game["app"]
        self._store_cancel = False
        self._store_percent = ""
        self.log(f"⬇ Installing {game['name']} from {k['label']}…")
        self._store_changed()

        def worker():
            try:
                k["install"](
                    game,
                    self._store_dir(kind),
                    progress=lambda percent, eta: self._ui_call(
                        lambda: self._update_progress(percent, eta)
                    ),
                    cancelled=lambda: self._store_cancel,
                )
                installed = k["installed"]()
                self._ui_call(lambda: setattr(self, "_store_job", None))
                self._ui_call(lambda: self._store_set_installed(kind, installed))
                self._ui_call(lambda: self.log(f"✅ {game['name']} is installed."))
                self._ui_call(lambda: getattr(self, k["find"])(quiet=True))
                self._ui_call(self._store_changed)
            except RuntimeError as err:
                e = err
                self._ui_call(lambda: setattr(self, "_store_job", None))
                self._ui_call(self._store_changed)
                self._ui_call(lambda: self._goop_dialog("Install stopped", str(e), ("OK",)))
            except Exception as err:
                e = err
                self._ui_call(lambda: setattr(self, "_store_job", None))
                self._ui_call(self._store_changed)
                self._ui_call(lambda: self._goop_dialog("Install stopped", str(e), ("OK",)))

        threading.Thread(target=worker, daemon=True).start()

    def _store_update(self, game, kind, app):
        if self._store_job:
            return
        k = self._store_k(kind)
        self._store_job = app
        self._store_cancel = False
        self._store_percent = ''
        self._store_verb = 'Updating'
        self.log(f"⬆ Updating {game['name']}…")
        self._refresh_game_detail()

        def done(err=None):
            def ui():
                self._store_job = None
                self._store_verb = 'Installing'
                if err is None:
                    self._game_updates.pop(app, None)
                    self.log(f"✅ {game['name']} is up to date.")
                self._refresh_game_detail()
                if err is not None:
                    self._goop_dialog('Update stopped', str(err), ('OK',))
            self._ui_call(ui)

        def worker():
            err = None
            try:
                k['update'](app,
                            progress=lambda p, e: self._ui_call(lambda: self._update_progress(p, e)),
                            cancelled=lambda: self._store_cancel)
            except Exception as e:
                err = e
            finally:
                done(err)

        threading.Thread(target=worker, daemon=True).start()

    def _store_set_installed(self, kind, installed):
        if kind == self._store_kind:
            self._store_installed = installed
        elif kind in getattr(self, "_store_cache", {}):
            self._store_cache[kind] = (self._store_cache[kind][0], installed)

    def _store_changed(self):
        """An install started or ended: redraw the Library."""
        self.refresh_library()

    def _update_progress(self, percent, eta):
        """Update progress text."""
        text = f"{percent:.0f}%" + (f", {eta} left" if eta else "")
        if text != self._store_percent:
            self._store_percent = text
            lbl = getattr(self, "_store_percent_lbl", None)
            if lbl is not None and lbl.winfo_exists():
                lbl.configure(text=f"{getattr(self, '_store_verb', 'Installing')}… {text}")

    def _store_uninstall(self, game):
        """Uninstall a game Goop installed from Epic or GOG (game["store"], else the shown store)."""
        k = self._store_k(game.get("store"))
        if (
            self._goop_dialog(
                "Uninstall?",
                f"Delete {game['name']} and all its files from this PC?",
                ("Uninstall", "Cancel"),
                default=1,
            )
            != 0
        ):
            return

        def worker():
            try:
                k["uninstall"](game["app"])
                installed = k["installed"]()
                self._ui_call(lambda: self._store_set_installed(game.get("store", "epic"), installed))
                self._ui_call(lambda: self._remove_from_library(game["app"], k["app_key"]))
                self._ui_call(self._store_changed)
                self._ui_call(lambda: self.switch_view(self.LIBRARY_VIEW) if getattr(self, "_current_view", None) == self.DETAIL_VIEW else None)
                self._ui_call(lambda: self.log(f"🗑 Uninstalled {game['name']}."))
            except RuntimeError as err:
                e = err
                self._ui_call(lambda: self._goop_dialog("Couldn't uninstall", str(e), ("OK",)))
            except Exception as err:
                e = err
                self._ui_call(lambda: self._goop_dialog("Couldn't uninstall", str(e), ("OK",)))

        threading.Thread(target=worker, daemon=True).start()

    def _remove_from_library(self, app, key="epic_app"):
        """Remove a game from the library."""
        self.library_games[:] = [g for g in self.library_games if g.get(key) != app]
        self._save_library()
        self.refresh_library()
