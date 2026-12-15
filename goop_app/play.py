"""The Play page: overview, quick settings, screenshots and the slime buddy. Part of the GoopLauncher window class."""
import base64
import customtkinter as ctk
import glob
import io
import math
import os
import random
import subprocess
import threading
import time
import tkinter
from datetime import datetime
from tkinter import Canvas
try:
    from PIL import Image, ImageDraw, ImageFilter
except ImportError:  # the banner falls back to a still picture
    Image = None
from goop_app.common import (
    FRAME_RECORDER,
    _note_error,
    ACCENT,
    ACCENT_HOVER,
    DATA_ROOT,
    BLACK,
    BORDER_COLOR,
    CARD_BG,
    CARD_BORDER,
    CONSOLE_OPTIONS,
    DANGER_SOFT,
    GRAPHICS_PRESETS,
    HOVER_BG,
    INPUT_BG,
    RESOLUTION_OPTIONS,
    SUCCESS,
    SURFACE_2,
    TEXT,
    TEXT_FAINT,
    TEXT_MUTED,
    UI_FONT,
    WARNING,
    _pixel_font,
)
from goop_app.goo_pal import GooPal
from goop_app.goo import (
    _goo_hex,
    GooButton,
    GooMarker,
    SpeechBubble,
    _mix_rgb,
    _rgb_tuple,
)
from goop_app.system import IS_LINUX


class PlayPage:
    def _glide_nav_marker(self, _retry=0):
        """Move the slime marker under the open tab (hidden on Settings)."""
        if Image is None:
            return
        if self._nav_marker_after is not None:
            self.after_cancel(self._nav_marker_after)
            self._nav_marker_after = None
        nav = self._nav_frame
        if nav is None:  # the slime top bar marks the open tab itself
            return
        btn = self.nav_buttons.get(self.LIBRARY_VIEW if self._current_view in (self.DETAIL_VIEW, self.STORE_VIEW, "🏠 Dashboard", self.GTA_SETTINGS_VIEW) else "🧩 Mods" if self._current_view == self.TS_VIEW else self._current_view)
        if nav.winfo_width() <= 1:
            if _retry < 20:  # not laid out yet (first start)
                self._nav_marker_after = self.after(50, lambda: self._glide_nav_marker(_retry + 1))
            return
        if self.nav_marker is None:
            self.nav_marker = GooMarker(self.topbar, nav.winfo_width() + 8, BLACK)
        if btn is None or btn.master is not nav:
            self.nav_marker.place_forget()
            return
        shown = bool(self.nav_marker.winfo_ismapped())
        self.nav_marker.place(x=nav.winfo_x() - 4, y=nav.winfo_y() + nav.winfo_height() + 2)  # below the tabs, never over them
        label = getattr(btn, "_text_label", None)
        text_w = label.winfo_reqwidth() if label is not None else btn.winfo_width() * 0.6
        self.nav_marker.move_to(btn.winfo_x() + btn.winfo_width() / 2 + 4, animate=shown and self.winfo_viewable(),
                                width_px=min(text_w, btn.winfo_width() - 8))


    # ==================== VIEW 1: DASHBOARD ====================
    def build_dashboard_view(self):
        view = ctk.CTkScrollableFrame(self.content_area, fg_color="transparent", corner_radius=0)
        self.views["🏠 Dashboard"] = view
        view.grid_columnconfigure((0, 1), weight=1, uniform="play")
        # Left: tiles (Play, quick settings, last session, next up). Right: your GTA VI screenshots.
        left = ctk.CTkFrame(view, fg_color="transparent")
        left.grid(row=1, column=0, sticky="nsew", padx=(0, 8), pady=(4, 0))
        left.grid_columnconfigure((0, 1), weight=1, uniform="tiles")
        left.grid_rowconfigure(2, weight=1)
        self.play_left = left
        # GTA VI's page is its game page in the Library: a way back, like other games' pages.
        ctk.CTkButton(view, text="← Library", width=10, height=30, fg_color="transparent", text_color=TEXT_MUTED,
                      hover_color=HOVER_BG, font=(UI_FONT, 13, "bold"),
                      command=lambda: self.switch_view(self.LIBRARY_VIEW)).grid(row=0, column=0, sticky="w", pady=(0, 4))

        # --- Banner: pixel-art scene with the game title over it ---
        # It hangs full width right under the top bar (the same row the slime ceiling uses on
        # other pages), so its slime bar lines up with the ceiling everywhere else.
        self.hero_art = Canvas(self, height=230, bg=BLACK, highlightthickness=0, borderwidth=0)
        self.hero_art.grid(row=1, column=0, sticky="ew", pady=(6, 0))
        self.hero_art.grid_remove()  # shown by switch_view on the Play page
        self.hero_art.bind("<Configure>", lambda _event: self._schedule_hero_art())
        # On short windows the banner gives up some of its empty drip space so the tiles fit.
        self.bind("<Configure>", lambda event: event.widget is self and self._fit_play_banner(), add="+")
        self._hero_art_after = None
        self._hero_anim_after = None
        self._goo = None
        self._banner_text = ("Grand Theft Auto VI", "", TEXT_MUTED)

        # --- Play bar: the main button plus a few plain facts about your playing ---
        bar = ctk.CTkFrame(left, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        bar.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 12))
        bar.grid_columnconfigure(2, weight=1)
        if Image is not None:
            # A slime blob with drips; animated by the banner's timer.
            self.hero_play_btn = GooButton(bar, "▶   Play", self.play_gta, bg=CARD_BG,
                                           font=(UI_FONT, 18, "bold"), drip_room=24)
            self.hero_play_btn.grid(row=0, column=0, padx=(12, 4), pady=(10, 4), sticky="n")
        else:
            self.hero_play_btn = ctk.CTkButton(
                bar, text="▶   Play", width=180, height=52, corner_radius=26,
                fg_color=ACCENT, hover_color=ACCENT_HOVER, text_color=BLACK,
                font=ctk.CTkFont(family=UI_FONT, size=18, weight="bold"),
                command=self.play_gta
            )
            self.hero_play_btn.grid(row=0, column=0, padx=(14, 8), pady=14)
        self.hero_stop_btn = ctk.CTkButton(
            bar, text="Stop", width=78, height=52, corner_radius=26,
            fg_color="transparent", border_width=1, border_color=BORDER_COLOR,
            hover_color=DANGER_SOFT, text_color=TEXT_MUTED,
            font=ctk.CTkFont(family=UI_FONT, size=14, weight="bold"),
            command=self.stop_runner
        )
        self.hero_stop_btn.grid(row=0, column=1, pady=14)
        self.hero_stop_btn.grid_remove()  # only shown while something is running

        facts = ctk.CTkFrame(bar, fg_color="transparent")
        facts.grid(row=0, column=2, sticky="w", padx=(22, 10))
        self.hero_stats = {}
        for index, (key, title) in enumerate((("last_played", "Last played"), ("playtime", "Play time"),
                                              ("last_fps", "Last average"))):
            if index:
                ctk.CTkFrame(facts, width=1, height=34, fg_color=CARD_BORDER).pack(side="left", padx=20)
            cell = ctk.CTkFrame(facts, fg_color="transparent")
            cell.pack(side="left")
            ctk.CTkLabel(cell, text=title, text_color=TEXT_FAINT, font=(UI_FONT, 11), anchor="w", height=16).pack(anchor="w")
            value = ctk.CTkLabel(cell, text="—", text_color=TEXT, anchor="w", height=22,
                                 font=ctk.CTkFont(family=UI_FONT, size=15, weight="bold"))
            value.pack(anchor="w")
            self.hero_stats[key] = value

        # Quick settings tile; filled by _build_play_quick_settings once the Launch settings exist.
        self.play_quick_card = ctk.CTkFrame(left, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        self.play_quick_card.grid(row=1, column=0, columnspan=2, sticky="ew", pady=(0, 12))

        # --- Recent sessions ---
        recent_card = ctk.CTkFrame(left, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        recent_card.grid(row=2, column=0, sticky="nsew", padx=(0, 6))
        recent_card.grid_columnconfigure(0, weight=1)
        recent = ctk.CTkFrame(recent_card, fg_color="transparent")
        recent.grid(row=0, column=0, sticky="nsew", padx=14, pady=(10, 12))
        recent.grid_columnconfigure(0, weight=1)
        head = self._play_heading(recent, "Last session", "All", lambda: self.switch_view("📊 Performance"))
        head.grid_columnconfigure(0, weight=0)
        head.grid_columnconfigure(1, weight=1)
        self.play_total_label = ctk.CTkLabel(head, text="", text_color=TEXT_FAINT, anchor="w", font=(UI_FONT, 12))
        self.play_total_label.grid(row=0, column=1, sticky="w", padx=(10, 0))
        self.play_sessions_list = ctk.CTkFrame(recent, fg_color="transparent", height=1)
        self.play_sessions_list.grid(row=1, column=0, sticky="ew")
        self.play_sessions_list.grid_columnconfigure(1, weight=1)
        self._play_sessions_key = None
        # The Play page no longer lists setup state; these keep the tones for Setup's status dots.
        self.hero_chips, self._chip_dots, self._chip_tones = {}, {}, {}
        self._build_play_extras(left)
        self._build_play_overview(view)

    # ---------- Play page, bottom: handy shortcuts + Goop's slime buddy ----------
    # He's a pet, not a help desk: little reactions, no tips.
    PAL_BOOP_LINES = (  # one poke after leaving him alone a while: he doesn't mind
        "Boop!",
        "Hehe. That tickles.",
        "Hi to you too!",
        "Yes? I'm listening.",
        "*wobbles happily*",
        "Gentle! I'm mostly water.",
    )
    PAL_HOVER_LINES = (  # the pointer rests on him for a moment
        "Oh, hi!",
        "Hey you.",
        "Need something?",
        "Don't poke. Pat is okay.",
        "I see you there.",
        "Psst. The Play button's over there.",
    )
    PAL_SETTING_LINES = {  # the quick settings next to Play changed
        "Console": ("{v}! Nice.", "{v}, huh? Okay!", "Switching to {v}. Fancy."),
        "Resolution": ("{v}. Crisp.", "{v}. More pixels, more goo.", "Ooh, {v}."),
        "Graphics": ("{v}. Good pick.", "{v}? Bold.", "{v}. Let's see how it runs!"),
    }
    PAL_POKE_LINES = (  # second poke in a row: annoyed
        "Don't touch me.",
        "Ugh. What.",
        "Ew. Your cursor.",
        "Personal space!",
        "Rude.",
        "Go play your game.",
    )
    PAL_ANGRY_LINES = (  # third poke in a row and on: furious
        "Do that again. I dare you.",
        "I bite, you know.",
        "I'm not a stress ball!",
        "Keep clicking. See what happens.",
        "ONE more time.",
    )

    PAL_WARN_LINES = (  # pokes 7, 8 and 9 (of 10): he's about to blow
        "I'm warning you.",
        "I'm gonna POP.",
        "STOP. I MEAN IT.",
    )
    PAL_CHATTER = (  # every once in a while, unprompted
        "Hm.",
        "I'm not bored. You're bored.",
        "Nice launcher. Mine now.",
        "Don't even think about clicking me.",
        "I could eat a whole shader cache.",
        "*blub*",
        "Are you gonna play or what?",
        "I'm 98% goo. The other 2% is spite.",
        "Your cursor smells weird.",
        "I saw that.",
        "Goop goop.",
        "This desk is sticky. That's me.",
        "Wanna play something?",
        "I like it here. It's cozy.",
        "Tell me when you hit 60 FPS.",
        "The more you play, the bigger I get.",
        "You're my favorite player. Don't tell the others.",
    )
    PAL_BACK_LINES = (  # after he blew up and pulled himself back together
        "...I'm back. Don't.",
        "You owe me a face.",
        "That was YOUR fault.",
    )

    def _build_play_extras(self, view):
        bottom = ctk.CTkFrame(view, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        bottom.grid(row=2, column=1, sticky="nsew", padx=(6, 0))
        bottom.grid_columnconfigure(0, weight=1)

        # Next up: only what's worth doing right now (from setup, shaders, backups and the last session).
        handy = ctk.CTkFrame(bottom, fg_color="transparent")
        handy.grid(row=0, column=0, sticky="nsew", padx=14, pady=(10, 4))
        handy.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(handy, text="Next up", text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).grid(row=0, column=0, sticky="w", pady=(0, 8))
        # GTA VI's ports live here rather than in a main tab, since they're only about this game.
        self.port_status_link = ctk.CTkButton(handy, text="GTA VI port status  ›", width=10, height=26, fg_color="transparent",
                                              hover_color=HOVER_BG, text_color=ACCENT, font=(UI_FONT, 12, "bold"),
                                              command=lambda: self.switch_view("🌐 Port Status"))
        self.port_status_link.grid(row=0, column=0, sticky="e", pady=(0, 8))
        if not hasattr(self, "_icon_zoom"):
            try:
                scale = ctk.ScalingTracker.get_window_scaling(self)
            except Exception:
                _note_error()
                scale = 1.0
            self._icon_zoom = 3 if scale >= 1.5 else 2
        self._play_tiles = {}
        self._play_todo_key = None
        self._play_all_clear = ctk.CTkLabel(handy, text="Nothing to do. You're all set, have fun!",
                                            text_color=TEXT_MUTED, anchor="w", font=(UI_FONT, 13))
        tiles = (("update", "update", "Update Goop", self.update_goop),
                 ("portupdate", "port", "Update port", self._play_port_update),
                 ("check", "troubleshoot", "Finish setup", self._play_check),
                 *((("shaders", "shaders", "Shaders", self._play_shaders),) if IS_LINUX else ()),
                 ("tip", "launch", "Last session", lambda: self.switch_view("📊 Performance")),
                 ("backup", "saves", "Back up saves", self._play_backup))
        for index, (key, icon, title, action) in enumerate(tiles):
            tile = ctk.CTkFrame(handy, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER,
                                cursor="hand2")
            tile.grid(row=1 + index, column=0, sticky="ew", pady=(0, 8))
            tile.grid_columnconfigure(1, weight=1)
            image = self._pixel_icon(icon, ACCENT)
            glyph = tkinter.Label(tile, image=image, bg=CARD_BG, borderwidth=0)
            glyph.image = image
            glyph.grid(row=0, column=0, rowspan=2, padx=(14, 12), pady=12)
            name = ctk.CTkLabel(tile, text=title, text_color=TEXT, anchor="w", height=18,
                                font=ctk.CTkFont(family=UI_FONT, size=13, weight="bold"))
            name.grid(row=0, column=1, sticky="sw", pady=(11, 0))
            status = ctk.CTkLabel(tile, text="", text_color=TEXT_FAINT, anchor="w", height=16, font=(UI_FONT, 12))
            status.grid(row=1, column=1, sticky="nw", pady=(0, 11))
            self._play_tiles[key] = (tile, name, status)

            def enter(_e, tile=tile, glyph=glyph):
                tile.configure(fg_color=HOVER_BG)
                glyph.configure(bg=HOVER_BG)

            def leave(_e, tile=tile, glyph=glyph):
                # <Leave> also fires when moving onto a child; only reset when truly outside.
                x, y = tile.winfo_pointerxy()
                if tile.winfo_containing(x, y) not in (None,) and str(tile.winfo_containing(x, y)).startswith(str(tile)):
                    return
                tile.configure(fg_color=CARD_BG)
                glyph.configure(bg=CARD_BG)

            for widget in (tile, glyph, name, status):
                widget.bind("<Enter>", enter, add="+")
                widget.bind("<Leave>", leave, add="+")
                widget.bind("<Button-1>", lambda _e, act=action: act(), add="+")
            for label in (name, status):
                label.configure(cursor="hand2")
            glyph.configure(cursor="hand2")

        # Right: the slime buddy and what it has to say.
        self.goo_pal = None
        if Image is not None:
            # He sits in the Play page's bottom-right corner, under the screenshots, just above the
            # log. He's placed over the page rather than given his own row, so the tiles on the left
            # can use the full height on small windows.
            pal_spot = self._pal_spot = ctk.CTkFrame(self.content_area, fg_color="transparent")
            self.goo_pal = GooPal(pal_spot, BLACK, on_poke=self._pal_poked)
            self.goo_pal.grid(row=0, column=0, sticky="s")
            # What he says pops up in a dialog box over his head and types itself out.
            # No box: his words just type out above his head, small, like he's talking.
            self.pal_says = SpeechBubble(self, _pixel_font((UI_FONT, 11)), bg=BLACK, fill=SURFACE_2,
                                         border=ACCENT, fg=TEXT, width_px=190)
            self.pal_says.on_show = self._place_pal_bubble
            self.pal_says.on_hide = self.pal_says.place_forget
            self.pal_says.top_bg = self._pal_bubble_top_bg
            self._pal_line = None
            self._pal_quip_until = 0
            self._pal_quip_index = random.randrange(len(self.PAL_POKE_LINES))
            self._pal_chat_at = time.monotonic() + random.uniform(40, 90)

    def _pal_crash_react(self):
        """The game crashed. If you poked him in the last 15 minutes, he saw it coming."""
        pal = getattr(self, "goo_pal", None)
        if pal is not None and time.monotonic() - getattr(pal, "last_poke", -1e9) < 15 * 60:
            self._pal_react("Told you.", good=None)  # you poked him; this is what you get
        else:
            self._pal_react("Oof… that hurt. T_T", good=False)

    def _pal_react(self, line, good=True):
        """The buddy hops (or winces) and says something about what just happened.
        Safe to call from any thread."""
        def show():
            pal = getattr(self, "goo_pal", None)
            if pal is None or pal.gone or getattr(pal, "_reform", 0) > 0:
                return  # blown up: no one there to react
            self._dozing = False
            if good is None:
                pal.smug()
            else:
                pal.cheer() if good else pal.flinch()
            self._pal_quip_until = time.monotonic() + 9
            self.pal_says.configure(text=line)
            self.pal_says.hide_after(9000)
            self._refresh_dashboard_hero()
        self._ui_call(show)

    # Where the bubble's tail tip sits in the buddy's box: just above his head at the top of a
    # cheer hop (21 px), so he never jumps into it.
    PAL_BUBBLE_Y = 20

    def _pal_bubble_top_bg(self, width, height):
        """The colors behind the bubble's top corners (it can poke up over the card above him)."""
        pal = self.goo_pal
        x = pal.winfo_rootx() + (pal.winfo_width() - width) // 2
        y = pal.winfo_rooty() + self.PAL_BUBBLE_Y - height + 1  # matches the place() call below
        skip = (self._pal_spot, self.pal_says)
        return (self._color_behind(x + 1, y, skip, BLACK), self._color_behind(x + width - 2, y, skip, BLACK))

    def _color_behind(self, root_x, root_y, skip, fallback):
        """The solid color of the page widget at a screen point, ignoring the widgets in skip."""
        best_widget, best_depth = None, -1

        def traverse(widget, depth):
            nonlocal best_widget, best_depth
            for child in widget.winfo_children():
                # CTk's own drawing canvas carries its parent's corner color, not the widget's.
                if child in skip or isinstance(child, ctk.CTkCanvas) or not child.winfo_ismapped():
                    continue
                x, y = child.winfo_rootx(), child.winfo_rooty()
                if x <= root_x < x + child.winfo_width() and y <= root_y < y + child.winfo_height():
                    if depth > best_depth:
                        best_widget, best_depth = child, depth
                    traverse(child, depth + 1)

        traverse(self.content_area, 0)
        widget = best_widget
        while widget is not None:
            try:
                if hasattr(widget, "_apply_appearance_mode"):
                    color = _goo_hex(widget, widget.cget("fg_color"))
                else:
                    color = widget.cget("bg")
                    color = color if isinstance(color, str) and len(color) == 7 and color.startswith("#") else None
                if color:
                    return color
            except (tkinter.TclError, ValueError):
                pass
            if widget is self.content_area:
                break
            widget = widget.master
        return fallback

    def _place_pal_bubble(self):
        """Show the dialog box over the buddy's head (only on Play, only with something to say)."""
        bubble, pal = getattr(self, "pal_says", None), getattr(self, "goo_pal", None)
        if bubble is None or pal is None:
            return
        if self._current_view == "🏠 Dashboard" and bubble.cget("text"):
            bubble.place(in_=pal, relx=0.5, y=self.PAL_BUBBLE_Y, anchor="s")
            tkinter.Misc.tkraise(bubble)  # Canvas.lift means tag_raise
        else:
            bubble.place_forget()

    def _pal_poked(self):
        pal = self.goo_pal
        self._pal_pokes = getattr(self, "_pal_pokes", 0) + 1  # enough of these and he holds a grudge
        sulk = getattr(pal, "_sulk", 0)
        if pal.gone:  # ten pokes: he burst, and his face is now on your screen
            self.pal_says.configure(text="")
            self._pal_splat()
            return
        if pal.rage >= pal.BOOM_AT - 3:
            line = self.PAL_WARN_LINES[pal.rage - (pal.BOOM_AT - 3)]
        elif sulk >= 70:
            line = "That's it. I'm leaving."
        elif sulk:
            line = "..."
        else:
            if pal.poke_streak == 1:
                lines = self.PAL_BOOP_LINES
            else:
                lines = self.PAL_ANGRY_LINES if pal.poke_streak >= 3 else self.PAL_POKE_LINES
            self._pal_quip_index = (self._pal_quip_index + 1) % len(lines)
            line = lines[self._pal_quip_index]
        self._pal_quip_until = time.monotonic() + 7
        self.pal_says.configure(text=line)
        self.pal_says.hide_after(7000)

    def _pal_chatter(self):
        """Called every frame: now and then he says something on his own, and he has
        something to say when he comes back after blowing up."""
        pal, now = self.goo_pal, time.monotonic()
        if getattr(pal, "returned", False):
            pal.returned = False
            line = random.choice(self.PAL_BACK_LINES)
        elif (pal.hover_since and now - pal.hover_since > 1.2 and now > getattr(self, "_pal_hover_next", 0)
              and now >= self._pal_quip_until and not pal.gone and not self.pal_says.cget("text")
              and not getattr(pal, "_angry", 0) and not getattr(pal, "_sulk", 0)):
            self._pal_hover_next = now + 60  # says hi, not every time the pointer passes
            pal.cheer()
            line = random.choice(self.PAL_HOVER_LINES)
            self._pal_quip_until = now + 5
            self.pal_says.configure(text=line)
            self.pal_says.hide_after(5000)
            return
        elif (now < self._pal_chat_at or now < self._pal_quip_until or self._dozing or pal.gone
              or pal.mood not in ("idle", "happy") or self.pal_says.cget("text")):
            return
        else:
            line = random.choice(self.PAL_CHATTER + self._pal_context_lines())
        self._pal_chat_at = now + random.uniform(35, 90)
        self._pal_quip_until = now + 6
        self.pal_says.configure(text=line)
        self.pal_says.hide_after(6000)

    def _splat_shape(self, cols, rows, rng, face=False):
        """A pixel-art goo splat as (x, y, length, color) runs of cells: a lumpy blob with
        drips, a darker rim, and (for his face) X_X eyes and a screaming mouth."""
        rgb = lambda c: c if isinstance(c, tuple) else _rgb_tuple(c)
        mask = Image.new("L", (cols * 4, rows * 4), 0)
        md = ImageDraw.Draw(mask)
        cx, cy, rx, ry = cols * 2, rows * 1.7, cols * 1.33, rows * 1.15
        md.ellipse((cx - rx, cy - ry, cx + rx, cy + ry), fill=255)
        for _ in range(9):  # splatter lumps around the rim
            a, r = rng.uniform(0, math.tau), rng.uniform(0.15, 0.4) * rx
            x, y = cx + math.cos(a) * rx * 1.1, cy + math.sin(a) * ry * 1.1
            md.ellipse((x - r, y - r, x + r, y + r), fill=255)
        for _ in range(4 if face else 2):  # drips running down
            x, y1 = cx + rng.uniform(-0.85, 0.85) * rx, cy + rng.uniform(1.2, 1.9) * ry
            md.rectangle((x - rx * 0.13, cy, x + rx * 0.13, y1), fill=255)
            md.ellipse((x - rx * 0.18, y1 - rx * 0.15, x + rx * 0.18, y1 + rx * 0.2), fill=255)
        mask = mask.resize((cols, rows), Image.BILINEAR).point(lambda v: 255 if v > 110 else 0)
        img = Image.new("RGB", (cols, rows), rgb(BLACK))
        img.paste(Image.new("RGB", (cols, rows), rgb(_mix_rgb(ACCENT, BLACK, 0.55))), mask=mask)
        img.paste(Image.new("RGB", (cols, rows), rgb(ACCENT)), mask=mask.filter(ImageFilter.MinFilter(3)))
        if face:
            d, ink = ImageDraw.Draw(img), rgb(BLACK)
            ex, ey = cols // 2, round(rows * 0.4)
            for sx in (ex - 6, ex + 4):  # X_X eyes
                d.line((sx, ey, sx + 2, ey + 2), fill=ink)
                d.line((sx, ey + 2, sx + 2, ey), fill=ink)
            d.rectangle((ex - 2, ey + 5, ex + 2, ey + 7), fill=ink)  # open mouth, mid-scream
            d.point((ex, ey + 7), fill=rgb(_mix_rgb(ACCENT, "#ff7aa8", 0.55)))
            d.rectangle((ex - 9, ey - 5, ex - 8, ey - 4), fill=rgb(_mix_rgb(ACCENT, "#ffffff", 0.7)))  # shine
        px, alpha, runs = img.load(), mask.load(), []
        for y in range(rows):
            x = 0
            while x < cols:
                if not alpha[x, y]:
                    x += 1
                    continue
                start, color = x, px[x, y]
                while x < cols and alpha[x, y] and px[x, y] == color:
                    x += 1
                runs.append((start, y, x - start, "#%02x%02x%02x" % color))
        return runs

    def _pal_splat(self):
        """He bursts in the bottom right and chunks of him fly at the screen, growing as
        they come closer, then splat onto the glass where they hit, his face the biggest.
        Everything is plain Tk frames (Tk has no see-through overlays), so the splats have
        real shapes over the widgets. They stick for a few seconds, then slide down and
        are gone. Click any of it to wipe it all off."""
        self._pal_unsplat()
        self.update_idletasks()
        rng = random.Random()
        win_w, win_h = self.winfo_width(), self.winfo_height()
        pal = self.goo_pal
        sx = pal.winfo_rootx() - self.winfo_rootx() + pal.winfo_width() / 2
        sy = pal.winfo_rooty() - self.winfo_rooty() + pal.winfo_height() * 0.6
        dark, goo = _mix_rgb(ACCENT, BLACK, 0.55), ACCENT
        hexc = lambda c: c if isinstance(c, str) else "#%02x%02x%02x" % c
        dark, goo = hexc(dark), hexc(goo)
        bits = []
        # His face goes up and to the left, toward the middle; the rest spray all around it.
        targets = [(True, win_w * rng.uniform(0.35, 0.55), win_h * rng.uniform(0.3, 0.45), 30, 26, 12)]
        fx, fy = targets[0][1], targets[0][2]
        for tries in range(400):
            if len(targets) >= 8:
                break
            tx, ty = rng.uniform(0.05, 0.95) * win_w, rng.uniform(0.1, 0.8) * win_h
            if abs(tx - fx) < 260 and abs(ty - fy) < 220 and tries < 200:
                continue  # keep the little splats off his face (gives up on a tiny window)
            cols = rng.randint(8, 13)
            targets.append((False, tx, ty, cols, cols, rng.choice((6, 8, 10))))
        for i, (face, tx, ty, cols, rows, cell) in enumerate(targets):
            # A blob with cut corners: a wide and a tall bar of rim, each with goo inside.
            parts = [tkinter.Frame(self, bg=dark, borderwidth=0, highlightthickness=0) for _ in range(2)]
            parts += [tkinter.Frame(self, bg=goo, borderwidth=0, highlightthickness=0) for _ in range(2)]
            bits.append({"face": face, "from": (sx, sy), "to": (tx, ty), "cols": cols, "rows": rows,
                         "cell": cell, "parts": parts, "delay": 4 if face else rng.randint(0, 3),  # face lands last, on top
                         "arc": rng.uniform(40, 140)})
        self._splat = {"bits": bits, "pieces": [], "t": 0, "landed": None, "rng": rng}
        self._splat_after = self.after(30, self._splat_tick)

    def _pal_revive(self):
        pal = getattr(self, "goo_pal", None)
        if pal is not None:
            pal.revive()

    def _splat_land(self, bit):
        """A chunk hits the screen: swap it for a splat centred where it hit."""
        sp = self._splat
        for part in bit["parts"]:
            part.destroy()
        cols, rows, cell = bit["cols"], bit["rows"], bit["cell"]
        ox, oy = round(bit["to"][0] - cols * cell / 2), round(bit["to"][1] - rows * cell / 2)
        wipe = lambda _e=None: self._pal_unsplat(revive=True)
        for x, y, length, color in self._splat_shape(cols, rows, sp["rng"], face=bit["face"]):
            f = tkinter.Frame(self, bg=color, width=length * cell, height=cell,
                              borderwidth=0, highlightthickness=0, cursor="hand2")
            f.place(x=ox + x * cell, y=oy + y * cell)
            f.bind("<Button-1>", wipe)
            tkinter.Misc.tkraise(f)
            sp["pieces"].append([f, oy + y * cell])

    FLIGHT_TICKS = 11  # 30 ms each: about a third of a second from his puddle to your face

    def _splat_tick(self):
        sp = getattr(self, "_splat", None)
        if not sp:
            return
        sp["t"] += 1
        flying = False
        for bit in sp["bits"]:
            if bit.get("done"):
                continue
            k = sp["t"] - bit["delay"]
            if k <= 0:
                flying = True
                continue
            p = min(1.0, k / self.FLIGHT_TICKS)
            if p >= 1.0:
                bit["done"] = True
                self._splat_land(bit)
                continue
            flying = True
            # Coming at the screen: it starts as a speck and swells faster the closer it gets.
            full = max(bit["cols"], bit["rows"]) * bit["cell"] * 0.7
            size = max(4, round(full * (0.06 + 0.94 * p ** 2.2)))
            (fx, fy), (tx, ty) = bit["from"], bit["to"]
            x = fx + (tx - fx) * p
            y = fy + (ty - fy) * p - math.sin(p * math.pi) * bit["arc"]  # a little arc on the way
            rim, cut = max(1, size // 8), max(1, size // 5)
            x0, y0 = round(x - size / 2), round(y - size / 2)
            for part, inset in zip(bit["parts"], (0, 0, rim, rim)):
                wide = part in (bit["parts"][0], bit["parts"][2])
                cx, cy = (inset, cut + inset) if wide else (cut + inset, inset)
                part.place(x=x0 + cx, y=y0 + cy, width=max(1, size - 2 * cx), height=max(1, size - 2 * cy))
                tkinter.Misc.tkraise(part)
        if flying:
            self._splat_after = self.after(30, self._splat_tick)
            return
        # All landed: stick for 4.5 s, then slide down the window as one until it's all gone.
        sp["landed"] = (sp["landed"] or 0) + 1
        t = sp["landed"] - 45
        if t > 0:
            for piece in sp["pieces"]:
                piece[1] += min(40, t * 0.6)
                piece[0].place_configure(y=round(piece[1]))
            if all(piece[1] > self.winfo_height() for piece in sp["pieces"]):
                self._pal_unsplat(revive=True)  # face is off the screen: now he can come back
                return
        self._splat_after = self.after(100, self._splat_tick)

    def _pal_unsplat(self, revive=False):
        sp, self._splat = getattr(self, "_splat", None), None
        if revive and sp:
            self.after(1500, self._pal_revive)
        if getattr(self, "_splat_after", None):
            self.after_cancel(self._splat_after)
            self._splat_after = None
        for bit in (sp or {}).get("bits", ()):
            for part in bit["parts"]:
                part.destroy()
        for piece in (sp or {}).get("pieces", ()):
            piece[0].destroy()

    def _pal_context_lines(self):
        """Things he can mention about what's going on right now."""
        lines = []
        update = getattr(self, "_port_update", None)
        if update:
            lines.append(f"Psst. {update['port']} {update['version']} is out.")
        hour = datetime.now().hour
        if 1 <= hour < 5:
            lines.append("It's really late. One more mission?")
        elif 5 <= hour < 9:
            lines.append("Early gaming session? Respect.")
        return lines

    def _pal_setting_changed(self, title, value):
        """He has an opinion about the quick setting you just picked."""
        if getattr(self, "goo_pal", None) is not None and self._current_view == "🏠 Dashboard":
            self._pal_react(random.choice(self.PAL_SETTING_LINES[title]).format(v=value))

    def _pal_greet(self):
        """Says hello when Goop opens. Poked him a lot last time? He remembers."""
        if getattr(self, "goo_pal", None) is None or self.pal_says.cget("text"):
            return
        if getattr(self, "_pal_grudge", False):
            line = "Oh. It's you."
        else:
            hour = datetime.now().hour
            if 5 <= hour < 12:
                options = ("Morning!", "Good morning! Coffee first?")
            elif 12 <= hour < 18:
                options = ("Hey! Good to see you.", "Oh hi! Game time?")
            elif hour >= 18:
                options = ("Evening! Ready to play?", "Hey! Night session?")
            else:
                options = ("You're up late. Me too.",)
            line = random.choice(options)
            self.goo_pal.cheer()
        self._pal_quip_until = time.monotonic() + 8
        self.pal_says.configure(text=line)
        self.pal_says.hide_after(8000)

    def _play_backup(self):
        if hasattr(self, "backup_now_btn"):
            self.backup_saves_now()
            self.after(1500, self._refresh_dashboard_hero)

    def _play_todo(self, newest_backup, last_session, insights, shader_info, precompiling, setup_missing):
        todos = []

        if setup_missing:
            todos.append(("check", "Finish setup", "Check what's missing"))

        updates = getattr(self, "_goop_update_count", 0)
        if updates:
            release = getattr(self, "_goop_release", None)
            detail = f"Goop {release['version']} is out" if release else f"{updates} new change{'s' if updates != 1 else ''}"
            todos.append(("update", "Update Goop", f"{detail}, then Goop restarts"))

        port_update = getattr(self, "_port_update", None)
        if port_update:
            todos.append(("portupdate", f"Update {port_update['port']}", f"{port_update['version']} is out"))

        if precompiling:
            todos.append(("shaders", "Compiling shaders…", "The game starts right after"))
        elif shader_info.get("pending") and shader_info.get("replay") and IS_LINUX:
            n = len(shader_info["pending"])
            todos.append(("shaders", f"Precompile {n} new shaders", "Less stutter the first time you see a place"))

        for tone, title, detail in insights:  # only real problems; the rest is on Last session already
            if tone == "bad":
                todos.append(("tip", title, (detail[:70] + "…") if len(detail) > 70 else detail))
                break

        if last_session and (newest_backup is None or (last_session.get("ended_epoch") and newest_backup < last_session["ended_epoch"])):
            todos.append(("backup", "Back up your saves", "Your last session isn't backed up yet" if newest_backup else "No backups yet"))

        return todos[:4]

    def _play_shaders(self):
        info = getattr(self, "_shader_info", {}) or {}
        with self.operation_lock:
            busy = self.active_operation is not None
        if info.get("pending") and info.get("replay") and not busy:
            self.precompile_shaders()
        else:
            self.switch_view("🧰 Setup", "shaders")

    def _play_check(self):
        self.switch_view("🛠 Compatibility")
        self.run_compatibility_check()

    def _update_play_extras(self, running_game, ready, setup_missing, last_fps, total_seconds):
        """Statuses on the shortcut tiles and the buddy's mood (from _refresh_dashboard_hero)."""
        tiles = getattr(self, "_play_tiles", None)
        if not tiles:
            return
        # Runs every second on the Play page: only rescan backups when the folder changed.
        try:
            stamp = os.stat(self.SAVE_BACKUP_DIR).st_mtime_ns
        except OSError:
            stamp = None
        if getattr(self, "_backup_scan", (object(),))[0] != stamp:
            times = []
            for path in glob.glob(os.path.join(self.SAVE_BACKUP_DIR, "*.zip")) if stamp is not None else []:
                try:
                    times.append(os.path.getmtime(path))
                except OSError:
                    pass  # an old backup pruned while we looked
            self._backup_scan = (stamp, max(times, default=None))
        newest = self._backup_scan[1]
        items = [item for item in self.benchmark_history_items or [] if (item.get("game") or "gta") == "gta"]
        last = dict(items[0]) if items else None
        insights = []
        if last is not None:
            try:
                last["ended_epoch"] = datetime.fromisoformat(str(last.get("ended_at"))).timestamp()
            except ValueError:
                last["ended_epoch"] = None
            try:
                insights = self._compute_session_insights(items[0], self._previous_sessions_for(items[0]))
            except Exception:
                _note_error()
                insights = []
        todo = self._play_todo(newest, last, insights, getattr(self, "_shader_info", {}) or {},
                               getattr(self, "_precompiling", False), setup_missing)
        if todo != self._play_todo_key:  # only touch the widgets when the list changed
            self._play_todo_key = todo
            shown = set()
            for index, (key, title, detail) in enumerate(todo):
                tile, name, status = tiles[key]
                name.configure(text=title)
                status.configure(text=detail)
                tile.grid(row=1 + index, column=0)
                shown.add(key)
            for key, (tile, _name, _status) in tiles.items():
                if key not in shown:
                    tile.grid_remove()
            self._play_all_clear.grid(row=1, column=0, sticky="w") if not todo else self._play_all_clear.grid_remove()

        pal = getattr(self, "goo_pal", None)
        if pal is None:
            return
        rough = isinstance(last_fps, (int, float)) and last_fps < 30
        if running_game:
            mood, line = "happy", "Go go go!"
        elif getattr(self, "_precompiling", False):
            mood, line = "busy", "Mmm, cooking…"
        elif setup_missing:
            mood, line = "sleepy", "Zzz…"
        elif rough:
            mood, line = "sad", "*pat pat* rough one last time."
        elif ready:
            mood, line = "idle", ""  # quiet when nothing is going on
        else:
            mood, line = "idle", ""
        if mood == "idle" and getattr(self, "_dozing", False):
            mood, line = "sleepy", "Zzz…"
        elif mood != "idle":
            self._dozing = False
        pal.mood = mood
        pal.size = 0.94 + 0.06 * min(1.0, total_seconds / (20 * 3600))  # full size after about 20 hours
        if time.monotonic() >= self._pal_quip_until and line != self._pal_line:
            self._pal_line = line  # say each status once, then let the box go away
            self.pal_says.configure(text=line)
            self.pal_says.hide_after(8000)

    def _play_heading(self, parent, title, link_text, command):
        head = ctk.CTkFrame(parent, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", pady=(0, 6))
        head.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(head, text=title, text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkButton(head, text=link_text + "  →", width=10, height=26, fg_color="transparent", hover_color=HOVER_BG,
                      text_color=TEXT_FAINT, font=(UI_FONT, 12), command=command).grid(row=0, column=2, sticky="e")
        return head

    @staticmethod
    def _short_duration(seconds):
        """'1h 05m', '12m' or '40s' (friendlier than hh:mm:ss on the Play page)."""
        seconds = max(0, int(seconds or 0))
        hours, minutes = seconds // 3600, seconds % 3600 // 60
        if hours:
            return f"{hours}h {minutes:02d}m"
        return f"{minutes}m" if minutes else f"{seconds}s"

    @staticmethod
    def _friendly_date(started_at):
        """'Today 14:05', 'Yesterday', 'Dec 3' from an ISO timestamp string."""
        try:
            when = datetime.fromisoformat(str(started_at).replace("Z", "+00:00"))
            if when.tzinfo is not None:
                when = when.astimezone().replace(tzinfo=None)
        except ValueError:
            return str(started_at)[:10] or "—"
        days = (datetime.now().date() - when.date()).days
        if days == 0:
            return "Today " + when.strftime("%H:%M")
        if days == 1:
            return "Yesterday " + when.strftime("%H:%M")
        return f"{when:%b} {when.day}" + ("" if when.year == datetime.now().year else when.strftime(", %Y"))

    def _render_play_sessions(self, items):
        total = sum(self._safe_number(item.get("duration_seconds")) or 0 for item in items)
        # Short on purpose: the card can be narrow. Whole hours once past one hour.
        short = f"{int(total // 3600)}h" if total >= 3600 else self._short_duration(total)
        self.play_total_label.configure(text=f"{short} total" if total else "")
        key = tuple(item.get("path") for item in items)  # all of them: the trend compares with an older one
        if key == self._play_sessions_key:
            return
        self._play_sessions_key = key
        for widget in self.play_sessions_list.winfo_children():
            widget.destroy()
        if not items:
            ctk.CTkLabel(self.play_sessions_list, text="Nothing here yet. Each time you play, the session shows up here.",
                         text_color=TEXT_FAINT, font=(UI_FONT, 13), anchor="w").grid(row=0, column=0, columnspan=4, sticky="w", pady=9)
            return
        # The bar above already shows when, how long and the average, so this row says how it felt.
        for index, item in enumerate(items[:1]):
            num = lambda value: value if isinstance(value, (int, float)) else None
            fps, low = num(item.get("benchmark_fps_average")), num(item.get("one_percent_low_fps"))
            slow, temp = num(item.get("fps_below_30_pct")), num(item.get("max_gpu_temp_c"))
            before = next((num(other.get("benchmark_fps_average")) for other in items[1:]
                           if num(other.get("benchmark_fps_average")) is not None), None)
            if fps is not None and before is not None and abs(fps - before) >= 1:
                trend = (f"{fps - before:+.0f} FPS vs the time before", SUCCESS if fps > before else WARNING)
            elif fps is not None and before is not None:
                trend = ("Same as the time before", TEXT_MUTED)
            else:
                trend = ("", TEXT_MUTED)
            if fps is None and low is None:
                note = ctk.CTkLabel(self.play_sessions_list, text=f"No FPS numbers for it yet. Turn on {FRAME_RECORDER} under Quick settings → More → While you play to see dips and stutter.",
                                    text_color=TEXT_FAINT, font=(UI_FONT, 12), anchor="w", justify="left")
                note.grid(row=0, column=0, columnspan=4, sticky="w")
                # Wrap to the card's width (wraplength is in unscaled units, like the widget sizes).
                holder = self.play_sessions_list
                wrap = lambda _e=None, n=note: n.winfo_exists() and n.configure(
                    wraplength=max(120, int(holder.winfo_width() / n._get_widget_scaling()) - 8))
                holder.bind("<Configure>", wrap)
                self.after_idle(wrap)
                continue
            cells = (
                (f"Dips to {low:.0f} FPS" if low is not None else "Dips: —", TEXT, "w"),
                (f"Under 30 FPS {slow:.0f}% of the time" if slow is not None else "", TEXT_MUTED, "w"),
                (f"GPU peaked at {temp:.0f}°C" if temp is not None else "", TEXT_MUTED, "e"),
                trend[:1] + (trend[1], "e"),
            )
            for line, (text, color, _anchor) in enumerate(cell for cell in cells if cell[0]):
                ctk.CTkLabel(self.play_sessions_list, text=text, text_color=color, font=(UI_FONT, 13), anchor="w",
                             height=22).grid(row=line, column=0, columnspan=4, sticky="w")

    # ---------- Play page, right column: your GTA VI screenshots ----------
    PLAY_SHOTS = 4  # one large, all four in the strip under it
    SHOT_EXTENSIONS = (".png", ".jpg", ".jpeg", ".webp", ".bmp")

    def _build_play_overview(self, view):
        shots = self.play_shots_card = ctk.CTkFrame(view, fg_color=CARD_BG, corner_radius=14, border_width=1, border_color=CARD_BORDER)
        shots.grid(row=1, column=1, sticky="new", padx=(8, 0), pady=(4, 0))  # sized by its picture, so it stops above the slime buddy
        shots.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(shots, text="Screenshots", text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).grid(row=0, column=0, sticky="w", padx=14, pady=(10, 4))
        ctk.CTkButton(shots, text="Open folder  →", width=10, height=26, fg_color="transparent", hover_color=HOVER_BG,
                      text_color=TEXT_FAINT, font=(UI_FONT, 12), command=self._open_shots_folder).grid(row=0, column=1, sticky="e", padx=8, pady=(8, 4))
        # The big picture; a tkinter.Label so it can hold a PhotoImage (no PIL.ImageTk here).
        self.play_shot_big = tkinter.Label(shots, bg=INPUT_BG, fg=TEXT_FAINT, borderwidth=0, cursor="hand2",
                                           font=_pixel_font((UI_FONT, 12)), justify="center")
        self.play_shot_big.grid(row=1, column=0, columnspan=2, sticky="ew", padx=14)
        self.play_shot_big.bind("<Button-1>", lambda _e: self._open_featured_shot())
        self.play_shots_grid = ctk.CTkFrame(shots, fg_color="transparent", height=1)
        self.play_shots_grid.grid(row=2, column=0, columnspan=2, sticky="ew", padx=10, pady=(6, 12))
        self.play_shots_grid.grid_columnconfigure(tuple(range(self.PLAY_SHOTS)), weight=1, uniform="shots")
        shots.bind("<Configure>", lambda _e: self._shots_resized())
        self._shots_key = None
        self._shots_checked = 0.0
        self._shots_busy = False
        self._shots_resize_after = None
        self._shot_images = []
        self._shot_thumbs = []  # [(path, big PhotoImage, small PhotoImage, strip Label)]
        self._shot_featured = None

    def _shots_resized(self):
        if self._shots_resize_after:
            self.after_cancel(self._shots_resize_after)
        self._shots_resize_after = self.after(300, lambda: self._schedule_shots_scan(force=True))

    def _build_play_quick_settings(self):
        """Console, resolution and graphics preset next to Play, sharing the Launch settings' values."""
        card = getattr(self, "play_quick_card", None)
        if card is None or not hasattr(self, "graphics_preset_var"):
            return
        menus = (("Console", CONSOLE_OPTIONS, self.console_var, None),
                 ("Resolution", RESOLUTION_OPTIONS, self.res_var, None),
                 ("Graphics", list(GRAPHICS_PRESETS.keys()), self.graphics_preset_var,
                  lambda _value: (self._update_graphics_preset_hint(), self.save_config(),
                                  self._pal_setting_changed("Graphics", _value))))
        self.play_quick_menus = {}
        for index, (title, values, variable, command) in enumerate(menus):
            pad = (14 if index == 0 else 6, 14 if index == 2 else 6)
            ctk.CTkLabel(card, text=title, text_color=TEXT_FAINT, anchor="w", font=(UI_FONT, 11), height=16).grid(
                row=1, column=index, sticky="w", padx=pad)
            menu = ctk.CTkOptionMenu(card, values=values, variable=variable, fg_color=INPUT_BG, button_color=SURFACE_2,
                                     width=60, height=32,
                                     command=command or (lambda value, t=title: (self.save_config(), self._pal_setting_changed(t, value))))
            menu.grid(row=2, column=index, sticky="ew", padx=pad, pady=(2, 14))
            self.play_quick_menus[title] = menu
        card.grid_columnconfigure((0, 1, 2), weight=1, uniform="quick")
        ctk.CTkLabel(card, text="Quick settings", text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).grid(row=0, column=0, columnspan=2, sticky="w", padx=14, pady=(10, 4))
        ctk.CTkButton(card, text="More  →", width=10, height=26, fg_color="transparent", hover_color=HOVER_BG,
                      text_color=TEXT_FAINT, font=(UI_FONT, 12),
                      command=lambda: self.switch_view("🧰 Setup", section="launch")).grid(row=0, column=2, sticky="e", padx=8, pady=(8, 4))
        self._sync_play_quick_settings()

    def _sync_play_quick_settings(self):
        """Grey out what the selected port ignores, the same as on the Launch page."""
        menus = getattr(self, "play_quick_menus", None)
        if not menus:
            return
        menus["Resolution"].configure(state=self.res_menu.cget("state"))
        menus["Graphics"].configure(state="normal" if getattr(self, "_graphics_presets_supported", True) else "disabled")

    def _refresh_play_overview(self, items):
        if not hasattr(self, "play_shots_grid"):
            return
        self._play_session_spans = []
        for item in items or []:
            try:
                start = datetime.fromisoformat(str(item.get("started_at", "")).replace("Z", "+00:00")).timestamp()
            except ValueError:
                continue
            self._play_session_spans.append((start, start + float(item.get("duration_seconds") or 0) + 60))
        if time.monotonic() - self._shots_checked > 20:  # this runs every second; the folders rarely change
            self._schedule_shots_scan()

    def _shot_folders(self):
        """Where screenshots end up on Linux: the desktop's Screenshots folder and Steam's (F12)."""
        pictures = os.path.expanduser("~/Pictures")
        try:
            out = subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True, timeout=2).stdout.strip()
            pictures = out or pictures
        except (OSError, subprocess.SubprocessError):
            pass
        folders = [os.path.join(pictures, "Screenshots"), pictures]
        folders += glob.glob(os.path.expanduser("~/.local/share/Steam/userdata/*/760/remote/*/screenshots"))
        folders += glob.glob(os.path.expanduser("~/.steam/steam/userdata/*/760/remote/*/screenshots"))
        seen, result = set(), []
        for folder in folders:
            real = os.path.realpath(folder)
            if os.path.isdir(real) and real not in seen:
                seen.add(real)
                result.append(folder)
        return result

    def _open_shots_folder(self):
        folders = self._shot_folders()
        if folders:
            self._open_with_desktop(folders[0])
        else:
            self.log("No screenshots folder found yet. Take one with Print Screen (or F12 in Steam) first.")

    def _open_featured_shot(self):
        if self._shot_featured:
            self._open_with_desktop(self._shot_featured)

    def _schedule_shots_scan(self, force=False):
        if self._shots_busy or not self.play_shot_big.winfo_exists():
            return
        if force:
            self._shots_key = None
        self._shots_checked = time.monotonic()
        self._shots_busy = True
        spans = list(getattr(self, "_play_session_spans", []))
        width = max(160, self.play_shots_grid.winfo_width())
        big_w = width - 8
        small_w = max(60, int(width / self.PLAY_SHOTS) - 10)
        small_h = int(small_w * 9 / 16)
        # The big picture takes what's left of the window under the card's title and above the strip,
        # so the page never needs to scroll; never taller than 16:9.
        visible = getattr(self.views["🏠 Dashboard"], "_parent_canvas", self.content_area)
        top = self.play_shots_card.winfo_rooty() - visible.winfo_rooty()
        room = visible.winfo_height() - top - 40 - (small_h + 24) - 16
        if getattr(self, "_pal_spot", None) is not None:
            room -= self._pal_spot.winfo_reqheight() + 4  # leave the slime buddy his corner below the card
        if room < 120:
            # Short window: drop the thumbnail strip and give its space to the picture.
            room += small_h + 24
            small_h = 0
        big_h = max(80, min(int(big_w * 9 / 16), room))

        def worker():
            try:
                files = []
                for folder in self._shot_folders():
                    try:
                        names = os.listdir(folder)
                    except OSError:
                        continue
                    for name in names:
                        if name.lower().endswith(self.SHOT_EXTENSIONS):
                            path = os.path.join(folder, name)
                            try:
                                files.append((os.path.getmtime(path), path))
                            except OSError:
                                pass
                # Only GTA VI: screenshots taken while one of your game sessions was running.
                chosen = [entry for entry in sorted(set(files), reverse=True)
                          if any(start <= entry[0] <= end for start, end in spans)][:self.PLAY_SHOTS]
                key = (tuple(chosen), big_w, big_h)
                if key == self._shots_key:
                    return
                thumbs = []
                for _mtime, path in chosen:
                    big = self._shot_thumbnail(path, big_w, big_h)
                    small = self._shot_thumbnail(path, small_w, small_h) if small_h else None  # no strip: no thumbnails
                    if big and (small or not small_h):
                        thumbs.append((path, big, small))
                self._ui_call(lambda: self._render_shots(key, thumbs, big_w, big_h, small_h))
            finally:
                self._shots_busy = False

        threading.Thread(target=worker, daemon=True).start()

    @staticmethod
    def _shot_thumbnail(path, width, height):
        """A 16:9 center-cropped PNG thumbnail as base64 (Tk shows PNG itself; PIL.ImageTk is missing here)."""
        if Image is None:
            return None
        try:
            with Image.open(path) as image:
                image = image.convert("RGB")
                ratio = max(width / image.width, height / image.height)
                image = image.resize((max(1, round(image.width * ratio)), max(1, round(image.height * ratio))), Image.LANCZOS)
                left, top = (image.width - width) // 2, (image.height - height) // 2
                image = image.crop((left, top, left + width, top + height))
                buffer = io.BytesIO()
                image.save(buffer, format="PNG")
                return base64.b64encode(buffer.getvalue())
        except Exception:
            _note_error()
            return None

    def _render_shots(self, key, thumbs, big_w, big_h, small_h):
        self._shots_key = key
        self.play_shot_big.configure(image="")  # let go of the old picture before it's freed
        for widget in self.play_shots_grid.winfo_children():
            widget.destroy()
        self._shot_thumbs = []
        if small_h:
            self.play_shots_grid.grid()
            self.play_shot_big.grid_configure(pady=0)
        else:
            self.play_shots_grid.grid_remove()  # short window: just the big picture
            self.play_shot_big.grid_configure(pady=(0, 12))
        if not thumbs:
            self._shot_featured = None
            # An empty 16:9 box the size the picture would be, with how to fill it.
            blank = tkinter.PhotoImage(width=big_w, height=big_h + (small_h + 6 if small_h else 0))  # also fills the empty strip
            self._shot_images = [blank]
            self.play_shot_big.configure(
                image=blank, compound="center", cursor="arrow",
                text="Screenshots you take while playing GTA VI show up here.\n\nPress Print Screen in-game (or F12 with Steam).")
            return
        self.play_shot_big.configure(text="", cursor="hand2")
        for index, (path, big, small) in enumerate(thumbs):
            big_img = tkinter.PhotoImage(data=big)
            if not small:
                self._shot_thumbs.append((path, big_img, None, None))
                continue
            small_img = tkinter.PhotoImage(data=small)
            cell = tkinter.Label(self.play_shots_grid, image=small_img, bg=CARD_BG, borderwidth=0, cursor="hand2",
                                 highlightthickness=2, highlightbackground=CARD_BORDER)
            cell.grid(row=0, column=index, padx=4)
            cell.bind("<Button-1>", lambda _e, i=index: self._feature_shot(i))
            self._shot_thumbs.append((path, big_img, small_img, cell))
        self._feature_shot(0)

    def _feature_shot(self, index):
        """Show one screenshot large and ring its thumbnail."""
        if not 0 <= index < len(self._shot_thumbs):
            return
        path, big_img, _small, _cell = self._shot_thumbs[index]
        self._shot_featured = path
        self.play_shot_big.configure(image=big_img)
        for other, (_p, _b, _s, cell) in enumerate(self._shot_thumbs):
            if cell is not None:
                cell.configure(highlightbackground=ACCENT if other == index else CARD_BORDER)

    # ==================== SHADER PRE-COMPILER ====================
    # How it works (the same approach Steam uses on Linux):
    #  1. Goop gives GTA VI its own large, persistent shader cache (Mesa's default
    #     limit is 1 GB, which a game this size outgrows, so shaders get evicted
    #     and recompiled, which causes stutter).
    #  2. While you play, the Fossilize Vulkan layer records every pipeline the game
    #     builds (.foz files).
    #  3. Before the next launch, fossilize-replay compiles those recordings into
    #     the same cache, so the game finds them ready instead of compiling mid-game.
    SHADER_ROOT = os.path.join(DATA_ROOT, "shaders")
    SHADER_CACHE_DIR = os.path.join(SHADER_ROOT, "cache")
    SHADER_RECORDINGS_DIR = os.path.join(SHADER_ROOT, "recordings")
    SHADER_STATE_FILE = os.path.join(SHADER_ROOT, "state.json")
