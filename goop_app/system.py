"""Everything that differs between Linux and Windows, in one place."""
import os
import re
import shutil
import subprocess
import sys

IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")
OS_NAME = "Windows" if IS_WINDOWS else "Linux"


def user_data_dir():
    """Return the Goop data folder path."""
    if IS_WINDOWS:
        base = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~\\AppData\\Local")
        return os.path.join(base, "GoopLauncher")
    else:
        return os.path.expanduser("~/.local/share/GoopLauncher")


def cache_dir():
    """Return the Goop cache folder path."""
    if IS_WINDOWS:
        return os.path.join(user_data_dir(), "cache")
    else:
        return os.path.expanduser("~/.cache/GoopLauncher")


def new_group_kwargs():
    """Return subprocess.Popen kwargs to give child its own process group."""
    if IS_WINDOWS:
        return {
            "creationflags": subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW
        }
    else:
        return {"start_new_session": True}


def signal_group(pgid, mode):
    """Signal a process group: 'check', 'stop', or 'kill'."""
    if not pgid:
        return False
    if IS_LINUX:
        import signal
        sig = {"check": 0, "stop": signal.SIGTERM, "kill": signal.SIGKILL}[mode]
        try:
            os.killpg(pgid, sig)
            return True
        except OSError:
            return False
    elif IS_WINDOWS:
        try:
            if mode == "check":
                result = subprocess.run(
                    ["tasklist", "/FI", f"PID eq {pgid}", "/NH"],
                    capture_output=True,
                    text=True,
                    timeout=10,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                return str(pgid) in result.stdout
            elif mode == "stop":
                result = subprocess.run(
                    ["taskkill", "/PID", str(pgid), "/T"],
                    capture_output=True,
                    text=True,
                    timeout=15,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                return result.returncode == 0
            elif mode == "kill":
                result = subprocess.run(
                    ["taskkill", "/PID", str(pgid), "/T", "/F"],
                    capture_output=True,
                    text=True,
                    timeout=15,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                return result.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False
    return False


def open_path(path):
    """Open a file or folder with the default application."""
    if IS_WINDOWS:
        try:
            os.startfile(path)
            return ""
        except OSError as exc:
            return str(exc)
    else:
        opener = shutil.which("xdg-open")
        if not opener:
            return "xdg-open is not installed"
        try:
            subprocess.Popen(
                [opener, path],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                **new_group_kwargs(),
            )
            return ""
        except OSError as exc:
            return str(exc)


def lock_single_instance(path):
    """Try to take an exclusive non-blocking lock on a lock file."""
    try:
        handle = open(path, "a+")
    except OSError:
        return None
    try:
        if IS_LINUX:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        else:  # Windows
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        return handle
    except OSError:
        handle.close()
        return None


def load_private_fonts(paths):
    """Load font files for this process only without installing them."""
    if IS_LINUX:
        try:
            import ctypes
            import ctypes.util
            libname = ctypes.util.find_library("fontconfig") or "libfontconfig.so.1"
            fontconfig = ctypes.CDLL(libname)
            return all(
                fontconfig.FcConfigAppFontAddFile(None, p.encode()) for p in paths
            )
        except (OSError, AttributeError):
            return False
    elif IS_WINDOWS:
        try:
            import ctypes
            FR_PRIVATE = 0x10
            gdi = ctypes.windll.gdi32
            return all(
                gdi.AddFontResourceExW(p, FR_PRIVATE, 0) > 0 for p in paths
            )
        except (OSError, AttributeError):
            return False
    else:
        return False


def notify(title, body):
    """Send a desktop notification if possible."""
    if IS_LINUX:
        sender = shutil.which("notify-send")
        if sender:
            try:
                subprocess.Popen(
                    [sender, "--app-name=Goop", title, body],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    **new_group_kwargs(),
                )
            except OSError:
                pass
    # Windows: do nothing


def windows_game_search_roots(app_root):
    """Likely places for the game on Windows, as (folder, how many folders deep to search)."""
    home = os.path.expanduser("~")
    roots = [
        (os.path.join(home, "Games"), 5),
        (os.path.join(home, "Desktop"), 4),
        (os.path.join(home, "Downloads"), 4),
        (os.path.join(home, "Documents"), 4),
        (os.path.join(app_root, "ports"), 6),
    ]
    steam_bases = []  # Steam's libraryfolders.vdf files
    for var in ("ProgramFiles(x86)", "ProgramFiles"):
        base = os.environ.get(var)
        if base:
            steam_common = os.path.join(base, "Steam", "steamapps", "common")
            roots.append((steam_common, 4))
            roots.append((os.path.join(base, "Epic Games"), 4))
            roots.append((os.path.join(base, "Rockstar Games"), 4))
            steam_bases.append(os.path.join(base, "Steam", "steamapps", "libraryfolders.vdf"))
    # Extra Steam libraries (other drives) from Steam's own list.
    for lib_path in steam_bases:
        try:
            with open(lib_path, encoding="utf-8", errors="replace") as f:
                data = f.read()
        except OSError:
            continue
        for match in re.findall(r'\"path\"\s+\"([^\"]+)\"', data):
            path = match.replace("\\\\", "\\")  # the file escapes each backslash
            common_path = os.path.join(path, "steamapps", "common")
            roots.append((common_path, 4))
    for letter in "CDEFGHIJKLMNOPQRSTUVWXYZ":
        root = f"{letter}:\\"
        if os.path.isdir(root):
            roots.append((os.path.join(root, "Games"), 5))
            roots.append((os.path.join(root, "SteamLibrary", "steamapps", "common"), 4))
            roots.append((root, 3))  # last resort: the top of every drive
    seen = set()
    unique_roots = []
    for folder, priority in roots:
        norm = os.path.normcase(os.path.abspath(folder))
        if norm in seen or not os.path.isdir(folder):
            continue
        seen.add(norm)
        unique_roots.append((folder, priority))
    return unique_roots


def windows_gpu_vendor():
    """The main graphics card's maker on Windows: "nvidia", "amd", "intel-arc", "intel" or ""."""
    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-Command",
             "(Get-CimInstance Win32_VideoController).Name"],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return ""
    names = result.stdout.lower()
    if any(keyword in names for keyword in ("nvidia", "geforce", "rtx")):
        return "nvidia"
    if any(keyword in names for keyword in ("radeon", "amd")):
        return "amd"
    if re.search(r"\barc\b", names):
        return "intel-arc"
    if "intel" in names:
        return "intel"
    return ""


def create_windows_shortcut(link_path, target, arguments, working_dir, icon_png=""):
    """Make a Windows shortcut (.lnk), e.g. in the Start menu. Returns "" or what went wrong."""
    try:
        dirname = os.path.dirname(link_path)
        if dirname:
            os.makedirs(dirname, exist_ok=True)
    except OSError as exc:
        return str(exc)

    icon = ""
    if icon_png and os.path.isfile(icon_png):
        icon = os.path.join(user_data_dir(), "goop.ico")  # not in Goop's own folder, which git tracks
        try:
            from PIL import Image
            Image.open(icon_png).save(icon, sizes=[(16, 16), (32, 32), (48, 48), (256, 256)])
        except (ImportError, OSError):
            icon = ""

    def q(text):
        return "\x27" + str(text).replace("\x27", "\x27\x27") + "\x27"

    lines = [
        f"$s = (New-Object -ComObject WScript.Shell).CreateShortcut({q(link_path)})",
        f"$s.TargetPath = {q(target)}",
        f"$s.Arguments = {q(arguments)}",
        f"$s.WorkingDirectory = {q(working_dir)}",
    ]
    if icon:
        lines.append(f"$s.IconLocation = {q(icon)}")
    lines.append("$s.Save()")
    script = "; ".join(lines)

    try:
        result = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=30,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError) as exc:
        return str(exc)

    if result.returncode != 0:
        return (result.stderr or result.stdout or "PowerShell failed").strip()[:300]
    return ""


def start_menu_shortcut():
    """Where Goop's Start menu shortcut goes."""
    base = os.environ.get("APPDATA") or os.path.expanduser("~\\AppData\\Roaming")
    return os.path.join(base, "Microsoft", "Windows", "Start Menu", "Programs", "Goop Launcher.lnk")


def windowless_python():
    """pythonw.exe beside python.exe on Windows, so Goop opens without a console window."""
    candidate = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return candidate if IS_WINDOWS and os.path.isfile(candidate) else sys.executable


def link_folder(link, target):
    """Make link open the folder target: a symlink on Linux, a junction on Windows (no admin
    rights needed). Only replaces a link Goop made. Returns "same", "made", "not ours" or an error."""
    is_junction = getattr(os.path, "isjunction", lambda path: False)
    try:
        if os.path.islink(link) or is_junction(link):
            if os.path.realpath(link) == os.path.realpath(target):
                return "same"
            if is_junction(link):
                os.rmdir(link)  # removes the junction itself, never what it points to
            else:
                os.unlink(link)
        elif os.path.exists(link):
            return "not ours"  # the user put a real file or folder there
        if IS_WINDOWS:
            import _winapi
            _winapi.CreateJunction(target, link)
        else:
            os.symlink(target, link, target_is_directory=True)
        return "made"
    except OSError as exc:
        return str(exc)


# ---- Windows performance readers (the Linux ones read /proc in metrics.py) ----
def _filetime(ft):
    """A Windows FILETIME as one number of 100 ns units."""
    return (ft.dwHighDateTime << 32) | ft.dwLowDateTime


def _windows_cpu_counters():
    import ctypes
    from ctypes import wintypes, byref

    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

    idle = wintypes.FILETIME()
    kernel = wintypes.FILETIME()
    user = wintypes.FILETIME()

    kernel32.GetSystemTimes.argtypes = [ctypes.POINTER(wintypes.FILETIME),
                                        ctypes.POINTER(wintypes.FILETIME),
                                        ctypes.POINTER(wintypes.FILETIME)]
    kernel32.GetSystemTimes.restype = wintypes.BOOL

    if not kernel32.GetSystemTimes(byref(idle), byref(kernel), byref(user)):
        return None

    total = _filetime(kernel) + _filetime(user)
    idle_time = _filetime(idle)
    return (total, idle_time)


def _windows_memory():
    import ctypes
    from ctypes import wintypes, byref

    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

    class MEMORYSTATUSEX(ctypes.Structure):
        _fields_ = [
            ('dwLength', wintypes.DWORD),
            ('dwMemoryLoad', wintypes.DWORD),
            ('ullTotalPhys', ctypes.c_ulonglong),
            ('ullAvailPhys', ctypes.c_ulonglong),
            ('ullTotalPageFile', ctypes.c_ulonglong),
            ('ullAvailPageFile', ctypes.c_ulonglong),
            ('ullTotalVirtual', ctypes.c_ulonglong),
            ('ullAvailVirtual', ctypes.c_ulonglong),
            ('ullAvailExtendedVirtual', ctypes.c_ulonglong),
        ]

    mem = MEMORYSTATUSEX()
    mem.dwLength = ctypes.sizeof(MEMORYSTATUSEX)

    kernel32.GlobalMemoryStatusEx.argtypes = [ctypes.POINTER(MEMORYSTATUSEX)]
    kernel32.GlobalMemoryStatusEx.restype = wintypes.BOOL

    if not kernel32.GlobalMemoryStatusEx(byref(mem)):
        return (None, None, None)

    total = mem.ullTotalPhys
    avail = mem.ullAvailPhys
    used = total - avail
    percent = (used / total) * 100 if total else 0.0
    return (used, total, percent)


def _windows_process_tree_metrics(root_pid):
    import ctypes
    from ctypes import wintypes, byref, sizeof

    kernel32 = ctypes.WinDLL('kernel32', use_last_error=True)

    TH32CS_SNAPPROCESS = 0x00000002
    PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
    INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ('dwSize', wintypes.DWORD),
            ('cntUsage', wintypes.DWORD),
            ('th32ProcessID', wintypes.DWORD),
            ('th32DefaultHeapID', ctypes.c_size_t),
            ('th32ModuleID', wintypes.DWORD),
            ('cntThreads', wintypes.DWORD),
            ('th32ParentProcessID', wintypes.DWORD),
            ('pcPriClassBase', ctypes.c_long),
            ('dwFlags', wintypes.DWORD),
            ('szExeFile', ctypes.c_wchar * 260),
        ]

    class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
        _fields_ = [
            ('cb', wintypes.DWORD),
            ('PageFaultCount', wintypes.DWORD),
            ('PeakWorkingSetSize', ctypes.c_size_t),
            ('WorkingSetSize', ctypes.c_size_t),
            ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
            ('QuotaPagedPoolUsage', ctypes.c_size_t),
            ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
            ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
            ('PagefileUsage', ctypes.c_size_t),
            ('PeakPagefileUsage', ctypes.c_size_t),
        ]

    kernel32.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel32.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32FirstW.restype = wintypes.BOOL
    kernel32.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W)]
    kernel32.Process32NextW.restype = wintypes.BOOL
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.GetProcessTimes.argtypes = [wintypes.HANDLE,
                                         ctypes.POINTER(wintypes.FILETIME),
                                         ctypes.POINTER(wintypes.FILETIME),
                                         ctypes.POINTER(wintypes.FILETIME),
                                         ctypes.POINTER(wintypes.FILETIME)]
    kernel32.GetProcessTimes.restype = wintypes.BOOL
    kernel32.K32GetProcessMemoryInfo.argtypes = [wintypes.HANDLE,
                                                 ctypes.POINTER(PROCESS_MEMORY_COUNTERS),
                                                 wintypes.DWORD]
    kernel32.K32GetProcessMemoryInfo.restype = wintypes.BOOL
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL

    hSnap = kernel32.CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0)
    if hSnap == INVALID_HANDLE_VALUE or hSnap == 0:
        return (None, None)

    try:
        entry = PROCESSENTRY32W()
        entry.dwSize = sizeof(PROCESSENTRY32W)
        if not kernel32.Process32FirstW(hSnap, byref(entry)):
            return (None, None)

        parent_map = {}
        all_pids = set()
        while True:
            pid = entry.th32ProcessID
            ppid = entry.th32ParentProcessID
            all_pids.add(pid)
            parent_map.setdefault(ppid, []).append(pid)
            if not kernel32.Process32NextW(hSnap, byref(entry)):
                break

        # Collect all descendant pids
        to_visit = [root_pid]
        seen = set()
        descendant_pids = []
        while to_visit:
            cur = to_visit.pop()
            if cur in seen:
                continue
            seen.add(cur)
            if cur in all_pids:
                descendant_pids.append(cur)
                children = parent_map.get(cur, [])
                to_visit.extend(children)

        if not descendant_pids:
            return (None, None)

        total_cpu = 0
        total_mem = 0
        found = False

        for pid in descendant_pids:
            hProc = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if not hProc or hProc == INVALID_HANDLE_VALUE:
                continue
            try:
                creation = wintypes.FILETIME()
                exited = wintypes.FILETIME()
                kernel_ft = wintypes.FILETIME()
                user_ft = wintypes.FILETIME()
                if not kernel32.GetProcessTimes(hProc, byref(creation), byref(exited),
                                                byref(kernel_ft), byref(user_ft)):
                    continue
                found = True
                total_cpu += _filetime(kernel_ft) + _filetime(user_ft)

                mem_counters = PROCESS_MEMORY_COUNTERS()
                mem_counters.cb = sizeof(PROCESS_MEMORY_COUNTERS)
                if kernel32.K32GetProcessMemoryInfo(hProc, byref(mem_counters), mem_counters.cb):
                    total_mem += mem_counters.WorkingSetSize
            finally:
                kernel32.CloseHandle(hProc)

        if not found:
            return (None, None)
        return (total_cpu, total_mem)
    finally:
        kernel32.CloseHandle(hSnap)


def windows_cpu_counters():
    """(total, idle) CPU time over all cores in 100 ns units, or None."""
    try:
        return _windows_cpu_counters()
    except (OSError, AttributeError, ValueError):
        return None


def windows_memory():
    """(used bytes, total bytes, percent used), or three Nones."""
    try:
        return _windows_memory()
    except (OSError, AttributeError, ValueError):
        return None, None, None


def windows_process_tree_metrics(root_pid):
    """(CPU time in 100 ns units, working set bytes) of root_pid and everything it started, or two Nones."""
    try:
        return _windows_process_tree_metrics(int(root_pid))
    except (OSError, AttributeError, ValueError, TypeError):
        return None, None
