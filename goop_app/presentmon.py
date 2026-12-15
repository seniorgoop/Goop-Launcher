"""PresentMon (Intel's frame recorder) on Windows: what MangoHud's frame log is on Linux. Part of the GoopLauncher window class."""
import os
import re
import subprocess
from subprocess import DEVNULL

from goop_app.common import RUNNERS_DIR
from goop_app.system import new_group_kwargs


class PresentMon:
    PRESENTMON_RELEASE_API = "https://api.github.com/repos/GameTechDev/PresentMon/releases/latest"
    PRESENTMON_EXE = os.path.join(RUNNERS_DIR, "PresentMon", "PresentMon.exe")
    PRESENTMON_SESSION = "GoopLauncher"
    PERF_LOG_USERS_SID = "S-1-5-32-559"  # the "Performance Log Users" group, named by its ID so any Windows language works

    @staticmethod
    def _presentmon_allowed():
        """Windows only lets admins and Performance Log Users record frames."""
        try:
            import ctypes
            if ctypes.windll.shell32.IsUserAnAdmin():
                return True
        except (AttributeError, OSError):
            pass

        try:
            result = subprocess.run(
                ["whoami", "/groups", "/fo", "csv", "/nh"],
                capture_output=True,
                text=True,
                timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            return PresentMon.PERF_LOG_USERS_SID in result.stdout
        except (OSError, subprocess.SubprocessError):
            return False

    def _allow_presentmon(self):
        """Ask Windows (one admin prompt) to add this user to Performance Log Users."""
        member = f"{os.environ.get('USERDOMAIN', '')}\\{os.environ.get('USERNAME', '')}".lstrip("\\")
        # Escape single quotes by doubling them
        escaped_member = member.replace("'", "''")
        command = f"Add-LocalGroupMember -SID {self.PERF_LOG_USERS_SID} -Member '{escaped_member}'"
        try:
            import ctypes
            result = ctypes.windll.shell32.ShellExecuteW(
                None,
                "runas",
                "powershell.exe",
                f'-NoProfile -WindowStyle Hidden -Command "{command}"',
                None,
                0,
            )
            if result > 32:
                self.log("🔐 Asked Windows to allow frame recording. Sign out of Windows and back in once, then it works.")
                return True
        except (AttributeError, OSError):
            pass
        self.log("⚠️ Frame recording wasn't allowed. Turn it on again to retry.")
        return False

    def _ensure_presentmon(self, token):
        """Path of PresentMon.exe, downloaded on first use; "" if it can't be had."""
        if os.path.isfile(self.PRESENTMON_EXE):
            return self.PRESENTMON_EXE

        try:
            release = self._http_json(self.PRESENTMON_RELEASE_API)
            assets = release.get("assets", [])
            asset = next(
                (a for a in assets if re.search(r"PresentMon-[\d.]+-x64\.exe$", a.get("name", ""), re.I)),
                None,
            )
            if asset is None:
                self.log("⚠️ No PresentMon download was found; frames won't be recorded this time.")
                return ""

            dirname = os.path.dirname(self.PRESENTMON_EXE)
            os.makedirs(dirname, exist_ok=True)
            self._download_to(asset["browser_download_url"], self.PRESENTMON_EXE, token, "PresentMon")
            self.log(f"📥 PresentMon {release.get('tag_name', '')} downloaded.")
            return self.PRESENTMON_EXE
        except Exception as exc:
            self.log(f"⚠️ Couldn't download PresentMon ({exc}); frames won't be recorded this time.")
            return ""

    def _start_presentmon(self, token, csv_dir, process_names):
        """Start recording frames of the given programs into csv_dir (one CSV per program).
        Returns the process or None."""
        exe = self._ensure_presentmon(token)
        if not exe:
            return None

        if not self._presentmon_allowed():
            self.log(
                "⚠️ Windows doesn't allow frame recording yet: turn on Measure every frame in Settings → Playing to allow it."
            )
            return None

        command = [
            exe,
            "--output_file",
            os.path.join(csv_dir, "frames.csv"),
            "--multi_csv",
            "--v1_metrics",
            "--no_console_stats",
            "--session_name",
            self.PRESENTMON_SESSION,
            "--stop_existing_session",
        ]

        for name in sorted(set(process_names)):
            if name:
                command.extend(["--process_name", name])

        try:
            return subprocess.Popen(
                command,
                stdin=DEVNULL,
                stdout=DEVNULL,
                stderr=DEVNULL,
                **new_group_kwargs(),
            )
        except OSError as exc:
            self.log(f"⚠️ PresentMon didn't start: {exc}")
            return None

    def _stop_presentmon(self, proc):
        """End PresentMon's recording session, which makes it finish its CSV files and exit."""
        if proc is None:
            return
        try:
            subprocess.run(
                [
                    self.PRESENTMON_EXE,
                    "--terminate_existing_session",
                    "--session_name",
                    self.PRESENTMON_SESSION,
                ],
                stdin=DEVNULL,
                stdout=DEVNULL,
                stderr=DEVNULL,
                timeout=15,
                **new_group_kwargs(),
            )
        except (OSError, subprocess.SubprocessError):
            pass

        try:
            proc.wait(10)
        except subprocess.TimeoutExpired:
            proc.kill()
