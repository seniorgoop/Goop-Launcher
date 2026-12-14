import threading
import time
import tkinter

import customtkinter as ctk

from . import library
from .common import (
    ACCENT,
    BLACK,
    SURFACE_2,
    TEXT,
    TEXT_MUTED,
    TEXT_FAINT,
    UI_FONT,
    _note_error,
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
            elif g.get("play_seconds"):
                sub = f"Played {library.format_play_time(g['play_seconds'])}"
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
        self._big_anim = None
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
        if self._big:
            self._big.destroy()
            self._big = None
        self._big_photos = {}
        self.attributes("-fullscreen", self._big_was_full)
        self.focus_set()
        self._resume_animations()

    def _big_scale(self):
        try:
            return ctk.ScalingTracker.get_window_scaling(self)
        except Exception:
            _note_error()
            return 1.0

    def _big_draw(self, _event=None):
        if not self._big_alive():
            return
        self._big.delete("all")
        w = self._big.winfo_width()
        h = self._big.winfo_height()
        s = self._big_scale()
        self._big.create_text(
            48 * s,
            36 * s,
            text="Goop",
            fill=ACCENT,
            font=(UI_FONT, -int(44 * s), "bold"),
            anchor="nw",
        )
        self._big.create_text(
            w - 48 * s,
            36 * s,
            text=time.strftime("%H:%M"),
            fill=TEXT_MUTED,
            font=(UI_FONT, -int(34 * s)),
            anchor="ne",
            tags="clock",
        )
        items = self._big_items
        if not items:
            self._big.create_text(
                w / 2,
                h / 2,
                text="No games yet. Add some in the Library first.",
                fill=TEXT_MUTED,
                font=(UI_FONT, -int(32 * s)),
                anchor="center",
            )
            return
        cy = h * 0.42
        step = (BIG_COVER[0] + BIG_GAP) * s
        for i, item in enumerate(items):
            d = i - self._big_offset
            x = w / 2 + d * step + max(-1.0, min(1.0, d)) * (BIG_SELECTED[0] - BIG_COVER[0]) / 2 * s  # room for the big one
            if x < -step or x > w + step:
                continue
            selected = i == self._big_index
            size = BIG_SELECTED if selected else BIG_COVER
            width = int(size[0] * s)
            height = int(size[1] * s)
            tag = f"cover{i}"
            photo = self._big_photos.get((item["cover"], selected))
            if photo is not None:
                self._big.create_image(
                    x, cy, image=photo, tags=tag
                )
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
                    font=(UI_FONT, -int(60 * s)),
                    tags=tag,
                )
            if selected:
                self._big.create_rectangle(
                    x - width / 2 - 6 * s,
                    cy - height / 2 - 6 * s,
                    x + width / 2 + 6 * s,
                    cy + height / 2 + 6 * s,
                    outline=ACCENT,
                    width=int(5 * s),
                    fill="",
                    tags=tag,
                )
        selected_item = items[self._big_index]
        self._big.create_text(
            w / 2,
            cy + BIG_SELECTED[1] * s / 2 + 44 * s,
            text=selected_item["name"],
            fill=TEXT,
            font=(UI_FONT, -int(56 * s), "bold"),
            anchor="n",
        )
        self._big.create_text(
            w / 2,
            cy + BIG_SELECTED[1] * s / 2 + 44 * s + 72 * s,
            text=selected_item["sub"],
            fill=TEXT_MUTED,
            font=(UI_FONT, -int(28 * s)),
            anchor="n",
        )
        hint = ""
        if selected_item["kind"] == "game":
            running_id = self._library_running[0] if self._library_running else None
            action = "Stop" if running_id == selected_item["id"] else "Play"
            hint = f"A  {action}"
        else:
            hint = "A  Install"
        if selected_item["kind"] == "game":
            hint += "     X  Game page"
        hint += "     B  Leave big screen"
        self._big.create_text(
            w / 2,
            h - 36 * s,
            text=hint,
            fill=TEXT_FAINT,
            font=(UI_FONT, -int(24 * s)),
            anchor="s",
        )

    def _big_move(self, step):
        items = self._big_items
        if not items:
            return
        new_index = max(0, min(self._big_index + step, len(items) - 1))
        if new_index == self._big_index:
            return
        self._big_index = new_index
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
                        results.append((path, selected, data))
                    except Exception:
                        _note_error()
            self._ui_call(lambda: apply(results))

        def apply(results):
            if not self._big_alive() or self._big_items is not items:
                return
            for path, sel, data in results:
                if data:
                    self._big_photos[(path, sel)] = tkinter.PhotoImage(data=data)
            self._big_draw()

        threading.Thread(target=worker, daemon=True).start()

    def _big_clock(self):
        if not self._big_alive() or self.closing:
            return
        self._big.itemconfigure("clock", text=time.strftime("%H:%M"))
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
