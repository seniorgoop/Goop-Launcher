"""Hand requests (nxm:// links, games to start) from a second Goop process to the open window; nxm:// handler."""
import json
import os
import subprocess
import time
import uuid

from goop_app.common import DATA_ROOT
from goop_app.system import IS_WINDOWS

INBOX_DIR = os.path.join(DATA_ROOT, "inbox")
DESKTOP_NAME = "goop-nxm.desktop"


def post(message: dict):
    """Post a message to the inbox."""
    os.makedirs(INBOX_DIR, exist_ok=True)
    tmp_name = os.path.join(INBOX_DIR, f".{uuid.uuid4().hex}.tmp")
    final_name = os.path.join(
        INBOX_DIR, f"{time.time_ns()}-{uuid.uuid4().hex[:6]}.json"
    )
    with open(tmp_name, "w", encoding="utf-8") as f:
        json.dump(message, f)
    os.replace(tmp_name, final_name)


def take() -> list[dict]:
    """Take all messages from the inbox."""
    if not os.path.isdir(INBOX_DIR):
        return []

    # Clean up old .tmp files
    now = time.time()
    for fname in os.listdir(INBOX_DIR):
        if fname.startswith(".") and fname.endswith(".tmp"):
            fpath = os.path.join(INBOX_DIR, fname)
            try:
                if now - os.path.getmtime(fpath) > 60:
                    os.remove(fpath)
            except OSError:
                pass

    messages = []
    for fname in sorted(
        f for f in os.listdir(INBOX_DIR) if f.endswith(".json") and not f.startswith(".")
    ):
        fpath = os.path.join(INBOX_DIR, fname)
        try:
            with open(fpath, "r", encoding="utf-8") as f:
                messages.append(json.load(f))
        except Exception:
            pass
        try:
            os.remove(fpath)
        except OSError:
            pass
    return messages


def register_nxm(python: str, script: str) -> str | None:
    """Register Goop as the nxm:// link handler."""
    if IS_WINDOWS:
        try:
            import winreg

            key_path = r"Software\Classes\nxm"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                winreg.SetValueEx(key, None, 0, winreg.REG_SZ, "URL:NXM Protocol")
                winreg.SetValueEx(key, "URL Protocol", 0, winreg.REG_SZ, "")
            subkey_path = r"Software\Classes\nxm\shell\open\command"
            with winreg.CreateKey(winreg.HKEY_CURRENT_USER, subkey_path) as subkey:
                cmd = f'"{python}" "{script}" --nxm "%1"'
                winreg.SetValueEx(subkey, None, 0, winreg.REG_SZ, cmd)
            return None
        except OSError as exc:
            return str(exc)

    # Linux
    data_home = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    path = os.path.join(data_home, "applications", DESKTOP_NAME)

    def quote(text: str) -> str:
        return '"' + text.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$").replace("%", "%%") + '"'

    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("[Desktop Entry]\n")
            f.write("Type=Application\n")
            f.write("Name=Goop (Nexus Mods links)\n")
            f.write(f"Exec={quote(python)}{' ' + quote(script) if script else ''} --nxm %u\n")
            f.write(f"Path={os.path.dirname(script) or DATA_ROOT}\n")
            f.write("NoDisplay=true\n")
            f.write("Terminal=false\n")
            f.write("MimeType=x-scheme-handler/nxm;\n")
    except OSError as exc:
        return f"Couldn't write {path}: {exc}"

    try:
        result = subprocess.run(
            ["xdg-mime", "default", DESKTOP_NAME, "x-scheme-handler/nxm"],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except FileNotFoundError:
        return "xdg-mime is missing, so Goop couldn't become the nxm:// link handler."
    except Exception as exc:
        return str(exc)

    if result.returncode != 0:
        return result.stderr.strip()

    try:
        subprocess.run(
            ["update-desktop-database", os.path.dirname(path)],
            capture_output=True,
            text=True,
            timeout=20,
        )
    except (FileNotFoundError, OSError, subprocess.TimeoutExpired):
        pass

    return None


def nxm_registered() -> bool:
    """Check if Goop is registered as the nxm:// link handler."""
    if IS_WINDOWS:
        try:
            import winreg

            key_path = r"Software\Classes\nxm\shell\open\command"
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                cmd, _ = winreg.QueryValueEx(key, None)
                return "--nxm" in cmd
        except OSError:
            return False

    try:
        result = subprocess.run(
            ["xdg-mime", "query", "default", "x-scheme-handler/nxm"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        return result.stdout.strip() == DESKTOP_NAME
    except (OSError, subprocess.TimeoutExpired):
        return False
