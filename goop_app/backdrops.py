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
        self._pts = {}
        self.ceiling = 0            # bottom of the bar the drops fall out of              # cached point scans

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

    def _open(self, sx, sy):
        """Is the point (sx, sy) bare page background? Cached for 20 frames."""
        key = (sx, sy)
        if key in self._pts:
            frame, is_open = self._pts[key]
            if frame >= self.frame - 20:
                return is_open
        if sy >= self.floor():
            is_open = False
        else:
            rx = self.root.winfo_rootx() + sx
            ry = self.root.winfo_rooty() + sy
            w = self.root.winfo_containing(rx, ry)
            is_open = w is not None and self._is_backdrop(w, rx, ry)
        self._pts[key] = (self.frame, is_open)
        return is_open

    def _run(self, sx, y0, y1):
        """Return the longest contiguous run of open points from y0 to y1."""
        start = None
        best_start = None
        best_end = None
        for sy in range(y0 // 3 * 3, y1, 3):
            if self._open(sx, sy):
                if start is None:
                    start = sy
            else:
                if start is not None:
                    end = sy
                    if best_start is None or end - start > best_end - best_start:
                        best_start, best_end = start, end
                    start = None
        if start is not None:
            end = y1
            if best_start is None or end - start > best_end - best_start:
                best_start, best_end = start, end
        if best_start is None:
            return None
        a = max(best_start, y0)
        b = min(best_end, y1)
        return (a, b)

    def invalidate(self, _event=None):
        self._pts.clear()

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
                n_strips = img.width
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
                    c.coords(item, -k * self.p, 0)
                drop["key"] = key
            # The drop shows only where every strip is open, so cards cut it flat at their top
            # or bottom and never slice it lengthwise; one too wide for a gap hides behind the cards.
            a, b = top, top + H
            for k in range(len(drop["strips"])):
                run = self._run(left + k * self.p + self.p // 2, a, b)
                if run is None:
                    a = b
                    break
                a, b = run
            # Never show a cut drop (a flat stump on a card looks broken): it hides whole behind a
            # card and comes back whole below it. Only the bar's edge may cut its top, since the bar
            # draws that part itself.
            pad = 3 * self.p
            whole = a <= max(top, self.ceiling) + pad and b >= top + H - pad
            for k, (c, item) in enumerate(drop["strips"]):
                if not whole or b - a < 3 * self.p:
                    c.place(x=-50, y=-50, width=1, height=1)
                    continue
                c.place(x=left + k * self.p, y=a, width=self.p, height=b - a)
                c.coords(item, -k * self.p, top - a)
                tkinter.Misc.lift(c)
            if top > self.floor():
                for c, _ in drop["strips"]:
                    c.destroy()
                    self._mine.discard(c)
                drops_to_remove.append(drop)
        for drop in drops_to_remove:
            self.drops.remove(drop)
        # drop old point cache entries
        if self.frame % 100 == 0:
            for key in list(self._pts.keys()):
                if self.frame - self._pts[key][0] > 40:
                    del self._pts[key]

    def clear(self):
        for drop in self.drops:
            for c, _ in drop["strips"]:
                c.destroy()
                self._mine.discard(c)
        self.drops.clear()
