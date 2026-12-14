import contextlib
import json
import os
import re
import shutil
import stat
import subprocess
import threading
import time
import urllib.error
import urllib.request

from goop_app import github_auth, login_files, vault
from goop_app.common import DATA_ROOT, RUNNERS_DIR
from goop_app.system import IS_WINDOWS, new_group_kwargs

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
    names = ["legendary_windows_x64.exe", "legendary.exe"] if IS_WINDOWS else ["legendary_linux_x64", "legendary"]
    return _get_tool(LEGENDARY_API, names, "legendary", "Legendary", progress, cancelled)


def _get_tool(api, exe_name, tool, label, progress=None, cancelled=None) -> str:
    """Download a GitHub release asset (first of exe_name found) into RUNNERS_DIR as tool(.exe)."""
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
    }
    try:
        with github_auth.open_api(api, headers, 20) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, OSError, ValueError):
        raise RuntimeError(
            f"Could not reach GitHub to download {label}. Check your internet connection."
        )

    assets = data.get("assets", [])
    by_name = {a.get("name"): a for a in assets}
    asset = next((by_name[n] for n in exe_name if n in by_name), None)
    if not asset:
        raise RuntimeError(f"GitHub has no {label} download for this system.")

    url = asset.get("browser_download_url")
    if not url:
        raise RuntimeError("GitHub asset missing download URL.")

    target = os.path.join(RUNNERS_DIR, tool + (".exe" if IS_WINDOWS else ""))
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
            f"Could not reach GitHub to download {label}. Check your internet connection."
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
    with login_files.epic_config() as env:  # the Epic login is only on disk while Legendary runs
        return subprocess.run(
            [path] + args,
            capture_output=True,
            text=True,
            timeout=timeout,
            env={**os.environ, **env},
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
    vault.delete("epic")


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
    with login_files.epic_config() as env:
        _epic_install(path, app, base_path, env, progress, cancelled)


def _epic_install(path, app, base_path, env, progress, cancelled, args=None) -> None:
    proc = subprocess.Popen(
        [path] + (args or ["-y", "install", app, "--base-path", base_path]),
        env={**os.environ, **env},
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


def epic_updates():
    """
    Return a dictionary mapping Epic app names to the latest available version,
    or None when the check couldn't run (offline, Legendary failed).
    """
    try:
        result = _run(["list-installed", "--check-updates"], timeout=120)
    except (RuntimeError, OSError, subprocess.TimeoutExpired):
        return None
    if result.returncode != 0:
        return None
    updates = {}
    lines = result.stdout.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        m = re.match(r'\s*\*\s+.*\(App name:\s*([^\s|]+)', line)
        if m:
            app_name = m.group(1)
            if i + 1 < len(lines):
                next_line = lines[i + 1]
                m2 = re.search(r'Latest:\s*([^\s,]+)', next_line)
                if m2:
                    latest = m2.group(1)
                    updates[app_name] = latest
            i += 1
        i += 1
    return updates

def epic_update(app, progress=None, cancelled=None):
    """
    Update the specified Epic game using Legendary.
    """
    path = legendary_path()
    if not path:
        raise RuntimeError("Legendary isn't installed.")
    with login_files.epic_config() as env:
        _epic_install(path, app, None, env, progress, cancelled, args=["-y", "update", app])


def epic_uninstall(app) -> None:
    """Uninstall an Epic game using Legendary."""
    result = _run(["-y", "uninstall", app], timeout=600)
    if result.returncode != 0:
        err = result.stderr.strip().splitlines()[-1] if result.stderr else "unknown error"
        raise RuntimeError(f"Legendary couldn't uninstall it: {err}")


GOGDL_API = "https://api.github.com/repos/Heroic-Games-Launcher/heroic-gogdl/releases/latest"
GOG_LOGIN_URL = "https://auth.gog.com/auth?client_id=46899977096215655&redirect_uri=https%3A%2F%2Fembed.gog.com%2Fon_login_success%3Forigin%3Dclient&response_type=code&layout=client2"
GOG_DIR = os.path.join(DATA_ROOT, "gog")
GOG_AUTH = os.path.join(GOG_DIR, "auth.json")
GOG_INSTALLED = os.path.join(GOG_DIR, "installed.json")


def gogdl_path() -> str:
    path = shutil.which("gogdl")
    if path:
        return path
    if IS_WINDOWS:
        path = os.path.join(RUNNERS_DIR, "gogdl.exe")
        if os.path.exists(path):
            return path
    else:
        path = os.path.join(RUNNERS_DIR, "gogdl")
        if os.path.exists(path):
            return path
    return ""


def get_gogdl(progress=None, cancelled=None) -> str:
    names = ["gogdl_windows_x86_64.exe"] if IS_WINDOWS else ["gogdl_linux_x86_64"]
    return _get_tool(GOGDL_API, names, "gogdl", "gogdl", progress, cancelled)


def _gogdl(args, timeout=60) -> subprocess.CompletedProcess:
    path = gogdl_path()
    if not path:
        raise RuntimeError("gogdl isn't installed.")
    with login_files.gog_auth(GOG_AUTH) as auth:  # the GOG login is only on disk while gogdl runs
        return subprocess.run([path, "--auth-config-path", auth] + args,
                              capture_output=True, text=True, timeout=timeout, **_NOWIN)


def gog_token() -> str:
    if not os.path.exists(GOG_AUTH) and not vault.get("gog"):
        return ""
    try:
        result = _gogdl(["auth"])
    except (RuntimeError, OSError, subprocess.TimeoutExpired, ValueError):
        return ""
    if result.returncode != 0:
        return ""
    try:
        data = json.loads(result.stdout)
    except ValueError:
        return ""
    if "error" in data:
        return ""
    return data.get("access_token", "")


def _gog_get(url, token):
    headers = {"User-Agent": USER_AGENT, "Authorization": f"Bearer {token}"}
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode())
    except (urllib.error.URLError, urllib.error.HTTPError,
            TimeoutError, OSError, ValueError):
        raise RuntimeError("Couldn't reach GOG. Check your internet connection.")


def gog_account() -> str:
    token = gog_token()
    if not token:
        return ""
    try:
        data = _gog_get("https://embed.gog.com/userData.json", token)
    except RuntimeError:
        return ""
    return data.get("username") or "GOG user"


def gog_login(code) -> str:
    code = code.strip()
    if "code=" in code:
        match = re.search(r"code=([^&\s]+)", code)
        if match:
            code = match.group(1)
    if not code:
        raise RuntimeError("Paste the address of the page GOG showed after you logged in.")
    _gogdl(["auth", "--code", code])
    account = gog_account()
    if not account:
        raise RuntimeError("GOG didn't accept that. Log in again and paste the new address (each one only works once).")
    return account


def gog_logout() -> None:
    vault.delete("gog")
    login_files.wipe(GOG_AUTH)  # left over from before logins moved to the keyring


GOG_COVERS = os.path.join(GOG_DIR, "covers.json")


def gog_vertical_cover(app) -> str:
    """URL of a GOG game's tall box art (from GOG's public games database), or ""; remembered in gog/covers.json."""
    app = str(app)
    try:
        with open(GOG_COVERS, encoding="utf-8") as f:
            known = json.load(f)
    except (OSError, ValueError):
        known = {}
    if app in known:
        return known[app]
    url = ""
    try:
        req = urllib.request.Request(f"https://gamesdb.gog.com/platforms/gog/external_releases/{app}",
                                     headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=15) as resp:
            game = json.loads(resp.read().decode()).get("game") or {}
        fmt = ((game.get("vertical_cover") or {}).get("url_format") or "")
        if fmt.startswith("https://"):
            url = fmt.replace("{formatter}", "").replace("{ext}", "jpg")
    except urllib.error.HTTPError:
        url = ""  # not in the database: remember that, use the wide image
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, AttributeError):
        return ""  # offline: try again next time
    known[app] = url
    try:
        os.makedirs(GOG_DIR, exist_ok=True)
        tmp = GOG_COVERS + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(known, f)
        os.replace(tmp, GOG_COVERS)
    except OSError:
        pass
    return url


def gog_owned() -> list[dict]:
    token = gog_token()
    if not token:
        raise RuntimeError("You're not logged in to GOG.")
    page = 1
    owned = []
    while True:
        data = _gog_get(f"https://embed.gog.com/account/getFilteredProducts?mediaType=1&page={page}", token)
        for p in data.get("products", []):
            if not p.get("id"):
                continue
            image = p.get("image") or ""
            cover = ""
            if image.startswith("//"):
                cover = "https:" + image + "_196.jpg"
            owned.append({
                "app": str(p["id"]),
                "name": p.get("title") or str(p["id"]),
                "cover_url": gog_vertical_cover(p["id"]) or cover
            })
        total_pages = int(data.get("totalPages") or 1)
        if page >= total_pages:
            break
        page += 1
    owned.sort(key=lambda x: x["name"].casefold())
    return owned


def _gog_read_installed() -> list:
    try:
        with open(GOG_INSTALLED, "r") as f:
            data = json.load(f)
        return data.get("installed", [])
    except Exception:
        return []


def _gog_write_installed(entries) -> None:
    os.makedirs(GOG_DIR, exist_ok=True)
    tmp = GOG_INSTALLED + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"installed": entries}, f, indent=2)
    os.replace(tmp, GOG_INSTALLED)


def gog_installed() -> dict:
    entries = _gog_read_installed()
    return {e.get("appName"): e["install_path"] for e in entries if e.get("appName") and os.path.isdir(e.get("install_path", ""))}


def _gogdl_manifests(app) -> list:
    """Paths where gogdl may keep its saved manifest for a game."""
    bases = []
    if os.environ.get("GOGDL_CONFIG_PATH"):
        bases.append(os.environ["GOGDL_CONFIG_PATH"])
    if IS_WINDOWS:
        bases.append(os.environ.get("APPDATA", ""))
    else:
        bases.append(os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"))
    return [os.path.join(b, "heroic_gogdl", "manifests", str(app)) for b in bases if b]


def _gog_build_id(app) -> str:
    """The GOG build id gogdl last installed for a game, or ''."""
    for manifest in _gogdl_manifests(app):
        try:
            with open(manifest, "r", encoding="utf-8") as f:
                return str(json.load(f).get("buildId", ""))
        except (OSError, ValueError, AttributeError):
            continue
    return ""


def _gogdl_forget(app) -> None:
    """Delete gogdl's saved manifest for a game, so a fresh install downloads everything.

    gogdl remembers what it installed in heroic_gogdl/manifests/<id>; if the files are
    gone (uninstalled), it would otherwise say "Nothing to do" and download nothing."""
    for manifest in _gogdl_manifests(app):
        try:
            if os.path.isfile(manifest):
                os.remove(manifest)
        except OSError:
            pass


def gog_install(app, name, base_path, progress=None, cancelled=None, cover_url="") -> None:
    path = gogdl_path()
    if not path:
        raise RuntimeError("gogdl isn't installed.")
    platform = "windows"
    info = _gogdl(["info", app, "--platform", platform], timeout=120)
    if info.returncode != 0:
        raise RuntimeError("GOG has no Windows download for this game.")
    last_line = None
    for line in info.stdout.splitlines():
        if line.strip().startswith("{"):
            last_line = line.strip()
    if not last_line:
        raise RuntimeError("GOG has no Windows download for this game.")
    try:
        data = json.loads(last_line)
    except ValueError:
        raise RuntimeError("GOG has no Windows download for this game.")
    folder = data.get("folder_name")
    if not folder:
        raise RuntimeError("GOG has no Windows download for this game.")
    os.makedirs(base_path, exist_ok=True)
    install_path = os.path.join(base_path, folder)
    if not os.path.isdir(install_path):
        _gogdl_forget(app)
    with login_files.gog_auth(GOG_AUTH) as auth:
        _gog_download(path, auth, app, platform, base_path, progress, cancelled)
    if not os.path.isdir(install_path):
        raise RuntimeError("gogdl finished but no game files were downloaded. Try Install again.")
    entries = [e for e in _gog_read_installed() if e.get("appName") != app]
    entries.append({
        "appName": app,
        "title": name,
        "install_path": install_path,
        "platform": platform,
        "is_dlc": False,
        "installedAt": int(time.time()),
        "cover_url": cover_url,
    })
    _gog_write_installed(entries)


def _gog_download(path, auth, app, platform, base_path, progress, cancelled, command="download") -> None:
    proc = subprocess.Popen(
        [path, "--auth-config-path", auth, command, app,
         "--platform", platform, "--path", base_path,
         "--skip-dlcs", "--lang", "en-US"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1,
        **_NOWIN
    )
    last_lines = []
    try:
        for line in proc.stderr:
            last_lines.append(line.rstrip("\n"))
            if len(last_lines) > 20:
                last_lines.pop(0)
            if progress:
                m = re.search(r"= Progress:\s*([0-9.]+)\s.*ETA:\s*([0-9:]+)", line)
                if m:
                    percent = float(m.group(1))
                    eta = m.group(2)
                    progress(percent, eta)
            if cancelled and cancelled():
                proc.terminate()
                try:
                    proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                raise RuntimeError("Install stopped. Start it again later to pick up where it left off.")
    finally:
        proc.stderr.close()
    proc.wait()
    if proc.returncode != 0:
        error_line = next((l for l in reversed(last_lines) if "ERROR" in l or "error" in l), last_lines[-1] if last_lines else "unknown error")
        raise RuntimeError(f"gogdl couldn't install it: {error_line}")


def gog_updates():
    """
    Return a dictionary mapping GOG app names to the latest available version.
    A game that couldn't be checked (offline) maps to None.
    """
    result = {}
    for e in _gog_read_installed():
        app = e.get('appName')
        if not app:
            continue
        install_path = e.get('install_path', '')
        if not os.path.isdir(install_path):
            continue
        installed = _gog_build_id(app)
        if not installed:
            continue
        platform = e.get('platform', 'windows')
        url = f"https://content-system.gog.com/products/{app}/os/{platform}/builds?generation=2"
        try:
            req = urllib.request.Request(url, headers={'User-Agent': 'Goop'})
            with urllib.request.urlopen(req, timeout=15) as resp:
                data = json.loads(resp.read().decode('utf-8'))
            items = data.get('items', [])
            newest = None
            for item in items:
                if item.get('branch') is None:
                    newest = item
                    break
            if not newest:
                continue
            if newest.get('build_id') != installed:
                result[app] = newest.get('version_name') or 'a new version'
        except Exception:
            result[app] = None
            continue
    return result

def gog_update(app, progress=None, cancelled=None):
    """
    Update the specified GOG game using gogdl.
    """
    path = gogdl_path()
    if not path:
        raise RuntimeError("gogdl isn't installed.")
    entry = None
    for e in _gog_read_installed():
        if e.get('appName') == app:
            entry = e
            break
    if not entry:
        raise RuntimeError("Goop didn't install this GOG game.")
    with login_files.gog_auth(GOG_AUTH) as auth:
        _gog_download(path, auth, app, entry.get('platform', 'windows'), entry['install_path'], progress, cancelled, command='update')


def gog_uninstall(app) -> None:
    entries = _gog_read_installed()
    entry = next((e for e in entries if e.get("appName") == app), None)
    if not entry:
        raise RuntimeError("Goop didn't install this GOG game.")
    path = entry["install_path"]
    _gogdl_forget(app)
    if os.path.isdir(path):
        try:
            shutil.rmtree(path)
        except OSError as exc:
            raise RuntimeError(f"Couldn't delete {path}: {exc}")
    entries = [e for e in entries if e.get("appName") != app]
    _gog_write_installed(entries)


def start_with_login(command, env) -> subprocess.Popen:
    """Start a store launch. Legendary and gogdl get the login files only until the game's process ends."""
    stack = contextlib.ExitStack()
    command = list(command)
    try:
        if command and command[0] == legendary_path():
            env = {**env, **stack.enter_context(login_files.epic_config())}
        elif "--auth-config-path" in command:
            i = command.index("--auth-config-path") + 1
            command[i] = stack.enter_context(login_files.gog_auth(GOG_AUTH))
        proc = subprocess.Popen(command, env=env, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, **new_group_kwargs())
    except BaseException:
        stack.close()
        raise
    threading.Thread(target=lambda: (proc.wait(), stack.close()), daemon=True).start()
    return proc
