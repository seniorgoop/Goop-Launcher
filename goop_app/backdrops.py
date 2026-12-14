"""Falling slime drops that run down the window behind the cards (Tk has no see-through
layers, so each drop is a few small canvases cropped to the open page background)."""
import math
import tkinter
from PIL import Image

def teardrop(draw, X, Y, r, stretch, S):
    """A falling drop: a round bottom that tapers up to a point (longer the faster it falls).
    Its bottom is at Y + r, like the old round drop."""
    rb = r / stretch ** 0.5
    c = Y + r - rb                      # center of the round part
    dist = rb * (1.7 + stretch)         # center to tip
    cos = rb / dist
    sin = (1 - cos * cos) ** 0.5
    draw.ellipse(((X - rb) * S, (c - rb) * S, (X + rb) * S, (c + rb) * S), fill=255)
    draw.polygon([(X * S, (c - dist) * S), ((X + rb * sin) * S, (c - rb * cos) * S), (X * S, c * S),
                  ((X - rb * sin) * S, (c - rb * cos) * S)], fill=255)



class BackDrops:
    def __init__(self, root, cel, bg, res, p, blit, oy, blur=0.9, open_widgets=(), floor=None):
        self.root = root
        self.floor = floor or root.winfo_height  # drops fall behind whatever is below this y (the status bar)
        self.blur = blur
        self.open_widgets = open_widgets
        self.cel = cel
        self.bg = bg
        self.res = res
        self.p = p
        self.blit = blit
        self.oy = oy
        self.drops = []
        self._cache = {}
        self.frame = 0
        self._mine = set()          # all strip canvases
        self._cols = {}             # cached column scans
        self._refreshed = -1        # the tick that last rescanned a stale column

    def _render(self, r, stretch):
        key = (round(r, 2), round(stretch, 1))
        if key in self._cache:
            return self._cache[key]
        w = math.ceil(2 * r * self.res) + 6
        h = math.ceil((r + r * (2.7 + stretch)) * self.res) + 6
        cx = w / 2
        cy = h - 3 - r * self.res
        soft, draw = self.cel.canvas((w, h))
        S = self.cel.SS * self.res
        X = cx / self.res
        Y = cy / self.res
        teardrop(draw, X, Y, r, stretch, S)
        img = self.cel.shade(soft, Image.new("RGB", (w, h), self.bg), blur=self.blur)
        self._cache[key] = (img, cx, cy)
        return img, cx, cy

    def add(self, x, y, r, vy):
        drop = {"x": x, "y": y, "r": r, "vy": vy, "r0": r,
                "strips": [], "key": None}
        self.drops.append(drop)

    def _is_backdrop(self, w, rx, ry):
        """Is the screen point (rx, ry) bare page background? CustomTkinter paints cards and
        labels on canvases whose bg is the page color, so look for anything drawn there."""
        if w == self.root or w in self.open_widgets or w in self._mine:
            return True  # other drops falling in the same column are not walls
        try:
            if str(w.tk.call(w._w, "cget", "-bg")).lower() != self.bg.lower():
                return False
            cls = w.winfo_class()
            if cls == "Frame":
                return True
            if cls != "Canvas":
                return False
            lx, ly = w.canvasx(rx - w.winfo_rootx()), w.canvasy(ry - w.winfo_rooty())
            for i in w.find_overlapping(lx - 1, ly - 1, lx + 1, ly + 1):
                kind = w.type(i)
                if kind == "window":
                    continue
                if kind in ("polygon", "rectangle", "oval"):  # see-through frames paint shapes in the page color
                    fill = str(w.itemcget(i, "fill")).lower()
                    if fill in ("", self.bg.lower()) and w.itemcget(i, "state") != "hidden":
                        continue
                    if w.itemcget(i, "state") == "hidden":
                        continue
                return False
            return True
        except (tkinter.TclError, ValueError):
            return False

    def _column(self, sx):
        """Return intervals for screen x sx (int relative to root)."""
        floor = self.floor()
        if sx in self._cols:  # stale columns are refreshed one per tick (a full scan costs ~6 ms)
            frame, intervals = self._cols[sx]
            if frame >= self.frame - 30 or self._refreshed == self.frame:
                return intervals
            self._refreshed = self.frame
        intervals = []
        open_start = None
        for sy in range(0, floor, 3):
            rx = self.root.winfo_rootx() + sx
            ry = self.root.winfo_rooty() + sy
            w = self.root.winfo_containing(rx, ry)
            open3 = w is not None and self._is_backdrop(w, rx, ry)
            if open3 and open_start is None:
                open_start = sy
            elif not open3 and open_start is not None:
                intervals.append((open_start, sy))
                open_start = None
        if open_start is not None:
            intervals.append((open_start, floor))
        self._cols[sx] = (self.frame, intervals)
        return intervals

    def tick(self, dt):
        self.frame += 1
        drops_to_remove = []
        for drop in list(self.drops):
            vy = min(4.0, drop["vy"] + 0.14 * dt)
            y = drop["y"] + vy * dt
            drop["vy"] = vy
            drop["y"] = y
            # thin after letting go
            drop["r"] += (max(1.7, drop["r0"] * 0.85) - drop["r"]) * 0.12  # big enough to show its teardrop point
            stretch = 1 + min(vy, 2.6) * 0.12  # stays round, about the size of the bulb it came from
            drop["stretch"] = stretch  # the bar draws the top part with the same shape
            img, cx, cy = self._render(drop["r"], stretch)
            left = round(drop["x"] * self.res - cx) * self.p
            top = round(self.oy + (y * self.res - cy) * self.p)
            H = img.height * self.p
            key = (round(drop["r"], 2), round(stretch, 1))
            if drop["key"] != key:
                # create strips if needed
                n_strips = math.ceil(img.width / 2)
                while len(drop["strips"]) < n_strips:
                    c = tkinter.Canvas(self.root, width=1, height=1, bg=self.bg,
                                       highlightthickness=0, borderwidth=0)
                    item = c.create_image(0, 0, anchor="nw")
                    c.place(x=-50, y=-50, width=1, height=1)
                    drop["strips"].append((c, item))
                    self._mine.add(c)
                # blit image into each strip
                for k, (c, item) in enumerate(drop["strips"]):
                    self.blit(c, item, img, self.p)
                    c.coords(item, -k * 2 * self.p, 0)
                drop["key"] = key
            # update each strip
            for k, (c, item) in enumerate(drop["strips"]):
                sx = (left + k * 2 * self.p) // (2 * self.p) * 2 * self.p + self.p  # on a fixed grid, so scans are shared
                intervals = self._column(sx)
                best_overlap = 0
                best_interval = None
                for a, b in intervals:
                    overlap = min(b, top + H) - max(a, top)
                    if overlap > best_overlap:
                        best_overlap = overlap
                        best_interval = (a, b)
                if best_interval is None:
                    c.place(x=-50, y=-50, width=1, height=1)
                    continue
                a, b = best_interval
                v0 = max(top, a)
                v1 = min(top + H, b)
                if v1 - v0 < 3 * self.p:
                    c.place(x=-50, y=-50, width=1, height=1)
                else:
                    c.place(x=left + k * 2 * self.p, y=v0,
                            width=2 * self.p, height=v1 - v0)
                    c.coords(item, -k * 2 * self.p, top - v0)
                    tkinter.Misc.lift(c)
            if top > self.floor():
                for c, _ in drop["strips"]:
                    c.destroy()
                    self._mine.discard(c)
                drops_to_remove.append(drop)
        for drop in drops_to_remove:
            self.drops.remove(drop)

    def clear(self):
        for drop in self.drops:
            for c, _ in drop["strips"]:
                c.destroy()
                self._mine.discard(c)
        self.drops.clear()
