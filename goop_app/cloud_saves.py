"""Cloud saves: mirror each game's save folder into a synced folder the user picks (Dropbox, Syncthing, Nextcloud...)."""
import os
import re
import json
import time
import socket
import zipfile

def machine_name() -> str:
    """Return the hostname or a fallback."""
    return socket.gethostname() or "this PC"

def game_key(name: str) -> str:
    """Generate a deterministic key from the game name."""
    key = re.sub(r'[^a-z0-9]+', '-', name.lower()).strip('-')
    return key or "game"

def game_dir(sync_root: str, name: str) -> str:
    """Return the directory path for a game's saves."""
    return os.path.join(sync_root, "Goop Saves", game_key(name))

def _save_files(folder: str) -> list[str]:
    """List all non-hidden, non-symlink files under folder."""
    files = []
    for root, dirs, filenames in os.walk(folder, topdown=True):
        # Skip hidden and symlink directories
        dirs[:] = [d for d in dirs if not d.startswith('.') and not os.path.islink(os.path.join(root, d))]
        for f in filenames:
            if f.startswith('.'):
                continue
            full = os.path.join(root, f)
            if os.path.islink(full):
                continue
            files.append(os.path.abspath(full))
    return files

def newest_mtime(folder: str) -> float:
    """Return the newest modification time of files in folder."""
    mtimes = []
    for f in _save_files(folder):
        try:
            mtimes.append(os.path.getmtime(f))
        except OSError:
            continue
    return max(mtimes, default=0.0)

def read_meta(sync_root: str, name: str) -> dict | None:
    """Load meta.json for a game, or None on error."""
    path = os.path.join(game_dir(sync_root, name), "meta.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return None

def push(save_folder: str, sync_root: str, name: str) -> str:
    """Push local saves to the sync folder."""
    files = _save_files(save_folder)
    if not files:
        return "nothing"

    meta = read_meta(sync_root, name)
    new_mtime = newest_mtime(save_folder)
    if meta and meta.get("saved", 0) >= new_mtime - 1:
        return "up-to-date"

    gdir = game_dir(sync_root, name)
    os.makedirs(gdir, exist_ok=True)

    zip_part = os.path.join(gdir, "saves.zip.part")
    zip_path = os.path.join(gdir, "saves.zip")
    try:
        with zipfile.ZipFile(zip_part, "w", zipfile.ZIP_DEFLATED) as zf:
            for f in files:
                try:
                    arc = os.path.relpath(f, save_folder)
                    zf.write(f, arc)
                except FileNotFoundError:
                    continue
        os.replace(zip_part, zip_path)

        meta_part = os.path.join(gdir, "meta.json.part")
        meta_path = os.path.join(gdir, "meta.json")
        meta_data = {
            "machine": machine_name(),
            "saved": new_mtime,
            "pushed": time.time(),
            "game": name,
        }
        with open(meta_part, "w", encoding="utf-8") as f:
            json.dump(meta_data, f)
        os.replace(meta_part, meta_path)
    finally:
        if os.path.exists(zip_part):
            try:
                os.remove(zip_part)
            except OSError:
                pass
    return "pushed"

def newer_copy(save_folder: str, sync_root: str, name: str) -> dict | None:
    """Return meta and zip path if a newer copy exists on another machine."""
    gdir = game_dir(sync_root, name)
    zip_path = os.path.join(gdir, "saves.zip")
    if not os.path.exists(zip_path):
        return None

    meta = read_meta(sync_root, name)
    if not meta:
        return None

    if meta.get("machine") == machine_name():
        return None

    if meta.get("saved", 0) > newest_mtime(save_folder) + 2:
        meta = meta.copy()
        meta["zip"] = zip_path
        return meta
    return None
