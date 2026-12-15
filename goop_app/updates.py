"""Port and Goop update notices. Part of the GoopLauncher window class."""
import os
import re
import shlex
import shutil
import subprocess
import tempfile
import threading
import urllib.request
import customtkinter as ctk
from goop_app.system import IS_WINDOWS
from goop_app.common import (
    _note_error,
    ACCENT,
    ACCENT_HOVER,
    APP_ROOT,
    BLACK,
    HOVER_BG,
    SURFACE_2,
    TEXT,
    TEXT_MUTED,
    UI_FONT,
    IS_APPIMAGE,
    GOOP_RELEASE_API,
    GOOP_VERSION,
    LARP_RELEASES_API,
    PORTS_DIR,
    PRESETS,
)
from goop_app.common import LARP_PRESET


class Updates:
    UPDATE_RETRY_MS = 15 * 60 * 1000  # offline at start: look again this much later
    UPDATE_RETRIES = 3

    def _retry_update_check(self, start):
        """A check couldn't reach the internet: try again a bit later, a few times at most. Worker thread."""
        tries = getattr(self, "_update_retries", {})
        self._update_retries = tries
        tries[start] = tries.get(start, 0) + 1
        if tries[start] <= self.UPDATE_RETRIES:
            self._ui_call(lambda: self.after(self.UPDATE_RETRY_MS, getattr(self, start)))

    # ---------- Port update notice ----------
    def _start_port_update_check(self):
        """Look for a newer version of the installed port, once per start (on the UI thread)."""
        choice = self.preset_var.get()
        port_path = self.path_entry.get().strip()
        channel = self.release_channel_var.get()
        if choice == LARP_PRESET:
            parent = os.path.join(PORTS_DIR, "LarpCity")
            relative = os.path.relpath(port_path, parent) if port_path else ".."
            if relative.startswith(".."):
                return  # not a Goop-installed LarpCity release
            installed = relative.split(os.sep)[0]
            threading.Thread(target=self._check_larp_update, args=(installed, channel), daemon=True).start()
        elif choice in PRESETS and choice != "Custom URL" and os.path.isdir(os.path.join(port_path, ".git")) and shutil.which("git"):
            threading.Thread(target=self._check_git_port_update, args=(choice, port_path), daemon=True).start()

    def _check_larp_update(self, installed, channel):
        try:
            releases = self._http_json(LARP_RELEASES_API)
            release, asset = self._select_larp_release(releases if isinstance(releases, list) else [], channel)
        except OSError:
            return self._retry_update_check("_start_port_update_check")  # offline: that's normal, no need to log it
        except Exception:
            _note_error()
            return  # GitHub sent something odd: try again next start
        if not release or not asset:
            return
        tag = release.get("tag_name") or release.get("name") or ""
        number = lambda text: tuple(int(part) for part in re.findall(r"\d+", text))
        if tag and number(tag) and number(installed) and number(tag) > number(installed):  # never offer an older one
            self._port_update = {"port": "LarpCity", "version": tag, "kind": "release"}
            self.log(f"⬆️ LarpCity {tag} is out (you have {installed}). Update it from the GTA VI page in your Library.")

    def _check_git_port_update(self, choice, folder):
        try:
            local = subprocess.run(["git", "-C", folder, "rev-parse", "HEAD"], capture_output=True, text=True, timeout=10)
            remote = subprocess.run(["git", "-C", folder, "ls-remote", "origin", "HEAD"], capture_output=True, text=True, timeout=20,
                                    stdin=subprocess.DEVNULL, env=dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="",
                                                                       SSH_ASKPASS="", GIT_SSH_COMMAND="ssh -o BatchMode=yes"))
        except (OSError, subprocess.SubprocessError):
            return
        if remote.returncode != 0:
            return self._retry_update_check("_start_port_update_check")  # probably offline
        newest = remote.stdout.split()[0] if remote.returncode == 0 and remote.stdout.split() else ""
        if local.returncode == 0 and newest and newest != local.stdout.strip():
            self._port_update = {"port": choice, "version": "A new version", "kind": "git"}
            self.log(f"⬆️ {choice} has new changes. Update it from the GTA VI page in your Library.")

    def _play_port_update(self):
        update = getattr(self, "_port_update", None)
        if not update:
            return self.switch_view("🧰 Setup", section="port")
        with self.operation_lock:
            if self.active_operation is not None:
                return self.log("⚠️ Something else is running. Try the port update when it's done.")
        self.switch_view("🧰 Setup", section="port")
        self._port_update = None  # the install below shows its own progress and result

        def install():
            if update["kind"] == "release":
                self.auto_setup_selected_port()  # installs the newest release next to the old one
            else:
                self.install_runner()  # git pull

        gta_saves = os.path.abspath(os.path.expanduser(self.gta_path("save"))) if self.gta_path("save") else None

        def backup_then_install():
            """Keep a copy of the saves first, in case the new version treats them differently."""
            try:
                # GTA VI's saves, even if the Saves page shows another game right now.
                backup = self.backup_saves("before-update", gta_saves, note=f"Before {update['port']} {update['version']}",
                                           backup_dir=self.GTA_BACKUP_DIR) if gta_saves else None
                if backup:
                    self.log(f"💾 Saves backed up before the update: {os.path.basename(backup)}")
            except Exception as exc:
                self.log(f"⚠️ Couldn't back up saves before the update: {exc}")
            self._ui_call(install)

        threading.Thread(target=backup_then_install, daemon=True).start()

    # ---------- Goop update notice ----------
    def _goop_updates_by_git(self):
        return os.path.isdir(os.path.join(APP_ROOT, ".git")) and bool(shutil.which("git"))

    def _start_update_check(self):
        # A copy with a .git folder but no git program (common on Windows) checks releases too.
        self._set_update_state("checking")
        worker = self._check_for_goop_update if self._goop_updates_by_git() else self._check_goop_release
        threading.Thread(target=worker, daemon=True).start()

    def _set_update_state(self, state):
        """none / checking / newest / found / offline: shown in Settings > Updates. Any thread."""
        self._goop_update_state = state
        if hasattr(self, "update_status_label"):
            self._ui_call(self._refresh_update_card)

    UPDATE_STATUS_TEXT = {
        "none": "Not checked yet.",
        "checking": "Checking for a newer Goop…",
        "newest": "You have the newest Goop.",
        "found": "A newer Goop is ready. Click Update Goop; Goop restarts by itself.",
        "offline": "Couldn't reach GitHub. Check your internet, then try again.",
    }

    def _build_setup_update(self, view):
        """Settings > Updates: the version, a Check now button and Update Goop."""
        self.section_header(view, "Updates", "Goop looks for a newer version each time it opens. You can also check yourself.")
        card = self.create_card(view, None, 2)
        card.grid_columnconfigure(0, weight=1)
        source = ("the AppImage on GitHub" if IS_APPIMAGE else
                  "git (this copy was cloned)" if self._goop_updates_by_git() else "the releases on GitHub")
        ctk.CTkLabel(card, text=f"You have Goop {GOOP_VERSION}. Updates come from {source}.", text_color=TEXT,
                     anchor="w", font=(UI_FONT, 13, "bold")).grid(row=0, column=0, columnspan=3, sticky="w", padx=18, pady=(14, 2))
        self.update_status_label = ctk.CTkLabel(card, text="", text_color=TEXT_MUTED, anchor="w", font=(UI_FONT, 12))
        self.update_status_label.grid(row=1, column=0, sticky="w", padx=18, pady=(0, 14))
        self.update_check_btn = ctk.CTkButton(card, text="Check now", width=120, height=34, fg_color=SURFACE_2,
                                              text_color=TEXT, hover_color=HOVER_BG, font=(UI_FONT, 12, "bold"),
                                              command=self._start_update_check)
        self.update_check_btn.grid(row=1, column=1, padx=(0, 8), pady=(0, 14))
        self.update_now_btn = ctk.CTkButton(card, text="Update Goop", width=130, height=34, fg_color=ACCENT,
                                            text_color=BLACK, hover_color=ACCENT_HOVER, font=(UI_FONT, 12, "bold"),
                                            command=self.update_goop)
        self.update_now_btn.grid(row=1, column=2, padx=(0, 18), pady=(0, 14))
        self._refresh_update_card()

    def _refresh_update_card(self):
        state = getattr(self, "_goop_update_state", "none")
        if getattr(self, "_goop_update_count", 0):
            state = "found"
        self.update_status_label.configure(text=self.UPDATE_STATUS_TEXT[state],
                                           text_color=ACCENT if state == "found" else TEXT_MUTED)
        self.update_check_btn.configure(state="disabled" if state == "checking" else "normal")
        self.update_now_btn.configure(state="normal" if state == "found" else "disabled")

    @staticmethod
    def _git(*args, timeout=30):
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GIT_ASKPASS="", SSH_ASKPASS="",
                   GIT_SSH_COMMAND="ssh -o BatchMode=yes")
        return subprocess.run(["git", "-C", APP_ROOT, *args], capture_output=True, text=True,
                              timeout=timeout, env=env, stdin=subprocess.DEVNULL)

    def _check_for_goop_update(self):
        """Runs in a thread at startup: fetch quietly and count commits Goop doesn't have yet."""
        try:
            if self._git("fetch", "--quiet").returncode != 0:
                self._set_update_state("offline")
                return self._retry_update_check("_start_update_check")  # offline or no access: stay quiet
            result = self._git("rev-list", "--count", "HEAD..@{u}")
            count = int(result.stdout.strip() or 0) if result.returncode == 0 else 0
        except (OSError, ValueError, subprocess.SubprocessError):
            return self._set_update_state("offline")
        self._set_update_state("found" if count else "newest")
        if count:
            self._goop_update_count = count
            self.log(f"⬆️ A Goop update is available ({count} new change{'s' if count != 1 else ''}). "
                     "Click Update Goop on the Library page.")
            self._ui_call(self.show_library_update)
            self._ui_call(lambda: self.status_version_label.configure(
                text=f"Goop {GOOP_VERSION}  ·  update available"))

    def _check_goop_release(self):
        """Goop copies without git (Download ZIP): look for a newer GitHub release. Worker thread."""
        try:
            release = self._http_json(GOOP_RELEASE_API)
        except OSError:
            self._set_update_state("offline")
            return self._retry_update_check("_start_update_check")
        except Exception:
            _note_error()
            return self._set_update_state("offline")

        tag = release.get("tag_name") or ""
        zip_url = release.get("zipball_url") or ""
        if not tag or not zip_url:
            return self._set_update_state("newest")

        tag_nums = tuple(int(x) for x in re.findall(r"\d+", tag))
        version_nums = tuple(int(x) for x in re.findall(r"\d+", GOOP_VERSION))
        if tag_nums <= version_nums:
            return self._set_update_state("newest")

        appimage = next((a.get("browser_download_url") for a in release.get("assets") or []
                         if str(a.get("name", "")).endswith("x86_64.AppImage")), None)
        if IS_APPIMAGE and not appimage:
            return self._set_update_state("newest")  # the AppImage isn't up yet: wait for it
        self._goop_release = {"version": tag.lstrip("vV"), "zip": zip_url, "appimage": appimage}
        self._goop_update_count = 1
        self._set_update_state("found")
        self.log(f"⬆️ Goop {self._goop_release['version']} is out (you have {GOOP_VERSION}). Click Update Goop on the Library page.")
        self._ui_call(self.show_library_update)
        self._ui_call(lambda: self.status_version_label.configure(text=f"Goop {GOOP_VERSION}  ·  update available"))

    def _install_goop_appimage(self, release):
        '''Goop running as an AppImage: download the release's .AppImage over the running one.
        Returns None when it worked, otherwise what went wrong. Worker thread.'''
        target = os.environ.get('APPIMAGE')
        if not target:
            return "Goop doesn't know where its AppImage is."
        url = release.get('appimage')
        if not url:
            return "This release has no AppImage yet."
        tmp = target + '.new'
        try:
            req = urllib.request.Request(url, headers={'User-Agent': f'GoopLauncher/{GOOP_VERSION}'})
            with urllib.request.urlopen(req, timeout=60) as resp, open(tmp, 'wb') as f:
                shutil.copyfileobj(resp, f)
            if os.path.getsize(tmp) <= 1_000_000:
                os.remove(tmp)
                return "The download didn't look like Goop."
            with open(tmp, 'rb') as f:
                header = f.read(4)
            if header != b'\x7fELF':
                os.remove(tmp)
                return "The download didn't look like Goop."
            os.chmod(tmp, 0o755)
            os.replace(tmp, target)
        except Exception as exc:
            try:
                os.remove(tmp)
            except OSError:
                pass
            return str(exc) or type(exc).__name__
        return None

    def _install_goop_release(self, release):
        """Download a release and copy it over this Goop folder; personal data is never touched.
        Returns None when it worked, otherwise what went wrong. Worker thread."""
        try:
            with tempfile.TemporaryDirectory(prefix="goop-update-") as tmp:
                zip_path = os.path.join(tmp, "goop.zip")
                req = urllib.request.Request(
                    release["zip"],
                    headers={"User-Agent": f"GoopLauncher/{GOOP_VERSION}"}
                )
                with urllib.request.urlopen(req, timeout=60) as resp, open(zip_path, "wb") as f:
                    shutil.copyfileobj(resp, f)

                staging = os.path.join(tmp, "new")
                self._safe_extract_zip(zip_path, staging)

                entries = os.listdir(staging)
                if len(entries) != 1 or not os.path.isdir(os.path.join(staging, entries[0])):
                    return "The download didn't look like Goop."
                source = os.path.join(staging, entries[0])

                if not os.path.isfile(os.path.join(source, "GoopLauncher.py")):
                    return "The download didn't look like Goop."

                KEEP = {
                    "config.json", "library.json", "owned-games.json", "logs", "Saves", "Mods",
                    "performance", "covers", "ports", "runners", "gog", "thunderstore",
                    "nexus", "inbox", "shaders"
                }

                for root, dirs, files in os.walk(source):
                    rel = os.path.relpath(root, source)
                    parts = [] if rel == "." else rel.split(os.sep)
                    for file in files:
                        if not parts and (file == "GoopLauncher.py" or file in KEEP):
                            continue
                        if parts and parts[0] in KEEP:
                            continue
                        dest_dir = os.path.join(APP_ROOT, rel)
                        os.makedirs(dest_dir, exist_ok=True)
                        shutil.copy2(os.path.join(root, file), os.path.join(dest_dir, file))

                # Copy GoopLauncher.py last
                src = os.path.join(source, "GoopLauncher.py")
                dest = os.path.join(APP_ROOT, "GoopLauncher.py")
                shutil.copy2(src, dest)
        except Exception as exc:  # offline, a broken download, a full disk…
            return str(exc) or type(exc).__name__
        return None

    def update_goop(self):
        with self.operation_lock:
            busy = self.active_operation is not None
        if busy:
            self.log("⚠️ Wait until the game or task is finished, then update Goop.")
            return
        if getattr(self, "_goop_updating", False):
            return
        self._goop_updating = True
        self.log("⬆️ Updating Goop…")
        release = getattr(self, "_goop_release", None)
        if release:
            def release_worker():
                error = (self._install_goop_appimage if IS_APPIMAGE else self._install_goop_release)(release)
                self._goop_updating = False
                if error:
                    return self.log(f"❌ Couldn't update Goop: {error}\n"
                                    "   Download the newest " + ("AppImage" if IS_APPIMAGE else "ZIP")
                                    + " from github.com/seniorgoop/Goop-Launcher/releases instead.")
                self.log(f"✅ Goop {release['version']} is in. Restarting…")
                self._goop_release, self._goop_update_count = None, 0

                def restart():
                    self._restart_after_exit = True
                    self.on_closing()
                self._ui_call(lambda: self.after(1200, restart))
            threading.Thread(target=release_worker, daemon=True).start()
            return

        def worker():
            try:
                result = self._git("pull", "--ff-only", "--quiet", timeout=120)
            except (OSError, subprocess.SubprocessError) as exc:
                result, error = None, str(exc)
            self._goop_updating = False
            if result is not None and result.returncode == 0:
                self.log("✅ Goop is up to date. Restarting…")
                self._goop_update_count = 0

                def restart():
                    self._restart_after_exit = True
                    self.on_closing()
                self._ui_call(lambda: self.after(1200, restart))
            else:
                detail = (result.stderr.strip().splitlines() or [""])[-1] if result is not None else error
                self.log(f"❌ Couldn't update Goop automatically: {detail}\n"
                         + (f'   Run this in PowerShell instead: git -C "{APP_ROOT}" pull' if IS_WINDOWS else
                            f"   Run this in a terminal instead: cd {shlex.quote(APP_ROOT)} && git pull"))

        threading.Thread(target=worker, daemon=True).start()
