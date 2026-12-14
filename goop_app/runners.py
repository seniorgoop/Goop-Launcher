"""
GE-Proton versions: list, download and remove the builds Goop and Steam can run Windows games with.
"""

import os
import json
import re
import shutil
import hashlib
import tarfile
import tempfile
import urllib.request
import urllib.error

REPO_API = "https://api.github.com/repos/GloriousEggroll/proton-ge-custom/releases"
USER_AGENT = "GoopLauncher"


def compat_dir() -> str:
    """Return the compatibility tools directory."""
    return os.path.expanduser("~/.local/share/Steam/compatibilitytools.d")


def ge_releases(limit=8) -> list[dict]:
    """Return a list of GE-Proton releases."""
    url = f"{REPO_API}?per_page={limit}"
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/vnd.github+json",
    }
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            data = resp.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"GitHub answered HTTP {e.code}. Try again later.") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
        raise RuntimeError(
            "Could not reach GitHub to list GE-Proton versions. Check your internet connection."
        ) from e

    try:
        releases = json.loads(data.decode("utf-8"))
    except ValueError as e:
        raise RuntimeError(
            "Could not reach GitHub to list GE-Proton versions. Check your internet connection."
        ) from e

    result = []
    for release in releases:
        if release.get("draft") or release.get("prerelease"):
            continue
        assets = release.get("assets", [])
        tar_asset = None
        sha_asset = None
        for asset in assets:
            name = asset.get("name", "")
            if name.endswith(".tar.gz"):
                tar_asset = asset
            elif name.endswith(".sha512sum"):
                sha_asset = asset
        if not tar_asset:
            continue
        result.append(
            {
                "tag": release.get("tag_name", ""),
                "name": tar_asset.get("name", "").removesuffix(".tar.gz"),
                "url": tar_asset.get("browser_download_url", ""),
                "size": int(tar_asset.get("size", 0)),
                "sha_url": sha_asset.get("browser_download_url", "") if sha_asset else "",
                "date": release.get("published_at", "")[:10],
            }
        )
    return result


def version_key(name: str) -> tuple[int, ...]:
    """Return a tuple of integers extracted from the name for sorting."""
    return tuple(int(part) for part in re.findall(r"\d+", name))


def installed_ge() -> list[tuple[str, str]]:
    """Return a list of installed GE-Proton builds."""
    dir_path = compat_dir()
    entries = []
    if not os.path.isdir(dir_path):
        return entries
    for entry in os.listdir(dir_path):
        if not entry.startswith("GE-Proton"):
            continue
        full_path = os.path.join(dir_path, entry)
        if not os.path.isdir(full_path):
            continue
        if os.path.isfile(os.path.join(full_path, "proton")):
            entries.append((entry, full_path))
    entries.sort(key=lambda x: version_key(x[0]), reverse=True)
    return entries


def install_ge(release: dict, progress=None, cancelled=None) -> str:
    """Download and install a GE-Proton release."""
    have = installed_path(release["name"])
    if have:
        return have

    os.makedirs(compat_dir(), exist_ok=True)

    tmp_file = tempfile.NamedTemporaryFile(
        dir=compat_dir(), suffix=".tar.gz.part", delete=False
    )
    tmp_path = tmp_file.name
    tmp_file.close()

    sha512 = hashlib.sha512()

    try:
        top = _download_and_unpack(release, tmp_path, sha512, progress, cancelled)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    target = os.path.join(compat_dir(), top)
    if not top or not os.path.isfile(os.path.join(target, "proton")):
        raise RuntimeError("The download did not contain a Proton build.")
    return target


def installed_path(name) -> str:
    """Path of an installed build made from release `name` (its folder may carry a suffix like -x86_64), or ""."""
    for entry, path in installed_ge():
        if entry == name or entry.startswith(name + "-x86"):
            return path
    return ""


def _download_and_unpack(release, tmp_path, sha512, progress, cancelled):
    total_bytes = release.get("size") or 0
    done_bytes = 0
    try:
        req = urllib.request.Request(release["url"], headers={"User-Agent": USER_AGENT})
        with urllib.request.urlopen(req, timeout=20) as resp:
            with open(tmp_path, "wb") as f:
                while True:
                    chunk = resp.read(1024 * 1024)
                    if not chunk:
                        break
                    f.write(chunk)
                    sha512.update(chunk)
                    done_bytes += len(chunk)
                    if progress:
                        progress(done_bytes, total_bytes)
                    if cancelled and cancelled():
                        raise RuntimeError("Download cancelled.")
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"GitHub answered HTTP {e.code}. Try again later.") from e
    except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
        raise RuntimeError(
            "Could not reach GitHub to download GE-Proton. Check your internet connection."
        ) from e

    if release.get("sha_url"):
        try:
            req = urllib.request.Request(
                release["sha_url"], headers={"User-Agent": USER_AGENT}
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                sha_text = resp.read().decode("utf-8", "replace") + " "
            expected = sha_text.split()[0].lower()
            actual = sha512.hexdigest().lower()
            if expected != actual:
                raise RuntimeError(
                    "The download was damaged (checksum mismatch). Try again."
                )
        except urllib.error.HTTPError as e:
            raise RuntimeError(f"GitHub answered HTTP {e.code}. Try again later.") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError, ValueError) as e:
            raise RuntimeError(
                "Could not reach GitHub to download GE-Proton. Check your internet connection."
            ) from e

    with tarfile.open(tmp_path, "r:gz") as tar:
        tops = {m.name.split("/")[0] for m in tar.getmembers() if m.name.strip("/")}
        tar.extractall(path=compat_dir(), filter="data")
    return tops.pop() if len(tops) == 1 else ""


def remove_ge(path: str) -> None:
    """Remove an installed GE-Proton build."""
    real = os.path.realpath(path)
    base = os.path.realpath(compat_dir())
    if os.path.dirname(real) != base or not os.path.basename(real).startswith("GE-Proton"):
        raise ValueError("Path is not a valid GE-Proton build.")
    shutil.rmtree(real)


def games_using(path: str, games: list[dict]) -> list[str]:
    """Return names of games using the specified GE-Proton build."""
    real = os.path.realpath(path)
    result = []
    for g in games:
        proton_path = g.get("proton")
        if not proton_path:
            continue
        if os.path.realpath(proton_path) == real:
            result.append(g.get("name", ""))
    return result


def newest_installed() -> str:
    """Return the path of the newest installed GE-Proton build, or an empty string."""
    entries = installed_ge()
    return entries[0][1] if entries else ""
