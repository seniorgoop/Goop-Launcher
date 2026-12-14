import os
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
    TEXT_FAINT,
    TEXT_MUTED,
    UI_FONT,
)
from goop_app.system import IS_WINDOWS
from goop_app import stores


class StorePage:
    """Mixin for the Store page."""

    STORE_VIEW = "🛒 Store"
    _store_job = None  # app id being installed (from this page or a Library tile)
    _store_cancel = False
    _store_percent = ""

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
            text="‹  Library",
            fg_color="transparent",
            text_color=TEXT_MUTED,
            hover_color=HOVER_BG,
            width=100,
            height=30,
            anchor="w",
            command=lambda: self.switch_view(self.LIBRARY_VIEW),
        )
        lib_btn.grid(row=0, column=0, sticky="w", padx=10, pady=10)

        # Title
        title_lbl = ctk.CTkLabel(
            view,
            text="Install games",
            font=ctk.CTkFont(family=UI_FONT, size=28, weight="bold"),
            text_color=TEXT,
        )
        title_lbl.grid(row=1, column=0, sticky="w", padx=10)

        # Subtitle
        sub_lbl = ctk.CTkLabel(
            view,
            text="Download games you own on Epic. Goop uses Legendary, a free Epic client, to do it.",
            font=(UI_FONT, 13),
            text_color=TEXT_MUTED,
        )
        sub_lbl.grid(row=2, column=0, sticky="w", padx=10)

        # Body
        self._store_body = ctk.CTkFrame(
            view,
            fg_color=CARD_BG,
            corner_radius=14,
            border_width=1,
            border_color=CARD_BORDER,
        )
        self._store_body.grid(row=3, column=0, sticky="ew", pady=(16, 0))
        self._store_body.grid_columnconfigure(0, weight=1)

        # Initialise state
        self._store_owned = None
        self._store_installed = {}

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
        self._store_note("Checking your Epic account…")

        def worker():
            try:
                path = stores.legendary_path()
                account = stores.epic_account() if path else ""
            except Exception:
                path = None
                account = None
            self._ui_call(lambda: self._store_show(path, account))

        threading.Thread(target=worker, daemon=True).start()

    def _store_show(self, path, account):
        """Show the appropriate UI based on Legendary and Epic state."""
        self._store_clear()
        if not path:
            # No Legendary
            lbl = ctk.CTkLabel(
                self._store_body,
                text="Goop needs Legendary to download Epic games. It's a small free program (about 30 MB).",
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
                text="Get Legendary",
                fg_color=ACCENT,
                text_color=BLACK,
                hover_color=ACCENT_HOVER,
                width=170,
                height=34,
                command=lambda: self._store_get_legendary(get_btn, status_lbl),
            )
            get_btn.grid(row=1, column=0, padx=18, pady=5, sticky="w")
        elif not account:
            # No Epic login
            for i, txt in enumerate(
                [
                    "1. Open the Epic login page and log in.",
                    "2. The page then shows a line of text. Copy the code after \"authorizationCode\" (or copy all of it).",
                    "3. Paste it here and press Log in.",
                ]
            ):
                lbl = ctk.CTkLabel(
                    self._store_body,
                    text=txt,
                    font=(UI_FONT, 13),
                    text_color=TEXT_MUTED,
                )
                lbl.grid(row=i, column=0, padx=18, pady=((14 if i == 0 else 4), 4), sticky="w")

            login_btn = ctk.CTkButton(
                self._store_body,
                text="Open the Epic login page",
                fg_color=SURFACE_2,
                text_color=TEXT,
                hover_color=HOVER_BG,
                command=lambda: webbrowser.open(stores.EPIC_LOGIN_URL),
            )
            login_btn.grid(row=3, column=0, padx=18, pady=5, sticky="w")

            code_row = ctk.CTkFrame(self._store_body, fg_color="transparent")
            code_row.grid(row=4, column=0, padx=18, pady=(5, 0), sticky="w")
            entry = ctk.CTkEntry(
                code_row,
                placeholder_text="Paste the code here",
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
        """Attempt to log in to Epic."""
        button.configure(state="disabled")

        def worker():
            try:
                name = stores.epic_login(entry.get())
                self._ui_call(lambda: self.log(f"✅ Logged in to Epic as {name}."))
                self._ui_call(self._store_refresh)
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

        def worker():
            try:
                stores.get_legendary(
                    progress=lambda done, total: self._ui_call(
                        lambda: status.configure(
                            text=f"Downloading Legendary… {done/1048576:.0f} of {total/1048576:.0f} MB"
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

    def _store_dir(self):
        """Return the Epic install directory."""
        return getattr(self, "epic_install_dir", "") or os.path.join(
            os.path.expanduser("~"), "Games", "Epic"
        )

    def _store_list(self, account):
        """Show the list of Epic games."""
        self._store_clear()
        self._store_account = account

        # Header
        header = ctk.CTkFrame(self._store_body, fg_color="transparent")
        header.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 5))
        header.grid_columnconfigure(0, weight=1)

        lbl = ctk.CTkLabel(
            header,
            text=f"Logged in to Epic as {account}",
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

        # Search entry
        self._store_search = ctk.CTkEntry(
            self._store_body,
            placeholder_text="Search your Epic games…",
            width=280,
            height=34,
            fg_color=INPUT_BG,
            border_color=BORDER_COLOR,
        )
        self._store_search.grid(row=2, column=0, padx=18, pady=5, sticky="w")
        self._store_search.bind("<KeyRelease>", lambda e: self._store_fill_games())

        # Games frame
        self._store_games_frame = ctk.CTkFrame(self._store_body, fg_color="transparent")
        self._store_games_frame.grid(row=3, column=0, padx=18, pady=(0, 18), sticky="ew")
        self._store_games_frame.grid_columnconfigure(0, weight=1)

        if self._store_owned is None:
            # Fetch owned games
            note_lbl = ctk.CTkLabel(
                self._store_games_frame,
                text="Getting your Epic games…",
                font=(UI_FONT, 13),
                text_color=TEXT_MUTED,
            )
            note_lbl.grid(row=0, column=0, padx=18, pady=18, sticky="w")

            def worker():
                try:
                    owned = stores.epic_owned()
                    installed = stores.epic_installed()
                    self._ui_call(lambda: setattr(self, "_store_owned", owned))
                    self._ui_call(lambda: setattr(self, "_store_installed", installed))
                    self._ui_call(self._store_fill_games)
                except RuntimeError as err:
                    e = err
                    self._ui_call(
                        lambda: note_lbl.configure(text=str(e))
                    )
                except Exception as err:
                    e = err
                    self._ui_call(
                        lambda: note_lbl.configure(text=str(e))
                    )

            threading.Thread(target=worker, daemon=True).start()
        else:
            self._store_fill_games()

    def _store_change_dir(self, dir_label):
        """Change the install directory."""
        path = filedialog.askdirectory(initialdir=self._store_dir())
        if path:
            self.epic_install_dir = path
            self.save_config()
            dir_label.configure(text=path)

    def _store_logout(self):
        """Log out of Epic."""
        def worker():
            try:
                stores.epic_logout()
                self._ui_call(lambda: setattr(self, "_store_owned", None))
                self._ui_call(self._store_refresh)
            except RuntimeError as err:
                e = err
                self._ui_call(lambda: self._goop_dialog("Logout failed", str(e), ("OK",)))

        threading.Thread(target=worker, daemon=True).start()

    def _store_fill_games(self):
        """Populate the games list."""
        for child in self._store_games_frame.winfo_children():
            child.destroy()

        if self._store_owned is None:
            return
        search_text = self._store_search.get().casefold()
        filtered = [
            g for g in self._store_owned if search_text in g["name"].casefold()
        ]

        if not filtered:
            lbl = ctk.CTkLabel(
                self._store_games_frame,
                text="No games match.",
                font=(UI_FONT, 13),
                text_color=TEXT_MUTED,
            )
            lbl.grid(row=0, column=0, padx=18, pady=18, sticky="w")
            return

        for idx, game in enumerate(filtered):
            row = ctk.CTkFrame(self._store_games_frame, fg_color="transparent")
            row.grid(row=idx, column=0, sticky="ew", pady=3)
            row.grid_columnconfigure(0, weight=1)

            name_lbl = ctk.CTkLabel(
                row,
                text=game["name"],
                font=(UI_FONT, 13),
                text_color=TEXT,
                anchor="w",
            )
            name_lbl.grid(row=0, column=0, sticky="w")

            app = game["app"]
            if app == self._store_job:
                percent_lbl = ctk.CTkLabel(
                    row,
                    text=f"Installing… {self._store_percent}",
                    font=(UI_FONT, 13),
                    text_color=TEXT_MUTED,
                )
                percent_lbl.grid(row=0, column=1, sticky="e")
                self._store_percent_lbl = percent_lbl

                cancel_btn = ctk.CTkButton(
                    row,
                    text="Cancel",
                    fg_color=SURFACE_2,
                    text_color=TEXT,
                    hover_color=HOVER_BG,
                    width=80,
                    height=28,
                    command=lambda: setattr(self, "_store_cancel", True),
                )
                cancel_btn.grid(row=0, column=2, padx=5, sticky="e")
            elif app in self._store_installed:
                installed_lbl = ctk.CTkLabel(
                    row,
                    text="Installed",
                    font=(UI_FONT, 13),
                    text_color=TEXT_MUTED,
                )
                installed_lbl.grid(row=0, column=1, sticky="e")

                uninstall_btn = ctk.CTkButton(
                    row,
                    text="Uninstall",
                    fg_color=SURFACE_2,
                    text_color=TEXT,
                    hover_color=HOVER_BG,
                    width=96,
                    height=28,
                    command=lambda g=game: self._store_uninstall(g),
                )
                uninstall_btn.grid(row=0, column=2, padx=5, sticky="e")
            else:
                install_btn = ctk.CTkButton(
                    row,
                    text="Install",
                    fg_color=ACCENT,
                    text_color=BLACK,
                    hover_color=ACCENT_HOVER,
                    width=96,
                    height=28,
                    command=lambda g=game: self._store_install(g),
                )
                install_btn.grid(row=0, column=1, padx=5, sticky="e")
                if self._store_job:
                    install_btn.configure(state="disabled")

    def _store_install(self, game):
        """Install an Epic game."""
        if self._store_job:
            return
        self._store_job = game["app"]
        self._store_cancel = False
        self._store_percent = ""
        self.log(f"⬇ Installing {game['name']} from Epic…")
        self._store_changed()

        def worker():
            try:
                stores.epic_install(
                    game["app"],
                    self._store_dir(),
                    progress=lambda percent, eta: self._ui_call(
                        lambda: self._update_progress(percent, eta)
                    ),
                    cancelled=lambda: self._store_cancel,
                )
                installed = stores.epic_installed()
                self._ui_call(lambda: setattr(self, "_store_job", None))
                self._ui_call(lambda: setattr(self, "_store_installed", installed))
                self._ui_call(lambda: self.log(f"✅ {game['name']} is installed."))
                self._ui_call(lambda: self.find_epic_games(quiet=True))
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

    def _store_changed(self):
        """An install started or ended: redraw the Install page (if built) and the Library."""
        if getattr(self, "_store_games_frame", None) is not None and self._store_games_frame.winfo_exists():
            self._store_fill_games()
        self.refresh_library()

    def _update_progress(self, percent, eta):
        """Update progress text."""
        text = f"{percent:.0f}%" + (f", {eta} left" if eta else "")
        if text != self._store_percent:
            self._store_percent = text
            lbl = getattr(self, "_store_percent_lbl", None)
            if lbl is not None and lbl.winfo_exists():
                lbl.configure(text=f"Installing… {text}")

    def _store_uninstall(self, game):
        """Uninstall an Epic game."""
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
                stores.epic_uninstall(game["app"])
                installed = stores.epic_installed()
                self._ui_call(lambda: setattr(self, "_store_installed", installed))
                self._ui_call(lambda: self._remove_from_library(game["app"]))
                self._ui_call(self._store_fill_games)
                self._ui_call(lambda: self.log(f"🗑 Uninstalled {game['name']}."))
            except RuntimeError as err:
                e = err
                self._ui_call(lambda: self._goop_dialog("Couldn't uninstall", str(e), ("OK",)))
            except Exception as err:
                e = err
                self._ui_call(lambda: self._goop_dialog("Couldn't uninstall", str(e), ("OK",)))

        threading.Thread(target=worker, daemon=True).start()

    def _remove_from_library(self, app):
        """Remove a game from the library."""
        self.library_games[:] = [g for g in self.library_games if g.get("epic_app") != app]
        self._save_library()
        self.refresh_library()
