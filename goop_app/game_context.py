"""Which game the Mods and Saves pages are showing: GTA VI (built in) or a game from the Library."""
import os
import customtkinter as ctk
from goop_app.common import (
    GOOP_SAVES_DIR,
    GOOP_MODS_DIR,
    INPUT_BG,
    SURFACE_2,
    HOVER_BG,
    TEXT,
    UI_FONT,
)
from goop_app.system import user_data_dir
from goop_app import library


class GameContext:
    GTA_ID = "gta"
    GTA_LABEL = "GTA VI"
    GTA_BACKUP_DIR = os.path.join(GOOP_SAVES_DIR, "Backups")
    GTA_MOD_SETS_FILE = os.path.join(user_data_dir(), "mod_sets.json")

    def _init_game_context(self):
        self.active_game_id = self.GTA_ID
        self._gta_paths = None  # dict {"mods": str, "save": str} while a library game is active, else None
        self.active_game_var = ctk.StringVar(value=self.GTA_LABEL)
        self._game_menus = []
        self.gta_launch = "Port"  # how GTA VI starts: "Port" or "Steam" (Edit GTA VI in the Library)

    def _active_library_game(self):
        if self.active_game_id != self.GTA_ID:
            return library.find_game(self.library_games, self.active_game_id)
        return None

    def _game_label(self, game):
        name = game["name"]
        # Check for duplicate names
        duplicate = any(g["name"] == name and g["id"] != game["id"] for g in self.library_games)
        if duplicate:
            return f"{name} ({game['id'][:4]})"
        return name

    def _game_choices(self):
        choices = [(self.GTA_LABEL, self.GTA_ID)]
        # Sort library games by name lowercase
        lib_games = sorted(self.library_games, key=lambda g: g["name"].lower())
        for game in lib_games:
            label = self._game_label(game)
            choices.append((label, game["id"]))
        return choices

    def game_picker(self, parent):
        labels = [label for label, _ in self._game_choices()]
        menu = ctk.CTkOptionMenu(
            parent,
            variable=self.active_game_var,
            values=labels,
            width=200,
            height=36,
            fg_color=INPUT_BG,
            button_color=SURFACE_2,
            button_hover_color=HOVER_BG,
            text_color=TEXT,
            font=(UI_FONT, 13),
            dynamic_resizing=False,
            command=self._on_game_picked,
        )
        self._game_menus.append(menu)
        return menu

    def refresh_game_pickers(self):
        labels = [label for label, _ in self._game_choices()]
        for menu in self._game_menus:
            if menu.winfo_exists():
                menu.configure(values=labels)
        if self.active_game_id != self.GTA_ID:
            if not library.find_game(self.library_games, self.active_game_id):
                self.switch_active_game(self.GTA_ID)
                return
        # Set the active label
        for label, gid in self._game_choices():
            if gid == self.active_game_id:
                self.active_game_var.set(label)
                break

    def _on_game_picked(self, label):
        for lbl, gid in self._game_choices():
            if lbl == label:
                self.switch_active_game(gid)
                break

    @staticmethod
    def _set_entry(entry, text):
        entry.delete(0, "end")
        if text:  # inserting "" would hide the entry's grey hint
            entry.insert(0, text)

    def _stash_active_paths(self):
        mods = self.mods_path_entry.get().strip()
        save = self.save_path_entry.get().strip()
        if self.is_gta_active():
            self._gta_paths = {"mods": mods, "save": save}
        else:
            game = self._active_library_game()
            if game:
                game["mods_dir"] = mods
                game["save_dir"] = save
                self._save_library()

    def switch_active_game(self, game_id):
        if game_id == self.active_game_id:
            # Just update the label
            for label, gid in self._game_choices():
                if gid == game_id:
                    self.active_game_var.set(label)
                    break
            return

        self._stash_active_paths()

        if game_id == self.GTA_ID:
            if self._gta_paths:
                self._set_entry(self.mods_path_entry, self._gta_paths.get("mods", ""))
                self._set_entry(self.save_path_entry, self._gta_paths.get("save", ""))
            self._gta_paths = None
        else:
            game = library.find_game(self.library_games, game_id)
            if not game:
                return
            self._set_entry(self.mods_path_entry, game.get("mods_dir", ""))
            self._set_entry(self.save_path_entry, game.get("save_dir", ""))

        self.active_game_id = game_id
        self.SAVE_BACKUP_DIR = self._backup_dir_for(game_id)
        self.MOD_SETS_FILE = self._mod_sets_file_for(game_id)

        # Update the label
        for label, gid in self._game_choices():
            if gid == game_id:
                self.active_game_var.set(label)
                break

        if hasattr(self, "_refresh_mod_set_menu"):
            self._refresh_mod_set_menu()
        if hasattr(self, "mods_list"):
            self.refresh_mods()
        if hasattr(self, "saves_list"):
            self.refresh_saves()
        if getattr(self, "_diag_has_run", False):
            self.run_compatibility_check()  # Troubleshoot shows the picked game's checks
        if hasattr(self, "_fit_setup_rail_to_game"):
            self._fit_setup_rail_to_game()

    def _backup_dir_for(self, game_id):
        if game_id == self.GTA_ID:
            return self.GTA_BACKUP_DIR
        game = library.find_game(self.library_games, game_id)
        if game:
            folder = os.path.join(
                GOOP_SAVES_DIR,
                "Other games",
                library.safe_slug(game["name"]) + "-" + game_id[:6],
                "Backups",
            )
        else:
            folder = os.path.join(GOOP_SAVES_DIR, "Other games", game_id, "Backups")
        return folder

    def _mod_sets_file_for(self, game_id):
        if game_id == self.GTA_ID:
            return self.GTA_MOD_SETS_FILE
        return os.path.join(user_data_dir(), "mod_sets", f"{game_id}.json")

    def gta_path(self, kind):
        if self._gta_paths is not None:
            return self._gta_paths.get(kind, "")
        entry = self.mods_path_entry if kind == "mods" else self.save_path_entry
        return entry.get().strip()

    def set_gta_path(self, kind, value):
        if self._gta_paths is not None:
            self._gta_paths[kind] = value
        else:
            entry = self.mods_path_entry if kind == "mods" else self.save_path_entry
            self._set_entry(entry, value)

    def is_gta_active(self):
        return self.active_game_id == self.GTA_ID

    def active_game_folder(self):
        if self.is_gta_active():
            value = self.game_folder_entry.get().strip()
        else:
            game = self._active_library_game()
            if not game:
                return ""
            value = game.get("install_dir") or (
                os.path.dirname(game["exe"]) if game.get("exe") else ""
            )
        return os.path.abspath(os.path.expanduser(value)) if value else ""

    def default_mods_folder(self):
        if self.is_gta_active():
            return GOOP_MODS_DIR
        game = self._active_library_game()
        if not game:
            return GOOP_MODS_DIR
        return os.path.join(GOOP_MODS_DIR, library.safe_slug(game["name"]))
