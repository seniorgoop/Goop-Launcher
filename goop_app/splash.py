import math
import random
import tkinter

from goop_app.common import (
    ACCENT, ACCENT_HOVER, BLACK, CARD_BG, CARD_BORDER,
    TEXT, TEXT_MUTED, UI_FONT, _note_error,
)
from goop_app.system import monitor_at


class LoadingSplash:
    """Small borderless loading window shown while Goop builds its pages and finds games,
    so the main window never shows half-drawn. Flat pixel-art goo."""
    W, H = 420, 230
    CELL = 4
    FRAME_MS = 40

    def __init__(self, root, logo_path=None):
        self.win = tkinter.Toplevel(root)
        self.win.overrideredirect(True)
        try:
            self.win.attributes("-topmost", True)
        except tkinter.TclError:
            pass
        self.win.configure(bg=BLACK)
        try:  # the monitor the mouse is on (Goop's window opens there), not the middle of all monitors
            area = monitor_at(*self.win.winfo_pointerxy())
        except Exception:
            area = None
        left, top, w, h = area or (0, 0, self.win.winfo_screenwidth(), self.win.winfo_screenheight())
        self._place(left + w // 2, top + h // 2)

        self.canvas = tkinter.Canvas(
            self.win, width=self.W, height=self.H,
            bg=BLACK, highlightthickness=1, highlightbackground=CARD_BORDER
        )
        self.canvas.pack(fill="both", expand=True)

        self.canvas.create_rectangle(40, 150, 380, 170, fill=CARD_BG, outline=CARD_BORDER)
        if logo_path:
            try:
                self._logo = tkinter.PhotoImage(file=logo_path)
                self.canvas.create_image(self.W // 2, 70, image=self._logo)
            except (tkinter.TclError, OSError):
                self._logo = None
        else:
            self._logo = None

        self.canvas.create_text(
            self.W // 2, 128, text="Goop Launcher",
            fill=TEXT, font=(UI_FONT, 15, "bold")
        )
        self.status_id = self.canvas.create_text(
            self.W // 2, 196, text="Getting ready…",
            fill=TEXT_MUTED, font=(UI_FONT, 11)
        )

        self.fraction = 0.0
        self._shown = 0.0
        self._t = 0
        self._job = None
        self.closed = False
        self._drips = []
        rgb = [int(ACCENT[i:i + 2], 16) for i in (1, 3, 5)]
        self._light = "#" + "".join(f"{int(v + (255 - v) * 0.35):02x}" for v in rgb)

        self._tick()

    def step(self, text=None, fraction=None):
        """New status line and progress (0..1, never backward); repaints even while Goop is busy."""
        if self.closed:
            return
        if text is not None:
            self.canvas.itemconfig(self.status_id, text=text)
        if fraction is not None:
            fraction = max(0.0, min(1.0, fraction))
            if fraction > self.fraction:
                self.fraction = fraction
            if fraction >= 1.0:
                self._shown = 1.0  # "Ready!" shows a full bar right away, not one still easing in
        try:
            self._draw()
            self.win.update()
        except tkinter.TclError:
            pass

    def _tick(self):
        if self.closed:
            return
        self._t += 1
        self._shown += (self.fraction - self._shown) * 0.15
        self._draw()
        try:
            self._job = self.win.after(self.FRAME_MS, self._tick)
        except tkinter.TclError:
            return

    def _draw(self):
        """Slime fills the bar left to right; its front edge wobbles and drops fall from it."""
        try:
            self.canvas.delete("goo")
            c, top, bottom = self.CELL, 152, 168
            filled = int(self._shown * 340) // c * c  # snapped to whole pixels
            rows = (bottom - top) // c
            for row in range(rows):
                # The front edge bobs a pixel in and out, row by row, like liquid.
                edge = min(340, filled + c * round(math.sin(self._t * 0.18 + row * 0.9)))
                if edge <= 0:
                    continue
                y = top + row * c
                self.canvas.create_rectangle(42, y, 40 + edge, y + c, fill=ACCENT, outline="", tags="goo")
            if filled > c:
                # Light top row with a dark bottom row: flat 2D goo.
                self.canvas.create_rectangle(42, top, 40 + filled - c, top + c, fill=self._light, outline="", tags="goo")
                self.canvas.create_rectangle(42, bottom - c, 40 + filled, bottom, fill=ACCENT_HOVER, outline="", tags="goo")
                if random.randint(0, 7) == 0 and len(self._drips) < 6:
                    self._drips.append([40 + random.randrange(0, filled, c), bottom])
            for drip in self._drips:
                drip[1] += 2
                self.canvas.create_rectangle(drip[0], drip[1], drip[0] + c, drip[1] + c,
                                             fill=ACCENT, outline="", tags="goo")
            self._drips = [d for d in self._drips if d[1] < bottom + 24]
        except Exception:
            _note_error()

    def _place(self, cx, cy):
        self.win.geometry(f"{self.W}x{self.H}+{cx - self.W // 2}+{cy - self.H // 2}")

    def center_on(self, window):
        """Move to the middle of the window (once it shows, so the box sits on top of it)."""
        try:
            window.update_idletasks()
            if window.winfo_width() > 200:
                self._place(window.winfo_rootx() + window.winfo_width() // 2, window.winfo_rooty() + window.winfo_height() // 2)
        except tkinter.TclError:
            pass

    def close(self):
        self.closed = True
        if self._job:
            try:
                self.win.after_cancel(self._job)
            except Exception:
                pass
        try:
            self.win.destroy()
        except tkinter.TclError:
            pass
