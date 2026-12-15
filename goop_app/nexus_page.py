"""Nexus Mods card on the Get mods page, and nxm:// downloads into the picked game's Mods folder."""
import os
import sys
import threading
import time
import webbrowser
import urllib.parse
from tkinter import filedialog

import customtkinter as ctk

from goop_app.common import (goop_command, 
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
    GOOP_SCRIPT,
    LAUNCH_OPTIONS,
)
from goop_app.system import IS_WINDOWS, windowless_python
from goop_app import nexus, inbox, library, vault


class NexusPage:
    """Mixin providing Nexus Mods integration."""

    def _nx_build_card(self, parent, row):
        """Build the Nexus Mods card UI."""
        self._nx_card = ctk.CTkFrame(
            parent,
            fg_color=CARD_BG,
            corner_radius=14,
            border_width=1,
            border_color=CARD_BORDER,
        )
        self._nx_card.grid(row=row, column=0, sticky="ew", padx=10, pady=(4, 8))
        self._nx_card.columnconfigure(0, weight=1)

        head = ctk.CTkFrame(self._nx_card, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=18, pady=(14, 4))
        head.columnconfigure(0, weight=1)

        ctk.CTkLabel(
            head,
            text="Nexus Mods",
            font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold"),
            text_color=TEXT,
        ).pack(side="left")

        self._nx_status = ctk.CTkLabel(
            head,
            text="",
            font=(UI_FONT, 13),
            text_color=TEXT_MUTED,
        )
        self._nx_status.pack(side="left", padx=(12, 0))

        self._nx_row = ctk.CTkFrame(self._nx_card, fg_color="transparent")
        self._nx_row.grid(row=1, column=0, sticky="w", padx=18, pady=4)

        self._nx_hint = ctk.CTkLabel(
            self._nx_card,
            text="",
            font=(UI_FONT, 13),
            text_color=TEXT_MUTED,
            wraplength=700,
            justify="left",
            anchor="w",
        )
        self._nx_hint.grid(row=2, column=0, sticky="w", padx=18, pady=(2, 14))

        self._nx_account = None
        self._nx_domain = None
        self._nx_registered = False
        self._nx_refresh()

    def _nx_button(self, text, command, accent=False):
        """Create a button in the Nexus row."""
        font = (UI_FONT, 13, "bold") if accent else (UI_FONT, 13)
        fg_color = ACCENT if accent else SURFACE_2
        hover_color = ACCENT_HOVER if accent else HOVER_BG
        text_color = BLACK if accent else TEXT
        button = ctk.CTkButton(
            self._nx_row,
            text=text,
            command=command,
            height=32,
            font=font,
            fg_color=fg_color,
            hover_color=hover_color,
            text_color=text_color,
        )
        button.pack(side="left", padx=(0, 8))
        return button

    def _nx_refresh(self):
        """Refresh Nexus account status."""
        key = nexus.get_key()
        game = library.find_game(self.library_games, self._ts_game) if self._ts_game else None
        if not key:
            self._nx_account = None
            self._nx_show()
            return

        self._nx_status.configure(text="Checking your account…")

        def worker():
            try:
                account = nexus.validate(key)
                domain = (
                    nexus.find_domain(nexus.games(key), game["name"])
                    if game
                    else None
                )
                error = None
            except RuntimeError as exc:
                account = None
                domain = None
                error = str(exc)
            registered = inbox.nxm_registered()

            def done():
                self._nx_account = account
                self._nx_domain = domain
                self._nx_registered = registered
                self._nx_show(error)

            self._ui_call(done)

        threading.Thread(target=worker, daemon=True).start()

    def _nx_show(self, error=None):
        """Update the Nexus UI based on current state."""
        for child in self._nx_row.winfo_children():
            child.destroy()

        if self._nx_account is None:
            status_text = error or "Not connected"
            self._nx_status.configure(text=status_text)

            if nexus.SSO_SLUG:
                self._nx_button("Log in with Nexus", self._nx_sso, accent=True)
            self._nx_key = ctk.CTkEntry(
                self._nx_row,
                width=320,
                height=32,
                show="•",
                placeholder_text="Paste your personal API key",
                fg_color=INPUT_BG,
                border_color=BORDER_COLOR,
            )
            self._nx_key.pack(side="left", padx=(0, 8))

            self._nx_button("Get my key", lambda: webbrowser.open(nexus.KEY_PAGE))
            self._nx_button("Connect", self._nx_connect)

            game = library.find_game(self.library_games, self._ts_game) if self._ts_game else None
            if game:
                self._nx_button(f"Browse {game['name']} mods", self._nx_browse)
                self._nx_button("Add downloaded mod", self._nx_add_downloaded, accent=True)

            hint = (
                "No key needed: press Browse, open a mod's Files tab, press Manual download, "
                "then press Add downloaded mod and pick the file. Goop unpacks it into this game's Mods folder.\n"
                "With your personal API key (Get my key, then paste it here) Mod Manager Download installs mods for you."
            )
            self._nx_hint.configure(text=hint)
        else:
            name = self._nx_account.get("name", "Unknown")
            premium = self._nx_account.get("premium", False)
            status_text = f"Connected as {name}" + (" (Premium)" if premium else "") + f" · key {vault.mask(nexus.get_key())}"
            if not vault.available():
                status_text += " · kept until Goop closes" 
            self._nx_status.configure(text=status_text)

            game = library.find_game(self.library_games, self._ts_game) if self._ts_game else None
            if game:
                self._nx_button(f"Browse {game['name']} mods", self._nx_browse, accent=True)
                self._nx_button("Add downloaded mod", self._nx_add_downloaded)

            if self._nx_registered:
                self._nx_button("✓ Nexus downloads open Goop", lambda: None).configure(state="disabled")
            else:
                self._nx_button("Let Nexus downloads open Goop", self._nx_register)

            self._nx_button("Disconnect", self._nx_disconnect)

            hint = (
                "On a mod's page, open the Files tab and press Mod Manager Download. "
                "Goop downloads the mod and unpacks it into this game's Mods folder."
            )
            if game and not self._nx_domain:
                hint += f"\nGoop couldn't find {game['name']} on Nexus Mods by its name, so Browse opens a search."
            self._nx_hint.configure(text=hint)

    def _nx_browse(self):
        """Open Nexus Mods page for the current game."""
        game = library.find_game(self.library_games, self._ts_game) if self._ts_game else None
        if not game:
            return
        if self._nx_domain:
            url = f"https://www.nexusmods.com/{self._nx_domain}/mods/"
        else:
            url = "https://www.nexusmods.com/search/?gsearch=" + urllib.parse.quote(game["name"])
        webbrowser.open(url)

    def _nx_add_downloaded(self):
        """Unpack mod files downloaded by hand from Nexus into the picked game's Mods folder."""
        game = library.find_game(self.library_games, self._ts_game) if self._ts_game else None
        if not game:
            return
        files = filedialog.askopenfilenames(
            title=f"Choose the mod you downloaded for {game['name']}",
            initialdir=os.path.expanduser("~/Downloads"),
            filetypes=[("Mod archives", "*.zip *.7z *.rar"), ("All files", "*")])
        if not files:
            return
        self.switch_active_game(game["id"])
        if not self.mods_path_entry.get().strip():
            self._set_entry(self.mods_path_entry, self.default_mods_folder())
        folder, problem = self._mods_dirs()
        if folder is None:
            self._goop_dialog("Mods folder", f"{game['name']}: {problem} (Mods tab)", ("OK",))
            return

        def failed(message):
            self.log(f"❌ Could not add the mod: {message}")
            self._nx_say("")
            self._goop_dialog("Could not add the mod", message, ("OK",))

        def worker():
            for path in files:
                name = os.path.splitext(os.path.basename(path))[0]
                self._ui_call(lambda n=name: self._nx_say(f"Unpacking {n}…"))
                try:
                    target = nexus.install(path, folder, name)
                except (RuntimeError, OSError) as exc:
                    self._ui_call(lambda m=f"{name}: {exc}": failed(m))
                    continue
                self.log(f"🧩 Added {name} to {game['name']}: {target}")
                self._ui_call(lambda n=name: self._nx_say(f"Added {n}"))
            self._ui_call(self.refresh_mods)
        threading.Thread(target=worker, daemon=True).start()

    def _nx_connect(self):
        """Validate and store the entered Nexus API key."""
        key = self._nx_key.get().strip()
        if not key:
            return
        self._nx_status.configure(text="Checking the key…")

        def worker():
            try:
                nexus.validate(key)
                saved = nexus.set_key(key)
                if not saved:
                    self.log("⚠️ Nexus Mods: " + vault.why_not())
                self._ui_call(lambda: (self._nx_key.delete(0, "end"), self._nx_refresh()))
            except RuntimeError as exc:
                msg = str(exc)
                self._ui_call(lambda: self._nx_status.configure(text=msg))

        threading.Thread(target=worker, daemon=True).start()

    def _nx_sso(self):
        """Log in through the Nexus website; the key comes back over Nexus's login socket."""
        self._nx_status.configure(text="Finish logging in in your browser…")

        def worker():
            try:
                key = nexus.sso_login(webbrowser.open)
                if key and not nexus.set_key(key):
                    self.log("⚠️ Nexus Mods: " + vault.why_not())
                self._ui_call(self._nx_refresh)
            except RuntimeError as exc:
                msg = str(exc)
                self._ui_call(lambda: self._nx_status.configure(text=msg))

        threading.Thread(target=worker, daemon=True).start()

    def _nx_disconnect(self):
        """Clear the stored Nexus API key."""
        nexus.clear_key()
        self._nx_refresh()

    def _nx_register(self):
        """Register Goop as a Nexus download handler."""
        python = windowless_python() if IS_WINDOWS else sys.executable
        problem = inbox.register_nxm(python, GOOP_SCRIPT) if IS_WINDOWS else inbox.register_nxm(*goop_command())
        if problem:
            self._goop_dialog("Nexus downloads", problem, ("OK",))
        self._nx_refresh()

    def _start_nexus(self):
        """Start Nexus handling."""
        self._nx_busy = False
        self._nx_queue = []
        inbox.take()
        if LAUNCH_OPTIONS.get("nxm"):
            self.after(1500, lambda: self.nexus_handle_link(LAUNCH_OPTIONS["nxm"]))
        self.after(1000, self._inbox_tick)

    def _inbox_tick(self):
        """Process inbox messages."""
        if self.closing:
            return
        try:
            for msg in inbox.take():
                self.deiconify()
                self.lift()
                self.focus_force()
                if msg.get("big_screen"):
                    self.open_big_screen()
                if msg.get("nxm"):
                    self.nexus_handle_link(msg["nxm"])
                elif msg.get("game"):
                    self.switch_view("📚 Library")
                    self.play_library_game(msg["game"])
        except Exception as exc:
            self.log(f"⚠️ Couldn't handle a request from another Goop: {exc}")
        finally:
            self.after(1000, self._inbox_tick)

    def _nx_say(self, text):
        """Update Nexus status label."""
        if hasattr(self, "_nx_status") and self._nx_status.winfo_exists():
            self._nx_status.configure(text=text)

    def nexus_handle_link(self, url):
        """Handle a Nexus Mods link."""
        link = nexus.parse_nxm(url)
        if not link:
            self._goop_dialog("Nexus Mods", "That isn't a Nexus Mods download link.", ("OK",))
            return
        key = nexus.get_key()
        if not key:
            self._goop_dialog(
                "Nexus Mods",
                "Connect your Nexus Mods account first: open Mods › Get mods, paste your API key and press Connect. Then press Mod Manager Download again.",
                ("OK",),
            )
            return
        if self._nx_busy:
            self._nx_queue.append(url)
            self.log("⬇ Nexus download queued.")
            return
        self._nx_busy = True
        threading.Thread(target=self._nx_fetch_info, args=(link, key), daemon=True).start()

    def _nx_next(self):
        """Proceed to next queued Nexus download."""
        self._nx_busy = False
        if self._nx_queue:
            self.nexus_handle_link(self._nx_queue.pop(0))

    def _nx_fail(self, message):
        """Handle a Nexus download failure."""
        self.log(f"❌ Nexus download failed: {message}")
        self._nx_say("")
        self._goop_dialog("Nexus download failed", message, ("OK",))
        self._nx_next()

    def _nx_fetch_info(self, link, key):
        """Fetch mod and file info from Nexus."""
        try:
            game_list = nexus.games(key)
            entry = next((g for g in game_list if g["domain"] == link["domain"]), {"domain": link["domain"], "name": link["domain"]})
            mod = nexus.mod_info(key, link["domain"], link["mod_id"])
            info = nexus.file_info(key, link["domain"], link["mod_id"], link["file_id"])
        except Exception as exc:  # anything left unhandled would leave Nexus downloads stuck as busy
            msg = str(exc)
            self._ui_call(lambda: self._nx_fail(msg))
            return
        matches = [g for g in self.library_games if nexus.find_domain([entry], g["name"])]
        mod_name = mod.get("name") or info.get("name") or "mod"
        file_title = info.get("name") or ""
        name = mod_name if file_title in ("", mod_name, "Main File") else f"{mod_name} - {file_title}"
        self._ui_call(lambda: self._nx_pick_folder(link, key, entry, matches, name, info.get("file_name") or f"{link['file_id']}.zip"))

    def _nx_pick_folder(self, link, key, entry, matches, name, file_name):
        """Prompt user to pick a folder for the download."""
        if not matches:
            self._nx_fail(f"None of the games in your Library is {entry['name']}. Add it to the Library first, then press Mod Manager Download again.")
            return
        game = next((g for g in matches if g["id"] == self.active_game_id), matches[0])
        self.switch_active_game(game["id"])
        if not self.mods_path_entry.get().strip():
            self._set_entry(self.mods_path_entry, self.default_mods_folder())
        folder, problem = self._mods_dirs()
        if folder is None:
            self._nx_fail(f"{game['name']}: {problem} (Mods tab)")
            return
        self.log(f"⬇ Downloading {name} from Nexus Mods for {game['name']}…")
        threading.Thread(
            target=self._nx_download,
            args=(link, key, game, folder, name, file_name),
            daemon=True,
        ).start()

    def _nx_download(self, link, key, game, folder, name, file_name):
        """Download, unpack and install a Nexus mod."""
        dest = os.path.join(nexus.NEXUS_DIR, "downloads", nexus.safe_name(file_name))
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        last = [0.0]

        def progress(done, total):
            now = time.monotonic()
            if now - last[0] < 0.4:
                return
            last[0] = now
            text = f"Downloading {name}: {done * 100 // total}%" if total else f"Downloading {name}: {done // 1048576} MB"
            self._ui_call(lambda: self._nx_say(text))

        try:
            url = nexus.download_url(key, link)
            nexus.download(url, dest, progress=progress)
            self._ui_call(lambda: self._nx_say(f"Unpacking {name}…"))
            target = nexus.install(dest, folder, name)
            nexus.record(game["id"], {
                "domain": link["domain"],
                "mod_id": link["mod_id"],
                "file_id": link["file_id"],
                "name": name,
                "file": file_name,
                "folder": target,
            })
        except (RuntimeError, OSError) as exc:
            msg = str(exc)
            self._ui_call(lambda: self._nx_fail(msg))
            return
        finally:
            try:
                os.remove(dest)
            except OSError:
                pass

        def done():
            self.log(f"🧩 Installed {name} into {target}")
            self._nx_say(f"Installed {name}")
            self.refresh_mods()
            if self._goop_dialog(
                "Mod installed",
                f"{name} is in {game['name']}'s Mods folder:\n{target}",
                ("Show mods", "OK"),
            ) == 0:
                self.switch_view("🧩 Mods")
            self._nx_next()

        self._ui_call(done)