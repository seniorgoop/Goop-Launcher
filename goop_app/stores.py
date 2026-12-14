import json
import os
import re
import shutil
import stat
import subprocess
import urllib.error
import urllib.request

from goop_app.common import RUNNERS_DIR
from goop_app.system import IS_WINDOWS

LEGENDARY_API = "https://api.github.com/repos/derrod/legendary/releases/latest"
USER_AGENT = "GoopLauncher"
EPIC_LOGIN_URL = "https://legendary.gl/epiclogin"

_NOWIN = {"creationflags": subprocess.CREATE_NO_WINDOW} if IS_WINDOWS else {}


def legendary_path() -> str:
    """Return the path to the Legendary executable or an empty string."""
    path = shutil.which("legendary")
    if path:
        return path
    exe_name = "legendary.exe" if IS_WINDOWS else "legendary"
    alt_path = os.path.join(RUNNERS_DIR, exe_name)
    return alt_path if os.path.isfile(alt_path) else ""


def get_legendary(progress=None, cancelled=None) -> str:
    """Download Legendary from GitHub into RUNNERS_DIR and return its path."""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
    }
    try:
        with urllib.request.urlopen(
            urllib.request.Request(LEGENDARY_API, headers=headers), timeout=20
        ) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, ValueError):
        raise RuntimeError(
            "Could not reach GitHub to download Legendary. Check your internet connection."
        )

    assets = data.get("assets", [])
    exe_name = (
        ["legendary_windows_x64.exe", "legendary.exe"]
        if IS_WINDOWS
        else ["legendary_linux_x64", "legendary"]
    )
    by_name = {a.get("name"): a for a in assets}
    asset = next((by_name[n] for n in exe_name if n in by_name), None)
    if not asset:
        raise RuntimeError("GitHub has no Legendary download for this system.")

    url = asset.get("browser_download_url")
    if not url:
        raise RuntimeError("GitHub asset missing download URL.")

    target = os.path.join(RUNNERS_DIR, "legendary.exe" if IS_WINDOWS else "legendary")
    part = target + ".part"
    os.makedirs(RUNNERS_DIR, exist_ok=True)

    try:
        with urllib.request.urlopen(url, timeout=20) as resp:
            total_bytes = int(resp.getheader("Content-Length") or 0)
            done_bytes = 0
            with open(part, "wb") as f:
                while True:
                    chunk = resp.read(256 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    done_bytes += len(chunk)
                    if progress:
                        progress(done_bytes, total_bytes)
                    if cancelled and cancelled():
                        os.remove(part)
                        raise RuntimeError("Download cancelled.")
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, ValueError):
        if os.path.exists(part):
            os.remove(part)
        raise RuntimeError(
            "Could not reach GitHub to download Legendary. Check your internet connection."
        )

    os.replace(part, target)
    if not IS_WINDOWS:
        mode = os.stat(target).st_mode
        os.chmod(target, mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    return target


def _run(args, timeout=60) -> subprocess.CompletedProcess:
    """Run Legendary with the given arguments."""
    path = legendary_path()
    if not path:
        raise RuntimeError("Legendary isn't installed.")
    return subprocess.run(
        [path] + args,
        capture_output=True,
        text=True,
        timeout=timeout,
        **_NOWIN,
    )


def epic_account() -> str:
    """Return the Epic account name or an empty string."""
    try:
        result = _run(["status", "--json"])
        if result.returncode != 0:
            return ""
        data = json.loads(result.stdout)
        account = data.get("account", "")
        return "" if account == "<not logged in>" else account
    except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError):
        return ""


def epic_login(code) -> str:
    """Authenticate with Epic using the provided code."""
    code = code.strip()
    if not code:
        raise RuntimeError("Paste the authorizationCode from the Epic page.")
    if code.startswith("{"):
        try:
            data = json.loads(code)
            code = data.get("authorizationCode", "")
        except ValueError:
            pass
    if "authorizationCode" in code:
        m = re.search(r'"authorizationCode"\s*:\s*"([^"]+)"', code)
        if m:
            code = m.group(1)
    if not code:
        raise RuntimeError("Paste the authorizationCode from the Epic page.")
    _run(["auth", "--code", code], timeout=60)
    account = epic_account()
    if not account:
        raise RuntimeError(
            "Epic didn't accept that code. Get a new one and try again (codes only work once)."
        )
    return account


def epic_logout() -> None:
    """Log out of Epic."""
    try:
        _run(["auth", "--delete"])
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        pass


def epic_owned() -> list[dict]:
    """Return a sorted list of owned Epic games."""
    try:
        result = _run(["list", "--json"], timeout=180)
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise RuntimeError(f"Legendary couldn't list your Epic games: {exc}") from exc
    lines = [l for l in (result.stderr or "").splitlines() if l.strip()]
    problem = "Legendary couldn't list your Epic games: " + (lines[-1] if lines else "unknown error")
    if result.returncode != 0:
        raise RuntimeError(problem)
    try:
        items = json.loads(result.stdout)
        owned = []
        for item in items:
            if item.get("is_dlc"):
                continue
            owned.append(
                {
                    "app": item["app_name"],
                    "name": item.get("app_title") or item["app_name"],
                }
            )
        owned.sort(key=lambda x: x["name"].casefold())
        return owned
    except (ValueError, KeyError, TypeError, AttributeError):
        raise RuntimeError(problem)


def epic_installed() -> dict:
    """Return a mapping of installed app names to their install paths."""
    try:
        result = _run(["list-installed", "--json"])
        if result.returncode != 0:
            return {}
        items = json.loads(result.stdout)
        return {item["app_name"]: item.get("install_path", "") for item in items}
    except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError):
        return {}


def epic_install(app, base_path, progress=None, cancelled=None) -> None:
    """Install an Epic game using Legendary."""
    path = legendary_path()
    if not path:
        raise RuntimeError("Legendary isn't installed.")
    proc = subprocess.Popen(
        [path, "-y", "install", app, "--base-path", base_path],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
        **_NOWIN,
    )
    last_lines = []
    progress_re = re.compile(
        r"Progress:\s*([0-9.]+)%(?:.*ETA:\s*([0-9:]+))?"
    )
    try:
        for line in proc.stderr:
            line = line.rstrip("\n")
            last_lines.append(line)
            if len(last_lines) > 20:
                last_lines.pop(0)
            m = progress_re.search(line)
            if m and progress:
                percent = float(m.group(1))
                eta = m.group(2) or ""
                progress(percent, eta)
            if cancelled and cancelled():
                proc.terminate()
                try:
                    proc.wait(10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise RuntimeError(
                    "Install stopped. Start it again later to pick up where it left off."
                )
    finally:
        proc.stderr.close()
    proc.wait()
    if proc.returncode != 0:
        error_line = next(
            (l for l in reversed(last_lines) if "ERROR" in l or "error" in l), last_lines[-1] if last_lines else "unknown error"
        )
        raise RuntimeError(f"Legendary couldn't install it: {error_line}")


def epic_uninstall(app) -> None:
    """Uninstall an Epic game using Legendary."""
    result = _run(["-y", "uninstall", app], timeout=600)
    if result.returncode != 0:
        err = result.stderr.strip().splitlines()[-1] if result.stderr else "unknown error"
        raise RuntimeError(f"Legendary couldn't uninstall it: {err}")
