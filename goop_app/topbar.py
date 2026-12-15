"""The top bar: a thin slime line along the window top with the tabs hanging from it as
even lobes of goo. The open tab has the darkest label and hangs lower than the others; hovering
a tab stretches it and grows drips. Drips between the tabs let go and fall down the whole
window, behind the cards (see backdrops.py)."""
import math
import tkinter
import tkinter.font

import customtkinter as ctk
from PIL import Image, ImageDraw

from goop_app import goo as G
from goop_app.common import ACCENT, BLACK, UI_FONT, _pixel_font
from goop_app.backdrops import BackDrops, teardrop


def _spring(state, key, target, k=0.25, damp=0.6):
    v = state.get(key + "_v", 0.0)
    v = (v + (target - state[key]) * k) * damp
    state[key] += v
    state[key + "_v"] = v


class _GrabCel:
    """Wraps a GooCel so we can take the slime bar's soft mask and add our own shapes to it."""
    def __init__(self, cel):
        self.cel, self.pal, self.soft = cel, cel.pal, None

    def canvas(self, size):
        return self.cel.canvas(size)

    def shade(self, soft, backdrop, **kw):
        self.soft = soft
        return backdrop.copy()


class SlimeTopBar(tkinter.Canvas):
    """tabs: [(view name, label)] on the left; right: (view name, label) at the right edge.
    on_click(view name) opens a tab; floor() is the y where falling drops go behind (the status bar)."""
    PAD = 6  # art pixels of goo picture drawn below the bar and cut off, so its bottom edge shades cleanly

    def __init__(self, app, tabs, right, logo, on_click, floor, on_tv=None):
        self.app, self.tabs, self.right = app, list(tabs), right
        self.all_tabs = self.tabs + [right]
        self.on_click, self.floor, self.on_tv = on_click, floor, on_tv
        self.s = ctk.ScalingTracker.get_widget_scaling(app)
        super().__init__(app, height=round(96 * self.s), bg=BLACK, highlightthickness=0, borderwidth=0)
        self.accent, self.black = ACCENT, BLACK
        fam, size, *_ = _pixel_font((UI_FONT, -round(14 * self.s), "bold"))  # the app's pixel font
        self.font = tkinter.font.Font(family=fam, size=size, weight="bold")
        self.text = dict(self.all_tabs)
        self.active = self.tabs[0][0]
        self.t = 0
        self.W = 0
        self.back = None
        self.hover = None
        self.st = {n: {"l": 0.0, "w": 1.0, "dr": 0.0, "a": 1.0 if n == self.active else 0.0} for n, _ in self.all_tabs}
        self.item = self.create_image(0, 0, anchor="nw")
        self.logo = logo
        self.logo_item = self.create_image(0, 0, image=logo) if logo is not None else None
        self.labels = {}
        for name, label in self.all_tabs:
            self.labels[name] = self.create_text(0, 0, text=label, font=self.font, fill=self.color(name))
        self.bind("<Motion>", self.on_motion)
        self.bind("<Leave>", lambda e: (self._tv_set_hover(False), self.set_hover(None)))
        self.bind("<Button-1>", self._on_press)
        self.bind("<Configure>", self._on_configure)
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>", "<ButtonRelease-1>", "<KeyRelease>"):  # the page may have moved
            app.bind_all(seq, lambda e: app.after(40, self._layout_changed), add="+")

    # ---------- layout ----------
    def _on_configure(self, event):
        if event.width > 1 and event.width != self.W:
            self._layout(event.width)

    def _layout(self, W):
        s = self.s
        self.W = W
        self.c = G._slime_bar_cell(W)
        self.res = G._slime_res(self.c)
        self.p = self.c // self.res  # screen px per image px
        self.cel = G.GooCel(self.accent, self.black)
        p = self.p
        self.H = round(96 * s) // p
        self.bg = Image.new("RGB", (W // p + 1, self.H), self.black)
        widths = {name: self.font.measure(label) for name, label in self.all_tabs}
        self.even = max(widths.values()) * 0.9
        step = self.even + round(24 * s) + round(56 * s)  # lobe + clear gap between lobes
        x = round(100 * s) + step / 2
        self.pos = {}
        for name, _ in self.tabs:
            self.pos[name] = (x, widths[name])
            x += step
        self.pos[self.right[0]] = (W - round(24 * s) - step / 2, widths[self.right[0]])
        cols = W // self.c + 1
        saved = G.SLIME_BAR_ROWS
        G.SLIME_BAR_ROWS = 3.2
        self.goo = G.SlimeBanner(cols, self.H // self.res, self.accent, self.black, self.black, seed=11, floor=False, res=self.res)
        self.goo.band = 2.6
        G.SLIME_BAR_ROWS = 2.6
        self.goo.rest = G._slime_bar_rest(cols, self.goo.rng, depth=1.4)  # shallow bellies so the tabs stand out
        G.SLIME_BAR_ROWS = saved
        self.goo.surface = list(self.goo.rest)
        self.grab = _GrabCel(self.goo.cel)
        self.goo.cel = self.grab
        hw = (self.even / 2 + 12 * s + 34 * s) / self.c  # keep drips well clear of the lobes
        for d in self.goo.drips:  # thin drips with small bulbs; no wide lumps
            d["w"] *= 0.68
        self.goo.drips = [d for d in self.goo.drips
                          if not d["lump"] and d["x"] > 90 * s / self.c and all(abs(d["x"] - x / self.c) > hw for x, _ in self.pos.values())
                          and abs(d["x"] - (self.pos[self.right[0]][0] - self.even / 2 - 46 * s) / self.c) > 30 * s / self.c]
        self.label_y = (2.6 * self.res + 36 * s / p / 2 + 1) * p
        for name, it in self.labels.items():
            self.coords(it, self.pos[name][0], self.label_y)
        if self.logo_item is not None:
            self.coords(self.logo_item, round(24 * s) + self.logo.width() // 2, round(52 * s))
        self._draw_tv()
        if self.back is not None:
            self.back.clear()
        self.back = None  # made again on the next frame, with the new pixel size
        self.tag_raise("all")
        self.tag_lower(self.item)
        self.frame()

    # ---------- tabs ----------
    def _draw_tv(self):
        """The big screen button: a pixel TV left of the Settings lobe."""
        self.delete("tv")
        if not self.W or not getattr(self, "on_tv", None):
            return
        TV = [
            "..#...#...",
            "...#.#....",
            "....#.....",
            "##########",
            "#........#",
            "#........#",
            "#........#",
            "#........#",
            "##########",
            ".#......#."
        ]
        px = max(2, round(3 * self.s))
        centre_x = self.pos[self.right[0]][0] - self.even / 2 - round(46 * self.s)
        centre_y = self.label_y
        x0 = centre_x - 5 * px
        y0 = centre_y - 5 * px
        colour = "#ffffff" if getattr(self, "tv_hover", False) else self.accent
        lit = {(i, j) for j, row in enumerate(TV) for i, ch in enumerate(row) if ch == "#"}
        # A dark outline one pixel round it and a dark screen, so it stands out on the goo too
        dark = {(i + a, j + b) for i, j in lit for a in (-1, 0, 1) for b in (-1, 0, 1)} - lit
        dark |= {(i, j) for i in range(1, 9) for j in range(4, 8)}
        for cells, fill in ((dark, self.black), (lit, colour)):
            for i, j in cells:
                self.create_rectangle(x0 + i * px, y0 + j * px, x0 + (i + 1) * px, y0 + (j + 1) * px,
                                      fill=fill, width=0, tags=("tv",))
        hit_x0 = x0 - 6 * self.s
        hit_y0 = y0 - 6 * self.s
        hit_x1 = x0 + 10 * px + 6 * self.s
        hit_y1 = y0 + 10 * px + 6 * self.s
        self.create_rectangle(
            hit_x0,
            hit_y0,
            hit_x1,
            hit_y1,
            fill="",
            outline="",
            tags=("tv", "tvhit")
        )
        self.tv_box = (hit_x0, hit_y0, hit_x1, hit_y1)

    def _tv_at(self, x, y):
        """Check if coordinates are inside TV hitbox."""
        return bool(getattr(self, "tv_box", None)) and \
               self.tv_box[0] <= x <= self.tv_box[2] and \
               self.tv_box[1] <= y <= self.tv_box[3]

    def _tv_set_hover(self, on):
        """Set hover state for TV icon."""
        if on != getattr(self, "tv_hover", False):
            self.tv_hover = on
            self._draw_tv()

    def color(self, name):
        return self.black if name == self.active else "#%02x%02x%02x" % tuple(G._mix_rgb(self.accent, self.black, 0.62))

    def set_label(self, name, text):
        self.text[name] = text
        self.itemconfigure(self.labels[name], text=text)

    def tab_center(self, name):
        """Where a tab's label sits, in canvas px (None before the first layout)."""
        if not self.W or name not in self.pos:
            return None
        return self.pos[name][0], self.label_y

    def tab_at(self, x):
        if not self.W:
            return None
        for name, (cx, _) in self.pos.items():
            if abs(x - cx) < self.even / 2 + 12 * self.s:
                return name
        return None

    def on_motion(self, e):
        self._tv_set_hover(self._tv_at(e.x, e.y))
        self.set_hover(self.tab_at(e.x) if self.W and e.y < self.label_y + 24 * self.s else None)

    def _on_press(self, e):
        if self._tv_at(e.x, e.y):
            self.on_tv()
            return
        name = self.tab_at(e.x) if self.W and e.y < self.label_y + 24 * self.s else None
        if name is not None:
            self.on_click(name)

    def set_hover(self, name):
        if name != self.hover and name is not None and self.W:
            self.st[name]["w_v"] = self.st[name].get("w_v", 0) - 0.06
            self.goo.kick(self.pos[name][0] / self.c, 0.5)
        self.hover = name
        self.configure(cursor="hand2" if name or getattr(self, "tv_hover", False) else "")

    def set_active(self, name):
        if name not in self.st or name == self.active:
            return
        self.active = name
        st = self.st[name]
        st["w_v"] = st.get("w_v", 0) + 0.18
        for n, it in self.labels.items():
            self.itemconfigure(it, fill=self.color(n))
        if self.W:
            self.goo.kick(self.pos[name][0] / self.c, 1.2)

    def plop(self, x_px):
        """Goo landing back on the line (the Settings splash)."""
        if self.W:
            self.goo.kick(x_px / self.c, 1.2)

    def _layout_changed(self):
        if self.back is not None:
            self.back.invalidate()

    def clear_drops(self):
        if self.back is not None:
            self.back.clear()

    # ---------- animation (one step per call, 20 fps) ----------
    def frame(self):
        if not self.W:
            return
        self.t += 1
        p, s, ss, res = self.p, self.s, G.GooCel.SS, self.res
        g = self.goo
        g.step(G.ANIM_DT)
        if self.back is None:
            self.back = BackDrops(self.app, self.grab.cel, self.black, res, p, G._blit, self.winfo_y(),
                                  blur=0.9,  # the bar itself is not open: it draws the drop's top part
                                  floor=self.floor, ceiling=lambda: self.winfo_y() + self.winfo_height())
        for dr in list(g.drops):  # a drop that lets go falls down the whole window, behind the cards
            g.drops.remove(dr)
            self.back.add(dr["x"], dr["y"], dr["r"], dr["vy"])
        self.back.tick(G.ANIM_DT)
        g.render()
        soft = self.grab.soft
        size = (self.bg.width * ss, self.bg.height * ss)
        if soft.size != size:  # the goo's grid is a little smaller than the bar: fit it first, so what we
            soft = soft.resize(size, Image.BILINEAR)  # draw below (a falling drop's top) is not stretched
        # A few spare rows below the bar, cut off after shading: the blur fades out at a picture's edge,
        # which drew an outline and a gap across a drop leaving the bar, right at the bar's bottom edge
        pad = Image.new("L", (size[0], size[1] + self.PAD * ss), 0)
        pad.paste(soft, (0, 0))
        soft = pad
        d = ImageDraw.Draw(soft)
        for dr in self.back.drops:  # the part of a falling drop still inside the bar, same shape as below it
            if "art" not in dr:
                continue  # not drawn below the bar yet either
            X, Y, r, st = dr["art"]  # the same snapped shape as the falling copy, so the two halves meet
            if Y - r * (2.7 + st) > self.H:
                continue
            teardrop(d, X, Y, r, st, ss)
        sf = [v + G._slime_wave(x, g.frame) for x, v in enumerate(g.surface)]
        rest, hw0 = 36 * s / p, self.even / 2 / p + 12 * s / p
        for i, (name, st) in enumerate(self.st.items()):
            hov = name == self.hover
            _spring(st, "l", 0.5 if hov else 0.0, 0.14, 0.8)
            _spring(st, "w", 1.0, 0.2, 0.7)
            _spring(st, "a", 1.0 if name == self.active else 0.0, 0.12, 0.78)  # the open tab sags lower
            st["dr"] += ((1.0 if hov else 0.0) - st["dr"]) * (0.08 if hov else 0.05)
            x = self.pos[name][0] / p
            band = 2.6 * res
            breathe = 0.35 * math.sin(self.t * 0.07 + i * 0.6)
            wob = st["l"] * 0.8 * math.sin(self.t * 0.35 + i)
            hw = hw0 * st["w"] + wob * 0.4
            bottom = band + rest + 10 * s / p * st["l"] + 9 * s / p * st["a"] + breathe
            self.coords(self.labels[name], self.pos[name][0], self.label_y + 4.5 * s * st["a"])  # stays centered as it sags
            R = (bottom - band) * 0.5  # round bottom corners; the top ones hide in the line
            d.rounded_rectangle(((x - hw) * ss, -R * ss, (x + hw) * ss, bottom * ss), radius=R * ss, fill=255)
            for side in (-1, 1):  # fillets: the lobe flows out of the line like poured goo
                fx = x + side * hw
                fy = sf[max(0, min(g.cols, int(fx / res)))] * res
                f = 2.6
                d.ellipse(((fx - f) * ss, (fy - f) * ss, (fx + f) * ss, (fy + f) * ss), fill=255)
            if st["dr"] > 0.02:
                for k, (fx, ln) in enumerate(((-0.45, 1.0), (0.2, 0.6), (0.55, 0.8))[: 2 + (i % 2)]):
                    L = st["dr"] * ln * 15 * s / p * (1 + 0.15 * math.sin(self.t * 0.2 + k))
                    dx, r = x + hw * fx, 1.6 + 0.6 * st["dr"]
                    d.polygon([((dx - r * 1.4) * ss, (bottom - 2) * ss), ((dx + r * 1.4) * ss, (bottom - 2) * ss),
                               ((dx + r * 0.6) * ss, (bottom + L) * ss), ((dx - r * 0.6) * ss, (bottom + L) * ss)], fill=255)
                    d.ellipse(((dx - r) * ss, (bottom + L - r) * ss, (dx + r) * ss, (bottom + L + r) * ss), fill=255)
        if getattr(self, "_bg_pad", None) is None or self._bg_pad.width != self.bg.width:
            self._bg_pad = Image.new("RGB", (self.bg.width, self.bg.height + self.PAD), self.black)
        img = self.grab.cel.shade(soft, self._bg_pad, blur=0.9).crop((0, 0, self.bg.width, self.bg.height))
        G._blit(self, self.item, img, p)
