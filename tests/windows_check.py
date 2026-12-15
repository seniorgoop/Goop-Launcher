"""Windows-only checks, run on GitHub's Windows machines (see .github/workflows/windows-test.yml).

Run:  python tests/windows_check.py OUT_FOLDER
It works on a copy of Goop with a fake user folder, opens every page and saves a
screenshot of each, checks the Windows parts of goop_app/system.py, picks a LarpCity
build for each graphics card maker, installs LarpCity for real, and starts two fake
ports (an .exe and a PowerShell script) through Play. Results go to OUT_FOLDER.
"""
import faulthandler
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
import traceback

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "windows-check")
faulthandler.dump_traceback_later(1200, exit=True)  # if something hangs, show where
sys.stdout.reconfigure(encoding="utf-8", errors="replace")  # Windows' console can't print emoji otherwise
os.makedirs(OUT, exist_ok=True)

# A copy of Goop and a fake user folder, so nothing real is touched.
work = tempfile.mkdtemp(prefix="goop-win-")
root, home = os.path.join(work, "Goop"), os.path.join(work, "home")
os.makedirs(root)
for name in ("GoopLauncher.py",):
    shutil.copy(os.path.join(REPO, name), root)
for name in ("goop_app", "assets"):
    shutil.copytree(os.path.join(REPO, name), os.path.join(root, name), ignore=shutil.ignore_patterns("__pycache__"))
os.environ.update(HOME=home, USERPROFILE=home, APPDATA=os.path.join(home, "AppData", "Roaming"),
                  LOCALAPPDATA=os.path.join(home, "AppData", "Local"))
for folder in (os.environ["APPDATA"], os.environ["LOCALAPPDATA"]):
    os.makedirs(folder, exist_ok=True)

results = []


def check(what, ok, detail=""):
    results.append({"check": what, "ok": bool(ok), "detail": str(detail)[:500]})
    print(("ok    " if ok else "FAIL  ") + what + (f"  ({detail})" if detail else ""), flush=True)


spec = importlib.util.spec_from_file_location("goop", os.path.join(root, "GoopLauncher.py"))
goop = importlib.util.module_from_spec(spec)
sys.modules["goop"] = goop
spec.loader.exec_module(goop)
from goop_app import common, system  # noqa: E402  (goop put its folder on sys.path)

# ---- the platform layer on its own ----
check("running on Windows", system.IS_WINDOWS, sys.platform)
lock_path = os.path.join(work, "test.lock")
first, second = system.lock_single_instance(lock_path), system.lock_single_instance(lock_path)
check("single-instance lock blocks a second copy", first is not None and second is None)
child = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], **system.new_group_kwargs())
time.sleep(1)
alive = system.signal_group(child.pid, "check")
system.signal_group(child.pid, "kill")
try:
    child.wait(15)
    stopped = True
except subprocess.TimeoutExpired:
    stopped = False
check("process groups: see and stop a running program", alive and stopped, f"alive={alive} stopped={stopped}")
link = os.path.join(work, "shortcut test", "Goop Launcher.lnk")
problem = system.create_windows_shortcut(link, sys.executable, '"x.py"', root, os.path.join(root, "assets", "goop_logo_256.png"))
check("Start menu shortcut can be made", not problem and os.path.isfile(link), problem)
# Performance readers: a program that starts a busy child holding about 80 MB.
busy = "import time; block = bytearray(80 * 1024 * 1024); end = time.time() + 20\nwhile time.time() < end: pass"
parent = subprocess.Popen([sys.executable, "-c", f"import subprocess, sys; subprocess.run([sys.executable, '-c', {busy!r}])"],
                          **system.new_group_kwargs())
time.sleep(4)
cpu_before, tree_before = system.windows_cpu_counters(), system.windows_process_tree_metrics(parent.pid)
time.sleep(2)
cpu_after, tree_after = system.windows_cpu_counters(), system.windows_process_tree_metrics(parent.pid)
raised, raised_again = system.windows_raise_tree_priority(parent.pid), system.windows_raise_tree_priority(parent.pid)
system.signal_group(parent.pid, "kill")
# Two Pythons, plus the hidden console host Windows gives each console program.
check("high priority reaches a program and what it starts", raised >= 2 and raised_again == 0,
      f"raised {raised}, then {raised_again}")
check("CPU time can be read", cpu_before and cpu_after and cpu_after[0] > cpu_before[0] >= cpu_before[1] >= 0,
      f"{cpu_before} -> {cpu_after}")
used, total, percent = system.windows_memory()
check("RAM use can be read", total and 0 < used <= total and 0 < percent <= 100, f"{used}/{total} ({percent})")
game_cpu = None
if tree_before[0] is not None and tree_after[0] is not None and cpu_after and cpu_before:
    game_cpu = (tree_after[0] - tree_before[0]) / (cpu_after[0] - cpu_before[0]) * (os.cpu_count() or 1) * 100
check("a started program's CPU and RAM include what it starts",
      game_cpu is not None and game_cpu > 50 and (tree_after[1] or 0) > 80 * 1024 * 1024,
      f"cpu={game_cpu and round(game_cpu)}% of a core, memory={tree_after[1]}")
from goop_app.wingpu import WindowsGpuCounters  # noqa: E402
gpu_counters = WindowsGpuCounters()
gpu_reads = [gpu_counters.read() for _ in range(2) if not time.sleep(1)]
check("graphics card counters read without errors (this machine may have no real card)", True,
      f"identity={WindowsGpuCounters.adapter_identity()} counters_open={not gpu_counters._failed} read={gpu_reads[-1]}")
vendor = system.windows_gpu_vendor()
check("graphics card maker can be read", isinstance(vendor, str), vendor or "(none on this machine)")
roots = system.windows_game_search_roots(root)
check("game search folders", isinstance(roots, list) and all(os.path.isdir(p) for p, _d in roots), roots[:6])
check("data folders are under LOCALAPPDATA", system.user_data_dir().startswith(os.environ["LOCALAPPDATA"]), system.user_data_dir())

# ---- the window ----
App = goop.GoopLauncher
errors = []
App.report_callback_exception = lambda self, et, ev, tb: errors.append("".join(traceback.format_exception(et, ev, tb)))
App._goop_dialog = lambda self, *a, **k: 0
App._ask_text = lambda self, *a, **k: "test"
print("starting Goop...", flush=True)
app = App()
print("Goop's window is up", flush=True)
check("pixel fonts loaded through Windows (GDI)", common.PIXEL_FONTS)
check("Windows port list", list(common.PRESETS) == [common.LARP_PRESET, "Vodka", "FoxHound", "Custom URL"], list(common.PRESETS))


def screenshot(name):
    try:
        from PIL import ImageGrab
        app.update()
        x, y = app.winfo_rootx(), app.winfo_rooty()
        ImageGrab.grab((x, y, x + app.winfo_width(), y + app.winfo_height())).save(os.path.join(OUT, f"{name}.png"))
    except Exception as exc:  # a missing screenshot shouldn't hide the real results
        check(f"screenshot {name}", False, exc)


def wait_for_operation(seconds):
    """Keep the window running until the current install/launch finishes."""
    end = time.time() + seconds
    while time.time() < end:
        app.update()
        if app.active_operation is None:
            return True
        time.sleep(0.1)
    return False


def run_all():
    try:
        run_checks()
    except Exception:
        check("the checks themselves", False, traceback.format_exc())
    finally:
        app.after(200, app.destroy)


def run_checks():
    app.state("normal")
    app.geometry("1280x800+0+0")
    for index, view in enumerate(list(app.views)):  # opening a page can add one (the game page)
        try:
            print(f"page {view}", flush=True)
            app.switch_view(view)
            app.update()
            time.sleep(0.5)
            screenshot(f"page-{index}")
        except Exception:
            errors.append(f"page {view}\n" + traceback.format_exc())
    # The page loop above takes well over the 1 s Goop waits before it starts watching for pads.
    import ctypes
    import threading
    try:
        ctypes.WinDLL("xinput1_4.dll")
        xinput_dll = "xinput1_4.dll"
    except OSError:
        xinput_dll = ""
    reader = [t for t in threading.enumerate() if getattr(t, "_target", None) == app._xinput_scan_loop]
    check("controller: XInput loads and Goop watches for pads",
          xinput_dll and reader and reader[0].is_alive() and app._gamepads == {},
          f"dll={xinput_dll or 'missing'} reader={'running' if reader else 'not running'} pads={app._gamepads}")
    # Frame recording: download PresentMon, start a recording, end it cleanly.
    try:
        csv_dir = os.path.join(work, "frames")
        os.makedirs(csv_dir)
        allowed = app._presentmon_allowed()
        recorder = app._start_presentmon({"cancel_requested": False}, csv_dir, {"game_scarlett_master.exe"})
        time.sleep(3)
        running = recorder is not None and recorder.poll() is None
        started = time.monotonic()
        app._stop_presentmon(recorder)
        check("PresentMon downloads, records and stops", allowed and running and recorder.poll() is not None,
              f"allowed={allowed} running={running} stopped in {time.monotonic() - started:.1f} s "
              f"exit={recorder and recorder.poll()} exe={os.path.isfile(app.PRESENTMON_EXE)}")
    except Exception:
        errors.append("PresentMon\n" + traceback.format_exc())
    # Notifications: a Windows toast goes out through PowerShell without an error.
    try:
        import winreg
        from goop_app.system import notify
        sender = notify("Goop check", "Notifications work", os.path.join(REPO, "assets", "goop_logo_256.png"))
        code = sender.wait(60) if sender else None
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Classes\AppUserModelId\GoopLauncher") as key:
            name = winreg.QueryValueEx(key, "DisplayName")[0]
        check("notifications: toast sent as Goop Launcher", code == 0 and name == "Goop Launcher",
              f"exit={code} name={name}")
    except Exception:
        errors.append("notifications\n" + traceback.format_exc())
    for key in ("port", "launch", "saves", "look", "troubleshoot"):
        try:
            app.switch_view("🧰 Setup", key)
            app.update()
            time.sleep(0.4)
            screenshot(f"setup-{key}")
        except Exception:
            errors.append(f"setup {key}\n" + traceback.format_exc())

    # Big screen fills the screen at a size made for it, whatever Windows' display scaling is.
    try:
        app.open_big_screen()
        for _ in range(30):
            app.update()
            time.sleep(0.1)
        from PIL import ImageGrab
        ImageGrab.grab().save(os.path.join(OUT, "big-screen.png"))
        scale = app._big_scale()
        cover_h = 480 * scale
        screen_h = app._big.winfo_height()
        check("big screen: the picked cover fits the screen", cover_h < screen_h * 0.6,
              f"scale={scale:.2f} cover={cover_h:.0f}px screen={app._big.winfo_width()}x{screen_h}")
        app.close_big_screen()
        app.update()
    except Exception:
        errors.append("big screen\n" + traceback.format_exc())

    # LarpCity: the right build for each maker's cards, from the real release list.
    try:
        releases = app._http_json(common.LARP_RELEASES_API)
        picks = {}
        for maker in ("nvidia", "amd", "intel-arc"):
            app._gpu_vendor = maker
            _release, asset = app._select_larp_release(releases, "Stable (recommended)")
            picks[maker] = (asset or {}).get("name", "")
        check("LarpCity build for NVIDIA is the default Windows one",
              "windows" in picks["nvidia"] and "amd" not in picks["nvidia"] and "arc" not in picks["nvidia"], picks["nvidia"])
        check("LarpCity build for AMD is the AMD one", "-amd-" in picks["amd"], picks["amd"])
        check("LarpCity build for Intel Arc is the Arc one", "-arc-" in picks["intel-arc"], picks["intel-arc"])
        del app._gpu_vendor
    except Exception:
        check("LarpCity release choice", False, traceback.format_exc())

    # Install LarpCity for real, through the same button a user presses.
    try:
        game_dir = os.path.join(work, "GTA VI")
        os.makedirs(game_dir)
        open(os.path.join(game_dir, "game_scarlett_master.exe"), "wb").close()
        app.game_folder_entry.delete(0, "end")
        app.game_folder_entry.insert(0, game_dir)
        app.game_exe_entry.delete(0, "end")
        app.game_exe_entry.insert(0, os.path.join(game_dir, "game_scarlett_master.exe"))
        app.preset_var.set(common.LARP_PRESET)
        app.auto_setup_selected_port()
        finished = wait_for_operation(600)
        entry = app.launch_file_entry.get()
        args = app.runner_args_entry.get()
        check("LarpCity installs", finished and entry.lower().endswith(os.path.join("bin", "larp.exe")), entry)
        check("LarpCity starts as larp.exe run ... --execute", args.startswith('run "{game_exe}" --execute --console'), args)
        check("LarpCity launches natively", app.launch_mode_var.get() == "Native", app.launch_mode_var.get())
        screenshot("after-larpcity-install")
    except Exception:
        check("LarpCity install", False, traceback.format_exc())

    # Play with two stand-in ports: a PowerShell script and a real .exe (Python itself).
    for label, launch_file, args in (
        ("PowerShell port", os.path.join(work, "fake_port.ps1"), ""),
        ("native .exe port", sys.executable, '-c "print(\'hello from a fake port\')"'),
    ):
        try:
            if launch_file.endswith(".ps1"):
                with open(launch_file, "w", encoding="utf-8") as handle:
                    handle.write("Write-Output 'hello from a fake port'\nexit 0\n")
            app.launch_file_entry.delete(0, "end")
            app.launch_file_entry.insert(0, launch_file)
            app.runner_args_entry.delete(0, "end")
            app.runner_args_entry.insert(0, args)
            app.launch_mode_var.set("Auto")
            before = len(open(common.LOG_FILE, encoding="utf-8", errors="replace").read()) if os.path.isfile(common.LOG_FILE) else 0
            app.run_runner()
            finished = wait_for_operation(120)
            log = open(common.LOG_FILE, encoding="utf-8", errors="replace").read()[before:] if os.path.isfile(common.LOG_FILE) else ""
            check(f"Play runs a {label}", finished and "hello from a fake port" in log, log[-400:])
        except Exception:
            check(f"Play with a {label}", False, traceback.format_exc())

    check("no errors in the window", not errors, "\n".join(errors)[-1500:])


app.after(1500, run_all)
app.mainloop()

for name in ("hidden-errors.log", "goop.log"):
    path = os.path.join(root, "logs", name)
    if os.path.isfile(path):
        shutil.copy(path, OUT)
with open(os.path.join(OUT, "results.json"), "w", encoding="utf-8") as handle:
    json.dump(results, handle, indent=2)
failed = [r["check"] for r in results if not r["ok"]]
print(f"\n{len(results) - len(failed)} of {len(results)} checks passed." + (f" Failed: {', '.join(failed)}" if failed else ""))
sys.exit(1 if failed else 0)
