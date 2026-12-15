"""Starting from Steam, and using Goop with a gamepad. Part of the GoopLauncher window class."""
import customtkinter as ctk
import fnmatch
import glob
import os
import threading
import time
import tkinter
from tkinter import filedialog, messagebox
from goop_app.common import (
    ACCENT,
    _note_error,
    ACCENT_HOVER,
    ACCENT_SOFT,
    BLACK,
    BORDER_COLOR,
    CARD_BG,
    CARD_BORDER,
    HOVER_BG,
    INPUT_BG,
    LAUNCH_OPTIONS,
    MONO_FONT,
    SURFACE_2,
    TEXT,
    TEXT_MUTED,
    UI_FONT,
    WARNING,
)
from goop_app.system import IS_LINUX, IS_WINDOWS
from goop_app import library


class Controller:
    def _record_ntsync_use(self, token):
        """Runs in a timer thread a little after the game starts."""
        if not IS_LINUX:
            return  # NTSYNC is part of Linux
        with self.operation_lock:
            if self.active_operation is not token or token.get("cancel_requested"):
                return
        used = self._ntsync_in_use()
        with self.perf_lock:
            if self.perf_session and self.perf_session.get("active"):
                self.perf_session["ntsync_active"] = used
        self.log("⚡ NTSYNC is on: Windows thread syncing runs in the kernel, which helps CPU-heavy scenes."
                 if used else "ℹ️ The game isn't using NTSYNC. Settings → Troubleshoot explains how to turn it on.")

    def _minimize_for_game(self, token):
        with self.operation_lock:
            still_playing = self.active_operation is token and not token.get("cancel_requested")
        if still_playing and not self.closing:
            self._minimized_for_game = True
            self.iconify()

    def _restore_after_game(self, token=None):
        console = getattr(self, "_cli_saved_console", None)
        if console is not None:  # --console only applies to that one start
            self._cli_saved_console = None
            self.console_var.set(console)
        if (token is not None and getattr(self, "_cli_launch", False) and LAUNCH_OPTIONS["exit_on_close"]
                and not token.get("failed") and not token.get("cancel_requested") and not self.closing):
            self.on_closing()  # started from Steam or a shortcut: close so Steam sees the game end
            return
        if token is not None:
            self._cli_launch = False  # --play was for that one start; later presses of Play are normal
        if getattr(self, "_minimized_for_game", False) and not self.closing:
            self._minimized_for_game = False
            self.deiconify()
            self.lift()

    # ---------- Starting from Steam or a shortcut (--play) ----------
    def _cli_play(self):
        """GoopLauncher.py --play or --game ID: press Play right away, like a Steam or desktop shortcut expects."""
        game_id = LAUNCH_OPTIONS.get("game")
        if game_id and game_id != "gta":
            game = library.find_game(self.library_games, game_id)
            if game is None:
                self.log(f"⚠️ Goop was started with --game {game_id}, but that game isn't in your library.")
                return
            self.log(f"▶ Started with --game: launching {game['name']}.")
            self._cli_launch = True
            self.switch_view("📚 Library")
            self.play_library_game(game_id)
            if game.get("run_with") in library.STORE_RUNS:
                self._cli_launch = False
                if LAUNCH_OPTIONS["exit_on_close"] and not self.closing:
                    self.after(3000, self.on_closing)
                return
            if self._library_running is None or self._library_running[0] != game_id:
                self.log("⚠️ The game couldn't start from --game. Check the messages above, or Edit the game in the Library.")
                self._cli_launch = False
                self._restore_after_game()
                return
            return
        if not self.setup_complete:
            self.log("⚠️ Goop was started with --play, but setup isn't finished yet. Finish it here first.")
            return
        console = LAUNCH_OPTIONS["console"]
        if console:
            self._cli_saved_console = self.console_var.get()
            self.console_var.set(console)
        self.log("▶ Started with --play: launching the game.")
        self._cli_launch = True
        self.switch_view("🏠 Dashboard")
        self._hero_primary_action()
        with self.operation_lock:
            started = self.active_operation is not None
        if not started:  # the launch was refused
            self.log("⚠️ The game couldn't start from --play. Check the messages above, or Setup for anything missing.")
            self._cli_launch = False
            self._restore_after_game()

    STEAM_LAUNCH_OPTIONS = "--play --exit-on-close"

    def build_steam_card(self, view, row):
        card = self.create_card(view, "Play from Steam", row,
                                "Add Goop to Steam to start GTA VI with the Steam overlay, controller settings and Remote Play.")
        card.grid_columnconfigure(0, weight=1)
        steps = ("1. Add Goop to your app menu (Settings → Start Goop).\n"
                 "2. In Steam: Games → Add a Non-Steam Game to My Library, tick Goop Launcher.\n"
                 "3. Right-click it in Steam → Properties, and paste this into Launch Options:")
        ctk.CTkLabel(card, text=steps, font=(UI_FONT, 12), text_color=TEXT_MUTED, anchor="w",
                     justify="left").grid(row=2, column=0, columnspan=2, padx=15, pady=(4, 6), sticky="w")
        ctk.CTkLabel(card, text=self.STEAM_LAUNCH_OPTIONS, font=(MONO_FONT, 13), text_color=TEXT,
                     anchor="w").grid(row=3, column=0, padx=15, pady=(0, 14), sticky="w")
        ctk.CTkButton(card, text="Copy", width=110, height=34, fg_color=SURFACE_2, text_color=TEXT,
                      hover_color=HOVER_BG, command=self._copy_steam_options).grid(row=3, column=1, padx=15, pady=(0, 14))

    def _copy_steam_options(self):
        self.clipboard_clear()
        self.clipboard_append(self.STEAM_LAUNCH_OPTIONS)
        self.log("📋 Copied the Steam launch options. Steam starts the game right away and Goop closes with it. "
                 "Add --console s or --console x to pick the console for that start.")

    # ---------- Controller ----------
    # A gamepad can drive all of Goop from the couch (see "Controller: a highlight" below).
    # It reads Linux's joystick devices (/dev/input/js*), or XInput on Windows, and only listens while Goop is the
    # window in front, so the game never shares the pad with it.
    GAMEPAD_PAGES = ("📚 Library", "📊 Performance", "🧩 Mods", "🧰 Setup")
    # Linux key codes of gamepad buttons (input-event-codes.h).
    PAD_A, PAD_B, PAD_LB, PAD_RB, PAD_BACK, PAD_START = 0x130, 0x131, 0x136, 0x137, 0x13A, 0x13B
    JSIOCGAXMAP, JSIOCGBTNMAP = 0x80406A32, 0x84006A34

    def _start_gamepad_watch(self):
        if not (IS_LINUX or IS_WINDOWS) or getattr(self, "_gamepads", None) is not None:
            return
        self._gamepads = {}  # device path (Linux) or XInput slot (Windows) -> name, while it is open
        loop = self._xinput_scan_loop if IS_WINDOWS else self._gamepad_scan_loop
        threading.Thread(target=loop, daemon=True).start()

    def _gamepad_scan_loop(self):
        """Look for newly plugged-in controllers every few seconds. Worker thread."""
        while not self.closing:
            for path in [p for p, name in list(self._gamepads.items()) if name is None and not os.path.exists(p)]:
                self._gamepads.pop(path, None)  # skipped device unplugged: its number may come back as a pad
            for path in sorted(glob.glob("/dev/input/js*")):
                if path not in self._gamepads:
                    self._open_gamepad(path)
            time.sleep(3)

    def _open_gamepad(self, path):
        import fcntl
        import struct
        try:
            handle = open(path, "rb", buffering=0)
        except OSError:
            self._gamepads[path] = None  # no permission: don't retry every scan
            return
        try:
            axes = bytearray(64)
            fcntl.ioctl(handle, self.JSIOCGAXMAP, axes)
            buttons = bytearray(1024)
            fcntl.ioctl(handle, self.JSIOCGBTNMAP, buttons)
            button_codes = struct.unpack("512H", bytes(buttons))
        except OSError:
            handle.close()
            self._gamepads[path] = None
            return
        if self.PAD_A not in button_codes:
            # Not a gamepad (a drawing tablet's buttons, a wheel, a joystick): leave it alone.
            handle.close()
            self._gamepads[path] = None
            return
        try:
            with open(f"/sys/class/input/{os.path.basename(path)}/device/name", encoding="utf-8") as name_file:
                name = name_file.read().strip()
        except OSError:
            name = "Controller"
        self._gamepads[path] = name
        self._ui_call(lambda: self._gamepad_connected(name))
        threading.Thread(target=self._gamepad_read_loop, args=(path, handle, bytes(axes), button_codes), daemon=True).start()

    # Windows: XInput (Xbox pads, and others through Steam Input or DS4Windows), polled.
    XINPUT_BUTTONS = {0x1000: "PAD_A", 0x2000: "PAD_B", 0x4000: "PAD_X", 0x8000: "PAD_Y",
                      0x0100: "PAD_LB", 0x0200: "PAD_RB", 0x0020: "PAD_BACK", 0x0010: "PAD_START"}

    @staticmethod
    def _xinput_axes(pad):
        """The XInput state as the Linux axis codes above: -1, 0 or 1 each (down and right are 1)."""
        def stick(value):
            return -1 if value < -20000 else (1 if value > 20000 else 0)
        buttons = pad.wButtons
        return {
            0x10: -1 if buttons & 0x0004 else (1 if buttons & 0x0008 else 0),  # D-pad left / right
            0x11: -1 if buttons & 0x0001 else (1 if buttons & 0x0002 else 0),  # D-pad up / down
            0x00: stick(pad.sThumbLX), 0x01: stick(-pad.sThumbLY),  # XInput's y points up
            0x03: stick(pad.sThumbRX), 0x04: stick(-pad.sThumbRY),
        }

    def _xinput_scan_loop(self):
        """Poll the four XInput slots. Worker thread."""
        import ctypes
        xinput = None
        for dll in ("xinput1_4.dll", "xinput1_3.dll", "xinput9_1_0.dll"):
            try:
                xinput = ctypes.WinDLL(dll)
                break
            except OSError:
                continue
        if xinput is None:
            return

        class XINPUT_GAMEPAD(ctypes.Structure):
            _fields_ = [("wButtons", ctypes.c_ushort), ("bLeftTrigger", ctypes.c_ubyte),
                        ("bRightTrigger", ctypes.c_ubyte), ("sThumbLX", ctypes.c_short),
                        ("sThumbLY", ctypes.c_short), ("sThumbRX", ctypes.c_short), ("sThumbRY", ctypes.c_short)]

        class XINPUT_STATE(ctypes.Structure):
            _fields_ = [("dwPacketNumber", ctypes.c_uint), ("Gamepad", XINPUT_GAMEPAD)]

        get_state = xinput.XInputGetState
        get_state.argtypes = (ctypes.c_uint, ctypes.POINTER(XINPUT_STATE))
        get_state.restype = ctypes.c_uint
        button_codes = {bit: getattr(self, name) for bit, name in self.XINPUT_BUTTONS.items()}
        last = {}        # slot -> (buttons, axes) while connected
        next_check = {}  # slot -> when to look at an empty slot again (that call is slow)
        state = XINPUT_STATE()
        while not self.closing:
            now = time.monotonic()
            for slot in range(4):
                if slot not in last and now < next_check.get(slot, 0):
                    continue
                if get_state(slot, ctypes.byref(state)) != 0:
                    next_check[slot] = now + 3
                    if slot in last:
                        for code, direction in last.pop(slot)[1].items():
                            if direction:  # unplugged mid-hold: no release comes, so stop the repeat here
                                self._ui_call(lambda c=code: self._gamepad_axis(c, 0))
                        name = self._gamepads.pop(slot, None)
                        if name and not self.closing:
                            self._ui_call(lambda n=name: self.log(f"🎮 {n} disconnected."))
                    continue
                buttons, axes = state.Gamepad.wButtons, self._xinput_axes(state.Gamepad)
                if slot not in last:
                    # Only record the state: buttons already held are not presses.
                    name = f"Xbox controller {slot + 1}"
                    self._gamepads[slot] = name
                    self._ui_call(lambda n=name: self._gamepad_connected(n))
                else:
                    old_buttons, old_axes = last[slot]
                    for bit, code in button_codes.items():
                        if buttons & bit and not old_buttons & bit:
                            self._ui_call(lambda c=code: self._gamepad_button(c))
                    for code, direction in axes.items():
                        if direction != old_axes[code]:  # releases (0) too, to stop the hold-repeat
                            self._ui_call(lambda c=code, d=direction: self._gamepad_axis(c, d))
                last[slot] = (buttons, axes)
            time.sleep(0.016)

    def _gamepad_connected(self, name):
        if not getattr(self, "_gamepad_hint_shown", False):
            self._gamepad_hint_shown = True
            self.log(f"🎮 {name} connected. Move with the D-pad or stick, A selects, B goes back, LB/RB switch pages.")
        else:
            self.log(f"🎮 {name} connected.")

    def _gamepad_read_loop(self, path, handle, axis_codes, button_codes):
        import struct
        held = {}  # axis code -> -1, 0 or 1, so a held direction counts once
        try:
            while not self.closing:
                data = handle.read(8)
                if not data or len(data) < 8:
                    break
                _time, value, kind, number = struct.unpack("IhBB", data)
                if kind & 0x80:
                    continue  # the starting state the driver sends on open, not a press
                if kind == 0x01 and value == 1 and number < len(button_codes):
                    code = button_codes[number]
                    self._ui_call(lambda c=code: self._gamepad_button(c))
                elif kind == 0x02 and number < len(axis_codes):
                    code = axis_codes[number]
                    direction = -1 if value < -20000 else (1 if value > 20000 else 0)
                    if direction != held.get(code, 0):
                        held[code] = direction  # releases (0) are sent too, to stop the hold-repeat
                        self._ui_call(lambda c=code, d=direction: self._gamepad_axis(c, d))
        except OSError:
            pass  # unplugged
        finally:
            handle.close()
            for code, direction in held.items():
                if direction:  # unplugged mid-hold: no release comes, so stop the repeat here
                    self._ui_call(lambda c=code: self._gamepad_axis(c, 0))
            name = self._gamepads.pop(path, None)
            if name and not self.closing:
                self._ui_call(lambda: self.log(f"🎮 {name} disconnected."))

    def _gamepad_active(self, key):
        """Only when Goop is the window in front (not while you play). Steam can show one pad
        twice (the real one and its Steam Input copy), so a repeat within 0.12 s is dropped."""
        now, last = time.monotonic(), getattr(self, "_gamepad_last", {})
        self._gamepad_last = last
        if now - last.get(key, -1.0) < 0.12:
            return False
        last[key] = now
        try:
            return self.focus_displayof() is not None and self.state() != "iconic"
        except (tkinter.TclError, KeyError):
            return False

    # ----- Controller: a highlight you move with the D-pad, like on a console -----
    # D-pad / left stick move the highlight, A selects, B goes back, LB/RB switch pages,
    # the right stick scrolls. Everything else is reached with the highlight. Text boxes open an
    # on-screen keyboard, menus open a list, and Browse opens a folder browser. Moving the
    # mouse hides the highlight again.
    PAD_X, PAD_Y = 0x133, 0x134  # Xbox layout (Steam's virtual pad too); PlayStation swaps square and triangle
    PAD_HINTS = {
        "main": "A  Select     B  Back     LB / RB  Pages",
        "list": "A  Choose     B  Cancel",
        "keys": "A  Type     X  Delete     Y  Space     LB  Shift     Start  Done     B  Cancel",
        "browse": "A  Open     B  Cancel",
    }

    def _pad_state(self):
        if not hasattr(self, "_pad_overlays"):
            self._pad_overlays = []    # open controller popups, topmost last
            self._pad_mode = False     # True while the highlight is showing
            self._pad_focused = None
            self._pad_point = None     # where the highlight was, to find the nearest control after a redraw
            self._pad_by_view = {}
            self._pad_held = {}
            self._pad_rings = {}
            self._pad_mouse = None
            self.bind_all("<Motion>", self._pad_mouse_moved, add="+")
            self.bind_all("<Escape>", lambda _e: self._pad_overlay() is not None and self._pad_overlay().pad_cancel(), add="+")
            self.bind_all("<Return>", lambda _e: getattr(self._pad_overlay(), "pad_return", None) and self._pad_overlay().pad_return(), add="+")

    def _pad_overlay(self):
        overlays = getattr(self, "_pad_overlays", [])
        while overlays and not overlays[-1].winfo_exists():
            overlays.pop()
        return overlays[-1] if overlays else None

    def _pad_set_mode(self, on):
        self._pad_state()
        if on == self._pad_mode:
            return
        self._pad_mode, self._pad_mouse = on, None
        if on:
            self._pad_tick()
        self._pad_refresh_ring()

    def _pad_mouse_moved(self, event):
        if not getattr(self, "_pad_mode", False):
            return
        if self._pad_mouse is None:
            self._pad_mouse = (event.x_root, event.y_root)
        elif abs(event.x_root - self._pad_mouse[0]) + abs(event.y_root - self._pad_mouse[1]) > 12:
            self._pad_set_mode(False)  # the mouse is back: hide the highlight

    def _pad_tick(self):
        """Keep the highlight on its control while pages scroll, resize or redraw."""
        if not self._pad_mode or self.closing:
            return
        try:
            away = self.focus_displayof() is None or self.state() == "iconic"
        except (tkinter.TclError, KeyError):
            away = True
        if away and self._pad_overlay() is None:
            return self._pad_set_mode(False)  # you went to play: stop, so Goop uses no CPU meanwhile
        self._pad_refresh_ring()
        self.after(150, self._pad_tick)

    # --- which controls can be highlighted ---
    @staticmethod
    def _pad_click_part(widget):
        """The part of a custom clickable widget (a session card, a Setup section) that takes clicks."""
        for part in (widget, getattr(widget, "_canvas", None), getattr(widget, "_label", None)):
            if isinstance(part, tkinter.Misc):
                try:
                    if part.tk.call("bind", part._w, "<Button-1>"):
                        return part
                except tkinter.TclError:
                    pass
        return None

    def _pad_kind(self, widget):
        if getattr(widget, "_pad_skip", False):
            return "skip"
        kinds = ((ctk.CTkButton, "button"), (ctk.CTkSwitch, "toggle"), (ctk.CTkCheckBox, "toggle"),
                 (ctk.CTkRadioButton, "radio"), (ctk.CTkOptionMenu, "choice"), (ctk.CTkComboBox, "choice"),
                 (ctk.CTkSlider, "slider"), (ctk.CTkEntry, "entry"), (ctk.CTkTextbox, "text"),
                 (ctk.CTkScrollbar, "skip"), (ctk.CTkProgressBar, "skip"))
        for cls, kind in kinds:
            if isinstance(widget, cls):
                return kind
        if isinstance(widget, ctk.CTkSegmentedButton):
            return None  # look inside: each of its buttons is a CTkButton
        if self._pad_click_part(widget) is not None:
            return "click"
        return "skip" if isinstance(widget, ctk.CTkLabel) else None

    @staticmethod
    def _pad_enabled(widget, kind):
        try:
            state = widget.cget("state")
        except (ValueError, tkinter.TclError, AttributeError):
            return True
        return state not in ("disabled", "readonly") or kind == "click"

    def _pad_targets(self):
        scope = self._pad_overlay() or self
        found = []

        def walk(widget):
            for child in widget.winfo_children():
                try:
                    if not child.winfo_ismapped():
                        continue
                except tkinter.TclError:
                    continue
                kind = self._pad_kind(child)
                if kind:
                    if kind != "skip" and child.winfo_width() > 4 and child.winfo_height() > 4 and self._pad_enabled(child, kind):
                        found.append(child)
                    continue
                walk(child)
        walk(scope)
        return found

    @staticmethod
    def _pad_rect(widget):
        x, y = widget.winfo_rootx(), widget.winfo_rooty()
        return x, y, x + widget.winfo_width(), y + widget.winfo_height()

    def _pad_current(self):
        widget = self._pad_focused
        try:
            if widget is not None and widget.winfo_exists() and widget.winfo_ismapped():
                scope = self._pad_overlay()
                if scope is None or str(widget).startswith(str(scope) + "."):
                    return widget
        except tkinter.TclError:
            pass
        return None

    def _pad_default(self, targets=None):
        targets = self._pad_targets() if targets is None else targets
        if not targets:
            return None
        overlay = self._pad_overlay()
        if overlay is not None:
            wanted = getattr(overlay, "pad_default", None)
            if wanted is not None and wanted in targets:
                return wanted
        elif self._pad_point is not None:
            # The highlighted control was redrawn (a list refreshed): take the closest one.
            px, py = self._pad_point
            return min(targets, key=lambda t: abs((t.winfo_rootx() + t.winfo_width() / 2) - px)
                       + abs((t.winfo_rooty() + t.winfo_height() / 2) - py))
        else:
            remembered = self._pad_by_view.get(self._current_view)
            if remembered in targets:
                return remembered
            if self._current_view == "🏠 Dashboard" and getattr(self, "hero_play_btn", None) in targets:
                return self.hero_play_btn
            cards = [entry[0] for entry in getattr(self, "_perf_cards", {}).values()]
            if self._current_view == "📊 Performance" and cards and cards[0] in targets:
                return cards[0]  # the newest session
            view = self.views.get(self._current_view)
            inside = [t for t in targets if view is not None and str(t).startswith(str(view) + ".")]
            targets = inside or targets
        return min(targets, key=lambda t: (t.winfo_rooty() // 20, t.winfo_rootx()))

    def _pad_focus(self, widget):
        self._pad_focused = widget
        if widget is None:
            return self._pad_refresh_ring()
        if self._pad_overlay() is None:
            self._pad_by_view[self._current_view] = widget
        self._pad_scroll_into_view(widget)
        x0, y0, x1, y1 = self._pad_rect(widget)
        self._pad_point = ((x0 + x1) / 2, (y0 + y1) / 2)
        self._pad_refresh_ring()

    @staticmethod
    def _pad_scrollable(widget):
        """The scrolling page or list a control sits in, if any."""
        parent = widget.master
        while parent is not None:
            if hasattr(parent, "_parent_canvas"):
                return parent
            parent = parent.master
        return None

    def _pad_scroll_into_view(self, widget):
        frame = self._pad_scrollable(widget)
        if frame is None:
            return
        canvas = frame._parent_canvas
        total, view_h = max(1, frame.winfo_height()), canvas.winfo_height()
        if total <= view_h:
            return
        y = widget.winfo_rooty() - frame.winfo_rooty()
        h, top, margin = widget.winfo_height(), canvas.yview()[0] * total, 24
        if y < top + margin:
            canvas.yview_moveto(max(0.0, (y - margin) / total))
        elif y + h > top + view_h - margin:
            canvas.yview_moveto(min(1.0, (y + h + margin - view_h) / total))
        else:
            return
        canvas.update_idletasks()

    def _pad_refresh_ring(self):
        widget = self._pad_current() if getattr(self, "_pad_mode", False) else None
        if getattr(self, "_pad_mode", False) and widget is None:
            widget = self._pad_default()  # just switched on, or it was redrawn: move to the nearest control
            if widget is not None:
                self._pad_focused = widget
        self._pad_hover(widget)
        top = widget.winfo_toplevel() if widget is not None else None
        for owner, parts in list(self._pad_rings.items()):
            if owner is not top:
                for part in parts:
                    part.place_forget()
        self._pad_show_hints(widget is not None or self._pad_mode)
        if widget is None:
            return
        parts = self._pad_rings.get(top)
        if not parts or not parts[0].winfo_exists():
            parts = [tkinter.Frame(top, bg=ACCENT, borderwidth=0, highlightthickness=0) for _ in range(4)]
            for part in parts:
                part._pad_skip = True
            self._pad_rings[top] = parts
        x0, y0, x1, y1 = self._pad_rect(widget)
        # Keep it inside the visible part of a scrolling page.
        frame = self._pad_scrollable(widget)
        if frame is not None:
            canvas = frame._parent_canvas
            cy0, cy1 = canvas.winfo_rooty(), canvas.winfo_rooty() + canvas.winfo_height()
            y0, y1 = max(y0, cy0 - 3), min(y1, cy1 + 3)
            if y1 - y0 < 6:
                for part in parts:
                    part.place_forget()
                return
        ox, oy = top.winfo_rootx(), top.winfo_rooty()
        gap, t = 4, 3
        x0, y0, x1, y1 = x0 - ox - gap, y0 - oy - gap, x1 - ox + gap, y1 - oy + gap
        for part, (x, y, w, h) in zip(parts, ((x0, y0, x1 - x0, t), (x0, y1 - t, x1 - x0, t),
                                               (x0, y0, t, y1 - y0), (x1 - t, y0, t, y1 - y0))):
            part.configure(bg=ACCENT)
            part.place(x=x, y=y, width=max(1, w), height=max(1, h))
            part.lift()

    def _pad_hover(self, widget):
        """Hover the focused control like the mouse would (and un-hover the last one), so
        it lights up, drips goo or shows its label the same way with a controller."""
        old = getattr(self, "_pad_hovered", None)
        if old is widget:
            return
        self._pad_hovered = widget
        for target, kind in ((old, "<Leave>"), (widget, "<Enter>")):
            if target is None:
                continue
            try:
                if not target.winfo_exists():
                    continue
                if hasattr(target, "_set_hover"):  # GooButton (Play)
                    target._set_hover(kind == "<Enter>")
                    continue
                # CTk widgets listen on their inner canvas; plain Tk widgets on themselves.
                getattr(target, "_canvas", target).event_generate(kind)
            except Exception:
                _note_error()

    def _pad_show_hints(self, show):
        bar = getattr(self, "_pad_hint_bar", None)
        if bar is None or not bar.winfo_exists():
            if not show:
                return
            bar = self._pad_hint_bar = ctk.CTkLabel(self, text="", fg_color=INPUT_BG, corner_radius=10, height=36,
                                                     text_color=TEXT_MUTED, font=(UI_FONT, 13))
            bar._pad_skip = True
        if not show:
            bar.place_forget()
            return
        overlay = self._pad_overlay()
        bar.configure(text="   " + self.PAD_HINTS[getattr(overlay, "pad_hints", "main") if overlay is not None else "main"] + "   ")
        settings = self.nav_buttons.get("🧰 Setup")
        if settings is not None and settings.winfo_ismapped():
            bar.place(in_=settings, relx=0.0, rely=0.5, x=-8, anchor="e")  # just left of Settings
        else:
            spot = self.topbar.tab_center("🧰 Setup") if hasattr(self.topbar, "tab_center") else None
            if spot is not None:  # just left of the Settings lobe
                bar.place(in_=self.topbar, x=spot[0] - self.topbar.even / 2 - 30, y=spot[1], anchor="e")
            else:
                bar.place(in_=self.topbar, relx=1.0, rely=0.5, x=-120, anchor="e")
        bar.lift()

    # --- moving and pressing ---
    def _pad_move(self, dx, dy):
        current = self._pad_current()
        if current is None:
            return self._pad_focus(self._pad_default())
        if dx and self._pad_kind(current) == "slider":
            return self._pad_nudge_slider(current, dx)
        x0, y0, x1, y1 = self._pad_rect(current)
        cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
        best, best_score = None, None
        for target in self._pad_targets():
            if target is current:
                continue
            a0, b0, a1, b1 = self._pad_rect(target)
            tx, ty = (a0 + a1) / 2, (b0 + b1) / 2
            if dy:
                if (ty - cy) * dy <= 4:
                    continue
                along = max(0, (b0 - y1) if dy > 0 else (y0 - b1))
                across = max(0, a0 - x1, x0 - a1)  # 0 when they overlap side by side
                score = along + 3 * across + 0.05 * abs(tx - cx)
            else:
                if (tx - cx) * dx <= 4:
                    continue
                along = max(0, (a0 - x1) if dx > 0 else (x0 - a1))
                across = max(0, b0 - y1, y0 - b1)
                score = along + 4 * across + 0.05 * abs(ty - cy)
            if best_score is None or score < best_score:
                best, best_score = target, score
        if best is not None:
            self._pad_focus(best)
        elif dy:
            self._pad_scroll(dy)  # nothing further that way: show the rest of the page

    def _pad_scroll(self, direction):
        current = self._pad_current()
        frame = self._pad_scrollable(current) if current is not None else None
        if frame is None and self._pad_overlay() is None:
            frame = self.views.get(self._current_view)
        canvas = getattr(frame, "_parent_canvas", None)
        if canvas is not None:
            canvas.yview_scroll(direction * 3, "units")
            self._pad_refresh_ring()

    def _pad_nudge_slider(self, slider, direction):
        try:
            low, high = float(slider.cget("from_")), float(slider.cget("to"))
            steps = slider.cget("number_of_steps") or 20
        except (ValueError, tkinter.TclError):
            return
        value = min(max(low, high), max(min(low, high), slider.get() + direction * (high - low) / steps))
        slider.set(value)
        if getattr(slider, "_command", None):
            slider._command(slider.get())

    def _pad_activate(self):
        widget = self._pad_current()
        if widget is None:
            return self._pad_focus(self._pad_default())
        kind = self._pad_kind(widget)
        if kind == "button":
            widget.invoke()
        elif kind == "toggle":
            widget.toggle()
        elif kind == "radio":
            widget.invoke()
        elif kind == "choice":
            self._pad_pick_value(widget)
        elif kind == "entry":
            self._pad_edit_entry(widget)
        elif kind == "text":
            self._pad_edit_textbox(widget)
        elif kind == "click":
            part = self._pad_click_part(widget)
            if part is not None:
                x, y = part.winfo_width() // 2, part.winfo_height() // 2
                part.event_generate("<Button-1>", x=x, y=y)
                part.event_generate("<ButtonRelease-1>", x=x, y=y)
        self.after(60, self._pad_refresh_ring)

    def _gamepad_button(self, code):
        if not self._gamepad_active(code):
            return
        self._pad_state()
        if self._pad_overlay() is None and self.big_screen_button(code):
            return
        if code == self.PAD_START and self._pad_overlay() is None:
            return self.open_big_screen()
        if not self._pad_mode and code == self.PAD_A:
            return self._pad_set_mode(True)  # the first press only shows where you are
        self._pad_set_mode(True)
        overlay = self._pad_overlay()
        if overlay is not None:
            action = overlay.pad_keys.get(code)
            if action is not None:
                action()
            elif code == self.PAD_A:
                self._pad_activate()
            elif code == self.PAD_B:
                overlay.pad_cancel()
            return
        if code == self.PAD_A:
            self._pad_activate()
        elif code == self.PAD_B:
            if self._current_view != "📚 Library":
                self._pad_switch("📚 Library")
        elif code in (self.PAD_LB, self.PAD_RB):
            self._gamepad_page(-1 if code == self.PAD_LB else 1)

    def _gamepad_axis(self, code, direction):
        """Called on every change of a stick or D-pad direction, release (0) included."""
        self._pad_state()
        if not direction:
            self._pad_held.pop(code, None)
            return
        if not self._gamepad_active((code, direction)):
            return
        token = object()
        self._pad_held[code] = (direction, token)
        self._pad_axis_step(code, direction, token, first=True)

    def _pad_axis_step(self, code, direction, token, first=False):
        """One step, then repeat while the direction is held (like holding an arrow key)."""
        if self._pad_held.get(code, (None, None))[1] is not token or self.closing:
            return
        if code in (0x03, 0x04):  # right stick: scroll
            if code == 0x04:
                self._pad_set_mode(True)
                self._pad_scroll(direction)
        elif self._pad_overlay() is None and self.big_screen_axis(code, direction):
            pass
        elif not self._pad_mode:
            return self._pad_set_mode(True)  # the first press only shows where you are
        elif code in (0x00, 0x10):
            self._pad_move(direction, 0)
        elif code in (0x01, 0x11):
            self._pad_move(0, direction)
        self.after(380 if first else 110, self._pad_axis_step, code, direction, token)

    def _pad_switch(self, name):
        self.switch_view(name)
        self._pad_point = None
        self.after(80, lambda: self._pad_focus(self._pad_default()))

    def _gamepad_page(self, step):
        pages = self.GAMEPAD_PAGES
        current = pages.index(self._current_view) if self._current_view in pages else 0
        self._pad_switch(pages[(current + step) % len(pages)])

    # ----- popups that work with a controller, a mouse and a keyboard -----
    def _pad_open_overlay(self, title, hints="list"):
        self._pad_state()
        frame = ctk.CTkFrame(self, fg_color=CARD_BG, corner_radius=16, border_width=2, border_color=ACCENT)
        frame.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(frame, text=title, text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=18, weight="bold")).grid(row=0, column=0, sticky="ew", padx=22, pady=(18, 6))
        frame.pad_keys, frame.pad_hints, frame.pad_default, frame.pad_return = {}, hints, None, None
        frame.pad_cancel = lambda: None
        frame._pad_prev = (self._pad_focused, self._pad_point)
        frame.place(relx=0.5, rely=0.5, anchor="center")
        frame.lift()
        self._pad_overlays.append(frame)
        return frame

    def _pad_close_overlay(self, frame):
        if frame in self._pad_overlays:
            self._pad_overlays.remove(frame)
        self._pad_focused, self._pad_point = getattr(frame, "_pad_prev", (None, None))
        try:
            frame.grab_release()
            frame.destroy()
        except tkinter.TclError:
            pass
        below = self._pad_overlay()
        if below is not None:
            try:
                below.grab_set()
            except tkinter.TclError:
                pass
        self._pad_refresh_ring()

    def _pad_start_overlay(self, frame):
        """Show it and put the highlight on its default control."""
        frame.update_idletasks()
        try:
            frame.grab_set()  # the page behind can't be clicked while it's open
        except tkinter.TclError:
            pass
        if getattr(self, "_pad_mode", False):
            self._pad_focused = None
            self._pad_focus(self._pad_default())
        else:
            self._pad_refresh_ring()

    def _goop_dialog(self, title, message, buttons, default=0, cancel=None):
        """A Goop-styled message box. Returns the index of the button pressed."""
        frame = self._pad_open_overlay(title)
        ctk.CTkLabel(frame, text=message, text_color=TEXT_MUTED, anchor="w", justify="left", wraplength=480,
                     font=(UI_FONT, 14)).grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 16))
        row = ctk.CTkFrame(frame, fg_color="transparent")
        row.grid(row=2, column=0, sticky="e", padx=18, pady=(0, 18))
        answer = tkinter.StringVar(value="")
        made = []
        for index, label in enumerate(buttons):
            primary = index == default
            button = ctk.CTkButton(row, text=label, width=96, height=36, corner_radius=10,
                                   fg_color=ACCENT if primary else "transparent", hover_color=ACCENT_HOVER if primary else HOVER_BG,
                                   text_color=BLACK if primary else TEXT, border_width=0 if primary else 1, border_color=CARD_BORDER,
                                   command=lambda i=index: answer.set(str(i)))
            button.pack(side="left", padx=4)
            made.append(button)
        frame.pad_default = made[default]
        frame.pad_cancel = lambda: answer.set(str(default if cancel is None else cancel))
        frame.pad_return = lambda: answer.set(str(default))
        self._pad_start_overlay(frame)
        if not getattr(self, "_pad_mode", False):
            made[default].focus_set()
        self.wait_variable(answer)
        self._pad_close_overlay(frame)
        return int(answer.get())

    def _install_goop_dialogs(self):
        """Message boxes and Browse windows that a controller can use too."""
        if getattr(self, "_goop_dialogs_installed", False):
            return
        self._goop_dialogs_installed = True
        native = {name: getattr(messagebox, name) for name in
                  ("askyesno", "askyesnocancel", "askokcancel", "showinfo", "showwarning", "showerror")}
        app = self

        def ready():
            try:
                return not app.closing and app.winfo_viewable()
            except tkinter.TclError:
                return False

        def make(name, buttons, convert, cancel=None):
            def ask(title=None, message=None, **options):
                if not ready():
                    return native[name](title, message, **options)
                return convert(app._goop_dialog(title or "Goop", message or "", buttons, cancel=cancel))
            return ask
        messagebox.askyesno = make("askyesno", ("Yes", "No"), lambda i: i == 0, cancel=1)
        messagebox.askokcancel = make("askokcancel", ("OK", "Cancel"), lambda i: i == 0, cancel=1)
        messagebox.askyesnocancel = make("askyesnocancel", ("Yes", "No", "Cancel"), lambda i: (True, False, None)[i], cancel=2)
        for name in ("showinfo", "showwarning", "showerror"):
            setattr(messagebox, name, make(name, ("OK",), lambda _i: "ok"))

        files = {name: getattr(filedialog, name) for name in
                 ("askdirectory", "askopenfilename", "askopenfilenames", "asksaveasfilename")}

        def browse(name, mode):
            def ask(**options):
                if not getattr(app, "_pad_mode", False) or not ready():
                    return files[name](**options)  # mouse and keyboard: the usual file window
                return app._pad_browse(mode, **options)
            return ask
        filedialog.askdirectory = browse("askdirectory", "dir")
        filedialog.askopenfilename = browse("askopenfilename", "file")
        filedialog.askopenfilenames = browse("askopenfilenames", "files")
        filedialog.asksaveasfilename = browse("asksaveasfilename", "save")

    PAD_KEY_ROWS = ("1234567890", "qwertyuiop", "asdfghjkl'", "zxcvbnm,.-", "/_:=~+@()\"")

    def _ask_text(self, title, prompt="", initial="", multiline=False):
        """Ask for text. With a controller it shows an on-screen keyboard. Returns None if cancelled."""
        self._pad_state()
        frame = self._pad_open_overlay(title, hints="keys")
        if prompt:
            ctk.CTkLabel(frame, text=prompt, text_color=TEXT_MUTED, anchor="w", justify="left", wraplength=560,
                         font=(UI_FONT, 13)).grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 8))
        if multiline:
            box = ctk.CTkTextbox(frame, width=600, height=130, fg_color=INPUT_BG, border_width=1, border_color=BORDER_COLOR,
                                 font=(MONO_FONT, 13))
            box.insert("1.0", initial)
            text_of = lambda: box.get("1.0", "end-1c")
            insert = lambda s: box.insert("insert", s)
            backspace = lambda: box.delete("insert-1c")
        else:
            box = ctk.CTkEntry(frame, width=600, height=38, fg_color=INPUT_BG, border_color=BORDER_COLOR, font=(MONO_FONT, 14))
            box.insert(0, initial)
            text_of = box.get
            insert = lambda s: box.insert("insert", s)
            backspace = lambda: box.index("insert") and box.delete(box.index("insert") - 1)
        box._pad_skip = True  # typed into with the keys below, not highlighted itself
        box.grid(row=2, column=0, sticky="ew", padx=22, pady=(0, 10))
        answer = tkinter.StringVar(value="")
        done = lambda: answer.set("done")
        frame.pad_cancel = lambda: answer.set("cancel")
        letters = []
        shift = [False]

        def flip_shift():
            shift[0] = not shift[0]
            for button, char in letters:
                button.configure(text=char.upper() if shift[0] else char)
        if getattr(self, "_pad_mode", False):
            keys = ctk.CTkFrame(frame, fg_color="transparent")
            keys.grid(row=3, column=0, padx=22, pady=(0, 8))
            first = None
            for r, row_keys in enumerate(self.PAD_KEY_ROWS):
                for c, char in enumerate(row_keys):
                    button = ctk.CTkButton(keys, text=char, width=50, height=38, corner_radius=8, fg_color=INPUT_BG,
                                           hover_color=HOVER_BG, text_color=TEXT, font=(MONO_FONT, 15),
                                           command=lambda ch=char: insert(ch.upper() if shift[0] else ch))
                    button.grid(row=r, column=c, padx=2, pady=2)
                    if char.isalpha():
                        letters.append((button, char))
                    if char == "q":
                        first = button
            frame.pad_default = first
        controls = ctk.CTkFrame(frame, fg_color="transparent")
        controls.grid(row=4, column=0, sticky="ew", padx=20, pady=(0, 18))
        actions = [("Shift", flip_shift), ("Space", lambda: insert(" ")), ("Delete", backspace)]
        if multiline:
            actions.append(("New line", lambda: insert("\n")))
        actions += [("Clear", lambda: box.delete("1.0", "end") if multiline else box.delete(0, "end")),
                    ("Cancel", frame.pad_cancel), ("Done", done)]
        for label, command in actions:
            primary = label == "Done"
            ctk.CTkButton(controls, text=label, width=74, height=36, corner_radius=10,
                          fg_color=ACCENT if primary else "transparent", hover_color=ACCENT_HOVER if primary else HOVER_BG,
                          text_color=BLACK if primary else TEXT, border_width=0 if primary else 1, border_color=CARD_BORDER,
                          command=command).pack(side="left", padx=3)
        frame.pad_keys = {self.PAD_X: backspace, self.PAD_Y: lambda: insert(" "),
                          self.PAD_START: done, self.PAD_LB: flip_shift}
        if not multiline:
            frame.pad_return = done
        self._pad_start_overlay(frame)
        if not getattr(self, "_pad_mode", False):
            box.focus_set()
        self.wait_variable(answer)
        text = text_of()
        self._pad_close_overlay(frame)
        return text if answer.get() == "done" else None

    def _pad_edit_entry(self, entry):
        hint = ""
        try:
            hint = entry.cget("placeholder_text") or ""
        except (ValueError, tkinter.TclError):
            pass
        text = self._ask_text("Type", hint, entry.get())
        if text is None:
            return
        entry.delete(0, "end")
        entry.insert(0, text)
        for event in ("<KeyRelease>", "<FocusOut>"):
            entry._entry.event_generate(event)  # what typing would have set off (search, saving)

    def _pad_edit_textbox(self, box):
        text = self._ask_text("Type", "", box.get("1.0", "end-1c"), multiline=True)
        if text is None:
            return
        box.delete("1.0", "end")
        box.insert("1.0", text)
        for event in ("<KeyRelease>", "<FocusOut>"):
            box._textbox.event_generate(event)

    def _pad_pick_value(self, widget):
        values = [str(v) for v in (widget.cget("values") or [])]
        current = widget.get()
        frame = self._pad_open_overlay("Choose")
        answer = tkinter.StringVar(value="")
        holder = ctk.CTkScrollableFrame(frame, width=420, height=min(360, 44 * max(1, len(values)) + 8), fg_color="transparent")
        holder.grid(row=1, column=0, sticky="nsew", padx=16, pady=(0, 8))
        for value in values:
            chosen = value == current
            button = ctk.CTkButton(holder, text=("✓  " if chosen else "     ") + value, anchor="w", height=38, corner_radius=8,
                                   fg_color=ACCENT_SOFT if chosen else "transparent", hover_color=HOVER_BG, text_color=TEXT,
                                   command=lambda v=value: answer.set("=" + v))
            button.pack(fill="x", pady=2)
            if chosen:
                frame.pad_default = button
        if isinstance(widget, ctk.CTkComboBox):
            ctk.CTkButton(holder, text="     Type your own…", anchor="w", height=38, corner_radius=8, fg_color="transparent",
                          hover_color=HOVER_BG, text_color=TEXT_MUTED, command=lambda: answer.set("type")).pack(fill="x", pady=2)
        frame.pad_cancel = lambda: answer.set("cancel")
        ctk.CTkButton(frame, text="Cancel", width=96, height=34, fg_color="transparent", border_width=1, border_color=CARD_BORDER,
                      hover_color=HOVER_BG, text_color=TEXT, command=frame.pad_cancel).grid(row=2, column=0, sticky="e", padx=20, pady=(0, 16))
        self._pad_start_overlay(frame)
        self.wait_variable(answer)
        self._pad_close_overlay(frame)
        result = answer.get()
        if result == "type":
            typed = self._ask_text("Type", "", current)
            result = "=" + typed if typed is not None else "cancel"
        if result.startswith("="):
            widget.set(result[1:])
            if getattr(widget, "_command", None):
                widget._command(result[1:])

    def _pad_browse(self, mode, title=None, initialdir=None, filetypes=None, initialfile=None, defaultextension="", **_options):
        """A folder browser for the controller. mode: dir, file, files or save."""
        home = os.path.expanduser("~")
        folder = initialdir if initialdir and os.path.isdir(initialdir) else home
        patterns = []
        for _label, spec in (filetypes or [])[:1]:
            patterns = [p for p in str(spec).split() if p not in ("*", "*.*")]
        name = [initialfile or ""]
        show_hidden = [False]
        frame = self._pad_open_overlay(title or "Choose a folder", hints="browse")
        where = ctk.CTkLabel(frame, text="", text_color=TEXT_MUTED, anchor="w", font=(MONO_FONT, 12))
        where.grid(row=1, column=0, sticky="ew", padx=22, pady=(0, 6))
        places = ctk.CTkFrame(frame, fg_color="transparent")
        places.grid(row=2, column=0, sticky="w", padx=18, pady=(0, 6))
        holder = ctk.CTkScrollableFrame(frame, width=600, height=330, fg_color=INPUT_BG)
        holder.grid(row=3, column=0, sticky="nsew", padx=18, pady=(0, 8))
        bottom = ctk.CTkFrame(frame, fg_color="transparent")
        bottom.grid(row=4, column=0, sticky="ew", padx=18, pady=(0, 16))
        answer = tkinter.StringVar(value="")
        frame.pad_cancel = lambda: answer.set("cancel")

        def small(parent, text, command, primary=False):
            return ctk.CTkButton(parent, text=text, height=34, width=10, corner_radius=10,
                                 fg_color=ACCENT if primary else "transparent", hover_color=ACCENT_HOVER if primary else HOVER_BG,
                                 text_color=BLACK if primary else TEXT, border_width=0 if primary else 1, border_color=CARD_BORDER,
                                 command=command)

        def show(path):
            nonlocal folder
            folder = path
            where.configure(text=path)
            for child in holder.winfo_children():
                child.destroy()
            try:
                names = sorted(os.listdir(path), key=str.lower)
            except OSError as exc:
                names = []
                ctk.CTkLabel(holder, text=f"Can't open this folder: {exc.strerror}", text_color=WARNING).pack(anchor="w", pady=6)
            rows = []
            if os.path.dirname(path) != path:
                rows.append(("⬆   Up one folder", lambda: show(os.path.dirname(path)), TEXT_MUTED))
            for entry in names:
                if entry.startswith(".") and not show_hidden[0]:
                    continue
                full = os.path.join(path, entry)
                if os.path.isdir(full):
                    rows.append(("▸   " + entry, lambda f=full: show(f), TEXT))
                elif mode in ("file", "files") and (not patterns or any(fnmatch.fnmatch(entry.lower(), p.lower()) for p in patterns)):
                    rows.append(("     " + entry, lambda f=full: answer.set("=" + f), ACCENT))
            frame.pad_default = None
            for text, command, color in rows[:400]:
                button = ctk.CTkButton(holder, text=text, anchor="w", height=34, corner_radius=8, fg_color="transparent",
                                       hover_color=HOVER_BG, text_color=color, font=(UI_FONT, 13), command=command)
                button.pack(fill="x", pady=1)
                frame.pad_default = frame.pad_default or button
            holder._parent_canvas.yview_moveto(0)
            self._pad_focused = None
            self.after(40, lambda: getattr(self, "_pad_mode", False) and self._pad_focus(self._pad_default()))

        def toggle_hidden():
            show_hidden[0] = not show_hidden[0]
            show(folder)

        def rename():
            typed = self._ask_text("File name", "", name[0])
            if typed:
                name[0] = typed
                save_button.configure(text=f"Save as {typed}")
        spots = [("Home", home), ("Steam games", os.path.join(home, ".local", "share", "Steam", "steamapps", "common")),
                 ("Drives", f"/run/media/{os.environ.get('USER', '')}"), ("Computer", "/")]
        for label, path in spots:
            if os.path.isdir(path):
                small(places, label, lambda p=path: show(p)).pack(side="left", padx=3)
        small(places, "Hidden folders", toggle_hidden).pack(side="left", padx=3)
        small(bottom, "Cancel", frame.pad_cancel).pack(side="right", padx=3)
        save_button = None
        if mode == "dir":
            small(bottom, "Choose this folder", lambda: answer.set("=" + folder), primary=True).pack(side="right", padx=3)
        elif mode == "save":
            save_button = small(bottom, f"Save as {name[0]}", lambda: answer.set("=" + os.path.join(folder, name[0])), primary=True)
            save_button.pack(side="right", padx=3)
            small(bottom, "Rename", rename).pack(side="right", padx=3)
        show(folder)
        self._pad_start_overlay(frame)
        self.wait_variable(answer)
        self._pad_close_overlay(frame)
        result = answer.get()
        path = result[1:] if result.startswith("=") else ""
        if path and mode == "save" and defaultextension and not os.path.splitext(path)[1]:
            path += defaultextension
        return (path,) if mode == "files" and path else (() if mode == "files" else path)
