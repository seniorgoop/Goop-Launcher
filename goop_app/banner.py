"""The animated slime banner at the top of the Play page. Part of the GoopLauncher window class."""
import os
import time
try:
    from PIL import Image
except ImportError:  # the banner falls back to a still picture
    Image = None
from goop_app.common import (
    _note_error,
    ACCENT,
    BLACK,
    BORDER_COLOR,
    DANGER,
    HERO_BG,
    SUCCESS,
    TEXT,
    TEXT_FAINT,
    TEXT_MUTED,
    UI_FONT,
    WARNING,
    _blend,
    _pixel_font,
)
from goop_app.goo import (
    ANIM_DT,
    GooButton,
    SlimeBanner,
    _slime_res,
    _blit,
    _slime_bar_cell,
)


class PlayBanner:
    def _schedule_hero_art(self):
        """Rebuild the banner shortly after the last resize."""
        if self._hero_art_after is not None:
            self.after_cancel(self._hero_art_after)
        self._hero_art_after = self.after(120, self._draw_hero_art)

    PLAY_BANNER_MAX, PLAY_BANNER_MIN = 230, 160

    def _fit_play_banner(self):
        """Banner height for this window: full size when there's room, shorter on small screens."""
        canvas = getattr(self, "hero_art", None)
        if canvas is None:
            return
        scale = self.play_left._get_widget_scaling()
        # About 500 (unscaled) px go to the top bar, tiles and log below the banner.
        height = max(self.PLAY_BANNER_MIN, min(self.PLAY_BANNER_MAX, int(self.winfo_height() - 500 * scale)))
        if int(canvas.cget("height")) != height:
            canvas.configure(height=height)
        if getattr(self, "_current_view", None) == "🏠 Dashboard":
            self.content_area.grid_configure(pady=(10 if height >= 200 else 2, 8))

    def _draw_hero_art(self):
        """Set up the slime scene for the banner's size and start animating it."""
        self._hero_art_after = None
        canvas = getattr(self, "hero_art", None)
        if canvas is None:
            return
        width, height = max(300, canvas.winfo_width()), max(self.PLAY_BANNER_MIN, canvas.winfo_height())
        cell = _slime_bar_cell(width)
        cols, rows = -(-width // cell), -(-height // cell)
        canvas.delete("all")
        if Image is None:
            self._goo = None
            canvas.create_rectangle(0, 0, width, height, fill=HERO_BG, outline="")
        else:
            self._goo = SlimeBanner(cols, rows, ACCENT, BLACK, HERO_BG, res=_slime_res(cell))
            self._goo_cell = cell
            self._hero_img_item = canvas.create_image(0, 0, anchor="nw")
        self._draw_banner_text()
        if self._goo is not None:
            try:
                self._render_hero_frame()
            except Exception:
                _note_error()
                pass
        self._resume_animations()

    def _hero_tick(self):
        self._hero_anim_after = None
        goo = getattr(self, "_goo", None)
        if goo is None or self.closing:
            return
        if not self._in_view("🏠 Dashboard"):
            return  # stopped; _resume_animations starts it again
        # Dozing: one 10 fps tick every 300 ms, so a third of the speed at ~3 fps (nobody's watching).
        dt = 1.0 if self._dozing else ANIM_DT
        try:
            goo.step(dt)
            self._render_hero_frame()
            if isinstance(self.hero_play_btn, GooButton):
                self.hero_play_btn.step(dt=dt)
                self.hero_play_btn.render()
            if getattr(self, "goo_pal", None) is not None:
                if (not self._dozing and self.goo_pal.mood == "idle"
                        and time.monotonic() - self._last_input > self.PAL_DOZE_SECONDS):
                    self._dozing = True
                    self._refresh_dashboard_hero()
                self.goo_pal.step(dt)
                self.goo_pal.render()
                self._pal_chatter()
        except Exception:
            _note_error()
            pass  # one bad frame must never stop the animation for good
        # While the buddy dozes nobody is watching, so a third of the frame rate is plenty.
        self._hero_anim_after = self.after(self.HERO_FRAME_MS * (6 if self._dozing else 1), self._hero_tick)

    def _render_hero_frame(self):
        frame = self._goo.render()
        _blit(self.hero_art, self._hero_img_item, frame, self._goo_cell // self._goo.res)

    def _draw_banner_text(self):
        canvas = self.hero_art
        canvas.delete("banner_text")
        title, status, color = self._banner_text
        height = max(self.PLAY_BANNER_MIN, canvas.winfo_height())
        x = 28  # lines up with the page content below the banner
        lift = 0 if height >= 200 else 16  # a short banner moves its text down, closer to the tiles
        height += lift
        canvas.create_text(x + 2, height - 64, text=title, anchor="sw", fill=BLACK, tags="banner_text",
                           font=_pixel_font((UI_FONT, 30, "bold")))
        canvas.create_text(x, height - 66, text=title, anchor="sw", fill=TEXT, tags="banner_text",
                           font=_pixel_font((UI_FONT, 30, "bold")))
        canvas.create_text(x, height - 30, text=status, anchor="sw", fill=color, tags="banner_text",
                           font=_pixel_font((UI_FONT, 14)))

    def _set_banner_status(self, status, color):
        text = ("Grand Theft Auto VI", status, color)
        if text != self._banner_text:
            self._banner_text = text
            self._draw_banner_text()

    def _hero_primary_action(self):
        """Play when everything is ready; otherwise take the player to Setup."""
        if self.hero_play_btn.cget("text").endswith("Finish setup"):
            # Open the first section that still needs attention.
            states = getattr(self, "_setup_states", {})
            first = next((key for key in ("game", "port") if states.get(key) != "ok"), "game")
            self.switch_view("🧰 Setup", section=first)
        else:
            self._finish_setup(open_play=False)  # pressing Play also ends first-run setup
            self.run_runner()

    def _set_chip(self, key, text, tone):
        """Record a readiness tone (used by Setup's status dots) and update its label if shown."""
        self._chip_tones[key] = tone
        label = self.hero_chips.get(key)
        if label is None:
            return
        color = {"ok": SUCCESS, "warn": WARNING, "bad": DANGER}.get(tone, TEXT_FAINT)
        if label.cget("text") != text:
            label.configure(text=text, text_color=TEXT if tone != "bad" else DANGER)
        if self._chip_dots[key].cget("text_color") != color:
            self._chip_dots[key].configure(text_color=color)

    def _refresh_dashboard_hero(self):
        """Update the hero banner, readiness chips and quick stats (cheap; runs each second)."""
        if not hasattr(self, "hero_play_btn"):
            return
        game_exe = os.path.expanduser(self.game_exe_entry.get().strip() or self.detected_exe)
        game_ok = bool(game_exe) and os.path.isfile(game_exe) and os.path.basename(game_exe).lower() == "game_scarlett_master.exe"
        runner = os.path.expanduser(self.launch_file_entry.get().strip())
        runner_ok = bool(runner) and os.path.isfile(runner)
        port = self.preset_var.get()
        proton = self.proton_var.get() if hasattr(self, "proton_var") else "UMU default"

        scanning = getattr(self, "_game_scan_running", False)
        if scanning and not game_ok:
            self._set_chip("game", "Searching…", "neutral")
        else:
            self._set_chip("game", "Found" if game_ok else "Not found", "ok" if game_ok else "bad")
        self._set_chip("port", port if runner_ok else f"{port} (not installed)", "ok" if runner_ok else "warn")
        self._set_chip("proton", os.path.basename(proton.rstrip("/")) if proton and proton != "UMU default" else "UMU default", "neutral")
        shader_info = getattr(self, "_shader_info", {}) or {}
        if getattr(self, "_precompiling", False):
            self._set_chip("shaders", "Compiling…", "warn")
        elif shader_info.get("pending") and shader_info.get("replay"):
            self._set_chip("shaders", f"{len(shader_info['pending'])} to precompile", "warn")
        elif shader_info.get("replay") and shader_info.get("recordings"):
            self._set_chip("shaders", "Precompiled", "ok")
        elif hasattr(self, "shader_cache_var") and self.shader_cache_var.get():
            self._set_chip("shaders", "Cache on", "neutral")
        else:
            self._set_chip("shaders", "Cache off", "neutral")

        # Setup sidebar status dots.
        self._set_setup_state("game", "ok" if game_ok else (None if scanning else "bad"))
        self._set_setup_state("port", "ok" if runner_ok else "warn")
        self._set_setup_state("shaders", {"ok": "ok", "warn": "warn"}.get(self._chip_tones.get("shaders")))

        with self.operation_lock:
            token = self.active_operation
        running_game = token is not None and token.get("kind") == "launch"
        other_game = None
        if running_game:
            with self.perf_lock:
                session = self.perf_session or {}
                started = session.get("started_monotonic")
                other_game = session.get("port") if session.get("game") else None  # a Library game, not GTA VI
            elapsed = self._format_duration(time.monotonic() - started) if started else ""
            status, color = (f"{other_game} is running" if other_game else f"Playing on {port}  ·  {elapsed}".rstrip(" ·")), SUCCESS
            if getattr(self, "_precompiling", False):
                status, color = "Compiling shaders first, the game starts right after", WARNING
            play_text, play_state = ("▶   Play", "disabled") if other_game else ("●   Running", "disabled")
        elif token is not None:
            status, color = f"{str(token.get('kind', 'Working')).capitalize()} in progress…", ACCENT
            play_text, play_state = "▶   Play", "disabled"
        elif game_ok and runner_ok:
            status, color = f"Ready  ·  {port}", TEXT_MUTED
            play_text, play_state = "▶   Play", "normal"
        elif scanning and not game_ok:
            status, color = "Looking for your GTA VI install…", TEXT_MUTED
            play_text, play_state = "▶   Play", "disabled"
        else:
            missing = [] if game_ok else ["find the game"]
            if not runner_ok:
                missing.append(f"install {port}")
            status, color = "Setup isn't finished: " + " and ".join(missing), WARNING
            play_text, play_state = "Finish setup", "normal"
        self._set_banner_status(status, color)
        if self.hero_play_btn.cget("text") != play_text or self.hero_play_btn.cget("state") != play_state:
            self.hero_play_btn.configure(
                text=play_text, state=play_state,
                fg_color=SUCCESS if running_game and not other_game else ACCENT,
                text_color_disabled=BLACK if running_game and not other_game else TEXT_FAINT,
            )
        stop_visible = self.hero_stop_btn.grid_info() != {}
        if (token is not None) != stop_visible:
            if token is not None:
                self.hero_stop_btn.configure(text_color=DANGER, border_color=_blend(BORDER_COLOR, DANGER, 0.6))
                self.hero_stop_btn.grid()
            else:
                self.hero_stop_btn.grid_remove()

        # This page is GTA VI's: its stats leave out the Library's other games.
        items = [item for item in self.benchmark_history_items or [] if (item.get("game") or "gta") == "gta"]
        latest = items[0] if items else None
        fps = latest.get("benchmark_fps_average") if latest else None
        total = sum(float(item.get("duration_seconds") or 0) for item in items)
        stats = {
            "last_fps": f"{fps:.0f} FPS" if isinstance(fps, (int, float)) else "—",
            "last_played": self._friendly_date(latest.get("started_at", "")) if latest else "Never",
            "playtime": self._short_duration(total) if items else "—",
            "sessions": str(len(items)),
        }
        for key, value in stats.items():
            label = self.hero_stats.get(key)
            if label is not None and label.cget("text") != value:
                label.configure(text=value)
        self._render_play_sessions(items)
        self._refresh_play_overview(items)
        self._update_play_extras(running_game, game_ok and runner_ok, not (game_ok and runner_ok) and not scanning,
                                 fps, total)
