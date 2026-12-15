"""Goop's self-test: opens every page and tries the session tools, failing on any error.

Run it from the repo:  python3 tests/smoke.py
It works on a copy of Goop in a temporary folder with a fake HOME, so your own
settings, saves and sessions are never touched. On a machine with no screen,
run it under a virtual one:  xvfb-run -a python3 tests/smoke.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SIZES = ("1024x640", "1280x720", "1920x1080")


def fake_session(started, duration, proton, upscaler):
    """A small made-up session that counts as real play (long enough, with FPS readings)."""
    fps = [{"elapsed_seconds": float(t), "fps": 50.0 + (t % 7)} for t in range(0, duration, 5)]
    return {
        "started_at": started, "port": "Test port", "duration_seconds": duration,
        "fps_samples": fps, "fps_average": 52.0, "runner_exit_code": 0, "stopped_by_user": True,
        "launch_configuration": {"console": "Series X", "resolution": "1440p", "proton": proton,
                                 "safe_environment": {"WINEESYNC": "1"}},
        "observed_game_settings": {"upscaler": f"{upscaler} (LARP_UPSCALER)"},
        "hardware_samples": [{"elapsed_seconds": 1.0, "gpu_percent": 90, "game_memory_bytes": 6 * 1024 ** 3}],
    }


# The part below runs inside the copied Goop, in a child process.
CHILD = r'''
import faulthandler, importlib.util, json, os, sys, traceback
faulthandler.dump_traceback_later(240, exit=True)  # if Goop hangs, show where, before the 300 s timeout
root = sys.argv[1]
spec = importlib.util.spec_from_file_location("goop", os.path.join(root, "GoopLauncher.py"))
goop = importlib.util.module_from_spec(spec); sys.modules["goop"] = goop; spec.loader.exec_module(goop)
App = goop.GoopLauncher
errors = []
App.report_callback_exception = lambda self, et, ev, tb: errors.append("".join(traceback.format_exception(et, ev, tb)))
App._goop_dialog = lambda self, *a, **k: 0          # "Yes" in Goop's own message boxes
App._ask_text = lambda self, *a, **k: "tried DLSS"   # what you'd type in the label box
app = App()
sizes = json.loads(sys.argv[2])
steps = [(size, name) for size in sizes for name in app.views]
checks = []

def check(what, ok):
    checks.append((what, bool(ok)))

def step(i=0):
    if i >= len(steps):
        return app.after(500, controller)
    size, name = steps[i]
    try:
        (sys.platform != "win32" and app.attributes("-zoomed", False)); app.state("normal"); app.geometry(size); app.switch_view(name); app.update()
    except Exception:
        errors.append(f"{size} {name}\n" + traceback.format_exc())
    app.after(300, step, i + 1)

def controller():
    # Walk every page with the controller highlight: each must have controls to reach.
    try:
        app.geometry("1280x800"); app._pad_state(); app._pad_set_mode(True)
        for name in app.GAMEPAD_PAGES:
            app._pad_switch(name); app.update(); app.after(150); app.update()
            for step in (1,) * 25 + (-1,) * 25:
                app._pad_move(0, step)
            app.update()
            check(f"controller reaches controls on {name}", app._pad_current() is not None)
        app._pad_set_mode(False)
    except Exception:
        errors.append(traceback.format_exc())
    app.after(300, sessions)

def sessions():
    try:
        app.show_game_detail(app.GTA_ID); app.update()
        check("playtime total shows", app._gta_detail_game()["play_seconds"] == 1500 + 2400)
        check("GTA VI page has a status line", bool(app._gta_status and app._gta_status[0]))
        app.switch_view("📊 Performance"); app.update()
        check("two sessions listed", len(app.benchmark_history_items) == 2)
        changes = app.perf_changes.cget("text")
        check("changes name Proton", "Proton 9 → 10" in changes)
        check("changes name the upscaler", "Upscaler fsr → dlss" in changes)
        app.label_history_session(); app.update()
        check("label shows", "tried DLSS" in app.perf_meta.cget("text"))
        app.delete_history_session(); app.update()
        check("delete removes one", len(app.benchmark_history_items) == 1)
        check("best settings asks for more sessions", "play a few sessions" in app.perf_best.cget("text"))
    except Exception:
        errors.append(traceback.format_exc())
    app.after(1000, finish)

def finish():
    for what, ok in checks:
        print(("ok    " if ok else "FAIL  ") + what)
    for error in errors:
        print(error)
    app.destroy()
    sys.exit(1 if errors or not all(ok for _w, ok in checks) else 0)

App.save_config = lambda self, *a, **k: None
app.after(2000, step)
app.mainloop()
'''


def run(label, setup=None, sizes=SIZES):
    with tempfile.TemporaryDirectory(prefix="goop-test-") as tmp:
        root, home = os.path.join(tmp, "goop"), os.path.join(tmp, "home")
        os.makedirs(home)
        os.makedirs(os.path.join(root, "performance", "sessions"))
        shutil.copy(os.path.join(REPO, "GoopLauncher.py"), root)
        shutil.copytree(os.path.join(REPO, "assets"), os.path.join(root, "assets"))
        shutil.copytree(os.path.join(REPO, "goop_app"), os.path.join(root, "goop_app"),
                        ignore=shutil.ignore_patterns("__pycache__"))
        sessions = os.path.join(root, "performance", "sessions")
        for name, data in (("a.json", fake_session("2026-12-10T20:00:00+00:00", 1500, "9", "fsr")),
                           ("b.json", fake_session("2026-12-11T20:00:00+00:00", 2400, "10", "dlss"))):
            with open(os.path.join(sessions, name), "w", encoding="utf-8") as handle:
                json.dump(data, handle)
        if setup:
            setup(root)
        env = dict(os.environ, HOME=home, XDG_DATA_HOME=os.path.join(home, ".local", "share"))
        # Windows finds the user's folders through these instead of HOME.
        env.update(USERPROFILE=home, APPDATA=os.path.join(home, "AppData", "Roaming"),
                   LOCALAPPDATA=os.path.join(home, "AppData", "Local"))
        # Keep finding CustomTkinter when it was installed with pip --user under the real HOME.
        import site
        env["PYTHONPATH"] = os.pathsep.join(filter(None, [site.getusersitepackages(), env.get("PYTHONPATH")]))
        env["PYTHONIOENCODING"] = "utf-8"  # page names have emoji; Windows' default encoding can't print them
        result = subprocess.run([sys.executable, "-c", CHILD, root, json.dumps(sizes)], env=env,
                                capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
        print(f"== {label}: {'passed' if result.returncode == 0 else 'FAILED'}")
        print(result.stdout.strip())
        if result.returncode:
            print(result.stderr.strip()[-3000:])
        return result.returncode == 0


def broken_config(root):
    with open(os.path.join(root, "config.json"), "w", encoding="utf-8") as handle:
        handle.write('{"theme": "Slime", broken')


if __name__ == "__main__":
    results = [
        run("fresh install, every page at three sizes"),
        run("broken config.json", broken_config, sizes=SIZES[1:2]),
    ]
    sys.exit(0 if all(results) else 1)
