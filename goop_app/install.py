"""Installing ports, building them, and setting up Wine. Part of the GoopLauncher window class."""
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import subprocess
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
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
    RUNNERS_DIR,
    SUCCESS,
    TEXT_MUTED,
    WARNING,
)
from goop_app.system import IS_WINDOWS, windows_gpu_vendor
from goop_app.system import OS_NAME
from goop_app.system import user_data_dir
from goop_app.common import LARP_PRESET, TEST_CHANNEL
from goop_app.common import GitHubHTTPError, GitHubUnreachable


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
                raise GitHubHTTPError("GitHub's API rate limit for your network has been reached (60 requests per hour without sign-in)." + when,
                                      exc.code) from None
            raise GitHubHTTPError(f"GitHub answered HTTP {exc.code} for {url}.", exc.code) from None
        except (urllib.error.URLError, TimeoutError, ConnectionError) as exc:
            raise GitHubUnreachable(f"Could not reach GitHub: {getattr(exc, 'reason', exc)}. Check your internet connection.") from None

    @staticmethod
    def _safe_extract_zip(archive_path, destination):
        """Extract a ZIP without path traversal or symlink writes. Everything is checked and unpacked
        into a hidden staging folder first; files only replace the ones in destination once the whole
        archive came out intact, so a damaged ZIP never leaves saves or a port half-written."""
        destination = os.path.realpath(destination)
        os.makedirs(destination, exist_ok=True)
        with zipfile.ZipFile(archive_path, "r") as archive:
            infos = archive.infolist()
            if len(infos) > 50000:
                raise RuntimeError("The release archive contains an unexpectedly large number of files.")
            require_free_space(destination, sum(info.file_size for info in infos), "unpacking " + os.path.basename(archive_path))
            entries, total_uncompressed = [], 0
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
                if not info.is_dir() and os.path.isdir(target):
                    raise RuntimeError(f"A folder is in the way of {info.filename}")
                entries.append((info, os.path.relpath(target, destination), target, mode))
            staging = tempfile.mkdtemp(prefix=".goop-unpack-", dir=destination)
            try:
                for info, relative, target, mode in entries:
                    staged = os.path.join(staging, relative)
                    if info.is_dir():
                        os.makedirs(staged, exist_ok=True)
                        continue
                    os.makedirs(os.path.dirname(staged), exist_ok=True)
                    with archive.open(info, "r") as source, open(staged, "wb") as output:
                        shutil.copyfileobj(source, output, length=1024 * 1024)
                    if mode & 0o111 or target.lower().endswith((".sh", ".appimage")):
                        try:
                            os.chmod(staged, 0o755)
                        except OSError:
                            pass
                for info, relative, target, mode in entries:  # all intact: move them into place
                    if info.is_dir():
                        os.makedirs(target, exist_ok=True)
                    else:
                        os.makedirs(os.path.dirname(target), exist_ok=True)
                        os.replace(os.path.join(staging, relative), target)
            finally:
                shutil.rmtree(staging, ignore_errors=True)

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
                try:
                    self._safe_extract_zip(archive_path, staging)
                except (zipfile.BadZipFile, EOFError):
                    try:
                        os.remove(archive_path)  # don't keep a broken multi-GB file around
                    except OSError:
                        pass
                    raise RuntimeError("The downloaded package was damaged, so it was deleted and nothing was installed. "
                                       "Click the setup button again to download it fresh.") from None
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
        # Never ask for a login: a mistyped or private URL should fail with a message, not wait for a
        # password (or pop up a sign-in window on Windows).
        env = dict(os.environ, GIT_TERMINAL_PROMPT="0", GCM_INTERACTIVE="never", GIT_ASKPASS="", SSH_ASKPASS="")
        code = self._run_tracked_command(token, command, cwd=os.path.dirname(destination), env=env)
        if token["cancel_requested"]:
            raise RuntimeError("Setup cancelled.")
        if code != 0:
            if action == "Cloning":
                raise RuntimeError(f"Couldn't download the port from {repo_url}. Check that the address is right, "
                                   "that the repository is public, and that you're online.")
            raise RuntimeError("Couldn't update the port (Git exit code {code}). Check that you're online; if you changed "
                               "files in the port's folder, Git may refuse to update over them.".format(code=code))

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
