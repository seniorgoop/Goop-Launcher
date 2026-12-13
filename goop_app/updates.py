"""Port and Goop update notices. Part of the GoopLauncher window class."""
import os
import re
import shlex
import shutil
import subprocess
import threading
from goop_app.system import IS_WINDOWS
from goop_app.common import (
    _note_error,
    APP_ROOT,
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
            self.log(f"⬆️ LarpCity {tag} is out (you have {installed}). Update it from Next up on the GTA VI page.")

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
            self.log(f"⬆️ {choice} has new changes. Update it from Next up on the GTA VI page.")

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
    def _start_update_check(self):
        if os.path.isdir(os.path.join(APP_ROOT, ".git")) and shutil.which("git"):
            threading.Thread(target=self._check_for_goop_update, daemon=True).start()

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
                return self._retry_update_check("_start_update_check")  # offline or no access: stay quiet
            result = self._git("rev-list", "--count", "HEAD..@{u}")
            count = int(result.stdout.strip() or 0) if result.returncode == 0 else 0
        except (OSError, ValueError, subprocess.SubprocessError):
            return
        if count:
            self._goop_update_count = count
            self.log(f"⬆️ A Goop update is available ({count} new change{'s' if count != 1 else ''}). "
                     "Click Update Goop on the Library page.")
            self._ui_call(self.show_library_update)
            self._ui_call(lambda: self.status_version_label.configure(
                text=f"Goop {GOOP_VERSION}  ·  update available"))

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
