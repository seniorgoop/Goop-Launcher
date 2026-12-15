"""The game library: the games Goop launches, saved in library.json, plus finding Steam and Epic games."""
import os
import struct
import json
import re
import shlex
import shutil
import subprocess
import uuid
import time
import tempfile
import glob

from goop_app.system import IS_WINDOWS
from goop_app.common import DATA_ROOT, _note_error, _parse_env_text

LIBRARY_FILE = os.path.join(DATA_ROOT, "library.json")
PREFIXES_DIR = os.path.expanduser("~/.local/share/GoopLauncher/prefixes")
RUN_WITH = ("Native", "Proton", "Wine", "Steam", "Epic", "GOG")
STORE_RUNS = ("Steam", "Epic", "GOG")  # games another launcher starts (no program path of their own)


def clean_name(name) -> str:
    """Drop the trademark signs stores put in titles ("Dark Souls™: Remastered")."""
    return re.sub(r"\s*[\u2122\u00ae\u00a9]", "", str(name)).strip()


def new_game(name, exe="", run_with=None) -> dict:
    """Create a new game dictionary with default values."""
    return {
        "id": uuid.uuid4().hex[:12],
        "name": clean_name(name),
        "exe": exe,
        "args": "",
        "run_with": run_with or guess_run_with(exe),
        "proton": "",
        "prefix": "",
        "env": "",
        "steam_appid": "",
        "epic_app": "",  # Epic games: the store's app name
        "epic_source": "",  # "epic" (Epic launcher, Windows), "eglv2" (its Linux version), "heroic" or "legendary"
        "gog_app": "",  # GOG games: the game ID
        "gog_source": "",  # "heroic", "galaxy" (GOG Galaxy, Windows) or "gogdl" (installed by Goop)
        "cover": "",
        "install_dir": "",  # Steam games: the game's folder (they have no program path)
        "mods_dir": "",
        "save_dir": "",
        "play_seconds": 0,
        "last_played": "",
        "added": time.time(),
        "favorite": False,
        "hidden": False,
    }


def store_name(game) -> str:
    """Name of the launcher that starts a Steam/Epic/GOG game, for messages."""
    if game.get("run_with") == "GOG":
        return {"galaxy": "GOG Galaxy", "gogdl": "gogdl"}.get(game.get("gog_source"), "Heroic")
    if game.get("run_with") != "Epic":
        return "Steam"
    return {"heroic": "Heroic", "legendary": "Legendary", "eglv2": "the Epic Games Launcher"}.get(game.get("epic_source"), "the Epic Games Launcher")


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
        game["name"] = clean_name(game["name"])
        games.append(game)
    return games


def filter_games(games, query="", show="All games", sort="Recently played") -> list:
    """Games to show in the Library grid, filtered and sorted."""
    # Normalize query
    query = query.strip().lower()

    # Filtering
    filtered = []
    for g in games:
        name = g.get("name", "")
        run_with = g.get("run_with", "")
        favorite = g.get("favorite", False)
        hidden = g.get("hidden", False)

        # Query match
        if query and query not in name.lower():
            continue

        # Show filter
        if show == "All games":
            if hidden:
                continue
        elif show == "Favorites":
            if hidden or not favorite:
                continue
        elif show in STORE_RUNS:
            if hidden or run_with != show:
                continue
        elif show == "itch.io":
            if hidden or not g.get("itch_cave"):
                continue
        elif show == "Other":
            if hidden or run_with in STORE_RUNS or g.get("itch_cave"):
                continue
        elif show == "Hidden":
            if not hidden:
                continue
        else:  # unknown show value
            if hidden:
                continue

        filtered.append(g)

    # Sorting (ISO dates sort as text; never-played "" ends up last)
    sorted_games = sorted(filtered, key=lambda g: g.get("name", "").casefold())
    if sort == "Play time":
        sorted_games.sort(key=total_play_seconds, reverse=True)
    elif sort == "Recently added":
        sorted_games.sort(key=lambda g: g.get("added", 0) or 0, reverse=True)
    elif sort != "Name":
        sorted_games.sort(key=last_played, reverse=True)

    # Favorites first (stable) unless show is Hidden
    if show != "Hidden":
        favs = [g for g in sorted_games if g.get("favorite", False)]
        others = [g for g in sorted_games if not g.get("favorite", False)]
        sorted_games = favs + others

    return sorted_games



def is_gta_vi(name) -> bool:
    """True for GTA VI (not GTA V or Vice City)."""
    return re.search(r"grand theft auto vi\b|\bgta vi\b", (name or "").lower()) is not None


def find_gta_steam_appid() -> str:
    """GTA VI's Steam app ID once it is installed through Steam, else ""."""
    return next((g["appid"] for g in scan_steam() if is_gta_vi(g["name"])), "")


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


def desktop_dir() -> str:
    """The user's desktop folder."""
    if IS_WINDOWS:
        base = os.environ.get("USERPROFILE") or os.path.expanduser("~")
        return os.path.join(base, "Desktop")
    else:
        try:
            result = subprocess.run(
                ["xdg-user-dir", "DESKTOP"],
                capture_output=True,
                text=True,
                timeout=5,
            )
            path = result.stdout.strip()
            home = os.path.expanduser("~")
            if path and path != home:
                return path
        except (OSError, subprocess.SubprocessError):
            pass
        return os.path.expanduser("~/Desktop")


def game_shortcut_paths(game) -> dict:
    """Where a game's desktop and app menu (Start menu) shortcuts go."""
    if IS_WINDOWS:
        name = re.sub(r'[<>:"/\\|?*]', "", game.get("name", ""))
        name = name.strip()
        if not name:
            name = "Game"
        filename = name + ".lnk"
        desktop = os.path.join(desktop_dir(), filename)
        appdata = os.environ.get("APPDATA") or os.path.expanduser("~\\AppData\\Roaming")
        menu = os.path.join(
            appdata,
            "Microsoft",
            "Windows",
            "Start Menu",
            "Programs",
            "Goop",
            filename,
        )
    else:
        filename = (
            "goop-"
            + safe_slug(game.get("name", ""))
            + "-"
            + game.get("id", "")[:6]
            + ".desktop"
        )
        desktop = os.path.join(desktop_dir(), filename)
        menu = os.path.join(
            os.path.expanduser("~/.local/share/applications"), filename
        )
    return {"desktop": desktop, "menu": menu}


def write_game_desktop_entry(path, game, python, script, workdir, icon) -> None:
    """Write a Linux .desktop file that starts the game through Goop."""
    def q(text):
        text = text.replace("\\", "\\\\").replace('"', '\\"').replace("`", "\\`").replace("$", "\\$")
        return '"' + text.replace("%", "%%") + '"'
    name = game.get("name", "").replace("\n", "").replace("\r", "")
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        f"Name={name}",
        f"Comment=Play {name} with Goop",
        f"Exec={q(python)}{' ' + q(script) if script else ''} --game {game.get('id', '')} --exit-on-close",
        f"Path={workdir}",
        f"Icon={icon}",
        "Terminal=false",
        "Categories=Game;",
    ]
    content = "\n".join(lines) + "\n"
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(content)
    os.chmod(path, 0o755)
    try:
        if os.path.dirname(path) == desktop_dir():
            subprocess.run(
                ["gio", "set", path, "metadata::trusted", "true"],
                capture_output=True,
                timeout=5,
            )
    except (OSError, subprocess.SubprocessError):
        pass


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


def epic_manifest_sources() -> list:
    """
    Return a list of (source, path) tuples pointing to Epic Games manifest locations.
    Only existing directories or files are included.
    """
    sources = []

    if IS_WINDOWS:
        program_data = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
        epic_folder = os.path.join(
            program_data,
            "Epic",
            "EpicGamesLauncher",
            "Data",
            "Manifests",
        )
        if os.path.isdir(epic_folder):
            sources.append(("epic", epic_folder))
        installed = os.path.expanduser(r"~\.config\legendary\installed.json")  # games Goop installed with Legendary
        if os.path.isfile(installed):
            sources.append(("legendary", installed))
    else:
        # Non‑Windows paths
        paths = [
            "~/.config/heroic/legendaryConfig/legendary/installed.json",
            "~/.var/app/com.heroicgameslauncher.hgl/config/heroic/legendaryConfig/legendary/installed.json",
            "~/.config/legendary/installed.json",
        ]
        for p in paths:
            expanded = os.path.expanduser(p)
            if os.path.isfile(expanded):
                # Determine source based on path
                if "heroic" in expanded:
                    source = "heroic"
                else:
                    source = "legendary"
                sources.append((source, expanded))

    return sources


def egl_linux_dirs() -> list:
    """
    Return a list of existing Epic Linux launcher data directories.
    On Windows, returns an empty list.
    """
    if IS_WINDOWS:
        return []
    dirs = [
        os.path.expanduser("~/.local/share/com.epicgames.eglv2"),
        os.path.expanduser("~/.var/app/com.epicgames.launcher/data/com.epicgames.eglv2"),
    ]
    return [d for d in dirs if os.path.isdir(d)]


def scan_egl_linux() -> list:
    """
    Scan Epic Linux launcher installations and return a sorted list of
    installation metadata dictionaries.
    """
    results_by_app = {}
    for base_dir in egl_linux_dirs():
        try:
            # Read installations.jsonl
            entries = {}
            install_file = os.path.join(base_dir, "installations.jsonl")
            if os.path.isfile(install_file):
                with open(install_file, "r", encoding="utf-8", errors="replace") as f:
                    for line in f:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            data = json.loads(line)
                        except Exception:
                            continue
                        if "installationId" not in data:
                            continue  # header line
                        inst_id = data["installationId"]
                        if data.get("deleted"):
                            entries.pop(inst_id, None)
                        else:
                            entries[inst_id] = data

            # Load titles
            titles = {}
            catalog_file = os.path.join(base_dir, "cache", "prod", "catalog-cache.json")
            try:
                with open(catalog_file, "r", encoding="utf-8", errors="replace") as f:
                    catalog = json.load(f)
                for item_id, v in catalog.get("items", {}).items():
                    if isinstance(v, dict):
                        item = v.get("item")
                        if isinstance(item, dict):
                            title = item.get("title")
                            if isinstance(title, str):
                                titles[item_id] = title
            except Exception:
                titles = {}

            # Build results
            for entry in entries.values():
                if not entry.get("version"):
                    continue
                if not entry.get("platform", "Windows"):
                    continue
                dir_path = entry.get("dir", "")
                if not os.path.isdir(dir_path):
                    continue
                ns = entry.get("namespace")
                item = entry.get("itemId")
                artifact = entry.get("artifactId")
                if not (ns and item and artifact):
                    continue
                app = f"{ns}:{item}:{artifact}"
                if app in results_by_app:
                    continue
                name = titles.get(item, artifact)
                results_by_app[app] = {
                    "app": app,
                    "name": name,
                    "install_dir": dir_path,
                    "source": "eglv2",
                    "artifact": artifact,
                }
        except Exception:
            continue

    return sorted(results_by_app.values(), key=lambda d: d["name"].lower())


def egl_linux_command(url) -> list | None:
    """
    Return the command to launch an Epic link on Linux, or None if not found.
    """
    # Check for flatpak
    if shutil.which("flatpak"):
        flatpak_dirs = [
            "/var/lib/flatpak/app/com.epicgames.launcher",
            os.path.expanduser("~/.local/share/flatpak/app/com.epicgames.launcher"),
        ]
        if any(os.path.isdir(d) for d in flatpak_dirs):
            return ["flatpak", "run", "com.epicgames.launcher", url]

    # Search for AppImage
    candidate_folders = (
        "~/Applications",
        "~/AppImages",
        "~/.local/bin",
        "~/Downloads",
        "~",
    )
    for folder in candidate_folders:
        try:
            base = os.path.expanduser(folder)
            for name in sorted(os.listdir(base)):
                lower = name.lower()
                if lower.startswith("epicgameslauncher") and lower.endswith(".appimage"):
                    path = os.path.join(base, name)
                    if os.access(path, os.X_OK):
                        return [path, url]
        except OSError:
            continue

    return None


def scan_epic() -> list:
    """
    Scan Epic Games and Heroic/Legendary manifest files for installed games.
    Returns a list of dictionaries with keys:
        app, name, install_dir, source
    The list is sorted alphabetically by the game name (case‑insensitive).
    """
    results = {g["app"]: g for g in scan_egl_linux()}
    artifacts = {g.pop("artifact") for g in results.values()}
    for source, path in epic_manifest_sources():
        try:
            if source == "epic":
                # Epic manifest files are *.item in the directory
                for file_path in glob.glob(os.path.join(path, "*.item")):
                    try:
                        with open(file_path, encoding="utf-8", errors="replace") as f:
                            data = json.load(f)
                    except Exception:
                        continue

                    if data.get("bIsIncompleteInstall"):
                        continue

                    app = data.get("AppName")
                    name = data.get("DisplayName")
                    folder = data.get("InstallLocation")
                    if not (app and name and folder):
                        continue

                    categories = data.get("AppCategories", ["games"])
                    if "games" not in categories:
                        continue

                    main_game = data.get("MainGameAppName")
                    if main_game and main_game != app:
                        continue

                    if not os.path.isdir(folder):
                        continue

                    if app not in results:
                        results[app] = {
                            "app": app,
                            "name": name,
                            "install_dir": folder,
                            "source": source,
                        }

            else:  # heroic or legendary
                try:
                    with open(path, encoding="utf-8", errors="replace") as f:
                        data = json.load(f)
                except Exception:
                    continue

                if not isinstance(data, dict):
                    continue

                for key, info in data.items():
                    try:
                        if info.get("is_dlc"):
                            continue

                        app = info.get("app_name") or key
                        name = info.get("title")
                        folder = info.get("install_path")

                        if not (app and name and folder):
                            continue

                        if not os.path.isdir(folder):
                            continue

                        if app not in results and app not in artifacts:
                            results[app] = {
                                "app": app,
                                "name": name,
                                "install_dir": folder,
                                "source": source,
                                "platform": info.get("platform") or "Windows",
                            }
                    except Exception:
                        continue
        except Exception:
            continue

    # Return sorted list by name (case‑insensitive)
    return sorted(results.values(), key=lambda d: d["name"].lower())


def scan_gog() -> list:
    """
    Scan for installed GOG games from Heroic and GOG Galaxy.

    Returns a list of dictionaries with keys:
        "app" (str): GOG game ID,
        "name" (str): game name,
        "install_dir" (str): installation directory,
        "source" (str): "heroic" or "galaxy",
        "cover_url" (str): cover image URL or empty string.
    The list is sorted by name case‑insensitively and contains one entry per app
    (the first found wins).
    """
    results = {}
    # Games Goop installed itself with gogdl (Library → Install games)
    from goop_app.stores import _gog_read_installed
    for entry in _gog_read_installed():
        app_name, install_path = entry.get("appName"), entry.get("install_path", "")
        if app_name and os.path.isdir(install_path):
            results[app_name] = {"app": app_name, "name": entry.get("title") or os.path.basename(install_path),
                                 "install_dir": install_path, "source": "gogdl",
                                 "cover_url": entry.get("cover_url", "")}
    # Heroic roots
    heroic_roots = [
        os.path.expanduser("~/.config/heroic"),
        os.path.expanduser("~/.var/app/com.heroicgameslauncher.hgl/config/heroic"),
    ]
    if IS_WINDOWS:
        heroic_roots.append(os.path.join(os.environ.get("APPDATA", ""), "heroic"))

    for root in heroic_roots:
        if not os.path.isdir(root):
            continue

        # Load library mapping
        lib_map = {}
        lib_files = [
            os.path.join(root, "store_cache", "gog_library.json"),
            os.path.join(root, "gog_store", "library.json"),
        ]
        for lib_file in lib_files:
            if not os.path.isfile(lib_file):
                continue
            try:
                with open(lib_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                for game in data.get("games", []):
                    app_name = game.get("app_name")
                    title = game.get("title")
                    url = game.get("art_square") or game.get("art_cover") or ""
                    if app_name and title:
                        lib_map[app_name] = (title, url if url.startswith("https://") else "")
                break  # use first existing file
            except Exception:
                continue

        # Load installed games
        installed_file = os.path.join(root, "gog_store", "installed.json")
        if not os.path.isfile(installed_file):
            continue
        try:
            with open(installed_file, "r", encoding="utf-8") as f:
                data = json.load(f)
            installed = data.get("installed", []) if isinstance(data, dict) else []
        except Exception:
            continue

        for entry in installed:
            if not isinstance(entry, dict):
                continue
            app_name = entry.get("appName")
            install_path = entry.get("install_path")
            is_dlc = entry.get("is_dlc", False)
            if not app_name or not install_path or is_dlc:
                continue
            if not os.path.isdir(install_path):
                continue
            if app_name in results:
                continue  # first found wins

            # Determine name
            name = None
            if app_name in lib_map:
                name = lib_map[app_name][0]
            else:
                info_file = os.path.join(install_path, f"goggame-{app_name}.info")
                if os.path.isfile(info_file):
                    try:
                        with open(info_file, "r", encoding="utf-8") as f:
                            info = json.load(f)
                        name = info.get("name")
                    except Exception:
                        pass
                if not name:
                    name = os.path.basename(install_path)

            cover_url = lib_map.get(app_name, ("", ""))[1] if app_name in lib_map else ""

            results[app_name] = {
                "app": app_name,
                "name": name,
                "install_dir": install_path,
                "source": "heroic",
                "cover_url": cover_url,
            }

    # GOG Galaxy (Windows only)
    if IS_WINDOWS:
        try:
            import winreg
        except Exception:
            winreg = None

        if winreg:
            for reg_path in [
                r"SOFTWARE\WOW6432Node\GOG.com\Games",
                r"SOFTWARE\GOG.com\Games",
            ]:
                try:
                    key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, reg_path)
                except Exception:
                    continue
                idx = 0
                while True:
                    try:
                        subkey_name = winreg.EnumKey(key, idx)
                        subkey = winreg.OpenKey(key, subkey_name)
                        try:
                            game_id, _ = winreg.QueryValueEx(subkey, "gameID")
                        except FileNotFoundError:
                            game_id = subkey_name
                        try:
                            game_name, _ = winreg.QueryValueEx(subkey, "gameName")
                        except FileNotFoundError:
                            game_name = None
                        try:
                            path, _ = winreg.QueryValueEx(subkey, "path")
                        except FileNotFoundError:
                            path = None
                        try:
                            depends_on, _ = winreg.QueryValueEx(subkey, "dependsOn")
                        except FileNotFoundError:
                            depends_on = None
                        if not path or not os.path.isdir(path):
                            idx += 1
                            continue
                        if depends_on:
                            idx += 1
                            continue
                        if not game_name:
                            game_name = os.path.basename(path)
                        if game_id in results:
                            idx += 1
                            continue
                        results[game_id] = {
                            "app": game_id,
                            "name": game_name,
                            "install_dir": path,
                            "source": "galaxy",
                            "cover_url": "",
                        }
                    except OSError:
                        break
                    idx += 1

    # Return sorted list
    return sorted(results.values(), key=lambda e: e["name"].lower())


def scan_itch() -> list:
    """
    Scan the itch.io app's butler database for installed games and return a list of
    dictionaries containing information about each game. The list is sorted
    alphabetically by game name (case-insensitive).
    """
    db_paths = []
    if IS_WINDOWS:
        db_paths.append(
            os.path.join(os.environ.get("APPDATA", ""), "itch", "db", "butler.db")
        )
    else:
        db_paths.extend(
            [
                os.path.expanduser("~/.config/itch/db/butler.db"),
                os.path.expanduser("~/.var/app/io.itch.itch/config/itch/db/butler.db"),
            ]
        )

    results = []

    for db_path in db_paths:
        if not os.path.isfile(db_path):
            continue

        try:
            with tempfile.TemporaryDirectory() as tmpdir:
                # Copy the main database file
                shutil.copy2(db_path, os.path.join(tmpdir, "butler.db"))

                # Copy WAL and SHM files if they exist
                for suffix in ("-wal", "-shm"):
                    wal_path = db_path + suffix
                    if os.path.isfile(wal_path):
                        shutil.copy2(wal_path, os.path.join(tmpdir, "butler.db" + suffix))

                import sqlite3

                conn = sqlite3.connect(os.path.join(tmpdir, "butler.db"))
                cursor = conn.cursor()
                cursor.execute(
                    """
                    SELECT c.id, c.verdict, c.install_folder_name, c.custom_install_folder,
                           l.path, g.title, g.cover_url, g.still_cover_url, g.classification
                    FROM caves c
                    LEFT JOIN games g ON g.id = c.game_id
                    LEFT JOIN install_locations l ON l.id = c.install_location_id
                    """
                )

                for row in cursor.fetchall():
                    cave_id = row[0]
                    verdict_text = row[1]
                    install_folder_name = row[2]
                    custom_install_folder = row[3]
                    location_path = row[4]
                    title = row[5]
                    cover_url = row[6]
                    still_cover_url = row[7]
                    classification = row[8]

                    # Skip non-game classifications
                    if classification and classification.lower() != "game":
                        continue

                    # Parse verdict JSON
                    try:
                        verdict = json.loads(verdict_text) if verdict_text else {}
                    except Exception:
                        verdict = {}

                    base_path = verdict.get("basePath")
                    install_folder = (
                        base_path
                        if base_path
                        else custom_install_folder
                        if custom_install_folder
                        else os.path.join(location_path or "", "apps", install_folder_name or "")
                    )

                    if not os.path.isdir(install_folder):
                        continue

                    candidates = verdict.get("candidates", [])
                    preferred_flavors = (
                        ["windows", "windows-script"] if IS_WINDOWS else ["linux", "script", "windows"]
                    )
                    chosen_candidate = None
                    for flavor in preferred_flavors:
                        chosen_candidate = next((c for c in candidates if c.get("flavor") == flavor), None)
                        if chosen_candidate:
                            break

                    if not chosen_candidate or any(r["cave"] == cave_id for r in results):
                        continue

                    exe_path = os.path.join(install_folder, chosen_candidate.get("path", ""))
                    if not os.path.isfile(exe_path):
                        continue

                    name = title if title else os.path.basename(install_folder)
                    cover = cover_url or still_cover_url or ""

                    results.append(
                        {
                            "cave": cave_id,
                            "name": name,
                            "install_dir": install_folder,
                            "exe": exe_path,
                            "cover_url": cover,
                        }
                    )
                conn.close()
        except Exception:
            # Skip this database if any error occurs
            continue

    return sorted(results, key=lambda d: d["name"].casefold())


def epic_cover_urls() -> dict:
    """
    Map Epic ids to a tall cover image URL.
    """
    result = {}

    # Helper to pick the first suitable key image
    def _pick_key_image(images):
        priority = [
            "DieselGameBoxTall",
            "DieselStoreFrontTall",
            "DieselGameBox",
            "Thumbnail",
            "OfferImageTall",
        ]
        for p in priority:
            for img in images:
                if img.get("type") == p:
                    url = img.get("url")
                    if url and url.startswith("https://"):
                        return url
        return ""

    # 1. egl_linux_dirs() sources
    for base in egl_linux_dirs():
        try:
            path = os.path.join(base, "cache", "prod", "catalog-cache.json")
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            items = data.get("items", {})
            for item_id, item in items.items():
                if item_id in result:
                    continue
                key_images = item.get("item", {}).get("keyImages", [])
                url = _pick_key_image(key_images)
                if url:
                    result[item_id] = url
        except Exception:
            pass

    # 2. Heroic store cache
    heroic_paths = [
        "~/.config/heroic/store_cache/legendary_library.json",
        "~/.var/app/com.heroicgameslauncher.hgl/config/heroic/store_cache/legendary_library.json",
    ]
    for p in heroic_paths:
        try:
            path = os.path.expanduser(p)
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for entry in data.get("library", []):
                app_name = entry.get("app_name")
                if not app_name or app_name in result:
                    continue
                url = entry.get("art_square") or entry.get("art_cover")
                if url and url.startswith("https://"):
                    result[app_name] = url
        except Exception:
            pass

    # 3. Legendary metadata
    legendary_dirs = [
        "~/.config/legendary/metadata",
        "~/.config/heroic/legendaryConfig/legendary/metadata",
        "~/.var/app/com.heroicgameslauncher.hgl/config/heroic/legendaryConfig/legendary/metadata",
    ]
    for d in legendary_dirs:
        try:
            pattern = os.path.expanduser(os.path.join(d, "*.json"))
            for file_path in glob.glob(pattern):
                with open(file_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                app_name = data.get("app_name")
                if not app_name or app_name in result:
                    continue
                key_images = data.get("metadata", {}).get("keyImages", [])
                url = _pick_key_image(key_images)
                if url:
                    result[app_name] = url
        except Exception:
            pass

    # 4. Windows catcache.bin
    if IS_WINDOWS:
        try:
            program_data = os.environ.get("PROGRAMDATA", r"C:\ProgramData")
            cat_path = os.path.join(
                program_data,
                "Epic",
                "EpicGamesLauncher",
                "Data",
                "Catalog",
                "catcache.bin",
            )
            with open(cat_path, "rb") as f:
                raw = f.read()
            import base64

            decoded = base64.b64decode(raw)
            entries = json.loads(decoded.decode("utf-8"))
            for entry in entries:
                item_id = entry.get("id")
                if item_id and item_id not in result:
                    key_images = entry.get("keyImages", [])
                    url = _pick_key_image(key_images)
                    if url:
                        result[item_id] = url
                for release in entry.get("releaseInfo", []):
                    app_id = release.get("appId")
                    if app_id and app_id not in result:
                        key_images = entry.get("keyImages", [])
                        url = _pick_key_image(key_images)
                        if url:
                            result[app_id] = url
        except Exception:
            pass

    return result


_COVER_FAILED = {}  # url -> time of the last failed download (tried again after an hour)


def download_cover(url, name) -> str:
    """
    Save the image to os.path.join(DATA_ROOT, "covers", name + ext).
    """
    if not url.startswith("https://"):
        return ""

    ext = ".png" if url.lower().split("?")[0].endswith(".png") else ".jpg"
    covers_dir = os.path.join(DATA_ROOT, "covers")
    dest_path = os.path.join(covers_dir, name + ext)

    if os.path.exists(dest_path) and os.path.getsize(dest_path) > 0:
        return dest_path

    if time.time() - _COVER_FAILED.get(url, 0) < 3600:
        return ""
    temp_path = dest_path + ".part"
    try:
        os.makedirs(covers_dir, exist_ok=True)
        import urllib.request

        req = urllib.request.Request(
            url, headers={"User-Agent": "GoopLauncher"}
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = resp.read(15 * 1024 * 1024)  # 15 MB limit
        with open(temp_path, "wb") as f:
            f.write(data)
        os.replace(temp_path, dest_path)
        return dest_path
    except Exception:
        _COVER_FAILED[url] = time.time()
        if os.path.exists(temp_path):
            try:
                os.remove(temp_path)
            except Exception:
                pass
        return ""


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


def find_cover_online(name) -> str:
    """
    Search the Steam store for a game by name and download its cover image.
    Returns the local file path or an empty string on failure.
    """
    import urllib.parse

    query = urllib.parse.quote(name)
    url = f"https://store.steampowered.com/api/storesearch/?term={query}&cc=us&l=english"
    try:
        import urllib.request
        req = urllib.request.Request(url, headers={"User-Agent": "GoopLauncher"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = resp.read()
        result = json.loads(data.decode("utf-8"))
        items = result.get("items", [])
        if not items:
            return ""
        # Prefer exact match (case-insensitive)
        item = next((i for i in items if i.get("name", "").lower() == name.lower()), items[0])
        appid = item.get("id")
        if not appid:
            return ""
        urls = [
            f"https://shared.akamai.steamstatic.com/store_item_assets/steam/apps/{appid}/library_600x900.jpg",
            f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/library_600x900.jpg",
        ]
        for cover_url in urls:
            path = download_cover(cover_url, f"steam_{appid}_600x900")
            if path:
                return path
        return ""
    except Exception:
        return ""


def import_cover(src, game_id) -> str:
    """
    Copy a user-selected image into DATA_ROOT/covers as custom_<game_id><ext>.
    Only .png, .jpg, .jpeg, .webp, .gif, .bmp are allowed.
    Returns the new file path or an empty string on failure.
    """
    if not os.path.isfile(src):
        return ""
    ext = os.path.splitext(src)[1].lower()
    allowed_exts = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".bmp"}
    if ext not in allowed_exts:
        return ""
    covers_dir = os.path.join(DATA_ROOT, "covers")
    os.makedirs(covers_dir, exist_ok=True)
    # Remove older custom files for this game_id
    for old_ext in allowed_exts:
        old_path = os.path.join(covers_dir, f"custom_{game_id}{old_ext}")
        if os.path.exists(old_path):
            try:
                os.remove(old_path)
            except Exception:
                pass
    dest = os.path.join(covers_dir, f"custom_{game_id}{ext}")
    try:
        shutil.copyfile(src, dest)
        return dest
    except Exception:
        return ""


def _binary_vdf(b, i, keys=None):
    """Parse binary VDF starting at index i, optionally using a string table."""
    d = {}
    while True:
        t = b[i]
        i += 1
        if t == 8:
            return d, i
        if keys is not None:
            k = keys[struct.unpack_from("<I", b, i)[0]]
            i += 4
        else:
            e = b.index(0, i)
            k = b[i:e].decode("utf-8", "replace")
            i = e + 1
        if t == 0:
            v, i = _binary_vdf(b, i, keys)
        elif t == 1:
            e = b.index(0, i)
            v = b[i:e].decode("utf-8", "replace")
            i = e + 1
        elif t in (2, 4, 6):
            v = struct.unpack_from("<i", b, i)[0]
            i += 4
        elif t == 3:
            v = struct.unpack_from("<f", b, i)[0]
            i += 4
        elif t in (7, 10):
            v = struct.unpack_from("<Q", b, i)[0]
            i += 8
        else:
            raise ValueError(t)
        d[k] = v

def _steam_package_apps(path):
    """Return set of appids from packageinfo.vdf in the given Steam root."""
    p = os.path.join(path, "appcache", "packageinfo.vdf")
    try:
        with open(p, "rb") as f:
            b = f.read()
    except Exception:
        return set()
    magic, _ = struct.unpack_from("<II", b, 0)
    i = 8
    apps = set()
    while True:
        pid = struct.unpack_from("<I", b, i)[0]
        i += 4
        if pid == 0xFFFFFFFF:
            break
        i += 20 + 4 + (8 if magic & 0xff >= 0x28 else 0)
        d, i = _binary_vdf(b, i)
        for p in d.values():
            for a in (p.get("appids") or {}).values():
                apps.add(a)
    return apps

def _steam_app_info(path):
    """Return dict mapping appid to (type, name) from appinfo.vdf in the given Steam root."""
    p = os.path.join(path, "appcache", "appinfo.vdf")
    try:
        with open(p, "rb") as f:
            b = f.read()
    except Exception:
        return {}
    magic, _, off = struct.unpack_from("<IIQ", b, 0)
    cnt = struct.unpack_from("<I", b, off)[0]
    keys = b[off + 4:].split(b"\0")[:cnt]
    keys = [k.decode("utf-8", "replace") for k in keys]
    i = 16
    info = {}
    while True:
        aid = struct.unpack_from("<I", b, i)[0]
        if aid == 0:
            break
        size = struct.unpack_from("<I", b, i + 4)[0]
        start = i + 8
        i = start + size
        try:
            d, _ = _binary_vdf(b, start + 4 + 4 + 8 + 20 + 4 + 20, keys)
        except Exception:
            continue
        c = d.get("appinfo", d).get("common", {})
        info[aid] = (c.get("type"), c.get("name"))
    return info

def steam_achievements(appid):
    """Return list of achievements for given appid."""
    try:
        # find schema file
        schema_path = None
        for root in steam_roots():
            path = os.path.join(root, "appcache", "stats", f"UserGameStatsSchema_{appid}.bin")
            if os.path.isfile(path):
                schema_path = path
                break
        if not schema_path:
            return None
        with open(schema_path, "rb") as f:
            b = f.read()
        schema_dict, _ = _binary_vdf(b, 0)
        appid_str = str(appid)
        if appid_str not in schema_dict:
            return None
        stats_dict = schema_dict[appid_str]["stats"]
        # find user file
        user_file = None
        user_data = {}
        user_times = {}
        for root in steam_roots():
            dirpath = os.path.join(root, "appcache", "stats")
            if not os.path.isdir(dirpath):
                continue
            pattern = os.path.join(dirpath, f"UserGameStats_*_{appid}.bin")
            files = glob.glob(pattern)
            if files:
                files.sort(key=os.path.getmtime, reverse=True)
                user_file = files[0]
                break
        if user_file:
            with open(user_file, "rb") as f:
                b = f.read()
            user_dict, _ = _binary_vdf(b, 0)
            cache = user_dict.get("cache", {})
            for statid, statdata in cache.items():
                if not isinstance(statdata, dict):
                    continue
                data = statdata.get("data", 0)
                times = statdata.get("AchievementTimes", {})
                user_data[statid] = data
                user_times[statid] = times
        # build achievements list
        achievements = []
        for statid, stat in stats_dict.items():
            bits = stat.get("bits")
            if not bits:
                continue
            for bit, bitinfo in bits.items():
                api_name = bitinfo.get("name", "")
                display = bitinfo.get("display", {})
                # name
                name_val = display.get("name")
                if isinstance(name_val, dict):
                    name = name_val.get("english")
                    if not name:
                        for v in name_val.values():
                            if isinstance(v, str) and v != "token":
                                name = v
                                break
                    if not name:
                        name = api_name
                elif isinstance(name_val, str):
                    name = name_val
                else:
                    name = api_name
                # desc
                desc_val = display.get("desc")
                if isinstance(desc_val, dict):
                    desc = desc_val.get("english")
                    if not desc:
                        for v in desc_val.values():
                            if isinstance(v, str) and v != "token":
                                desc = v
                                break
                    if not desc:
                        desc = ""
                elif isinstance(desc_val, str):
                    desc = desc_val
                else:
                    desc = ""
                # hidden
                hidden_val = display.get("hidden", 0)
                try:
                    hidden = bool(int(hidden_val))
                except Exception:
                    hidden = False
                # icons
                icon = display.get("icon", "")
                icon_gray = display.get("icon_gray", "")
                icon_url = f"https://cdn.cloudflare.steamstatic.com/steamcommunity/public/images/apps/{appid}/{icon}" if icon else ""
                icon_gray_url = f"https://cdn.cloudflare.steamstatic.com/steamcommunity/public/images/apps/{appid}/{icon_gray}" if icon_gray else ""
                # unlocked
                data = user_data.get(statid, 0)
                times = user_times.get(statid, {})
                bit_int = int(bit)
                unlocked = ((data >> bit_int) & 1) == 1 or str(bit_int) in times
                when = times.get(str(bit_int), 0)
                achievements.append((int(statid), bit_int, {
                    "id": api_name,
                    "name": name,
                    "desc": desc,
                    "hidden": hidden,
                    "icon": icon_url,
                    "icon_gray": icon_gray_url,
                    "unlocked": unlocked,
                    "time": when
                }))
        # sort by statid then bit
        achievements.sort(key=lambda x: (x[0], x[1]))
        return [a[2] for a in achievements]
    except Exception:
        return None


def steam_owned():
    """Return list of owned game apps not installed, sorted by name."""
    try:
        for root in steam_roots():
            pkg_path = os.path.join(root, "appcache", "packageinfo.vdf")
            app_path = os.path.join(root, "appcache", "appinfo.vdf")
            if not (os.path.isfile(pkg_path) and os.path.isfile(app_path)):
                continue
            package_apps = _steam_package_apps(root)
            app_info = _steam_app_info(root)
            installed = {int(d["appid"]) for d in scan_steam()}
            result = []
            for aid in package_apps:
                if aid in app_info:
                    typ, name = app_info[aid]
                    if str(typ).lower() == "game" and name and aid not in installed:
                        result.append({"app": str(aid), "name": clean_name(name)})
            result.sort(key=lambda x: x["name"].casefold())
            return result
        return []
    except Exception:
        return []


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


def gog_command(game) -> tuple:
    """
    Build a command to launch a GOG game.

    Parameters
    ----------
    game : dict
        Must contain keys:
        - "gog_app" : GOG game ID (string)
        - "gog_source" : "heroic" or "galaxy" (empty string defaults to "galaxy" on Windows, otherwise "heroic")
        - "install_dir" : installation directory of the game

    Returns
    -------
    tuple
        (command_list, error_str_or_None)
        On success command_list is a list of arguments to run, error_str_or_None is None.
        On failure command_list is empty and error_str_or_None contains an error message.
    """
    app = game.get("gog_app")
    if not app:
        return ([], "This GOG game has no game ID.")

    source = game.get("gog_source") or ("galaxy" if IS_WINDOWS else "heroic")
    install_dir = game.get("install_dir", "")

    if source == "heroic":
        from urllib.parse import quote
        url = f"heroic://launch?appName={quote(app)}&runner=gog"
        if IS_WINDOWS:
            command = ["rundll32", "url.dll,FileProtocolHandler", url]
        else:
            command = ["xdg-open", url]
        return (command, None)

    # source == "galaxy"
    client_path = None
    try:
        import winreg
        try:
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\WOW6432Node\GOG.com\GalaxyClient\paths",
            )
            client_dir, _ = winreg.QueryValueEx(key, "client")
            winreg.CloseKey(key)
            candidate = os.path.join(client_dir, "GalaxyClient.exe")
            if os.path.isfile(candidate):
                client_path = candidate
        except Exception:
            pass
    except ImportError:
        pass

    if not client_path:
        for env_var in ("ProgramFiles(x86)", "ProgramFiles"):
            base = os.environ.get(env_var, r"C:\Program Files")
            candidate = os.path.join(base, "GOG Galaxy", "GalaxyClient.exe")
            if os.path.isfile(candidate):
                client_path = candidate
                break

    if not client_path:
        return (
            [],
            "Goop couldn't find GOG Galaxy. Install it, or start the game from its folder.",
        )

    command = [
        client_path,
        "/command=runGame",
        f"/gameId={app}",
        f"/path={install_dir}",
    ]
    return (command, None)


def build_command(game, umu=None, wine=None):
    """Return (command, env_updates, cwd, error) for launching a game."""
    command, env, cwd, error = _build_command(game, umu, wine)
    if command and not IS_WINDOWS and "WINEPREFIX" in env and bepinex_installed(game):
        # BepInEx (Thunderstore mods) loads through winhttp.dll, which Wine/Proton only use when told to.
        overrides = env.get("WINEDLLOVERRIDES", "")
        if "winhttp" not in overrides:
            env["WINEDLLOVERRIDES"] = ";".join(filter(None, [overrides, "winhttp=n,b"]))
    return command, env, cwd, error


def bepinex_installed(game) -> bool:
    folder = game.get("install_dir") or (os.path.dirname(game["exe"]) if game.get("exe") else "")
    return bool(folder) and os.path.isfile(os.path.join(folder, "winhttp.dll")) and os.path.isdir(os.path.join(folder, "BepInEx"))


def _build_command(game, umu=None, wine=None):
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

    if run_with == "Epic":
        app = game.get("epic_app")
        if not app:
            return [], {}, None, "This Epic game has no app name."
        source = game.get("epic_source") or ("epic" if IS_WINDOWS else "heroic")
        if source == "eglv2":
            from urllib.parse import quote
            url = f"com.epicgames.launcher://apps/{quote(app, safe=':')}?action=launch"
            command = egl_linux_command(url)
            if not command:
                return [], {}, None, ("Goop couldn't find the Epic Games Launcher. Install it from Flathub, "
                                      "or put its AppImage in ~/Applications.")
        elif source == "legendary":
            from goop_app.stores import legendary_path
            legendary = legendary_path()
            if legendary:
                command = [legendary, "launch", app]
                if not IS_WINDOWS and game.get("epic_platform", "Windows") == "Windows" and umu:
                    # Run the Windows game through Proton (umu) in Goop's own prefix for it.
                    command += ["--no-wine", "--wrapper", shlex.quote(umu)]
                    user_env.setdefault("WINEPREFIX", prefix_for(game))
                    user_env.setdefault("GAMEID", "umu-default")
                    if game.get("proton"):
                        user_env.setdefault("PROTONPATH", game["proton"])
            else:
                return [], {}, None, ("Legendary isn't installed (it started this Epic game before). "
                                       "Get it under Settings → Logins → Epic & GOG logins.")
        elif source == "heroic":
            from urllib.parse import quote
            url = f"heroic://launch?appName={quote(app)}&runner=legendary"
            if IS_WINDOWS:
                command = ["rundll32", "url.dll,FileProtocolHandler", url]
            else:
                command = ["xdg-open", url]
        else:
            from urllib.parse import quote
            url = f"com.epicgames.launcher://apps/{quote(app)}?action=launch&silent=true"
            if IS_WINDOWS:
                command = ["rundll32", "url.dll,FileProtocolHandler", url]
            else:
                command = ["xdg-open", url]
        return command, user_env, None, None

    if run_with == "GOG" and game.get("gog_source") == "gogdl":
        from goop_app.stores import GOG_AUTH, gogdl_path
        gogdl = gogdl_path()
        if not gogdl:
            return [], {}, None, ("gogdl isn't installed (it started this GOG game before). "
                                  "Get it under Settings → Logins → Epic & GOG logins.")
        command = [gogdl, "--auth-config-path", GOG_AUTH, "launch", game.get("install_dir", ""),
                   game.get("gog_app", ""), "--platform", "windows"]
        if not IS_WINDOWS:
            if not umu:
                return [], {}, None, "This Windows game needs umu-run (Proton) on Linux. Install umu-launcher."
            # Run the Windows game through Proton (umu) in Goop's own prefix for it.
            command += ["--no-wine", "--wrapper", shlex.quote(umu)]
            user_env.setdefault("WINEPREFIX", prefix_for(game))
            user_env.setdefault("GAMEID", "umu-default")
            if game.get("proton"):
                user_env.setdefault("PROTONPATH", game["proton"])
        return command, user_env, None, None

    if run_with == "GOG":
        command, error = gog_command(game)
        return command, (user_env if command else {}), None, error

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


def store_play_times():
    """Read play times from Steam and Heroic launchers."""
    times = {}
    # Helper for case‑insensitive key lookup
    def _ci_get(d, key):
        for k, v in d.items():
            if k.lower() == key.lower():
                return v
        raise KeyError(key)

    def _merge(key, seconds, epoch):  # several Steam users or Heroic folders: most time, latest date
        old_sec, old_epoch = times.get(key, (0, 0.0))
        times[key] = (max(old_sec, seconds), max(old_epoch, epoch))

    # Steam
    for root in steam_roots():
        pattern = os.path.join(root, "userdata", "*", "config", "localconfig.vdf")
        for path in glob.glob(pattern):
            try:
                d = _read_vdf(path)
                apps = _ci_get(_ci_get(_ci_get(_ci_get(d, "UserLocalConfigStore"),
                                                "Software"),
                                       "Valve"),
                               "Steam")["apps"]
                for appid, data in apps.items():
                    if not isinstance(data, dict):
                        continue
                    try:
                        play_min = int(next((v for k, v in data.items() if k.lower() == "playtime"), 0) or 0)
                        epoch = float(next((v for k, v in data.items() if k.lower() == "lastplayed"), 0) or 0)
                    except (ValueError, TypeError):
                        continue
                    if play_min == 0 and epoch == 0:
                        continue
                    seconds = play_min * 60
                    key = ("steam", str(appid))
                    _merge(key, seconds, epoch)
            except (OSError, ValueError, TypeError, KeyError, AttributeError):
                _note_error()
                continue

    # Heroic
    heroic_paths = []
    if IS_WINDOWS:
        heroic_paths.append(os.path.join(os.environ.get("APPDATA", ""), "heroic", "store", "timestamp.json"))
    else:
        heroic_paths.append(os.path.expanduser("~/.config/heroic/store/timestamp.json"))
        heroic_paths.append(os.path.expanduser("~/.var/app/com.heroicgameslauncher.hgl/config/heroic/store/timestamp.json"))
    for path in heroic_paths:
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
            for app_name, info in data.items():
                try:
                    last_played = info.get("lastPlayed")
                    if not last_played:
                        continue
                    from datetime import datetime
                    epoch = datetime.fromisoformat(last_played.replace("Z", "+00:00")).timestamp()
                    minutes = int(info.get("totalPlayed") or 0)
                    if minutes == 0 and epoch == 0:
                        continue
                    seconds = minutes * 60
                    key = ("heroic", app_name)
                    _merge(key, seconds, epoch)
                except (ValueError, TypeError, KeyError, AttributeError):
                    _note_error()
                    continue
        except (OSError, ValueError, TypeError, KeyError, AttributeError):
            _note_error()
            continue

    return times

def apply_store_play_times(games, times):
    """Apply stored play times to a list of game dicts."""
    from datetime import datetime
    changed = False
    for game in games:
        key = None
        if game.get("steam_appid"):
            key = ("steam", str(game["steam_appid"]))
        elif game.get("epic_app"):
            epic = game["epic_app"]
            for k in (("heroic", epic), ("heroic", epic.rsplit(":", 1)[-1])):
                if k in times:
                    key = k
                    break
        elif game.get("gog_app"):
            key = ("heroic", game["gog_app"])
        if key and key in times:
            seconds, epoch = times[key]
            new_seconds = int(seconds)
            new_last = datetime.fromtimestamp(epoch).isoformat(timespec="seconds") if epoch else ""
            if game.get("store_play_seconds") != new_seconds or game.get("store_last_played") != new_last:
                game["store_play_seconds"] = new_seconds
                game["store_last_played"] = new_last
                changed = True
        else:
            if "store_play_seconds" in game or "store_last_played" in game:
                game.pop("store_play_seconds", None)
                game.pop("store_last_played", None)
                changed = True
    return changed

def total_play_seconds(game):
    """Return the maximum of play_seconds and store_play_seconds."""
    return max(int(game.get("play_seconds") or 0), int(game.get("store_play_seconds") or 0))

def last_played(game):
    """Return the later of last_played and store_last_played."""
    return max(game.get("last_played") or "", game.get("store_last_played") or "")


def add_play_time(game, start_ts, end_ts):
    """Add play time between start_ts and end_ts to game."""
    if end_ts <= start_ts:
        return
    import datetime
    delta_seconds = int(end_ts - start_ts)
    game['play_seconds'] = (game.get('play_seconds') or 0) + delta_seconds
    play_days = game.get('play_days')
    if not isinstance(play_days, dict):
        play_days = {}
        game['play_days'] = play_days
    start_dt = datetime.datetime.fromtimestamp(start_ts)
    end_dt = datetime.datetime.fromtimestamp(end_ts)
    while start_dt < end_dt:
        next_midnight = datetime.datetime.combine(
            start_dt.date() + datetime.timedelta(days=1),
            datetime.time.min
        )
        if next_midnight > end_dt:
            next_midnight = end_dt
        seconds = int((next_midnight - start_dt).total_seconds())
        day_key = start_dt.date().isoformat()
        play_days[day_key] = play_days.get(day_key, 0) + seconds
        start_dt = next_midnight
    cutoff_date = (end_dt - datetime.timedelta(days=400)).date()
    for key in list(play_days.keys()):
        try:
            key_date = datetime.date.fromisoformat(key)
            if key_date < cutoff_date:
                del play_days[key]
        except Exception:
            del play_days[key]


def play_time_days(game, days, today=None):
    """Return list of (date, seconds) for the last `days` days ending today."""
    import datetime
    if today is None:
        today = datetime.date.today()
    if days <= 0:
        return []
    play_days = game.get('play_days')
    if not isinstance(play_days, dict):
        play_days = {}
    start_date = today - datetime.timedelta(days=days - 1)
    result = []
    for i in range(days):
        current_date = start_date + datetime.timedelta(days=i)
        key = current_date.isoformat()
        seconds = play_days.get(key, 0)
        if not isinstance(seconds, int):
            seconds = 0
        result.append((current_date, seconds))
    return result
