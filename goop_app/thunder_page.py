import threading

import customtkinter as ctk
from goop_app.common import (ACCENT, ACCENT_HOVER, BLACK, CARD_BG, CARD_BORDER, HOVER_BG, INPUT_BG,
                             BORDER_COLOR, SURFACE_2, TEXT, TEXT_FAINT, TEXT_MUTED, UI_FONT)
from goop_app.system import IS_WINDOWS
from goop_app import thunderstore as ts

# thunderstore API (already written):
# ts.load_schema() -> schema; ts.game_entry(schema, game) -> entry dict or None (entry["community"], entry["packageLoader"])
# ts.fetch_packages(entry) -> list of pkg dicts: full_name, name, owner, url, description, version, downloads, rating, deps
# ts.search(packages, query, sort) -> list; sort is "downloads" | "rating" | "updated" | "name"
# ts.resolve(packages, full_name, installed) -> (order: list of pkg dicts, missing: list of names)
# ts.installed_mods(game_id) -> {full_name: {"name", "version", "files", "loader"}}
# ts.install(game_dir, game_id, pkg, entry, schema, progress=lambda done, total: ..., cancelled=lambda: bool)  raises RuntimeError
# ts.uninstall(game_dir, game_id, full_name)
# App helpers available on self: self.views (dict name->frame), self.content_area, self.switch_view(name),
# self._active_library_game() -> game dict (id, name, run_with) or None, self.active_game_folder() -> str,
# self._ui_call(fn) runs fn on the Tk thread, self.log(text), self._goop_dialog(title, message, buttons_tuple) -> index of pressed button,
# self.create_card(parent, title_or_None, row) -> card frame.

SORTS = {"Most downloaded": "downloads", "Top rated": "rating", "Recently updated": "updated", "Name": "name"}


class ThunderPage:
    """Mixin: the Get mods page (Thunderstore) for the Mods tab's picked game."""

    TS_VIEW = "🌐 Get mods"
    TS_SHOWN = 40  # results drawn at once

    def show_thunderstore(self):
        game = self._active_library_game()
        if not game:
            self._goop_dialog(
                "Get mods",
                "GTA VI has no mods on Thunderstore or Nexus yet. Pick another game in the list next to Get mods, then press Get mods again.",
                ("OK",),
            )
            return

        if self.TS_VIEW not in self.views:
            # Build the view only once
            self._ts_view = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent", corner_radius=0)
            self._ts_view.columnconfigure(0, weight=1)

            # Back button
            back_btn = ctk.CTkButton(
                self._ts_view,
                text="‹  Mods",
                fg_color="transparent",
                text_color=TEXT_MUTED,
                hover_color=HOVER_BG,
                width=100,
                height=30,
                anchor="w",
                command=lambda: self.switch_view("🧩 Mods"),
            )
            back_btn.grid(row=0, column=0, sticky="w", padx=10, pady=10)

            # Title
            title_lbl = ctk.CTkLabel(
                self._ts_view,
                text="Get mods",
                font=ctk.CTkFont(family=UI_FONT, size=28, weight="bold"),
                text_color=TEXT,
                anchor="w",
            )
            title_lbl.grid(row=1, column=0, sticky="w", padx=10, pady=(0, 5))

            # Subtitle
            self._ts_sub = ctk.CTkLabel(
                self._ts_view,
                text="",
                font=(UI_FONT, 13),
                text_color=TEXT_MUTED,
                anchor="w",
            )
            self._ts_sub.grid(row=2, column=0, sticky="w", padx=10, pady=(0, 10))

            # Search bar frame
            bar = ctk.CTkFrame(self._ts_view, fg_color="transparent")
            bar.grid(row=4, column=0, sticky="ew", padx=10, pady=5)
            bar.columnconfigure(0, weight=1)
            bar.columnconfigure(1, weight=0)
            bar.columnconfigure(2, weight=0)

            # Search entry
            self._ts_search = ctk.CTkEntry(
                bar,
                placeholder_text="Search mods…",
                width=300,
                height=34,
                fg_color=INPUT_BG,
                border_color=BORDER_COLOR,
            )
            self._ts_search.grid(row=0, column=0, sticky="w")
            self._ts_search.bind("<KeyRelease>", lambda e: self._ts_search_later())

            # Sort option menu
            self._ts_sort_var = ctk.StringVar(value="Most downloaded")
            sort_menu = ctk.CTkOptionMenu(
                bar,
                variable=self._ts_sort_var,
                values=list(SORTS),
                fg_color=INPUT_BG,
                button_color=SURFACE_2,
                button_hover_color=HOVER_BG,
                text_color=TEXT,
                command=lambda v: self._ts_fill(),
            )
            sort_menu.grid(row=0, column=1, padx=5)

            # Status label
            self._ts_status = ctk.CTkLabel(
                bar,
                text="",
                font=(UI_FONT, 13),
                text_color=TEXT_MUTED,
            )
            self._ts_status.grid(row=0, column=2, sticky="e")

            # Body frame
            self._ts_body = ctk.CTkFrame(
                self._ts_view,
                fg_color=CARD_BG,
                corner_radius=14,
                border_width=1,
                border_color=CARD_BORDER,
            )
            self._ts_body.grid(row=5, column=0, sticky="ew", padx=10, pady=(12, 0))
            self._ts_body.columnconfigure(0, weight=1)

            # Init state
            self._ts_game = None
            self._ts_packages = None
            self._ts_entry = None
            self._ts_schema = None
            self._ts_job = False
            self._ts_after = None

            self.views[self.TS_VIEW] = self._ts_view
            self._nx_build_card(self._ts_view, 3)

        # Switch to the view
        self.switch_view(self.TS_VIEW)

        # Update if the game changed
        if game["id"] != self._ts_game:
            self._ts_game = game["id"]
            self._ts_packages = None
            self._nx_refresh()
            self._ts_sub.configure(
                text=f"Mods for {game['name']} from Thunderstore, the free mod site. Goop installs BepInEx (the mod loader) for you."
            )
        if self._ts_packages is None:
            self._ts_load(game)

    def _ts_note(self, text):
        for child in self._ts_body.winfo_children():
            child.destroy()
        note = ctk.CTkLabel(
            self._ts_body,
            text=text,
            font=(UI_FONT, 13),
            text_color=TEXT_MUTED,
            wraplength=700,
            justify="left",
        )
        note.grid(row=0, column=0, padx=18, pady=18, sticky="w")

    def _ts_load(self, game):
        def worker():
            try:
                schema = ts.load_schema()
                entry = ts.game_entry(schema, game)
                if entry is None:
                    self._ui_call(
                        lambda: self._ts_note(f"{game['name']} has no mods on Thunderstore.")
                    )
                    return
                packages = ts.fetch_packages(entry)

                def done():
                    if self._ts_game == game["id"]:
                        self._ts_schema = schema
                        self._ts_entry = entry
                        self._ts_packages = packages
                        self._ts_fill()

                self._ui_call(done)
            except RuntimeError as err:
                msg = str(err)
                self._ui_call(lambda: self._ts_note(msg))

        threading.Thread(target=worker, daemon=True).start()

    def _ts_search_later(self):
        if self._ts_after:
            self.after_cancel(self._ts_after)
        self._ts_after = self.after(300, self._ts_fill)

    def _ts_fill(self):
        if self._ts_packages is None or not self._ts_body.winfo_exists():
            return

        for child in self._ts_body.winfo_children():
            child.destroy()

        installed = ts.installed_mods(self._ts_game)
        row = 0

        if installed:
            section_lbl = ctk.CTkLabel(
                self._ts_body,
                text="Installed",
                font=(UI_FONT, 15, "bold"),
                text_color=TEXT,
                anchor="w",
            )
            section_lbl.grid(row=row, column=0, sticky="w", padx=18, pady=(16, 4))
            row += 1

            for full_name, rec in sorted(
                installed.items(), key=lambda kv: kv[1]["name"].lower()
            ):
                frame = ctk.CTkFrame(
                    self._ts_body,
                    fg_color="transparent",
                    corner_radius=0,
                    border_width=0,
                )
                frame.grid(row=row, column=0, sticky="ew", padx=18, pady=6)
                frame.columnconfigure(0, weight=1)
                frame.columnconfigure(1, weight=0)

                label = ctk.CTkLabel(
                    frame,
                    text=f"{rec['name'].replace('_', ' ')}  {rec['version']}",
                    font=(UI_FONT, 13),
                    text_color=TEXT,
                )
                label.grid(row=0, column=0, sticky="w")

                if not self._ts_job:
                    remove_btn = ctk.CTkButton(
                        frame,
                        text="Remove",
                        fg_color=SURFACE_2,
                        text_color=TEXT,
                        hover_color=HOVER_BG,
                        width=90,
                        height=28,
                        command=lambda fn=full_name: self._ts_remove(fn),
                    )
                    remove_btn.grid(row=0, column=1, sticky="e")

                row += 1

        # Find mods section
        section_lbl = ctk.CTkLabel(
            self._ts_body,
            text="Find mods",
            font=(UI_FONT, 15, "bold"),
            text_color=TEXT,
            anchor="w",
        )
        section_lbl.grid(row=row, column=0, sticky="w", padx=18, pady=(16, 4))
        row += 1

        results = ts.search(
            self._ts_packages,
            self._ts_search.get().strip(),
            SORTS[self._ts_sort_var.get()],
        )[: self.TS_SHOWN]

        if not results:
            no_lbl = ctk.CTkLabel(
                self._ts_body,
                text="No mods match.",
                font=(UI_FONT, 13),
                text_color=TEXT_MUTED,
            )
            no_lbl.grid(row=row, column=0, padx=18, pady=6, sticky="w")
            row += 1

        for pkg in results:
            frame = ctk.CTkFrame(
                self._ts_body,
                fg_color="transparent",
                corner_radius=0,
                border_width=0,
            )
            frame.grid(row=row, column=0, sticky="ew", padx=18, pady=6)
            frame.columnconfigure(0, weight=1)
            frame.columnconfigure(1, weight=0)

            name_lbl = ctk.CTkLabel(
                frame,
                text=pkg["name"].replace("_", " "),
                height=20,
                font=(UI_FONT, 13, "bold"),
                text_color=TEXT,
            )
            name_lbl.grid(row=0, column=0, sticky="w")

            owner_lbl = ctk.CTkLabel(
                frame,
                text=f"by {pkg['owner']} · {self._ts_count(pkg['downloads'])} downloads",
                height=18,
                font=(UI_FONT, 12),
                text_color=TEXT_FAINT,
            )
            owner_lbl.grid(row=1, column=0, sticky="w")

            desc_lbl = ctk.CTkLabel(
                frame,
                text=pkg["description"],
                font=(UI_FONT, 12),
                text_color=TEXT_MUTED,
                wraplength=620,
                justify="left",
                anchor="w",
            )
            desc_lbl.grid(row=2, column=0, sticky="w")

            if pkg["full_name"] in installed:
                inst_lbl = ctk.CTkLabel(
                    frame,
                    text="Installed",
                    font=(UI_FONT, 13),
                    text_color=TEXT_MUTED,
                )
                inst_lbl.grid(row=0, column=1, rowspan=3, sticky="ne", padx=(12, 0))
            else:
                ctk.CTkButton(
                    frame, text="Install", fg_color=ACCENT, text_color=BLACK, hover_color=ACCENT_HOVER,
                    width=96, height=28, font=(UI_FONT, 13, "bold"),
                    state="disabled" if self._ts_job else "normal",
                    command=lambda p=pkg: self._ts_install(p),
                ).grid(row=0, column=1, rowspan=3, sticky="ne", padx=(12, 0))
            row += 1

    @staticmethod
    def _ts_count(n):
        if n >= 1_000_000:
            return f"{n / 1_000_000:.1f}M"
        if n >= 1000:
            return f"{n // 1000}K"
        return str(n)

    def _ts_install(self, pkg):
        """Install a Thunderstore package and its dependencies."""
        if self._ts_job:
            return
        game = self._active_library_game()
        folder = self.active_game_folder()
        if not game or not folder:
            self._goop_dialog(
                "Get mods",
                "Goop doesn't know where this game is installed. Edit the game in the Library and set its folder.",
                ("OK",),
            )
            return

        installed = ts.installed_mods(game["id"])
        order, missing = ts.resolve(self._ts_packages, pkg["full_name"], installed)
        if missing:
            self._goop_dialog(
                "Can't install",
                f"Thunderstore no longer has: {', '.join(missing)}",
                ("OK",),
            )
            return

        if len(order) > 1:
            names = ", ".join(p["name"] for p in order[:-1])
            if (
                self._goop_dialog(
                    "Install mods",
                    f"{pkg['name']} also needs: {names}. Install them too?",
                    ("Install", "Cancel"),
                )
                != 0
            ):
                return

        self._ts_job = True
        self._ts_cancel = False
        self._ts_fill()

        def worker():
            error = False
            try:
                for i, p in enumerate(order):
                    def progress(done, total, p=p, i=i):
                        percent = (done * 100 // total) if total else 0
                        self._ui_call(
                            lambda p=p, i=i, percent=percent: self._ts_status.configure(
                                text=f"Installing {p['name']} ({i + 1}/{len(order)})… {percent}%"
                            )
                        )

                    ts.install(
                        folder,
                        game["id"],
                        p,
                        self._ts_entry,
                        self._ts_schema,
                        progress=progress,
                        cancelled=lambda: self._ts_cancel,
                    )
                    self._ui_call(
                        lambda p=p: self.log(
                            f"🧩 Installed {p['name']} {p['version']} from Thunderstore"
                        )
                    )
            except RuntimeError as err:
                error = True
                msg = str(err)
                self._ui_call(lambda: self._goop_dialog("Install stopped", msg, ("OK",)))
            finally:
                self._ts_job = False
                self._ui_call(lambda: self._ts_status.configure(text=""))
                self._ui_call(self._ts_fill)
                if not error:
                    # Check if any installed mod is a loader
                    for p in order:
                        if ts.installed_mods(game["id"]).get(p["full_name"], {}).get(
                            "loader"
                        ):
                            self._ui_call(lambda: self._ts_loader_note(game))
                            break

        threading.Thread(target=worker, daemon=True).start()

    def _ts_loader_note(self, game):
        """Show a note for non-Windows systems about Steam launch options."""
        if IS_WINDOWS:
            return
        if game.get("run_with") == "Steam":
            msg = (
                'BepInEx (the mod loader) is installed. On Linux, Steam must be told to load it: '
                "in Steam, right-click the game > Properties > Launch options, and paste:\n\n"
                'WINEDLLOVERRIDES="winhttp=n,b" %command%'
            )
            if (
                self._goop_dialog(
                    "One more step in Steam",
                    msg,
                    ("Copy and close", "Close"),
                )
                == 0
            ):
                self.clipboard_clear()
                self.clipboard_append('WINEDLLOVERRIDES="winhttp=n,b" %command%')

    def _ts_remove(self, full_name):
        """Remove a Thunderstore mod from the game."""
        game = self._active_library_game()
        folder = self.active_game_folder()
        if not game or not folder:
            return
        rec = ts.installed_mods(game["id"]).get(full_name, {})
        name = rec.get("name", full_name)
        extra = " Mods that need it will stop working." if rec.get("loader") else ""
        if (
            self._goop_dialog(
                "Remove mod",
                f"Remove {name} from {game['name']}?{extra}",
                ("Remove", "Cancel"),
            )
            != 0
        ):
            return
        try:
            ts.uninstall(folder, game["id"], full_name)
            self.log(f"🗑 Removed {name}")
        except OSError as err:
            self._goop_dialog("Could not remove", str(err), ("OK",))
        self._ts_fill()
