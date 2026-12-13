"""Installing ports, building and running the game. Part of the GoopLauncher window class."""
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from datetime import datetime
from tkinter import filedialog, messagebox
from goop_app.common import (
    require_free_space,
    APP_ROOT,
    DANGER,
    DOWNLOADS_DIR,
    GOOP_VERSION,
    LARP_RELEASES_API,
    PORTS_DIR,
    PRESETS,
    RESOLUTION_LABELS,
    RUNNERS_DIR,
    SUCCESS,
    TEXT_MUTED,
    WARNING,
    _parse_env_text,
)
from goop_app.system import IS_WINDOWS, windows_gpu_vendor, windows_raise_tree_priority
from goop_app.system import OS_NAME
from goop_app.system import IS_LINUX, user_data_dir
from goop_app.common import LARP_PRESET, TEST_CHANNEL


class Installing:
    @staticmethod
    def _describe_graphics_settings(env):
        """e.g. "FSR balanced · 2560x1440 · 60 FPS cap" from the LarpCity or VIctory-xmem settings in use."""
        parts = []
        if "VICTORY_FSR" in env or env.get("VICTORY_OUTPUT"):
            if "VICTORY_FSR" in env:
                fsr = str(env.get("VICTORY_FSR") or "").strip()
                parts.append(f"FSR {fsr}" if fsr else "No upscaler")
            if env.get("VICTORY_OUTPUT"):
                parts.append(str(env["VICTORY_OUTPUT"]).strip())
            try:
                interval = float(env.get("VICTORY_FRAME_INTERVAL_MS") or 0)
            except ValueError:
                interval = 0
            if interval > 0:
                parts.append(f"{round(1000 / interval)} FPS cap")
            return " · ".join(parts)
        upscaler = str(env.get("LARP_UPSCALER") or "").strip()
        scale = str(env.get("LARP_UPSCALER_SCALE") or "").strip()
        if upscaler.lower() == "off":
            parts.append("No upscaler")
        elif upscaler:
            parts.append(f"{upscaler.upper()} {scale}".strip())
        if env.get("LARP_RESOLUTION"):
            parts.append(str(env["LARP_RESOLUTION"]).strip())
        if env.get("LARP_FRAME_RATE"):
            parts.append(f"{str(env['LARP_FRAME_RATE']).strip()} FPS cap")
        return " · ".join(parts)

    def browse_game_folder(self):
        folder = filedialog.askdirectory(title="Select the GTA VI installation folder")
        if not folder:
            return
        folder = os.path.abspath(os.path.expanduser(folder))
        self.game_folder_entry.delete(0, "end")
        self.game_folder_entry.insert(0, folder)

        # This launcher targets GTA VI's actual game process, not a separate launcher EXE.
        detected = self._find_gta_executable(folder)

        if detected:
            self.detected_exe = detected
            self.game_exe_entry.delete(0, "end")
            self.game_exe_entry.insert(0, detected)
            self.game_status.configure(text=f"✅ Found {os.path.basename(detected)}", text_color=SUCCESS)
            self.log(f"✨ Found game executable: {detected}")
        else:
            self.game_exe_entry.delete(0, "end")
            self.detected_exe = ""
            self.game_status.configure(text="⚠️ Folder selected; locate game_scarlett_master.exe", text_color=WARNING)
            self.log("ℹ️ Could not find game_scarlett_master.exe. Use Browse beside Game EXE and select that exact file.")
        self.save_config()

    def install_runner(self):
        """Clone a runner source repo or fast-forward an existing Git checkout."""
        choice = self.preset_var.get()
        url = self.custom_url_entry.get().strip() if choice == "Custom URL" else PRESETS.get(choice, "")
        if not url:
            self.log("❌ Enter a Git repository URL first.")
            return
        if not shutil.which("git"):
            self.log("❌ Git is not installed or is not on PATH.")
            return

        repo_name = url.rstrip("/").split("/")[-1].split("?")[0].removesuffix(".git")
        repo_name = re.sub(r"[^A-Za-z0-9._-]+", "_", repo_name)
        if repo_name in {"", ".", ".."}:
            self.log("❌ Could not determine a safe repository folder name from that URL.")
            return
        dest_dir = os.path.join(RUNNERS_DIR, repo_name)
        token = self._begin_operation("port download")
        if token is None:
            self.log("⚠️ Something else is running. Stop it before starting another task.")
            return

        self.runner_status.configure(text=f"⏳ Getting {choice} source...", text_color=WARNING)
        self.log(f"📦 Preparing source checkout: {url}")

        def worker():
            try:
                if os.path.isdir(os.path.join(dest_dir, ".git")):
                    command = ["git", "-C", dest_dir, "pull", "--ff-only"]
                    action = "Updating"
                elif os.path.exists(dest_dir):
                    raise RuntimeError(f"{dest_dir} exists but is not a Git checkout. Move it or choose another repository name.")
                else:
                    command = ["git", "clone", "--progress", url, dest_dir]
                    action = "Cloning"

                self.log(f"{action} {choice}...")
                code = self._run_tracked_command(token, command, cwd=RUNNERS_DIR, env=os.environ.copy())
                if token["cancel_requested"]:
                    raise RuntimeError("Operation cancelled.")
                if code != 0:
                    raise RuntimeError(f"Git exited with code {code}.")
                entry = self.find_runner_entry(dest_dir)
                self._ui_call(lambda: self._runner_source_ready(dest_dir, entry))
                self.log("✅ Download complete. Check the port's instructions and build it if they say to.")
            except Exception as exc:
                message = str(exc)
                self.log(f"❌ Download failed: {message}")
                self._ui_call(lambda msg=message: self.runner_status.configure(text=f"❌ {msg[:90]}", text_color=DANGER))
            finally:
                self._finish_operation(token)

        threading.Thread(target=worker, daemon=True).start()

    # ==================== AUTOMATIC PORT SETUP ====================
    def auto_setup_selected_port(self):
        """Install a supported Linux package or configure a documented port recipe."""
        choice = self.preset_var.get()
        if choice in {LARP_PRESET, "LarpCity (source)"} and self.release_channel_var.get() == TEST_CHANNEL:
            confirmed = messagebox.askyesno(
                "Install experimental LarpCity build?",
                f"This channel installs a pre-release {OS_NAME} test build. It may be less stable than the recommended stable release.\n\nContinue?",
            )
            if not confirmed:
                return
        elif choice == "VIctory-xmem":
            confirmed = messagebox.askyesno(
                "Install VIctory-xmem?",
                "VIctory-xmem runs on AMD RX 6000 or newer cards only.\n\nGoop downloads it and runs its setup, which builds its own "
                "graphics driver, Direct3D 12 layer and VIctory itself, only for this game. The first build can take 30 minutes "
                "or more and needs several GB of disk space. Afterwards Goop prepares the game's shaders once.\n\nContinue?",
            )
            if not confirmed:
                return
        self._setup_game_folder = self.game_folder_entry.get().strip()
        self._setup_existing_game_exe = self.game_exe_entry.get().strip()
        self._setup_release_channel = self.release_channel_var.get()
        self._setup_custom_url = self.custom_url_entry.get().strip()
        self._setup_wineprefix = self.wineprefix_entry.get().strip()
        self._setup_proton = self.proton_var.get()
        self._setup_console = self.console_var.get()
        self._setup_gameid = self.gameid_entry.get().strip() or "umu-default"
        token = self._begin_operation("automatic port setup")
        if token is None:
            self.log("⚠️ Another setup, build, update or launch is already running.")
            return

        self.auto_setup_btn.configure(state="disabled", text="Setting up...")
        self.runner_status.configure(text=f"⏳ Preparing {choice} for {OS_NAME}...", text_color=WARNING)
        self.log(f"🧰 Starting automatic setup for {choice}...")

        def worker():
            try:
                if choice in {LARP_PRESET, "LarpCity (source)"}:
                    self._auto_setup_larp(token)
                elif choice == "Vodka":
                    self._auto_setup_vodka(token)
                elif choice == "FoxHound":
                    self._auto_setup_foxhound(token)
                elif choice == "VIctory-xmem":
                    self._auto_setup_xmem(token)
                elif choice == "Custom URL":
                    self._auto_setup_custom(token)
                else:
                    raise RuntimeError(f"No setup recipe exists for {choice}.")
            except Exception as exc:
                message = str(exc)
                self.log(f"❌ Automatic setup failed: {message}")
                self._ui_call(lambda msg=message: self.runner_status.configure(text=f"❌ Setup failed: {msg[:100]}", text_color=DANGER))
            finally:
                self._finish_operation(token)
                self._ui_call(lambda: self.auto_setup_btn.configure(state="normal", text=self._auto_setup_label(self.preset_var.get())))

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _http_json(url):
        request = urllib.request.Request(
            url,
            headers={"User-Agent": f"GoopLauncher/{GOOP_VERSION}", "Accept": "application/vnd.github+json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code in (403, 429) and exc.headers.get("X-RateLimit-Remaining") == "0":
                reset = exc.headers.get("X-RateLimit-Reset")
                when = ""
                if reset and reset.isdigit():
                    when = " Try again after " + datetime.fromtimestamp(int(reset)).strftime("%H:%M") + "."
                raise RuntimeError("GitHub's API rate limit for your network has been reached (60 requests per hour without sign-in)." + when) from None
            raise RuntimeError(f"GitHub answered HTTP {exc.code} for {url}.") from None
        except urllib.error.URLError as exc:
            raise RuntimeError(f"Could not reach GitHub: {exc.reason}. Check your internet connection.") from None

    @staticmethod
    def _safe_extract_zip(archive_path, destination):
        """Extract a ZIP without path traversal or symlink writes."""
        destination = os.path.realpath(destination)
        os.makedirs(destination, exist_ok=True)
        total_uncompressed = 0
        with zipfile.ZipFile(archive_path, "r") as archive:
            infos = archive.infolist()
            if len(infos) > 50000:
                raise RuntimeError("The release archive contains an unexpectedly large number of files.")
            require_free_space(destination, sum(info.file_size for info in infos), "unpacking " + os.path.basename(archive_path))
            for info in infos:
                name = info.filename.replace("\\", "/")
                if not name or name.startswith("/") or re.match(r"^[A-Za-z]:", name):
                    raise RuntimeError(f"Unsafe path in ZIP archive: {info.filename}")
                target = os.path.realpath(os.path.join(destination, *name.split("/")))
                if os.path.commonpath([destination, target]) != destination:
                    raise RuntimeError(f"ZIP path escapes the install folder: {info.filename}")
                mode = (info.external_attr >> 16) & 0xFFFF
                if stat.S_ISLNK(mode):
                    raise RuntimeError(f"The release archive contains a symlink; refusing unsafe extraction: {info.filename}")
                total_uncompressed += info.file_size
                if total_uncompressed > 4 * 1024 * 1024 * 1024:
                    raise RuntimeError("The release archive expands beyond Goop's 4 GB safety limit.")
                if info.is_dir():
                    os.makedirs(target, exist_ok=True)
                    continue
                os.makedirs(os.path.dirname(target), exist_ok=True)
                with archive.open(info, "r") as source, open(target, "wb") as output:
                    shutil.copyfileobj(source, output, length=1024 * 1024)
                if mode & 0o111 or target.lower().endswith((".sh", ".appimage")):
                    try:
                        os.chmod(target, 0o755)
                    except OSError:
                        pass

    @staticmethod
    def _hash_file(path):
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            for chunk in iter(lambda: handle.read(1024 * 1024), b""):
                digest.update(chunk)
        return digest.hexdigest()

    @classmethod
    def _find_larp_entry(cls, root):
        """LarpCity's start file: bin\\larp.exe on Windows, the run.sh wrapper on Linux."""
        if not IS_WINDOWS:
            return cls._find_larp_linux_entry(root)
        found = []
        for current, dirs, files in os.walk(root):
            if os.path.relpath(current, root).count(os.sep) >= 6:
                dirs[:] = []
            if "larp.exe" in files and os.path.basename(current).lower() == "bin":
                found.append(os.path.join(current, "larp.exe"))
        return min(found, key=len) if found else ""

    @staticmethod
    def _find_larp_linux_entry(root):
        candidates = []
        for current, dirs, files in os.walk(root):
            depth = os.path.relpath(current, root).count(os.sep)
            if depth >= 6:
                dirs[:] = []
            if "run.sh" in files:
                run_path = os.path.join(current, "run.sh")
                score = 0
                if os.path.isfile(os.path.join(current, "common.sh")):
                    score += 10
                if os.path.isfile(os.path.join(current, "config.example.env")):
                    score += 5
                if os.path.basename(current).lower() == "linux":
                    score += 4
                if os.path.isfile(os.path.join(current, "README-LINUX.txt")):
                    score += 2
                candidates.append((score, run_path))
        if not candidates:
            return ""
        candidates.sort(key=lambda item: item[0], reverse=True)
        return candidates[0][1]

    @staticmethod
    def _find_gta_executable(game_dir):
        if not game_dir or not os.path.isdir(game_dir):
            return ""
        preferred = os.path.join(game_dir, "game_scarlett_master.exe")
        if os.path.isfile(preferred):
            return preferred
        # This title commonly keeps the actual executable in a child `game` folder.
        for child in ("game", "Game", "bin", "Bin"):
            candidate = os.path.join(game_dir, child, "game_scarlett_master.exe")
            if os.path.isfile(candidate):
                return candidate
        visited = 0
        for current, dirs, files in os.walk(game_dir):
            depth = os.path.relpath(current, game_dir).count(os.sep)
            dirs[:] = [d for d in dirs if d not in {".git", "cache", "shadercache", "__pycache__"}]
            if depth >= 5:
                dirs[:] = []
            visited += 1
            if visited > 1200:
                break
            if "game_scarlett_master.exe" in files:
                return os.path.join(current, "game_scarlett_master.exe")
        return ""

    @staticmethod
    def _release_is_linux_test(release):
        """Use the release title/tag as well as GitHub's prerelease flag.

        GitHub's prerelease flag is useful, but relying on it alone is brittle:
        upstream sometimes labels Linux test builds in the title/tag. Conversely,
        release notes can mention older tests, so the body is intentionally not
        used to decide the channel.
        """
        marker = " ".join(str(release.get(key) or "") for key in ("name", "tag_name")).lower()
        return bool(re.search(r"\btest\b|\bexperimental\b|\bpre[- ]?release\b|(?:^|[.\-_])rc(?:[.\-_]|$)|(?:^|[.\-_])beta(?:[.\-_]|$)", marker))

    def _larp_windows_asset_score(self, tokens):
        """How well a Windows LarpCity build suits this PC's graphics card (0 = not for it).
        LarpCity ships a default build (NVIDIA and others) plus AMD and Intel Arc builds."""
        if "windows" not in tokens or "linux" in tokens:
            return 0
        if not hasattr(self, "_gpu_vendor"):
            self._gpu_vendor = windows_gpu_vendor()
        mine = {"amd": "amd", "intel-arc": "arc", "nvidia": "nvidia"}.get(self._gpu_vendor, "")
        variant = next((name for name in ("amd", "arc", "nvidia") if name in tokens), "")
        if variant == mine and variant:
            return 12  # built for this card
        if not variant:
            return 10 if mine != "amd" and mine != "arc" else 5  # the default build, fine as a fallback
        return 0  # built for another maker's cards

    def _select_larp_release(self, releases, channel):
        testing = channel == TEST_CHANNEL
        matches = []
        for release in releases:
            if not isinstance(release, dict) or release.get("draft"):
                continue

            marked_test = self._release_is_linux_test(release)
            # Select the release channel from upstream's actual title/tag, not
            # GitHub's boolean `prerelease` bit alone. The latter has not been a
            # reliable discriminator for this project's unified Linux releases.
            # This also prevents a regular stable tag from disappearing simply
            # because GitHub metadata marks it unexpectedly.
            if testing and not marked_test:
                continue
            if not testing and marked_test:
                continue

            for asset in release.get("assets") or []:
                if not isinstance(asset, dict):
                    continue
                raw_name = str(asset.get("name") or "")
                tokens = re.findall(r"[a-z0-9]+", raw_name.lower())
                is_linux = "linux" in tokens or "proton" in tokens and "linux" in tokens
                is_full = "full" in tokens
                is_update = "update" in tokens
                is_zip = raw_name.lower().endswith(".zip")
                if IS_WINDOWS:
                    score = self._larp_windows_asset_score(tokens)
                    if score and is_full and not is_update and is_zip and asset.get("browser_download_url"):
                        matches.append((score, release, asset))
                    continue
                if is_linux and is_full and not is_update and is_zip and asset.get("browser_download_url"):
                    # Prefer the most explicit Linux/Proton naming if a release
                    # happens to attach multiple matching archives.
                    score = 0
                    if "linux" in tokens:
                        score += 10
                    if "proton" in tokens:
                        score += 2
                    matches.append((score, release, asset))

        # Newest release first; within a release, the build that suits this PC best.
        matches.sort(
            key=lambda item: (str(item[1].get("published_at") or ""), item[0]),
            reverse=True,
        )
        return (matches[0][1], matches[0][2]) if matches else (None, None)

    @staticmethod
    def _describe_larp_releases(releases):
        """Compact diagnostic inventory used when upstream metadata changes."""
        lines = []
        for release in releases[:12]:
            if not isinstance(release, dict):
                continue
            title = release.get("name") or release.get("tag_name") or "(untitled release)"
            flags = "pre-release" if release.get("prerelease") else "stable flag"
            linux_assets = [
                str(asset.get("name")) for asset in (release.get("assets") or [])
                if isinstance(asset, dict) and "linux" in str(asset.get("name") or "").lower()
            ]
            lines.append(f"{title} [{flags}]: {', '.join(linux_assets) if linux_assets else 'no Linux-named assets'}")
        return lines

    def _auto_setup_larp(self, token):
        channel = getattr(self, "_setup_release_channel", "Stable (recommended)")
        self.log(f"🔎 Checking official LarpCity {OS_NAME} releases ({channel})...")
        releases = self._http_json(LARP_RELEASES_API)
        if not isinstance(releases, list):
            raise RuntimeError("GitHub returned an unexpected release-feed response. Check the Activity Log and try again.")
        release, asset = self._select_larp_release(releases, channel)

        # GitHub's /releases endpoint and /releases/latest can briefly disagree
        # during publishing. For Stable only, consult the canonical latest tag
        # as a second source; it still has to contain a Linux FULL ZIP asset.
        if (not release or not asset) and channel != TEST_CHANNEL:
            try:
                latest = self._http_json("https://api.github.com/repos/larpcity/larp/releases/latest")
                if isinstance(latest, dict):
                    release, asset = self._select_larp_release([latest] + releases, channel)
            except Exception as fallback_error:
                self.log(f"ℹ️ GitHub latest-release fallback unavailable: {fallback_error}")

        if not release or not asset:
            self.log(f"⚠️ GitHub returned {len(releases)} release entries, but none matched the selected channel and {OS_NAME} FULL ZIP rules.")
            for diagnostic in self._describe_larp_releases(releases):
                self.log(f"   • {diagnostic}")
            raise RuntimeError(f"No matching official {OS_NAME} FULL ZIP was found. The release feed may have changed; the Activity Log now lists the assets Goop could see. No files were downloaded or changed.")

        tag = release.get("tag_name") or release.get("name") or "unknown"
        asset_name = os.path.basename(asset.get("name") or "larp-linux-FULL.zip")
        safe_tag = re.sub(r"[^A-Za-z0-9._-]+", "_", tag)
        install_parent = os.path.join(PORTS_DIR, "LarpCity")
        install_dir = os.path.join(install_parent, safe_tag)
        existing_entry = self._find_larp_entry(install_dir) if os.path.isdir(install_dir) else ""
        if existing_entry:
            self.log(f"✅ LarpCity {tag} is already installed; reusing it without overwriting your files.")
        else:
            os.makedirs(install_parent, exist_ok=True)
            os.makedirs(DOWNLOADS_DIR, exist_ok=True)
            archive_path = os.path.join(DOWNLOADS_DIR, asset_name)
            self.log(f"⬇ Downloading official LarpCity {tag} {OS_NAME} package ({asset.get('size', 0) / (1024 * 1024):.1f} MiB)...")
            self._download_to(asset["browser_download_url"], archive_path, token, "LarpCity package",
                              step=10, expected_size=int(asset.get("size") or 0))
        if not existing_entry:
            expected = (asset.get("digest") or "").lower().replace("sha256:", "").strip()
            if not expected:
                body = release.get("body") or ""
                match = re.search(re.escape(asset_name) + r"[^\n]{0,120}?([a-fA-F0-9]{64})", body, re.IGNORECASE)
                if match:
                    expected = match.group(1).lower()
            if expected:
                actual = self._hash_file(archive_path)
                if actual != expected:
                    try:
                        os.remove(archive_path)  # Never leave a corrupt/tampered archive in the cache.
                    except OSError:
                        pass
                    raise RuntimeError(f"SHA-256 verification failed for {asset_name}. The download was deleted and nothing was installed.")
                self.log("🔐 SHA-256 verified against the release metadata.")
            else:
                self.log("⚠️ This GitHub asset did not expose a SHA-256 digest; continuing with safe ZIP validation.")

            staging = tempfile.mkdtemp(prefix=".install-", dir=install_parent)
            try:
                self.log(f"📦 Extracting the LarpCity {OS_NAME} package safely...")
                self._safe_extract_zip(archive_path, staging)
                staged_entry = self._find_larp_entry(staging)
                if not staged_entry:
                    raise RuntimeError("The downloaded release did not contain LarpCity's start file (run.sh or bin\\larp.exe). Nothing was installed.")
                if os.path.exists(install_dir):
                    raise RuntimeError(f"The install folder already exists: {install_dir}. It was not overwritten.")
                os.replace(staging, install_dir)
                staging = ""
            finally:
                if staging and os.path.isdir(staging):
                    shutil.rmtree(staging, ignore_errors=True)
            # The FULL package is large and already extracted; don't let one copy
            # per release pile up in ~/.cache.
            try:
                os.remove(archive_path)
            except OSError:
                pass

        entry = self._find_larp_entry(install_dir)
        if not entry:
            raise RuntimeError("Install completed, but LarpCity's start file (run.sh or larp.exe) could not be found.")
        self.log(f"✅ LarpCity {tag} is ready at {install_dir}")
        console_arg = "series-x" if getattr(self, "_setup_console", "Series X") == "Series X" else "series-s"
        if IS_WINDOWS:
            # Run larp.exe directly, not series-x.cmd: those launchers clear every LARP_* variable,
            # which would throw away Goop's graphics settings.
            self._apply_port_configuration(
                install_dir, entry, f'run "{{game_exe}}" --execute --console {console_arg}',
                "Native", f"LarpCity {tag} installed and configured",
            )
            self._auto_detect_game_exe_for_setup()
            self._ui_call(lambda: self.runner_status.configure(text=f"✅ {tag} is installed and ready. Press Play to start.", text_color=SUCCESS))
            self._ui_call(lambda: self._notify_if_away("Port installed", f"{tag} is ready. Press Play in Goop to start GTA VI."))
            return
        # LarpCity's Linux wrapper takes the game EXE first, then `--` before
        # arguments forwarded to its Windows-side larp executable.
        launch_args = f'"{{game_exe}}" -- --console {console_arg}'
        larp_prefix = self._get_setup_prefix("LarpCity", prefer_larp_default=True)
        self._apply_port_configuration(
            install_dir, entry, launch_args,
            "Script", f"LarpCity {tag} installed and configured",
            prefix=larp_prefix,
        )
        self._auto_detect_game_exe_for_setup()

        # LarpCity documents linux/setup.sh as a one-time setup step per Proton prefix.
        # Remember successful setup per prefix so repeated Update clicks do not rerun it.
        setup_script = ""
        for current, dirs, files in os.walk(install_dir):
            if "setup.sh" in files and os.path.basename(current).lower() == "linux":
                setup_script = os.path.join(current, "setup.sh")
                break
        prefix_identity = os.path.realpath(larp_prefix) + "\0" + getattr(self, "_setup_gameid", "umu-default")
        prefix_key = hashlib.sha256(prefix_identity.encode("utf-8")).hexdigest()[:20]
        setup_state_dir = os.path.expanduser("~/.local/share/GoopLauncher/state")
        setup_marker = os.path.join(setup_state_dir, f"larpcity-linux-setup-{prefix_key}.json")
        prefix_initialized = (
            os.path.isdir(larp_prefix)
            and os.path.isfile(os.path.join(larp_prefix, "system.reg"))
        )
        if setup_script and os.path.isfile(setup_marker) and prefix_initialized:
            self.log("✅ LarpCity's Linux setup is already recorded for this prefix; skipping the one-time setup step.")
        elif setup_script and shutil.which("umu-run"):
            setup_env = os.environ.copy()
            setup_env["WINEPREFIX"] = larp_prefix
            setup_env["GAMEID"] = getattr(self, "_setup_gameid", "umu-default")
            selected_proton = getattr(self, "_setup_proton", "UMU default")
            if selected_proton and selected_proton != "UMU default":
                setup_env["PROTONPATH"] = selected_proton
            else:
                setup_env.pop("PROTONPATH", None)
            os.makedirs(os.path.dirname(larp_prefix), exist_ok=True)
            self.log("⚙️ Running LarpCity's one-time linux/setup.sh for the selected prefix...")
            code = self._run_tracked_command(token, ["bash", setup_script], cwd=os.path.dirname(setup_script), env=setup_env)
            if token.get("cancel_requested"):
                raise RuntimeError("LarpCity prefix setup was cancelled.")
            if code != 0:
                raise RuntimeError(f"LarpCity prefix setup exited with code {code}. Review the console before launching.")
            os.makedirs(setup_state_dir, exist_ok=True)
            marker_tmp = setup_marker + ".tmp"
            with open(marker_tmp, "w", encoding="utf-8") as marker_file:
                json.dump({
                    "prefix": os.path.realpath(larp_prefix),
                    "gameid": getattr(self, "_setup_gameid", "umu-default"),
                    "completed_at": time.time(),
                    "release": tag,
                }, marker_file)
                marker_file.flush()
                os.fsync(marker_file.fileno())
            try:
                os.chmod(marker_tmp, 0o600)
            except OSError:
                pass
            os.replace(marker_tmp, setup_marker)
            self.log("✅ LarpCity Proton prefix setup completed and recorded.")
        elif not setup_script:
            self.log("⚠️ This package has no linux/setup.sh. Read its README-LINUX.txt before first launch.")
        else:
            self.log("⚠️ umu-run is missing, so the Linux prefix setup was skipped. Install UMU, then click Install / Update again.")

        if not shutil.which("umu-run"):
            self.log("⚠️ umu-run was not found. LarpCity's Linux script requires UMU/Proton on PATH.")
        elif not self.detect_proton_versions():
            self.log("ℹ️ No Steam Proton folder detected. UMU may still resolve its managed Proton runtime.")
        if "experimental" in channel.lower() or bool(release.get("prerelease")):
            self.log("⚠️ This is a pre-release Linux test build; upstream labels it experimental.")
        self._ui_call(lambda: self.runner_status.configure(text=f"✅ {tag} is installed and ready. Press Play to start.", text_color=SUCCESS))
        self._ui_call(lambda: self._notify_if_away("Port installed", f"{tag} is ready. Press Play in Goop to start GTA VI."))

    def _auto_detect_game_exe_for_setup(self):
        raw_game_dir = getattr(self, "_setup_game_folder", "")
        game_dir = os.path.abspath(os.path.expanduser(raw_game_dir)) if raw_game_dir else ""
        found = self._find_gta_executable(game_dir)
        current = getattr(self, "_setup_existing_game_exe", "")
        if found:
            self._ui_call(lambda p=found: self._set_game_exe_path(p))
            self.log(f"🎯 Selected actual GTA VI executable: {found}")
        elif current and os.path.basename(current).lower() != "game_scarlett_master.exe":
            self._ui_call(self._clear_invalid_game_exe)
            self.log("⚠️ The selected EXE is not game_scarlett_master.exe. Goop cleared it; browse to the actual game executable before launching.")
        else:
            self.log("⚠️ Could not locate game_scarlett_master.exe automatically. Use Browse beside Game EXE to select it.")

    def _set_game_exe_path(self, path):
        self.game_exe_entry.delete(0, "end")
        self.game_exe_entry.insert(0, path)
        self.detected_exe = path
        self.game_status.configure(text="✅ Actual GTA VI executable found", text_color=SUCCESS)
        self.save_config()

    def _clear_invalid_game_exe(self):
        self.game_exe_entry.delete(0, "end")
        self.detected_exe = ""
        self.game_status.configure(text="⚠️ Browse for game_scarlett_master.exe", text_color=WARNING)
        self.save_config()

    def _clone_or_update_repo(self, token, repo_url, destination):
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        if os.path.isdir(os.path.join(destination, ".git")):
            command = ["git", "-C", destination, "pull", "--ff-only"]
            action = "Updating"
        elif os.path.exists(destination):
            raise RuntimeError(f"{destination} exists but is not a Git checkout; Goop will not overwrite it.")
        else:
            command = ["git", "clone", "--progress", repo_url, destination]
            action = "Cloning"
        self.log(f"{action} {repo_url}...")
        code = self._run_tracked_command(token, command, cwd=os.path.dirname(destination), env=os.environ.copy())
        if token["cancel_requested"]:
            raise RuntimeError("Setup cancelled.")
        if code != 0:
            raise RuntimeError(f"Git {action.lower()} failed with exit code {code}.")

    def _get_setup_prefix(self, port_name, prefer_larp_default=False):
        """Keep each port's Proton prefix separate unless the user chose a custom one."""
        current = os.path.abspath(os.path.expanduser(getattr(self, "_setup_wineprefix", ""))) if getattr(self, "_setup_wineprefix", "") else ""
        generic_defaults = {
            os.path.abspath(os.path.expanduser("~/.local/share/GoopLauncher/prefixes/default")),
            os.path.abspath(os.path.expanduser("~/.wine-goop")),
        }
        larp_default = os.path.abspath(os.path.expanduser("~/.local/share/larp/pfx"))
        if current and current not in generic_defaults:
            if port_name != "LarpCity" or current != larp_default:
                return current
        if prefer_larp_default:
            return larp_default
        return os.path.abspath(os.path.join(APP_ROOT, "prefixes", port_name))

    def _apply_port_configuration(self, folder, entry, arguments, launch_mode, status, prefix=None):
        def apply():
            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, folder)
            self.launch_file_entry.delete(0, "end")
            self.launch_file_entry.insert(0, entry or "")
            self.runner_args_entry.delete(0, "end")
            self.runner_args_entry.insert(0, arguments or "")
            self.launch_mode_var.set(launch_mode)
            if prefix:
                self.wineprefix_entry.delete(0, "end")
                self.wineprefix_entry.insert(0, prefix)
            self.runner_status.configure(text=f"✅ {status}", text_color=SUCCESS)
            self.save_config()
        self._ui_call(apply)

    # Fedora packages for the programs VIctory-xmem's setup.sh asks for by name.
    XMEM_FEDORA_PACKAGES = {
        "glslangValidator": "glslang", "lld-link": "lld", "ld.lld": "lld", "x86_64-w64-mingw32-g++": "mingw64-gcc-c++",
        "x86_64-w64-mingw32-gcc": "mingw64-gcc", "widl": "mingw-w64-tools", "meson": "meson", "ninja": "ninja-build",
        "glslc": "glslc", "cargo": "rust cargo", "rustup": "rustup", "clang": "clang", "pkg-config": "pkgconf-pkg-config",
        "clang-cl": "clang", "llvm-lib": "llvm", "x86_64-w64-mingw32-strip": "mingw64-binutils",
        "python3": "python3", "curl": "curl", "xz": "xz", "git": "git", "wine": "wine", "unzip": "unzip", "make": "make",
    }

    @staticmethod
    def _is_xmem_runner(runner_file):
        """VIctory-xmem's ./run.sh sits at the top of its checkout, beside setup.sh and run.conf.default."""
        folder = os.path.dirname(runner_file or "")
        return (os.path.basename(runner_file or "").lower() == "run.sh"
                and os.path.isfile(os.path.join(folder, "setup.sh"))
                and os.path.isfile(os.path.join(folder, "run.conf.default")))

    def _xmem_step(self, token, folder, command, label):
        """Run one of VIctory-xmem's scripts; True when it finished cleanly."""
        self.log(label)
        code = self._run_tracked_command(token, ["bash", *command], cwd=folder, env=os.environ.copy())
        if token["cancel_requested"]:
            raise RuntimeError("VIctory-xmem setup cancelled.")
        return code == 0

    def _auto_setup_xmem(self, token):
        if not shutil.which("git"):
            raise RuntimeError("Git is required. Install it (sudo dnf install git), then try again.")
        if not shutil.which("systemd-run"):
            raise RuntimeError("VIctory-xmem needs systemd (systemd-run) to build and run the game.")
        folder = os.path.join(PORTS_DIR, "VIctory-xmem")
        self._clone_or_update_repo(token, PRESETS["VIctory-xmem"], folder)
        entry = os.path.join(folder, "run.sh")
        if not self._is_xmem_runner(entry):
            raise RuntimeError("This VIctory-xmem download has no run.sh, setup.sh and run.conf.default. Nothing else was changed.")

        # run.conf: the game folder, then run.conf.default's settings commented out (what run.sh itself writes on
        # a first start). Goop passes its own settings after `play`, so they don't need to be in here.
        self._auto_detect_game_exe_for_setup()
        game_exe = self._find_gta_executable(os.path.abspath(os.path.expanduser(getattr(self, "_setup_game_folder", "") or ""))) \
            or getattr(self, "_setup_existing_game_exe", "")
        conf = os.path.join(folder, "run.conf")
        if game_exe and os.path.isfile(game_exe):
            game_line = f"GAME={shlex.quote(os.path.dirname(os.path.abspath(game_exe)))}"
            if os.path.isfile(conf):
                with open(conf, encoding="utf-8") as handle:
                    lines = handle.read().splitlines()
                lines = [game_line if line.startswith("GAME=") else line for line in lines]
                if game_line not in lines:
                    lines.insert(0, game_line)
            else:
                with open(os.path.join(folder, "run.conf.default"), encoding="utf-8") as handle:
                    defaults = [re.sub(r"^([A-Za-z0-9_]+=)", r"#\1", line) for line in handle.read().splitlines()]
                lines = [game_line, ""] + defaults
            with open(conf, "w", encoding="utf-8") as handle:
                handle.write("\n".join(lines) + "\n")
            self.log(f"📝 VIctory-xmem's run.conf points at your game: {os.path.dirname(game_exe)}")
        elif not os.path.isfile(conf):
            raise RuntimeError("Goop couldn't find game_scarlett_master.exe. Choose your game folder under Settings → Game, then try again.")

        saves = os.path.join(folder, "local", "data", "7952987A", "saves")
        os.makedirs(saves, exist_ok=True)
        self._apply_port_configuration(folder, entry, "play", "Script", "VIctory-xmem downloaded; building it next",
                                       prefix=os.path.join(folder, "local", "prefix"))
        self._ui_call(lambda: self._set_build_command(""))

        def set_saves():
            self.save_path_entry.delete(0, "end")
            self.save_path_entry.insert(0, saves)
            self.save_config()
            self._update_saves_link(saves)
        self._ui_call(set_saves)

        if not self._xmem_step(token, folder, ["./setup.sh"],
                               "🔨 Building VIctory-xmem: its graphics driver, Direct3D 12 layer and the game runtime. "
                               "The first build can take 30 minutes or more…"):
            tail = "\n".join(self.last_command_tail or [])
            needed = re.findall(r"install first[^:]*: (.+)", tail)
            if needed:
                self.log("📦 VIctory-xmem needs some programs installed first: " + "; ".join(needed))
                tools = [name for line in needed for name in line.split() if re.fullmatch(r"[\w.+-]+", name)]
                libraries = any(">=" in line or "xcb" in line or "wayland" in line for line in needed)
                if shutil.which("dnf"):
                    packages = sorted({self.XMEM_FEDORA_PACKAGES.get(name, name) for name in tools})
                    commands = []
                    if packages:
                        commands.append("sudo dnf install " + " ".join(packages))
                    if libraries:
                        commands.append("sudo dnf builddep mesa")
                    self.log("   Install them with: " + " && ".join(commands))
                else:
                    self.log("   Install them with your package manager (these are program names; package names may differ).")
                self.log("   Then click Install & build again. Goop picks up where it stopped.")
            self._ui_call(lambda: self.runner_status.configure(
                text="⚠️ VIctory-xmem isn't built yet. See the activity log, then click Install & build again.", text_color=WARNING))
            raise RuntimeError("VIctory-xmem's setup stopped before it finished. Its last lines in the activity log say why.")
        if not self._xmem_step(token, folder, ["./setup.sh", "fsr4"], "⬇ Adding FSR 4 upscaling (used by the FSR graphics presets)…"):
            self.log("⚠️ FSR 4 couldn't be added. Choose the Native or Port default graphics preset until it is.")
        for mode, label in (("shaders", "🧱 Translating the game's shaders (once, can take a while)…"),
                            ("warm", "🧱 Preparing graphics pipelines (once, can take a while)…")):
            if not self._xmem_step(token, folder, ["./run.sh", mode], label):
                self.log(f"⚠️ `./run.sh {mode}` didn't finish. The game prepares what's missing when you press Play, "
                         "so its first start will take longer.")
        self.log(f"✅ VIctory-xmem is built and ready at {folder}")
        self.log("ℹ️ Its saves live in VIctory-xmem/local/data inside Goop's ports folder.")
        self._ui_call(lambda: self.runner_status.configure(text="✅ VIctory-xmem is built and ready. Press Play to start.", text_color=SUCCESS))

    def _set_build_command(self, command):
        self.build_cmd_entry.delete(0, "end")
        self.build_cmd_entry.insert(0, command)

    def _auto_setup_custom(self, token):
        url = getattr(self, "_setup_custom_url", "")
        if not url or not re.match(r"^https://", url, re.IGNORECASE):
            raise RuntimeError("Enter an HTTPS Git repository URL first.")
        if not shutil.which("git"):
            raise RuntimeError("Git is required. Install Git for Windows from git-scm.com, then restart Goop." if IS_WINDOWS else
                               "Git is required. Install it (sudo dnf install git), then try again.")
        name = url.rstrip("/").split("/")[-1].split("?")[0].removesuffix(".git")
        name = re.sub(r"[^A-Za-z0-9._-]+", "_", name) or "CustomPort"
        folder = os.path.join(PORTS_DIR, name)
        self._clone_or_update_repo(token, url, folder)
        entry = self.find_runner_entry(folder)
        mode = "Auto"
        if entry.lower().endswith((".sh", ".bash")):
            mode = "Script"
        elif entry.lower().endswith(".ps1"):
            mode = "PowerShell"
        elif entry.lower().endswith(".exe") and shutil.which("umu-run"):
            mode = "UMU / Proton"
        self._apply_port_configuration(folder, entry, "", mode, "Custom source downloaded; review launch options")
        self._auto_detect_game_exe_for_setup()
        self.log("ℹ️ Custom source is downloaded and entry-point detection has run. Goop has not assumed its build or launch syntax.")

    def _runner_source_ready(self, folder, entry):
        self.path_entry.delete(0, "end")
        self.path_entry.insert(0, folder)
        if entry:
            self.launch_file_entry.delete(0, "end")
            self.launch_file_entry.insert(0, entry)
            self.runner_status.configure(text=f"✅ Source ready — found {os.path.basename(entry)}", text_color=SUCCESS)
        else:
            self.runner_status.configure(text="✅ Source ready — choose its launch file / build command", text_color=SUCCESS)
        self.save_config()

    def find_runner_entry(self, folder):
        candidates = [
            os.path.join(folder, "linux", "run.sh"),
            os.path.join(folder, "run.sh"),
            os.path.join(folder, "run.sh"),
            os.path.join(folder, "scripts", "play-foxhound.sh"),
            os.path.join(folder, "scripts", "play-foxhound.ps1"),
            os.path.join(folder, "bin", "larp.exe"),
            os.path.join(folder, "foxhound.exe"),
            os.path.join(folder, "Foxhound.exe"),
            os.path.join(folder, "larp.exe"),
            os.path.join(folder, "target", "x86_64-pc-windows-msvc", "release", "foxhound.exe"),
            os.path.join(folder, "target", "x86_64-pc-windows-msvc", "release", "victory.exe"),
            os.path.join(folder, "target", "release", "foxhound.exe"),
            os.path.join(folder, "target", "release", "victory"),
        ]
        return next((path for path in candidates if os.path.isfile(path)), "")

    def find_runner_binary(self, folder, preferred_name=""):
        """Find common runner build outputs."""
        names = []
        if preferred_name:
            names.append(preferred_name)
        names.extend(["foxhound.exe", "Foxhound.exe", "victory.exe", "victory", "larp.exe"])
        seen = set()
        paths = []
        for name in names:
            if name in seen:
                continue
            seen.add(name)
            paths.extend([
                os.path.join(folder, name),
                os.path.join(folder, "bin", name),
                os.path.join(folder, "target", "x86_64-pc-windows-msvc", "release", name),
                os.path.join(folder, "target", "release", name),
            ])
        return next((path for path in paths if os.path.isfile(path)), "")

    def build_runner(self):
        folder = os.path.abspath(os.path.expanduser(self.path_entry.get().strip()))
        command_text = self.build_cmd_entry.get().strip()
        if not folder or not os.path.isdir(folder):
            self.log("❌ Set the port folder in Settings → Advanced before building.")
            return
        if not command_text:
            self.log("❌ Enter a build command in Settings → Advanced first. Different GTA VI ports need their own documented build commands.")
            return
        try:
            command = shlex.split(command_text)
        except ValueError as exc:
            self.log(f"❌ Invalid build command: {exc}")
            return
        if not command:
            self.log("❌ Build command is empty.")
            return
        command[0] = os.path.expanduser(command[0])
        token = self._begin_operation("port build")
        if token is None:
            self.log("⚠️ Something else is running. Stop it before starting a build.")
            return

        self.runner_status.configure(text="🔨 Building the port…", text_color=WARNING)
        self.log(f"🔨 Building in {folder}...")

        def worker():
            try:
                code = self._run_tracked_command(token, command, cwd=folder, env=os.environ.copy())
                cancelled = token["cancel_requested"]
                if cancelled:
                    self.log("⏹ Build cancelled.")
                    self._ui_call(lambda: self.runner_status.configure(text="⏹ Build cancelled", text_color=TEXT_MUTED))
                elif code == 0:
                    entry = self.find_runner_entry(folder)
                    self._ui_call(lambda: self._build_finished(True, entry))
                    self.log("✅ Build command completed successfully.")
                    if not entry:
                        self.log("ℹ️ Goop couldn't find a launch file automatically. Choose it under Settings → Port → Advanced options.")
                else:
                    self._ui_call(lambda: self._build_finished(False, ""))
                    self.log(f"❌ Build failed with exit code {code}.")
            except Exception as exc:
                message = str(exc)
                self.log(f"❌ Build could not start: {message}")
                self._ui_call(lambda: self.runner_status.configure(text="❌ Build failed. See the activity log.", text_color=DANGER))
            finally:
                self._finish_operation(token)

        threading.Thread(target=worker, daemon=True).start()

    def _build_finished(self, success, entry):
        if success:
            if entry:
                self.launch_file_entry.delete(0, "end")
                self.launch_file_entry.insert(0, entry)
            self.runner_status.configure(text="✅ Build finished", text_color=SUCCESS)
            self.save_config()
        else:
            self.runner_status.configure(text="❌ Build failed. See the activity log.", text_color=DANGER)

    GAME_STATE_FILE = os.path.join(user_data_dir(), "game_version.json")

    def _game_was_updated(self, game_exe):
        """True once after game_scarlett_master.exe changed since the last Play (a game update).
        The first Play, or a different copy of the game, just remembers it."""
        try:
            info = os.stat(game_exe)
        except OSError:
            return False
        signature = [info.st_size, info.st_mtime_ns]
        try:
            with open(self.GAME_STATE_FILE, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        stored = data.get("signature")
        known = (isinstance(stored, list) and len(stored) == 2 and all(isinstance(v, int) for v in stored)
                 and os.path.normcase(str(data.get("path", ""))) == os.path.normcase(game_exe))
        if known and stored == signature:
            return False
        try:
            os.makedirs(os.path.dirname(self.GAME_STATE_FILE), exist_ok=True)
            temp = self.GAME_STATE_FILE + ".tmp"
            with open(temp, "w", encoding="utf-8") as handle:
                json.dump({"signature": signature, "path": game_exe}, handle, indent=2)
            os.replace(temp, self.GAME_STATE_FILE)
        except OSError:
            pass
        return known

    PLAY_BACKUP_SECONDS = 30 * 60

    def _backup_while_playing(self, token, folder):
        """Back the saves up every PLAY_BACKUP_SECONDS while the game runs, so a long session
        isn't lost to one bad save. Runs in its own thread and ends with the game."""
        while not token["done"].wait(self.PLAY_BACKUP_SECONDS):
            if token.get("cancel_requested") or self.closing:
                return
            try:
                backup = self.backup_saves("playing", folder)
                if backup:
                    self.log(f"💾 Saves backed up while playing: {os.path.basename(backup)}")
            except Exception as exc:
                self.log(f"⚠️ Save backup while playing skipped: {exc}")

    def run_runner(self):
        """Validate the GTA VI setup and start the selected port in a managed process group."""
        runner_file = os.path.expanduser(self.launch_file_entry.get().strip())
        runner_dir = os.path.abspath(os.path.expanduser(self.path_entry.get().strip())) if self.path_entry.get().strip() else ""
        game_dir = os.path.abspath(os.path.expanduser(self.game_folder_entry.get().strip())) if self.game_folder_entry.get().strip() else ""
        game_exe = os.path.abspath(os.path.expanduser(self.game_exe_entry.get().strip() or self.detected_exe)) if (self.game_exe_entry.get().strip() or self.detected_exe) else ""
        args_text = self.runner_args_entry.get().strip()
        launch_mode = self.launch_mode_var.get()
        prefix_input = self.wineprefix_entry.get().strip()
        proton = self.proton_var.get()
        gameid = self.gameid_entry.get().strip() or "umu-default"
        env_text = self.env_box.get("1.0", "end").strip()

        with self.operation_lock:
            busy = self.active_operation is not None
        if busy:
            # Checked up front so a rejected launch doesn't leave an empty MangoHud folder behind.
            self.log("⚠️ Something else is running (or the game already is). Stop it before launching again.")
            return
        if not game_dir or not os.path.isdir(game_dir):
            self.log("❌ GTA VI wasn't found. Open Settings → Game and click Find automatically.")
            return
        if not game_exe:
            self.log("❌ Choose the game executable (game_scarlett_master.exe) under Settings → Game.")
            return
        if not os.path.isfile(game_exe):
            self.log(f"❌ The selected game executable no longer exists: {game_exe}")
            return
        if os.path.basename(game_exe).lower() != "game_scarlett_master.exe":
            self.log("❌ The selected file is not game_scarlett_master.exe. Goop will not pass a launcher EXE to a GTA VI port.")
            return
        if self._game_was_updated(game_exe):
            # Ports often break right after a game update, so say so before it fails in a confusing way.
            self.log("ℹ️ GTA VI was updated since you last played. If it won't start, check Ports for a port update.")
            if not getattr(self, "_cli_launch", False):
                choice = self._goop_dialog(
                    "GTA VI was updated",
                    "The game changed since you last played. Ports often need an update after a game update, "
                    "so if it won't start, check the Ports page.",
                    ("Play anyway", "Check Ports", "Cancel"), default=0, cancel=2)
                if choice == 1:
                    self.switch_view("🌐 Port Status")
                if choice != 0:
                    return
        try:
            if os.path.commonpath([game_dir, game_exe]) != game_dir:
                self.log("❌ The selected game executable is outside the selected GTA VI folder. Select the correct folder or EXE.")
                return
        except ValueError:
            self.log("❌ The selected game executable does not belong to the selected GTA VI folder.")
            return
        if not runner_file and runner_dir and os.path.isdir(runner_dir):
            runner_file = self.find_runner_entry(runner_dir)
            if runner_file:
                self.launch_file_entry.delete(0, "end")
                self.launch_file_entry.insert(0, runner_file)
        if not runner_file:
            self.log("❌ The port isn't set up yet. Open Settings → Port and click its setup button.")
            return
        if not os.path.isabs(runner_file) and runner_dir:
            candidate = os.path.join(runner_dir, runner_file)
            if os.path.isfile(candidate):
                runner_file = candidate
        runner_file = os.path.abspath(os.path.expanduser(runner_file))
        if not os.path.isfile(runner_file):
            self.log(f"❌ The port's launch file is missing: {runner_file}. Run the port setup again.")
            return
        if not os.access(runner_file, os.R_OK):
            self.log(f"❌ Goop can't read the port's launch file: {runner_file}")
            return

        try:
            raw_args = shlex.split(args_text)
        except ValueError as exc:
            self.log(f"❌ Couldn't read the launch arguments: {exc}")
            return

        runner_binary = self.find_runner_binary(runner_dir) if runner_dir and os.path.isdir(runner_dir) else ""
        lower_runner = runner_file.lower()
        default_args = ""
        if lower_runner.endswith("play-foxhound.ps1") and not args_text and game_exe:
            default_args = '-Exe "{game_exe}"'
        if default_args:
            args_text = default_args
            self.runner_args_entry.delete(0, "end")
            self.runner_args_entry.insert(0, args_text)
            raw_args = shlex.split(args_text)

        # LarpCity's args are written once at setup ("--console series-x"). Keep them
        # in sync with the Console setting so changing it in Settings actually applies.
        console_arg = "series-x" if self.console_var.get() == "Series X" else "series-s"
        for index in range(len(raw_args) - 1):
            if raw_args[index] == "--console" and raw_args[index + 1] in {"series-x", "series-s"} and raw_args[index + 1] != console_arg:
                raw_args[index + 1] = console_arg
                synced = shlex.join(raw_args).replace("'{game_exe}'", '"{game_exe}"')
                self.runner_args_entry.delete(0, "end")
                self.runner_args_entry.insert(0, synced)
                self.log(f"ℹ️ Launch arguments updated to --console {console_arg} to match the Console setting.")

        substitutions = {
            "{game_exe}": game_exe,
            "{game_dir}": game_dir,
            "{runner_dir}": runner_dir or os.path.dirname(runner_file),
            "{runner_exe}": runner_file,
            "{runner_binary}": runner_binary,
        }
        args = []
        for arg in raw_args:
            for token, value in substitutions.items():
                arg = arg.replace(token, value)
            args.append(arg)
        if "{game_exe}" in args_text and not game_exe:
            self.log("❌ Your arguments use {game_exe}, but no game EXE is selected.")
            return
        if "{runner_binary}" in args_text and not runner_binary:
            self.log("❌ Your arguments use {runner_binary}, but the port hasn't been built yet.")
            return

        extension = os.path.splitext(runner_file)[1].lower()
        if launch_mode == "Auto":
            if extension in {".sh", ".bash"}:
                launch_mode = "Script"
            elif extension == ".py":
                launch_mode = "Python"
            elif extension == ".ps1":
                launch_mode = "PowerShell"
            elif extension == ".exe":
                if IS_WINDOWS:
                    launch_mode = "Native"
                else:
                    launch_mode = "UMU / Proton" if shutil.which("umu-run") else "Wine"
            else:
                launch_mode = "Native"

        # Parse user-specified variables first. Runtime-critical UMU/Wine values below
        # intentionally take precedence so stale shell variables cannot hijack a launch.
        # KEY="value" and `export KEY=value` are accepted; surrounding quotes used to
        # be passed through literally (e.g. LARP_UPSCALER="fsr" became '"fsr"').
        env = os.environ.copy()
        user_env, env_warnings = _parse_env_text(env_text)
        for warning in env_warnings:
            self.log(f"⚠️ {warning}")
        env.update(user_env)

        runner_name = os.path.basename(runner_file).lower()
        if runner_name == "vodka.exe":
            self._apply_vodka_env(runner_file, user_env, env)
        if runner_name in {"victory.exe", "victory", "foxhound.exe", "foxhound"}:
            env["XCL_DEVICE_TYPE"] = "anaconda" if self.console_var.get() == "Series X" else "lockhart"
            env["VICTORY_RESOLUTION"] = {
                "720p": "1280x720",
                "1080p": "1920x1080",
                "1440p": "2560x1440",
                "4K": "3840x2160",
            }.get(self.res_var.get(), "2560x1440")

        prefix = os.path.abspath(os.path.expanduser(prefix_input or "~/.local/share/GoopLauncher/prefixes/default"))
        if prefix in {"/", os.path.expanduser("~")} or prefix == game_dir:
            self.log("❌ Choose a dedicated WINEPREFIX folder, not the filesystem root, home folder, or GTA VI folder.")
            return

        is_larp_linux_wrapper = os.path.basename(runner_file).lower() == "run.sh" and (
            os.path.basename(os.path.dirname(runner_file)).lower() == "linux"
            or "larpcity" in (runner_dir or "").lower()
        )
        is_xmem = self._is_xmem_runner(runner_file)
        if is_larp_linux_wrapper or runner_name in {"larp.exe", "larp"} or is_xmem:
            if is_xmem:
                graphics = self._graphics_settings_for_xmem(self.graphics_preset_var.get(), self.res_var.get(), self.console_var.get())
                if proton and proton != "UMU default" and os.path.isdir(proton):
                    graphics["PROTON"] = proton
            else:
                graphics = self._graphics_env_for_port("LARP", self.graphics_preset_var.get(), self.res_var.get())
            for key, value in graphics.items():
                if key not in user_env:
                    env[key] = value
                    if is_xmem:
                        # run.conf beats the environment; a setting after `play` beats run.conf.
                        args = [arg for arg in args if not arg.startswith(f"{key}=")] + [f"{key}={value}"]
            overridden = sorted(set(graphics) & set(user_env))
            self.log(f"🎨 Graphics: {self.graphics_preset_var.get()} preset · {self._describe_graphics_settings(env)}"
                     + (f" (your Environment variables set {', '.join(overridden)})" if overridden else ""))
        if is_larp_linux_wrapper:
            env["WINEPREFIX"] = prefix
            env["GAMEID"] = gameid
            if proton and proton != "UMU default":
                if os.path.isabs(proton) and not os.path.isdir(proton):
                    self.log(f"❌ Selected Proton folder no longer exists: {proton}")
                    return
                env["PROTONPATH"] = proton
            else:
                # LarpCity performs its own selection when PROTONPATH is absent.
                env.pop("PROTONPATH", None)

        if launch_mode == "Script":
            if not shutil.which("bash"):
                self.log("❌ bash was not found.")
                return
            command = [shutil.which("bash"), runner_file, *args]
        elif launch_mode == "PowerShell":
            powershell = shutil.which("pwsh") or (shutil.which("powershell") if IS_WINDOWS else None)
            if not powershell:
                self.log("❌ PowerShell 7 (pwsh) was not found. Install it or choose another launch method.")
                return
            # Windows blocks unsigned scripts by default; this lifts that for this one script only.
            policy = ["-ExecutionPolicy", "Bypass"] if IS_WINDOWS else []
            command = [powershell, "-NoProfile", *policy, "-File", runner_file, *args]
        elif launch_mode == "Python":
            command = [sys.executable, runner_file, *args]
        elif launch_mode == "Native":
            if extension == ".exe" and not IS_WINDOWS:
                self.log("❌ A Windows .exe can't run directly on Linux. Set Launch method to UMU / Proton or Wine (Settings → Launch).")
                return
            if not os.access(runner_file, os.X_OK):
                self.log(f"❌ {runner_file} is not executable. Try: chmod +x {shlex.quote(runner_file)}")
                return
            command = [runner_file, *args]
        elif launch_mode == "Wine":
            wine = shutil.which("wine")
            if not wine:
                self.log("❌ Wine is not installed or not on PATH.")
                return
            if extension != ".exe":
                self.log("❌ The Wine launch method needs a Windows .exe launch file.")
                return
            env["WINEPREFIX"] = prefix
            command = [wine, runner_file, *args]
        elif launch_mode == "UMU / Proton":
            umu = shutil.which("umu-run")
            if not umu:
                self.log("❌ umu-run wasn't found. Install UMU (sudo dnf install umu-launcher) or choose another launch method.")
                return
            if extension != ".exe":
                self.log("❌ The UMU / Proton launch method needs a Windows .exe launch file.")
                return
            env["WINEPREFIX"] = prefix
            env["GAMEID"] = gameid
            if proton and proton != "UMU default":
                if os.path.isabs(proton) and not os.path.isdir(proton):
                    self.log(f"❌ Selected Proton folder no longer exists: {proton}")
                    return
                env["PROTONPATH"] = proton
            else:
                env.pop("PROTONPATH", None)
            command = [umu, runner_file, *args]
        else:
            self.log(f"❌ Unsupported launch method: {launch_mode}")
            return

        # GameMode and MangoHud are Linux programs. On Windows the game gets high priority instead,
        # and PresentMon records the frames.
        gamemode_enabled = bool(self.gamemode_var.get()) and (IS_LINUX or IS_WINDOWS)
        mangohud_enabled = bool(self.mangohud_var.get()) and (IS_LINUX or IS_WINDOWS)
        if gamemode_enabled and IS_LINUX:
            gamemoderun = shutil.which("gamemoderun")
            if not gamemoderun:
                self.log("❌ GameMode is enabled but gamemoderun was not found. Install GameMode or turn the option off.")
                return
            command = [gamemoderun, *command]
        mangohud_csv_dir = None
        mangohud_config_path = None
        if mangohud_enabled:
            if IS_LINUX and not shutil.which("mangohud"):
                self.log("❌ MangoHud is enabled but the mangohud package was not found. Install MangoHud or turn the option off.")
                return
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f") + "_" + uuid.uuid4().hex[:8]
            session_root = os.path.join(APP_ROOT, "performance", "mangohud", stamp)
            mangohud_csv_dir = os.path.join(session_root, "csv")
            mangohud_config_path = None if IS_WINDOWS else os.path.join(session_root, "MangoHud.conf")
            try:
                os.makedirs(mangohud_csv_dir, mode=0o700, exist_ok=False)
                if mangohud_config_path:  # PresentMon (Windows) needs only the folder
                    os.chmod(session_root, 0o700)
                    os.chmod(mangohud_csv_dir, 0o700)
                    config_text = self._build_mangohud_config(mangohud_csv_dir)
                    with open(mangohud_config_path, "x", encoding="utf-8") as handle:
                        handle.write(config_text)
                    os.chmod(mangohud_config_path, 0o600)
            except OSError as exc:
                self.log(f"❌ Could not prepare the frame recording folder: {exc}")
                return
            if mangohud_config_path:
                env["MANGOHUD"] = "1"
                env["MANGOHUD_CONFIGFILE"] = mangohud_config_path

        working_dir = runner_dir if runner_dir and os.path.isdir(runner_dir) else os.path.dirname(runner_file)
        if not os.path.isdir(working_dir):
            self.log(f"❌ The port's folder no longer exists: {working_dir}")
            return
        try:
            os.makedirs(os.path.dirname(prefix), exist_ok=True)
        except OSError as exc:
            self.log(f"❌ Could not prepare the WINEPREFIX parent folder: {exc}")
            return

        # Validate the warm-up before the launch slot is claimed.
        try:
            benchmark_warmup_seconds = int(self.benchmark_warmup_entry.get().strip() or "60")
            if benchmark_warmup_seconds < 0 or benchmark_warmup_seconds > 1800:
                raise ValueError("warm-up must be between 0 and 1800 seconds")
        except ValueError as exc:
            self.log(f"❌ Invalid benchmark warm-up: {exc}")
            if mangohud_csv_dir:
                shutil.rmtree(os.path.dirname(mangohud_csv_dir), ignore_errors=True)
            return
        self.save_config()
        token = self._begin_operation("launch")
        if token is None:
            self.log("⚠️ Something else is running (or the game already is). Stop it before launching again.")
            return
        benchmark_profile = self._describe_graphics_settings(env)
        benchmark_scenario = ""
        safe_env_names = {
            "LARP_FRAME_RATE", "LARP_UPSCALER", "LARP_UPSCALER_SCALE", "LARP_RESOLUTION", "LARP_LINUX_GPU",
            "VICTORY_FSR", "VICTORY_OUTPUT", "VICTORY_FRAME_INTERVAL_MS", "CONSOLE",
            "DXVK_ASYNC", "WINEESYNC", "WINEFSYNC", "DXVK_HUD",
        }
        # Record the resolution the port will actually use: LARP_RESOLUTION overrides
        # the Settings dropdown for LarpCity, so benchmarks must not be mislabeled.
        effective_resolution = self.res_var.get()
        larp_resolution = str(env.get("LARP_RESOLUTION") or "").strip().lower()
        uses_victory_resolution = runner_name in {"victory.exe", "victory", "foxhound.exe", "foxhound"}
        if larp_resolution and not uses_victory_resolution:
            effective_resolution = RESOLUTION_LABELS.get(larp_resolution, larp_resolution)
        launch_configuration = {
            "resolution": effective_resolution,
            "console": self.console_var.get(),
            "launch_mode": launch_mode,
            "gameid": gameid,
            "proton": os.path.basename(proton.rstrip("/")) if proton and proton != "UMU default" else proton,
            "prefix_name": os.path.basename(prefix.rstrip("/")),
            "runner_entry": os.path.basename(runner_file),
            "safe_environment": {key: env[key] for key in sorted(safe_env_names) if key in env},
            "gamemode_requested": gamemode_enabled,
            "mangohud_requested": mangohud_enabled,
            "mangohud_csv_dir": mangohud_csv_dir,
        }
        self._start_performance_session(
            runner_file, game_exe,
            benchmark_profile=benchmark_profile,
            benchmark_scenario=benchmark_scenario,
            benchmark_warmup_seconds=benchmark_warmup_seconds,
            launch_configuration=launch_configuration,
        )
        self.runner_status.configure(text="🚀 Starting GTA VI…", text_color=WARNING)
        self.log(f"🚀 Launching via {launch_mode}: {shlex.join(command)}")
        if not IS_WINDOWS:  # the game runs directly on Windows, with no Wine prefix
            self.log(f"📁 WINEPREFIX: {prefix}")
        if launch_mode == "UMU / Proton":
            self.log(f"🧩 UMU GAMEID: {gameid} | Proton: {proton}")
        if gamemode_enabled:
            self.log("⚡ The game gets high priority while it runs." if IS_WINDOWS else "⚡ GameMode enabled for this launch.")
        if mangohud_enabled:
            self.log(f"📈 PresentMon will record every frame. Session CSV folder: {mangohud_csv_dir}" if IS_WINDOWS else
                     f"📈 MangoHud overlay and per-frame CSV logging enabled. Session CSV folder: {mangohud_csv_dir}")

        auto_backup_folder = self._save_dir() if self.auto_backup_var.get() else None  # None if not a game folder
        shader_env = self._apply_shader_launch_env(env, user_env)
        if shader_env and not IS_WINDOWS:  # the graphics driver keeps its own cache on Windows
            self.log("🧱 Shader cache: " + ("dedicated GTA VI cache" if "MESA_SHADER_CACHE_DIR" in shader_env else "system default")
                     + (" · recording shaders with Fossilize" if "FOSSILIZE_DUMP_PATH" in shader_env else ""))
        precompile_files = self._pending_recordings() if (self.shader_auto_var.get() and self._find_fossilize_replay()) else []
        minimize = bool(self.minimize_var.get())

        def worker():
            try:
                if precompile_files and not token["cancel_requested"]:
                    self.log(f"🧱 Precompiling {len(precompile_files)} new shader recording(s) before GTA VI starts…")
                    compiled, failed = self._run_precompile(token, precompile_files)
                    self.log(f"🧱 Shaders ready ({compiled} compiled" + (f", {failed} failed" if failed else "") + ").")
                    with self.perf_lock:
                        # Session time starts when the game does, not when precompiling began.
                        if self.perf_session and self.perf_session.get("active"):
                            self.perf_session["started_monotonic"] = time.monotonic()
                            self.perf_session["started_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
                        self.perf_history.clear()
                    if token["cancel_requested"]:
                        raise RuntimeError("Launch cancelled while precompiling shaders.")
                if auto_backup_folder:
                    try:
                        backup = self.backup_saves("auto", auto_backup_folder)
                        if backup:
                            self.log(f"💾 Saves backed up before launch: {os.path.basename(backup)}")
                    except Exception as exc:
                        self.log(f"⚠️ Automatic save backup skipped: {exc}")
                    threading.Thread(target=self._backup_while_playing, args=(token, auto_backup_folder), daemon=True).start()
                if os.path.exists(self.NTSYNC_DEVICE):
                    probe = threading.Timer(self.NTSYNC_PROBE_SECONDS, self._record_ntsync_use, args=(token,))
                    probe.daemon = True
                    probe.start()
                if minimize:
                    # Wait a few seconds first, so a launch that fails right away stays visible.
                    self._ui_call(lambda: self.after(6000, lambda: self._minimize_for_game(token)))
                frame_recorder = None
                if mangohud_enabled and IS_WINDOWS:
                    names = {os.path.basename(game_exe)}
                    if runner_file.lower().endswith(".exe"):
                        names.add(os.path.basename(runner_file))
                    frame_recorder = self._start_presentmon(token, mangohud_csv_dir, names)
                priority_stop = threading.Event()
                if gamemode_enabled and IS_WINDOWS:
                    threading.Thread(target=self._keep_game_high_priority, args=(token, priority_stop), daemon=True).start()
                try:
                    code = self._run_tracked_command(token, command, cwd=working_dir, env=env)
                finally:
                    priority_stop.set()
                    self._stop_presentmon(frame_recorder)
                if token["cancel_requested"]:
                    self.log("⏹ Launch process stopped.")
                    self._ui_call(lambda: self.runner_status.configure(text="⏹ Stopped", text_color=TEXT_MUTED))
                else:
                    self.log(("⏹ The game closed." if code == 0 else f"⏹ The game closed with exit code {code}."))
                    self._auto_find_save_folder()  # The first save may have just been created.
                    color = SUCCESS if code == 0 else DANGER
                    self._ui_call(lambda c=code, col=color: self.runner_status.configure(text=("Game closed" if c == 0 else f"Game closed with an error (code {c})"), text_color=col))
                    if code != 0:
                        self._log_auto_diagnosis(self.last_command_tail)
            except Exception as exc:
                message = str(exc)
                token["failed"] = True
                self.log(f"❌ Couldn't start the game: {message}")
                self._ui_call(lambda: self.runner_status.configure(text="❌ Couldn't start the game. See the activity log.", text_color=DANGER))
            finally:
                self._finish_operation(token)
                self._ui_call(lambda: self._restore_after_game(token))

        threading.Thread(target=worker, daemon=True).start()

    def _keep_game_high_priority(self, token, stop):
        """Windows doesn't pass high priority on to the programs a program starts, so every few
        seconds the port and the game it started are raised again. Worker thread."""
        announced = False
        while not stop.wait(3):
            pid = token.get("pgid")
            if pid and windows_raise_tree_priority(pid) and not announced:
                announced = True
                self.log("⚡ The game now runs at high priority.")

    def stop_runner(self):
        with self.operation_lock:
            token = self.active_operation
        if token is None:
            self.log("ℹ️ Nothing is running right now.")
            return
        self._request_operation_stop(token, announce=True)
        kind = token.get("kind", "operation")
        self.runner_status.configure(text=f"⏹ Stopping {kind}...", text_color=WARNING)

    def init_wineprefix(self):
        prefix = os.path.abspath(os.path.expanduser(self.wineprefix_entry.get().strip()))
        if not self.wineprefix_entry.get().strip():
            self.log("❌ Enter a WINEPREFIX path first.")
            return
        if prefix in {"/", os.path.expanduser("~")}:
            self.log("❌ Use a dedicated prefix folder, not / or your home folder.")
            return
        env = os.environ.copy()
        env["WINEPREFIX"] = prefix
        gameid = self.gameid_entry.get().strip() or "umu-default"
        selected_mode = self.launch_mode_var.get()
        use_umu = selected_mode == "UMU / Proton" or (selected_mode == "Auto" and shutil.which("umu-run") is not None)

        try:
            os.makedirs(os.path.dirname(prefix), exist_ok=True)
        except OSError as exc:
            self.log(f"❌ Could not create the prefix parent folder: {exc}")
            return

        if use_umu:
            umu = shutil.which("umu-run")
            if not umu:
                self.log("❌ umu-run wasn't found. Install UMU first (sudo dnf install umu-launcher).")
                return
            env["GAMEID"] = gameid
            proton = self.proton_var.get()
            if proton and proton != "UMU default":
                if os.path.isabs(proton) and not os.path.isdir(proton):
                    self.log(f"❌ Selected Proton folder no longer exists: {proton}")
                    return
                env["PROTONPATH"] = proton
            else:
                env.pop("PROTONPATH", None)
            # UMU documents `umu-run ""` as the command to create a prefix.
            command = [umu, ""]
            operation_name = "UMU prefix initialization"
        else:
            wineboot = shutil.which("wineboot")
            if not wineboot:
                self.log("❌ wineboot was not found. Install Wine or select UMU / Proton.")
                return
            command = [wineboot, "--init"]
            operation_name = "Wine prefix initialization"

        token = self._begin_operation("prefix initialization")
        if token is None:
            self.log("⚠️ Something else is running. Stop it before creating a prefix.")
            return
        self.log(f"⚙️ Initializing prefix with {operation_name}: {prefix}")

        def worker():
            try:
                code = self._run_tracked_command(token, command, cwd=os.path.dirname(prefix), env=env)
                if token["cancel_requested"]:
                    self.log("⏹ Prefix initialization cancelled.")
                elif code == 0:
                    self.log("✅ Prefix initialization completed.")
                else:
                    self.log(f"❌ Prefix initialization failed with exit code {code}.")
            except Exception as exc:
                self.log(f"❌ Prefix initialization could not start: {exc}")
            finally:
                self._finish_operation(token)

        threading.Thread(target=worker, daemon=True).start()

    def check_deps(self):
        self.log(f"🔍 Checking GTA VI port dependencies on this {OS_NAME} system...")
        checks = [
            ("git", "Downloading and updating ports"),
            ("cargo", "Building Rust-based ports"),
            ("rustup", "Rust toolchain management"),
        ]
        if not IS_WINDOWS:  # Windows runs the game directly, with no Wine, Proton, GameMode or MangoHud
            checks += [
                ("wine", "Direct Wine launch backend"),
                ("wineboot", "Wine prefix initialization"),
                ("umu-run", "Recommended Proton launch backend"),
            ]
        checks += [
            ("pwsh", "PowerShell-based port wrappers"),
            ("vulkaninfo", "Vulkan diagnostics"),
        ]
        if not IS_WINDOWS:
            checks += [
                ("gamemoderun", "Optional GameMode integration"),
                ("mangohud", "Optional performance overlay"),
            ]
        for command, purpose in checks:
            location = shutil.which(command)
            if location:
                self.log(f"✅ {command}: {location} — {purpose}")
            else:
                optional = command in {"gamemoderun", "mangohud", "pwsh", "vulkaninfo"}
                marker = "ℹ️ Optional" if optional else "❌ Missing"
                self.log(f"{marker} {command} — {purpose}")
        dxc = os.environ.get("DXC") or shutil.which("dxc")
        self.log(f"{'✅' if dxc else 'ℹ️ Optional'} DXC: {dxc or 'not found'}")
        self.log("ℹ️ Missing tools are reported only; Goop will not install packages or change drivers automatically.")

    def install_deps(self):
        dnf = shutil.which("dnf")
        if not dnf:
            self.log("❌ dnf was not found. This package helper is intended for Fedora Linux.")
            return
        pkexec = shutil.which("pkexec")
        if pkexec:
            command = [pkexec, dnf, "install", "-y", "git", "cargo", "wine"]
        else:
            # sudo needs a terminal for its password prompt. Launch a real terminal
            # instead of silently starting a detached process with no usable TTY.
            terminal = shutil.which("konsole") or shutil.which("gnome-terminal") or shutil.which("xterm")
            if not terminal:
                self.log("❌ Neither pkexec nor a supported terminal was found. Run manually: sudo dnf install -y git cargo wine")
                return
            shell_command = "sudo dnf install -y git cargo wine; echo; read -r -p 'Press Enter to close this window...'"
            if os.path.basename(terminal) == "gnome-terminal":
                command = [terminal, "--", "bash", "-lc", shell_command]
            else:
                command = [terminal, "-e", "bash", "-lc", shell_command]
        try:
            subprocess.Popen(command, start_new_session=True)
            self.log("📦 Started Fedora package installation for Git, Cargo and Wine. UMU/Proton and GPU drivers are not changed by this action.")
        except OSError as exc:
            self.log(f"❌ Could not start dependency installer: {exc}")
