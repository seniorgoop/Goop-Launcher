"""Thunderstore mods: find a game's community, list its mods, install them with BepInEx."""
import gzip
import json
import os
import shutil
import tempfile
import time
import urllib.error
import urllib.request
import zipfile

from goop_app.common import DATA_ROOT

SCHEMA_URL = "https://thunderstore.io/api/experimental/schema/dev/latest/"
TS_DIR = os.path.join(DATA_ROOT, "thunderstore")
USER_AGENT = "GoopLauncher"
HIDDEN = {"ebkr-r2modman"}  # other mod managers, not mods
# The game's Thunderstore schema entry ("r2modman" list item) looks like:
# {"internalFolderName": "Valheim", "packageIndex": "https://thunderstore.io/c/valheim/api/v1/package-listing-index/",
#  "packageLoader": "bepinex", "exeNames": ["valheim.exe", "valheim.x86_64"], "gameInstanceType": "game",
#  "distributions": [{"identifier": "892970", "platform": "steam"}],
#  "installRules": [{"route": "BepInEx/plugins", "isDefaultLocation": True, "trackingMethod": "subdir"},
#                   {"route": "BepInEx/config", "trackingMethod": "none"}, ...]}
# schema = {"games": {label: {"r2modman": [entry, ...]}}, "modloaderPackages": [{"packageId": "bbepis-BepInExPack", "rootFolder": "BepInExPack", "loader": "bepinex"}]}


def _get(url, timeout=30) -> bytes:
    """Download url and return its bytes (gunzipped if gzip). Raises RuntimeError with a friendly message."""
    try:
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            data = resp.read()
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        raise RuntimeError("Could not reach Thunderstore. Check your internet connection.") from exc
    return gzip.decompress(data) if data[:2] == b"\x1f\x8b" else data
def load_schema(max_age=86400) -> dict:
    cache_path = os.path.join(TS_DIR, 'schema.json')
    if os.path.isfile(cache_path):
        age = time.time() - os.path.getmtime(cache_path)
        if age < max_age:
            with open(cache_path, 'r', encoding='utf-8') as f:
                return json.load(f)
    try:
        raw = _get(SCHEMA_URL, timeout=60)
        data = json.loads(raw.decode('utf-8'))
        schema = {
            'games': data.get('games'),
            'modloaderPackages': data.get('modloaderPackages')
        }
        os.makedirs(TS_DIR, exist_ok=True)
        tmp_path = cache_path + '.tmp'
        with open(tmp_path, 'w', encoding='utf-8') as f:
            json.dump(schema, f)
        os.replace(tmp_path, cache_path)
        return schema
    except RuntimeError:
        if os.path.isfile(cache_path):
            with open(cache_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        raise


def _entries(schema):
    for g in (schema.get('games') or {}).values():
        for entry in g.get('r2modman') or []:
            if entry.get('gameInstanceType') == 'game':
                yield entry


def _with_community(entry) -> dict:
    copy = dict(entry)
    index = entry.get('packageIndex', '')
    copy['community'] = index.split('/c/', 1)[1].split('/', 1)[0] if '/c/' in index else ''
    return copy


def game_entry(schema, game) -> dict | None:
    """The game's Thunderstore entry, found by Steam app ID, then by program names; None if it has none."""
    appid = str(game.get('steam_appid') or '')
    if appid:
        for entry in _entries(schema):
            if any(d.get('platform') == 'steam' and d.get('identifier') == appid for d in entry.get('distributions') or []):
                return _with_community(entry)
    names = set()
    if game.get('exe'):
        names.add(os.path.basename(game['exe']).lower())
    folder = game.get('install_dir') or ''
    if folder and os.path.isdir(folder):
        try:
            names.update(n.lower() for n in os.listdir(folder))
        except OSError:
            pass
    for entry in _entries(schema):
        if any(n.lower() in names for n in entry.get('exeNames') or []):
            return _with_community(entry)
    return None


def fetch_packages(entry, max_age=6 * 3600, progress=None) -> list:
    """Fetch and cache the list of packages for a given community."""
    cache_file = os.path.join(TS_DIR, f"packages-{entry['community']}.json.gz")
    # Return cached data if it is fresh enough
    if os.path.exists(cache_file):
        age = time.time() - os.path.getmtime(cache_file)
        if age < max_age:
            with open(cache_file, "rb") as f:
                return json.loads(gzip.decompress(f.read()))
    # Try to fetch fresh data
    try:
        urls = json.loads(_get(entry["packageIndex"]))
        packages = []
        for i, url in enumerate(urls):
            chunk = json.loads(_get(url, timeout=120))
            for p in chunk:
                if not p.get("versions"):
                    continue
                newest = p["versions"][0]
                total_downloads = sum(v.get("downloads", 0) for v in p["versions"])
                slim = {
                    "full_name": p.get("full_name"),
                    "name": p.get("name"),
                    "owner": p.get("owner"),
                    "url": p.get("package_url"),
                    "rating": p.get("rating_score"),
                    "deprecated": p.get("is_deprecated"),
                    "nsfw": p.get("has_nsfw_content"),
                    "categories": p.get("categories"),
                    "updated": p.get("date_updated"),
                    "version": newest.get("version_number"),
                    "description": newest.get("description"),
                    "icon": newest.get("icon"),
                    "deps": newest.get("dependencies"),
                    "download_url": newest.get("download_url"),
                    "size": newest.get("file_size", 0),
                    "downloads": total_downloads,
                }
                packages.append(slim)
            if progress:
                progress(i + 1, len(urls))
        # Atomically write the cache
        os.makedirs(TS_DIR, exist_ok=True)
        with tempfile.NamedTemporaryFile(delete=False, dir=TS_DIR) as tmp:
            tmp.write(gzip.compress(json.dumps(packages).encode()))
            tmp_path = tmp.name
        os.replace(tmp_path, cache_file)
        return packages
    except RuntimeError:
        if os.path.exists(cache_file):
            with open(cache_file, "rb") as f:
                return json.loads(gzip.decompress(f.read()))
        raise


def search(packages, query="", sort="downloads", category="") -> list:
    """Search and sort a list of packages."""
    # Filter out nsfw and deprecated
    filtered = [
        p
        for p in packages
        if not p.get("nsfw") and not p.get("deprecated") and p.get("full_name") not in HIDDEN
    ]
    # Filter by category
    if category:
        filtered = [
            p for p in filtered if category in p.get("categories", [])
        ]
    # Filter by query
    if query:
        words = query.lower().split()
        def matches(p):
            text = (
                p.get("name", "").replace("_", " ")
                + " "
                + p.get("owner", "")
                + " "
                + p.get("description", "")
            ).lower()
            return all(word in text for word in words)
        filtered = [p for p in filtered if matches(p)]
    # Sort
    if sort == "downloads":
        key = lambda p: p.get("downloads", 0)
        reverse = True
    elif sort == "rating":
        key = lambda p: p.get("rating", 0)
        reverse = True
    elif sort == "updated":
        key = lambda p: p.get("updated", "")
        reverse = True
    else:  # name
        key = lambda p: p.get("name", "").lower()
        reverse = False
    return sorted(filtered, key=key, reverse=reverse)


def resolve(packages, full_name, installed) -> tuple:
    packages_map = {p['full_name']: p for p in packages}
    visited = set()
    order = []
    missing = set()

    def dfs(name):
        if name in visited:
            return
        visited.add(name)
        if name in installed:
            return
        pkg = packages_map.get(name)
        if not pkg:
            missing.add(name)
            return
        for dep in pkg.get('deps', []):
            dep_full = dep.rsplit('-', 1)[0]
            if dep_full not in packages_map:
                missing.add(dep_full)
            else:
                dfs(dep_full)
        order.append(pkg)

    dfs(full_name)
    return order, list(missing)


def _record_path(game_id) -> str:
    return os.path.join(TS_DIR, 'installed', f'{game_id}.json')


def installed_mods(game_id) -> dict:
    path = _record_path(game_id)
    if not os.path.exists(path):
        return {}
    try:
        with open(path, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}


def _save_installed(game_id, data) -> None:
    path = _record_path(game_id)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(dir=os.path.dirname(path))
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as tmp_file:
            json.dump(data, tmp_file, indent=1)
        os.replace(tmp_path, path)
    except Exception:
        os.unlink(tmp_path)
        raise


def uninstall(game_dir, game_id, full_name) -> None:
    data = installed_mods(game_id)
    rec = data.pop(full_name, None)
    if rec:
        base_real = os.path.realpath(game_dir)
        for rel in sorted(rec.get('files', []), key=len, reverse=True):
            p = os.path.join(game_dir, rel)
            real = os.path.realpath(p)
            if not (real == base_real or real.startswith(base_real + os.sep)):
                continue
            try:
                if os.path.isfile(real):
                    os.remove(real)
                elif os.path.isdir(real):
                    try:
                        os.rmdir(real)
                    except OSError:
                        pass
            except OSError:
                pass
            # Drop folders the mod leaves empty, up to the game folder.
            parent = os.path.dirname(real)
            while parent.startswith(base_real + os.sep):
                try:
                    os.rmdir(parent)
                except OSError:
                    break
                parent = os.path.dirname(parent)
    _save_installed(game_id, data)


def _plan_files(names, full_name, entry, loader_root) -> dict:
    """
    Map the file names inside a mod ZIP to where they go in the game folder,
    following the rules defined in the Thunderstore schema entry.
    """
    result = {}
    # Skip directories
    names = [n for n in names if not n.endswith('/')]

    if loader_root is not None:
        prefix = loader_root + '/'
        for name in names:
            if name.replace('\\', '/').startswith(prefix):
                rest = name.replace('\\', '/')[len(prefix):]
                if rest and not rest.startswith('/') and '..' not in rest.split('/'):
                    result[name] = rest
        return result

    rules = entry.get('installRules', [])
    if not rules:
        return result

    # Determine default rule
    default_rule = next((r for r in rules if r.get('isDefaultLocation')), rules[0])
    default_route = default_rule.get('route', '')

    # Precompute rule route last segment mapping for quick lookup
    route_last_map = {}
    for r in rules:
        route = r.get('route', '')
        last_seg = route.split('/')[-1].lower()
        route_last_map.setdefault(last_seg, []).append(r)

    for name in names:
        parts = name.replace('\\', '/').split('/')
        target = None

        if len(parts) > 1:
            first_part = parts[0].lower()
            matching_rules = route_last_map.get(first_part, [])
            if matching_rules:
                # Use the first matching rule (order as in rules list)
                rule = matching_rules[0]
                rest = '/'.join(parts[1:])
                if rule.get('trackingMethod') == 'none':
                    target = rule.get('route', '') + '/' + rest
                else:
                    target = rule.get('route', '') + '/' + full_name + '/' + rest
        if target is None and len(parts) == 1:
            # Check for defaultFileExtensions match
            best_rule = None
            best_ext_len = -1
            name_lower = name.lower()
            for r in rules:
                exts = r.get('defaultFileExtensions', [])
                for ext in exts:
                    if name_lower.endswith(ext.lower()):
                        if len(ext) > best_ext_len:
                            best_ext_len = len(ext)
                            best_rule = r
            if best_rule:
                target = best_rule.get('route', '') + '/' + full_name + '/' + parts[0]
        if target is None:
            target = default_route + '/' + full_name + '/' + '/'.join(parts)

        # Skip invalid targets
        if target.startswith('/') or '..' in target.split('/'):
            continue
        result[name] = target

    return result


def loader_root(schema, pkg):
    """The loader pack's inner folder (e.g. "BepInExPack") if pkg is a mod loader, else None."""
    for m in schema.get('modloaderPackages') or []:
        if m.get('packageId') == pkg['full_name']:
            return m.get('rootFolder') or ''
    return None


def _download(pkg, progress, cancelled) -> str:
    """Download pkg's ZIP into TS_DIR and return its path."""
    os.makedirs(TS_DIR, exist_ok=True)
    fd, temp_path = tempfile.mkstemp(suffix='.zip', dir=TS_DIR)
    try:
        req = urllib.request.Request(pkg['download_url'], headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=60) as resp, os.fdopen(fd, 'wb') as f:
            total = int(resp.getheader('Content-Length') or pkg.get('size') or 0)
            done = 0
            while True:
                if cancelled and cancelled():
                    raise RuntimeError('Cancelled.')
                chunk = resp.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if progress:
                    progress(done, total)
        return temp_path
    except BaseException as exc:
        os.remove(temp_path)
        if isinstance(exc, (urllib.error.URLError, TimeoutError, OSError)):
            raise RuntimeError('Could not download ' + pkg['name'] + '. Check your internet connection.') from exc
        raise


def install(game_dir, game_id, pkg, entry, schema, progress=None, cancelled=None) -> None:
    """Download one package and unpack it into the game folder the way r2modman does for BepInEx."""
    if entry.get('packageLoader') != 'bepinex':
        raise RuntimeError('Goop can only install BepInEx mods for now.')
    temp_path = _download(pkg, progress, cancelled)
    try:
        with zipfile.ZipFile(temp_path) as zf:
            root = loader_root(schema, pkg)
            plan = _plan_files([i.filename for i in zf.infolist() if not i.is_dir()], pkg['full_name'], entry, root)
            files = []
            for member, target in plan.items():
                dest = os.path.join(game_dir, *target.split('/'))
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                with zf.open(member) as src, open(dest, 'wb') as dst:
                    shutil.copyfileobj(src, dst)
                files.append(target)
        data = installed_mods(game_id)
        data[pkg['full_name']] = {'name': pkg['name'], 'version': pkg['version'], 'files': files, 'loader': root is not None}
        _save_installed(game_id, data)
    except zipfile.BadZipFile as exc:
        raise RuntimeError('The download is damaged. Try again.') from exc
    finally:
        os.remove(temp_path)
