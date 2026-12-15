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
    def __init__(self, root, cel, bg, res, p, blit, oy, blur=0.9, open_widgets=(), floor=None, ceiling=None):
        self.root = root
        # Drops are drawn only below this y (the slime bar's bottom edge): the bar draws the part inside it.
        # Without it, a drop's own strips over the bar made the bar look open, and some columns drew there.
        self.ceiling = ceiling or (lambda: 0)
        self._ceiling = 0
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
        self._pts = {}              # cached point scans
        self._bgrgb = tuple(v >> 8 for v in root.winfo_rgb(bg))
        self._ext = {}              # painted rows per column of each rendered drop

    def _render(self, r, stretch):
        key = (round(r, 2), round(stretch, 1))
        if key in self._cache:
            return self._cache[key]
        r, stretch = key  # drawn at the rounded size, so the slime bar can draw the very same shape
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
        bgpx, px, ext = img.getpixel((0, 0)), img.load(), []
        for x in range(w):  # the rows each column really paints; the rest must not cover other drops
            ys = [y for y in range(h) if px[x, y] != bgpx]
            ext.append((ys[0], ys[-1] + 1) if ys else None)
        self._ext[key] = ext
        self._cache[key] = (img, cx, cy)
        return img, cx, cy

    def add(self, x, y, r, vy):
        drop = {"x": x, "y": y, "r": r, "vy": vy, "r0": r,
                "strips": []}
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
            items = w.find_overlapping(lx - 1, ly - 1, lx + 1, ly + 1)
            skins = [k for k, i in enumerate(items) if "goo_skin" in w.gettags(items[k])]
            if skins:  # a goo card's skin hides what's under it: its own pixel says (corner notches are page color)
                k = skins[-1]
                x0, y0 = w.coords(items[k])
                photo = w.itemcget(items[k], "image")
                px, py = int(lx - x0), int(ly - y0)
                if not (0 <= px < int(w.tk.call("image", "width", photo)) and 0 <= py < int(w.tk.call("image", "height", photo))):
                    return False
                got = w.tk.call(photo, "get", px, py)
                rgb = tuple(int(v) for v in (got.split() if isinstance(got, str) else got))[:3]
                if rgb != self._bgrgb:
                    return False
                items = items[k + 1:]
            for i in items:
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

    def _own_widget_at(self, w, rx, ry):
        """Goop's own widget at the screen point, ignoring other apps' windows. winfo_containing asks
        the X server, which answers "not Goop" when any other window (an overlay, a popup, even an
        invisible one) is over the point, and the drop then vanished in plain sight."""
        try:
            kids = w.tk.splitlist(w.tk.call("winfo", "children", w._w))  # lowest first
            for name in reversed(kids):
                k = w.nametowidget(name)
                if k.winfo_class() == "Toplevel" or not k.winfo_ismapped():
                    continue
                x, y = k.winfo_rootx(), k.winfo_rooty()
                if x <= rx < x + k.winfo_width() and y <= ry < y + k.winfo_height():
                    return self._own_widget_at(k, rx, ry)
        except (tkinter.TclError, KeyError):
            return None
        return w

    def _open(self, sx, sy):
        """Is the point (sx, sy) bare page background? Cached for 20 frames."""
        key = (sx, sy)
        if key in self._pts:
            frame, is_open = self._pts[key]
            if frame >= self.frame - 20:
                return is_open
        if sy >= self._floor or sy < self._ceiling:
            is_open = False
        else:
            rx = self.root.winfo_rootx() + sx
            ry = self.root.winfo_rooty() + sy
            w = self.root.winfo_containing(rx, ry) or self._own_widget_at(self.root, rx, ry)
            is_open = w is not None and self._is_backdrop(w, rx, ry)
        self._pts[key] = (self.frame, is_open)
        return is_open

    def _run(self, sx, y0, y1):
        """The longest open stretch of screen column sx between y0 and y1, exact to the pixel."""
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
            for sy in range(max(start, sy + 1), y1):  # the last rows fall between samples: check each
                if not self._open(sx, sy):
                    end = sy
                    break
            if best_start is None or end - start > best_end - best_start:
                best_start, best_end = start, end
        if best_start is None:
            return None
        a = max(best_start, y0)
        b = min(best_end, y1)
        for _ in range(2):  # refine both ends to the pixel
            if a - 1 >= y0 and self._open(sx, a - 1):
                a -= 1
        for _ in range(2):
            if b - 1 > a and b < y1 and not self._open(sx, b - 1):
                b -= 1
        return (a, b)

    def invalidate(self, _event=None):
        self._pts.clear()

    def tick(self, dt):
        self.frame += 1
        self._floor = self.floor()  # measured once a frame, not once per probed point
        self._ceiling = self.ceiling()
        drops_to_remove = []
        for d in list(self.drops):  # drops that catch up with each other merge (two layered drops look cut)
            for e in self.drops:
                if e is not d and abs(e["x"] - d["x"]) < (d["r"] + e["r"]) * 1.15 and 0 <= e["y"] - d["y"] < (d["r"] + e["r"]) * 2.6:
                    wd, we = d["r0"] ** 2, e["r0"] ** 2  # side by side too: their shapes touch
                    e["x"] = (e["x"] * we + d["x"] * wd) / (we + wd)
                    e["r0"] = min(3.2, (we + wd) ** 0.5)
                    e["vy"] = max(e["vy"], d["vy"])
                    for c, _, _ in d["strips"]:
                        c.destroy()
                        self._mine.discard(c)
                    self.drops.remove(d)
                    break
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
            ax, ay = round(drop["x"] * self.res - cx), round(y * self.res - cy)  # snapped to whole art pixels
            left, top = ax * self.p, self.oy + ay * self.p
            key = (round(drop["r"], 2), round(stretch, 1))
            # Where and how big the drop is, in art pixels: the slime bar draws the part inside it from this
            drop["art"] = (ax + cx, ay + cy, key[0] * self.res, key[1])
            # compute segments
            W = img.width * self.p
            segments = []
            i0 = None
            prev_run = None
            ext = self._ext[key]

            def col(i):
                e = ext[min(i // self.p, len(ext) - 1)]
                if e is None:
                    return None
                r = self._run(left + i, top + e[0] * self.p, top + e[1] * self.p)
                return None if r is None or r[1] - r[0] < 3 else r
            runs = {}
            for i in range(0, W, self.p):  # each art pixel's first and last screen column; the
                j = min(W, i + self.p) - 1  # ones between only where a card edge cuts through it
                runs[i], runs[j] = col(i), col(j)
                if runs[i] != runs[j]:
                    for m in range(i + 1, j):
                        runs[m] = col(m)
            run = None
            for i in range(W):
                run = runs.get(i, run)  # columns between two equal samples share their cut
                if run is None or run[1] - run[0] < 3:
                    run = None
                if run is None:
                    if prev_run is not None:
                        segments.append((i0, i, prev_run[0], prev_run[1]))
                        prev_run = None
                        i0 = None
                    continue
                if prev_run is None:
                    prev_run = run
                    i0 = i
                elif run == prev_run:
                    # continue
                    pass
                else:
                    segments.append((i0, i, prev_run[0], prev_run[1]))
                    prev_run = run
                    i0 = i
            if prev_run is not None:
                segments.append((i0, W, prev_run[0], prev_run[1]))
            spans, kept = [], []  # hide bits narrower than two art pixels (a 1 px sliver by a card's corner)
            for seg in segments:
                if spans and spans[-1][-1][1] == seg[0]:
                    spans[-1].append(seg)
                else:
                    spans.append([seg])
            for span in spans:
                if span[-1][1] - span[0][0] >= 2 * self.p:
                    kept += span
            segments = kept

            # ensure pool size
            while len(drop["strips"]) < len(segments):
                c = tkinter.Canvas(self.root, width=1, height=1, bg=self.bg,
                                   highlightthickness=0, borderwidth=0)
                item = c.create_image(0, 0, anchor="nw")
                c.place(x=-50, y=-50, width=1, height=1)
                drop["strips"].append([c, item, None])
                self._mine.add(c)

            for strip in drop["strips"]:  # new canvases and a new drop size need the picture
                if strip[2] != key:
                    self.blit(strip[0], strip[1], img, self.p)
                    strip[2] = key

            # place segments
            for j, (i0, i1, a, b) in enumerate(segments):
                c, item, _ = drop["strips"][j]
                c.place(x=left + i0, y=a, width=i1 - i0, height=b - a)
                c.coords(item, -i0, top - a)
                tkinter.Misc.lift(c)

            # hide unused canvases
            for j in range(len(segments), len(drop["strips"])):
                c, _, _ = drop["strips"][j]
                c.place(x=-50, y=-50, width=1, height=1)

            if top > self._floor:
                for c, _, _ in drop["strips"]:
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
            for c, _, _ in drop["strips"]:
                c.destroy()
                self._mine.discard(c)
        self.drops.clear()
