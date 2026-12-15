"""Fast checks of Goop's number crunching and parsing. Run: python3 tests/test_logic.py"""
import json
import os
import shutil
import sys
import tempfile
import types
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from goop_app import common  # noqa: E402
# Errors the tests cause on purpose go to a throwaway file, not the real logs/hidden-errors.log.
_ERRORS_DIR = tempfile.mkdtemp(prefix="goop-test-errors-")
common.HIDDEN_ERRORS_FILE = os.path.join(_ERRORS_DIR, "hidden-errors.log")
from goop_app.metrics import Metrics  # noqa: E402
from goop_app.updates import Updates  # noqa: E402
from goop_app.controller import Controller  # noqa: E402
from goop_app.performance import PerformancePage  # noqa: E402
from goop_app.launch import Launching  # noqa: E402
from goop_app.troubleshoot import _last_output_lines  # noqa: E402
from goop_app.mods_saves import ModsAndSaves  # noqa: E402
from goop_app.setup import SetupPage  # noqa: E402
from goop_app.settings import _clean_config  # noqa: E402
from goop_app.install import Installing  # noqa: E402
from goop_app import library  # noqa: E402
from goop_app import cloud_saves  # noqa: E402
from goop_app import thunderstore as ts  # noqa: E402
from goop_app.game_context import GameContext  # noqa: E402


class TestMangohudNumber(unittest.TestCase):
    """Test Metrics._mangohud_number with various inputs."""

    def test_none_and_empty(self):
        self.assertIsNone(Metrics._mangohud_number(None))
        self.assertIsNone(Metrics._mangohud_number(""))
        self.assertIsNone(Metrics._mangohud_number("   "))

    def test_invalid_strings(self):
        for val in ("N/A", "na", "none", "-", "nan", "inf", "infinity"):
            self.assertIsNone(Metrics._mangohud_number(val))

    def test_valid_numbers(self):
        self.assertEqual(Metrics._mangohud_number("42.5"), 42.5)
        self.assertEqual(Metrics._mangohud_number("  42.5  "), 42.5)
        self.assertEqual(Metrics._mangohud_number(42), 42.0)
        self.assertIsNone(Metrics._mangohud_number("abc"))


class TestPerformanceExtras(unittest.TestCase):
    """The play time total and the before/after FPS line on the Performance page."""

    def page(self, items):
        page = PerformancePage.__new__(PerformancePage)
        page.benchmark_history_items = items
        page._safe_number = Metrics._safe_number
        return page

    def test_play_time_total(self):
        page = self.page([{"duration_seconds": 3600 + 300}, {"duration_seconds": 1500}, {"duration_seconds": None},
                          {"duration_seconds": float("nan")}, {"duration_seconds": True}])
        self.assertEqual(page._play_time_text(), "1h 30m played · 2 sessions")
        self.assertEqual(self.page([{"duration_seconds": 40}])._play_time_text(), "40s played · 1 session")
        self.assertEqual(self.page([])._play_time_text(), "")

    def session(self, path, avg, resolution):
        return {"path": path, "benchmark_fps_average": avg,
                "session": {"launch_configuration": {"resolution": resolution}}}

    def view(self, page, summary):
        return {"live": False, "avg": summary["benchmark_fps_average"], "summary": summary}

    def test_compare_after_a_change(self):
        new, old = self.session("b", 68.0, "1080p"), self.session("a", 60.0, "1440p")
        page = self.page([new, old])
        self.assertEqual(page._perf_compare_line(self.view(page, new)), "8 FPS more than before the change.")

    def test_no_compare_without_a_change(self):
        new, old = self.session("b", 68.0, "1440p"), self.session("a", 60.0, "1440p")
        page = self.page([new, old])
        self.assertEqual(page._perf_compare_line(self.view(page, new)), "")


class TestSecondFeatureRound(unittest.TestCase):
    """Game update notice, free space, mod sets, starting preset and the copied session text."""

    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.dir, True)

    def test_game_update_is_noticed_once(self):
        exe = os.path.join(self.dir, "game_scarlett_master.exe")
        with open(exe, "wb") as handle:
            handle.write(b"a")
        state = types.SimpleNamespace(GAME_STATE_FILE=os.path.join(self.dir, "state", "game_version.json"))
        check = lambda: Launching._game_was_updated(state, exe)
        self.assertEqual((check(), check()), (False, False))  # first Play just remembers it
        with open(exe, "ab") as handle:
            handle.write(b"b")
        self.assertEqual((check(), check()), (True, False))

    def test_free_space(self):
        common.require_free_space(self.dir, 1024, "a small file")
        with self.assertRaisesRegex(RuntimeError, "Not enough free space for a huge file"):
            common.require_free_space(os.path.join(self.dir, "not", "made"), 10 ** 18, "a huge file")

    def test_mod_set_switches_exactly_those_mods(self):
        on, off = os.path.join(self.dir, "mods"), os.path.join(self.dir, "mods (disabled)")
        for folder, names in ((on, ("A.asi", "B.asi")), (off, ("C.asi",))):
            os.makedirs(folder)
            for name in names:
                open(os.path.join(folder, name), "w").close()
        page = types.SimpleNamespace(_mods_dirs=lambda: (on, off))
        self.assertEqual(ModsAndSaves._apply_mod_set(page, {"A.asi", "C.asi", "Gone.asi"}), (1, 1, ["Gone.asi"], []))
        self.assertEqual(sorted(os.listdir(on)), ["A.asi", "C.asi"])

    def test_preset_for_graphics_memory(self):
        gib = 1024 ** 3
        self.assertEqual([SetupPage._preset_for_vram(v) for v in (None, 4 * gib, 8 * gib, 16 * gib)],
                         [None, "Performance", "Balanced", "Quality"])


class TestPercentileNearestRank(unittest.TestCase):
    """Test Metrics._percentile_nearest_rank with sorted and unsorted inputs."""

    def test_empty(self):
        self.assertIsNone(Metrics._percentile_nearest_rank([], 0.5))

    def test_basic(self):
        values = [3, 1, 4, 1, 5]
        self.assertEqual(Metrics._percentile_nearest_rank(values, 0.0), 1)
        self.assertEqual(Metrics._percentile_nearest_rank(values, 0.5), 3)
        self.assertEqual(Metrics._percentile_nearest_rank(values, 1.0), 5)


class TestSafeNumber(unittest.TestCase):
    """Test Metrics._safe_number for numeric and non-numeric inputs."""

    def test_numeric(self):
        self.assertEqual(Metrics._safe_number(10), 10)
        self.assertEqual(Metrics._safe_number(3.14), 3.14)

    def test_non_numeric_and_bool(self):
        self.assertIsNone(Metrics._safe_number("10"))
        self.assertIsNone(Metrics._safe_number(True))
        self.assertIsNone(Metrics._safe_number(False))

    def test_infinite_and_nan(self):
        self.assertIsNone(Metrics._safe_number(float("inf")))
        self.assertIsNone(Metrics._safe_number(float("nan")))


class TestOnePercentLow(unittest.TestCase):
    """Test Metrics._one_percent_low priority and edge cases."""

    def test_mangohud_source(self):
        mango = {"confidence_eligible": True, "one_percent_low_fps": 55}
        fps, src = Metrics._one_percent_low([], [], mango)
        self.assertAlmostEqual(fps, 55)
        self.assertEqual(src, common.FRAME_RECORDER)  # PresentMon on Windows

    def test_p99_source(self):
        p99_ms = [10, 20, 30]
        fps, src = Metrics._one_percent_low(p99_ms, [])
        expected = 1000.0 / (sum(p99_ms) / len(p99_ms))
        self.assertAlmostEqual(fps, expected)
        self.assertEqual(src, "the port's frame times")

    def test_p99_source_with_non_positive(self):
        p99_ms = [0, -5, 10]
        fps, src = Metrics._one_percent_low(p99_ms, [])
        self.assertAlmostEqual(fps, 1000.0 / 10.0)
        self.assertEqual(src, "the port's frame times")

    def test_fps_readings_source(self):
        fps_values = list(range(1, 31))  # 30 values
        fps, src = Metrics._one_percent_low([], fps_values)
        slowest = sorted(fps_values)[:max(1, len(fps_values) // 100)]
        expected = sum(slowest) / len(slowest)
        self.assertAlmostEqual(fps, expected)
        self.assertEqual(src, "FPS readings")

    def test_fps_readings_insufficient(self):
        fps_values = list(range(1, 20))  # 19 values
        fps, src = Metrics._one_percent_low([], fps_values)
        self.assertIsNone(fps)
        self.assertIsNone(src)

    def test_no_data(self):
        fps, src = Metrics._one_percent_low([], [])
        self.assertIsNone(fps)
        self.assertIsNone(src)


class TestSessionWasPlayed(unittest.TestCase):
    """Test Metrics._session_was_played for duration and sample checks."""

    def test_too_short(self):
        session = {"duration_seconds": 100, "fps_samples": [], "hardware_samples": []}
        self.assertFalse(Metrics._session_was_played(session))

    def test_long_with_fps(self):
        session = {"duration_seconds": 200,
                   "fps_samples": [{"fps": 60}],
                   "hardware_samples": []}
        self.assertTrue(Metrics._session_was_played(session))

    def test_long_with_game_memory(self):
        session = {"duration_seconds": 200,
                   "fps_samples": [],
                   "hardware_samples": [{"game_memory_bytes": 2 * 1024**3}]}
        self.assertTrue(Metrics._session_was_played(session))

    def test_long_with_neither(self):
        session = {"duration_seconds": 200,
                   "fps_samples": [],
                   "hardware_samples": [{"game_memory_bytes": 512 * 1024**2}]}
        self.assertFalse(Metrics._session_was_played(session))


class TestNaturalKey(unittest.TestCase):
    """Test common._natural_key sorting behavior."""

    def test_sorting(self):
        items = ["GE-Proton10-1", "GE-Proton9-2"]
        sorted_items = sorted(items, key=common._natural_key)
        self.assertEqual(sorted_items, ["GE-Proton9-2", "GE-Proton10-1"])


class TestScrubHome(unittest.TestCase):
    """Test common._scrub_home for strings, lists, and dicts."""

    def test_string(self):
        home = os.path.expanduser("~")
        path = f"{home}/Documents"
        scrubbed = common._scrub_home(path)
        self.assertEqual(scrubbed, f"~{path[len(home):]}")

    def test_list(self):
        home = os.path.expanduser("~")
        data = [f"{home}/a", "b", f"{home}/c"]
        scrubbed = common._scrub_home(data)
        expected = [f"~{home[len(home):]}/a", "b", f"~{home[len(home):]}/c"]
        self.assertEqual(scrubbed, expected)

    def test_dict(self):
        home = os.path.expanduser("~")
        data = {"key1": f"{home}/x", "key2": "y"}
        scrubbed = common._scrub_home(data)
        expected = {"key1": f"~{home[len(home):]}/x", "key2": "y"}
        self.assertEqual(scrubbed, expected)

    def test_non_string(self):
        data = 42
        self.assertEqual(common._scrub_home(data), 42)


class TestParseEnvText(unittest.TestCase):
    """Test common._parse_env_text for various line formats and warnings."""

    def test_basic_parsing(self):
        text = """
        export PATH="/usr/bin"
        NOEQUALS
        # comment
        KEY='value'
        1BAD=1
        """
        vars_, warnings = common._parse_env_text(text)
        self.assertIn("PATH", vars_)
        self.assertEqual(vars_["PATH"], "/usr/bin")
        self.assertIn("KEY", vars_)
        self.assertEqual(vars_["KEY"], "value")
        self.assertIn("Ignored malformed environment entry: NOEQUALS", warnings)
        self.assertIn("Ignored invalid environment variable name: 1BAD", warnings)
        self.assertNotIn("NOEQUALS", vars_)
        self.assertNotIn("1BAD", vars_)

    def test_quotes_and_spaces(self):
        text = "VAR='quoted value'\nANOTHER=\"double quoted\""
        vars_, warnings = common._parse_env_text(text)
        self.assertEqual(vars_["VAR"], "quoted value")
        self.assertEqual(vars_["ANOTHER"], "double quoted")
        self.assertEqual(warnings, [])


class TestParseLaunchOptions(unittest.TestCase):
    """Test common._parse_launch_options for known and unknown flags."""

    def test_empty(self):
        opts = common._parse_launch_options([])
        self.assertFalse(opts["play"])
        self.assertIsNone(opts["console"])
        self.assertFalse(opts["exit_on_close"])

    def test_known_flags(self):
        opts = common._parse_launch_options(["--play", "--console", "x", "--exit-on-close"])
        self.assertTrue(opts["play"])
        self.assertEqual(opts["console"], "Series X")
        self.assertTrue(opts["exit_on_close"])

    def test_unknown_flags(self):
        opts = common._parse_launch_options(["--unknown", "--play"])
        self.assertTrue(opts["play"])
        self.assertIsNone(opts["console"])
        self.assertFalse(opts["exit_on_close"])


class TestUpdatesCheckLarpUpdate(unittest.TestCase):
    """Test Updates._check_larp_update for tag comparison and error handling."""

    def _make_fake(self, tag, http_json_func=None):
        fake = types.SimpleNamespace(
            _http_json=lambda url: [],
            _select_larp_release=lambda releases, channel: ({"tag_name": tag}, {"name": "x.zip"}),
            log=lambda text: None
        )
        if http_json_func:
            fake._http_json = http_json_func
        return fake

    def test_no_update_when_tag_smaller(self):
        fake = self._make_fake("v1.1.12")
        Updates._check_larp_update(fake, "v1.3.0", "stable")
        self.assertFalse(hasattr(fake, "_port_update"))

    def test_update_when_tag_larger(self):
        fake = self._make_fake("v1.3.0")
        Updates._check_larp_update(fake, "v1.1.12", "stable")
        self.assertTrue(hasattr(fake, "_port_update"))
        self.assertEqual(fake._port_update["version"], "v1.3.0")

    def test_no_update_when_same_version(self):
        fake = self._make_fake("v1.3.0")
        Updates._check_larp_update(fake, "v1.3.0", "stable")
        self.assertFalse(hasattr(fake, "_port_update"))

    def test_update_numeric_comparison(self):
        fake = self._make_fake("v1.10.0")
        Updates._check_larp_update(fake, "v1.9.0", "stable")
        self.assertTrue(hasattr(fake, "_port_update"))
        self.assertEqual(fake._port_update["version"], "v1.10.0")

    def test_http_json_error(self):
        def raise_os(url):
            raise OSError("network")
        fake = self._make_fake("v1.3.0", http_json_func=raise_os)
        retries = []
        fake._retry_update_check = retries.append
        Updates._check_larp_update(fake, "v1.1.12", "stable")
        self.assertFalse(hasattr(fake, "_port_update"))
        self.assertEqual(retries, ["_start_port_update_check"])  # offline: look again later


class TestCleanConfig(unittest.TestCase):
    """A hand-edited or damaged config.json must never stop Goop from opening."""

    def test_wrong_types_are_dropped_or_read_as_on_off(self):
        cfg = _clean_config({"game_exe": None, "path": 9, "env": "A=1\x00", "theme": ["Slime"], "shader_cache_gb": 12,
                             "benchmark_warmup_seconds": [], "use_mangohud": "no", "pixel_text": "TRUE", "shader_cache": 1,
                             "setup_complete": "maybe", "wine": None, "something_new": {"kept": True}})
        self.assertEqual(cfg, {"env": "A=1", "shader_cache_gb": "12", "use_mangohud": False, "pixel_text": True,
                               "shader_cache": True, "something_new": {"kept": True}})


class TestSafeExtract(unittest.TestCase):
    """Restoring a backup or unpacking a port: all or nothing."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.dest = os.path.join(self.tmp, "saves")
        os.makedirs(self.dest)
        with open(os.path.join(self.dest, "slot1.sav"), "wb") as handle:
            handle.write(b"MY SAVE" * 1000)
        self.zip = os.path.join(self.tmp, "b.zip")

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def slot1(self):
        with open(os.path.join(self.dest, "slot1.sav"), "rb") as handle:
            return handle.read()

    def test_good_archive_replaces_files(self):
        import zipfile
        with zipfile.ZipFile(self.zip, "w") as archive:
            archive.writestr("slot1.sav", "restored")
            archive.writestr("sub/dir/run.sh", "#!/bin/sh")
        Installing._safe_extract_zip(self.zip, self.dest)
        self.assertEqual(self.slot1(), b"restored")
        self.assertTrue(os.access(os.path.join(self.dest, "sub", "dir", "run.sh"), os.X_OK) or os.name == "nt")
        self.assertEqual(sorted(os.listdir(self.dest)), ["slot1.sav", "sub"])  # no staging folder left

    def test_bad_entry_changes_nothing(self):
        import zipfile
        with zipfile.ZipFile(self.zip, "w") as archive:
            archive.writestr("slot2.sav", "new")
            archive.writestr("../escape.txt", "x")
        with self.assertRaises(RuntimeError):
            Installing._safe_extract_zip(self.zip, self.dest)
        self.assertEqual(sorted(os.listdir(self.dest)), ["slot1.sav"])

    def test_damaged_archive_keeps_the_old_save(self):
        import zipfile
        with zipfile.ZipFile(self.zip, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("slot1.sav", b"RESTORED DATA " * 50000)
        with open(self.zip, "rb") as handle:
            data = bytearray(handle.read())
        data[len(data) // 2:len(data) // 2 + 200] = bytes(range(200))
        with open(self.zip, "wb") as handle:
            handle.write(data)
        with self.assertRaises(Exception):
            Installing._safe_extract_zip(self.zip, self.dest)
        self.assertEqual(self.slot1(), b"MY SAVE" * 1000)
        self.assertEqual(sorted(os.listdir(self.dest)), ["slot1.sav"])


class TestBackupWhilePlaying(unittest.TestCase):
    """A save the game swaps or locks mid-backup must not sink the whole backup."""

    def make(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp, True)
        saves = os.path.join(tmp, "saves")
        os.makedirs(saves)
        for name in ("slot1.sav", "slot2.sav", "temp.sav"):
            with open(os.path.join(saves, name), "w") as handle:
                handle.write(name)
        logs = []
        fake = types.SimpleNamespace(SAVE_BACKUP_DIR=os.path.join(tmp, "backups"), SAVE_BACKUP_MAX_BYTES=10 ** 9,
                                     AUTO_BACKUPS_KEPT=5, PLAY_BACKUPS_KEPT=5, log=logs.append,
                                     _save_dir=lambda: saves, _is_game_related_folder=lambda folder: True)
        return fake, saves, logs

    def test_vanished_and_locked_files_are_skipped(self):
        import zipfile
        from unittest import mock
        fake, saves, logs = self.make()
        real_write = zipfile.ZipFile.write

        def write(archive, path, arcname=None, *a, **k):
            if path.endswith("temp.sav"):
                raise FileNotFoundError(path)
            if path.endswith("slot2.sav"):
                raise PermissionError(path)
            return real_write(archive, path, arcname, *a, **k)
        with mock.patch.object(zipfile.ZipFile, "write", write):
            backup = ModsAndSaves.backup_saves(fake, "playing", saves)
        with zipfile.ZipFile(backup) as archive:
            self.assertEqual(archive.namelist(), ["slot1.sav"])
        self.assertTrue(any("slot2.sav" in line for line in logs))


class TestCrashOutput(unittest.TestCase):
    """The game's last lines shown in the crash dialog."""

    def test_last_lines_are_cleaned(self):
        lines = ["starting", "", "\x1b[31merror: no vulkan device\x1b[0m", "-----", "   ", "x" * 200, None]
        self.assertEqual(_last_output_lines(lines, count=2, width=10), ["error: no…", "xxxxxxxxxx…"])
        self.assertEqual(_last_output_lines(None), [])


class TestXInput(unittest.TestCase):
    """The Windows controller reader, fed by a fake XInput that plays back pad states."""

    def run_frames(self, frames):
        import ctypes
        calls = []

        class FakePad(Controller):
            closing = False
            _gamepads = {}

            def _ui_call(self, func):
                func()

            def log(self, text):
                calls.append(("log", text))
                self.closing = True  # an unplugged slot is only checked again after 3 s: stop here

            def _gamepad_connected(self, name):
                calls.append(("connected", name))

            def _gamepad_button(self, code):
                calls.append(("button", code))

            def _gamepad_axis(self, code, direction):
                calls.append(("axis", code, direction))

        pad = FakePad.__new__(FakePad)
        pad._gamepads = {}
        frames = list(frames)

        def get_state(slot, state_ref):
            if slot != 0:
                return 1167  # ERROR_DEVICE_NOT_CONNECTED
            if not frames:
                pad.closing = True
                return 1167
            frame = frames.pop(0)
            if frame is None:
                return 1167
            gamepad = state_ref._obj.Gamepad
            gamepad.wButtons, gamepad.sThumbLX, gamepad.sThumbLY = frame
            return 0

        fake_dll = types.SimpleNamespace(XInputGetState=get_state)
        had = hasattr(ctypes, "WinDLL")
        old = getattr(ctypes, "WinDLL", None)
        ctypes.WinDLL = lambda name: fake_dll
        try:
            pad._xinput_scan_loop()
        finally:
            if had:
                ctypes.WinDLL = old
            else:
                del ctypes.WinDLL
        return calls

    def test_press_move_and_unplug(self):
        calls = self.run_frames([
            (0x1000, 0, 0),       # connect with A already held: not a press
            (0, 0, 0),            # A released
            (0x1000, 0, 0),       # A pressed
            (0x1000, 0, 32767),   # left stick pushed up
            (0x0008, 0, 0),       # stick back, D-pad right, A released
            None,                 # unplugged
        ])
        self.assertEqual(calls, [
            ("connected", "Xbox controller 1"),
            ("button", Controller.PAD_A),
            ("axis", 0x01, -1),
            ("axis", 0x10, 1),
            ("axis", 0x01, 0),
            ("axis", 0x10, 0),  # unplugged with D-pad right held: released, so the highlight stops
            ("log", "🎮 Xbox controller 1 disconnected."),
        ])


class TestLinuxPadUnplug(unittest.TestCase):
    """The Linux controller reader: a direction held while the pad disconnects gets released."""

    def test_held_direction_released(self):
        import struct
        calls = []
        pad = types.SimpleNamespace(closing=False, _gamepads={"/dev/input/js9": "Pad"},
                                    _ui_call=lambda func: func(), log=lambda text: calls.append(("log", text)),
                                    _gamepad_button=lambda code: calls.append(("button", code)),
                                    _gamepad_axis=lambda code, d: calls.append(("axis", code, d)))
        read_fd, write_fd = os.pipe()
        os.write(write_fd, struct.pack("IhBB", 0, 32767, 0x02, 0))  # axis 0 pushed right, then unplugged
        os.close(write_fd)
        axis_codes = bytes([0x10] + [0] * 63)
        Controller._gamepad_read_loop(pad, "/dev/input/js9", os.fdopen(read_fd, "rb", buffering=0), axis_codes, (0,) * 512)
        self.assertEqual(calls, [("axis", 0x10, 1), ("axis", 0x10, 0), ("log", "🎮 Pad disconnected.")])


class TestPresentMonCsv(unittest.TestCase):
    """PresentMon's per-program CSV files go through the same importer as MangoHud's."""

    def test_game_file_wins_and_warmup_is_skipped(self):
        import tempfile
        header = "Application,ProcessID,SwapChainAddress,Runtime,SyncInterval,PresentFlags,AllowsTearing,PresentMode,TimeInSeconds,MsBetweenPresents,MsBetweenDisplayChange\n"
        with tempfile.TemporaryDirectory() as folder:
            with open(os.path.join(folder, "frames-game_scarlett_master.exe-1234.csv"), "w") as game:
                game.write(header)
                for _ in range(100):  # 1 s of warm-up at 100 FPS
                    game.write("game_scarlett_master.exe,1234,0x1,DXGI,0,0,1,Hardware: Independent Flip,0,10.0,10.0\n")
                for index in range(1000):  # then 60 FPS with one slow frame in each 100
                    frame_ms = 50.0 if index % 100 == 0 else 16.0
                    game.write(f"game_scarlett_master.exe,1234,0x1,DXGI,0,0,1,Hardware: Independent Flip,0,{frame_ms},NA\n")
            with open(os.path.join(folder, "frames-launcher.exe-99.csv"), "w") as helper:
                helper.write(header)
                for _ in range(5000):
                    helper.write("launcher.exe,99,0x2,DXGI,1,0,0,Composed: Flip,0,5.0,5.0\n")
            helpers = types.SimpleNamespace(_mangohud_number=Metrics._mangohud_number, _percentile_nearest_rank=Metrics._percentile_nearest_rank)
            result = Metrics._import_mangohud_csv(helpers, {"mangohud_csv_dir": folder, "benchmark_warmup_seconds": 1})
        self.assertEqual(result["csv_file"], "frames-game_scarlett_master.exe-1234.csv")
        self.assertEqual(result["frame_time_samples"], 1000)
        self.assertAlmostEqual(result["one_percent_low_fps"], 20.0)
        self.assertEqual(result["p95_frame_ms"], 16.0)


class TestAddModZip(unittest.TestCase):
    """Adding ZIP mods: wrapper folders unwrap, damaged ZIPs leave nothing behind."""

    def test_unwrap_and_damaged(self):
        import time
        import zipfile
        from goop_app import mods_saves
        root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, root, True)
        mods = os.path.join(root, "mods")
        os.makedirs(mods)
        wrap, flat, bad = (os.path.join(root, n) for n in ("Wrap.zip", "Flat.zip", "Bad.zip"))
        with zipfile.ZipFile(wrap, "w") as z:
            z.writestr("Wrap/Wrap", "x")  # same name as its folder
            z.writestr("Wrap/b.txt", "y")
        with zipfile.ZipFile(flat, "w") as z:
            z.writestr("a.asi", "x")
        with open(bad, "wb") as handle:
            handle.write(b"PK\x03\x04garbage")
        fake = types.SimpleNamespace(_mods_busy=False, _safe_extract_zip=Installing._safe_extract_zip,
                                     _mods_dirs=lambda: (mods, mods + " (disabled)"), log=lambda m: None,
                                     _ui_call=lambda f: f(), refresh_mods=lambda: None)
        errors = []
        patches = {"askopenfilenames": (mods_saves.filedialog, lambda **k: [wrap, flat, bad]),
                   "askyesnocancel": (mods_saves.messagebox, lambda *a, **k: True),
                   "showerror": (mods_saves.messagebox, lambda *a, **k: errors.append(a))}
        for name, (module, func) in patches.items():
            self.addCleanup(setattr, module, name, getattr(module, name))
            setattr(module, name, func)
        ModsAndSaves.add_mods(fake)
        deadline = time.time() + 10
        while fake._mods_busy and time.time() < deadline:
            time.sleep(0.02)
        self.assertEqual(sorted(os.listdir(mods)), ["Flat", "Wrap"])
        self.assertEqual(sorted(os.listdir(os.path.join(mods, "Wrap"))), ["Wrap", "b.txt"])
        self.assertEqual(os.listdir(os.path.join(mods, "Flat")), ["a.asi"])
        self.assertEqual(len(errors), 1)


class TestLibrary(unittest.TestCase):
    """The game library: saving, Steam files and launch commands."""

    def test_parse_vdf(self):
        text = '"libraryfolders"\n{\n "0"\n {\n  "path" "/s/Steam" // note\n  "apps" { "10" "1" }\n }\n}\n"k" "a \\"q\\" b"'
        data = library.parse_vdf(text)
        self.assertEqual(data["libraryfolders"]["0"]["path"], "/s/Steam")
        self.assertEqual(data["libraryfolders"]["0"]["apps"], {"10": "1"})
        self.assertEqual(data["k"], 'a "q" b')

    def test_save_and_load(self):
        folder = tempfile.mkdtemp()
        try:
            path = os.path.join(folder, "library.json")
            game = library.new_game("Test", "/bin/true")
            library.save_library([game], path)
            self.assertEqual(library.load_library(path), [game])
            with open(path, "w") as handle:
                handle.write('{"games": [{"id": "x", "name": "Old"}, 5, {"name": "no id"}]}')
            loaded = library.load_library(path)
            self.assertEqual([g["name"] for g in loaded], ["Old"])
            self.assertEqual(loaded[0]["run_with"], "Native")  # missing keys are filled in
            with open(path, "w") as handle:
                handle.write("not json")
            self.assertEqual(library.load_library(path), [])
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    @unittest.skipIf(library.IS_WINDOWS, "Linux programs and Wine")
    def test_build_command(self):
        game = library.new_game("My Game!", "/bin/true", "Native")
        game["args"] = '--fast "two words"'
        command, env, cwd, error = library.build_command(game)
        self.assertIsNone(error)
        self.assertEqual(command, ["/bin/true", "--fast", "two words"])
        self.assertEqual(cwd, "/bin")
        game["args"] = '"open'
        self.assertIsNotNone(library.build_command(game)[3])
        game["args"], game["run_with"], game["env"] = "", "Wine", "FOO=1\nWINEPREFIX=/elsewhere"
        command, env, _cwd, error = library.build_command(game, wine="/usr/bin/wine")
        self.assertEqual(command, ["/usr/bin/wine", "/bin/true"])
        self.assertEqual(env["FOO"], "1")
        self.assertTrue(env["WINEPREFIX"].endswith("my-game-" + game["id"][:6]))  # the game keeps its own prefix
        self.assertEqual(library.build_command(game, wine="")[3], "Wine isn't installed.")
        game["run_with"], game["steam_appid"] = "Steam", "570"
        self.assertTrue(library.build_command(game)[0][-1].endswith("steam://rungameid/570"))
        game["exe"], game["run_with"] = "/no/such/game", "Native"
        self.assertIn("wasn't found", library.build_command(game)[3])

    def test_play_time(self):
        self.assertEqual([library.format_play_time(t) for t in (0, None, 30, 600, 3600, 3725)],
                         ["Never played", "Never played", "< 1 min", "10 min", "1 h", "1 h 2 min"])

    def test_play_time_days(self):
        import datetime
        game = {'play_seconds': 100}
        start = datetime.datetime(2026, 3, 10, 23, 30)
        start_ts = start.timestamp()
        end_ts = start_ts + 3600  # crosses midnight
        library.add_play_time(game, start_ts, end_ts)
        self.assertEqual(game['play_seconds'], 3700)
        self.assertEqual(game['play_days'], {'2026-03-10': 1800, '2026-03-11': 1800})
        days = library.play_time_days(game, 3, today=datetime.date(2026, 3, 11))
        self.assertEqual([s for _d, s in days], [0, 1800, 1800])
        self.assertEqual(days[-1][0], datetime.date(2026, 3, 11))
        library.add_play_time(game, end_ts, start_ts)  # reversed timestamps
        self.assertEqual(game['play_seconds'], 3700)


class LibraryFilterTests(unittest.TestCase):
    def _g(self, name, run_with="Native", favorite=False, hidden=False,
           play=0, last="", added=0.0):
        return {
            "name": name,
            "run_with": run_with,
            "favorite": favorite,
            "hidden": hidden,
            "play_seconds": play,
            "last_played": last,
            "added": added,
        }

    def test_show_all_and_hidden(self):
        games = [
            self._g("Game A", hidden=False),
            self._g("Game B", hidden=True),
            self._g("Game C", hidden=False),
        ]
        all_games = library.filter_games(games, show="All games")
        hidden_games = library.filter_games(games, show="Hidden")
        self.assertEqual([g["name"] for g in all_games], ["Game A", "Game C"])
        self.assertEqual([g["name"] for g in hidden_games], ["Game B"])

    def test_show_steam_and_other(self):
        games = [
            self._g("Steam Game", run_with="Steam"),
            self._g("Epic Game", run_with="Epic"),
            self._g("GOG Game", run_with="GOG"),
            self._g("Native Game", run_with="Native"),
        ]
        steam_games = library.filter_games(games, show="Steam")
        other_games = library.filter_games(games, show="Other")
        self.assertEqual([g["name"] for g in steam_games], ["Steam Game"])
        self.assertEqual([g["name"] for g in other_games], ["Native Game"])

    def test_show_favorites(self):
        games = [
            self._g("Fav Game", favorite=True, hidden=False),
            self._g("Hidden Fav", favorite=True, hidden=True),
            self._g("Non Fav", favorite=False, hidden=False),
        ]
        fav_games = library.filter_games(games, show="Favorites")
        self.assertEqual([g["name"] for g in fav_games], ["Fav Game"])

    def test_query_case_insensitive(self):
        games = [
            self._g("Dark Souls"),
            self._g("light"),
            self._g("DARKNESS"),
        ]
        result = library.filter_games(games, query=" DARK ")
        self.assertEqual([g["name"] for g in result], ["Dark Souls", "DARKNESS"])

    def test_sort_name(self):
        games = [
            self._g("alpha"),
            self._g("Beta"),
            self._g("gamma"),
        ]
        result = library.filter_games(games, sort="Name")
        self.assertEqual([g["name"] for g in result], ["alpha", "Beta", "gamma"])

    def test_sort_play_time(self):
        games = [
            self._g("Game1", play=100),
            self._g("Game2", play=300),
            self._g("Game3", play=200),
        ]
        result = library.filter_games(games, sort="Play time")
        self.assertEqual([g["name"] for g in result],
                         ["Game2", "Game3", "Game1"])

    def test_sort_recently_played(self):
        games = [
            self._g("Never", last=""),
            self._g("Older", last="2026-12-01T09:00:00"),
            self._g("Newer", last="2026-12-13T10:00:00.123456"),
        ]
        result = library.filter_games(games, sort="Recently played")
        self.assertEqual([g["name"] for g in result],
                         ["Newer", "Older", "Never"])

    def test_sort_recently_added(self):
        games = [
            self._g("Oldest", added=1000.0),
            self._g("Newest", added=2000.0),
            self._g("Middle", added=1500.0),
        ]
        result = library.filter_games(games, sort="Recently added")
        self.assertEqual([g["name"] for g in result],
                         ["Newest", "Middle", "Oldest"])

    def test_favorites_first_in_any_sort(self):
        games = [
            self._g("Zed", favorite=True),
            self._g("Alpha", favorite=False),
        ]
        result = library.filter_games(games, sort="Name")
        self.assertEqual([g["name"] for g in result], ["Zed", "Alpha"])

    def test_input_list_not_modified(self):
        games = [
            self._g("Game1"),
            self._g("Game2"),
            self._g("Game3"),
        ]
        original = list(games)
        library.filter_games(games, query="Game")
        self.assertEqual(games, original)


class GtaViNameTests(unittest.TestCase):
    def test_matches_only_gta_vi(self):
        self.assertTrue(library.is_gta_vi("Grand Theft Auto VI"))
        self.assertTrue(library.is_gta_vi("GTA VI"))
        for name in ("Grand Theft Auto V", "Grand Theft Auto V Enhanced", "Grand Theft Auto: Vice City", ""):
            self.assertFalse(library.is_gta_vi(name), name)


class _Entry:
    def __init__(self, text=""):
        self.text = text

    def get(self):
        return self.text

    def delete(self, *_args):
        self.text = ""

    def insert(self, _index, text):
        self.text += text


class _Var:
    def __init__(self, value=""):
        self.value = value

    def set(self, value):
        self.value = value

    def get(self):
        return self.value


class TestGameContext(unittest.TestCase):
    """Mods and Saves switch between GTA VI and Library games without mixing their folders."""

    def make(self):
        app = types.SimpleNamespace()
        for name in dir(GameContext):
            if not name.startswith("__"):
                raw = GameContext.__dict__.get(name)
                attr = getattr(GameContext, name)
                bind = callable(attr) and not isinstance(raw, staticmethod)
                setattr(app, name, attr.__get__(app) if bind else attr)
        app.active_game_id, app._gta_paths, app._game_menus = GameContext.GTA_ID, None, []
        app.active_game_var = _Var("GTA VI")
        app.mods_path_entry, app.save_path_entry = _Entry("/gta/mods"), _Entry("/gta/saves")
        app.game_folder_entry = _Entry("/gta")
        app.saved = 0
        app._save_library = lambda: setattr(app, "saved", app.saved + 1)
        game = library.new_game("Hollow Game", "/games/hollow/hollow.x86_64")
        app.library_games = [game]
        return app, game

    def test_switching_keeps_each_games_folders(self):
        app, game = self.make()
        app.switch_active_game(game["id"])
        self.assertEqual((app.mods_path_entry.get(), app.save_path_entry.get()), ("", ""))
        self.assertEqual(app.gta_path("save"), "/gta/saves")  # what save_config writes for GTA VI
        self.assertEqual(app.active_game_folder(), os.path.abspath("/games/hollow"))
        self.assertIn("Other games", app.SAVE_BACKUP_DIR)
        app.save_path_entry.insert(0, "/games/hollow/saves")
        app.set_gta_path("save", "/gta/new-saves")  # e.g. a port install while another game is shown
        app.switch_active_game(GameContext.GTA_ID)
        self.assertEqual(game["save_dir"], "/games/hollow/saves")
        self.assertEqual(app.save_path_entry.get(), "/gta/new-saves")
        self.assertEqual(app.mods_path_entry.get(), "/gta/mods")
        self.assertEqual(app.SAVE_BACKUP_DIR, GameContext.GTA_BACKUP_DIR)
        app.switch_active_game(game["id"])
        self.assertEqual(app.save_path_entry.get(), "/games/hollow/saves")
        app.library_games.clear()  # the game was removed from the Library
        app.refresh_game_pickers()
        self.assertTrue(app.is_gta_active())
        self.assertEqual(app.save_path_entry.get(), "/gta/new-saves")


class EpicLibraryTests(unittest.TestCase):
    def test_scan_epic_reads_heroic_installed_json(self):
        import json
        import unittest.mock
        with tempfile.TemporaryDirectory() as tmpdir:
            game_folder = os.path.join(tmpdir, 'Game')
            os.makedirs(game_folder, exist_ok=True)
            installed = {
                'abc': {
                    'app_name': 'abc',
                    'title': 'Bread',
                    'install_path': game_folder
                },
                'dlc1': {
                    'app_name': 'dlc1',
                    'title': 'DLC',
                    'install_path': game_folder,
                    'is_dlc': True
                },
                'gone': {
                    'app_name': 'gone',
                    'title': 'Gone',
                    'install_path': os.path.join(tmpdir, 'missing')
                }
            }
            installed_path = os.path.join(tmpdir, 'installed.json')
            with open(installed_path, 'w', encoding='utf-8') as f:
                json.dump(installed, f)

            with unittest.mock.patch.object(
                library, 'epic_manifest_sources', return_value=[('heroic', installed_path)]
            ), unittest.mock.patch.object(library, 'egl_linux_dirs', return_value=[]):
                result = library.scan_epic()
                expected = [{
                    'app': 'abc',
                    'name': 'Bread',
                    'install_dir': game_folder,
                    'source': 'heroic',
                    'platform': 'Windows'
                }]
                self.assertEqual(result, expected)

    def test_scan_egl_linux_replays_journal(self):
        import json, os, tempfile, unittest.mock

        with tempfile.TemporaryDirectory() as d:
            # Create game directories
            os.makedirs(os.path.join(d, 'A'))
            os.makedirs(os.path.join(d, 'B'))

            # Write installations.jsonl
            installations_path = os.path.join(d, 'installations.jsonl')
            with open(installations_path, 'w', encoding='utf-8') as f:
                lines = [
                    {'version': 1, 'entries': 3},
                    {
                        'installationId': '1',
                        'complete': True,
                        'dir': os.path.join(d, 'A'),
                        'platform': 'Windows',
                        'namespace': 'ns',
                        'itemId': 'it1',
                        'artifactId': 'Art1',
                        'version': '1.0'
                    },
                    {
                        'installationId': '2',
                        'complete': True,
                        'dir': os.path.join(d, 'B'),
                        'platform': 'Windows',
                        'namespace': 'ns',
                        'itemId': 'it2',
                        'artifactId': 'Art2',
                        'version': '1.0'
                    },
                    {'installationId': '2', 'deleted': True}
                ]
                f.write('\n'.join(json.dumps(line) for line in lines) + '\n')

            # Write catalog-cache.json
            cache_dir = os.path.join(d, 'cache', 'prod')
            os.makedirs(cache_dir, exist_ok=True)
            catalog_path = os.path.join(cache_dir, 'catalog-cache.json')
            with open(catalog_path, 'w', encoding='utf-8') as f:
                json.dump({'items': {'it1': {'item': {'title': 'Game One'}}}}, f)

            # Patch egl_linux_dirs to return our temp directory
            with unittest.mock.patch.object(library, 'egl_linux_dirs', return_value=[d]):
                result = library.scan_egl_linux()
                expected = [{
                    'app': 'ns:it1:Art1',
                    'name': 'Game One',
                    'install_dir': os.path.join(d, 'A'),
                    'source': 'eglv2',
                    'artifact': 'Art1'
                }]
                self.assertEqual(result, expected)

            # Patch egl_linux_command to return None
            with unittest.mock.patch.object(library, 'egl_linux_command', return_value=None):
                cmd = library.build_command({
                    'run_with': 'Epic',
                    'epic_app': 'ns:it1:Art1',
                    'epic_source': 'eglv2',
                    'args': '',
                    'env': ''
                })
                self.assertIn('Epic Games Launcher', cmd[3])

    def test_build_command_epic(self):
        import unittest.mock
        game = {
            'run_with': 'Epic',
            'epic_app': 'a b',
            'epic_source': 'heroic',
            'args': '',
            'env': ''
        }
        with unittest.mock.patch.object(library, 'IS_WINDOWS', False):
            command, _, cwd, err = library.build_command(game)
            self.assertIsNone(err)
            self.assertIsNone(cwd)
            self.assertEqual(
                command,
                ['xdg-open', 'heroic://launch?appName=a%20b&runner=legendary']
            )

        # Test legendary source with missing which
        game['epic_source'] = 'legendary'
        with unittest.mock.patch('goop_app.library.shutil.which', return_value=None), \
                unittest.mock.patch('goop_app.stores.legendary_path', return_value=""):
            command, _, cwd, err = library.build_command(game)
            self.assertIsNotNone(err)
            self.assertEqual(command, [])

    def test_build_command_epic_needs_app(self):
        import unittest.mock
        game = {
            'run_with': 'Epic',
            'epic_app': '',
            'epic_source': 'heroic',
            'args': '',
            'env': ''
        }
        with unittest.mock.patch.object(library, 'IS_WINDOWS', False):
            _, _, _, err = library.build_command(game)
            self.assertIn('app name', err)


class GogLibraryTests(unittest.TestCase):
    def test_scan_gog_reads_heroic(self):
        import json
        import unittest.mock

        with tempfile.TemporaryDirectory() as tmp:
            root = os.path.join(tmp, ".config", "heroic")
            os.makedirs(os.path.join(root, "gog_store"), exist_ok=True)
            os.makedirs(os.path.join(root, "store_cache"), exist_ok=True)
            os.makedirs(os.path.join(tmp, "A"), exist_ok=True)
            os.makedirs(os.path.join(tmp, "B"), exist_ok=True)

            # Write gog_library.json
            library_json_path = os.path.join(root, "store_cache", "gog_library.json")
            with open(library_json_path, "w", encoding="utf-8") as f:
                json.dump(
                    {"games": [{"app_name": "1", "title": "Alpha", "art_square": "https://x/a.jpg"}]},
                    f,
                )

            # Write B/goggame-2.info
            info_path = os.path.join(tmp, "B", "goggame-2.info")
            with open(info_path, "w", encoding="utf-8") as f:
                json.dump({"name": "Beta"}, f)

            # Write installed.json
            installed_path = os.path.join(root, "gog_store", "installed.json")
            with open(installed_path, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "installed": [
                            {"appName": "1", "install_path": os.path.join(tmp, "A")},
                            {"appName": "2", "install_path": os.path.join(tmp, "B")},
                            {"appName": "3", "install_path": os.path.join(tmp, "A"), "is_dlc": True},
                            {"appName": "4", "install_path": os.path.join(tmp, "missing")},
                        ]
                    },
                    f,
                )

            with unittest.mock.patch(
                "goop_app.library.os.path.expanduser",
                side_effect=lambda p: p.replace("~", tmp, 1),
            ), unittest.mock.patch.object(library, "IS_WINDOWS", False), \
                    unittest.mock.patch("goop_app.stores._gog_read_installed", return_value=[]):
                result = library.scan_gog()
                expected = [
                    {
                        "app": "1",
                        "name": "Alpha",
                        "install_dir": os.path.join(tmp, "A"),
                        "source": "heroic",
                        "cover_url": "https://x/a.jpg",
                    },
                    {
                        "app": "2",
                        "name": "Beta",
                        "install_dir": os.path.join(tmp, "B"),
                        "source": "heroic",
                        "cover_url": "",
                    },
                ]
                self.assertEqual(result, expected)

    def test_build_command_gog_heroic(self):
        import unittest.mock

        game = {
            "run_with": "GOG",
            "gog_app": "12",
            "gog_source": "heroic",
            "args": "",
            "env": "",
        }
        with unittest.mock.patch.object(library, "IS_WINDOWS", False):
            command, env, cwd, err = library.build_command(game)
            self.assertIsNone(err)
            self.assertIsNone(cwd)
            self.assertEqual(
                command,
                ["xdg-open", "heroic://launch?appName=12&runner=gog"],
            )
            self.assertEqual(library.store_name(game), "Heroic")

    def test_build_command_gog_needs_id(self):
        import unittest.mock

        game = {
            "run_with": "GOG",
            "gog_app": "",
            "gog_source": "heroic",
            "args": "",
            "env": "",
        }
        with unittest.mock.patch.object(library, "IS_WINDOWS", False):
            command, env, cwd, err = library.build_command(game)
            self.assertIn("game ID", err)
            self.assertEqual(command, [])


@unittest.skipIf(library.IS_WINDOWS, "Linux shortcuts")
class GameShortcutTests(unittest.TestCase):
    def test_paths(self):
        game = {"id": "abcdef1234", "name": "It Takes Two!"}
        with mock.patch.object(library, "desktop_dir", return_value="/d"):
            paths = library.game_shortcut_paths(game)
            expected_name = "goop-it-takes-two-abcdef.desktop"
            self.assertEqual(paths["desktop"], f"/d/{expected_name}")
            self.assertTrue(paths["menu"].endswith(f"/applications/{expected_name}"))

    def test_entry(self):
        game = {"id": "abc", "name": "Cost $5 100%"}
        python = "/usr/bin/python3"
        script = "/x y/G.py"
        workdir = "/x y"
        icon = "/i.png"

        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "sub", "g.desktop")
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with mock.patch.object(library, "desktop_dir", return_value=tmp):
                library.write_game_desktop_entry(path, game, python, script, workdir, icon)

            with open(path, "r", encoding="utf-8") as f:
                lines = f.read().splitlines()

            self.assertIn("Name=Cost $5 100%", lines)
            self.assertIn(
                'Exec="/usr/bin/python3" "/x y/G.py" --game abc --exit-on-close',
                lines,
            )
            self.assertIn("Icon=/i.png", lines)
            self.assertTrue(os.access(path, os.X_OK))


class ThunderstoreTests(unittest.TestCase):
    def test_plan_files(self):
        entry = {
            'installRules': [
                {
                    'route': 'BepInEx/plugins',
                    'isDefaultLocation': True,
                    'trackingMethod': 'subdir',
                    'defaultFileExtensions': ['.dll'],
                },
                {
                    'route': 'BepInEx/config',
                    'trackingMethod': 'none',
                    'defaultFileExtensions': [],
                },
                {
                    'route': 'BepInEx/patchers',
                    'trackingMethod': 'subdir',
                    'defaultFileExtensions': [],
                },
            ]
        }
        plan = ts._plan_files(
            [
                'A.dll',
                'manifest.json',
                'config/a.cfg',
                'patchers/p.dll',
                'sub/x.txt',
                'dir/',
                '../evil.dll',
            ],
            'Me-Mod',
            entry,
            None,
        )
        expected = {
            'A.dll': 'BepInEx/plugins/Me-Mod/A.dll',
            'manifest.json': 'BepInEx/plugins/Me-Mod/manifest.json',
            'config/a.cfg': 'BepInEx/config/a.cfg',
            'patchers/p.dll': 'BepInEx/patchers/Me-Mod/p.dll',
            'sub/x.txt': 'BepInEx/plugins/Me-Mod/sub/x.txt',
        }
        self.assertEqual(plan, expected)

        loader_plan = ts._plan_files(
            ['BepInExPack/winhttp.dll', 'BepInExPack/BepInEx/core/B.dll', 'icon.png'],
            'x-Pack',
            entry,
            'BepInExPack',
        )
        expected_loader = {
            'BepInExPack/winhttp.dll': 'winhttp.dll',
            'BepInExPack/BepInEx/core/B.dll': 'BepInEx/core/B.dll',
        }
        self.assertEqual(loader_plan, expected_loader)

    def test_resolve(self):
        pkgs = [
            {'full_name': 'a-A', 'deps': ['b-B-1.0.0', 'gone-X-2.0']},
            {'full_name': 'b-B', 'deps': ['c-C-1.0']},
            {'full_name': 'c-C', 'deps': []},
        ]
        order, missing = ts.resolve(pkgs, 'a-A', {'c-C': {}})
        self.assertEqual([p['full_name'] for p in order], ['b-B', 'a-A'])
        self.assertEqual(missing, ['gone-X'])

    def test_search(self):
        pkgs = [
            dict(
                full_name='o-Big_Mod',
                name='Big_Mod',
                owner='o',
                description='Adds stuff',
                downloads=5,
                rating=1,
                updated='2',
                nsfw=False,
                deprecated=False,
                categories=[],
            ),
            dict(
                full_name='o-Small',
                name='Small',
                description='big tweaks',
                downloads=9,
                rating=3,
                updated='1',
                nsfw=False,
                deprecated=False,
                categories=[],
            ),
            dict(
                full_name='o-Old',
                name='Old',
                deprecated=True,
                nsfw=False,
                categories=[],
            ),
            dict(full_name='ebkr-r2modman', name='r2modman', nsfw=False, categories=[]),
        ]
        self.assertEqual(
            [p['name'] for p in ts.search(pkgs, 'big')],
            ['Small', 'Big_Mod'],
        )
        self.assertEqual(ts.search(pkgs, 'big mod')[0]['name'], 'Big_Mod')
        self.assertEqual(
            [p['name'] for p in ts.search(pkgs, '', 'name')],
            ['Big_Mod', 'Small'],
        )

    def test_game_entry(self):
        schema = {
            'games': {
                'v': {
                    'r2modman': [
                        {
                            'gameInstanceType': 'server',
                            'distributions': [{'platform': 'steam', 'identifier': '1'}],
                            'exeNames': ['v.exe'],
                            'packageIndex': 'https://t/c/vserver/api/',
                        },
                        {
                            'gameInstanceType': 'game',
                            'distributions': [{'platform': 'steam', 'identifier': '1'}],
                            'exeNames': ['v.exe'],
                            'packageIndex': 'https://t/c/valheim/api/v1/x/',
                        },
                    ]
                }
            }
        }
        self.assertEqual(ts.game_entry(schema, {'steam_appid': '1'})['community'], 'valheim')
        self.assertEqual(ts.game_entry(schema, {'exe': '/g/V.EXE'})['community'], 'valheim')
        self.assertIsNone(ts.game_entry(schema, {'steam_appid': '2', 'exe': '/g/other.exe'}))

    @unittest.skipIf(library.IS_WINDOWS, "Wine DLL overrides are for Proton on Linux")
    def test_bepinex_override(self):
        with tempfile.TemporaryDirectory() as d:
            exe = os.path.join(d, 'g.exe')
            with open(exe, 'w'):
                pass
            game = library.new_game('G', exe, 'Proton')
            env = library.build_command(game, umu='/bin/true')[1]
            self.assertNotIn('WINEDLLOVERRIDES', env)

            winhttp_path = os.path.join(d, 'winhttp.dll')
            with open(winhttp_path, 'w'):
                pass
            os.makedirs(os.path.join(d, 'BepInEx'))
            env = library.build_command(game, umu='/bin/true')[1]
            self.assertEqual(env['WINEDLLOVERRIDES'], 'winhttp=n,b')


class CloudSavesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_game_key(self):
        self.assertEqual(
            cloud_saves.game_key('Dark Souls™ Remastered'),
            'dark-souls-remastered'
        )

    def test_push_empty_folder(self):
        save_folder = os.path.join(self.tmp, 'save_empty')
        os.makedirs(save_folder)
        sync_root = os.path.join(self.tmp, 'sync_root')
        os.makedirs(sync_root)
        name = 'TestGame'
        result = cloud_saves.push(save_folder, sync_root, name)
        self.assertEqual(result, 'nothing')

    def test_push_and_up_to_date(self):
        save_folder = os.path.join(self.tmp, 'save_folder')
        os.makedirs(save_folder)
        sync_root = os.path.join(self.tmp, 'sync_root')
        os.makedirs(sync_root)
        name = 'TestGame'
        # Create a file in the save folder
        file_path = os.path.join(save_folder, 'file.txt')
        with open(file_path, 'w') as f:
            f.write('test')
        # First push
        result1 = cloud_saves.push(save_folder, sync_root, name)
        self.assertEqual(result1, 'pushed')
        # Second push
        result2 = cloud_saves.push(save_folder, sync_root, name)
        self.assertEqual(result2, 'up-to-date')
        # Check that the zip file exists
        key = cloud_saves.game_key(name)
        zip_path = os.path.join(sync_root, 'Goop Saves', key, 'saves.zip')
        self.assertTrue(os.path.exists(zip_path))

    def test_newer_copy(self):
        save_folder = os.path.join(self.tmp, 'save_folder')
        os.makedirs(save_folder)
        sync_root = os.path.join(self.tmp, 'sync_root')
        os.makedirs(sync_root)
        name = 'TestGame'
        # Create a file in the save folder
        file_path = os.path.join(save_folder, 'file.txt')
        with open(file_path, 'w') as f:
            f.write('test')
        # Push to create meta
        cloud_saves.push(save_folder, sync_root, name)
        # After our own push, newer_copy should return None
        result = cloud_saves.newer_copy(save_folder, sync_root, name)
        self.assertIsNone(result)
        # Capture the real machine name
        real_machine = cloud_saves.machine_name()
        # Patch machine_name to simulate a different machine
        with mock.patch.object(cloud_saves, 'machine_name', return_value='other'):
            # Set local file mtime to 1000
            os.utime(file_path, (1000, 1000))
            result2 = cloud_saves.newer_copy(save_folder, sync_root, name)
            self.assertIsNotNone(result2)
            self.assertEqual(result2['machine'], real_machine)
            self.assertIn('zip', result2)
            self.assertTrue(os.path.exists(result2['zip']))


class TestScanItch(unittest.TestCase):
    @unittest.skipIf(library.IS_WINDOWS, "the itch app's Linux folder (~/.config/itch)")
    def test_scan_itch(self):
        with tempfile.TemporaryDirectory() as home:
            import sqlite3
            db_dir = os.path.join(home, ".config", "itch", "db")
            os.makedirs(db_dir, exist_ok=True)
            db_path = os.path.join(db_dir, "butler.db")
            conn = sqlite3.connect(db_path)
            cur = conn.cursor()
            cur.execute(
                "CREATE TABLE caves(id TEXT, game_id INT, verdict TEXT, install_folder_name TEXT, custom_install_folder TEXT, install_location_id TEXT)"
            )
            cur.execute(
                "CREATE TABLE games(id INT, title TEXT, cover_url TEXT, still_cover_url TEXT, classification TEXT)"
            )
            cur.execute(
                "CREATE TABLE install_locations(id TEXT, path TEXT)"
            )
            cur.execute(
                "INSERT INTO caves VALUES (?, ?, ?, ?, ?, ?)",
                ("c1", 1, json.dumps({"candidates": [{"path": "Cool.exe", "flavor": "windows"}, {"path": "run.sh", "flavor": "linux"}]}), "cool", "", "L"),
            )
            cur.execute(
                "INSERT INTO caves VALUES (?, ?, ?, ?, ?, ?)",
                ("c2", 2, json.dumps({"candidates": [{"path": "Cool.exe", "flavor": "windows"}, {"path": "run.sh", "flavor": "linux"}]}), "cool", "", "L"),
            )
            cur.execute(
                "INSERT INTO games VALUES (?, ?, ?, ?, ?)",
                (1, "Cool Game", "http://x/c.png", "", "game"),
            )
            cur.execute(
                "INSERT INTO games VALUES (?, ?, ?, ?, ?)",
                (2, "Pack", "", "", "assets"),
            )
            cur.execute(
                "INSERT INTO install_locations VALUES (?, ?)",
                ("L", os.path.join(home, "games")),
            )
            conn.commit()
            conn.close()

            app_dir = os.path.join(home, "games", "apps", "cool")
            os.makedirs(app_dir, exist_ok=True)
            open(os.path.join(app_dir, "Cool.exe"), "w").close()
            open(os.path.join(app_dir, "run.sh"), "w").close()

            with mock.patch("goop_app.library.IS_WINDOWS", False), mock.patch.dict(
                os.environ, {"HOME": home}
            ):
                results = library.scan_itch()
                self.assertEqual(len(results), 1)
                res = results[0]
                self.assertEqual(res["cave"], "c1")
                self.assertEqual(res["name"], "Cool Game")
                self.assertTrue(res["exe"].endswith("run.sh"))
                self.assertEqual(res["cover_url"], "http://x/c.png")


class TestStorePlayTimes(unittest.TestCase):
    def setUp(self):
        # Create temporary directory
        self.tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.tmp)

        # Create Steam root and userdata directories
        steam_root = os.path.join(self.tmp, 'steam')
        os.makedirs(steam_root)
        self.steam_root = steam_root

        # User 1 localconfig.vdf
        user1_config_dir = os.path.join(steam_root, 'userdata', '1', 'config')
        os.makedirs(user1_config_dir)
        user1_vdf = """\
"UserLocalConfigStore"
{
	"Software"
	{
		"Valve"
		{
			"Steam"
			{
				"apps"
				{
					"570940"
					{
						"LastPlayed"		"1796364694"
						"Playtime"		"267"
					}
				}
			}
		}
	}
}
"""
        with open(os.path.join(user1_config_dir, 'localconfig.vdf'), 'w', encoding='utf-8') as f:
            f.write(user1_vdf)

        # User 2 localconfig.vdf
        user2_config_dir = os.path.join(steam_root, 'userdata', '2', 'config')
        os.makedirs(user2_config_dir)
        user2_vdf = """\
"UserLocalConfigStore"
{
	"Software"
	{
		"Valve"
		{
			"Steam"
			{
				"apps"
				{
					"570940"
					{
						"LastPlayed"		"1796400000"
						"Playtime"		"100"
					}
					"10"
					{
						"LastPlayed"		"1700000000"
					}
				}
			}
		}
	}
}
"""
        with open(os.path.join(user2_config_dir, 'localconfig.vdf'), 'w', encoding='utf-8') as f:
            f.write(user2_vdf)

        # Heroic timestamp.json
        heroic_dir = os.path.join(self.tmp, '.config', 'heroic', 'store')
        os.makedirs(heroic_dir)
        heroic_json = {
            "Fortnite": {
                "lastPlayed": "2026-12-03T08:19:46.925Z",
                "totalPlayed": 101
            }
        }
        with open(os.path.join(heroic_dir, 'timestamp.json'), 'w', encoding='utf-8') as f:
            json.dump(heroic_json, f)

        # Patch library.steam_roots
        self.steam_roots_patcher = mock.patch.object(library, 'steam_roots', return_value=[self.steam_root])
        self.steam_roots_patcher.start()
        self.addCleanup(self.steam_roots_patcher.stop)

        # Patch os.path.expanduser
        self.expanduser_patcher = mock.patch.object(
            library.os.path,
            'expanduser',
            side_effect=lambda p: p.replace('~', self.tmp, 1)
        )
        self.expanduser_patcher.start()
        self.addCleanup(self.expanduser_patcher.stop)

        # Patch library.IS_WINDOWS
        self.is_windows_patcher = mock.patch.object(library, 'IS_WINDOWS', False)
        self.is_windows_patcher.start()
        self.addCleanup(self.is_windows_patcher.stop)

    def test_reads_and_merges(self):
        times = library.store_play_times()
        self.assertIn(('steam', '570940'), times)
        self.assertIn(('steam', '10'), times)
        self.assertIn(('heroic', 'Fortnite'), times)

        self.assertEqual(times[('steam', '570940')], (267 * 60, 1796400000.0))
        self.assertEqual(times[('steam', '10')], (0, 1700000000.0))
        self.assertEqual(times[('heroic', 'Fortnite')][0], 101 * 60)

    def test_apply_matches_and_clears(self):
        times = library.store_play_times()
        games = [
            {'steam_appid': '570940', 'play_seconds': 60, 'last_played': ''},
            {'epic_app': 'fn:abc:Fortnite', 'play_seconds': 0},
            {'gog_app': '999', 'store_play_seconds': 5, 'store_last_played': 'x'}
        ]

        changed = library.apply_store_play_times(games, times)
        self.assertTrue(changed)

        self.assertEqual(library.total_play_seconds(games[0]), 267 * 60)
        self.assertTrue(library.last_played(games[0]).startswith('2026'))

        self.assertEqual(games[1]['store_play_seconds'], 101 * 60)
        self.assertNotIn('store_play_seconds', games[2])

        # Second apply should not change anything
        changed_again = library.apply_store_play_times(games, times)
        self.assertFalse(changed_again)

    def test_missing_files_give_nothing(self):
        # Remove heroic file
        heroic_path = os.path.join(self.tmp, '.config', 'heroic', 'store', 'timestamp.json')
        if os.path.exists(heroic_path):
            os.remove(heroic_path)

        # Patch steam_roots to return empty list
        with mock.patch.object(library, 'steam_roots', return_value=[]):
            times = library.store_play_times()
            self.assertEqual(times, {})


if __name__ == "__main__":
    try:
        unittest.main()
    finally:
        shutil.rmtree(_ERRORS_DIR, ignore_errors=True)
