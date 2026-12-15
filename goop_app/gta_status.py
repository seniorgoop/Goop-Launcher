"""GTA VI's status line on its game page ("Ready · LarpCity", "Setup isn't finished…") and what its
Play button does. Part of the GoopLauncher window class."""
import os
import time
from goop_app.common import ACCENT, SUCCESS, TEXT_MUTED, WARNING


class GtaStatus:
    _gta_status = None        # (status text, color) for GTA VI's game page
    _gta_needs_setup = False  # the game page's Play button says "Finish setup"

    def _gta_play_port(self):
        """Play GTA VI through its port when everything is ready; otherwise open what still needs setting up."""
        self._refresh_gta_status()
        if self._gta_needs_setup:
            states = getattr(self, "_setup_states", {})
            first = next((key for key in ("game", "port") if states.get(key) != "ok"), "game")
            self.switch_view("🧰 Setup", section=first)
        else:
            self._finish_setup(open_play=False)  # pressing Play also ends first-run setup
            self.run_runner()

    def _play_shaders(self):
        info = getattr(self, "_shader_info", {}) or {}
        with self.operation_lock:
            busy = self.active_operation is not None
        if info.get("pending") and info.get("replay") and not busy:
            self.precompile_shaders()
        else:
            self.switch_view("🧰 Setup", "shaders")

    def _refresh_gta_status(self):
        """Work out GTA VI's status line and the Settings status dots (cheap)."""
        if not hasattr(self, "game_exe_entry"):
            return  # GTA VI's settings aren't built yet
        game_exe = os.path.expanduser(self.game_exe_entry.get().strip() or self.detected_exe)
        game_ok = bool(game_exe) and os.path.isfile(game_exe) and os.path.basename(game_exe).lower() == "game_scarlett_master.exe"
        runner = os.path.expanduser(self.launch_file_entry.get().strip())
        runner_ok = bool(runner) and os.path.isfile(runner)
        port = self.preset_var.get()
        scanning = getattr(self, "_game_scan_running", False)

        shader_info = getattr(self, "_shader_info", {}) or {}
        if getattr(self, "_precompiling", False) or (shader_info.get("pending") and shader_info.get("replay")):
            shader_state = "warn"
        elif shader_info.get("replay") and shader_info.get("recordings"):
            shader_state = "ok"
        else:
            shader_state = None
        self._set_setup_state("game", "ok" if game_ok else (None if scanning else "bad"))
        self._set_setup_state("port", "ok" if runner_ok else "warn")
        self._set_setup_state("shaders", shader_state)

        with self.operation_lock:
            token = self.active_operation
        needs_setup = False
        if token is not None and token.get("kind") == "launch":
            with self.perf_lock:
                session = self.perf_session or {}
                started = session.get("started_monotonic")
                other_game = session.get("port") if session.get("game") else None  # a Library game, not GTA VI
            elapsed = self._format_duration(time.monotonic() - started) if started else ""
            status, color = (f"{other_game} is running" if other_game else f"Playing on {port}  ·  {elapsed}".rstrip(" ·")), SUCCESS
            if getattr(self, "_precompiling", False):
                status, color = "Compiling shaders first, the game starts right after", WARNING
        elif token is not None:
            status, color = f"{str(token.get('kind', 'Working')).capitalize()} in progress…", ACCENT
        elif game_ok and runner_ok:
            status, color = f"Ready  ·  {port}", TEXT_MUTED
        elif scanning and not game_ok:
            status, color = "Looking for your GTA VI install…", TEXT_MUTED
        else:
            missing = [] if game_ok else ["find the game"]
            if not runner_ok:
                missing.append(f"install {port}")
            status, color = "Setup isn't finished: " + " and ".join(missing), WARNING
            needs_setup = True
        self._gta_status = (status, color)
        self._gta_needs_setup = needs_setup
