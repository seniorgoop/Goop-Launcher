"""Windows-only ports: Vodka (a Windows fork of LarpCity) and FoxHound. Part of the GoopLauncher window class."""
import http.client
import os
import re
import shutil
import tempfile
import time
import urllib.error
import urllib.request
import zipfile
from goop_app.common import DOWNLOADS_DIR, GOOP_VERSION, PORTS_DIR, require_free_space
from goop_app.common import SUCCESS, GitHubHTTPError


class WindowsPorts:
    # ---------- Vodka (skuza-oss/vodka): a Windows fork of larp ----------
    VODKA_RELEASE_API = "https://api.github.com/repos/skuza-oss/vodka/releases/latest"
    VODKA_HOME = os.path.join(os.environ.get("LOCALAPPDATA") or os.path.expanduser("~"), "vodka")  # its saves and shader cache
    VODKA_RUNTIMES = ("D3D12", "FSR", "SDL3")  # Agility SDK is required; FSR upscaling and SDL3 (controllers) are cheap extras

    @staticmethod
    def _find_vodka_exe(root):
        for current, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            if "vodka.exe" in files:
                return os.path.join(current, "vodka.exe")
        return ""

    DOWNLOAD_ATTEMPTS = 3
    DOWNLOAD_RETRY_WAITS = (3, 8)  # seconds before the 2nd and 3rd try

    def _download_to(self, url, path, token, label="", step=25, expected_size=0):
        """Download url to path through a .part file (deleted again on failure or cancel).

        A dropped connection is tried again up to DOWNLOAD_ATTEMPTS times in all,
        picking up where it stopped when the server allows it."""
        if not url.lower().startswith("https://"):
            raise RuntimeError(f"Refusing a non-HTTPS download: {url}")
        part = path + ".part"

        def drop_part():
            try:
                os.remove(part)
            except OSError:
                pass

        def cancelled():
            if token.get("cancel_requested"):
                raise RuntimeError("Download cancelled.")

        drop_part()  # never resume a leftover from an earlier run
        try:
            for attempt in range(1, self.DOWNLOAD_ATTEMPTS + 1):
                start = os.path.getsize(part) if os.path.exists(part) else 0
                headers = {"User-Agent": f"GoopLauncher/{GOOP_VERSION}"}
                if start:
                    headers["Range"] = f"bytes={start}-"
                try:
                    request = urllib.request.Request(url, headers=headers)
                    with urllib.request.urlopen(request, timeout=60) as response:
                        resumed = bool(start) and response.status == 206
                        if not resumed:
                            start = 0
                        length = int(response.headers.get("Content-Length") or 0)
                        total = (start + length if length else 0) or expected_size
                        if attempt == 1:
                            require_free_space(os.path.dirname(path), total, label or "this download")
                        done, last = start, -step
                        with open(part, "ab" if resumed else "wb") as output:
                            while True:
                                cancelled()
                                chunk = response.read(1024 * 1024)
                                if not chunk:
                                    break
                                output.write(chunk)
                                done += len(chunk)
                                if label and total and done * 100 // total >= last + step:
                                    last = done * 100 // total
                                    self.log(f"⬇ {label}: {last}%")
                        if length and done < start + length:  # the reader ends quietly when a connection drops
                            raise ConnectionError(f"connection closed after {done} of {start + length} bytes")
                    if expected_size and done != expected_size:
                        raise RuntimeError(f"Download size mismatch: received {done} bytes, expected {expected_size} bytes.")
                    os.replace(part, path)
                    return
                except urllib.error.HTTPError as exc:
                    if exc.code == 416:  # the server won't resume: start over
                        drop_part()
                        problem = exc
                    elif exc.code < 500:
                        raise RuntimeError(f"The download address answered “{exc.code} {exc.reason}”. The file may have "
                                           "moved; try again later or update Goop.") from None
                    else:
                        problem = exc
                except (urllib.error.URLError, TimeoutError, ConnectionError,
                        http.client.IncompleteRead, http.client.RemoteDisconnected) as exc:
                    problem = exc  # kept: Python clears exc when the except block ends
                if attempt == self.DOWNLOAD_ATTEMPTS:
                    raise RuntimeError(f"The download failed {attempt} times ({problem}). Check your internet connection, "
                                       "then try again.") from problem
                wait = self.DOWNLOAD_RETRY_WAITS[min(attempt, len(self.DOWNLOAD_RETRY_WAITS)) - 1]
                self.log(f"⚠️ {label or 'Download'} interrupted ({problem}); trying again in {wait} s...")
                for _ in range(wait * 4):
                    cancelled()
                    time.sleep(0.25)
        except BaseException:
            drop_part()
            raise

    @staticmethod
    def _parse_vodka_runtimes(text):
        """Read the runtime table (download URLs and SHA-256 sums) from Vodka's own
        scripts/get-runtimes.ps1, so Goop follows whatever versions the release pins."""
        variables = dict(re.findall(r"^\$(\w+)\s*=\s*'([^']*)'", text, re.M))
        expand = lambda value: re.sub(r"\$(\w+)", lambda m: variables.get(m.group(1), m.group(0)), value)
        components = {}
        for block in re.finditer(r"^ {4}(\w+) = @\{\n(.*?)^ {4}\}", text, re.M | re.S):
            name, body = block.group(1), block.group(2)

            def field(key):
                found = re.search(rf"^\s*{key}\s*=\s*(.+?)\s*$", body, re.M)
                if not found:
                    return ""
                value = found.group(1)
                if value[:1] == "'" and value[-1:] == "'":
                    return value[1:-1]
                return expand(value.strip('"'))
            files = [(file_name, sha.lower(), source or file_name) for file_name, sha, source in
                     re.findall(r"New-RuntimeFile '([^']+)' '([0-9A-Fa-f]{64})'(?: '([^']+)')?", body)]
            components[name] = {"label": field("Label") or name, "folder": field("Folder"), "base": field("Base"),
                                "archive": field("Archive"), "archive_sha": field("ArchiveSha256").lower(), "files": files}
        return components

    def _install_vodka_runtimes(self, vodka_dir, token):
        """Fetch the runtimes vodka.exe needs beside it, exactly as Vodka's own
        get-runtimes.ps1 pins them: every archive and file is SHA-256 checked, and
        files are only moved into place once all of a runtime's files have passed."""
        script = os.path.join(vodka_dir, "scripts", "get-runtimes.ps1")
        if not os.path.isfile(script):
            raise RuntimeError("This Vodka release has no scripts/get-runtimes.ps1, so Goop can't tell which runtimes it needs. Nothing was changed.")
        with open(script, encoding="utf-8-sig") as handle:
            runtimes = self._parse_vodka_runtimes(handle.read())
        if not runtimes.get("D3D12", {}).get("files"):
            raise RuntimeError("Vodka's runtime list has no Direct3D 12 Agility SDK entry. Nothing was changed.")
        root = os.path.realpath(vodka_dir)
        for name in self.VODKA_RUNTIMES:
            runtime = runtimes.get(name)
            if not runtime or not runtime["files"]:
                self.log(f"ℹ️ This Vodka release doesn't list {name} any more; skipping it.")
                continue
            folder = os.path.join(root, runtime["folder"]) if runtime["folder"] else root
            for file_name, _sha, _source in runtime["files"]:
                target = os.path.realpath(os.path.join(folder, file_name))
                if os.path.commonpath([root, target]) != root:
                    raise RuntimeError(f"{runtime['label']} lists a file outside Vodka's folder ({file_name}). Nothing was installed.")
            todo = [f for f in runtime["files"]
                    if not (os.path.isfile(os.path.join(folder, f[0])) and self._hash_file(os.path.join(folder, f[0])) == f[1])]
            if not todo:
                self.log(f"✅ {runtime['label']} is already in place.")
                continue
            self.log(f"⬇ Downloading {runtime['label']}...")
            stage = tempfile.mkdtemp(prefix=".runtime-", dir=root)
            try:
                archive = None
                if runtime["archive"]:
                    archive_path = os.path.join(stage, "archive.zip")
                    self._download_to(runtime["archive"], archive_path, token, runtime["label"])
                    if not runtime["archive_sha"] or self._hash_file(archive_path) != runtime["archive_sha"]:
                        raise RuntimeError(f"{runtime['label']} failed its SHA-256 check. Nothing was installed.")
                    archive = zipfile.ZipFile(archive_path)
                for file_name, sha, source in todo:
                    staged = os.path.join(stage, "files", file_name)
                    os.makedirs(os.path.dirname(staged), exist_ok=True)
                    if archive is not None:
                        try:
                            with archive.open(source) as src, open(staged, "wb") as out:
                                shutil.copyfileobj(src, out)
                        except KeyError:
                            raise RuntimeError(f"{runtime['label']} doesn't contain {source}. Nothing was installed.") from None
                    else:
                        if not runtime["base"]:
                            raise RuntimeError(f"Vodka's runtime list has no download address for {runtime['label']}.")
                        self._download_to(f"{runtime['base']}/{source}", staged, token)
                    if self._hash_file(staged) != sha:
                        raise RuntimeError(f"{file_name} ({runtime['label']}) failed its SHA-256 check. Nothing was installed.")
                if archive is not None:
                    archive.close()
                for file_name, _sha, _source in todo:
                    target = os.path.join(folder, file_name)
                    os.makedirs(os.path.dirname(target), exist_ok=True)
                    os.replace(os.path.join(stage, "files", file_name), target)
            finally:
                shutil.rmtree(stage, ignore_errors=True)
            self.log(f"🔐 {runtime['label']} verified and installed.")

    def _auto_setup_vodka(self, token):
        self.log("🔎 Checking Vodka's latest release...")
        release = self._http_json(self.VODKA_RELEASE_API)
        if not isinstance(release, dict):
            raise RuntimeError("GitHub returned an unexpected release response. Try again in a minute.")
        assets = {a.get("name"): a for a in release.get("assets") or [] if isinstance(a, dict)}
        asset = assets.get("vodka-win64.zip")
        if not asset or not asset.get("browser_download_url"):
            raise RuntimeError("Vodka's latest release has no vodka-win64.zip. Nothing was downloaded.")
        tag = release.get("tag_name") or release.get("name") or "unknown"
        install_parent = os.path.join(PORTS_DIR, "Vodka")
        install_dir = os.path.join(install_parent, re.sub(r"[^A-Za-z0-9._-]+", "_", tag))
        exe = self._find_vodka_exe(install_dir) if os.path.isdir(install_dir) else ""
        if exe:
            self.log(f"✅ Vodka {tag} is already installed; reusing it.")
        else:
            # The checksum comes from GitHub's asset digest, or else the release's SHA256SUMS.txt.
            expected = (asset.get("digest") or "").lower().replace("sha256:", "").strip()
            sums = assets.get("SHA256SUMS.txt")
            if not expected and sums and sums.get("browser_download_url"):
                os.makedirs(DOWNLOADS_DIR, exist_ok=True)
                sums_path = os.path.join(DOWNLOADS_DIR, "vodka-SHA256SUMS.txt")
                self._download_to(sums["browser_download_url"], sums_path, token)
                with open(sums_path, encoding="utf-8", errors="replace") as handle:
                    found = re.search(r"^([0-9a-fA-F]{64})\s+\*?vodka-win64\.zip\s*$", handle.read(), re.M)
                expected = found.group(1).lower() if found else ""
            if not expected:
                raise RuntimeError("Couldn't find a SHA-256 checksum for vodka-win64.zip, so nothing was installed.")
            os.makedirs(install_parent, exist_ok=True)
            os.makedirs(DOWNLOADS_DIR, exist_ok=True)
            archive_path = os.path.join(DOWNLOADS_DIR, f"vodka-{os.path.basename(install_dir)}-win64.zip")
            self.log(f"⬇ Downloading Vodka {tag} ({int(asset.get('size') or 0) / (1024 * 1024):.1f} MiB)...")
            self._download_to(asset["browser_download_url"], archive_path, token, "Vodka")
            if self._hash_file(archive_path) != expected:
                os.remove(archive_path)
                raise RuntimeError("vodka-win64.zip failed its SHA-256 check. The download was deleted and nothing was installed.")
            self.log("🔐 SHA-256 verified.")
            staging = tempfile.mkdtemp(prefix=".install-", dir=install_parent)
            try:
                self._safe_extract_zip(archive_path, staging)
                if not self._find_vodka_exe(staging):
                    raise RuntimeError("The release didn't contain vodka.exe. Nothing was installed.")
                if os.path.exists(install_dir):
                    raise RuntimeError(f"The install folder already exists: {install_dir}. It was not overwritten.")
                os.replace(staging, install_dir)
                staging = ""
            finally:
                if staging:
                    shutil.rmtree(staging, ignore_errors=True)
            try:
                os.remove(archive_path)
            except OSError:
                pass
            exe = self._find_vodka_exe(install_dir)
        self._install_vodka_runtimes(os.path.dirname(exe), token)
        for sub in ("data", "cache"):
            os.makedirs(os.path.join(self.VODKA_HOME, sub), exist_ok=True)
        console_arg = "series-x" if getattr(self, "_setup_console", "Series X") == "Series X" else "series-s"
        self._apply_port_configuration(os.path.dirname(exe), exe, f'run "{{game_exe}}" --execute --console {console_arg}',
                                       "Native", f"Vodka {tag} installed and configured")
        self._auto_detect_game_exe_for_setup()
        self.log(f"✅ Vodka {tag} is ready at {install_dir}")
        self.log(f"ℹ️ Vodka's saves and shader cache live in {self.VODKA_HOME}. Its first start can take a while as it prepares shaders.")

    def _apply_vodka_env(self, runner_file, user_env, env):
        """Vodka reads LarpCity's variables. Its saves and caches go to VODKA_HOME, so Goop's save
        backups find them. Anything set under Environment variables wins."""
        vodka_env = {"LARP_DATA_DIR": os.path.join(self.VODKA_HOME, "data"),
                     "LARP_CACHE_DIR": os.path.join(self.VODKA_HOME, "cache"),
                     "LARP_RESOLUTION": {"720p": "1280x720", "1080p": "1920x1080", "1440p": "2560x1440",
                                         "4K": "3840x2160"}.get(self.res_var.get(), "2560x1440")}
        fsr_dir = os.path.join(os.path.dirname(runner_file), "fsr")
        if os.path.isdir(fsr_dir):
            vodka_env["LARP_FSR_PATH"] = fsr_dir
        for key, value in vodka_env.items():
            if key not in user_env:
                env[key] = value
        for sub in ("data", "cache"):
            os.makedirs(os.path.join(self.VODKA_HOME, sub), exist_ok=True)

    # ---------- FoxHound (readmet3xt-lab/foxhound): a Windows port with its own launcher ----------
    FOXHOUND_RELEASE_API = "https://api.github.com/repos/readmet3xt-lab/foxhound/releases/latest"

    def _auto_setup_foxhound(self, token):
        self.log("🔎 Checking FoxHound's latest release...")
        try:
            release = self._http_json(self.FOXHOUND_RELEASE_API)
        except GitHubHTTPError as exc:
            if exc.code != 404:  # 404: the repository has no release at all
                raise
            release = None
        if not isinstance(release, dict) or not release.get("tag_name"):
            raise RuntimeError(
                "FoxHound has no published release yet, so there is nothing to install. "
                "Check https://github.com/readmet3xt-lab/foxhound/releases later."
            )
        assets = {
            a.get("name"): a
            for a in release.get("assets") or []
            if isinstance(a, dict)
        }
        asset = assets.get("foxhound-windows-x64.zip")
        if not asset or not asset.get("browser_download_url"):
            raise RuntimeError(
                "FoxHound's latest release has no foxhound-windows-x64.zip. Nothing was downloaded."
            )
        tag = release.get("tag_name")
        install_parent = os.path.join(PORTS_DIR, "FoxHound")
        install_dir = os.path.join(
            install_parent, re.sub(r"[^A-Za-z0-9._-]+", "_", tag)
        )
        exe = (
            self._find_foxhound_exe(install_dir)
            if os.path.isdir(install_dir)
            else ""
        )
        if exe:
            self.log(f"✅ FoxHound {tag} is already installed; reusing it.")
        else:
            expected = (
                (asset.get("digest") or "")
                .lower()
                .replace("sha256:", "")
                .strip()
            )
            if not expected:
                raise RuntimeError(
                    "GitHub didn't give a SHA-256 checksum for foxhound-windows-x64.zip, "
                    "so nothing was installed."
                )
            os.makedirs(install_parent, exist_ok=True)
            os.makedirs(DOWNLOADS_DIR, exist_ok=True)
            archive_path = os.path.join(
                DOWNLOADS_DIR, f"foxhound-{os.path.basename(install_dir)}.zip"
            )
            size_mb = int(asset.get("size") or 0) / (1024 * 1024)
            self.log(f"⬇ Downloading FoxHound {tag} ({size_mb:.1f} MiB)...")
            self._download_to(
                asset["browser_download_url"], archive_path, token, "FoxHound"
            )
            if self._hash_file(archive_path) != expected:
                os.remove(archive_path)
                raise RuntimeError(
                    "foxhound-windows-x64.zip failed its SHA-256 check. "
                    "The download was deleted and nothing was installed."
                )
            self.log("🔐 SHA-256 verified.")
            staging = tempfile.mkdtemp(prefix=".install-", dir=install_parent)
            try:
                self._safe_extract_zip(archive_path, staging)
                if not self._find_foxhound_exe(staging):
                    raise RuntimeError(
                        "The release didn't contain Foxhound.exe. Nothing was installed."
                    )
                if os.path.exists(install_dir):
                    raise RuntimeError(
                        f"The install folder already exists: {install_dir}. It was not overwritten."
                    )
                os.replace(staging, install_dir)
                staging = ""
            finally:
                if staging:
                    shutil.rmtree(staging, ignore_errors=True)
            try:
                os.remove(archive_path)
            except OSError:
                pass
            exe = self._find_foxhound_exe(install_dir)
        self._apply_port_configuration(
            os.path.dirname(exe),
            exe,
            "",
            "Native",
            f"FoxHound {tag} installed and configured",
        )
        self._auto_detect_game_exe_for_setup()
        self.log(f"✅ FoxHound {tag} is ready at {install_dir}")
        self.log(
            "ℹ️ Play opens FoxHound's own launcher. Pick your game folder there the first time."
        )
        self._ui_call(
            lambda: self.runner_status.configure(
                text=f"✅ FoxHound {tag} is installed. Press Play to open its launcher.",
                text_color=SUCCESS,
            )
        )

    @staticmethod
    def _find_foxhound_exe(root):
        """FoxHound's launcher, Foxhound.exe."""
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if not d.startswith(".")]
            for fname in filenames:
                if fname.lower() == "foxhound.exe":
                    return os.path.join(dirpath, fname)
        return ""
