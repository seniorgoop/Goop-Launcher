import base64
import io
import os
import random
import threading
import time
import tkinter
import tkinter.font
from datetime import datetime


from . import library
from .goo import ANIM_DT, GooCel, SlimeCeiling, SpeechBubble, _slime_bar_cell, cover_goo_frames
from .goo_pal import GooPal
from .common import (
    _themed_logo_files,
    ACCENT,
    ACCENT_SOFT,
    APP_ROOT,
    Image,
    BLACK,
    SURFACE_2,
    TEXT,
    TEXT_MUTED,
    TEXT_FAINT,
    UI_FONT,
    _note_error,
    _pixel_font,
)

BIG_COVER = (250, 375)
BIG_SELECTED = (320, 480)
BIG_GAP = 40


class BigScreen:
    """Mixin providing a full‑screen big‑screen mode."""

    def big_screen_items(self):
        """Return list of items for the big screen."""
        items = []
        lib_games = library.filter_games(
            self.library_games, "", "All games", "Recently played"
        )
        lib_names = {library.clean_name(g["name"]).casefold() for g in lib_games}
        running_id = self._library_running[0] if self._library_running else None
        for g in lib_games:
            if running_id == g["id"]:
                sub = "Playing now"
            elif library.total_play_seconds(g):
                sub = f"Played {library.format_play_time(library.total_play_seconds(g))}"
            else:
                sub = "Not played yet"
            items.append(
                {
                    "kind": "game",
                    "id": g["id"],
                    "name": g["name"],
                    "cover": g.get("cover", ""),
                    "grey": False,
                    "sub": sub,
                    "game": g,
                }
            )
        owned = getattr(self, "_library_owned", [])
        for o in owned:
            name_clean = library.clean_name(o["name"]).casefold()
            if name_clean not in lib_names:
                items.append(
                    {
                        "kind": "owned",
                        "id": o["app"],
                        "name": library.clean_name(o["name"]),
                        "cover": o.get("cover", ""),
                        "grey": True,
                        "sub": f"Not installed · {'GOG' if o.get('store') == 'gog' else 'Epic'}",
                        "game": o,
                    }
                )
        return items

    def open_big_screen(self):
        """Enter big‑screen mode."""
        if self._big_alive():
            return
        self._big_was_full = bool(self.attributes("-fullscreen"))
        self.attributes("-fullscreen", True)
        self._big = tkinter.Canvas(
            self, bg=BLACK, highlightthickness=0, borderwidth=0
        )
        self._big.place(x=0, y=0, relwidth=1, relheight=1)
        self._big.tk.call("raise", self._big._w)  # Canvas.lift() raises canvas items, not the widget
        self._big.focus_set()
        self._big_items = self.big_screen_items()
        self._big_index = 0
        self._big_offset = 0.0
        self._big_photos = {}
        self._big_photos_data = {}
        self._big_anim = None
        self._big_start_extras()
        self._big.bind("<Left>", lambda e: self._big_move(-1))
        self._big.bind("<Right>", lambda e: self._big_move(1))
        self._big.bind("<Return>", lambda e: self._big_activate())
        self._big.bind("<space>", lambda e: self._big_activate())
        self._big.bind("<Escape>", lambda e: self.close_big_screen())
        self._big.bind("<BackSpace>", lambda e: self.close_big_screen())
        self._big.bind("<Configure>", lambda e: self._big_draw())
        self._big.bind("<Button-1>", self._big_click)
        self._big.bind("<MouseWheel>", self._big_wheel)
        self._big.bind("<Button-4>", lambda e: self._big_move(-1))
        self._big.bind("<Button-5>", lambda e: self._big_move(1))
        self._big_draw()
        self._big_load_covers()
        self._big_clock()
        # the top bar's falling drops stop now (see _ceiling_shown); cover the last ones
        self.after(80, lambda: self._big_alive() and self._big.tk.call("raise", self._big._w))

    def _big_alive(self):
        return getattr(self, "_big", None) is not None and self._big.winfo_exists()

    def close_big_screen(self):
        """Exit big‑screen mode."""
        if self._big_anim:
            self.after_cancel(self._big_anim)
            self._big_anim = None
        self._big_stop_extras()
        if self._big:
            self._big.destroy()
            self._big = None
        self._big_photos = {}
        self.attributes("-fullscreen", self._big_was_full)
        self.focus_set()
        self._resume_animations()

    def _big_scale(self):
        """Sizes are made for a 1920x1080 screen; scale them to the real one. Tk works in real
        pixels, so the system's display scaling (often 150% on Windows) must not be added on top."""
        canvas = getattr(self, "_big", None)
        width = canvas.winfo_width() if canvas is not None else 1
        height = canvas.winfo_height() if canvas is not None else 1
        if width < 200 or height < 200:  # not laid out yet
            width, height = self.winfo_screenwidth(), self.winfo_screenheight()
        return max(0.5, min(width / 1920, height / 1080))

    def _big_draw(self, _event=None):
        self._big.delete("all")
        w = self._big.winfo_width()
        h = self._big.winfo_height()
        s = self._big_scale()
        # The slime bar is its own widget on top of this canvas: keep the logo and clock below it.
        top = max(84 * s, SlimeCeiling.ROWS * _slime_bar_cell(w) + 14 * s)

        # Top area
        if getattr(self, "_big_logo", None):
            self._big.create_image(
                48 * s,
                top,
                image=self._big_logo,
                anchor="nw",
                tags="logo",
            )
        else:
            self._big.create_text(
                48 * s,
                top,
                text="Goop",
                fill=ACCENT,
                font=_pixel_font((UI_FONT, -int(44 * s), "bold"), display=True),
                anchor="nw",
            )
        self._big.create_text(
            w - 48 * s,
            top,
            text=time.strftime("%H:%M"),
            fill=TEXT_MUTED,
            font=_pixel_font((UI_FONT, -int(34 * s)), display=True),
            anchor="ne",
            tags="clock",
        )
        self._big.create_text(
            w - 48 * s,
            top + 44 * s,
            text=self._big_greeting_text(),
            fill=TEXT_FAINT,
            font=_pixel_font((UI_FONT, -int(22 * s)), display=True),
            anchor="ne",
            tags="greet",
        )

        items = self._big_items
        if not items:
            self._big.create_text(
                w / 2,
                h / 2,
                text="No games yet. Add some in the Library first.",
                fill=TEXT_MUTED,
                font=_pixel_font((UI_FONT, -int(32 * s)), display=True),
                anchor="center",
            )
            return

        cy = h * 0.47
        step = (BIG_COVER[0] + BIG_GAP) * s

        # Compute selected cover position and size
        selected_index = self._big_index
        selected_d = selected_index - self._big_offset
        selected_x = (
            w / 2
            + selected_d * step
            + max(-1.0, min(1.0, selected_d))
            * (BIG_SELECTED[0] - BIG_COVER[0])
            / 2
            * s
        )
        selected_width = BIG_SELECTED[0] * s
        selected_height = BIG_SELECTED[1] * s

        # Soft floor glow under selected cover
        for j in range(4):
            width_factor = 1.25 - j * (1.25 - 0.55) / 3
            rect_y = cy + selected_height / 2 + 18 * s + j * 6 * s
            self._big.create_rectangle(
                selected_x - width_factor * selected_width / 2,
                rect_y,
                selected_x + width_factor * selected_width / 2,
                rect_y + 6 * s,
                fill=ACCENT_SOFT,
                outline="",
            )

        # Draw covers
        for i, item in enumerate(items):
            d = i - self._big_offset
            x = (
                w / 2
                + d * step
                + max(-1.0, min(1.0, d))
                * (BIG_SELECTED[0] - BIG_COVER[0])
                / 2
                * s
            )
            if x < -step or x > w + step:
                continue
            selected = i == selected_index
            size = BIG_SELECTED if selected else BIG_COVER
            width = int(size[0] * s)
            height = int(size[1] * s)
            tag = f"cover{i}"
            if selected:
                if getattr(self, "_big_goo_key", None) == (item["cover"], i) and getattr(
                    self, "_big_goo_photo", None
                ) is not None:
                    photo = self._big_goo_photo
                    tag = (tag, "goo_sel")
                else:
                    photo = self._big_photos.get((item["cover"], True))
            else:
                photo = self._big_photos.get((item["cover"], False))
            if photo is not None:
                self._big.create_image(x, cy, image=photo, tags=tag)
            else:
                self._big.create_rectangle(
                    x - width / 2,
                    cy - height / 2,
                    x + width / 2,
                    cy + height / 2,
                    fill=SURFACE_2,
                    outline="",
                    tags=tag,
                )
                self._big.create_text(
                    x,
                    cy,
                    text=item["name"][:1].upper(),
                    fill=TEXT_FAINT,
                    font=_pixel_font((UI_FONT, -int(60 * s)), display=True),
                    tags=tag,
                )

        # Pixel frame around selected cover
        px = int(5 * s) or 1
        self._big_pixel_frame(
            selected_x - selected_width / 2 - 8 * s,
            cy - selected_height / 2 - 8 * s,
            selected_x + selected_width / 2 + 8 * s,
            cy + selected_height / 2 + 8 * s,
            ACCENT,
            px,
            f"cover{selected_index}",
        )

        # Name and subtext
        selected_item = items[selected_index]
        name_y = cy + BIG_SELECTED[1] * s / 2 + 64 * s
        self._big.create_text(
            w / 2,
            name_y,
            text=selected_item["name"],
            fill=TEXT,
            font=_pixel_font((UI_FONT, -int(56 * s), "bold"), display=True),
            anchor="n",
        )
        sub_y = name_y + 74 * s
        self._big.create_text(
            w / 2,
            sub_y,
            text=selected_item["sub"],
            fill=TEXT_MUTED,
            font=_pixel_font((UI_FONT, -int(28 * s)), display=True),
            anchor="n",
        )

        # Hint chips
        chips = []
        if selected_item["kind"] == "game":
            running_id = self._library_running[0] if self._library_running else None
            action = "Stop" if running_id == selected_item["id"] else "Play"
            chips.append(("A", action))
        else:
            chips.append(("A", "Install"))
        if selected_item["kind"] == "game":
            chips.append(("X", "Game page"))
        chips.append(("B", "Leave big screen"))

        chip_widths = []
        for glyph, label in chips:
            label_font = _pixel_font((UI_FONT, -int(22 * s)), display=True)
            label_width = tkinter.font.Font(font=label_font).measure(label)
            width = 8 * s + 30 * s + 10 * s + label_width + 18 * s
            chip_widths.append(width)

        total_width = sum(chip_widths) + 16 * s * (len(chips) - 1)
        start_x = w / 2 - total_width / 2
        y_center = h - 48 * s
        offset = 0
        for (glyph, label), width in zip(chips, chip_widths):
            x_start = start_x + offset
            # Chip: a block with notched pixel corners, like the frame around the picked cover
            pill_top = y_center - 22 * s
            pill_bottom = y_center + 22 * s
            n = int(4 * s) or 1
            self._big.create_rectangle(x_start, pill_top + n, x_start + width, pill_bottom - n,
                                       fill=SURFACE_2, outline="", tags="chip")
            self._big.create_rectangle(x_start + n, pill_top, x_start + width - n, pill_bottom,
                                       fill=SURFACE_2, outline="", tags="chip")
            # Circle
            circle_left = x_start + 8 * s
            circle_right = circle_left + 30 * s
            circle_center_x = circle_left + 15 * s
            circle_center_y = y_center
            circle_color = ACCENT if glyph == "A" else TEXT_FAINT
            self._big.create_oval(
                circle_left,
                circle_center_y - 15 * s,
                circle_right,
                circle_center_y + 15 * s,
                fill=circle_color,
                outline="",
                tags="chip",
            )
            # Glyph text
            self._big.create_text(
                circle_center_x,
                circle_center_y,
                text=glyph,
                fill=BLACK,
                font=_pixel_font((UI_FONT, -int(18 * s), "bold"), display=True),
                tags="chip",
            )
            # Label text
            label_x = circle_right + 10 * s
            self._big.create_text(
                label_x,
                y_center,
                text=label,
                fill=TEXT_MUTED,
                font=_pixel_font((UI_FONT, -int(22 * s)), display=True),
                anchor="w",
                tags="chip",
            )
            offset += width + 16 * s
        if getattr(self, "_big_falling", None):
            self._big_draw_falling()  # everything was just redrawn

    def _big_drop_out(self, x_px, y_px, r_px, vy_px, cell):
        """Append a falling drop and draw."""
        drop = {"x": x_px, "y": y_px, "r": r_px, "vy": vy_px, "cell": cell}
        self._big_falling.append(drop)
        if len(self._big_falling) > 12:
            self._big_falling.pop(0)
        self._big_draw_falling()
        return drop  # the slime bar keeps drawing the drop's top half from this until it is out

    def _big_step_falling(self):
        """Update positions of falling drops."""
        existed = bool(self._big_falling)
        for d in self._big_falling:
            d["vy"] = min(d["vy"] + 0.6 * ANIM_DT * d["cell"], 16 * d["cell"])
            d["y"] += d["vy"] * ANIM_DT
        self._big_falling = [d for d in self._big_falling
                             if d["y"] - 6 * d["r"] <= self._big.winfo_height()]
        if existed:
            self._big_draw_falling()

    def _big_draw_falling(self):
        """Render all falling drops on the big canvas."""
        try:
            from PIL import ImageFilter
            from .backdrops import teardrop  # needs Pillow, which Goop can run without
            if self._big is None:
                return
            self._big.delete("falldrop")
            cache = getattr(self, "_big_drop_images", {})
            for d in self._big_falling:
                stretch = round(min(1.8, 1 + d["vy"] / d["cell"] * 0.08), 1)
                rc = d["r"] / d["cell"]
                w = int(rc * 2) + 3
                h = int(rc * (4 + 2 * stretch)) + 3
                key = (round(rc, 1), stretch, d["cell"])
                if key not in cache:
                    # Shaded like the bar's goo (flat fill, dark outline) so it looks like the same slime.
                    cel = GooCel(ACCENT, BLACK)
                    soft, draw = cel.canvas((w, h))
                    teardrop(draw, w / 2, h - 1.5 - rc, rc, stretch, cel.SS)
                    img = cel.shade(soft, Image.new("RGB", (w, h), BLACK)).convert("RGBA")
                    m = soft.filter(ImageFilter.GaussianBlur(cel.SS * 1.1)).resize((w, h), Image.BOX)
                    img.putalpha(m.point(GooCel.THRESH).filter(ImageFilter.MaxFilter(3)))
                    img = img.resize((w * d["cell"], h * d["cell"]), Image.NEAREST)
                    buf = io.BytesIO()
                    img.save(buf, format="PNG")
                    data = base64.b64encode(buf.getvalue()).decode()
                    photo = tkinter.PhotoImage(data=data)
                    cache[key] = photo
                else:
                    photo = cache[key]
                setattr(self, "_big_drop_images", cache)
                x = d["x"] - w / 2 * d["cell"]
                y = d["y"] + d["r"] - (h - 1.5) * d["cell"]
                self._big.create_image(x, y, image=photo, anchor="nw", tags="falldrop")
            self._big.tag_lower("falldrop")
        except Exception:
            _note_error()

    def _big_pixel_frame(self, x0, y0, x1, y1, color, px, tag):
        """Draw a pixel-art styled frame around a rectangle."""
        # Top
        self._big.create_rectangle(
            x0 + px,
            y0,
            x1 - px,
            y0 + px,
            fill=color,
            outline="",
            tags=tag,
        )
        # Bottom
        self._big.create_rectangle(
            x0 + px,
            y1 - px,
            x1 - px,
            y1,
            fill=color,
            outline="",
            tags=tag,
        )
        # Left
        self._big.create_rectangle(
            x0,
            y0 + px,
            x0 + px,
            y1 - px,
            fill=color,
            outline="",
            tags=tag,
        )
        # Right
        self._big.create_rectangle(
            x1 - px,
            y0 + px,
            x1,
            y1 - px,
            fill=color,
            outline="",
            tags=tag,
        )
        # Notched corners: one pixel step in from each corner, like the Library cards
        for cx, cy in ((x0 + px, y0 + px), (x1 - 2 * px, y0 + px), (x0 + px, y1 - 2 * px), (x1 - 2 * px, y1 - 2 * px)):
            self._big.create_rectangle(cx, cy, cx + px, cy + px, fill=color, outline="", tags=tag)

    def _big_start_extras(self):
        try:
            # The logo tinted to the theme's color, like the top bar's.
            logo = next((p for p in _themed_logo_files() if p.endswith("goop_logo_80.png")),
                        os.path.join(APP_ROOT, 'assets', 'goop_logo_80.png'))
            self._big_logo = tkinter.PhotoImage(file=logo)
        except Exception:
            self._big_logo = None
            _note_error()
        s = self._big_scale()
        self._big_ceiling = SlimeCeiling(self._big, BLACK)
        self._big_ceiling.place(x=0, y=0, relwidth=1)
        self._big_falling = []  # drops that left the slime bar and fall behind the covers
        self._big_ceiling.on_drop_out = self._big_drop_out
        self._big_pal = GooPal(self._big, BLACK, can_explode=False)
        self._big_pal.place(
            relx=0, rely=1,
            x=int(120 * s), y=-int(24 * s),
            anchor='sw'
        )
        self._big_says = SpeechBubble(
            self._big,
            _pixel_font((UI_FONT, 14), display=True),
            bg=BLACK,
            fill=SURFACE_2,
            border=ACCENT,
            fg=TEXT,
            width_px=int(240 * s)
        )
        self._big_says.on_show = lambda: (
            self._big_says.place(in_=self._big_pal, relx=0.5, y=10, anchor='s'),
            tkinter.Misc.tkraise(self._big_says)
        )
        self._big_says.on_hide = self._big_says.place_forget
        self._big_goo_frames = None
        self._big_goo_step = 0
        self._big_goo_key = None
        self._big_goo_photo = None
        self._big_goo_job = 0
        self._big_pal.cheer()
        self._big_says.configure(text=self._big_hello_line())
        self._big_says.hide_after(7000)
        self._big_tick_after = self.after(50, self._big_tick)

    def _big_tick(self):
        self._big_tick_after = None
        if not self._big_alive() or getattr(self, 'closing', False):
            return
        if getattr(self, '_window_active', True):
            try:
                self._big_step_falling()  # first, so the bar draws its half of a leaving drop at the same spot
                self._big_ceiling.step()
                self._big_ceiling.render()
                self._big_pal.mood = "happy" if self._library_running else "idle"  # hops while you play
                self._big_pal.step(ANIM_DT)
                self._big_pal.render()
                if self._big_goo_frames and self._big_goo_step < len(self._big_goo_frames) - 1:
                    self._big_goo_step += 1
                    self._big_goo_photo = self._big_goo_frames[self._big_goo_step]
                    self._big.itemconfigure('goo_sel', image=self._big_goo_photo)
            except Exception:
                _note_error()
        self._big_tick_after = self.after(50, self._big_tick)

    def _big_goo_start(self):
        self._big_goo_frames = None
        self._big_goo_photo = None
        self._big_goo_step = 0
        self._big_goo_key = None
        self._big_goo_job += 1  # a cover still being gooed for the old pick is dropped
        job = self._big_goo_job
        if not getattr(self, '_big_items', []):
            return
        item = self._big_items[self._big_index]
        data = self._big_photos_data.get(item['cover'])
        if not data:
            return
        key = (item['cover'], self._big_index)

        def worker():
            try:
                img = Image.open(io.BytesIO(base64.b64decode(data))).convert('RGB')
                # Library covers are 164 px wide: scale the drips up to this big cover, same small pixels.
                frames = cover_goo_frames(img, ACCENT, seed=random.getrandbits(32), scale=max(1.0, img.width / 164))
                frames_b64 = []
                for f in frames:
                    buf = io.BytesIO()
                    f.save(buf, format='PNG')
                    frames_b64.append(base64.b64encode(buf.getvalue()).decode())
                def apply():
                    if not self._big_alive() or job != self._big_goo_job:
                        return
                    self._big_goo_frames = [tkinter.PhotoImage(data=fb) for fb in frames_b64]
                    self._big_goo_key = key
                    self._big_goo_step = 0
                    self._big_goo_photo = self._big_goo_frames[0]
                    self._big_draw()
                self._ui_call(apply)
            except Exception:
                _note_error()

        threading.Thread(target=worker, daemon=True).start()

    def _big_stop_extras(self):
        if getattr(self, '_big_tick_after', None):
            try:
                self.after_cancel(self._big_tick_after)
            except Exception:
                _note_error()
            self._big_tick_after = None
        for widget in (self._big_ceiling, self._big_pal, self._big_says):
            try:
                if widget:
                    widget.destroy()
            except Exception:
                _note_error()
        self._big_ceiling = None
        self._big_pal = None
        self._big_says = None
        self._big_goo_frames = None
        self._big_goo_photo = None
        self._big_goo_key = None
        self._big_goo_step = 0
        self._big_goo_job = 0

    def _big_move(self, step):
        items = self._big_items
        if not items:
            return
        new_index = max(0, min(self._big_index + step, len(items) - 1))
        if new_index == self._big_index:
            return
        self._big_index = new_index
        self._big_goo_job += 1
        self._big_goo_frames = self._big_goo_photo = self._big_goo_key = None
        if self._big_anim is None:
            self._big_animate()

    def _big_animate(self):
        target = self._big_index
        diff = target - self._big_offset
        self._big_offset += diff * 0.28
        if abs(diff) < 0.01:
            self._big_offset = target
            self._big_anim = None
            self._big_draw()
            self._big_goo_start()  # settled on a game: goo drips down its cover, like hovering it in the Library
            return
        self._big_draw()
        self._big_anim = self.after(16, self._big_animate)

    def _big_activate(self):
        if not self._big_items:
            return
        item = self._big_items[self._big_index]
        if item["kind"] == "game":
            self.play_library_game(item["id"])
        else:
            self._store_install(item["game"])
        self.after(300, self._big_refresh)

    def _big_refresh(self):
        if not self._big_alive():
            return
        selected_id = self._big_items[self._big_index]["id"] if self._big_items else None
        self._big_items = self.big_screen_items()
        new_index = next(
            (i for i, it in enumerate(self._big_items) if it["id"] == selected_id),
            0,
        )
        self._big_index = new_index
        self._big_offset = float(new_index)
        self._big_draw()
        self._big_load_covers()

    def _big_details(self):
        if not self._big_items:
            return
        item = self._big_items[self._big_index]
        if item["kind"] == "game":
            gid = item["id"]
            self.close_big_screen()
            self.show_game_detail(gid)

    def _big_load_covers(self):
        s = self._big_scale()
        items = self._big_items
        jobs = [
            (i, item["cover"], item["grey"])
            for i, item in enumerate(items)
            if item["cover"] and (item["cover"], False) not in self._big_photos
        ]

        def worker():
            results = []
            for _i, path, grey in jobs:
                for selected in (False, True):
                    size = BIG_SELECTED if selected else BIG_COVER
                    w = int(size[0] * s)
                    h = int(size[1] * s)
                    try:
                        data = self._library_cover_png(path, w, h)
                        if data and grey:
                            data = self._grey_cover(data)
                        if data and not selected:
                            data = self._big_dim(data)  # side covers sit back a little; the picked one glows
                        results.append((path, selected, data))
                    except Exception:
                        _note_error()
            self._ui_call(lambda: apply(results))

        def apply(results):
            if not self._big_alive() or self._big_items is not items:
                return
            for path, sel, data in results:
                if data and sel:
                    self._big_photos_data[path] = data
                if data:
                    self._big_photos[(path, sel)] = tkinter.PhotoImage(data=data)
            self._big_draw()
            if self._big_anim is None and self._big_goo_frames is None:
                self._big_goo_start()

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _big_dim(data):
        try:
            img = Image.open(io.BytesIO(base64.b64decode(data))).convert("RGB")
            img = Image.blend(img, Image.new("RGB", img.size, BLACK), 0.35)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            return base64.b64encode(buf.getvalue())
        except Exception:
            _note_error()
            return data

    @staticmethod
    def _big_greeting_text():
        hour = datetime.now().hour
        if 5 <= hour < 12:
            return "Good morning"
        if 12 <= hour < 18:
            return "Good afternoon"
        if hour >= 18:
            return "Good evening"
        return "Up late, huh?"

    def _big_hello_line(self):
        if self._library_running:
            return "Ooh, still playing? I'll keep the couch warm."
        hour = datetime.now().hour
        if hour < 5:
            return "Late night couch session? I'm in."
        if hour >= 18:
            return "Cozy evening! What are we playing?"
        return "Couch time! Pick a game."

    def _big_clock(self):
        if not self._big_alive() or self.closing:
            return
        self._big.itemconfigure("clock", text=time.strftime("%H:%M"))
        self._big.itemconfigure("greet", text=self._big_greeting_text())
        self.after(20000, self._big_clock)

    def _big_click(self, event):
        current = self._big.find_withtag("current")
        if not current:
            return
        tags = self._big.gettags(current[0])
        cover_tag = next((t for t in tags if t.startswith("cover")), None)
        if cover_tag:
            idx = int(cover_tag[5:])
            if idx == self._big_index:
                self._big_activate()
            else:
                self._big_move(idx - self._big_index)

    def _big_wheel(self, event):
        if event.delta > 0:
            self._big_move(-1)
        else:
            self._big_move(1)

    def big_screen_button(self, code):
        if not self._big_alive():
            return False
        if code == self.PAD_A:
            self._big_activate()
        elif code == self.PAD_B or code == self.PAD_START:
            self.close_big_screen()
        elif code == self.PAD_X:
            self._big_details()
        return True

    def big_screen_axis(self, code, direction):
        if not self._big_alive():
            return False
        if code in (0x00, 0x10) and direction:
            self._big_move(direction)
        return True
