"""Shader cache, Fossilize recordings and precompiling. Part of the GoopLauncher window class."""
import customtkinter as ctk
import glob
import json
import os
import shutil
import subprocess
import threading
import time
import tkinter
from datetime import datetime
from tkinter import messagebox
from goop_app.common import (
    ACCENT,
    ACCENT_HOVER,
    APP_ROOT,
    DATA_ROOT,
    BLACK,
    BORDER_COLOR,
    DANGER,
    DANGER_SOFT,
    INPUT_BG,
    SUCCESS,
    SURFACE_2,
    TEXT,
    TEXT_MUTED,
    UI_FONT,
    WARNING,
)
from goop_app import library
from goop_app.system import IS_WINDOWS, OS_NAME, notify


class Shaders:
    # ==================== SHADER PRE-COMPILER ====================
    # How it works (the same approach Steam uses on Linux):
    #  1. Goop gives GTA VI its own large, persistent shader cache (Mesa's default
    #     limit is 1 GB, which a game this size outgrows, so shaders get evicted
    #     and recompiled, which causes stutter).
    #  2. While you play, the Fossilize Vulkan layer records every pipeline the game
    #     builds (.foz files).
    #  3. Before the next launch, fossilize-replay compiles those recordings into
    #     the same cache, so the game finds them ready instead of compiling mid-game.
    SHADER_ROOT = os.path.join(DATA_ROOT, "shaders")
    SHADER_CACHE_DIR = os.path.join(SHADER_ROOT, "cache")
    SHADER_RECORDINGS_DIR = os.path.join(SHADER_ROOT, "recordings")
    SHADER_STATE_FILE = os.path.join(SHADER_ROOT, "state.json")

    @staticmethod
    def _find_fossilize_replay():
        for name in ("fossilize-replay", "fossilize_replay"):
            found = shutil.which(name)
            if found:
                return found
        # Steam ships its own copy; it is used only when no system copy exists.
        for candidate in ("~/.local/share/Steam/ubuntu12_64/fossilize_replay", "~/.steam/steam/ubuntu12_64/fossilize_replay"):
            path = os.path.expanduser(candidate)
            if os.path.isfile(path) and os.access(path, os.X_OK):
                return path
        return None

    @staticmethod
    def _find_fossilize_layer():
        """Find the VK_LAYER_fossilize manifest and how to switch it on."""
        data_dirs = [os.path.expanduser("~/.local/share")] + [d for d in os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share").split(":") if d]
        search = []
        for base in data_dirs + ["/etc"]:
            for kind in ("implicit_layer.d", "explicit_layer.d"):
                search.append((os.path.join(base, "vulkan", kind), kind.startswith("implicit")))
        for folder, implicit in search:
            for manifest in sorted(glob.glob(os.path.join(folder, "*.json"))):
                try:
                    with open(manifest, encoding="utf-8") as handle:
                        data = json.load(handle)
                except (OSError, ValueError):
                    continue
                layers = data.get("layers") if isinstance(data.get("layers"), list) else [data.get("layer")]
                for layer in layers:
                    if isinstance(layer, dict) and "fossilize" in str(layer.get("name", "")).casefold():
                        enable = layer.get("enable_environment") if isinstance(layer.get("enable_environment"), dict) else None
                        return {"name": str(layer["name"]), "implicit": implicit, "enable_environment": enable, "manifest": manifest}
        return None

    def _replay_supports_threads(self, binary):
        cache = getattr(self, "_replay_help_cache", {})
        if binary not in cache:
            try:
                result = subprocess.run([binary, "--help"], capture_output=True, text=True, timeout=5)
                cache[binary] = "--num-threads" in (result.stdout or "") + (result.stderr or "")
            except (OSError, subprocess.TimeoutExpired):
                cache[binary] = False
            self._replay_help_cache = cache
        return cache[binary]

    def _shader_cache_env(self, cache=None):
        """Environment that points every driver/translation layer at a Goop cache (GTA VI's unless given).
        Worker threads get the size read last time on the UI thread (Tk isn't thread-safe)."""
        if threading.current_thread() is threading.main_thread():
            try:
                self._shader_size_gb = max(2, min(100, int(float(self.shader_size_entry.get().strip() or "10"))))
            except ValueError:
                self._shader_size_gb = 10
        size_gb = getattr(self, "_shader_size_gb", 10)
        cache = cache or self.SHADER_CACHE_DIR
        return {
            "MESA_SHADER_CACHE_DIR": os.path.join(cache, "mesa"),
            "MESA_SHADER_CACHE_MAX_SIZE": f"{size_gb}G",
            "__GL_SHADER_DISK_CACHE": "1",
            "__GL_SHADER_DISK_CACHE_PATH": os.path.join(cache, "nvidia"),
            "__GL_SHADER_DISK_CACHE_SIZE": str(size_gb * 1024 ** 3),
            "__GL_SHADER_DISK_CACHE_SKIP_CLEANUP": "1",
            "VKD3D_SHADER_CACHE_PATH": os.path.join(cache, "vkd3d"),
        }

    def _shader_recording_env(self, base_env):
        layer = self._find_fossilize_layer()
        if not layer:
            return {}
        os.makedirs(self.SHADER_RECORDINGS_DIR, mode=0o700, exist_ok=True)
        extra = {"FOSSILIZE_DUMP_PATH": os.path.join(self.SHADER_RECORDINGS_DIR, "gta6-" + datetime.now().strftime("%Y%m%d-%H%M%S"))}
        if layer["implicit"] and layer["enable_environment"]:
            extra.update({str(k): str(v) for k, v in layer["enable_environment"].items()})
        else:
            existing = [item for item in str(base_env.get("VK_INSTANCE_LAYERS", "")).split(":") if item]
            if layer["name"] not in existing:
                existing.append(layer["name"])
            extra["VK_INSTANCE_LAYERS"] = ":".join(existing)
        return extra

    def _shader_recordings(self):
        return sorted(glob.glob(os.path.join(self.SHADER_RECORDINGS_DIR, "*.foz")))

    def _load_shader_state(self):
        try:
            with open(self.SHADER_STATE_FILE, encoding="utf-8") as handle:
                state = json.load(handle)
            if not isinstance(state, dict):
                return {}
            if not isinstance(state.get("replayed"), dict):
                state["replayed"] = {}  # damaged: precompile everything again
            return state
        except (OSError, ValueError):
            return {}

    def _save_shader_state(self, state):
        os.makedirs(self.SHADER_ROOT, mode=0o700, exist_ok=True)
        temp = self.SHADER_STATE_FILE + ".tmp"
        with open(temp, "w", encoding="utf-8") as handle:
            json.dump(state, handle, indent=1)
        os.replace(temp, self.SHADER_STATE_FILE)

    @staticmethod
    def _file_signature(path):
        try:
            info = os.stat(path)
            return [info.st_size, int(info.st_mtime)]
        except OSError:
            return None

    def _pending_recordings(self):
        replayed = self._load_shader_state().get("replayed", {})
        return [path for path in self._shader_recordings() if replayed.get(path) != self._file_signature(path)]

    def _notify_if_away(self, title, body):
        """A desktop notification, only when you're not looking at Goop. Call on the UI thread."""
        try:
            if self.focus_displayof() is not None and self.state() != "iconic":
                return  # Goop is in front: the log and the buddy already say it
        except (tkinter.TclError, KeyError):
            pass
        notify(title, body, os.path.join(APP_ROOT, "assets", "goop_logo_256.png"))

    def _run_precompile(self, token, files):
        """Replay recordings into the shader cache. Runs in a worker thread.
        Returns (compiled_count, failed_count)."""
        binary = self._find_fossilize_replay()
        if not binary or not files:
            return 0, 0
        env = os.environ.copy()
        cache_env = self._shader_cache_env()
        env.update(cache_env)
        for path in cache_env.values():
            if path.startswith(self.SHADER_CACHE_DIR):
                os.makedirs(path, mode=0o700, exist_ok=True)
        threads = ["--num-threads", str(max(1, (os.cpu_count() or 2) - 1))] if self._replay_supports_threads(binary) else []
        state = self._load_shader_state()
        replayed = state.setdefault("replayed", {})
        compiled = failed = 0
        self._precompiling = True
        try:
            for index, path in enumerate(files, start=1):
                if token.get("cancel_requested"):
                    break
                self._shader_progress = (index, len(files))
                self._ui_call(self._refresh_shader_card)
                self.log(f"🧱 Precompiling shaders {index}/{len(files)}: {os.path.basename(path)}")
                code = self._run_tracked_command(token, [binary, *threads, path], cwd=self.SHADER_ROOT, env=env)
                if token.get("cancel_requested"):
                    break
                if code == 0:
                    compiled += 1
                    replayed[path] = self._file_signature(path)
                else:
                    failed += 1
                    self.log(f"⚠️ fossilize-replay exited with code {code} for {os.path.basename(path)}")
            state["last_precompile"] = datetime.now().isoformat(timespec="seconds")
            self._save_shader_state(state)
        finally:
            self._precompiling = False
            self._shader_progress = None
            self._ui_call(self.refresh_shader_status)
        if compiled and not token.get("cancel_requested"):
            self._ui_call(lambda: self._notify_if_away("Shaders are ready", "GTA VI should stutter less now. Have fun!"))
        return compiled, failed

    def precompile_shaders(self):
        if not self._find_fossilize_replay():
            messagebox.showinfo("Fossilize not found", "Precompiling needs Fossilize (fossilize-replay). "
                                "Install it with your package manager, then try again.")
            return
        files = self._pending_recordings() or self._shader_recordings()
        if not files:
            messagebox.showinfo("Nothing to precompile yet", "Play GTA VI once with recording on. Goop records the shaders the game "
                                "builds, then precompiles them before your next launch.")
            return
        token = self._begin_operation("shader precompile")
        if token is None:
            self.log("⚠️ Another task is running. Stop it before precompiling shaders.")
            return
        self._shader_cache_env()  # Read the cache size here, on the UI thread.

        def worker():
            try:
                compiled, failed = self._run_precompile(token, files)
                if token.get("cancel_requested"):
                    self.log("⏹ Shader precompiling stopped.")
                else:
                    self.log(f"✅ Precompiled {compiled} shader recording(s)" + (f", {failed} failed" if failed else "") + ".")
            except Exception as exc:
                self.log(f"❌ Shader precompiling failed: {exc}")
            finally:
                self._finish_operation(token)
        threading.Thread(target=worker, daemon=True).start()

    def clear_shader_cache(self):
        with self.operation_lock:
            busy = self.active_operation is not None
        if busy:
            messagebox.showwarning("Busy", "Close the game and wait for running tasks to finish before clearing the shader cache.")
            return
        if not messagebox.askyesno("Clear shader cache?", "Delete Goop's compiled GTA VI shaders?\n\nUse this if you see graphical glitches after "
                                   "a driver or port update. Your recordings are kept, so the next precompile rebuilds everything."):
            return
        if os.path.isdir(self.SHADER_CACHE_DIR) and os.path.commonpath([self.SHADER_CACHE_DIR, DATA_ROOT]) == DATA_ROOT:
            shutil.rmtree(self.SHADER_CACHE_DIR, ignore_errors=True)
        state = self._load_shader_state()
        state["replayed"] = {}
        self._save_shader_state(state)
        self.log("🧹 Shader cache cleared. Recordings will be precompiled again before the next launch.")
        self.refresh_shader_status()

    @staticmethod
    def _folder_size(path):
        total = 0
        for current, _dirs, files in os.walk(path):
            for name in files:
                try:
                    total += os.lstat(os.path.join(current, name)).st_size
                except OSError:
                    pass
        return total

    def _build_shader_card(self, view, row):
        card = self.create_card(view, None, row)
        card.grid_columnconfigure(0, weight=1)
        facts = self.fact_row(card, (("cache", "Compiled cache"), ("recordings", "Recordings"), ("last", "Last precompiled")))
        facts.grid(row=1, column=0, columnspan=3, sticky="w", padx=18, pady=(18, 8))
        self.shader_stats = facts.labels
        self.shader_status_label = ctk.CTkLabel(card, text="", text_color=TEXT_MUTED, font=(UI_FONT, 12), anchor="w", justify="left", wraplength=620)
        self.shader_status_label.grid(row=2, column=0, columnspan=3, sticky="w", padx=18, pady=(0, 10))
        self.shader_progress = ctk.CTkProgressBar(card, height=12, corner_radius=4, fg_color=SURFACE_2, progress_color=ACCENT)
        self.shader_progress.grid(row=3, column=0, columnspan=3, sticky="ew", padx=15, pady=(0, 10))
        self.shader_progress.set(0)
        self.shader_progress.grid_remove()

        options = ctk.CTkFrame(card, fg_color="transparent")
        options.grid(row=4, column=0, columnspan=3, sticky="ew", padx=18, pady=(0, 6))
        self.shader_cache_var = ctk.BooleanVar(value=True)
        self.shader_record_var = ctk.BooleanVar(value=True)
        self.shader_auto_var = ctk.BooleanVar(value=True)
        cache_row = ctk.CTkFrame(options, fg_color="transparent")
        cache_row.pack(anchor="w", pady=2)
        ctk.CTkCheckBox(cache_row, text="Keep a dedicated shader cache, up to", variable=self.shader_cache_var,
                        command=self._shader_settings_changed, fg_color=ACCENT, hover_color=ACCENT_HOVER).pack(side="left")
        self.shader_size_entry = ctk.CTkEntry(cache_row, width=52, height=28, fg_color=INPUT_BG, border_color=BORDER_COLOR, justify="center")
        self.shader_size_entry.insert(0, "10")
        self.shader_size_entry.pack(side="left", padx=6)
        self.shader_size_entry.bind("<FocusOut>", lambda _event: self.save_config())
        ctk.CTkLabel(cache_row, text="GB", text_color=TEXT_MUTED).pack(side="left")
        ctk.CTkCheckBox(options, text="Record GTA VI shaders while I play (needs Fossilize)", variable=self.shader_record_var,
                        command=self._shader_settings_changed, fg_color=ACCENT, hover_color=ACCENT_HOVER).pack(anchor="w", pady=2)
        ctk.CTkCheckBox(options, text="Precompile new GTA VI shaders when I press Play", variable=self.shader_auto_var,
                        command=self._shader_settings_changed, fg_color=ACCENT, hover_color=ACCENT_HOVER).pack(anchor="w", pady=2)

        buttons = ctk.CTkFrame(card, fg_color="transparent")
        buttons.grid(row=5, column=0, columnspan=3, sticky="ew", padx=18, pady=(10, 18))
        self.precompile_btn = ctk.CTkButton(buttons, text="Precompile now", width=150, height=36, fg_color=ACCENT, text_color=BLACK,
                                            hover_color=ACCENT_HOVER, font=(UI_FONT, 13, "bold"), command=self.precompile_shaders)
        self.precompile_btn.pack(side="left")
        ctk.CTkButton(buttons, text="Clear cache", width=110, height=36, fg_color=SURFACE_2, text_color=TEXT, hover_color=DANGER_SOFT,
                      command=self.clear_shader_cache).pack(side="left", padx=8)
        self._shader_info = {}
        self._shader_progress = None
        self._precompiling = False

    def _shader_settings_changed(self):
        self.save_config()
        self.refresh_shader_status()

    def refresh_shader_status(self):
        """Measure cache/recordings in the background, then update the card."""
        if not hasattr(self, "shader_stats"):
            return

        def worker():
            info = {
                "replay": self._find_fossilize_replay(),
                "layer": self._find_fossilize_layer(),
                "cache_bytes": self._folder_size(self.SHADER_CACHE_DIR) if os.path.isdir(self.SHADER_CACHE_DIR) else 0,
                "recordings": self._shader_recordings(),
                "pending": self._pending_recordings(),
                "last": self._load_shader_state().get("last_precompile"),
            }
            info["recording_bytes"] = sum((self._file_signature(path) or [0])[0] for path in info["recordings"])  # [size, mtime]; None if gone

            def done():
                self._shader_info = info
                self._shader_measured_at = time.monotonic()
                self._refresh_shader_card()
                self._refresh_gta_status()
            self._ui_call(done)
        threading.Thread(target=worker, daemon=True).start()

    def _refresh_shader_card(self):
        if not hasattr(self, "shader_stats"):
            return
        info = self._shader_info or {}
        replay, layer = info.get("replay"), info.get("layer")
        recordings, pending = info.get("recordings") or [], info.get("pending") or []
        self.shader_stats["cache"].configure(text=self._human_size(info.get("cache_bytes", 0)) if info else "—")
        self.shader_stats["recordings"].configure(text=(f"{len(recordings)}" + (f" · {len(pending)} new" if pending else "")) if info else "—")
        last = info.get("last")
        try:
            last_text = datetime.fromisoformat(last).strftime("%b %d, %H:%M") if last else "Never"
        except ValueError:
            last_text = "Never"
        self.shader_stats["last"].configure(text=last_text)
        if self._shader_progress:
            index, total = self._shader_progress
            self.shader_progress.grid()
            self.shader_progress.set((index - 1) / max(1, total))
            text, color = f"Precompiling shaders… recording {index} of {total}. You can keep using Goop; Stop cancels.", ACCENT
        elif replay and layer:
            text, color = ("Ready. " + (f"{len(pending)} new recording(s) will be compiled before your next launch." if pending
                                        else "All recorded shaders are compiled." if recordings else "Shaders will be recorded the next time you play.")), SUCCESS
        elif not self.shader_cache_var.get():
            text, color = "Turned off. Games use the normal system shader cache.", TEXT_MUTED
        else:
            missing = [name for name, ok in (("the Fossilize layer", layer), ("fossilize-replay", replay)) if not ok]
            text = ("The bigger dedicated cache is active, which already reduces repeat stutter. For full precompiling, install "
                    + " and ".join(missing) + " from Valve's Fossilize project (github.com/ValveSoftware/Fossilize), then reopen this page.")
            color = WARNING
        if not self._shader_progress:
            self.shader_progress.grid_remove()
        self.shader_status_label.configure(text=text, text_color=color)
        busy = getattr(self, "_precompiling", False)
        self.precompile_btn.configure(state="disabled" if busy or not replay else "normal",
                                      text="Compiling…" if busy else "Precompile now")

    def _apply_shader_launch_env(self, env, user_env):
        """Add cache + recording settings to a launch, never overriding values you set yourself."""
        applied = {}
        if self.shader_cache_var.get():
            for key, value in self._shader_cache_env().items():
                if key not in user_env and key not in os.environ:
                    env[key] = value
                    applied[key] = value
                    if key.endswith(("_DIR", "_PATH")) and value.startswith(self.SHADER_CACHE_DIR):
                        os.makedirs(value, mode=0o700, exist_ok=True)
        if self.shader_record_var.get():
            recording = self._shader_recording_env(env)
            env.update(recording)
            applied.update(recording)
        return applied

    def _apply_library_shader_cache(self, game, env):
        """Give a non-Steam Library game its own shader cache folder on Linux."""
        if IS_WINDOWS or game.get("run_with") in library.STORE_RUNS or not self.shader_cache_var.get():
            return {}

        steam_cache = library.steam_shader_cache(game.get("steam_appid"))
        if steam_cache:
            # A Steam game run from Goop: reuse the shaders Steam already built, in Steam's own layout.
            cache = steam_cache
            values = self._shader_cache_env(cache)
            values.update({"MESA_SHADER_CACHE_DIR": cache, "__GL_SHADER_DISK_CACHE_PATH": os.path.join(cache, "nvidiav1"),
                           "VKD3D_SHADER_CACHE_PATH": cache, "DXVK_STATE_CACHE_PATH": os.path.join(cache, "DXVK_state_cache")})
        else:
            cache = os.path.join(self.SHADER_ROOT, "games", library.safe_slug(game["name"]) + "-" + game["id"][:6])
            values = self._shader_cache_env(cache)

        applied = {}
        for key, value in values.items():
            if key in env:
                continue
            env[key] = value
            applied[key] = value
            if (key.endswith("_DIR") or key.endswith("_PATH")) and value.startswith(cache):
                try:
                    os.makedirs(value, mode=0o700, exist_ok=True)
                except OSError as exc:
                    self.log(f"⚠️ Couldn't create the shader cache folder: {exc}")
                    return {}
        if steam_cache and applied:
            applied["_steam"] = steam_cache
        return applied

    # ==================== VIEW: SETUP ====================
    # Sections of the Setup page: (key, group, title, caption). Groups are split by a line in the rail.
    SETUP_SECTIONS = (
        # Ordered from what everyone needs to what few people touch.
        # The Settings rail shows every group but GTA VI: those are the tabs of the
        # GTA VI settings page (GTA_SETTINGS_VIEW), opened from GTA VI's game page.
        ("playing", "ALL GAMES", "Playing", "Boost and FPS stats for every game"),
        ("saves", "ALL GAMES", "Saves", "Save folders and backups, per game"),
        ("shaders", "ALL GAMES", "Shaders", "Less stutter in your games"),
        ("logins", "ALL GAMES", "Logins", "Epic, GOG, Nexus Mods and GitHub"),
        ("game", "GTA VI", "Game", "Where GTA VI is installed"),
        ("port", "GTA VI", "Port", f"The {OS_NAME} version that runs it"),
        ("launch", "GTA VI", "Launch", "Console, graphics, Steam" if IS_WINDOWS else "Console, Proton, Steam"),
        ("advanced", "GTA VI", "Advanced", "Build options and environment"),
        ("update", "GOOP", "Updates", "Your Goop version and updates"),
        ("appmenu", "GOOP", "Start Goop", "From your Start menu" if IS_WINDOWS else "From your app menu"),
        ("folders", "GOOP", "Folders", "Open any Goop or game folder"),
        ("look", "GOOP", "Appearance", "Colors, text style and size"),
        ("troubleshoot", "HELP", "Troubleshoot", "System checks and error help"),
    )
    GTA_SETTINGS_VIEW = "⚙ GTA VI settings"
    GTA_SETUP_KEYS = tuple(key for key, group, _t, _c in SETUP_SECTIONS if group == "GTA VI")
    SETUP_DOT_COLORS = {"ok": SUCCESS, "warn": WARNING, "bad": DANGER}
    # 12x12 pixel-art icons for the Setup rail ('#' = filled).
    SETUP_ICONS = {
        "playing": ("............", "..##........", "..####......", "..######....", "..########..", "..##########",
                    "..##########", "..########..", "..######....", "..####......", "..##........", "............"),
        "update": ("....####....", "....####....", "....####....", "....####....", "..########..", "...######...",
                   "....####....", ".....##.....", "............", "#..........#", "#..........#", "############"),
        "game": ("............", "............", "..########..", ".##########.", "##.#####.###", "#...###.#.##",
                 "##.#####.###", "############", "####....####", "###......###", ".#........#.", "............"),
        "port": ("............", "...#....#...", "...#....#...", "...#....#...", ".##########.", ".##########.",
                 ".##########.", "..########..", "...######...", ".....##.....", ".....##.....", ".....##....."),
        "shaders": (".....#......", ".....#....#.", ".....#......", "....###.....", "...#####....", "###########.",
                    "...#####....", "....###.....", ".....#....#.", ".....#...###", ".....#....#.", "............"),
        "saves": ("##########..", "###....##.#.", "###....##.##", "###....##.##", "############", "############",
                  "#..........#", "#..........#", "#..........#", "#..........#", "############", "............"),
        "folders": ("............", "............", "####........", "#..#........", "#...#######.", "#.........#.",
                    "#.##########", "#.#.......#.", "##.......#..", "#.........#.", "##########..", "............"),
        "look": ("...######...", ".##########.", "##.##.######", "############", "#.#####...##", "######.....#",
                 "######.....#", "#.#####...##", "############", ".##########.", "...######...", "............"),
        "launch": (".....##.....", "....####....", "....####....", "...######...", "...##..##...", "...##..##...",
                   "...######...", "..########..", ".###.##.###.", ".##..##..##.", ".....##.....", "....#..#...."),
        "advanced": (".....##.....", "..#.####.#..", ".##########.", "..########..", ".####..####.", "####....####",
                     "####....####", ".####..####.", "..########..", ".##########.", "..#.####.#..", ".....##....."),
        "logins": ("....####....", "...#....#...", "...#....#...", "...#....#...", "..########..", "..########..",
                   "..###..###..", "..###..###..", "..####.###..", "..########..", "..########..", "............"),
        "appmenu": ("............", ".###.###.###", ".###.###.###", ".###.###.###", "............", ".###.###.###",
                    ".###.###.###", ".###.###.###", "............", ".###.###.###", ".###.###.###", ".###.###.###"),
        "troubleshoot": (".......##...", "......###..#", "......###.##", "......######", ".....######.", "....#####...",
                         "...###......", "..###.......", ".###........", "###.........", "##..........", "............"),
    }
