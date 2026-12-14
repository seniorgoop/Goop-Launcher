"""
Module providing helpers to export Goop keyring tokens to temporary files for CLI tools.
"""

import os
import tempfile
import shutil
import contextlib

from goop_app import vault
from goop_app.system import IS_WINDOWS


def private_dir() -> str:
    """Create and return a new empty private temp directory."""
    xdg = os.environ.get("XDG_RUNTIME_DIR")
    if xdg and os.path.isdir(xdg):
        try:
            uid = os.getuid()
        except AttributeError:
            uid = None
        if uid is not None:
            base = os.path.join(xdg, f"goop-{uid}")
            os.makedirs(base, mode=0o700, exist_ok=True)
            os.chmod(base, 0o700)
            return tempfile.mkdtemp(prefix="login-", dir=base)
    return tempfile.mkdtemp(prefix="goop-login-")


def wipe(path: str) -> None:
    """Overwrite a regular file with zeros and delete it."""
    if os.path.isfile(path) and not os.path.islink(path):
        try:
            size = os.path.getsize(path)
            with open(path, "rb+") as f:
                f.seek(0)
                f.write(b"\x00" * size)
                f.flush()
                os.fsync(f.fileno())
        except OSError:
            pass
        try:
            os.remove(path)
        except OSError:
            pass


def _read(path: str) -> str:
    """Return the file text stripped, or '' if missing/unreadable."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def _write_secret(path: str, text: str) -> None:
    """Write text to a file with 0600 permissions."""
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        os.write(fd, text.encode("utf-8"))
    finally:
        os.close(fd)


def _store_back(name: str, before: str, path: str) -> None:
    """Persist changes back to the keyring."""
    after = _read(path)
    if after and after != before:
        vault.save(name, after)
    elif before and not after:
        vault.delete(name)


@contextlib.contextmanager
def gog_auth(old_file: str):
    """Context manager for GOG auth JSON."""
    if os.path.exists(old_file):
        vault.adopt_file("gog", old_file)
    d = private_dir()
    path = os.path.join(d, "auth.json")
    before = vault.get("gog")
    if before:
        _write_secret(path, before)
    try:
        yield path
    finally:
        _store_back("gog", before, path)
        wipe(path)
        shutil.rmtree(d, ignore_errors=True)


def legendary_dir() -> str:
    """Return the Legendary config directory."""
    env = os.environ.get("LEGENDARY_CONFIG_PATH")
    if env:
        return env
    if IS_WINDOWS:
        return os.path.expanduser(r"~\.config\legendary")
    return os.path.join(
        os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
        "legendary",
    )


@contextlib.contextmanager
def epic_config():
    """Context manager for Epic config files."""
    real = legendary_dir()
    os.makedirs(real, exist_ok=True)
    old = os.path.join(real, "user.json")
    if os.path.exists(old):
        vault.adopt_file("epic", old)
    d = private_dir()
    for name in os.listdir(real):
        if name == "user.json" or name.endswith(".lock"):
            continue
        src = os.path.join(real, name)
        dst = os.path.join(d, name)
        if IS_WINDOWS:
            if os.path.isdir(src):
                shutil.copytree(src, dst, dirs_exist_ok=True)
            else:
                shutil.copy2(src, dst)
        else:
            os.symlink(src, dst)
    before = vault.get("epic")
    user = os.path.join(d, "user.json")
    if before:
        _write_secret(user, before)
    try:
        yield {"LEGENDARY_CONFIG_PATH": d}
    finally:
        _store_back("epic", before, user)
        wipe(user)
        for name in os.listdir(d):
            if name == "user.json" or name.endswith(".lock"):
                continue
            p = os.path.join(d, name)
            if os.path.islink(p):
                continue
            target = os.path.join(real, name)
            try:
                if os.path.isdir(p):
                    shutil.copytree(p, target, dirs_exist_ok=True)
                else:
                    shutil.copy2(p, target)
            except OSError:
                pass
        shutil.rmtree(d, ignore_errors=True)
