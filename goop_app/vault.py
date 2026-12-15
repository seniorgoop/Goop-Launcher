"""
Saved logins live in the OS keyring (Secret Service/KWallet, Windows Credential Manager, macOS Keychain),
never in Goop's folder.
"""

import json
import os
import threading
from typing import Any, Dict, Set

try:
    import keyring
except ImportError:
    keyring = None

SERVICE = "Goop Launcher"
KNOWN = ("nexus", "gog", "epic", "github")

_lock = threading.RLock()
_memory: Dict[str, str] = {}
_status: bool | None = None

def _backend_ok() -> bool:
    global _status
    if _status is not None:
        return _status
    if keyring is None:
        _status = False
        return False
    try:
        b = keyring.get_keyring()
        backends = getattr(b, "backends", [b])
        if not backends:
            _status = False
            return False
        for backend in backends:
            mod = type(backend).__module__
            if mod.startswith("keyrings.alt") or mod in ("keyring.backends.fail", "keyring.backends.null"):
                _status = False
                return False
        keyring.set_password(SERVICE, "_probe", "ok")
        if keyring.get_password(SERVICE, "_probe") != "ok":
            _status = False
            return False
        keyring.delete_password(SERVICE, "_probe")
        _status = True
        return True
    except Exception:
        _status = False
        return False

def available() -> bool:
    """Return True if a usable keyring backend is available."""
    with _lock:
        return _backend_ok()

def why_not() -> str:
    """Return a short user‑facing sentence explaining why the keyring is unavailable."""
    if available():
        return ""
    if keyring is None:
        return "Install the Python package 'keyring' so Goop can remember logins safely."
    return "No system keyring found (install KWallet or GNOME Keyring). Logins are kept only until Goop closes."

_CHUNK = 1000

def _remember(value: str) -> None:
    """Store a secret for redaction purposes."""
    _secrets.add(value)
    if value.startswith("{"):
        try:
            data = json.loads(value)
        except Exception:
            return
        _extract_strings(data)

def _extract_strings(obj: Any) -> None:
    if isinstance(obj, dict):
        for v in obj.values():
            _extract_strings(v)
    elif isinstance(obj, list):
        for item in obj:
            _extract_strings(item)
    elif isinstance(obj, str) and len(obj) >= 12:
        _secrets.add(obj)

_secrets: Set[str] = set()

def redact(text: str | Any) -> str | Any:
    """Replace every remembered secret of length >= 8 that appears in text with '••••'."""
    if not isinstance(text, str):
        return text
    for secret in sorted(_secrets, key=len, reverse=True):
        if len(secret) >= 8 and secret in text:
            text = text.replace(secret, "••••")
    return text

def mask(secret: str | None) -> str:
    """Return a masked representation of a secret."""
    if not secret:
        return ""
    if len(secret) > 12:
        return "••••" + secret[-4:]
    return "••••"

def _delete_keyring(name: str) -> None:
    try:
        current = keyring.get_password(SERVICE, name)
    except Exception:
        return
    if current and current.startswith("goop-chunks:"):
        try:
            n = int(current.split(":", 1)[1])
            for i in range(n):
                keyring.delete_password(SERVICE, f"{name}#{i}")
        except Exception:
            pass
    try:
        keyring.delete_password(SERVICE, name)
    except Exception:
        pass

def get(name: str) -> str:
    """Retrieve a secret from the keyring or memory."""
    with _lock:
        if not available():
            return _memory.get(name, "")
        try:
            value = keyring.get_password(SERVICE, name) or _memory.get(name, "")
        except Exception:
            return _memory.get(name, "")
        if value.startswith("goop-chunks:"):
            try:
                n = int(value.split(":", 1)[1])
                parts = []
                for i in range(n):
                    part = keyring.get_password(SERVICE, f"{name}#{i}")
                    if part is None:
                        return ""
                    parts.append(part)
                value = "".join(parts)
            except Exception:
                return ""
        if value:
            _remember(value)
        return value

def save(name: str, value: str | None) -> bool:
    """Store a secret in the keyring or memory."""
    with _lock:
        value = value or ""
        if not value:
            delete(name)
            return False
        _remember(value)
        _delete_keyring(name)
        if available():
            try:
                if len(value) <= _CHUNK:
                    keyring.set_password(SERVICE, name, value)
                else:
                    n = (len(value) + _CHUNK - 1) // _CHUNK
                    keyring.set_password(SERVICE, name, f"goop-chunks:{n}")
                    for i in range(n):
                        part = value[i * _CHUNK : (i + 1) * _CHUNK]
                        keyring.set_password(SERVICE, f"{name}#{i}", part)
                return True
            except Exception:
                _memory[name] = value
                return False
        else:
            _memory[name] = value
            return False

def delete(name: str) -> None:
    """Remove a secret from memory and the keyring."""
    with _lock:
        _memory.pop(name, None)
        if available():
            _delete_keyring(name)

def clear_all() -> None:
    """Delete all known secrets."""
    for name in KNOWN:
        delete(name)

def adopt_file(name: str, path: str) -> bool:
    """Migrate an old plain‑text file to the keyring."""
    try:
        if not os.path.exists(path):
            return False
        with open(path, "r", encoding="utf-8") as f:
            text = f.read().strip()
        if not text:
            return False
        saved = save(name, text)
        if not saved:
            return False
        # Overwrite file with zeros and delete it
        with open(path, "r+b") as f:
            f.write(b"\x00" * os.path.getsize(path))
            f.flush()
            os.fsync(f.fileno())
        os.remove(path)
        return True
    except OSError:
        return False
