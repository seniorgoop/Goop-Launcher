"""The slime buddy on the Play and Performance pages: a jelly cube that talks, gets grumpy when poked, and explodes."""
import math
import random
import time
import tkinter
try:
    from PIL import Image, ImageDraw
except ImportError:  # the buddy falls back to a still picture
    Image = None
from goop_app.common import (
    ACCENT,
    BLACK,
    _blend,
)
from goop_app.goo import (
    ANIM_DT,
    GooCel,
    _blit,
    _damp,
    _mix_rgb,
    _rgb_tuple,
)


class GooPal(tkinter.Canvas):
    """Goop's little slime buddy on the Play page. It breathes, blinks, watches the
    pointer, hops while you play, wobbles while shaders cook, droops after a rough
    session, and squishes when you poke it. It is a little
    bigger the more you've played. Animated by the banner's timer; no timer of its own."""
    CELL = 3

    def __init__(self, master, bg, on_poke=None, width=168, height=120, can_explode=True):
        self.can_explode = can_explode  # False: grumpy when poked, but he never blows up
        self.hover_since = None         # when the pointer came to rest on him (the app says hi)
        self._cols, self._rows = width // self.CELL, height // self.CELL
        super().__init__(master, width=self._cols * self.CELL, height=self._rows * self.CELL, bg=bg,
                         highlightthickness=0, borderwidth=0, cursor="hand2")
        self._cel = GooCel(ACCENT, BLACK)
        self._backdrop = Image.new("RGB", (self._cols, self._rows), _rgb_tuple(bg))
        self._on_poke = on_poke
        self._rng = random.Random()
        self.mood = "idle"          # idle, happy (playing), busy (compiling), sad (rough last session), sleepy (setup)
        self.size = 1.0             # grows a little with play time
        self._t = 0
        self._hop = self._hop_v = 0.0       # height above the floor (cells)
        self._squash = self._squash_v = 0.0
        self._blink = 0
        self._wince = 0
        self._look = [0.0, 0.0]
        self._look_target = [0.0, 0.0]
        self._drops = []
        self._image_item = self.create_image(0, 0, anchor="nw")
        self.bind("<Motion>", self._on_motion)
        self.bind("<Leave>", self._on_leave)
        self.bind("<ButtonPress-1>", self._poke)
        self.step()
        self.render()

    def _cx(self):
        """Where he stands, in cells (the middle; the Library yard moves him around)."""
        return self._cols / 2

    def _on_motion(self, event):
        cx, cy = self._cx() * self.CELL, self._rows * self.CELL * 0.55
        self._look_target = [max(-1.0, min(1.0, (event.x - cx) / 60)), max(-1.0, min(1.0, (event.y - cy) / 50))]
        # The pointer is getting close: he narrows his eyes and watches it.
        self._wary = math.hypot(event.x - cx, event.y - cy) < 48
        if self._wary and self.hover_since is None:
            self.hover_since = time.monotonic()
        elif not self._wary:
            self.hover_since = None

    def _on_leave(self, _event=None):
        self._look_target = [0.0, 0.0]
        self._wary = False
        self.hover_since = None

    BOOM_AT = 10          # pokes (without a long enough break) until he blows up
    GONE_TICKS = 1200     # safety net only: normally the app calls revive() once his face has slid off
    REFORM_TICKS = 20

    @property
    def gone(self):
        return getattr(self, "_boom", 0) > 0

    def _poke(self, _event=None):
        now = time.monotonic()
        if self.gone or getattr(self, "_reform", 0) > 0:
            return  # nothing left to poke
        if now - getattr(self, "last_poke", 0) > 15:
            self.rage = 0  # left alone for a while: he forgives (mostly)
        self.last_poke = now
        self.rage = getattr(self, "rage", 0) + 1
        if self.rage >= self.BOOM_AT and not self.can_explode:
            self.rage = self.BOOM_AT - 1  # maxed out, but he only glares
        if self.rage >= self.BOOM_AT:
            self._explode()
            if self._on_poke:
                self._on_poke()
            return
        if getattr(self, "_sulk", 0) > 0:  # hiding in his puddle: he ignores you
            self._sulk = max(self._sulk, 40)
            if self._on_poke:
                self._on_poke()
            return
        self._squash_v = min(self._squash_v + 0.55, 0.6)  # rapid clicks don't stack into a crushed blob
        self._blink = 0
        # Pokes in a row make him angrier (and at ten he blows up, see BOOM_AT).
        self.poke_streak = getattr(self, "poke_streak", 0) + 1
        if self.poke_streak == 1 and self.rage < self.BOOM_AT - 3:
            self._excited, self._angry = 10, 0  # a single boop is fine: he giggles
        else:
            self._angry = 22  # keep it up and he glares and shakes for a couple of seconds
            self._excited = 0
        self._streak_cool = 40
        if self._on_poke:
            self._on_poke()

    def _explode(self):
        """Ten pokes: he bursts. Bits of goo fly off and only a puddle is left for a while."""
        self.rage = self.poke_streak = 0
        self._boom, self._sulk, self._angry, self._smug, self._wince = self.GONE_TICKS, 0, 0, 0, 0
        self._squash = self._squash_v = self._hop = self._hop_v = 0.0
        cx, cy = self._cx(), self._rows - 12
        rng = self._rng
        self._drops = [{"x": cx + rng.uniform(-6, 6), "y": cy + rng.uniform(-6, 4),
                        "vx": rng.uniform(-1.6, 1.6), "vy": rng.uniform(-2.6, -0.6), "r": rng.choice((0, 1, 1))}
                       for _ in range(22)]

    def revive(self):
        """Pull himself back together out of the puddle."""
        if self.gone:
            self._boom, self._reform = 0, self.REFORM_TICKS

    def smug(self):
        """A smug look, for when something went wrong right after you poked him."""
        self._smug = 50
        self._angry = self._excited = 0

    def cheer(self):
        """A happy hop, for good news."""
        if self._hop <= 0:
            self._hop_v = 1.4
        self._squash_v -= 0.3
        self._excited = 9

    def flinch(self):
        """A wince, for bad news."""
        self._squash_v += 0.6
        self._wince = 22  # about two seconds of T_T

    def step(self, dt=ANIM_DT):
        tick = int(self._t + dt) != int(self._t)  # a whole 10 fps tick boundary was crossed
        self._t += dt
        t, rng = self._t, self._rng
        if self.gone:
            self._boom = max(0, self._boom - dt)
            if self._boom == 0:
                self._reform = self.REFORM_TICKS
        elif getattr(self, "_reform", 0) > 0:
            self._reform = max(0, self._reform - dt)
            if self._reform == 0:
                self.returned = True  # the app picks this up and lets him say something
                self._angry = 25
        # Eyes ease toward where they're looking; blink now and then.
        for i in (0, 1):
            self._look[i] += (self._look_target[i] - self._look[i]) * (1 - _damp(0.7, dt))
        self._wince = max(0, self._wince - dt)
        self._excited = max(0, getattr(self, "_excited", 0) - dt)
        self._angry = max(0, getattr(self, "_angry", 0) - dt)
        self._smug = max(0, getattr(self, "_smug", 0) - dt)
        self._sulk = max(0, getattr(self, "_sulk", 0) - dt)
        self._streak_cool = max(0, getattr(self, "_streak_cool", 0) - dt)
        if self._streak_cool == 0:
            self.poke_streak = 0  # leave him alone for a few seconds and he calms down
        if self._blink > 0:
            self._blink = max(0, self._blink - dt)
        elif rng.random() < (0.012 if self.mood != "sleepy" else 0.03) * dt:
            self._blink = 3
        # Happy hops while the game runs.
        if self.mood == "happy" and self._hop <= 0 and tick and int(t) % 18 == 0:
            self._hop_v = 1.1
            self._squash_v -= 0.25
        airborne = self._hop > 0
        self._hop_v -= 0.16 * dt
        self._hop = max(0.0, self._hop + self._hop_v * dt)
        if self._hop == 0.0 and self._hop_v < 0:
            if airborne and self._hop_v < -0.5:
                self._squash_v += min(0.4, -self._hop_v * 0.25)  # lands with a splat
            self._hop_v = 0.0  # resting on the floor: no gravity build-up, no phantom splats
        self._squash_v = (self._squash_v - self._squash * 0.22 * dt) * _damp(0.6, dt)  # settles after a couple of wobbles
        self._squash = max(-0.35, min(0.6, self._squash + self._squash_v * dt))
        floor = self._rows - 3.0
        for d in self._drops:
            d["vy"] += 0.18 * dt
            d["x"] += d["vx"] * dt
            d["y"] += d["vy"] * dt
            if d["y"] >= floor:
                d["done"] = True
        self._drops = [d for d in self._drops if not d.get("done")]

    def render(self):
        """Draw a frame, but only when something visible changed. Shapes are snapped to
        half cells and cached, so a resting buddy costs next to nothing."""
        rows, t = self._rows, self._t
        q = lambda v: round(v * 2) / 2
        floor = rows - 3.0
        if self.gone:  # blown up: a flat puddle and flying bits of goo
            key = ("gone", tuple((round(d["x"]), round(d["y"])) for d in self._drops))
            if key == getattr(self, "_shown_key", None):
                return
            self._shown_key = key
            frame = self._paint_body(0.5, 0.5, q(self._cx()), q(floor - 1.0), q(floor - 2.0), q(9.0), floor)
            draw, goo = ImageDraw.Draw(frame), _rgb_tuple(getattr(self, "_tint", ACCENT))
            for d in self._drops:
                x, y, r = round(d["x"]), round(d["y"]), d["r"]
                draw.rectangle((x - r, y - r, x + r, y + r), fill=goo)
            _blit(self, self._image_item, frame, self.CELL)
            return
        # Slow breathing: he rises a pixel and settles back, about every 5 seconds.
        breath = 0.5 if math.sin(t * 0.1) > 0.2 else 0.0
        sad = self.mood == "sad"
        w = q(14.0 * self.size * (1 + self._squash * 0.3))
        h = q(13.0 * self.size * (1 - self._squash * 0.28) * (0.82 if sad else 1.0)) + breath
        sulk = getattr(self, "_sulk", 0)
        if sulk:  # sinks fast, then rises slowly again at the end
            h = q(h * max(0.42, min(1.0, abs(sulk - 35) / 35 * 1.6 - 0.6)))
        reform = getattr(self, "_reform", 0)
        if reform:  # pulling himself back together out of the puddle
            grow = 1 - reform / self.REFORM_TICKS
            h, w = q(max(0.5, h * grow)), q(w * (0.6 + 0.4 * grow))
        sway = math.sin(t * 0.35) * 2.2 if self.mood == "busy" else 0.0
        cx, bottom = q(self._cx() + sway), q(floor - 1.0 - self._hop)
        top = bottom - 2 * h
        # His puddle stays put: same size while he sits, breathes, wobbles or jumps (it's goo,
        # not a shadow). It only spreads when he lands on it or gets squished into it.
        splat = max(0.0, self._squash) if self._hop <= 0 else 0.0
        reach = q((14.0 * self.size * (1 + splat * 0.3)) * 1.5 * getattr(self, "_pool_scale", 1.0) + 1)
        face = (self.mood, self._blink > 0, self._wince > 0, getattr(self, "_excited", 0) > 0, getattr(self, "_angry", 0) > 0, sulk > 0, getattr(self, "_smug", 0) > 0,
                getattr(self, "_wary", False), round(self._look[0] * 1.2),
                (self._t // 4) % 12 if self.mood == "sleepy" else 0)
        # Jelly wobble: his top sways a little side to side, more right after a poke.
        lean = q(math.sin(t * 0.15) * (0.6 + 1.6 * min(1.0, abs(self._squash) * 3)))
        if getattr(self, "_angry", 0) > 12:
            lean = 1.0 if int(t) % 2 else -1.0  # shaking with rage
        key = (w, h, cx, bottom, reach, lean, self._extra_key(), face)
        if key == getattr(self, "_shown_key", None):
            return  # nothing changed on screen: skip the redraw entirely
        self._shown_key = key
        cache = self.__dict__.setdefault("_frames", {})
        base = cache.get(key[:7])
        if base is None:
            if len(cache) > 96:
                cache.clear()
            base = cache[key[:7]] = self._paint_body(w, h, cx, bottom, top, reach, floor, lean)
        frame = base.copy()
        self._draw_face(ImageDraw.Draw(frame), cx + lean * 0.5, top, h, w)
        _blit(self, self._image_item, frame, self.CELL)

    def _extra_key(self):
        """Anything extra drawn into his goo (the Library yard's drops sinking in) that changes the frame."""
        return None

    def _extra_goo(self, draw, ss, cx, top):
        """Draw extra goo into his body mask (merges with him); top is the top of his head, in cells."""

    def _paint_body(self, w, h, cx, bottom, top, reach, floor, lean=0.0):
        """The buddy without his face: a round, wobbly gumdrop of jelly with a little
        curved shine, sitting in a darker puddle."""
        ss, cols, rows = GooCel.SS, self._cols, self._rows
        pool_cel = getattr(self, "_pool_cel", None)
        if pool_cel is None:
            pool_cel = self._pool_cel = GooCel(_blend(ACCENT, BLACK, 0.35), BLACK)
        # The puddle: its own shape and shade, so it reads as a puddle, not part of him.
        pool, pool_draw = pool_cel.canvas((cols, rows))
        px = self._cx()
        pool_draw.ellipse(((px - reach) * ss, (floor - 2.4) * ss, (px + reach) * ss, (floor + 1.6) * ss),
                          fill=255)
        ground = pool_cel.shade(pool, self._backdrop, blur=0.5)
        # His body: a dome on a slightly flared base; its top leans with the wobble.
        soft, draw = self._cel.canvas((cols, rows))
        top, wb, base = top + h * 0.35, w * 0.98, bottom + 0.5
        pts = [(cx + wb * 1.04, base)]
        for i in range(29):
            a = math.pi * i / 28
            pts.append((cx + wb * math.cos(a) + lean * math.sin(a) ** 2, base - (base - top) * math.sin(a) ** 0.6))
        pts.append((cx - wb * 1.04, base))
        draw.polygon([(x * ss, y * ss) for x, y in pts], fill=255)
        self._extra_goo(draw, ss, cx, top)
        frame = self._cel.shade(soft, ground, blur=1.5)
        if w >= 6 and bottom - top >= 6:  # no shine on a puddle (blown up) or a half-formed blob
            shine = _mix_rgb(getattr(self, "_tint", ACCENT), "#ffffff", 0.7)
            sx, sy = round(cx - wb * 0.6 + lean * 0.5), round(top + (bottom - top) * 0.3)
            d = ImageDraw.Draw(frame)
            d.rectangle((sx, sy, sx, sy + 2), fill=shine)
            d.point([(sx + 1, sy - 1), (sx + 2, sy - 2)], fill=shine)
        return frame

    def _draw_face(self, draw, cx, top, h, w):
        """Emoticon face: ^v^ idle, >v< excited or poked, T_T sad, o w o busy, -v- sleepy.
        Everything is laid out around one centre column so the face never looks lopsided."""
        ink = _rgb_tuple(BLACK)
        blush = _mix_rgb(getattr(self, "_tint", ACCENT), "#ff7aa8", 0.55)
        c = round(cx) + round(self._look[0] * 1.2)   # leans a little toward the pointer
        eye_y = round(top + h * 1.0)
        shapes = {
            "^": [(-2, 1), (-1, 0), (0, -1), (1, 0), (2, 1)],
            ">": [(-1, -2), (0, -1), (1, 0), (0, 1), (-1, 2)],
            "<": [(1, -2), (0, -1), (-1, 0), (0, 1), (1, 2)],
            "-": [(-2, 0), (-1, 0), (0, 0), (1, 0), (2, 0)],
            "T": [(-2, -1), (-1, -1), (0, -1), (1, -1), (2, -1), (0, 0), (0, 1), (0, 2)],
            "o": [(-1, -1), (0, -1), (-1, 0), (0, 0)],
        }
        moody = getattr(self, "_angry", 0) or getattr(self, "_sulk", 0) or getattr(self, "_smug", 0)
        if self.mood == "sleepy" and not moody:  # little z's float up from the top right
            zee = ((0, 0), (1, 0), (2, 0), (3, 0), (2, 1), (1, 2), (0, 3), (1, 3), (2, 3), (3, 3))
            z_ink = _mix_rgb(getattr(self, "_tint", ACCENT), "#ffffff", 0.5)
            for k in range(2):
                phase = (self._t // 4 + k * 6) % 12
                zx, zy = round(cx + w * 0.9 + phase * 0.5), round(top + 6 - phase)
                if zy > 1 and zx + 3 < self._cols:
                    draw.point([(zx + dx, zy + dy) for dx, dy in zee], fill=z_ink)
        sad = self.mood == "sad" or self._wince > 0
        excited = (getattr(self, "_excited", 0) > 0 or self.mood == "happy") and not sad
        white, tear = (255, 255, 255), (150, 220, 255)
        gap = 6
        if getattr(self, "_sulk", 0) > 0:  # sulking: just two flat, unimpressed eyes
            for ex in (c - gap, c + gap):
                draw.rectangle((ex - 1, eye_y, ex + 1, eye_y), fill=ink)
            return
        if getattr(self, "_smug", 0) > 0:  # told you so: half-shut eyes and a lopsided smirk
            for ex in (c - gap, c + gap):
                draw.rectangle((ex - 2, eye_y, ex + 2, eye_y), fill=ink)
                draw.rectangle((ex - 1, eye_y + 1, ex + 1, eye_y + 1), fill=ink)
            my = eye_y + 4
            draw.point([(c - 2, my + 1), (c - 1, my + 1), (c, my + 1), (c + 1, my), (c + 2, my - 1)], fill=ink)
            return
        if getattr(self, "_angry", 0) > 0:  # poked: a furious glare
            red = (235, 70, 80)
            for side, ex in ((-1, c - gap), (1, c + gap)):
                # brows slanting down toward the middle, over half-shut glaring eyes
                draw.point([(ex + 2 * side, eye_y - 3), (ex + side, eye_y - 2), (ex, eye_y - 2), (ex - side, eye_y - 1)], fill=ink)
                draw.rectangle((ex - 1, eye_y, ex + 1, eye_y + 1), fill=ink)
                draw.point((ex - side, eye_y), fill=white)
            my = eye_y + 5
            draw.point([(c - 2, my + 1), (c - 1, my), (c, my), (c + 1, my), (c + 2, my + 1)], fill=ink)  # scowl
            vx, vy = round(cx + w * 0.55), round(top + h * 0.5)  # throbbing anger mark
            if (self._t // 3) % 2:
                draw.point([(vx, vy), (vx + 2, vy), (vx + 1, vy + 1), (vx, vy + 2), (vx + 2, vy + 2)], fill=red)
            return
        if self.mood == "busy":
            eye_y -= 1  # busy: looking up at what he's cooking
        elif self._look[1] > 0.3:
            eye_y += 1
        for side, ex in ((-1, c - gap), (1, c + gap)):
            if excited:
                shape = ">" if side < 0 else "<"
                draw.point([(ex + dx, eye_y + dy) for dx, dy in shapes[shape]], fill=ink)
            elif self._blink or self.mood == "sleepy":
                draw.point([(ex + dx, eye_y + 1) for dx in (-1, 0, 1)], fill=ink)
            elif sad:
                draw.point([(ex + dx, eye_y + dy) for dx, dy in shapes["T"]], fill=ink)
                draw.point((ex + side, eye_y + 3 + (self._t // 3) % 3), fill=tear)  # tear rolling down
            elif getattr(self, "_wary", False) and self.mood == "idle":  # pointer nearby: suspicious squint
                draw.rectangle((ex - 2, eye_y, ex + 2, eye_y), fill=ink)
                draw.rectangle((ex - 1, eye_y + 1, ex + 1, eye_y + 2), fill=ink)
                draw.point((ex + round(self._look[0]), eye_y + 1), fill=white)
            else:  # big shiny eyes: a 3x4 oval with a glint
                draw.rectangle((ex - 1, eye_y - 1, ex + 1, eye_y + 2), fill=ink)
                draw.point((ex - 1, eye_y - 1), fill=white)
        if not sad:  # rosy cheeks
            for bx in (c - gap - 3, c + gap + 2):
                draw.rectangle((bx, eye_y + 3, bx + 1, eye_y + 3), fill=blush)
        my = eye_y + 4
        if excited:  # open mouth with a little tongue
            draw.rectangle((c - 1, my, c + 1, my + 1), fill=ink)
            draw.point((c, my + 1), fill=blush)
        elif sad:
            draw.point([(c - 1, my + 1), (c, my), (c + 1, my + 1)], fill=ink)      # frown
        elif self.mood == "busy":
            draw.rectangle((c - 1, my, c + 1, my), fill=ink)                        # focused
        elif self._blink or self.mood == "sleepy":
            draw.point((c, my), fill=ink)
        elif getattr(self, "_wary", False) and self.mood == "idle":
            draw.rectangle((c - 1, my + 1, c + 1, my + 1), fill=ink)                # unimpressed
        else:
            draw.point([(c - 2, my), (c - 1, my + 1), (c, my + 1), (c + 1, my + 1), (c + 2, my)], fill=ink)  # smile
