"""Nexus Mods: API key, nxm:// links, downloading and unpacking mods into a game's Mods folder."""
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import uuid
import urllib.error
import urllib.parse
import urllib.request
import zipfile

from goop_app import vault
from goop_app.common import DATA_ROOT

NEXUS_DIR = os.path.join(DATA_ROOT, "nexus")
KEY_FILE = os.path.join(NEXUS_DIR, "apikey")
API = "https://api.nexusmods.com/v1"
APP_NAME = "Goop"
APP_VERSION = "2"
KEEP_TOP = {"data", "bepinex", "plugins", "mods", "bin", "x64", "scripts", "textures", "meshes", "content", "pak", "paks"}
KEY_PAGE = "https://www.nexusmods.com/users/myaccount?tab=api"
SSO_URL = "wss://sso.nexusmods.com"
# Nexus gives this out when they register Goop as an app; while it's empty only the paste-your-key login shows.
SSO_SLUG = ""


def get_key() -> str:
    """Return the Nexus API key from the OS keyring (moving an old plain-text key file there first)."""
    if os.path.exists(KEY_FILE):
        vault.adopt_file("nexus", KEY_FILE)
    return vault.get("nexus")


def set_key(key) -> bool:
    """Save the Nexus API key in the OS keyring; False means it's kept only until Goop closes."""
    return vault.save("nexus", key.strip())


def clear_key():
    """Forget the Nexus API key (keyring and any old key file)."""
    vault.delete("nexus")
    try:
        os.remove(KEY_FILE)
    except OSError:
        pass


def sso_login(open_url, cancelled=None, timeout=600):
    """
    Perform Nexus Mods single sign-on (protocol 2) using a websocket connection.
    Returns the API key on success, or an empty string if the login was cancelled.
    Raises RuntimeError on failure or if prerequisites are missing.
    """
    if not SSO_SLUG:
        raise RuntimeError(
            "Goop isn't registered with Nexus Mods yet, so paste your API key instead."
        )

    try:
        import websocket
    except ImportError:
        raise RuntimeError(
            "Nexus login needs the websocket-client package (pip install websocket-client)."
        )

    ws = None
    try:
        ws = websocket.create_connection(SSO_URL, timeout=15)
        session_id = str(uuid.uuid4())
        ws.send(json.dumps({"id": session_id, "token": None, "protocol": 2}))
        open_url(
            f"https://www.nexusmods.com/sso?id={session_id}&application={SSO_SLUG}"
        )
        ws.settimeout(1)
        start = time.monotonic()
        while time.monotonic() - start < timeout:
            if cancelled and cancelled():
                return ""
            try:
                text = ws.recv()
            except websocket.WebSocketTimeoutException:
                continue
            except websocket.WebSocketConnectionClosedException:
                raise RuntimeError(
                    "Nexus Mods closed the login connection. Try again."
                )
            if not text:
                continue
            try:
                msg = json.loads(text)
            except json.JSONDecodeError:
                continue
            if msg.get("success") is False:
                raise RuntimeError(
                    "Nexus login failed: "
                    + str(msg.get("error") or "unknown error")
                )
            data = msg.get("data") or {}
            api_key = data.get("api_key")
            if api_key:
                return api_key.strip()
        raise RuntimeError("The Nexus login timed out. Try again.")
    except (OSError, websocket.WebSocketException) as exc:
        raise RuntimeError(
            "Couldn't reach Nexus Mods to log in: " + str(exc)
        ) from exc
    finally:
        if ws:
            try:
                ws.close()
            except Exception:
                pass


def _api(path, key, params=None, timeout=30):
    """Internal helper to call the Nexus API."""
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode(params)
    headers = {
        "apikey": key,
        "Application-Name": APP_NAME,
        "Application-Version": APP_VERSION,
        "User-Agent": "GoopLauncher",
        "Accept": "application/json",
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body)
    except urllib.error.HTTPError as e:
        if e.code == 401:
            raise RuntimeError(
                "Nexus Mods didn't accept your API key. Paste it again from your Nexus account page."
            )
        if e.code == 403:
            raise RuntimeError(
                "Nexus Mods refused this download. Free accounts must use the \"Mod Manager Download\" button on the mod's Files tab."
            )
        if e.code == 404:
            raise RuntimeError("Nexus Mods couldn't find that mod or file.")
        if e.code == 429:
            raise RuntimeError(
                "Nexus Mods says too many requests. Wait a while and try again."
            )
        raise RuntimeError(f"Nexus Mods answered with error {e.code}.")
    except (urllib.error.URLError, TimeoutError, OSError):
        raise RuntimeError(
            "Could not reach Nexus Mods. Check your internet connection."
        )


def validate(key):
    """Validate a Nexus API key."""
    data = _api("/users/validate.json", key)
    return {"name": data["name"], "premium": bool(data.get("is_premium"))}


def games(key, max_age=86400):
    """Return a list of games from Nexus, using a cache."""
    cache_file = os.path.join(NEXUS_DIR, "games.json")
    stale = None
    if os.path.exists(cache_file):
        age = time.time() - os.path.getmtime(cache_file)
        if age < max_age:
            try:
                with open(cache_file, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                pass
        try:
            with open(cache_file, "r", encoding="utf-8") as f:
                stale = json.load(f)
        except Exception:
            stale = None
    try:
        data = _api("/games.json", key)
    except RuntimeError:
        if stale:
            return stale
        raise
    result = [{"domain": g["domain_name"], "name": g["name"]} for g in data]
    os.makedirs(NEXUS_DIR, exist_ok=True)
    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(result, f)
    return result


def _norm(text):
    """Normalize a string for comparison."""
    text = text.lower()
    text = re.sub(r"[™®©]", "", text)
    return re.sub(r"[^a-z0-9]", "", text)


def find_domain(game_list, name):
    """Find the domain for a game name."""
    norm_name = _norm(name)
    for entry in game_list:
        if norm_name == _norm(entry["name"]):
            return entry["domain"]
    stripped = re.sub(r"^the", "", norm_name)
    for entry in game_list:
        if stripped == re.sub(r"^the", "", _norm(entry["name"])):
            return entry["domain"]
    return None


def parse_nxm(url):
    """Parse an nxm:// URL into its components."""
    parts = urllib.parse.urlsplit(url)
    if parts.scheme != "nxm":
        return None
    domain = parts.netloc.lower()
    m = re.match(r"^/mods/(\d+)/files/(\d+)/?$", parts.path)
    if not m:
        return None
    qs = urllib.parse.parse_qs(parts.query)
    return {
        "domain": domain,
        "mod_id": int(m.group(1)),
        "file_id": int(m.group(2)),
        "key": qs.get("key", [None])[0],
        "expires": qs.get("expires", [None])[0],
        "user_id": qs.get("user_id", [None])[0],
    }


def mod_info(key, domain, mod_id):
    """Get mod information from Nexus."""
    return _api(f"/games/{domain}/mods/{mod_id}.json", key)


def file_info(key, domain, mod_id, file_id):
    """Get file information from Nexus."""
    return _api(
        f"/games/{domain}/mods/{mod_id}/files/{file_id}.json", key
    )


def download_url(key, link):
    """Get the download link for a Nexus file."""
    params = {}
    if link["key"]:
        params["key"] = link["key"]
        params["expires"] = link["expires"]
    data = _api(
        f"/games/{link['domain']}/mods/{link['mod_id']}/files/{link['file_id']}/download_link.json",
        key,
        params,
    )
    if not data:
        raise RuntimeError("Nexus Mods gave no download link.")
    return data[0]["URI"]


def download(url, dest, progress=None, cancelled=None):
    """Download a file from a URL with progress reporting."""
    part = dest + ".part"
    req = urllib.request.Request(url, headers={"User-Agent": "GoopLauncher"})
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:
            total = int(resp.headers.get("Content-Length", 0))
            with open(part, "wb") as f:
                done = 0
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    done += len(chunk)
                    if progress:
                        progress(done, total)
                    if cancelled and cancelled():
                        raise InterruptedError
    except InterruptedError:
        os.remove(part)
        raise RuntimeError("Download cancelled.")
    except (urllib.error.URLError, TimeoutError, OSError, ValueError):
        if os.path.exists(part):
            os.remove(part)
        raise RuntimeError(
            "The download stopped. Check your internet connection and try again."
        )
    os.replace(part, dest)


def _seven_zip():
    """Find a 7-Zip executable."""
    for name in ("7z", "7zz", "7za", "7zr"):
        path = shutil.which(name)
        if path:
            return path
    if os.name == "nt":
        prog = os.environ.get("ProgramFiles", r"C:\Program Files")
        path = os.path.join(prog, "7-Zip", "7z.exe")
        if os.path.exists(path):
            return path
    return None


def extract(archive, target):
    """Extract an archive to a target directory."""
    os.makedirs(target, exist_ok=True)
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as z:
            for member in z.namelist():
                if os.path.isabs(member) or ".." in re.split(r"[\\/]", member) or re.match(r"^[A-Za-z]:", member):
                    raise RuntimeError("The archive has unsafe file paths.")
            z.extractall(target)
    else:
        seven = _seven_zip()
        if not seven:
            raise RuntimeError(
                "This mod is a .7z or .rar archive. Install 7-Zip (the 7z command, e.g. the p7zip package) so Goop can unpack it."
            )
        cmd = [seven, "x", "-y", "-o" + target, archive]
        result = subprocess.run(
            cmd, capture_output=True, text=True, timeout=600
        )
        if result.returncode != 0:
            lines = [x for x in (result.stderr + "\n" + result.stdout).splitlines() if x.strip()]
            errors = [x for x in lines if "error" in x.lower()]
            msg = (errors or lines or ["unknown error"])[-1].strip()
            raise RuntimeError(
                "7-Zip couldn't unpack the archive: " + msg
            )
    # Verify no unsafe paths after extraction
    real_target = os.path.realpath(target)
    for root, dirs, files in os.walk(target):
        for name in dirs + files:
            path = os.path.realpath(os.path.join(root, name))
            if not path.startswith(real_target + os.sep):
                raise RuntimeError("The archive has unsafe file paths.")


def safe_name(text):
    """Return a filesystem-safe name."""
    text = re.sub(r'[<>:"/\\|?*\x00-\x1F]', "_", text)
    text = text.strip(" .")
    if len(text) > 80:
        text = text[:80]
    return text or "mod"


def install(archive, mods_folder, name):
    """Install a mod archive into the mods folder."""
    target = os.path.join(mods_folder, safe_name(name))
    i = 2
    while os.path.exists(target):
        target = os.path.join(mods_folder, f"{safe_name(name)} ({i})")
        i += 1
    os.makedirs(mods_folder, exist_ok=True)
    staging = tempfile.mkdtemp(prefix=".goop-nexus-", dir=mods_folder)
    try:
        extract(archive, staging)
        inner = [
            e
            for e in os.listdir(staging)
            if not e.startswith("__MACOSX")
        ]
        # Unwrap one wrapping folder, but keep folders the game itself expects (Data, BepInEx, ...).
        if (len(inner) == 1 and os.path.isdir(os.path.join(staging, inner[0]))
                and inner[0].lower() not in KEEP_TOP):
            content = os.path.join(staging, inner[0])
        else:
            content = staging
            os.chmod(staging, 0o755)
        os.replace(content, target)
    finally:
        shutil.rmtree(staging, ignore_errors=True)
    return target


def record(game_id, entry):
    """Record an installed mod entry."""
    path = os.path.join(NEXUS_DIR, "installed", f"{game_id}.json")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except Exception:
        data = []
    entry["time"] = int(time.time())
    data.append(entry)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f)


def installed(game_id):
    """Return a list of installed mod entries for a game."""
    path = os.path.join(NEXUS_DIR, "installed", f"{game_id}.json")
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return []
