"""The Mods page and save backups. Part of the GoopLauncher window class."""
import customtkinter as ctk
import glob
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import threading
import zipfile
from datetime import datetime
from tkinter import filedialog, messagebox
from goop_app import cloud_saves
from goop_app.common import (
    ACCENT,
    ACCENT_HOVER,
    DATA_ROOT,
    BLACK,
    BORDER_COLOR,
    CARD_BG,
    CARD_BORDER,
    DANGER_SOFT,
    DIVIDER,
    GOOP_MODS_DIR,
    GOOP_SAVES_DIR,
    HOVER_BG,
    INPUT_BG,
    PORTS_DIR,
    RUNNERS_DIR,
    SURFACE_2,
    TEXT,
    TEXT_FAINT,
    TEXT_MUTED,
    UI_FONT,
    WARNING,
)
from goop_app.system import IS_WINDOWS, user_data_dir
from goop_app import library


class ModsAndSaves:
    def _game_related_roots(self):
        roots = []
        game = self._active_library_game()
        if game is not None:
            # The picked Library game's own folder and Proton folder come first (Browse starts there).
            roots += [self.active_game_folder(), library.prefix_for(game)]
            if game.get("steam_appid"):
                roots += [os.path.join(lib, "steamapps", "compatdata", game["steam_appid"]) for lib in library.steam_library_dirs()]
        roots += [DATA_ROOT, PORTS_DIR, RUNNERS_DIR, os.path.expanduser("~/.local/share/larp"),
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
        (below your home folder) names GTA VI, Rockstar, a known port or the picked Library game."""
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
        markers = list(self.GAME_PATH_MARKERS)
        game = self._active_library_game()
        if game is not None:
            name = re.sub(r"[^a-z0-9]", "", game["name"].casefold())
            if len(name) >= 4:
                markers.append(name)
        return any(marker.replace(" ", "") in part for part in compact for marker in markers)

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
        self.game_picker(actions).pack(side="left", padx=(0, 12))
        ctk.CTkButton(actions, text="🌐 Get mods", width=120, height=40, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      font=(UI_FONT, 13, "bold"), command=self.show_thunderstore).pack(side="left", padx=(0, 8))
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
        # Mod sets: which mods are on, saved under a name and switched to in one pick.
        self.mod_set_var = ctk.StringVar(value=self.MOD_SET_PROMPT)
        self.mod_set_menu = ctk.CTkOptionMenu(list_card, variable=self.mod_set_var, width=190, height=34, values=[self.MOD_SET_PROMPT],
                                              fg_color=INPUT_BG, button_color=SURFACE_2, button_hover_color=HOVER_BG,
                                              text_color=TEXT, font=(UI_FONT, 12), command=self._on_mod_set_pick)
        self.mod_set_menu.grid(row=0, column=0, sticky="e", padx=(18, 18 + 260 + 10), pady=(14, 6))  # left of the search box
        self._refresh_mod_set_menu()
        self.mods_search_entry.bind("<KeyRelease>", lambda _event: self._render_mods())
        self.mods_list = ctk.CTkFrame(list_card, fg_color="transparent", height=1)
        self.mods_list.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 14))
        self.mods_list.grid_columnconfigure(0, weight=1)
        self._mods_items = []
        self._mods_scanning = False
        self._mods_busy = False

    MOD_SETS_FILE = os.path.join(user_data_dir(), "mod_sets.json")
    MOD_SET_PROMPT = "Mod sets"
    MOD_SET_SAVE = "Save as a new set…"
    MOD_SET_DELETE = "Delete a set…"

    def _load_mod_sets(self):
        """{set name: [mod names switched on]} from MOD_SETS_FILE; {} when missing or unreadable."""
        try:
            with open(self.MOD_SETS_FILE, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            return {}
        if not isinstance(data, dict):
            return {}
        return {str(name): [str(mod) for mod in mods] for name, mods in data.items() if isinstance(mods, list)}

    def _save_mod_sets(self, sets):
        try:
            os.makedirs(os.path.dirname(self.MOD_SETS_FILE), exist_ok=True)
            temp = self.MOD_SETS_FILE + ".tmp"
            with open(temp, "w", encoding="utf-8") as handle:
                json.dump(sets, handle, indent=2)
            os.replace(temp, self.MOD_SETS_FILE)
        except OSError as exc:
            messagebox.showerror("Mod sets", f"Couldn't save your mod sets: {exc}")

    def _refresh_mod_set_menu(self):
        sets = sorted(self._load_mod_sets(), key=str.casefold)
        self.mod_set_menu.configure(values=sets + [self.MOD_SET_SAVE] + ([self.MOD_SET_DELETE] if sets else []))
        self.mod_set_var.set(self.MOD_SET_PROMPT)

    def _on_mod_set_pick(self, choice):
        sets = self._load_mod_sets()
        try:
            if choice == self.MOD_SET_SAVE:
                self._save_current_mod_set(sets)
            elif choice == self.MOD_SET_DELETE:
                self._delete_mod_set(sets)
            elif choice in sets:
                self._switch_to_mod_set(choice, sets[choice])
        finally:
            self._refresh_mod_set_menu()

    def _save_current_mod_set(self, sets):
        on = sorted(item["name"] for item in self._mods_items if item["enabled"])
        name = self._ask_text("Save mod set", f"A name for the {len(on)} mod{'' if len(on) == 1 else 's'} switched on now, like “Story”.")
        name = " ".join((name or "").split())[:40]
        if not name or name in (self.MOD_SET_PROMPT, self.MOD_SET_SAVE, self.MOD_SET_DELETE):
            return
        if name in sets and self._goop_dialog("Mod sets", f"Replace your set “{name}”?", ("Replace", "Cancel"), default=0, cancel=1) != 0:
            return
        sets[name] = on
        self._save_mod_sets(sets)
        self.log(f"🧩 Saved mod set “{name}” ({len(on)} switched on).")

    def _delete_mod_set(self, sets):
        names = sorted(sets, key=str.casefold)
        if not names:
            return
        if len(names) <= 5:  # the dialog holds at most 5 choices
            choice = self._goop_dialog("Delete a mod set", "Which set? Your mods stay as they are.", tuple(names) + ("Cancel",),
                                       default=len(names), cancel=len(names))
            match = names[choice] if choice < len(names) else None
        else:
            typed = " ".join((self._ask_text("Delete a mod set", "Type the name of the set to delete. Your mods stay as they are.") or "").split())
            if not typed:
                return
            match = next((name for name in names if name.casefold() == typed.casefold()), None)
            if match is None:
                messagebox.showwarning("Mod sets", f"There is no set called “{typed}”.")
                return
        if match is not None:
            del sets[match]
            self._save_mod_sets(sets)
            self.log(f"🗑 Deleted mod set “{match}”.")

    def _switch_to_mod_set(self, name, mods):
        if self._mods_busy:
            return
        on, off, missing, problems = self._apply_mod_set(set(mods))
        self.log(f"🧩 Switched to mod set “{name}”: {on} switched on, {off} switched off.")
        if missing:
            self.log(f"   Not installed anymore: {', '.join(missing[:8])}{' …' if len(missing) > 8 else ''}")
        if problems:
            messagebox.showwarning("Mod sets", "Some mods couldn't be switched:\n\n" + "\n".join(problems[:8]))
        self.refresh_mods()

    def _apply_mod_set(self, wanted):
        """Switch on exactly the mods named in wanted. Returns (switched on, switched off, missing names, problems)."""
        folder, disabled = self._mods_dirs()
        if folder is None:
            return 0, 0, [], [disabled]

        def names_in(directory):
            if not os.path.isdir(directory):
                return set()
            try:
                listed = os.listdir(directory)
            except OSError:
                return set()
            skip_readme = os.path.abspath(directory) == os.path.abspath(GOOP_MODS_DIR)
            return {name for name in listed if not name.startswith(".") and not (skip_readme and name == "README.txt")}

        on_names, off_names = names_in(folder), names_in(disabled)
        switched_on = switched_off = 0
        problems = []
        moves = [(name, folder, disabled, False) for name in on_names - wanted]
        moves += [(name, disabled, folder, True) for name in off_names & wanted]
        for name, source_dir, target_dir, turning_on in sorted(moves):
            target = os.path.join(target_dir, name)
            if os.path.lexists(target):
                problems.append(f"{name}: another item with that name is already there")
                continue
            try:
                os.makedirs(target_dir, exist_ok=True)
                os.replace(os.path.join(source_dir, name), target)
            except OSError as exc:
                problems.append(f"{name}: {exc}")
                continue
            if turning_on:
                switched_on += 1
            else:
                switched_off += 1
        missing = sorted(wanted - on_names - off_names)
        return switched_on, switched_off, missing, problems

    def _browse_mods_folder(self):
        self._browse_game_folder_into(self.mods_path_entry, f"Choose the mods folder for {self.active_game_var.get()}")
        self.refresh_mods()

    def _browse_game_folder_into(self, entry, title):
        """Folder picker that only accepts game/port/prefix/Goop folders."""
        start = next((root for root in self._game_related_roots() if os.path.isdir(root)), os.path.expanduser("~"))
        chosen = filedialog.askdirectory(title=title, initialdir=start)
        if not chosen:
            return False
        if not self._is_game_related_folder(chosen):
            name = self.active_game_var.get()
            messagebox.showwarning(
                f"Not a {name} folder",
                (f"{chosen} isn't part of GTA VI, a port, {'' if IS_WINDOWS else 'a Wine prefix '}or Goop.\n\n" if self.is_gta_active() else
                 f"{chosen} isn't inside {name}'s folder or its Proton folder, and its path doesn't name the game.\n\n") +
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
        game_dir = self.active_game_folder()
        if folder in {"/", home} or folder == game_dir or os.path.isfile(os.path.join(folder, "game_scarlett_master.exe")):
            # Switching mods off moves items; never do that in home, / or the game's own folder.
            return None, "Use a dedicated mods folder, not your home folder, / or the main game folder."
        if not self._is_game_related_folder(folder):
            return None, (f"{folder} isn't part of {self.active_game_var.get()}{', a port' if self.is_gta_active() else ''} or Goop. Choose the mods folder inside your game "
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
                        # Unpack into a hidden folder first: a damaged ZIP leaves nothing behind.
                        staging = tempfile.mkdtemp(prefix='.goop-add-', dir=mods_folder)
                        try:
                            self._safe_extract_zip(source, staging)
                            # Many archives wrap everything in one folder; unwrap it.
                            inner = [entry for entry in os.listdir(staging) if not entry.startswith("__MACOSX")]
                            if len(inner) == 1 and os.path.isdir(os.path.join(staging, inner[0])):
                                content = os.path.join(staging, inner[0])
                            else:
                                content = staging
                                os.chmod(staging, 0o755)  # mkdtemp makes it private
                            os.replace(content, target)
                        finally:
                            shutil.rmtree(staging, ignore_errors=True)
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
                    if isinstance(exc, (zipfile.BadZipFile, EOFError)):
                        exc = "the ZIP is damaged or not really a ZIP. Try downloading it again."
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
    PLAY_BACKUPS_KEPT = 3  # made every half hour while the game runs
    SAVE_BACKUP_MAX_BYTES = 2 * 1024 * 1024 * 1024

    def build_saves_view(self, view):
        """Setup > Saves: the game's save folder, recent saves and backups."""
        actions = self.section_header(view, "Saves", "Your progress, backed up. Pick the game first.")
        self.game_picker(actions).pack(side="left", padx=(0, 12))
        ctk.CTkButton(actions, text="Open folder", width=110, height=40, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      font=(UI_FONT, 13, "bold"), command=self._open_goop_saves_folder).pack(side="left", padx=(0, 8))
        ctk.CTkButton(actions, text="☁ Sync folder", width=120, height=40, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      font=(UI_FONT, 13, "bold"), command=self._pick_cloud_folder).pack(side="left", padx=(0, 8))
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

    def _find_library_save_folder(self, game):
        """Find for a Library game: look in its Proton folder, Steam Cloud and the usual places."""
        def worker():
            candidates = library.find_save_candidates(game)

            def done():
                if self._active_library_game() is not game:
                    return  # the player picked another game meanwhile
                if not candidates:
                    messagebox.showinfo(
                        "No save folder found yet",
                        f"Goop didn't find a save folder for {game['name']}. Games usually make it the first time they save. "
                        "Play once and try again, or use Browse.")
                    return
                self.save_path_entry.delete(0, "end")
                self.save_path_entry.insert(0, candidates[0])
                self._stash_active_paths()
                self.log(f"💾 Found the save folder of {game['name']}: {candidates[0]}")
                for other in candidates[1:4]:
                    self.log(f"   Also found: {other}")
                self.refresh_saves()
            self._ui_call(done)
        threading.Thread(target=worker, daemon=True).start()

    def _browse_save_folder(self):
        if self._browse_game_folder_into(self.save_path_entry, f"Choose the save folder for {self.active_game_var.get()}"):
            if self.is_gta_active():
                self._update_saves_link(self._save_dir())
            else:
                self._stash_active_paths()
        self.refresh_saves()

    SAVE_FOLDER_NAMES = ("gtavi", "gta6", "grandtheftautovi")

    def _find_save_folder_candidates(self, current_prefix=None):
        """Look for a GTA VI save folder inside the Wine prefixes Goop and the ports use."""
        if current_prefix is None:
            current_prefix = self.wineprefix_entry.get().strip()
        prefixes = []
        for candidate in [current_prefix, "~/.local/share/larp/pfx",
                          *glob.glob(os.path.join(DATA_ROOT, "prefixes", "*")),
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
        def modified(path):
            try:
                return os.path.getmtime(path)
            except OSError:
                return 0.0  # removed while we looked
        found.sort(key=modified, reverse=True)
        return self._port_save_folders() + [path for path in found if path not in self._port_save_folders()]

    @staticmethod
    def _port_save_folders():
        """Save folders ports keep outside the Wine prefix, e.g. LarpCity's
        ~/.local/share/larp/data/<title id>/saves (or $LARP_HOME/data/...)."""
        homes = [os.environ.get("LARP_HOME", ""), "~/.local/share/larp", os.path.join(PORTS_DIR, "VIctory-xmem", "local")]
        if IS_WINDOWS:
            # LarpCity keeps data in its own Larp folder; Vodka in %LOCALAPPDATA%\\vodka.
            homes += glob.glob(os.path.join(PORTS_DIR, "LarpCity", "*", "**", "Larp"), recursive=True)
            homes.append(os.path.join(os.environ.get("LOCALAPPDATA") or "~", "vodka"))
        found = []
        for home in homes:
            if not home:
                continue
            for path in glob.glob(os.path.join(os.path.abspath(os.path.expanduser(home)), "data", "*", "saves")):
                if os.path.isdir(path) and not os.path.islink(path) and path not in found:
                    found.append(path)
        return found

    def find_save_folder(self):
        game = self._active_library_game()
        if game is not None:
            return self._find_library_save_folder(game)
        candidates = self._find_save_folder_candidates()
        if not candidates:
            messagebox.showinfo(
                "No save folder found yet",
                ("Goop looked in the port's data folder (Larp\\data) and didn't find a GTA VI save folder.\n\n" if IS_WINDOWS else
                 "Goop looked in the port's data folder (~/.local/share/larp/data) and inside your Wine prefixes "
                 "(under Documents, Saved Games and AppData) and didn't find a GTA VI save folder.\n\n")
                + "The game usually creates it the first time it saves. Play once, then try again, or use Browse.",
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
            return None, f"Click Find, or Browse to the save folder of {self.active_game_var.get()}."
        folder = os.path.abspath(os.path.expanduser(raw))
        goop_saves = os.path.realpath(GOOP_SAVES_DIR)
        real = os.path.realpath(folder)
        if real == goop_saves or os.path.commonpath([real, os.path.realpath(self.SAVE_BACKUP_DIR)]) == os.path.realpath(self.SAVE_BACKUP_DIR):
            # Backups live in here, so backing it up would zip the backups into themselves.
            return None, ("That's Goop's own Saves folder, not the game's save folder. "
                          "Click Find automatically, or Browse to the GTA VI save folder"
                          + (" inside your port's folder." if IS_WINDOWS else " inside your Wine prefix."))
        if not self._is_game_related_folder(folder) and not self.is_gta_active():
            return None, (f"{folder} isn't inside {self.active_game_var.get()}'s folder or its Proton folder. "
                          "Goop only backs up saves inside the game's own folders. Click Find or Browse to fix it.")
        if not self._is_game_related_folder(folder):
            return None, (f"{folder} isn't a GTA VI save folder. Goop only backs up and lists saves inside the game, "
                          + ("a port or Goop." if IS_WINDOWS else "a port, a Wine prefix or Goop.")
                          + " Click Find automatically or Browse to fix it.")
        return folder, None

    BACKUP_NOTE_MAX = 60  # characters

    def backup_saves(self, kind="manual", folder=None, note="", backup_dir=None):
        """Zip the save folder. Returns the backup path, or None when there is nothing to back up.
        A note is kept as the zip's comment. Safe to call from a worker thread (it touches no widgets).
        A launch passes the folder it checked at Play and that game's backup_dir, so picking another
        game on the Saves page meanwhile can't send the backups to the wrong place."""
        if backup_dir is None:
            folder = folder or self._save_dir()
            if folder and not self._is_game_related_folder(folder):
                return None
        backup_dir = backup_dir or self.SAVE_BACKUP_DIR
        if not folder or not os.path.isdir(folder):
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
        os.makedirs(backup_dir, mode=0o700, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        final = os.path.join(backup_dir, f"{kind}-{stamp}.zip")
        counter = 1
        while os.path.exists(final):
            counter += 1
            final = os.path.join(backup_dir, f"{kind}-{stamp}-{counter}.zip")
        temp = final + ".part"
        try:
            skipped = []
            with zipfile.ZipFile(temp, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for path in files:
                    try:
                        archive.write(path, os.path.relpath(path, folder))
                    except FileNotFoundError:
                        continue  # the game swapped a temporary file while we looked: nothing to keep
                    except PermissionError:
                        skipped.append(os.path.relpath(path, folder))  # e.g. locked by the running game
                if len(skipped) == len(files):
                    raise RuntimeError("None of the save files could be read. If the game is running, try again after closing it.")
                if note:
                    archive.comment = note.encode("utf-8")[:500]
            os.chmod(temp, 0o600)
            os.replace(temp, final)
            if skipped:
                self.log(f"⚠️ {len(skipped)} save file(s) couldn't be read and aren't in this backup: "
                         + ", ".join(skipped[:5]) + (" …" if len(skipped) > 5 else ""))
        finally:
            if os.path.exists(temp):
                os.remove(temp)
        kept = {"auto": self.AUTO_BACKUPS_KEPT, "before-update": self.AUTO_BACKUPS_KEPT,
                "playing": self.PLAY_BACKUPS_KEPT}.get(kind)
        if kept:
            def age(path):  # oldest first; names alone misorder "-2" copies made in the same second
                try:
                    return os.path.getmtime(path), path
                except OSError:
                    return 0.0, path
            autos = sorted(glob.glob(os.path.join(backup_dir, f"{kind}-*.zip")), key=age)
            for old in autos[:-kept]:
                try:
                    os.remove(old)
                except OSError:
                    pass
        return final

    def _cloud_root(self):
        """Return the cloud sync root directory if set and exists."""
        root = getattr(self, "cloud_saves_dir", "")
        return root if root and os.path.isdir(root) else None

    def _cloud_pull_before_play(self, name, folder):
        """Check for newer cloud saves before starting a game."""
        root = self._cloud_root()
        if not root or not folder:
            return
        try:
            copy = cloud_saves.newer_copy(folder, root, name)
        except OSError as exc:
            self.log(f"⚠️ Couldn't check the sync folder: {exc}")
            return
        if copy:
            when = datetime.fromtimestamp(copy["saved"]).strftime("%d %b %H:%M")
            idx = self._goop_dialog(
                "Newer saves found",
                f"{copy['machine']} has newer saves for {name} (saved {when}).\n\n"
                "Use them? Goop backs up your saves on this PC first, so you can go back.",
                ("Use newer saves", "Keep mine")
            )
            if idx == 0:
                try:
                    backup = self.backup_saves("before-cloud", folder)
                    if backup:
                        self.log(f"💾 Saves on this PC backed up first: {os.path.basename(backup)}")
                    os.makedirs(folder, exist_ok=True)
                    self._safe_extract_zip(copy["zip"], folder)
                    self.log(f"☁ Got {name}'s saves from {copy['machine']}.")
                except Exception as exc:
                    self.log(f"❌ Couldn't use the synced saves: {exc}")
                    self._goop_dialog("Couldn't use the synced saves", str(exc), ("OK",))

    def _cloud_push_after_play(self, name, folder):
        """Push local saves to the cloud after a game ends."""
        root = self._cloud_root()
        if not root or not folder or not os.path.isdir(folder):
            return
        try:
            result = cloud_saves.push(folder, root, name)
        except Exception as exc:
            self.log(f"⚠️ Couldn't copy saves to the sync folder: {exc}")
            return
        if result == "pushed":
            self.log(f"☁ {name}'s saves copied to your sync folder.")

    def _pick_cloud_folder(self):
        """Let the user pick a cloud sync folder."""
        path = filedialog.askdirectory(
            title="Pick a folder that Dropbox, Syncthing or Nextcloud syncs",
            initialdir=self._cloud_root() or os.path.expanduser("~")
        )
        if not path:
            return
        self.cloud_saves_dir = path
        self.save_config()
        self.log(f"☁ Saves will be copied to {path}/Goop Saves after you play.")
        if hasattr(self, "saves_list"):
            self.refresh_saves()

    def backup_saves_now(self):
        folder, problem = self._save_dir_status()
        if not folder or not os.path.isdir(folder):
            messagebox.showwarning("Save folder", problem or f"{folder} doesn't exist.")
            return
        if self._saves_busy:
            return
        note = self._ask_text("Back up now", "An optional note, like “before the final mission”. Leave it empty to skip.")
        if note is None:
            return  # cancelled
        note = " ".join(note.split())[:self.BACKUP_NOTE_MAX]
        self._saves_busy = True
        self.backup_now_btn.configure(state="disabled", text="Backing up…")

        def worker():
            try:
                path = self.backup_saves("manual", folder, note)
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
            messagebox.showwarning("Game is running", "Close the game before restoring saves.")
            return
        if not messagebox.askyesno(
            "Restore this backup?",
            f"Restore saves from {backup['label']}"
            + (f" (“{backup['note']}”)" if backup.get("note") else "") + "?\n\nFiles in the backup replace the ones with the same name in your save folder. "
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
                if isinstance(exc, (zipfile.BadZipFile, EOFError)):
                    exc = "This backup is damaged, so nothing in your save folder was changed. Try an older backup."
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
            labels = {"auto": "Automatic", "playing": "While playing", "manual": "Manual", "before-restore": "Before restore",
                      "before-update": "Before update", "before-cloud": "Before synced saves"}
            for path in glob.glob(os.path.join(self.SAVE_BACKUP_DIR, "*.zip")):
                try:
                    info = os.stat(path)
                except OSError:
                    continue
                kind = next((key for key in ("before-restore", "before-update", "manual", "auto", "playing") if os.path.basename(path).startswith(key + "-")), "manual")
                when = datetime.fromtimestamp(info.st_mtime)
                try:
                    with zipfile.ZipFile(path) as archive:
                        note = archive.comment.decode("utf-8", "replace").strip()[:self.BACKUP_NOTE_MAX]
                except (OSError, zipfile.BadZipFile):
                    note = ""
                backups.append({"path": path, "size": info.st_size, "modified": info.st_mtime, "kind": labels[kind],
                                "note": note, "label": when.strftime("%b %d, %Y at %H:%M")})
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
            # Your note when there is one ("before the final mission"), else what made it.
            ctk.CTkLabel(self.backups_list, text=f"“{backup['note']}”" if backup.get("note") else backup["kind"], anchor="w",
                         text_color=TEXT_MUTED if backup.get("note") else TEXT_FAINT,
                         font=(UI_FONT, 12)).grid(row=index * 2, column=1, sticky="w", padx=18)
            ctk.CTkLabel(self.backups_list, text=self._human_size(backup["size"]), text_color=TEXT_FAINT,
                         font=(UI_FONT, 12)).grid(row=index * 2, column=2, padx=12)
            ctk.CTkButton(self.backups_list, text="Restore", width=80, height=30, fg_color="transparent", border_width=1,
                          border_color=BORDER_COLOR, text_color=TEXT_MUTED, hover_color=HOVER_BG,
                          command=lambda b=backup: self.restore_backup(b)).grid(row=index * 2, column=3, pady=7)
            ctk.CTkFrame(self.backups_list, height=1, fg_color=DIVIDER).grid(row=index * 2 + 1, column=0, columnspan=4, sticky="ew")
