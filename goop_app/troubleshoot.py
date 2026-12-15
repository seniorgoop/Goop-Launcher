"""Troubleshoot checks, the error explainer and crash help. Part of the GoopLauncher window class."""
import customtkinter as ctk
import glob
import json
import os
import platform
import re
import shlex
import shutil
import subprocess
import threading
import tkinter
from datetime import datetime, timezone
from tkinter import filedialog
from goop_app.common import (
    HIDDEN_ERRORS_FILE,
    _note_error,
    ACCENT,
    ACCENT_HOVER,
    BLACK,
    BORDER_COLOR,
    DANGER,
    DIVIDER,
    GOOP_VERSION,
    HOVER_BG,
    INPUT_BG,
    LAUNCH_OPTIONS,
    MONO_FONT,
    SUCCESS,
    SURFACE_2,
    TEXT,
    TEXT_FAINT,
    TEXT_MUTED,
    UI_FONT,
    WARNING,
    _blend,
    _match_known_messages,
    _scrub_home,
)
from goop_app.system import IS_LINUX, IS_WINDOWS
from goop_app.system import OS_NAME
from goop_app import library



def _last_output_lines(lines, count=4, width=90):
    """The game's last few real lines of output, cleaned up for a dialog."""
    if not lines:
        return []
    ansi_escape = re.compile(r'\x1b\[[0-9;]*[A-Za-z]')
    filtered = []
    for line in lines:
        if line is None:
            continue
        stripped = ansi_escape.sub('', line).strip()
        if not stripped or not re.search(r'\w', stripped):
            continue
        if len(stripped) > width:
            stripped = stripped[:width].rstrip() + '…'
        filtered.append(stripped)
    return filtered[-count:]

class Troubleshoot:
    def build_compatibility_view(self, view):
        """Setup > Troubleshoot: system checks and the plain-English error explainer."""
        actions = self.section_header(view, "Troubleshoot", f"Checks what the picked game needs on {OS_NAME}.")
        self.game_picker(actions).pack(side="left", padx=(0, 12))
        ctk.CTkButton(actions, text="Export report", width=120, height=40, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      font=(UI_FONT, 13, "bold"), command=self.export_diagnostic_report).pack(side="left", padx=(0, 8))
        self.diag_run_btn = ctk.CTkButton(actions, text="↻  Run checks", width=130, height=40, fg_color=ACCENT, text_color=BLACK,
                                          hover_color=ACCENT_HOVER, font=(UI_FONT, 13, "bold"), command=self.run_compatibility_check)
        self.diag_run_btn.pack(side="left")

        # One card: the verdict on top, then every check as a line.
        summary = self.create_card(view, None, 1)
        summary.grid_columnconfigure(0, weight=1)
        self.diag_score_label = ctk.CTkLabel(summary, text="Not checked yet", text_color=TEXT, anchor="w",
                                             font=ctk.CTkFont(family=UI_FONT, size=18, weight="bold"))
        self.diag_score_label.grid(row=0, column=0, sticky="w", padx=18, pady=(16, 0))
        self.diag_score_detail = ctk.CTkLabel(summary, text="Click Run checks to see if everything's ready.",
                                              text_color=TEXT_MUTED, anchor="w", font=(UI_FONT, 12))
        self.diag_score_detail.grid(row=1, column=0, sticky="w", padx=18, pady=(0, 8))
        self.diag_progress = ctk.CTkProgressBar(summary, height=12, corner_radius=3, fg_color=SURFACE_2, progress_color=ACCENT)
        self.diag_progress.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 8))
        self.diag_progress.set(0)
        self.diag_progress.grid_remove()  # shown once checks have run (an empty bar shows a stray dot)
        self.diag_grid = ctk.CTkFrame(summary, fg_color="transparent", height=1)
        self.diag_grid.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 10))
        self.diag_grid.grid_columnconfigure(1, weight=1)

        self.explain_toggle_btn = ctk.CTkButton(view, text="Explain an error message  ▸", width=10, height=30, fg_color="transparent",
                                                hover_color=HOVER_BG, text_color=TEXT_FAINT, font=(UI_FONT, 12),
                                                command=self._toggle_explainer)
        self.explain_toggle_btn.grid(row=2, column=0, sticky="w", pady=(0, 8))
        explain = self.create_card(view, None, 3)
        self.explain_card = explain
        explain.grid_columnconfigure(0, weight=1)
        self.compatibility_log_input = ctk.CTkTextbox(explain, height=110, fg_color=INPUT_BG, text_color=TEXT,
                                                      font=(MONO_FONT, 11), border_width=1, border_color=BORDER_COLOR, corner_radius=12)
        self.compatibility_log_input.grid(row=1, column=0, sticky="ew", padx=18, pady=(18, 10))
        buttons = ctk.CTkFrame(explain, fg_color="transparent")
        buttons.grid(row=2, column=0, sticky="ew", padx=18, pady=(0, 10))
        ctk.CTkButton(buttons, text="Explain", width=100, height=34, fg_color=ACCENT, text_color=BLACK, hover_color=ACCENT_HOVER,
                      font=(UI_FONT, 13, "bold"), command=self.diagnose_log_excerpt).pack(side="left")
        ctk.CTkButton(buttons, text="Read from activity log", width=130, height=34, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                      command=self.diagnose_console_log).pack(side="left", padx=8)
        self.diag_explain_frame = ctk.CTkFrame(explain, fg_color="transparent", height=1)
        self.diag_explain_frame.grid(row=3, column=0, sticky="ew", padx=18, pady=(0, 14))
        self.diag_explain_frame.grid_columnconfigure(0, weight=1)
        explain.grid_remove()
        self._diag_has_run = False
        self._render_diag_tiles(None)

    def _toggle_explainer(self, show=None):
        show = not self.explain_card.winfo_manager() if show is None else show
        if show:
            self.explain_card.grid()
            self.explain_toggle_btn.configure(text="Explain an error message  ▾")
        else:
            self.explain_card.grid_remove()
            self.explain_toggle_btn.configure(text="Explain an error message  ▸")

    DIAG_STATUS_STYLE = {
        "ok": ("✓  Ready", SUCCESS),
        "warn": ("!  Attention", WARNING),
        "fail": ("✕  Fix needed", DANGER),
        "info": ("i  Info", TEXT_MUTED),
    }

    def _render_diag_tiles(self, items):
        """Each check as one line: status dot, name, what Goop found, and a fix when needed."""
        for widget in self.diag_grid.winfo_children():
            widget.destroy()
        if not items:
            return
        for index, item in enumerate(items):
            status = item.get("status")
            _label, color = self.DIAG_STATUS_STYLE.get(status, ("", TEXT_FAINT))
            ctk.CTkFrame(self.diag_grid, height=1, fg_color=DIVIDER).grid(row=index * 2, column=0, columnspan=3, sticky="ew")
            ctk.CTkLabel(self.diag_grid, text="●", width=14, text_color=color, font=(UI_FONT, 10)).grid(
                row=index * 2 + 1, column=0, sticky="nw", pady=(9, 0))
            ctk.CTkLabel(self.diag_grid, text=item["title"], text_color=TEXT, anchor="w", width=150,
                         font=ctk.CTkFont(family=UI_FONT, size=13, weight="bold")).grid(row=index * 2 + 1, column=1, sticky="nw", padx=(8, 0), pady=7)
            detail = item.get("detail") or ""
            if item.get("fix") and status in ("fail", "warn"):
                detail += "\n→ " + item["fix"]
            ctk.CTkLabel(self.diag_grid, text=detail, text_color=TEXT_MUTED if status not in ("fail", "warn") else TEXT,
                         anchor="w", justify="left", wraplength=430, font=(UI_FONT, 12)).grid(row=index * 2 + 1, column=2, sticky="w", padx=(12, 0), pady=7)

    def _apply_diag_results(self, items):
        scored = [item for item in items if item["status"] != "info"]
        passed = sum(1 for item in scored if item["status"] == "ok")
        fails = sum(1 for item in scored if item["status"] == "fail")
        warns = sum(1 for item in scored if item["status"] == "warn")
        if fails:
            title, color = f"{fails} thing{'s' if fails != 1 else ''} to fix before playing", DANGER
        elif warns:
            title, color = f"Almost ready · {warns} to look at", WARNING
        else:
            title, color = "All set · ready to play", SUCCESS
        self.diag_score_label.configure(text=title)
        self.diag_score_detail.configure(text=f"{passed} of {len(scored)} checks passed · checked at {datetime.now().strftime('%H:%M')}")
        self.diag_progress.configure(progress_color=color)
        self.diag_progress.grid()
        self._set_setup_state("troubleshoot", "bad" if fails else ("warn" if warns else "ok"))
        self.diag_progress.set(passed / len(scored) if scored else 0)
        self._render_diag_tiles(items)

    def _collect_system_identity(self):
        os_fields = {}
        os_release = self._read_text_file("/etc/os-release")
        for line in os_release.splitlines():
            if "=" not in line or line.lstrip().startswith("#"):
                continue
            key, raw_value = line.split("=", 1)
            key = key.strip()
            if not re.fullmatch(r"[A-Z0-9_]+", key):
                continue
            try:
                parsed_value = shlex.split(raw_value, posix=True)
                os_fields[key] = parsed_value[0] if parsed_value else ""
            except ValueError:
                os_fields[key] = raw_value.strip().strip('"').strip("'")
        os_name = os_fields.get("PRETTY_NAME") or os_fields.get("NAME") or "Unknown Linux distribution"
        os_id = os_fields.get("ID", "").strip().lower()
        os_version = os_fields.get("VERSION_ID", "").strip()
        cpu_model = "Unknown CPU"
        cpu_info = self._read_text_file("/proc/cpuinfo")
        for line in cpu_info.splitlines():
            if line.lower().startswith(("model name", "hardware")) and ":" in line:
                cpu_model = line.split(":", 1)[1].strip()
                break
        gpu = self._read_gpu_metrics(blocking=False)
        driver = (gpu or {}).get("driver") or "Unknown"
        if gpu and gpu.get("vendor") == "AMD" and driver == "Unknown":
            for card_path in glob.glob("/sys/class/drm/card[0-9]*"):
                device = os.path.join(card_path, "device")
                if self._read_text_file(os.path.join(device, "vendor")).lower() == "0x1002":
                    driver_link = os.path.join(device, "driver")
                    try:
                        driver = os.path.basename(os.path.realpath(driver_link)) or "Unknown"
                    except OSError:
                        pass
                    break
        _ram_used, ram_total, _ram_percent = self._read_memory_metrics()
        return {
            "os_family": "Linux",
            "os_id": os_id,
            "os_version": os_version,
            "os_name": os_name,
            "kernel": platform.release(),
            "architecture": platform.machine(),
            "cpu_model": cpu_model,
            "gpu_model": (gpu or {}).get("name", "Unknown GPU"),
            "gpu_vendor": (gpu or {}).get("vendor", "Unknown"),
            "gpu_driver": driver,
            "gpu_vram_bytes": (gpu or {}).get("vram_total"),
            "system_ram_bytes": ram_total,
        }

    def _gather_compat_inputs(self):
        """Read widget values on the UI thread; the checks themselves run in a worker."""
        game = self._active_library_game()
        return {
            "library_game": dict(game) if game else None,
            "game_dir": os.path.expanduser(self.game_folder_entry.get().strip()),
            "game_exe": os.path.expanduser(self.game_exe_entry.get().strip() or self.detected_exe),
            "runner_file": os.path.expanduser(self.launch_file_entry.get().strip()),
            "prefix": os.path.expanduser(self.wineprefix_entry.get().strip()),
            "proton": self.proton_var.get(),
            "gamemode": bool(self.gamemode_var.get()),
            "mangohud": bool(self.mangohud_var.get()),
            "port": self.preset_var.get(),
            "env_text": self.env_box.get("1.0", "end"),
            "last_ntsync": next((item.get("session", {}).get("ntsync_active") for item in self.benchmark_history_items
                                 if "ntsync_active" in item.get("session", {})), None),
        }

    # ---- NTSYNC: the kernel's fast thread-sync for Windows games ----
    NTSYNC_DEVICE = "/dev/ntsync"
    NTSYNC_PROBE_SECONDS = 30  # how long into a game Goop checks whether it's in use

    @classmethod
    def _ntsync_in_use(cls):
        """True if any of this user's processes (i.e. the running game under Proton)
        has the NTSYNC device open. A direct check of the game, not a guess."""
        uid = os.getuid()
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                if os.stat(f"/proc/{pid}").st_uid != uid:
                    continue
                for fd in os.listdir(f"/proc/{pid}/fd"):
                    if os.readlink(f"/proc/{pid}/fd/{fd}") == cls.NTSYNC_DEVICE:
                        return True
            except OSError:
                continue  # the process ended or isn't readable
        return False

    def _ntsync_check(self, inputs):
        """(status, detail, fix) for the Troubleshoot list."""
        switched_off = re.search(r"^\s*PROTON_NO_NTSYNC\s*=\s*(?!0\s*$)\S", inputs.get("env_text", ""), re.M)
        if switched_off:
            return ("warn", "Switched off by PROTON_NO_NTSYNC in your environment variables",
                    "Remove the PROTON_NO_NTSYNC line in GTA VI settings → Advanced → Environment variables.")
        if not os.path.exists(self.NTSYNC_DEVICE):
            release = platform.release()
            numbers = [int(part) for part in re.findall(r"\d+", release)[:2]] + [0, 0]
            if tuple(numbers[:2]) < (6, 14):
                return ("info", f"Needs Linux 6.14 or newer (you have {release.split('-')[0]}). Games still run, just without it.",
                        "Update your system to a newer kernel to get it.")
            return ("warn", "Your kernel supports it, but the ntsync module isn't loaded",
                    "Run `sudo modprobe ntsync`. To load it on every boot: `echo ntsync | sudo tee /etc/modules-load.d/ntsync.conf`")
        if not os.access(self.NTSYNC_DEVICE, os.R_OK | os.W_OK):
            return ("warn", f"{self.NTSYNC_DEVICE} exists, but your user isn't allowed to use it",
                    "Update your system; current distros allow this by default. Otherwise add a udev rule giving your user access.")
        last = inputs.get("last_ntsync")
        if last is True:
            return ("ok", "Available, and the game used it last time you played", "")
        if last is False:
            return ("warn", "Available, but the game didn't use it last time you played",
                    "Use a newer Proton: GE-Proton 10 or newer turns it on by itself. LarpCity picks GE-Proton automatically on AMD when it's installed.")
        return ("ok", "Available. Goop confirms the game uses it the next time you play", "")

    def run_compatibility_check(self):
        """Run the checks in a thread: vulkaninfo can take seconds and froze the window."""
        if self._compat_running:
            return
        inputs = self._gather_compat_inputs()
        self._compat_running = True
        self._diag_has_run = True
        self.diag_run_btn.configure(state="disabled", text="Checking…")
        if self.diag_score_label.cget("text") == "Not checked yet":  # first run: say what's going on
            self.diag_score_label.configure(text="Checking…")
            self.diag_score_detail.configure(text="Looking at your system, this takes a few seconds.")

        def worker():
            try:
                items, report = self._compute_compatibility_checks(inputs)
            except Exception as exc:
                _note_error()
                items = [{"status": "fail", "title": "Checks could not run", "detail": str(exc), "fix": ""}]
                report = None

            def done():
                self._compat_running = False
                self.diag_run_btn.configure(state="normal", text="↻  Run checks")
                if report:
                    self.last_diagnostic_report = report
                self._apply_diag_results(items)
                self.log("🛠 Diagnostics completed.")
                if (inputs["library_game"] or {}).get("id", self.GTA_ID) != self.active_game_id:
                    self.run_compatibility_check()  # the game was switched while checking
            self._ui_call(done)
        threading.Thread(target=worker, daemon=True).start()

    def _library_game_checks(self, game, add):
        """
        Adds troubleshooting check rows for one game from the user's game library
        and returns the game's folder (str, "" if unknown).
        """
        # 1. Steam check
        if game.get("run_with") == "Steam":
            if IS_WINDOWS:
                steam = "Steam starts it"
                add("ok", "Steam", steam)
            else:
                steam = shutil.which("steam")
                if steam:
                    add("ok", "Steam", steam)
                else:
                    add(
                        "warn",
                        "Steam",
                        "steam is not on PATH",
                        "Install Steam, or start the game from Steam itself.",
                    )
            return ""

        if game.get("run_with") in ("Epic", "GOG"):
            store = "Epic Games" if game["run_with"] == "Epic" else "GOG"
            _, _, _, error = library.build_command(game)
            name = library.store_name(game)
            if error:
                add("warn", store, error)
            else:
                add("ok", store, f"{name} starts it")
            folder = game.get("install_dir") or ""
            if folder and not os.path.isdir(folder):
                add("warn", "Game folder", folder, "The game may have moved or been uninstalled. Goop syncs the Library by itself, so it should go grey soon.")
            return folder

        # 2. Game program
        exe = os.path.expanduser(game.get("exe") or "")
        if os.path.isfile(exe):
            add("ok", "Game program", os.path.basename(exe))
        else:
            detail = f"Not found: {exe}" if exe else "Not chosen"
            add(
                "fail",
                "Game program",
                detail,
                "Edit the game in the Library and choose its program with Browse.",
            )

        # 3. Run with
        run_with = game.get("run_with")
        if not IS_WINDOWS and run_with == "Native" and exe.lower().endswith(".exe"):
            add(
                "fail",
                "Run with",
                "Native, but this is a Windows program",
                "Edit the game in the Library and pick Proton or Wine.",
            )
        else:
            add("ok", "Run with", run_with)

        # 4. Proton specific checks
        if not IS_WINDOWS and run_with == "Proton":
            # UMU launcher
            umu = shutil.which("umu-run")
            if umu:
                add("ok", "UMU launcher", umu)
            else:
                add(
                    "fail",
                    "UMU launcher",
                    "umu-run is not on PATH",
                    "Install umu-launcher (sudo dnf install umu-launcher), then restart Goop.",
                )
            # Proton version
            proton = game.get("proton") or ""
            if not proton:
                add("ok", "Proton", "Newest (automatic)")
            elif os.path.isdir(proton):
                add("ok", "Proton", os.path.basename(proton.rstrip("/")))
            else:
                add(
                    "fail",
                    "Proton",
                    f"{os.path.basename(proton.rstrip('/'))} (folder missing)",
                    "Edit the game in the Library and pick another Proton version.",
                )

        # 5. Wine specific checks
        if not IS_WINDOWS and run_with == "Wine":
            wine = shutil.which("wine")
            if wine:
                add("ok", "Wine", wine)
            else:
                add(
                    "fail",
                    "Wine",
                    "Wine isn't installed",
                    "Install Wine (sudo dnf install wine) or pick Proton.",
                )

        # 6. Wine prefix
        if not IS_WINDOWS and run_with in ("Proton", "Wine"):
            prefix = library.prefix_for(game)
            detail = (
                f"{prefix} · created"
                if os.path.isdir(prefix)
                else f"{prefix} · will be created on first launch"
            )
            add("ok", "Wine prefix", detail)

        # 7. Launch command
        _, _, _, error = library.build_command(game)
        if error:
            add("fail", "Launch", error, "Edit the game in the Library to fix this.")
        else:
            add("ok", "Launch", "Ready to start")

        # Return folder
        return game.get("install_dir") or (
            os.path.dirname(exe) if os.path.isfile(exe) else ""
        )

    def _compute_compatibility_checks(self, inputs):
        """Return (items, report). Touches no widgets, so it is safe in a thread.

        Each item is {"status": ok|warn|fail|info, "title", "detail", "fix"}.
        """
        game_dir = inputs["game_dir"]
        game_exe = inputs["game_exe"]
        runner_file = inputs["runner_file"]
        prefix = inputs["prefix"]
        proton = inputs["proton"]
        items = []

        # Checks for Linux-only parts (Proton, Wine, GameMode...) don't apply on Windows.
        linux_only = {"UMU launcher", "Proton", "Wine prefix", "Audio", "GameMode", "MangoHud",
                      "Faster thread syncing (NTSYNC)", "Shader pre-compiler"}

        def add(status, title, detail, fix=""):
            if IS_WINDOWS and title in linux_only:
                return
            items.append({"status": status, "title": title, "detail": _scrub_home(str(detail)), "fix": fix if status != "ok" else ""})

        if inputs.get("library_game"):
            game_dir = self._library_game_checks(inputs["library_game"], add)
            game_ok = bool(game_dir and os.path.isdir(game_dir))
        else:
            game_ok = bool(game_dir and os.path.isdir(game_dir))
            add("ok" if game_ok else "fail", "Game folder", game_dir or "Not selected", "Open GTA VI settings → Game and click Find automatically, or Browse to your GTA VI folder.")
            exe_ok = bool(game_exe and os.path.isfile(game_exe) and os.path.basename(game_exe).lower() == "game_scarlett_master.exe")
            add("ok" if exe_ok else "fail", "Game executable",
                os.path.basename(game_exe) if exe_ok else (f"{os.path.basename(game_exe)} is not game_scarlett_master.exe" if game_exe else "Not selected"),
                "Open GTA VI settings → Game and click Find automatically, or browse to game_scarlett_master.exe (not a launcher EXE).")
            runner_ok = bool(runner_file and os.path.isfile(runner_file))
            add("ok" if runner_ok else "fail", "Port launch file",
                f"{inputs.get('port', 'Port')} · {os.path.basename(runner_file)}" if runner_ok else (runner_file and "File not found") or "Not set up",
                "Open GTA VI settings → Port and click the setup button.")
            umu = shutil.which("umu-run")
            add("ok" if umu else "warn", "UMU launcher", umu or "umu-run is not on PATH",
                "Install umu-launcher, then restart Goop. LarpCity's Linux script needs it.")
            proton_ok = proton == "UMU default" or (bool(proton) and (not os.path.isabs(proton) or os.path.isdir(proton)))
            add("ok" if proton_ok else "fail", "Proton",
                "UMU picks its own Proton" if proton == "UMU default" else os.path.basename(proton.rstrip("/")) + ("" if proton_ok else " (folder missing)"),
                "Pick another Proton version in GTA VI settings → Launch, or click Rescan.")
            prefix_ok = bool(prefix and os.path.abspath(prefix) not in {"/", os.path.abspath(os.path.expanduser("~"))})
            prefix_detail = (prefix + (" · created" if os.path.isdir(prefix) else " · will be created on first launch")) if prefix else "Not set"
            add("ok" if prefix_ok else "fail", "Wine prefix", prefix_detail, "Set a dedicated WINEPREFIX folder in GTA VI settings → Launch.")
        gpu = self._read_gpu_metrics(blocking=False)
        add("ok" if gpu else "warn", "Graphics card",
            f"{gpu.get('name', 'GPU')} · {gpu.get('driver') or gpu.get('vendor', '')}".strip(" ·") if gpu else "Not detected through the driver",
            "Install the latest driver from your graphics card maker's website." if IS_WINDOWS else
            "Make sure your GPU driver is installed and loaded (check `lspci -k`).")
        vulkan = None if IS_WINDOWS else shutil.which("vulkaninfo")
        if IS_WINDOWS:
            loader = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "vulkan-1.dll")
            add("ok" if os.path.isfile(loader) else "warn", "Vulkan",
                "Vulkan runtime installed" if os.path.isfile(loader) else "vulkan-1.dll is missing",
                "Install the latest driver from your graphics card maker's website; it includes Vulkan.")
        elif vulkan:
            try:
                result = subprocess.run([vulkan, "--summary"], capture_output=True, text=True, timeout=8)
                output = result.stdout or ""
                devices = list(dict.fromkeys(name.strip() for name in re.findall(r"deviceName\s*=\s*(.+)", output)))
                if result.returncode == 0 and devices:
                    add("ok", "Vulkan", "; ".join(devices)[:160])
                elif result.returncode == 0:
                    add("warn", "Vulkan", "vulkaninfo ran but listed no GPUs", "Install the Vulkan driver for your GPU (Mesa for AMD/Intel).")
                else:
                    first_error = next((line.strip() for line in (result.stderr or output).splitlines() if line.strip() and not set(line.strip()) <= {"="}), "")
                    add("fail", "Vulkan", first_error[:160] or f"vulkaninfo exit code {result.returncode}",
                        "Install or repair your GPU's Vulkan driver, then reboot.")
            except (OSError, subprocess.TimeoutExpired) as exc:
                add("fail", "Vulkan", str(exc), "Run `vulkaninfo --summary` in a terminal to see the error.")
        else:
            add("info", "Vulkan", "vulkaninfo isn't installed, so Goop can't confirm Vulkan works",
                "Install it to enable this check: sudo dnf install vulkan-tools")
        free_targets = [path for path in (game_dir if game_ok else "", os.path.expanduser("~")) if path]
        lowest = None
        for path in dict.fromkeys(free_targets):
            try:
                free = shutil.disk_usage(path).free
            except OSError:
                continue
            if lowest is None or free < lowest[0]:
                lowest = (free, path)
        if lowest:
            free_gb = lowest[0] / (1024 ** 3)
            add("ok" if free_gb >= 10 else "warn", "Free disk space", f"{free_gb:.0f} GB free on the drive with {('the game' if game_ok and lowest[1] == game_dir else 'your home folder')}",
                "Free up space: shader caches and saves need room, and a full disk crashes games.")
        audio = shutil.which("wpctl") or shutil.which("pactl")
        add("ok" if audio else "info", "Audio", "PipeWire / PulseAudio tools found" if audio else "wpctl and pactl not found",
            "Install wireplumber so Goop can help diagnose sound problems.")
        if inputs.get("gamemode"):
            add("ok" if shutil.which("gamemoderun") else "fail", "GameMode", "gamemoderun found" if shutil.which("gamemoderun") else "Turned on, but gamemoderun is missing",
                "Install it (sudo dnf install gamemode) or turn it off in Settings → Playing.")
        if inputs.get("mangohud") and IS_WINDOWS:
            allowed = self._presentmon_allowed()
            add("ok" if allowed else "warn", "Frame recording (PresentMon)",
                "Windows allows frame recording" if allowed else "Turned on, but Windows doesn't allow frame recording yet",
                "Turn Measure every frame off and on in Settings → Playing, say yes to Windows' prompt, then sign out and back in.")
        if inputs.get("mangohud"):
            add("ok" if shutil.which("mangohud") else "fail", "MangoHud", "mangohud found" if shutil.which("mangohud") else "Turned on, but mangohud is missing",
                "Install it (sudo dnf install mangohud) or turn it off in Settings → Playing.")
        lib_game = inputs.get("library_game")
        if IS_LINUX and (not lib_game or lib_game.get("run_with") in ("Proton", "Wine")):
            ntsync_status, ntsync_detail, ntsync_fix = self._ntsync_check(inputs)
            add(ntsync_status, "Faster thread syncing (NTSYNC)", ntsync_detail, ntsync_fix)
        identity = self._collect_system_identity()
        replay, layer = self._find_fossilize_replay(), self._find_fossilize_layer()
        if not lib_game:  # Goop's shader tools are for GTA VI only
            add("ok" if replay and layer else "info", "Shader pre-compiler",
                "Fossilize layer and fossilize-replay found" if replay and layer else
                "Fossilize isn't installed, so shaders can't be precompiled yet (the dedicated cache still works)",
                "Install Valve's Fossilize (layer + fossilize-replay) to enable precompiling.")
        if IS_WINDOWS:
            add("info", "System", f"Windows {platform.release()} · {platform.version()}")
        else:
            add("info", "System", f"{identity.get('os_name', 'Linux')} · kernel {identity.get('kernel', 'unknown')}")
        marker = {"ok": "OK", "warn": "CHECK", "fail": "CHECK", "info": "INFO"}
        report = {
            "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "goop_version": GOOP_VERSION,
            "hardware": identity,
            "checks": [f"[{marker[item['status']]}] {item['title']}: {item['detail']}" for item in items],
            "items": items,
        }
        return items, report

    def diagnose_log_excerpt(self):
        text = self.compatibility_log_input.get("1.0", "end").strip()
        for widget in self.diag_explain_frame.winfo_children():
            widget.destroy()
        if not text:
            results = [("info", "Nothing to explain yet", "Paste part of a log above, or click Use activity log.", [])]
        else:
            found = _match_known_messages(text)
            if found:
                results = [
                    ("fail" if item["severity"] == "Error" else "warn" if item["severity"] == "Warning" else "info",
                     item["title"], item["details"], item["actions"]) for item in found
                ]
                order = {"fail": 0, "warn": 1, "info": 2}
                results.sort(key=lambda result: order[result[0]])
            else:
                results = [("info", "No known problem found",
                            "Goop doesn't guess. Look for the first error before the failure, and include the last 30-50 log lines and whether the game window appeared when asking for help.", [])]
        labels = {"fail": ("Error", DANGER), "warn": ("Warning", WARNING), "info": ("Info", ACCENT)}
        for index, (tone, title, detail, actions) in enumerate(results):
            label, color = labels[tone]
            card = ctk.CTkFrame(self.diag_explain_frame, fg_color=INPUT_BG, corner_radius=12)
            card.grid(row=index, column=0, sticky="ew", pady=(0, 8))
            card.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(card, text=label, height=24, width=74, corner_radius=12, fg_color=_blend(INPUT_BG, color, 0.18), text_color=color,
                         font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold")).grid(row=0, column=0, sticky="nw", padx=(14, 10), pady=12)
            ctk.CTkLabel(card, text=title, text_color=TEXT, anchor="w", font=ctk.CTkFont(family=UI_FONT, size=14, weight="bold")).grid(row=0, column=1, sticky="w", pady=(12, 0), padx=(0, 14))
            ctk.CTkLabel(card, text=detail, text_color=TEXT_MUTED, anchor="w", justify="left", wraplength=580,
                         font=(UI_FONT, 12)).grid(row=1, column=1, sticky="w", padx=(0, 14), pady=(2, 4 if actions else 12))
            for action_index, action in enumerate(actions):
                ctk.CTkLabel(card, text="→ " + action.replace("`", ""), text_color=TEXT, anchor="w", justify="left", wraplength=580,
                             font=(UI_FONT, 12)).grid(row=2 + action_index, column=1, sticky="w", padx=(0, 14),
                                                      pady=(2, 12 if action_index == len(actions) - 1 else 0))

    def diagnose_console_log(self):
        """Send the end of the activity log to Setup > Troubleshoot and explain it."""
        lines = self.log_box.get("1.0", "end").strip().splitlines()[-400:]
        if not lines:
            self.log("ℹ️ The activity log is empty; there is nothing to diagnose yet.")
            return
        self.compatibility_log_input.delete("1.0", "end")
        self.compatibility_log_input.insert("1.0", "\n".join(lines))
        self.switch_view("🛠 Compatibility")
        self._toggle_explainer(True)
        self.diagnose_log_excerpt()

    def _log_auto_diagnosis(self, lines, game_name="GTA VI"):
        """After a failed run, point out known error signatures found in its output."""
        findings = [
            item for item in _match_known_messages("\n".join(lines or []))
            if not item["severity"].startswith("Informational")
        ]
        if findings:
            self.log("🔎 Goop recognized known problems in that run's output:")
            for item in findings:
                self.log(f"   • {item['title']} — {item['actions'][0]}")
            self.log("   Click Diagnose in the activity log, or open Settings → Troubleshoot, for details.")
        else:
            self.log("🔎 No known error signature matched that run. Click Diagnose to review the output, and look for the first error before the failure.")
        if not (getattr(self, "_cli_launch", False) and LAUNCH_OPTIONS["exit_on_close"]):  # Goop is about to close then
            tail = _last_output_lines(lines)
            self._ui_call(lambda: self._show_crash_help(findings, tail=tail, game_name=game_name))

    def _show_crash_help(self, findings, waited=0, tail=None, game_name="GTA VI"):
        """Right after a crash: what went wrong and what to try, in plain words."""
        if waited == 0:  # Goop may be hidden or behind the game's window: say so outside Goop too
            self._notify_if_away(f"{game_name} closed unexpectedly",
                                 (f"Probably: {findings[0]['title']}. " if findings else "") + "Open Goop for crash help.")
        try:
            hidden = self.state() == "iconic" or not self.winfo_viewable()
        except tkinter.TclError:
            return
        if hidden or self._pad_overlay_open():
            if waited < 600 and not self.closing:  # wait until Goop is back on screen
                self.after(1000, lambda: self._show_crash_help(findings, waited + 1, tail, game_name))
            return
        if findings:
            tips = "\n\n".join(f"• {item['title']}\n   {item['actions'][0]}" for item in findings[:2])
            message = f"Goop found what probably went wrong:\n\n{tips}"
        else:
            message = ("Goop didn't recognize the error. Run checks looks for missing or broken parts, "
                       "and the activity log has the game's last messages.")
            if tail:
                message += "\n\nThe last thing the game said:\n\n" + "\n".join(tail)
        choice = self._goop_dialog(f"{game_name} crashed", message, ("See details", "Run checks", "Close"), default=0, cancel=2)
        if choice == 0:
            self.diagnose_console_log()
        elif choice == 1:
            self.switch_view("🧰 Setup", section="troubleshoot")

    def _pad_overlay_open(self):
        return bool(getattr(self, "_pad_overlays", None)) and self._pad_overlay() is not None

    def export_diagnostic_report(self):
        report = getattr(self, "last_diagnostic_report", None)
        if not report:
            try:
                _checks, report = self._compute_compatibility_checks(self._gather_compat_inputs())
            except Exception as exc:
                self.log(f"❌ Could not build the diagnostic report: {exc}")
                return
            self.last_diagnostic_report = report
        path = filedialog.asksaveasfilename(
            title="Export Goop diagnostic report", defaultextension=".json",
            initialfile="goop_gta_vi_diagnostics.json", filetypes=[("JSON files", "*.json")]
        )
        if not path:
            return
        report = dict(report)
        try:
            with open(HIDDEN_ERRORS_FILE, encoding="utf-8") as handle:
                report["hidden_errors"] = handle.read().splitlines()[-50:]
        except OSError:
            report["hidden_errors"] = []
        try:
            # Home-folder paths are written as ~ so the file is safer to share.
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(_scrub_home(report), handle, indent=2)
            try:
                os.chmod(path, 0o600)
            except OSError:
                pass
            self.log(f"✅ Diagnostic report exported to {path}")
        except OSError as exc:
            self.log(f"❌ Could not export diagnostic report: {exc}")
