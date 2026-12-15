"""Live hardware readings and recording play sessions. Part of the GoopLauncher window class."""
import csv
import glob
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import threading
import time
from datetime import datetime, timezone
from goop_app.common import (
    FRAME_RECORDER,
    _note_error,
    MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS,
    SESSIONS_DIR,
)
from goop_app.wingpu import WindowsGpuCounters
from goop_app.system import IS_WINDOWS, open_path, windows_cpu_counters, windows_memory, windows_process_tree_metrics


class Metrics:
    @staticmethod
    def _read_text_file(path):
        try:
            with open(path, "r", encoding="utf-8", errors="replace") as handle:
                return handle.read().strip()
        except (OSError, UnicodeError):
            return ""

    @classmethod
    def _read_int_file(cls, path):
        raw = cls._read_text_file(path)
        try:
            return int(raw, 0) if raw.lower().startswith("0x") else int(raw)
        except (TypeError, ValueError):
            return None

    @staticmethod
    def _read_cpu_counters():
        if IS_WINDOWS:
            return windows_cpu_counters()
        try:
            with open("/proc/stat", "r", encoding="ascii") as handle:
                fields = handle.readline().split()
            if not fields or fields[0] != "cpu":
                return None
            values = [int(value) for value in fields[1:]]
            total = sum(values)
            idle = (values[3] if len(values) > 3 else 0) + (values[4] if len(values) > 4 else 0)
            return total, idle
        except (OSError, ValueError, IndexError):
            return None

    def _read_memory_metrics(self):
        if IS_WINDOWS:
            return windows_memory()
        values = {}
        try:
            with open("/proc/meminfo", "r", encoding="ascii") as handle:
                for line in handle:
                    if ":" not in line:
                        continue
                    key, rest = line.split(":", 1)
                    parts = rest.split()
                    if parts and key in {"MemTotal", "MemAvailable"}:
                        values[key] = int(parts[0]) * 1024
        except (OSError, ValueError):
            return None, None, None
        total = values.get("MemTotal")
        available = values.get("MemAvailable")
        if not total or available is None:
            return None, None, None
        used = max(0, total - available)
        return used, total, (used / total * 100.0 if total else None)

    def _read_process_group_metrics(self, pgid):
        if not pgid:
            return None, None
        if IS_WINDOWS:
            return windows_process_tree_metrics(pgid)  # pgid is the started program's PID there
        ticks = 0
        rss_pages = 0
        found = False
        page_size = os.sysconf("SC_PAGE_SIZE")
        try:
            entries = os.listdir("/proc")
        except OSError:
            return None, None
        for entry in entries:
            if not entry.isdigit():
                continue
            stat_text = self._read_text_file(f"/proc/{entry}/stat")
            if not stat_text:
                continue
            # The comm field is parenthesized and may itself contain spaces or ')'.
            close_paren = stat_text.rfind(")")
            if close_paren < 0:
                continue
            fields = stat_text[close_paren + 1:].split()  # starts with field 3 (state)
            if len(fields) < 22:
                continue
            try:
                process_group = int(fields[2])  # stat field 5: pgrp
                if process_group != int(pgid):
                    continue
                ticks += int(fields[11]) + int(fields[12])  # utime + stime
                rss_pages += max(0, int(fields[21]))  # resident pages
                found = True
            except (ValueError, IndexError):
                continue
        if not found:
            return None, None
        return ticks, rss_pages * page_size

    def _amd_card_paths(self):
        """AMD cards in /sys/class/drm (cached for a minute; they don't change while running)."""
        cache = getattr(self, "_amd_cards_cache", None)
        if cache and time.monotonic() - cache[0] < 60:
            return cache[1]
        cards = [card for card in glob.glob("/sys/class/drm/card[0-9]*")
                 if "-" not in os.path.basename(card)  # skip connectors such as card1-DP-1
                 and self._read_text_file(os.path.join(card, "device", "vendor")).lower() == "0x1002"]
        self._amd_cards_cache = (time.monotonic(), cards)
        return cards

    def _amd_temp_sensor(self, device_path):
        """(sensor file, label) for the GPU temperature, found once per device."""
        cache = self.__dict__.setdefault("_amd_sensor_cache", {})
        if device_path in cache:
            return cache[device_path]
        found = (None, None)
        for hwmon in glob.glob(os.path.join(device_path, "hwmon", "hwmon*")):
            selected, selected_label = None, None
            for sensor_file in sorted(glob.glob(os.path.join(hwmon, "temp*_input"))):
                label = self._read_text_file(sensor_file[:-6] + "_label")
                if selected is None:
                    selected, selected_label = sensor_file, label or "AMD hwmon sensor"
                if label and any(term in label.lower() for term in ("edge", "gpu", "junction")):
                    selected, selected_label = sensor_file, label
                    break
            if selected:
                found = (selected, selected_label)
                break
        cache[device_path] = found
        return found

    def _read_amd_gpu_metrics(self):
        candidates = []
        for card_path in self._amd_card_paths():
            device_path = os.path.join(card_path, "device")
            total = self._read_int_file(os.path.join(device_path, "mem_info_vram_total"))
            used = self._read_int_file(os.path.join(device_path, "mem_info_vram_used"))
            busy = self._read_int_file(os.path.join(device_path, "gpu_busy_percent"))
            product = self._read_text_file(os.path.join(device_path, "product_name"))
            if not product:
                device_id = self._read_text_file(os.path.join(device_path, "device"))
                product = f"AMD GPU {device_id}" if device_id else os.path.basename(card_path)
            temperature = None
            temperature_label = "AMD hwmon sensor"
            sensor, sensor_label = self._amd_temp_sensor(device_path)
            if sensor:
                raw_temp = self._read_int_file(sensor)
                if raw_temp is not None:
                    temperature = raw_temp / 1000.0
                    temperature_label = sensor_label or temperature_label
            candidates.append({
                "name": product,
                "vendor": "AMD",
                "driver": "amdgpu",
                "vram_total": total,
                "vram_used": used,
                "busy": max(0, min(100, busy)) if busy is not None else None,
                "temperature": temperature,
                "temperature_label": temperature_label,
                "card": os.path.basename(card_path),
            })
        if not candidates:
            return None
        # Prefer the discrete AMD adapter with the largest exposed VRAM pool.
        return max(candidates, key=lambda item: item.get("vram_total") or 0)

    def _query_nvidia_gpu_metrics(self, timeout=1.5):
        executable = shutil.which("nvidia-smi")
        if not executable:
            return None
        query = [
            executable,
            "--query-gpu=name,utilization.gpu,temperature.gpu,memory.used,memory.total,driver_version",
            "--format=csv,noheader,nounits",
        ]
        result = subprocess.run(query, capture_output=True, text=True, timeout=timeout, check=False)
        if result.returncode != 0:
            raise RuntimeError((result.stderr or "nvidia-smi returned an error").strip())
        rows = []
        for line in result.stdout.splitlines():
            fields = [part.strip() for part in line.split(",")]
            if len(fields) < 6:
                continue

            def number(value):
                value = value.strip()
                if value.lower() in {"n/a", "[n/a]", "not supported", "[not supported]", ""}:
                    return None
                try:
                    parsed = float(value)
                    return parsed if math.isfinite(parsed) else None
                except ValueError:
                    return None

            used_mb, total_mb = number(fields[3]), number(fields[4])
            rows.append({
                "name": fields[0] or "NVIDIA GPU",
                "vendor": "NVIDIA",
                "driver": fields[5] or "Unknown",
                "busy": number(fields[1]),
                "temperature": number(fields[2]),
                "temperature_label": "NVIDIA GPU temperature",
                "vram_used": int(used_mb * 1024 * 1024) if used_mb is not None else None,
                "vram_total": int(total_mb * 1024 * 1024) if total_mb is not None else None,
            })
        return max(rows, key=lambda item: item.get("vram_total") or 0) if rows else None

    def _refresh_nvidia_gpu_cache(self):
        try:
            metrics = self._query_nvidia_gpu_metrics()
        except (OSError, subprocess.TimeoutExpired, RuntimeError):
            metrics = None
        with self._nvidia_gpu_lock:
            if metrics is not None:
                self._nvidia_gpu_cache = metrics
            self._nvidia_gpu_cache_time = time.monotonic()
            self._nvidia_gpu_refreshing = False

    def _read_nvidia_gpu_metrics(self, blocking=False):
        """Use nvidia-smi without blocking the one-second GUI refresh loop."""
        if not shutil.which("nvidia-smi"):
            return None
        if not hasattr(self, "_nvidia_gpu_lock"):
            self._nvidia_gpu_lock = threading.Lock()
            self._nvidia_gpu_cache = None
            self._nvidia_gpu_cache_time = 0.0
            self._nvidia_gpu_refreshing = False

        now = time.monotonic()
        with self._nvidia_gpu_lock:
            cache = dict(self._nvidia_gpu_cache) if self._nvidia_gpu_cache else None
            fresh = cache is not None and now - self._nvidia_gpu_cache_time < 2.0
            if not blocking and fresh:
                return cache
            if not blocking and not self._nvidia_gpu_refreshing and now - self._nvidia_gpu_cache_time >= 2.0:
                self._nvidia_gpu_refreshing = True
                threading.Thread(target=self._refresh_nvidia_gpu_cache, daemon=True).start()
                return cache

        if blocking:
            try:
                metrics = self._query_nvidia_gpu_metrics(timeout=2.5)
            except (OSError, subprocess.TimeoutExpired, RuntimeError):
                return cache
            if metrics is not None:
                with self._nvidia_gpu_lock:
                    self._nvidia_gpu_cache = metrics
                    self._nvidia_gpu_cache_time = time.monotonic()
                return dict(metrics)
        return cache

    def _read_sysfs_gpu_identity(self):
        """Fallback identity for Intel/NVIDIA/AMD adapters even without vendor tools."""
        vendor_names = {"0x1002": "AMD", "0x10de": "NVIDIA", "0x8086": "Intel"}
        candidates = []
        for card_path in glob.glob("/sys/class/drm/card[0-9]*"):
            device_path = os.path.join(card_path, "device")
            vendor_id = self._read_text_file(os.path.join(device_path, "vendor")).lower()
            vendor_name = vendor_names.get(vendor_id)
            if not vendor_name:
                continue
            product = self._read_text_file(os.path.join(device_path, "product_name"))
            device_id = self._read_text_file(os.path.join(device_path, "device"))
            if not product:
                product = f"{vendor_name} GPU {device_id}" if device_id else f"{vendor_name} GPU"
            try:
                driver = os.path.basename(os.path.realpath(os.path.join(device_path, "driver"))) or "Unknown"
            except OSError:
                driver = "Unknown"
            candidates.append({
                "name": product,
                "vendor": vendor_name,
                "driver": driver,
                "vram_total": self._read_int_file(os.path.join(device_path, "mem_info_vram_total")),
                "vram_used": self._read_int_file(os.path.join(device_path, "mem_info_vram_used")),
                "busy": self._read_int_file(os.path.join(device_path, "gpu_busy_percent")),
                "temperature": None,
                "temperature_label": "Driver temperature telemetry unavailable",
            })
        return max(candidates, key=lambda item: item.get("vram_total") or 0) if candidates else None

    def _read_gpu_metrics(self, blocking=False):
        """Choose the highest-memory visible adapter, with AMD, NVIDIA and sysfs support."""
        if IS_WINDOWS:
            # nvidia-smi also gives the temperature; for any other card, Windows' own counters.
            nvidia = self._read_nvidia_gpu_metrics(blocking=blocking)
            if nvidia:
                return nvidia
            if getattr(self, "_windows_gpu", None) is None:
                self._windows_gpu = WindowsGpuCounters()
            return self._windows_gpu.read()
        candidates = []
        amd = self._read_amd_gpu_metrics()
        if amd:
            candidates.append(amd)
        nvidia = self._read_nvidia_gpu_metrics(blocking=blocking)
        if nvidia:
            candidates.append(nvidia)
        if candidates:
            return max(candidates, key=lambda item: item.get("vram_total") or 0)
        return self._read_sysfs_gpu_identity()

    @staticmethod
    def _is_generic_gpu_name(value):
        name = str(value or "").strip().casefold()
        return not name or name in {"unknown gpu", "amd gpu", "nvidia gpu", "intel gpu"} or bool(
            re.fullmatch(r"(?:amd|nvidia|intel) gpu (?:0x)?[0-9a-f]+", name)
        )

    @staticmethod
    def _format_duration(seconds):
        seconds = max(0, int(seconds or 0))
        hours, remainder = divmod(seconds, 3600)
        minutes, secs = divmod(remainder, 60)
        return f"{hours:02d}:{minutes:02d}:{secs:02d}"

    def _start_performance_session(self, runner_file, game_exe, benchmark_profile="", benchmark_scenario="", benchmark_warmup_seconds=60, launch_configuration=None):
        with self.perf_lock:
            self.perf_fps_samples.clear()
            self.perf_frame_samples.clear()
            self.perf_frame_stats = {}
            self.perf_history.clear()
            self.perf_runner_gpu_pct = None
            self.perf_runner_vram_used_mb = None
            self._group_cpu_previous = None
            self.perf_session = {
                "active": True,
                "started_at": datetime.now().astimezone().isoformat(timespec="seconds"),
                "started_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                "started_monotonic": time.monotonic(),
                "port": self.preset_var.get(),
                "runner_file": runner_file,
                "game_exe": game_exe,
                "benchmark_profile": benchmark_profile.strip(),
                "benchmark_scenario": benchmark_scenario.strip(),
                "benchmark_warmup_seconds": benchmark_warmup_seconds,
                "launch_configuration": launch_configuration or {},
                "hardware_identity": self._collect_system_identity(),
                "observed_game_settings": {},
                "port_version": None,
                "pgid": None,
                "fps_samples": [],
                "frame_stats_samples": [],
                "mangohud_requested": bool(launch_configuration.get("mangohud_requested", False)) if isinstance(launch_configuration, dict) else False,
                "gamemode_requested": bool(launch_configuration.get("gamemode_requested", False)) if isinstance(launch_configuration, dict) else False,
                "mangohud_csv_dir": launch_configuration.get("mangohud_csv_dir") if isinstance(launch_configuration, dict) else None,
                "mangohud_summary": None,
            }
        self._ui_call(self._render_performance_metrics)

    # About two hours of once-per-second runner telemetry per session.
    SESSION_FPS_SAMPLE_CAP = 7200
    SESSION_FRAME_SAMPLE_CAP = 7200

    def _capture_runner_telemetry(self, message):
        clean = re.sub(r"\x1b\[[0-?]*[ -/]*[@-~]", "", str(message))
        fps_match = re.search(r"(?P<fps>\d+(?:\.\d+)?)\s+fps,\s*(?P<ms>\d+(?:\.\d+)?)\s*ms/frame", clean, re.I)
        frame_match = re.search(
            r"median\s+(\d+(?:\.\d+)?).*?95th percentile\s+(\d+(?:\.\d+)?).*?99th\s+(\d+(?:\.\d+)?)",
            clean, re.I
        )
        gpu_match = re.search(r"card about\s+(\d+(?:\.\d+)?)%\s+busy", clean, re.I)
        vram_match = re.search(r"card's own in use\s+(\d+(?:\.\d+)?)\s+MB", clean, re.I)
        version_match = re.search(r"\blarp\s+build\s+(v?\d+(?:\.\d+){1,3}(?:[-+][A-Za-z0-9._-]+)?)", clean, re.I)
        adapter_match = re.search(
            r"selected high-performance adapter\s+adapter=(?P<name>.+?)\s+vendor=(?P<vendor>0x[0-9a-f]+).*?vram_mb=(?P<vram>\d+)",
            clean, re.I,
        )
        options_match = re.search(r"options set:\s*(?:\d+\s+of\s+\d+\s+options set:\s*)?([^;]+)", clean, re.I)
        fixed_match = re.search(r"fixed by the environment:\s*([^;]+)", clean, re.I)
        observed_settings = {}
        for captured in (options_match.group(1) if options_match else "", fixed_match.group(1) if fixed_match else ""):
            for fragment in captured.split(","):
                if "=" in fragment:
                    key, value = fragment.split("=", 1)
                    key = key.strip().lower()
                    value = value.strip()
                    if re.fullmatch(r"[a-z][a-z0-9_]*", key) and value:
                        observed_settings[key] = value
        with self.perf_lock:
            if fps_match:
                sample = {
                    "time": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "elapsed_seconds": max(0.0, time.monotonic() - self.perf_session.get("started_monotonic", time.monotonic())) if self.perf_session else 0.0,
                    "fps": float(fps_match.group("fps")),
                    "frame_ms": float(fps_match.group("ms")),
                }
                self.perf_fps_samples.append(sample)
                if self.perf_session and self.perf_session.get("active"):
                    self.perf_session["fps_samples"].append(sample)
                    # The old 600-sample cap silently dropped the start of any run
                    # longer than ~10 minutes, so long benchmarks only averaged their end.
                    if len(self.perf_session["fps_samples"]) > self.SESSION_FPS_SAMPLE_CAP:
                        del self.perf_session["fps_samples"][:-self.SESSION_FPS_SAMPLE_CAP]
            if frame_match:
                frame_sample = {
                    "time": datetime.now().astimezone().isoformat(timespec="seconds"),
                    "elapsed_seconds": max(0.0, time.monotonic() - self.perf_session.get("started_monotonic", time.monotonic())) if self.perf_session else 0.0,
                    "median_ms": float(frame_match.group(1)),
                    "p95_ms": float(frame_match.group(2)),
                    "p99_ms": float(frame_match.group(3)),
                }
                self.perf_frame_stats = {key: value for key, value in frame_sample.items() if key != "time"}
                self.perf_frame_samples.append(frame_sample)
                if self.perf_session and self.perf_session.get("active"):
                    self.perf_session["frame_stats_samples"].append(frame_sample)
                    if len(self.perf_session["frame_stats_samples"]) > self.SESSION_FRAME_SAMPLE_CAP:
                        del self.perf_session["frame_stats_samples"][:-self.SESSION_FRAME_SAMPLE_CAP]
            if version_match and self.perf_session and self.perf_session.get("active"):
                self.perf_session["port_version"] = version_match.group(1)
            if adapter_match and self.perf_session and self.perf_session.get("active"):
                vendor_names = {"0x1002": "AMD", "0x10de": "NVIDIA", "0x8086": "Intel"}
                self.perf_session["observed_gpu_adapter"] = {
                    "name": adapter_match.group("name").strip(),
                    "vendor": vendor_names.get(adapter_match.group("vendor").lower(), "Unknown"),
                    "vendor_id": adapter_match.group("vendor").lower(),
                    "vram_bytes": int(adapter_match.group("vram")) * 1024 * 1024,
                }
            if observed_settings and self.perf_session and self.perf_session.get("active"):
                self.perf_session.setdefault("observed_game_settings", {}).update(observed_settings)
            if gpu_match:
                self.perf_runner_gpu_pct = float(gpu_match.group(1))
            if vram_match:
                self.perf_runner_vram_used_mb = float(vram_match.group(1))

    def _collect_performance_metrics(self):
        cpu_usage = None
        current_cpu = self._read_cpu_counters()
        if current_cpu and self._cpu_previous:
            total_delta = current_cpu[0] - self._cpu_previous[0]
            idle_delta = current_cpu[1] - self._cpu_previous[1]
            if total_delta > 0:
                cpu_usage = max(0.0, min(100.0, (total_delta - idle_delta) / total_delta * 100.0))
        if current_cpu:
            self._cpu_previous = current_cpu

        ram_used, ram_total, ram_percent = self._read_memory_metrics()
        gpu = self._read_gpu_metrics()
        with self.perf_lock:
            if self.perf_session and self.perf_session.get("active"):
                identity = self.perf_session.setdefault("hardware_identity", {})
                observed_adapter = self.perf_session.get("observed_gpu_adapter")
                if isinstance(observed_adapter, dict):
                    identity["gpu_model"] = observed_adapter.get("name") or identity.get("gpu_model")
                    identity["gpu_vendor"] = observed_adapter.get("vendor") or identity.get("gpu_vendor")
                    identity["gpu_vram_bytes"] = observed_adapter.get("vram_bytes") or identity.get("gpu_vram_bytes")
                elif gpu and self._is_generic_gpu_name(identity.get("gpu_model")) and not self._is_generic_gpu_name(gpu.get("name")):
                    # NVIDIA's nvidia-smi probe is asynchronous. Upgrade the early
                    # sysfs fallback once its exact adapter name becomes available.
                    identity["gpu_model"] = gpu.get("name")
                    identity["gpu_vendor"] = gpu.get("vendor") or identity.get("gpu_vendor")
                    identity["gpu_driver"] = gpu.get("driver") or identity.get("gpu_driver")
                    identity["gpu_vram_bytes"] = gpu.get("vram_total") or identity.get("gpu_vram_bytes")
            session = dict(self.perf_session) if self.perf_session else None
            fps_samples = list(self.perf_fps_samples)
            frame_stats = dict(self.perf_frame_stats)
            fallback_gpu_pct = self.perf_runner_gpu_pct
            fallback_vram = self.perf_runner_vram_used_mb
        process_cpu = None
        process_memory = None
        pgid = session.get("pgid") if session and session.get("active") else None
        if pgid:
            group_ticks, group_memory = self._read_process_group_metrics(pgid)
            process_memory = group_memory
            if group_ticks is not None and current_cpu and self._group_cpu_previous:
                group_delta = group_ticks - self._group_cpu_previous[0]
                total_delta = current_cpu[0] - self._group_cpu_previous[1]
                if total_delta > 0:
                    process_cpu = max(0.0, group_delta / total_delta * (os.cpu_count() or 1) * 100.0)
            if group_ticks is not None and current_cpu:
                self._group_cpu_previous = (group_ticks, current_cpu[0])
        else:
            self._group_cpu_previous = None

        fps_values = [sample["fps"] for sample in fps_samples if isinstance(sample, dict) and "fps" in sample]
        latest_fps = fps_values[-1] if fps_values else None
        average_fps = sum(fps_values) / len(fps_values) if fps_values else None
        active = bool(session and session.get("active"))
        elapsed = (time.monotonic() - session.get("started_monotonic", time.monotonic())) if active else (session.get("duration_seconds") if session else None)

        gpu_name = gpu.get("name") if gpu else "No supported GPU telemetry source found"
        gpu_busy = gpu.get("busy") if gpu else None
        gpu_temperature = gpu.get("temperature") if gpu else None
        gpu_temperature_label = gpu.get("temperature_label") if gpu else ""
        vram_used = gpu.get("vram_used") if gpu else None
        vram_total = gpu.get("vram_total") if gpu else None
        observed_adapter = (session or {}).get("observed_gpu_adapter") if isinstance(session, dict) else None
        if isinstance(observed_adapter, dict):
            # Prefer the adapter the game layer says it actually selected. The
            # host's largest-visible-GPU heuristic can be wrong on multi-GPU PCs.
            gpu_name = observed_adapter.get("name") or gpu_name
            if fallback_gpu_pct is not None:
                gpu_busy = fallback_gpu_pct
            if fallback_vram is not None:
                vram_used = int(fallback_vram * 1024 * 1024)
            vram_total = observed_adapter.get("vram_bytes") or vram_total
            detected_name = str((gpu or {}).get("name") or "").casefold()
            selected_name = str(observed_adapter.get("name") or "").casefold()
            if gpu_temperature is not None and detected_name and selected_name and detected_name != selected_name:
                gpu_temperature = None
                gpu_temperature_label = "Temperature telemetry belongs to a different detected adapter; game-selected adapter temperature is unavailable"
        else:
            if gpu_busy is None:
                gpu_busy = fallback_gpu_pct
            if vram_used is None and fallback_vram is not None:
                vram_used = int(fallback_vram * 1024 * 1024)
        if not vram_total and vram_used is not None:
            vram_total = None

        metrics = {
            "active": active,
            "session": session,
            "elapsed": elapsed,
            "fps": latest_fps,
            "fps_average": average_fps,
            "fps_count": len(fps_values),
            "frame_stats": frame_stats,
            "mangohud_summary": (session or {}).get("mangohud_summary") if isinstance(session, dict) else None,
            "cpu": cpu_usage,
            "process_cpu": process_cpu,
            "ram_used": ram_used,
            "ram_total": ram_total,
            "ram_percent": ram_percent,
            "process_memory": process_memory,
            "gpu_name": gpu_name,
            "gpu_busy": gpu_busy,
            "gpu_temperature": gpu_temperature,
            "gpu_temperature_label": gpu_temperature_label,
            "vram_used": vram_used,
            "vram_total": vram_total,
        }
        if active:
            with self.perf_lock:
                self.perf_history.append({
                    "time": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                    "elapsed_seconds": max(0.0, time.monotonic() - session.get("started_monotonic", time.monotonic())),
                    "cpu_percent": cpu_usage,
                    "game_cpu_percent": process_cpu,
                    "ram_used_bytes": ram_used,
                    "game_memory_bytes": process_memory,
                    "gpu_percent": gpu_busy,
                    "gpu_temp_c": metrics["gpu_temperature"],
                    "vram_used_bytes": vram_used,
                    "fps": latest_fps,
                })
        return metrics

    def _render_performance_metrics(self, metrics=None):
        """Once a second while the Performance page shows: keep the live session's card and view fresh."""
        if not hasattr(self, "perf_list"):
            return
        self._perf_live_tick = (self._perf_live_tick + 1) % 5
        if self._perf_live_tick == 0 or metrics is None:
            self._render_history_list()
            if getattr(self, "_perf_selected_live", False):
                self._perf_show_selected()
        if self.perf_pal is not None and self._in_view("📊 Performance"):
            self._perf_pal_tick()

    @staticmethod
    def _mangohud_number(value):
        if value is None:
            return None
        text_value = str(value).strip()
        if not text_value or text_value.casefold() in {"n/a", "na", "none", "-", "nan", "inf", "infinity"}:
            return None
        try:
            number = float(text_value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None

    @staticmethod
    def _percentile_nearest_rank(values, percentile):
        if not values:
            return None
        ordered = sorted(float(value) for value in values)
        index = max(0, min(len(ordered) - 1, math.ceil(percentile * len(ordered)) - 1))
        return ordered[index]

    @staticmethod
    def _build_mangohud_config(csv_dir):
        """Build a private MangoHud config with a standard, parseable CSV header."""
        return "\n".join([
            "autostart_log=1",
            "log_duration=0",
            "log_interval=0",
            f"output_folder={csv_dir}",
            # Keep the standard CSV format: log_versioning adds metadata rows
            # ahead of the column header and has varied across MangoHud versions.
            "benchmark_percentiles=99,AVG,1,0.1",
            "fps",
            "frametime",
            "gpu_stats",
            "gpu_temp",
            "cpu_stats",
            "cpu_temp",
            "vram",
            "ram",
            "",
        ])

    def _import_mangohud_csv(self, session):
        """Import one best-matching MangoHud CSV; never merge multiple process logs.

        Some MangoHud builds prepend version/system metadata before the CSV column
        header. Scan for the actual metric header rather than assuming it is row 1.
        """
        csv_dir = session.get("mangohud_csv_dir") if isinstance(session, dict) else None
        if not csv_dir or not os.path.isdir(csv_dir):
            return None

        frame_header_names = {"frametime", "frame_time", "frametime_ms", "msbetweenpresents"}  # the last is PresentMon's
        fps_header_names = {"fps", "framerate"}
        candidates = []
        for path in glob.glob(os.path.join(csv_dir, "*.csv")):
            try:
                with open(path, "r", encoding="utf-8-sig", newline="") as handle:
                    header = None
                    row_reader = csv.reader(handle)
                    # Metadata/version rows are ignored until the real metric
                    # header is found. Requiring at least two fields avoids
                    # mistaking a one-cell note for a CSV header.
                    for row in row_reader:
                        normalized = {str(name).strip().casefold() for name in row if name is not None}
                        if len(row) >= 2 and (normalized & frame_header_names or normalized & fps_header_names):
                            header = row
                            break
                    if not header:
                        continue
                    names = {
                        str(name).strip().casefold(): name
                        for name in header if name is not None
                    }
                    frame_key = next((names[key] for key in frame_header_names if key in names), None)
                    fps_key = next((names[key] for key in fps_header_names if key in names), None)
                    if not frame_key and not fps_key:
                        continue

                    frame_times = []
                    fps_values = []
                    elapsed_ms = 0.0
                    try:
                        warmup_ms = max(0, int(session.get("benchmark_warmup_seconds", 0) or 0)) * 1000
                    except (TypeError, ValueError):
                        warmup_ms = 0  # a hand-edited session file
                    reader = csv.DictReader(handle, fieldnames=header)
                    for row in reader:
                        frame_ms = self._mangohud_number(row.get(frame_key)) if frame_key else None
                        fps = self._mangohud_number(row.get(fps_key)) if fps_key else None
                        if frame_ms is not None and 0 < frame_ms <= 10000:
                            # Exclude the frame that crosses the warm-up boundary;
                            # only frames that begin after warm-up enter the result.
                            after_warmup = elapsed_ms >= warmup_ms
                            elapsed_ms += frame_ms
                            if after_warmup:
                                frame_times.append(frame_ms)
                                if fps is not None and 0 < fps <= 1000:
                                    fps_values.append(fps)
                        elif frame_ms is None and fps is not None and 0 < fps <= 1000:
                            # FPS-only logs cannot be warm-up filtered accurately without
                            # a timestamp/frame-time column. Do not include them when a
                            # warm-up was requested.
                            if warmup_ms == 0:
                                fps_values.append(fps)

                if frame_times or fps_values:
                    basename = os.path.basename(path)
                    lower_name = basename.casefold()
                    if "game_scarlett_master" in lower_name:
                        game_name_score = 2
                    elif "larp" in lower_name:
                        game_name_score = 1
                    else:
                        game_name_score = 0
                    try:
                        modified = os.path.getmtime(path)
                    except OSError:
                        modified = 0.0
                    candidates.append({
                        "path": path,
                        "name": basename,
                        "frame_times": frame_times,
                        "fps_values": fps_values,
                        "game_name_score": game_name_score,
                        "modified": modified,
                    })
            except (OSError, csv.Error, UnicodeError):
                continue

        if not candidates:
            return None

        # Prefer the actual game executable's log, then the LARP host process,
        # then the richest remaining trace. Never merge logs from helper processes.
        selected = max(
            candidates,
            key=lambda item: (
                item["game_name_score"],
                len(item["frame_times"]),
                len(item["fps_values"]),
                item["modified"],
            ),
        )
        all_frame_ms = selected["frame_times"]
        fps_values = selected["fps_values"]
        if not all_frame_ms and not fps_values:
            return None

        result = {
            "source": f"{FRAME_RECORDER} CSV",
            "csv_file": selected["name"],
            "warmup_seconds": max(0, int(session.get("benchmark_warmup_seconds", 0) or 0)),
            "frame_time_samples": len(all_frame_ms),
            "fps_samples": len(fps_values),
            "fps_average": None,
            "fps_median": None,
            "one_percent_low_fps": None,
            "p95_frame_ms": None,
            "p99_frame_ms": None,
            "confidence_threshold": MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS,
            "confidence_eligible": len(all_frame_ms) >= MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS,
            "method": "per-frame frametime column" if all_frame_ms else "FPS column only; no 1% low computed",
            "candidate_csv_count": len(candidates),
        }
        if all_frame_ms:
            mean_frame = statistics.mean(all_frame_ms)
            median_frame = statistics.median(all_frame_ms)
            p95_frame = self._percentile_nearest_rank(all_frame_ms, 0.95)
            p99_frame = self._percentile_nearest_rank(all_frame_ms, 0.99)
            slowest_count = max(1, math.ceil(len(all_frame_ms) * 0.01))
            slowest_mean_ms = statistics.mean(sorted(all_frame_ms, reverse=True)[:slowest_count])
            result.update({
                "fps_average": 1000.0 / mean_frame if mean_frame > 0 else None,
                "fps_median": 1000.0 / median_frame if median_frame > 0 else None,
                "one_percent_low_fps": 1000.0 / slowest_mean_ms if slowest_mean_ms > 0 else None,
                "p95_frame_ms": p95_frame,
                "p99_frame_ms": p99_frame,
            })
        elif fps_values:
            result["fps_average"] = statistics.mean(fps_values)
            result["fps_median"] = statistics.median(fps_values)
        return result

    def _finish_performance_session(self, token):
        with self.perf_lock:
            session_before_finish = self.perf_session
        # A launch rejected before its session started must not re-import the
        # previous run's MangoHud CSV or log warnings about it.
        if not session_before_finish or not session_before_finish.get("active"):
            return
        mangohud_summary = self._import_mangohud_csv(session_before_finish) if session_before_finish.get("mangohud_requested") else None
        if session_before_finish.get("mangohud_requested"):
            if not mangohud_summary:
                self.log("⚠️ PresentMon was on, but it recorded no frames of the game." if IS_WINDOWS else
                         "⚠️ MangoHud was enabled, but no usable CSV was found. Check that the Vulkan MangoHud layer is installed and enabled.")
            elif mangohud_summary.get("frame_time_samples", 0) < MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS:
                self.log(
                    f"ℹ️ {FRAME_RECORDER} captured {mangohud_summary.get('frame_time_samples', 0)} post-warm-up frame-time samples; "
                    f"{MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS:,} are required for a confident 1% low."
                )
        with self.perf_lock:
            session = self.perf_session
            if not session or not session.get("active"):
                return
            session["active"] = False
            session["mangohud_summary"] = mangohud_summary
            session["ended_at"] = datetime.now().astimezone().isoformat(timespec="seconds")
            session["duration_seconds"] = max(0.0, time.monotonic() - session.get("started_monotonic", time.monotonic()))
            warmup = max(0, int(session.get("benchmark_warmup_seconds", 60) or 0))
            all_fps_samples = [item for item in session.get("fps_samples", []) if isinstance(item, dict) and isinstance(item.get("fps"), (int, float))]
            fps_samples = [item for item in all_fps_samples if float(item.get("elapsed_seconds", 0)) >= warmup]
            fps_values = [float(item["fps"]) for item in fps_samples]
            hardware_samples = [item for item in list(self.perf_history) if float(item.get("elapsed_seconds", 0)) >= warmup]
            session["all_fps_sample_count"] = len(all_fps_samples)
            session["fps_sample_count"] = len(fps_values)
            session["fps_average"] = (sum(fps_values) / len(fps_values)) if fps_values else None
            session["fps_min_sample"] = min(fps_values) if fps_values else None
            session["fps_max_sample"] = max(fps_values) if fps_values else None
            session["fps_median_sample"] = statistics.median(fps_values) if fps_values else None
            frame_samples = [item for item in session.get("frame_stats_samples", []) if float(item.get("elapsed_seconds", 0)) >= warmup]
            p95_values = [item.get("p95_ms") for item in frame_samples if isinstance(item.get("p95_ms"), (int, float))]
            p99_values = [item.get("p99_ms") for item in frame_samples if isinstance(item.get("p99_ms"), (int, float))]
            session["latest_frame_pacing_ms"] = dict(self.perf_frame_stats)
            session["frame_pacing_window_count"] = len(frame_samples)
            session["benchmark_hardware_sample_count"] = len(hardware_samples)
            session["mean_reported_p95_ms"] = (sum(p95_values) / len(p95_values)) if p95_values else None
            session["mean_reported_p99_ms"] = (sum(p99_values) / len(p99_values)) if p99_values else None
            session["max_reported_p95_ms"] = max(p95_values) if p95_values else None
            session["max_reported_p99_ms"] = max(p99_values) if p99_values else None
            proc = token.get("process") if token else None
            session["runner_exit_code"] = getattr(proc, "returncode", None)
            session["stopped_by_user"] = bool(token and token.get("cancel_requested"))
            session["end_status"] = "Stopped by user" if session["stopped_by_user"] else (f"Exited with code {session['runner_exit_code']}" if session["runner_exit_code"] is not None else "Ended")
            session["hardware_sample_count"] = len(hardware_samples)
            session["hardware_samples"] = hardware_samples
            session.pop("started_monotonic", None)
            self.perf_session = session
            serializable = dict(session)
            serializable["fps_samples"] = list(session.get("fps_samples", []))
            # Only real play goes in the history: launches that crashed, failed or were
            # closed before the game got going would only clutter it.
            discard = not self._session_was_played(serializable)
        if discard:
            self.log("ℹ️ This run ended before the game really got going (a crash or quick exit), so it isn't kept on the Performance page.")
            if session.get("runner_exit_code") not in (None, 0) and not session.get("stopped_by_user"):
                self._pal_crash_react()
            self._ui_call(self._render_performance_metrics)
            return
        history_dir = SESSIONS_DIR
        try:
            os.makedirs(history_dir, mode=0o700, exist_ok=True)
            try:
                os.chmod(history_dir, 0o700)
            except OSError:
                pass
            safe_port = re.sub(r"[^A-Za-z0-9_-]+", "_", session.get("port", "GTA_VI"))[:32]
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
            final_path = os.path.join(history_dir, f"{stamp}_{safe_port}.json")
            temp_path = final_path + ".tmp"
            with open(temp_path, "w", encoding="utf-8") as handle:
                json.dump(serializable, handle, indent=2)
            try:
                os.chmod(temp_path, 0o600)
            except OSError:
                pass
            os.replace(temp_path, final_path)
            try:
                os.chmod(final_path, 0o600)
            except OSError:
                pass
            self.log(f"📊 Performance session saved: {final_path}")
            exit_code, avg = session.get("runner_exit_code"), session.get("fps_average")
            if exit_code not in (None, 0) and not session["stopped_by_user"]:
                self._pal_crash_react()
            elif isinstance(avg, (int, float)):
                self._pal_react("Welcome back!")
            self._ui_call(lambda: self.refresh_benchmark_history(select_newest=True))
        except (OSError, TypeError, ValueError) as exc:
            self.log(f"⚠️ Could not save performance session history: {exc}")
        self._ui_call(self._render_performance_metrics)

    def _schedule_performance_refresh(self):
        if self.closing:
            return
        try:
            self._perf_refresh_after = self.after(1000, self._performance_refresh_tick)
        except Exception:
            _note_error()
            self._perf_refresh_after = None

    def _performance_refresh_tick(self):
        if self.closing:
            return
        try:
            # Sample while a game session runs (its history depends on it) or the
            # Performance page is open; otherwise skip the /proc and sysfs reads.
            with self.perf_lock:
                session_active = bool(self.perf_session and self.perf_session.get("active"))
            if session_active or self._in_view("📊 Performance"):
                metrics = self._collect_performance_metrics()
                self._last_perf_metrics = metrics
            else:
                metrics = self._last_perf_metrics or {}
            if not getattr(self, "_window_active", True):
                pass  # out of view: keep recording, skip all redrawing
            elif self._current_view == "📊 Performance":
                self._render_performance_metrics(metrics)
                if metrics.get("active"):
                    self._live_insights_tick = (self._live_insights_tick + 1) % 5
                    if self._live_insights_tick == 0:
                        self._update_insights_panel()
            elif self._current_view == "🏠 Dashboard":
                self._refresh_dashboard_hero()
            elif (self._current_view == self.DETAIL_VIEW and getattr(self, "_detail_game_id", None) == self.GTA_ID
                    and self._gta_running() != getattr(self, "_detail_running", None)):
                self.show_game_detail(self.GTA_ID)  # GTA VI started or stopped: Play/Stop and its status
            if getattr(self, "_window_active", True):
                self._refresh_status_bar()
        except Exception as exc:
            # Telemetry failures should not crash the launcher.
            self.log(f"⚠️ Performance monitor read failed: {exc}")
        self._schedule_performance_refresh()

    def _open_with_desktop(self, path):
        """Open a file or folder with the desktop's default app."""
        problem = open_path(path)
        if problem:
            self.log(f"❌ Could not open {path}: {problem}")

    # ==================== BENCHMARK HISTORY & COMPARISON ====================
    @staticmethod
    def _benchmark_history_directory():
        return SESSIONS_DIR

    @staticmethod
    def _safe_number(value):
        return value if isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value) else None

    @staticmethod
    def _one_percent_low(p99_ms, fps_values, mango=None):
        """Estimate the 1% low FPS, best source first: MangoHud's per-frame log, then the
        port's own frame-time reports (1000 / its 99th-percentile frame time), then the
        slowest 1% of the FPS readings. Returns (fps, source) or (None, None)."""
        mango = mango if isinstance(mango, dict) else {}
        if mango.get("confidence_eligible") and isinstance(mango.get("one_percent_low_fps"), (int, float)):
            return float(mango["one_percent_low_fps"]), FRAME_RECORDER
        p99_ms = [value for value in p99_ms if value > 0]
        if p99_ms:
            return 1000.0 / (sum(p99_ms) / len(p99_ms)), "the port's frame times"
        if len(fps_values) >= 30:  # needs a little history to mean anything
            slowest = sorted(fps_values)[:max(1, len(fps_values) // 100)]
            return sum(slowest) / len(slowest), "FPS readings"
        return None, None

    def _summarize_benchmark_session(self, session):
        warmup = max(0, int(session.get("benchmark_warmup_seconds", 0) or 0))
        all_fps_samples = [
            item for item in session.get("fps_samples", [])
            if isinstance(item, dict) and self._safe_number(item.get("fps")) is not None
        ]
        fps_sample_items = [item for item in all_fps_samples if float(item.get("elapsed_seconds", 0)) >= warmup]
        fps_samples = [float(item["fps"]) for item in fps_sample_items]
        stored_frame_windows = session.get("frame_stats_samples", [])
        frame_windows = [
            item for item in stored_frame_windows
            if isinstance(item, dict) and float(item.get("elapsed_seconds", 0)) >= warmup
        ]
        # Legacy V5.7 sessions stored only the latest window; use that only when
        # there is no per-window history at all, never when warm-up filtered it out.
        if not stored_frame_windows and warmup == 0 and isinstance(session.get("latest_frame_pacing_ms"), dict):
            # A legacy V5.7 session did not timestamp frame-pacing windows. It is
            # only safe to use its one stored window when no warm-up must be cut.
            frame_windows = [session["latest_frame_pacing_ms"]]
        hardware = [
            item for item in session.get("hardware_samples", [])
            if isinstance(item, dict) and float(item.get("elapsed_seconds", 0)) >= warmup
        ]

        def values(key):
            return [float(item[key]) for item in hardware if self._safe_number(item.get(key)) is not None]

        def mean(items):
            return sum(items) / len(items) if items else None

        def maximum(items):
            return max(items) if items else None

        p95 = [float(item["p95_ms"]) for item in frame_windows if self._safe_number(item.get("p95_ms")) is not None]
        p99 = [float(item["p99_ms"]) for item in frame_windows if self._safe_number(item.get("p99_ms")) is not None]
        config = session.get("launch_configuration") if isinstance(session.get("launch_configuration"), dict) else {}
        duration = self._safe_number(session.get("duration_seconds"))
        fps_average = mean(fps_samples)
        if fps_average is None and not all_fps_samples:
            # Legacy sessions without raw sample records retain their saved
            # post-warm-up aggregate. Never fall back when raw samples exist
            # but every one of them was discarded as warm-up.
            fps_average = self._safe_number(session.get("fps_average"))
        mango = session.get("mangohud_summary") if isinstance(session.get("mangohud_summary"), dict) else None
        mango_frames = int((mango or {}).get("frame_time_samples") or 0)
        mango_is_confident = (
            mango_frames >= MANGOHUD_MIN_FRAME_SAMPLES_FOR_CONFIDENT_STATS
            and bool((mango or {}).get("confidence_eligible"))
            and self._safe_number((mango or {}).get("fps_average")) is not None
        )
        benchmark_fps_average = (mango.get("fps_average") if mango_is_confident else fps_average) if mango else fps_average
        benchmark_fps_median = (mango.get("fps_median") if mango_is_confident else (statistics.median(fps_samples) if fps_samples else self._safe_number(session.get("fps_median_sample")))) if mango else (statistics.median(fps_samples) if fps_samples else self._safe_number(session.get("fps_median_sample")))
        benchmark_fps_count = mango_frames if mango_is_confident else (len(fps_samples) if fps_samples else int(session.get("fps_sample_count", 0) or 0))
        benchmark_fps_source = f"{FRAME_RECORDER} per-frame CSV" if mango_is_confident else "LARP reported telemetry windows"
        fps_median_value = statistics.median(fps_samples) if fps_samples else None

        def share(predicate):
            return (sum(1 for value in fps_samples if predicate(value)) / len(fps_samples) * 100.0) if fps_samples else None

        one_low, one_low_source = self._one_percent_low(p99, fps_samples, mango if mango_is_confident else None)

        return {
            "started_at": session.get("started_at", "Unknown date"),
            "ended_at": session.get("ended_at", ""),
            "port": session.get("port", "Unknown port"),
            "game": session.get("game", "gta"),  # "gta", or the Library game's id (its name is in "port")
            "port_version": (session.get("port_version") or config.get("runner_version") or "Unknown version")
                            if session.get("game", "gta") == "gta" else "",
            "profile": str(session.get("benchmark_profile") or "").strip(),
            "scenario": str(session.get("benchmark_scenario") or "").strip(),
            "warmup_seconds": warmup,
            "observed_game_settings": session.get("observed_game_settings", {}) if isinstance(session.get("observed_game_settings"), dict) else {},
            "resolution": config.get("resolution", "Unknown"),
            "console": config.get("console", "Unknown"),
            "runtime": config.get("launch_mode", "Unknown"),
            "proton": config.get("proton", "Unknown"),
            "game_mode": bool(config.get("gamemode_requested", False)),
            "mangohud_requested": bool(config.get("mangohud_requested", False)),
            "safe_environment": config.get("safe_environment", {}) if isinstance(config.get("safe_environment"), dict) else {},
            "runner_file": os.path.basename(session.get("runner_file", "")),
            "duration_seconds": duration,
            "fps_count": len(fps_samples) if fps_samples else int(session.get("fps_sample_count", 0) or 0),
            "all_fps_count": len(all_fps_samples),
            "fps_average": fps_average,
            "fps_median": statistics.median(fps_samples) if fps_samples else self._safe_number(session.get("fps_median_sample")),
            "benchmark_fps_average": benchmark_fps_average,
            "benchmark_fps_median": benchmark_fps_median,
            "benchmark_fps_count": benchmark_fps_count,
            "benchmark_fps_source": benchmark_fps_source,
            "mangohud_frame_time_samples": mango_frames,
            "one_percent_low_fps": one_low,
            "one_percent_low_source": one_low_source,
            "fps_below_30_pct": share(lambda value: value < 30),
            "fps_below_60_pct": share(lambda value: value < 58),
            "fps_dip_pct": share(lambda value: value < fps_median_value * 0.8) if fps_median_value else None,
            "mangohud_summary": mango,
            "fps_min_sample": min(fps_samples) if fps_samples else self._safe_number(session.get("fps_min_sample")),
            "fps_max_sample": max(fps_samples) if fps_samples else self._safe_number(session.get("fps_max_sample")),
            "mean_reported_p95_ms": mean(p95) if p95 else self._safe_number(session.get("mean_reported_p95_ms")),
            "mean_reported_p99_ms": mean(p99) if p99 else self._safe_number(session.get("mean_reported_p99_ms")),
            "max_reported_p95_ms": maximum(p95) if p95 else self._safe_number(session.get("max_reported_p95_ms")),
            "max_reported_p99_ms": maximum(p99) if p99 else self._safe_number(session.get("max_reported_p99_ms")),
            "avg_gpu_percent": mean(values("gpu_percent")),
            "max_gpu_temp_c": maximum(values("gpu_temp_c")),
            "avg_system_cpu_percent": mean(values("cpu_percent")),
            "max_vram_gib": (maximum(values("vram_used_bytes")) / (1024 ** 3)) if values("vram_used_bytes") else None,
            "max_game_memory_gib": (maximum(values("game_memory_bytes")) / (1024 ** 3)) if values("game_memory_bytes") else None,
            "max_system_ram_gib": (maximum(values("ram_used_bytes")) / (1024 ** 3)) if values("ram_used_bytes") else None,
            "exit_status": session.get("end_status", "Unknown"),
            "stopped_by_user": bool(session.get("stopped_by_user", False)),
            "hardware_identity": session.get("hardware_identity", {}) if isinstance(session.get("hardware_identity"), dict) else {},
        }

    PLAYED_MIN_SECONDS = 120          # shorter runs are failed starts, crashes or quick checks
    PLAYED_MIN_GAME_MEMORY = 1024 ** 3  # GTA VI uses far more than this once it has loaded

    @classmethod
    def _session_was_played(cls, session):
        """True when the game really ran: long enough, and it rendered frames or loaded."""
        if (cls._safe_number(session.get("duration_seconds")) or 0) < cls.PLAYED_MIN_SECONDS:
            return False
        if any(isinstance(item, dict) and cls._safe_number(item.get("fps")) for item in session.get("fps_samples") or []):
            return True
        return any(isinstance(item, dict) and (cls._safe_number(item.get("game_memory_bytes")) or 0) >= cls.PLAYED_MIN_GAME_MEMORY
                   for item in session.get("hardware_samples") or [])

    def _load_benchmark_history(self):
        folder = self._benchmark_history_directory()
        os.makedirs(folder, exist_ok=True)
        items = []
        seen = set()
        # Summaries are cached by file modification time and size, so switching to
        # the Performance page does not re-parse every saved session each time.
        for path in glob.glob(os.path.join(folder, "*.json")):
            seen.add(path)
            signature = None
            try:
                file_stat = os.stat(path)
                signature = (file_stat.st_mtime_ns, file_stat.st_size)
                cached = self._benchmark_summary_cache.get(path)
                if cached and cached[0] == signature:
                    if cached[1] is not None:
                        items.append(cached[1])
                    continue
                with open(path, "r", encoding="utf-8") as handle:
                    session = json.load(handle)
                if not isinstance(session, dict):
                    self._benchmark_summary_cache[path] = (signature, None)
                    continue
                if not self._session_was_played(session):
                    # Saved by an older Goop before crashes and failed starts were left out.
                    self._benchmark_summary_cache[path] = (signature, None)
                    continue
                summary = self._summarize_benchmark_session(session)
                summary["path"] = path
                summary["session"] = session
                self._benchmark_summary_cache[path] = (signature, summary)
                items.append(summary)
            except Exception as exc:
                # One malformed file (e.g. a null field) must not abort the whole list.
                # Remember it so the same warning is not logged on every refresh.
                if signature is not None:
                    self._benchmark_summary_cache[path] = (signature, None)
                self.log(f"⚠️ Skipped unreadable benchmark history {os.path.basename(path)}: {exc}")
        for stale in [known for known in self._benchmark_summary_cache if known not in seen]:
            del self._benchmark_summary_cache[stale]
        items.sort(key=lambda item: str(item.get("started_at", "")), reverse=True)
        return items

    def refresh_benchmark_history(self, select_newest=False):
        """Reload saved sessions and redraw the history list, chart and insights."""
        try:
            self.benchmark_history_items = self._load_benchmark_history()
            self.benchmark_session_paths = {item["path"]: item for item in self.benchmark_history_items}
            self._update_history_views(select_newest=select_newest)
        except Exception as exc:
            self.log(f"⚠️ Could not refresh session history: {exc}")

    # ==================== GAME-RELATED FOLDERS ====================
    # Saves and Mods only ever work inside folders that belong to GTA VI, a port,
    # a Wine/Proton prefix or Goop itself, never Desktop, Documents, Downloads, etc.
    GAME_PATH_MARKERS = ("gta", "grand theft auto", "rockstar", "larp", "foxhound", "victory", "goop")
