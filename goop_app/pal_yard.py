"""The slime buddy's yard along the bottom of the Library page: he rolls around as a ball, naps, chases and soaks up
the drips from the top bar, and plays with his ball and the little game covers that fall in."""
import math
import random
import tkinter
from PIL import Image, ImageDraw
from goop_app.common import ACCENT, BLACK, _blend
from goop_app.goo import ANIM_DT, GooCel, _blit, _damp, _mix_rgb, _rgb_tuple
from goop_app.goo_pal import GooPal


class YardPal(GooPal):
    """Slime buddy that rolls around a wide strip at the bottom of the Library page."""

    def __init__(self, master, bg, height=120):
        """Initialize YardPal with a wide canvas and custom attributes."""
        self.x = 40.0
        self.goal = None
        self._idle = 0.0
        self._gone_for = 0.0
        self._bg = bg
        self._ball_key = None
        self._pebbles = None
        self._falling = []
        self._splats = []
        self._curl = 0.0
        self._rolling = False
        self._spin = 0.0
        self._roll_v = 0.0
        self._pool_scale = 1.0
        self._trail = []
        self._plan = None          # what he means to do when he gets there: "headbutt", "peek" or None
        self._plan_toy = None
        self._dizzy = 0.0          # crashed into a wall too fast
        self._peek = 0.0           # looking up at the game card you're pointing at
        self._absorbs = []         # drops sinking into him: dx from his centre, r, t (0 -> 1)
        self._think = 40.0
        self._nap = 0.0            # how much longer his nap lasts
        self._init_toys()
        super().__init__(master, bg, width=600, height=height, can_explode=True)
        self.bind("<ButtonPress-1>", self._click)
        self.bind("<Configure>", self._resized)

    def _cx(self):
        """Return the slime's centre x coordinate."""
        return self.x

    def _resized(self, event):
        """Handle canvas resize and reset backdrop and pebbles."""
        cols = max(40, event.width // self.CELL)
        rows = max(30, event.height // self.CELL)
        self.coords(self._image_item, 0, max(0, event.height - rows * self.CELL))  # floor flush with the bottom edge
        if (cols, rows) == (self._cols, self._rows):
            return
        self._cols, self._rows = cols, rows
        self._backdrop = Image.new("RGB", (cols, self._rows), _rgb_tuple(self._bg))
        self._pebbles = None
        lo, hi = self._lo_hi()
        self.x = max(lo, min(hi, self.x))
        for t in self.toys:
            t["x"] = max(t["w"] / 2 + 1, min(self._cols - t["w"] / 2 - 1, t["x"]))
        self._ball_key = None
        self.__dict__.pop("_frames", None)
        self._shown_key = None

    def _click(self, event):
        """Handle mouse click: poke, kick ball, or set goal."""
        self._idle = 0
        if self.mood == "sleepy":
            self.mood = "idle"
        ex = event.x / self.CELL
        if abs(ex - self.x) < 14 * self.size:
            self._poke(event)
        elif self._toy_at(ex, event.y / self.CELL) is not None:
            toy = self._toy_at(ex, event.y / self.CELL)
            toy["vx"] = 2.2 if ex <= toy["x"] else -2.2
            toy["vy"] = max(toy["vy"], 0.9)
        else:
            self.goal = ex

    def _on_motion(self, event):
        """Update idle timer and wake up if sleepy."""
        GooPal._on_motion(self, event)
        self._idle = 0
        if self.mood == "sleepy":
            self.mood = "idle"

    def _lo_hi(self):
        """Return horizontal bounds for the slime."""
        half = 14 * self.size * 1.5 + 2
        return half, self._cols - half

    def catch_drop(self, x_px, r_px, vy_px):
        """Add a new falling drop if allowed."""
        if self.gone or len(self._falling) > 8:
            return
        self._falling.append({
            "x": x_px / self.CELL,
            "y": -2.0,
            "vy": max(0.3, vy_px / self.CELL),
            "r": max(1.0, min(2.5, r_px / self.CELL))
        })

    def _init_toys(self):
        """initialize toys"""
        self.toys = [{"kind": "ball", "x": 70.0, "y": 0.0, "vx": 0.0, "vy": 0.0,
                      "w": 5, "h": 5, "img": None, "life": None, "leaving": False}]
        self.icon_source = None
        self._icon_wait = 400.0

    def spawn_icon(self, img=None, x=None):
        """spawn a new icon toy"""
        if img is None:
            if self.icon_source:
                icons = self.icon_source()
                if icons:
                    img = random.choice(icons)
                else:
                    return
            else:
                return
        if sum(1 for t in self.toys if t["kind"] == "icon") >= 2:
            return
        w, h = img.size
        if x is None:
            x = random.uniform(20, self._cols - 20)
        self.toys.append({"kind": "icon", "x": x, "y": self._rows, "vx": random.uniform(-0.3, 0.3),
                          "vy": 0.0, "w": w, "h": h, "img": img,
                          "life": random.uniform(500, 900), "leaving": False})

    def _step_toys(self, dt):
        """update toy physics"""
        self._icon_wait -= dt
        if self._icon_wait <= 0:
            self._icon_wait = random.uniform(500, 1100)
            self.spawn_icon()
        remaining = []
        for toy in self.toys:
            if toy["life"] is not None and toy["y"] == 0:  # time only runs out once it has landed
                toy["life"] -= dt
                if toy["life"] <= 0:
                    toy["leaving"] = True
            if toy["leaving"]:
                toy["vy"] = 0.5
                if toy["y"] > self._rows + 2:
                    continue
                remaining.append(toy)
                continue
            toy["vy"] -= 0.16 * dt
            toy["y"] += toy["vy"] * dt
            if toy["y"] <= 0:
                toy["y"] = 0
                if toy["vy"] < -0.7:  # bounces (cover icons are floppier than the ball)
                    toy["vy"] = -toy["vy"] * (0.3 if toy["kind"] == "icon" else 0.45)
                else:
                    toy["vy"] = 0
            toy["vx"] *= _damp(0.95 if toy["y"] == 0 else 0.995, dt)
            if abs(toy["vx"]) < 0.02:
                toy["vx"] = 0
            toy["x"] += toy["vx"] * dt
            half = toy["w"] / 2
            left = half + 1
            right = self._cols - half - 1
            if toy["x"] < left:
                toy["x"] = left
                toy["vx"] = -toy["vx"] * 0.6
            elif toy["x"] > right:
                toy["x"] = right
                toy["vx"] = -toy["vx"] * 0.6
            remaining.append(toy)
        self.toys = remaining
        for i, a in enumerate(self.toys):
            if a["y"] >= 3:
                continue
            for b in self.toys[i+1:]:
                if b["y"] >= 3:
                    continue
                overlap = (a["w"] + b["w"]) / 2 - abs(a["x"] - b["x"])
                if overlap > 0:
                    if a["x"] < b["x"]:
                        a["x"] -= overlap / 2
                        b["x"] += overlap / 2
                    else:
                        a["x"] += overlap / 2
                        b["x"] -= overlap / 2
                    a["vx"], b["vx"] = b["vx"] * 0.8, a["vx"] * 0.8

    def _push_toys(self, body_half, height, speed):
        """push toys when moving body"""
        hits = []
        for toy in self.toys:
            if toy["leaving"] or (self._plan == "headbutt" and toy is self._plan_toy):
                continue  # don't shove away the toy he's going to headbutt
            if abs(toy["x"] - self.x) < body_half + toy["w"] / 2 and toy["y"] < height:
                side = 1 if toy["x"] >= self.x else -1
                toy["x"] = self.x + side * (body_half + toy["w"] / 2)
                toy["vx"] = side * max(0.6, abs(speed) * 1.3)
                if abs(speed) > 1.2:
                    toy["vy"] = max(toy["vy"], 1.1)
                hits.append(toy)
        return hits

    def headbutt(self, toy):
        """apply headbutt to a toy"""
        side = 1 if toy["x"] >= self.x else -1  # it flies off away from him
        toy["vy"] = 2.2 + random.uniform(0, 0.6)
        toy["vx"] = side * random.uniform(1.2, 2.0)

    def _paint_toys(self, draw, img, gy):
        """draw toys onto image"""
        tint = getattr(self, "_tint", ACCENT)
        for toy in self.toys:
            bottom = gy - 1 - round(toy["y"])
            if toy["kind"] == "ball":
                cx, cy = round(toy["x"]), bottom - 2
                draw.ellipse((cx-2, cy-2, cx+2, cy+2),
                             fill=_mix_rgb(tint, "#ffffff", 0.35))
                stripe_x = cx - 1 + (round(toy["x"] * 1.5) % 3)
                draw.rectangle((stripe_x, cy-1, stripe_x, cy+1),
                               fill=_mix_rgb(tint, self._bg, 0.45))
            else:
                left = round(toy["x"] - toy["w"] / 2)
                top = bottom - toy["h"] + 1
                img.paste(toy["img"], (left, top))
                draw.rectangle((left-1, top-1, left+toy["w"], top+toy["h"]),
                               outline=_rgb_tuple(BLACK))

    def _toys_key(self):
        """key for toy state"""
        return tuple((round(t["x"]), round(t["y"]), t["kind"]) for t in self.toys)

    def _toy_at(self, cx, cy_from_top):
        """return toy under pointer"""
        gy = int(self._rows - 3.0) + 2
        for toy in self.toys:
            left = toy["x"] - toy["w"] / 2 - 1
            right = toy["x"] + toy["w"] / 2 + 1
            if not (left <= cx <= right):
                continue
            bottom = gy - 1 - toy["y"]
            top = bottom - toy["h"] - 1
            if top <= cy_from_top <= bottom:
                return toy
        return None

    def _land_drop(self, d):
        """A drop hit the ground: a splat (merges with one close by)."""
        for s in self._splats:
            if abs(s["x"] - d["x"]) < 4:
                s["w"] = min(7, s["w"] + 1)
                s["x"] = (s["x"] + d["x"]) / 2
                return
        if len(self._splats) < 6:
            self._splats.append({"x": d["x"], "w": 2 + round(d["r"])})

    def _hits_me(self, d):
        """Is the falling drop touching him (as a ball or sitting)?"""
        if self.gone:
            return False
        balled = self._curl > 0.5
        half = self._ball_r() if balled else 12 * self.size
        top = self._rows - 3.0 - (2 * self._ball_r() if balled else 26 * self.size) - self._hop
        return abs(d["x"] - self.x) < half and d["y"] + d["r"] >= top

    def _think_up(self):
        """Pick something to do by himself."""
        lo, hi = self._lo_hi()
        rng = self._rng
        toys = [t for t in self.toys if not t["leaving"]]
        options = [(2, "roll"), (1, "derp")]
        if self._falling:
            options.append((5, "drop"))
        if toys:
            options.append((4, "toy"))
        if self._splats:
            options.append((3, "splat"))
        pick = rng.uniform(0, sum(w for w, _ in options))
        for w, chosen in options:
            pick -= w
            if pick <= 0:
                break
        self._plan, self._plan_toy = None, None
        if chosen == "drop":  # derpy aim: he often misses
            self.goal = rng.choice(self._falling)["x"] + rng.uniform(-8, 8)
        elif chosen == "toy":
            toy = rng.choice(toys)
            side = 1 if toy["x"] > self.x else -1
            self.goal = toy["x"] - side * (self._ball_r() + toy["w"] / 2 + 1)
            self._plan, self._plan_toy = "headbutt", toy
        elif chosen == "splat":
            self.goal = min(self._splats, key=lambda s: abs(s["x"] - self.x))["x"]
        elif chosen == "roll":
            self.goal = rng.uniform(lo, hi)
        else:
            self._look_target = [rng.uniform(-1, 1), rng.uniform(-1, 1)]
            self._excited = 10
        if self.goal is not None:
            self.goal = max(lo, min(hi, self.goal))

    def step(self, dt=ANIM_DT):
        GooPal.step(self, dt)
        gy = int(self._rows - 3.0) + 2
        falling = []
        for d in self._falling:
            d["vy"] = min(3.0, d["vy"] + 0.12 * dt)
            d["y"] += d["vy"] * dt
            if self._hits_me(d):  # it sinks into him
                self._absorbs.append({"dx": d["x"] - self.x, "r": d["r"], "t": 0.0})
                self._squash_v += 0.18
            elif d["y"] + d["r"] >= gy - 1:
                self._land_drop(d)
            else:
                falling.append(d)
        self._falling = falling
        for a in list(self._absorbs):
            a["t"] += 0.045 * dt
            if a["t"] >= 1:  # all soaked in: a happy gulp
                self._absorbs.remove(a)
                self._excited = 6
                self._squash_v -= 0.25
        self._step_toys(dt)
        if self.gone:
            self._absorbs = []
            self._gone_for += dt
            if self._gone_for > 60:
                self._gone_for = 0
                self.revive()
            return
        self._idle += dt
        if self._idle > 900 and self.mood == "idle" and self.goal is None and self._curl == 0:
            self.mood = "sleepy"
            self._nap = self._rng.uniform(250, 550)  # a 25-55 second nap, then he gets up by himself
        if self.mood == "sleepy":
            self._nap -= dt
            if self._nap > 0:
                return
            self.mood, self._idle, self._think = "idle", 0.0, 10.0
        self._dizzy = max(0.0, self._dizzy - dt)
        self._peek = max(0.0, self._peek - dt)
        if self._dizzy > 0:  # eyes spinning
            self._look_target = [math.sin(self._t * 0.5), math.cos(self._t * 0.5)]
        elif self.goal is None and not self._rolling and self._curl == 0 and self.mood == "idle" and self._peek == 0:
            self._think -= dt
            if self._think <= 0:
                self._think = self._rng.uniform(15, 50)
                self._think_up()

        # Moving: he curls into a ball and rolls; his puddle stays behind and a fading trail marks the way.
        if self.goal is not None and not self._rolling and self._dizzy == 0:
            self._rolling = True
            self._squash_v += 0.35
        if self._rolling and self.goal is None:
            self._rolling = False  # goal dropped on the way (a crash, a nap): unroll
        if self._rolling:
            self._curl = min(1.0, self._curl + 0.12 * dt)
            if self._curl >= 1 and self.goal is not None:
                d = self.goal - self.x
                target = max(-2.4, min(2.4, d * 0.2))
                self._roll_v += (target - self._roll_v) * min(1, 0.12 * dt)
                before = int(self.x)
                self.x += self._roll_v * dt
                self._spin += self._roll_v * dt / self._ball_r()
                if int(self.x) != before:
                    self._trail.append({"x": self.x, "life": 80.0})
                    del self._trail[:-120]
                if abs(d) < 1.5 and abs(self._roll_v) < 0.35:
                    self.goal, self._rolling = None, False
        elif self._curl > 0:
            self._curl = max(0.0, self._curl - 0.1 * dt)
            self._roll_v = 0.0
            if self._curl == 0:  # plops back into shape, then does what he came for
                self._squash_v += 0.45
                self._pool_scale = 0.2
                toy = self._plan_toy
                if self._plan == "headbutt" and toy in self.toys and abs(toy["x"] - self.x) < self._ball_r() + toy["w"] / 2 + 6:
                    self._hop_v = 1.3
                    self.headbutt(toy)
                    self._excited = 12
                elif self._plan == "peek":
                    self._peek = 60
                    self._look_target = [0.0, -1.0]
                self._plan, self._plan_toy = None, None
        if self._curl > 0:
            self._pool_scale = max(0.0, self._pool_scale - 0.15 * dt)
        else:
            self._pool_scale = min(1.0, self._pool_scale + 0.04 * dt)
        for t in self._trail:
            t["life"] -= dt
        self._trail = [t for t in self._trail if t["life"] > 0]

        lo, hi = self._lo_hi()
        if self.x < lo or self.x > hi:
            self.x = max(lo, min(hi, self.x))
            if abs(self._roll_v) > 1.3:  # crashed: dizzy for a bit
                self._dizzy = 45
                self._squash_v += 0.6
            else:
                self._squash_v += 0.35
            self.goal, self._rolling, self._plan = None, False, None
            self._roll_v = -self._roll_v * 0.3

        balled = self._curl > 0.5
        hits = self._push_toys(self._ball_r() if balled else 14 * self.size * 1.5 * self._pool_scale + 1,
                               2 * self._ball_r() if balled else 26 * self.size, self._roll_v if balled else 0)
        if any(abs(t["vx"]) > 1.5 for t in hits) and self._rng.random() < 0.3:
            self._excited = 8
        if self._hop <= 0 and self._curl == 0:  # eats the splats he sits on
            for s in [s for s in self._splats if abs(s["x"] - self.x) < 6]:
                self._splats.remove(s)
                self._squash_v -= 0.2
                self._excited = 8

    def peek_at(self, x_cells):
        """You're pointing at a game card above him: he rolls under it and looks up."""
        if self.gone or self.mood == "sleepy" or self._dizzy > 0:
            return
        lo, hi = self._lo_hi()
        self.goal = max(lo, min(hi, x_cells))
        self._plan, self._plan_toy = "peek", None

    def _extra_key(self):
        return tuple((round(a["dx"]), round(a["t"] * 6)) for a in self._absorbs) + (self._dizzy > 0, self._peek > 0)

    def _extra_goo(self, draw, ss, cx, top):
        """Drops that hit him sink in, shrinking as they go."""
        for a in self._absorbs:
            r = a["r"] * (1 - a["t"] * 0.7)
            x = cx + a["dx"] * (1 - a["t"])
            y = top - r + a["t"] * (r * 2 + 3)
            draw.ellipse(((x - r) * ss, (y - r) * ss, (x + r) * ss, (y + r) * ss), fill=255)

    def _draw_face(self, draw, cx, top, h, w):
        if self._dizzy > 0:  # spiral eyes and a wobbly mouth
            ink = _rgb_tuple(BLACK)
            eye_y, k = round(top + h), int(self._t) % 4
            ring = [(-1, -1), (0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0)]
            for ex in (round(cx) - 6, round(cx) + 6):
                draw.point([(ex + dx, eye_y + dy) for i, (dx, dy) in enumerate(ring) if (i + k * 2) % 8 < 6] + [(ex, eye_y)], fill=ink)
            my = eye_y + 4
            draw.point([(round(cx) + i, my + (i + k) % 2) for i in range(-2, 3)], fill=ink)
            return
        GooPal._draw_face(self, draw, cx, top - (1 if self._peek > 0 else 0), h, w)

    def _paint_backdrop(self):
        """His floor: a low strip of puddle goo the drips splash into; toys, his trail and falling drops on top."""
        self._backdrop.paste(_rgb_tuple(self._bg), [0, 0, self._cols, self._rows])

        gy = int(self._rows - 3.0) + 2
        tint = getattr(self, "_tint", ACCENT)

        floor_key = (self._cols, self._rows, tint, tuple((round(s["x"]), s["w"]) for s in self._splats))
        if getattr(self, "_floor_key", None) != floor_key:  # the blur is costly: only when the floor itself changed
            self._floor_key = floor_key
            # Build goo floor
            pool_cel = getattr(self, "_pool_cel", None)
            if pool_cel is None:
                self._pool_cel = GooCel(_blend(ACCENT, BLACK, 0.35), BLACK)
                pool_cel = self._pool_cel

            soft, mdraw = pool_cel.canvas((self._cols, self._rows))
            ss = GooCel.SS

            # Floor rectangle
            mdraw.rectangle(
                (
                    int(10 * ss),
                    int((gy - 1.5) * ss),
                    int((self._cols - 10) * ss),
                    int((self._rows + 2) * ss),
                ),
                fill=255,
            )

            for end, out in ((10, -1), (self._cols - 10, 1)):  # the ends slope down instead of stopping square
                mdraw.polygon([(end * ss, (gy - 1.5) * ss), ((end + out * 9) * ss, (self._rows + 2) * ss), (end * ss, (self._rows + 2) * ss)], fill=255)
            # Soft, uneven swells along its top (a fixed pattern, so it doesn't crawl)
            rng = random.Random(11)
            x = rng.uniform(10, 40)
            while x < self._cols - 10:
                hw, hh = rng.uniform(7, 15), rng.uniform(0.9, 1.6)
                mdraw.ellipse((int((x - hw) * ss), int((gy - 1.5 - hh) * ss), int((x + hw) * ss), int((gy - 1.5 + hh) * ss)), fill=255)
                x += rng.uniform(35, 80)
            # Splats as lumps
            for s in self._splats:
                x = s["x"]
                hw = s["w"] / 2 + 1
                hh = 1.5 + s["w"] * 0.25
                mdraw.ellipse(
                    (
                        int((x - hw) * ss),
                        int((gy - 1.5 - hh) * ss),
                        int((x + hw) * ss),
                        int((gy - 1.5 + hh) * ss),
                    ),
                    fill=255,
                )

            # Shade onto backdrop
            self._floor = pool_cel.shade(soft, self._backdrop, blur=0.5).convert("RGB")
        self._backdrop = self._floor.copy()
        draw = ImageDraw.Draw(self._backdrop)

        # Slime trail
        for t in self._trail:
            draw.point(
                (int(t["x"]), gy - 2),
                fill=_mix_rgb(tint, self._bg, 0.35 + 0.6 * (1 - t["life"] / 80)),
            )

        # Toys
        self._paint_toys(draw, self._backdrop, gy - 1)

        # Falling drops
        goo_color = _rgb_tuple(tint)
        for d in self._falling:
            x, y, r = round(d["x"]), round(d["y"]), round(d["r"])
            draw.ellipse((x - r, y - r, x + r, y + r), fill=goo_color)
            draw.line((x, y - r - round(1 + d["vy"]), x, y - r), fill=goo_color)

    def render(self):
        key = (self._toys_key(), self._cols,
               tuple((round(d["x"]), round(d["y"])) for d in self._falling),
               tuple((round(s["x"]), s["w"]) for s in self._splats),
               tuple((int(t["x"]), int(t["life"] // 10)) for t in self._trail))
        if key != self._ball_key:
            self._ball_key = key
            self._paint_backdrop()
            self.__dict__.pop("_frames", None)
            self._shown_key = None
        if self._curl > 0 and not self.gone:
            self._render_ball()
            return
        GooPal.render(self)

    def _ball_r(self):
        return 11.5 * self.size  # as big as he is standing up

    def _render_ball(self):
        """Him rolled up: a ball of goo with a rotating face."""
        R = self._ball_r() * (1.25 - 0.25 * self._curl)
        cx = self.x
        gy = self._rows - 3.0
        rx, ry = R * (1 + 0.25 * self._squash), R * (1 - 0.25 * self._squash)
        cy = gy - ry - 0.05 * R
        key = ("ball", round(cx * 2), round(R * 2), round(self._spin * 6) % 38,
               round(self._squash, 1), int(self._t // 2) % 21, self._dizzy > 0, self._extra_key())
        if key == self._shown_key:
            return
        self._shown_key = key
        ss = GooCel.SS
        soft, mask = self._cel.canvas((self._cols, self._rows))
        # ball ellipse
        mask.ellipse(((cx - rx) * ss, (cy - ry) * ss, (cx + rx) * ss, (cy + ry) * ss), fill=255)
        # foot: a wide, flat, lumpy skirt of goo he sits in (it wobbles as he rolls)
        fr = 0.1 * R
        for i, fx in enumerate((-1.0, -0.5, 0.0, 0.5, 1.0)):
            r = fr * (1 + 0.15 * math.sin(self._t * 0.3 + i))
            x, y = cx + fx * R, gy - fr
            mask.ellipse(((x - r) * ss, (y - r) * ss, (x + r) * ss, (y + r) * ss), fill=255)
        mask.rectangle(((cx - 1.0 * R) * ss, (gy - fr) * ss, (cx + 1.0 * R) * ss, gy * ss), fill=255)
        # extra goo
        self._extra_goo(mask, ss, cx, cy - ry)
        # shading
        frame = self._cel.shade(soft, self._backdrop, blur=1.5)
        draw = ImageDraw.Draw(frame)
        tint = getattr(self, "_tint", ACCENT)
        ink, white = _rgb_tuple(BLACK), (255, 255, 255)
        # face
        a = self._spin
        face_cx, face_cy = cx, cy - 0.1 * R
        eye_offsets = [(-6 * self.size, -0.15 * R), (6 * self.size, -0.15 * R)]  # same eye spacing as standing
        cos_a, sin_a = math.cos(a), math.sin(a)
        for dx, dy in eye_offsets:
            x = round(dx * cos_a - dy * sin_a)
            y = round(dx * sin_a + dy * cos_a)
            ex, ey = round(face_cx + x), round(face_cy + y)
            if ey > cy + ry - 1:
                continue
            if self._dizzy > 0:
                draw.point((ex, ey), fill=ink)
            else:
                # 2x3 block
                draw.rectangle((ex - 1, ey - 1, ex + 1, ey + 2), fill=ink)  # his usual 3x4 eyes
                draw.point((ex - 1, ey - 1), fill=white)
        # smile points
        smile_points = [(-2, 0), (-1, 1), (0, 1), (1, 1), (2, 0)]
        y_offset = 0.3 * R
        for dx, dy in smile_points:
            dy += y_offset
            sx = round(face_cx + dx * cos_a - dy * sin_a)
            sy = round(face_cy + dx * sin_a + dy * cos_a)
            if sy > cy + ry - 1:
                continue
            draw.point((sx, sy), fill=ink)
        # shine
        sx, sy = round(cx - rx * 0.5), round(cy - ry * 0.5)
        shine = _mix_rgb(tint, "#ffffff", 0.7)
        draw.rectangle((sx, sy, sx, sy + 1), fill=shine)
        _blit(self, self._image_item, frame, self.CELL)


class FloorStrip(tkinter.Canvas):
    """A thin strip of puddle goo under the last row of game cards: they stand on it, and it runs into the buddy's floor."""

    CELL = 3

    def __init__(self, master, bg, height=12):
        self._bg = bg
        self._cols = 60
        self._rows = height // self.CELL
        self.open_span = None  # (x0_px, x1_px) where buddy's canvas sits above
        super().__init__(
            master,
            height=self._rows * self.CELL,
            bg=bg,
            highlightthickness=0,
            borderwidth=0,
        )
        self._image_item = self.create_image(0, 0, anchor='nw')
        self._key = None
        self.bind('<Configure>', self._resized)

    def _resized(self, event):
        cols = max(10, event.width // self.CELL)
        if cols != self._cols:
            self._cols = cols
            self.redraw()

    def set_open_span(self, span):
        if span != self.open_span:
            self.open_span = span
            self.redraw()

    def redraw(self):
        key = (self._cols, self._rows, self.open_span)
        if key == self._key:
            return
        self._key = key

        backdrop = Image.new('RGB', (self._cols, self._rows), _rgb_tuple(self._bg))
        cel = GooCel(_blend(ACCENT, BLACK, 0.35), BLACK)
        soft, _ = cel.canvas((self._cols, self._rows))
        ss = GooCel.SS

        draw = ImageDraw.Draw(soft)

        # Main band
        x0 = 2 * ss
        y0 = 1 * ss
        x1 = (self._cols - 2) * ss
        y1 = (self._rows - 1.5) * ss
        draw.rectangle([x0, y0, x1, y1], fill=255)

        # Soft uneven swells along the top
        rng = random.Random(5)
        x = rng.uniform(10, 40)
        while x < self._cols - 10:
            hw = rng.uniform(7, 15)
            hh = rng.uniform(0.6, 1.2)
            left = (x - hw) * ss
            top = (1 - hh) * ss
            right = (x + hw) * ss
            bottom = (1 + hh) * ss
            draw.ellipse([left, top, right, bottom], fill=255)
            x += rng.uniform(35, 80)

        # Open span rectangle that extends above the top edge
        if self.open_span:
            x0_px, x1_px = self.open_span
            x0 = (x0_px / self.CELL) * ss
            y0 = -3 * ss
            x1 = (x1_px / self.CELL) * ss
            y1 = (self._rows - 1.5) * ss
            draw.rectangle([x0, y0, x1, y1], fill=255)

        frame = cel.shade(soft, backdrop, blur=0.5)
        _blit(self, self._image_item, frame, self.CELL)
