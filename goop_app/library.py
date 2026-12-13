"""The game library: the games Goop launches, saved in library.json, plus finding Steam games."""
import os
import json
import re
import shlex
import shutil
import uuid
import time
import tempfile
import glob

from goop_app.system import IS_WINDOWS
from goop_app.common import APP_ROOT, _note_error, _parse_env_text

LIBRARY_FILE = os.path.join(APP_ROOT, "library.json")
PREFIXES_DIR = os.path.expanduser("~/.local/share/GoopLauncher/prefixes")
RUN_WITH = ("Native", "Proton", "Wine", "Steam")


def new_game(name, exe="", run_with=None) -> dict:
    """Create a new game dictionary with default values."""
    return {
        "id": uuid.uuid4().hex[:12],
        "name": name,
        "exe": exe,
        "args": "",
        "run_with": run_with or guess_run_with(exe),
        "proton": "",
        "prefix": "",
        "env": "",
        "steam_appid": "",
        "cover": "",
        "install_dir": "",  # Steam games: the game's folder (they have no program path)
        "mods_dir": "",
        "save_dir": "",
        "play_seconds": 0,
        "last_played": "",
        "added": time.time(),
    }


def guess_run_with(exe) -> str:
    """Return the default run_with value."""
    if IS_WINDOWS or not exe.lower().endswith(".exe"):
        return "Native"
    return "Proton"


def load_library(path=LIBRARY_FILE) -> list:
    """Load the library from a JSON file."""
    if not os.path.exists(path):
        return []

    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        _note_error()
        return []

    if not isinstance(data, dict) or "games" not in data or not isinstance(data["games"], list):
        _note_error()
        return []

    games = []
    for entry in data["games"]:
        if not isinstance(entry, dict):
            continue
        if "id" not in entry or "name" not in entry:
            continue
        game = new_game(entry["name"])
        game["id"] = entry["id"]
        for key in game:
            if key in entry:
                game[key] = entry[key]
        games.append(game)
    return games


def save_library(games, path=LIBRARY_FILE):
    """Atomically write the library to a JSON file."""
    data = {"version": 1, "games": games}
    dirpath = os.path.dirname(path)
    os.makedirs(dirpath, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=dirpath, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        os.unlink(tmp_path)
        raise


def find_game(games, game_id) -> dict | None:
    """Return the game dict with the given id, or None."""
    for game in games:
        if game.get("id") == game_id:
            return game
    return None


def safe_slug(name) -> str:
    """Return a URL‑safe slug for a game name."""
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower())
    slug = slug.strip("-")
    slug = slug[:40]
    return slug or "game"


def prefix_for(game) -> str:
    """Return the prefix path for a game."""
    prefix = game.get("prefix", "")
    if prefix:
        return os.path.expanduser(prefix)
    return os.path.join(PREFIXES_DIR, f"{safe_slug(game['name'])}-{game['id'][:6]}")


def steam_roots() -> list:
    """Return a list of existing Steam root directories."""
    roots = []
    if IS_WINDOWS:
        prog = os.environ.get("ProgramFiles(x86)")
        if prog:
            roots.append(os.path.join(prog, "Steam"))
    else:
        candidates = [
            "~/.steam/steam",
            "~/.local/share/Steam",
            "~/.var/app/com.valvesoftware.Steam/.local/share/Steam",
        ]
        for c in candidates:
            roots.append(os.path.expanduser(c))
    real_roots = []
    for r in roots:
        r_real = os.path.realpath(r)
        if os.path.isdir(r_real) and r_real not in real_roots:
            real_roots.append(r_real)
    return real_roots


_VDF_TOKEN = re.compile(r'"((?:[^"\\]|\\.)*)"|([{}])|//[^\n]*')


def parse_vdf(text: str) -> dict:
    """Parse Valve KeyValues text (libraryfolders.vdf, appmanifest_*.acf) into a nested dict."""
    stack = [{}]
    key = None
    for match in _VDF_TOKEN.finditer(text):
        quoted, brace = match.group(1), match.group(2)
        if brace == "{":
            block = {}
            if key is not None:
                stack[-1][key] = block
            stack.append(block)
            key = None
        elif brace == "}":
            if len(stack) > 1:
                stack.pop()
            key = None
        elif quoted is not None:
            value = re.sub(r"\\(.)", r"\1", quoted)
            if key is None:
                key = value
            else:
                stack[-1][key] = value
                key = None
    return stack[0]


def _read_vdf(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return parse_vdf(handle.read())


def steam_library_dirs() -> list:
    """Every Steam library folder (the Steam folder itself plus any added drives)."""
    roots = steam_roots()
    libs = set()
    for root in roots:
        libs.add(root)
        libfile = os.path.join(root, "steamapps", "libraryfolders.vdf")
        if os.path.isfile(libfile):
            try:
                data = _read_vdf(libfile)
                libdict = data.get("libraryfolders", {})
                for child in libdict.values():
                    path = child.get("path") if isinstance(child, dict) else None
                    if path:
                        libs.add(os.path.realpath(path))
            except Exception:
                pass
    return sorted(libs)


def steam_shader_cache(appid) -> str | None:
    """Return the path to Steam's shader cache for the given appid, or None."""
    if not appid or not str(appid).isdigit():
        return None
    for lib in steam_library_dirs():
        path = os.path.join(lib, "steamapps", "shadercache", str(appid))
        if os.path.isdir(path):
            return path
    return None


def scan_steam() -> list:
    """Scan Steam libraries for installed games."""
    games = {}
    for lib in steam_library_dirs():
        appmanifest_pattern = os.path.join(lib, "steamapps", "appmanifest_*.acf")
        for afc in glob.glob(appmanifest_pattern):
            try:
                data = _read_vdf(afc)
                state = data.get("AppState") or data.get("appstate") or {}
                appid = state.get("appid")
                name = state.get("name")
                installdir = state.get("installdir")
                if not (appid and name and installdir):
                    continue
                if any(sub in name for sub in ("Proton", "Steam Linux Runtime", "Steamworks Common Redistributables")):
                    continue
                install_dir = os.path.join(lib, "steamapps", "common", installdir)
                if not os.path.isdir(install_dir):
                    continue
                if appid not in games:
                    games[appid] = {
                        "appid": appid,
                        "name": name,
                        "install_dir": install_dir,
                    }
            except Exception:
                continue
    return sorted(games.values(), key=lambda g: g["name"].lower())


def steam_cover(appid) -> str:
    """Return the path to a Steam cover image for the given appid."""
    for root in steam_roots():
        cache_dir = os.path.join(root, "appcache", "librarycache")
        # First try the direct file
        direct = os.path.join(cache_dir, f"{appid}_library_600x900.jpg")
        if os.path.isfile(direct):
            return direct
        # Then search in the appid folder
        app_dir = os.path.join(cache_dir, appid)
        if os.path.isdir(app_dir):
            for dirpath, _, filenames in os.walk(app_dir):
                for fn in filenames:
                    if fn.lower() in ("library_600x900.jpg", "library_capsule.jpg"):
                        return os.path.join(dirpath, fn)
    return ""


def proton_versions() -> list:
    """Return a list of available Proton versions."""
    if IS_WINDOWS:
        return []

    dirs = [
        os.path.expanduser("~/.steam/steam/compatibilitytools.d"),
        os.path.expanduser("~/.local/share/Steam/compatibilitytools.d"),
    ]
    for root in steam_roots():
        common = os.path.join(root, "steamapps", "common")
        if os.path.isdir(common):
            dirs.append(common)

    versions = {}
    for base in dirs:
        if not os.path.isdir(base):
            continue
        for entry in os.listdir(base):
            path = os.path.join(base, entry)
            if os.path.isdir(path) and os.path.isfile(os.path.join(path, "proton")):
                real = os.path.realpath(path)
                if real not in versions:
                    versions[real] = entry
    return sorted([(label, path) for path, label in versions.items()], key=lambda x: x[0])


def build_command(game, umu=None, wine=None):
    """Return (command, env_updates, cwd, error) for launching a game."""
    if umu is None:
        umu = shutil.which("umu-run")
    if wine is None:
        wine = shutil.which("wine")

    try:
        args = shlex.split(game.get("args", ""))
    except ValueError:
        return [], {}, None, "The game's launch options have a quote with no closing quote."

    user_env, _warnings = _parse_env_text(game.get("env", ""))
    env_updates = {}
    run_with = game.get("run_with", "Native")

    if run_with == "Steam":
        appid = game.get("steam_appid")
        if not appid:
            return [], {}, None, "This Steam game has no app ID."
        url = f"steam://rungameid/{appid}"
        if IS_WINDOWS:
            command = ["cmd", "/c", "start", "", url]
        else:
            steam_bin = shutil.which("steam")
            if steam_bin:
                command = [steam_bin, url]
            else:
                command = ["xdg-open", url]
        return command, user_env, None, None

    exe = game.get("exe", "")
    if not exe or not os.path.isfile(exe):
        return [], {}, None, f"The game's program wasn't found: {exe}"
    cwd = os.path.dirname(exe)

    if run_with == "Native":
        if exe.lower().endswith(".exe") and not IS_WINDOWS:
            return [], {}, None, "A Windows .exe needs Proton or Wine on Linux. Edit the game and change Run with."
        command = [exe] + args
    elif run_with == "Proton":
        if IS_WINDOWS:
            command = [exe] + args
        else:
            if not umu:
                return [], {}, None, "Proton needs umu-run. Install it (sudo dnf install umu-launcher) or pick Wine."
            env_updates["WINEPREFIX"] = prefix_for(game)
            env_updates["GAMEID"] = f"umu-{game.get('steam_appid') or 'default'}"
            if game.get("proton"):
                env_updates["PROTONPATH"] = game["proton"]
            command = [umu, exe] + args
    elif run_with == "Wine":
        if not wine:
            return [], {}, None, "Wine isn't installed."
        env_updates["WINEPREFIX"] = prefix_for(game)
        command = [wine, exe] + args
    else:
        return [], {}, None, f"Unknown run_with value: {run_with}"

    # The player's own variables win, except the game's prefix folder.
    for key, value in user_env.items():
        if key != "WINEPREFIX" or "WINEPREFIX" not in env_updates:
            env_updates[key] = value
    return command, env_updates, cwd, None


def _compact(text):
    return re.sub(r"[^a-z0-9]", "", str(text).casefold())


SAVE_FOLDER_WORDS = ("save", "saves", "savegames", "savegame", "savedgames", "savedata")


def find_save_candidates(game, max_depth=3) -> list:
    """Folders that look like the game's saves, likeliest first: Steam Cloud's copy, then folders named
    after the game in its Proton folder (Documents, Saved Games, AppData), ~/.local/share and ~/.config."""
    wanted = _compact(game.get("name", ""))
    if len(wanted) < 3:
        return []
    found = []
    appid = game.get("steam_appid")
    if appid:
        for root in steam_roots():
            for remote in glob.glob(os.path.join(root, "userdata", "*", appid, "remote")):
                if os.path.isdir(remote) and os.listdir(remote):
                    found.append(remote)
    prefixes = [prefix_for(game)]
    if appid:
        prefixes = [os.path.join(lib, "steamapps", "compatdata", appid, "pfx") for lib in steam_library_dirs()]
    bases = []
    for prefix in prefixes:
        for user in glob.glob(os.path.join(prefix, "drive_c", "users", "*")):
            # Most likely first ("My Documents" is a link to Documents).
            for sub in ("Saved Games", "Documents", os.path.join("AppData", "Roaming"),
                        os.path.join("AppData", "LocalLow"), os.path.join("AppData", "Local")):
                bases.append(os.path.join(user, sub))
    if not IS_WINDOWS:
        bases += [os.path.expanduser("~/.local/share"), os.path.expanduser("~/.config")]
    for base in bases:
        if not os.path.isdir(base):
            continue
        base_depth = base.rstrip(os.sep).count(os.sep)
        for current, dirs, _files in os.walk(base):
            if current.count(os.sep) - base_depth >= max_depth:
                dirs[:] = []
            folder = _compact(os.path.basename(current))
            if current != base and (wanted in folder or (len(folder) >= 5 and folder in wanted)):
                dirs[:] = []
                inner = [os.path.join(current, d) for d in os.listdir(current)
                         if _compact(d) in SAVE_FOLDER_WORDS and os.path.isdir(os.path.join(current, d))]
                found.extend(inner or [current])
    unique = []
    for path in found:
        if path not in unique:
            unique.append(path)

    return unique


def format_play_time(seconds) -> str:
    """Format play time in a human‑readable form."""
    try:
        secs = int(float(seconds))
    except (TypeError, ValueError):
        return "Never played"
    if secs <= 0:
        return "Never played"
    minutes = secs // 60
    if minutes < 1:
        return "< 1 min"
    hours = minutes // 60
    mins = minutes % 60
    if hours > 0:
        if mins > 0:
            return f"{hours} h {mins} min"
        return f"{hours} h"
    return f"{minutes} min"
