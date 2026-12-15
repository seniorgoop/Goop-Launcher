"""Starting the game, and stopping it. Part of the GoopLauncher window class."""
import json
import os
import shlex
import shutil
import sys
import threading
import time
import uuid
from datetime import datetime
from goop_app.common import (
    DATA_ROOT,
    DANGER,
    RESOLUTION_LABELS,
    SUCCESS,
    TEXT_MUTED,
    WARNING,
    _parse_env_text,
)
from goop_app.system import IS_WINDOWS, windows_raise_tree_priority
from goop_app.system import IS_LINUX


class Launching:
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
                backup = self.backup_saves("playing", folder, backup_dir=token.get("backup_dir"))
                if backup:
                    self.log(f"💾 Saves backed up while playing: {os.path.basename(backup)}")
            except Exception as exc:
                self.log(f"⚠️ Save backup while playing skipped: {exc}")

    def run_runner(self):
        """Validate the GTA VI setup and start the selected port in a managed process group."""
        self.switch_active_game(self.GTA_ID)  # Saves (auto backups) and Mods follow the game being played
        cloud_folder = self._save_dir()
        self._cloud_pull_before_play("GTA VI", cloud_folder)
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
            self.log("❌ GTA VI wasn't found. Open GTA VI settings → Game and click Find automatically.")
            return
        if not game_exe:
            self.log("❌ Choose the game executable (game_scarlett_master.exe) under GTA VI settings → Game.")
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
                    "so if it won't start, check Port status on the GTA VI page.",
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
            self.log("❌ The port isn't set up yet. Open GTA VI settings → Port and click its setup button.")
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
            problem = "a quote (\" or ') has no closing quote" if "quotation" in str(exc) else str(exc)
            self.log(f"❌ The port's Arguments can't be read: {problem}. Fix them in GTA VI settings → Port, "
                     "or clear the box and run the port setup again to fill it in.")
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
                self.log("❌ A Windows .exe can't run directly on Linux. Set Launch method to UMU / Proton or Wine (GTA VI settings → Launch).")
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
            session_root = os.path.join(DATA_ROOT, "performance", "mangohud", stamp)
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
        except ValueError:
            self.log("❌ “Skip the first … seconds” in Settings → Playing must be a whole number from 0 to 1800.")
            if mangohud_csv_dir:
                shutil.rmtree(os.path.dirname(mangohud_csv_dir), ignore_errors=True)
            return
        self.save_config()
        token = self._begin_operation("launch")
        if token is not None:
            token["backup_dir"] = self.SAVE_BACKUP_DIR  # GTA VI's (picked at the top)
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
                        backup = self.backup_saves("auto", auto_backup_folder, backup_dir=token.get("backup_dir"))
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
                self._cloud_push_after_play("GTA VI", cloud_folder)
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
