"""The slime buddy's yard along the bottom of the Library page: he hops around, naps, and plays with a ball."""
import random
from PIL import Image, ImageDraw
from goop_app.common import ACCENT
from goop_app.goo import ANIM_DT, _damp, _mix_rgb, _rgb_tuple
from goop_app.goo_pal import GooPal


class YardPal(GooPal):
    """Slime buddy that wanders in a wide strip at the bottom of the Library page."""

    def __init__(self, master, bg, height=120):
        """Initialize YardPal with a wide canvas and custom attributes."""
        self.x = 40.0
        self.goal = None
        self.ball = {"x": 70.0, "vx": 0.0}
        self._idle = 0.0
        self._gone_for = 0.0
        self._bg = bg
        self._ball_key = None
        self._pebbles = None
        self._falling = []
        self._splats = []
        super().__init__(master, bg, width=600, height=height, can_explode=True)
        self.bind("<ButtonPress-1>", self._click)
        self.bind("<Configure>", self._resized)

    def _cx(self):
        """Return the slime's centre x coordinate."""
        return self.x

    def _resized(self, event):
        """Handle canvas resize and reset backdrop and pebbles."""
        cols = max(60, event.width // self.CELL)
        if cols == self._cols:
            return
        self._cols = cols
        self._backdrop = Image.new("RGB", (cols, self._rows), _rgb_tuple(self._bg))
        self._pebbles = None
        lo, hi = self._lo_hi()
        self.x = max(lo, min(hi, self.x))
        self.ball["x"] = max(lo, min(hi, self.ball["x"]))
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
        elif abs(ex - self.ball["x"]) < 5:
            self.ball["vx"] = 2.2 if ex <= self.ball["x"] else -2.2
            self.cheer()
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

    def step(self, dt=ANIM_DT):
        """Advance physics and handle ball interaction."""
        GooPal.step(self, dt)

        # Move falling drops
        gy = int(self._rows - 3.0) + 2
        new_falling = []
        for d in self._falling:
            d["vy"] = min(3.0, d["vy"] + 0.12 * dt)
            d["y"] += d["vy"] * dt
            # Check if drop lands on slime
            if (not self.gone and abs(d["x"] - self.x) < 12 * self.size
                    and d["y"] >= self._rows - 3.0 - 26 * self.size - self._hop):
                self.cheer()
                continue  # drop eaten
            # Check if drop lands on ground
            if d["y"] + d["r"] >= gy - 1:
                # create or merge splat
                merged = False
                for s in self._splats:
                    if abs(s["x"] - d["x"]) < 4:
                        s["w"] = min(7, s["w"] + 1)
                        s["x"] = (s["x"] + d["x"]) / 2
                        merged = True
                        break
                if not merged and len(self._splats) < 6:
                    self._splats.append({"x": d["x"], "w": 2 + round(d["r"])})
                continue  # drop removed
            new_falling.append(d)
        self._falling = new_falling

        if self.gone:
            self._gone_for += dt
            if self._gone_for > 60:
                self._gone_for = 0
                self.revive()
            return

        self._idle += dt
        if self._idle > 900 and self.mood == "idle" and self.goal is None:
            self.mood = "sleepy"
        if self.mood == "sleepy":
            return

        # Wander logic: prefer splats
        if self.goal is None and self.mood == "idle":
            if self._splats and self._rng.random() < 0.03 * dt:
                # find nearest splat
                nearest = min(self._splats, key=lambda s: abs(s["x"] - self.x))
                self.goal = nearest["x"]
            elif self._rng.random() < 0.012 * dt:
                lo, hi = self._lo_hi()
                if self._rng.random() < 0.4:
                    self.goal = self.ball["x"]
                else:
                    self.goal = self._rng.uniform(lo, hi)

        if self.goal is not None:
            d = self.goal - self.x
            if abs(d) < 1:
                self.goal = None
            else:
                if self._hop <= 0:
                    self._hop_v = 0.7
                    self._squash_v -= 0.15
                if self._hop > 0:
                    self.x += max(-1.1, min(1.1, d)) * dt

        lo, hi = self._lo_hi()
        if self.x < lo or self.x > hi:
            self.x = max(lo, min(hi, self.x))
            self.goal = None
            self._squash_v += 0.35

        # Eating splats when on ground
        if self._hop <= 0:
            remaining_splats = []
            for s in self._splats:
                if abs(s["x"] - self.x) < 6:
                    self._squash_v -= 0.2
                    self._excited = 8
                else:
                    remaining_splats.append(s)
            self._splats = remaining_splats

        br = 2.5
        reach = 14 * self.size * 1.5 + br  # he nudges it with the edge of his puddle
        if abs(self.ball["x"] - self.x) < reach:
            side = 1 if self.ball["x"] >= self.x else -1
            self.ball["x"] = self.x + side * reach
            if abs(self.ball["vx"]) < 1.0:
                self.ball["vx"] = side * 1.3
            if self.goal is not None and abs(self.goal - self.ball["x"]) < 3:
                self.goal = None

        self.ball["x"] += self.ball["vx"] * dt
        self.ball["vx"] *= _damp(0.95, dt)
        if abs(self.ball["vx"]) < 0.02:
            self.ball["vx"] = 0
        if self.ball["x"] < 3:
            self.ball["x"] = 3
            self.ball["vx"] = -self.ball["vx"] * 0.6
        elif self.ball["x"] > self._cols - 3:
            self.ball["x"] = self._cols - 3
            self.ball["vx"] = -self.ball["vx"] * 0.6

    def _paint_backdrop(self):
        """Paint the static backdrop including ground, pebbles, and ball."""
        self._backdrop.paste(_rgb_tuple(self._bg), [0, 0, self._cols, self._rows])
        draw = ImageDraw.Draw(self._backdrop)
        gy = int(self._rows - 3.0) + 2
        ground_color = _mix_rgb(ACCENT, self._bg, 0.82)
        draw.line([(0, gy), (self._cols - 1, gy)], fill=ground_color)
        if self._pebbles is None:
            rng = random.Random(7)
            self._pebbles = [(rng.randint(0, self._cols - 1), rng.choice([1, 2]))
                             for _ in range(2 * self._cols // 40)]
        for x, w in self._pebbles:
            draw.rectangle([x, gy - 1, x + w - 1, gy - 1], fill=ground_color)
        bx = round(self.ball["x"])
        by = gy - 3  # resting on the ground line
        ball_color = _mix_rgb(getattr(self, "_tint", ACCENT), "#ffffff", 0.35)
        draw.ellipse([bx - 2, by - 2, bx + 2, by + 2], fill=ball_color)
        stripe_x = bx - 1 + (round(self.ball["x"] * 1.5) % 3)
        stripe_color = _mix_rgb(getattr(self, "_tint", ACCENT), self._bg, 0.45)
        draw.rectangle([stripe_x, by - 1, stripe_x, by + 1], fill=stripe_color)

        # Draw splats
        splat_color = _mix_rgb(getattr(self, "_tint", ACCENT), self._bg, 0.25)
        for s in self._splats:
            x = round(s["x"])
            w = s["w"]
            draw.rectangle((round(x - w / 2), gy - 1, round(x + w / 2), gy - 1), fill=splat_color)
            draw.rectangle((round(x - w / 2) + 1, gy - 2, round(x + w / 2) - 1, gy - 2), fill=splat_color)

        # Draw falling drops
        goo_color = _rgb_tuple(getattr(self, "_tint", ACCENT))
        for d in self._falling:
            x = round(d["x"])
            y = round(d["y"])
            r = round(d["r"])
            draw.ellipse((x - r, y - r, x + r, y + r), fill=goo_color)
            tail_y = y - r - round(1 + d["vy"])
            draw.line((x, tail_y, x, y - r), fill=goo_color)

    def render(self):
        """Render the slime and ball, repainting backdrop if needed."""
        key = (round(self.ball["x"]), self._cols,
               tuple((round(d["x"]), round(d["y"])) for d in self._falling),
               tuple((round(s["x"]), s["w"]) for s in self._splats))
        if key != self._ball_key:
            self._ball_key = key
            self._paint_backdrop()
            self.__dict__.pop("_frames", None)
            self._shown_key = None
        GooPal.render(self)
