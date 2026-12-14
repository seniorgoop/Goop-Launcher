"""GitHub login (OAuth device flow): only raises GitHub's API rate limit for Goop's release checks."""
import json
import time
import urllib.parse
import urllib.request
import urllib.error
from . import vault
from typing import Callable, Dict, Optional

# GitHub OAuth client ID (empty until a Goop build registers an app)
CLIENT_ID: str = ""  # set once Goop has a registered GitHub OAuth app (device flow enabled)
VAULT_NAME: str = "github"
USER_AGENT: str = "GoopLauncher"
API_HOST: str = "api.github.com"


def enabled() -> bool:
    """Return True if a GitHub client ID is configured."""
    return bool(CLIENT_ID)


def token() -> str:
    """Return the stored GitHub access token."""
    return vault.get(VAULT_NAME)


def logged_in() -> bool:
    """Return True if a token is stored."""
    return bool(token())


def add_auth(url: str, headers: Dict[str, str]) -> Dict[str, str]:
    """Return a copy of headers with Authorization added for GitHub API."""
    new_headers = dict(headers)
    parsed = urllib.parse.urlsplit(url)
    if parsed.scheme == "https" and parsed.hostname == API_HOST:
        tok = token()
        if tok:
            new_headers["Authorization"] = f"Bearer {tok}"
    return new_headers


def _post(url: str, fields: Dict[str, str]) -> Dict:
    """POST urlencoded fields and return JSON response."""
    data = urllib.parse.urlencode(fields).encode("utf-8")
    req = urllib.request.Request(url, data=data)
    req.add_header("Accept", "application/json")
    req.add_header("User-Agent", USER_AGENT)
    req.add_header("Content-Type", "application/x-www-form-urlencoded")
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8")
            return json.loads(body)
    except (
        urllib.error.URLError,
        urllib.error.HTTPError,
        TimeoutError,
        OSError,
        ValueError,
    ):
        raise RuntimeError(
            "Could not reach GitHub. Check your internet connection."
        )


def start_login() -> Dict:
    """Initiate GitHub OAuth device flow and return the start data."""
    if not enabled():
        raise RuntimeError(
            "GitHub login is not set up in this Goop build."
        )
    url = "https://github.com/login/device/code"
    fields = {"client_id": CLIENT_ID, "scope": ""}
    resp = _post(url, fields)
    if "device_code" not in resp:
        err = resp.get("error_description", "GitHub did not start the login.")
        raise RuntimeError(err)
    return {
        "device_code": resp["device_code"],
        "user_code": resp.get("user_code", ""),
        "verification_uri": resp.get("verification_uri", ""),
        "interval": int(resp.get("interval", 5)),
        "expires_in": int(resp.get("expires_in", 900)),
    }


def finish_login(
    start: Dict, cancelled: Optional[Callable[[], bool]] = None
) -> str:
    """Poll GitHub for the access token and store it."""
    url = "https://github.com/login/oauth/access_token"
    fields = {
        "client_id": CLIENT_ID,
        "device_code": start["device_code"],
        "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
    }
    interval = start.get("interval", 5)
    expires_in = start.get("expires_in", 900)
    end_time = time.time() + expires_in
    while time.time() < end_time:
        # Sleep in 0.25‑second steps to allow cancellation
        elapsed = 0.0
        while elapsed < interval:
            if cancelled and cancelled():
                return ""
            time.sleep(0.25)
            elapsed += 0.25
        resp = _post(url, fields)
        if "access_token" in resp:
            tok = resp["access_token"]
            vault.save(VAULT_NAME, tok)
            return tok
        err = resp.get("error")
        if err == "authorization_pending":
            continue
        if err == "slow_down":
            interval = int(resp.get("interval", interval + 5))
            continue
        if err == "expired_token":
            raise RuntimeError("The GitHub code ran out. Try again.")
        if err == "access_denied":
            raise RuntimeError("You said no on GitHub.")
        raise RuntimeError(resp.get("error_description") or err or "GitHub login failed.")
    raise RuntimeError("The GitHub code ran out. Try again.")


def account() -> str:
    """Return the GitHub login name of the stored token."""
    if not token():
        return ""
    url = "https://api.github.com/user"
    headers = add_auth(url, {"Accept": "application/vnd.github+json", "User-Agent": USER_AGENT})
    req = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            body = resp.read().decode("utf-8")
            data = json.loads(body)
            return data.get("login", "")
    except (
        urllib.error.URLError,
        urllib.error.HTTPError,
        TimeoutError,
        OSError,
        ValueError,
    ):
        return ""


def logout() -> None:
    """Delete the stored GitHub token. Tokens can only be revoked at
    https://github.com/settings/applications."""
    vault.delete(VAULT_NAME)


def open_api(url: str, headers: Dict[str, str], timeout: float = 20):
    """urlopen with the GitHub login attached; a rejected (revoked) login is forgotten and the call retried without it."""
    authed = add_auth(url, headers)
    try:
        return urllib.request.urlopen(urllib.request.Request(url, headers=authed), timeout=timeout)
    except urllib.error.HTTPError as exc:
        if exc.code != 401 or "Authorization" not in authed:
            raise
        logout()
    return urllib.request.urlopen(urllib.request.Request(url, headers=dict(headers)), timeout=timeout)
