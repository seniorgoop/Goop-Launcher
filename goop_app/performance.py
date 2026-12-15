"""The Performance page: session list, graph, meters and insights. Part of the GoopLauncher window class."""
import customtkinter as ctk
import json
import math
import os
import random
import re
import shutil
import statistics
import subprocess
import time
from datetime import datetime
import tkinter
from goop_app.metrics import Metrics
from tkinter import messagebox, Canvas
try:
    from PIL import Image
except ImportError:  # the banner falls back to a still picture
    Image = None
from goop_app.common import (
    GAME_BOOST,
    FRAME_RECORDER,
    ACCENT,
    BLACK,
    CARD_BG,
    CARD_BORDER,
    HOVER_BG,
    INPUT_BG,
    MONO_FONT,
    SURFACE_2,
    TEXT,
    TEXT_FAINT,
    TEXT_MUTED,
    UI_FONT,
    _blend,
    _pixel_font,
)
from goop_app.goo_pal import GooPal
from goop_app.goo import (
    ANIM_DT,
    GooCel,
)


class PerformancePage:
    PERF_PAL_BODY = 86  # px from the bottom of the buddy's canvas to the top of his head

    def _perf_color(self, rating):
        if rating == "smooth":
            return ACCENT
        if rating == "none":
            return TEXT_FAINT
        return self.PERF_RATING_COLORS[rating]

    def build_performance_view(self):
        view = ctk.CTkFrame(self.content_area, fg_color="transparent", corner_radius=0)
        self.views["📊 Performance"] = view
        view.grid_columnconfigure(1, weight=1)
        view.grid_rowconfigure(0, weight=1)

        # --- Left: session cards ---
        left = ctk.CTkFrame(view, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER, width=300)
        left.grid(row=0, column=0, sticky="nsw", padx=(0, 16))
        left.grid_propagate(False)
        left.grid_columnconfigure(0, weight=1)
        left.grid_rowconfigure(2, weight=1)
        ctk.CTkLabel(left, text="Sessions", text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=15, weight="bold")).grid(row=0, column=0, sticky="w", padx=18, pady=(14, 6))
        # How long you've played in all, quietly beside the heading.
        self.perf_total = ctk.CTkLabel(left, text="", anchor="e", text_color=TEXT_FAINT, font=(UI_FONT, 12))
        self.perf_total.grid(row=0, column=0, sticky="e", padx=18, pady=(14, 6))
        # Only show one game's sessions (shown once you've played more than one game).
        self._perf_game = None
        self.perf_game_menu = ctk.CTkOptionMenu(left, values=["All games"], height=30, font=(UI_FONT, 12),
                                                dynamic_resizing=False, command=self._on_perf_game_picked)
        self.perf_game_menu.grid(row=1, column=0, sticky="ew", padx=12, pady=(0, 8))
        self.perf_list = ctk.CTkScrollableFrame(left, fg_color="transparent", corner_radius=0)
        self.perf_list.grid(row=2, column=0, sticky="nsew", padx=(8, 4), pady=(0, 12))
        self.perf_list.grid_columnconfigure(0, weight=1)
        self._perf_cards = {}
        self._perf_cards_key = None
        # Which setting has run best across your sessions.
        self.perf_best = ctk.CTkLabel(left, text="", anchor="w", justify="left", wraplength=250, text_color=TEXT_MUTED,
                                      fg_color=INPUT_BG, corner_radius=12, font=(UI_FONT, 12))
        self.perf_best.grid(row=3, column=0, sticky="ew", padx=12, pady=(0, 14), ipadx=8, ipady=8)

        # --- Right: the picked session ---
        right = ctk.CTkFrame(view, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
        right.grid(row=0, column=1, sticky="nsew")
        right.grid_columnconfigure(0, weight=1)
        right.grid_rowconfigure(1, weight=1)
        head = ctk.CTkFrame(right, fg_color="transparent")
        head.grid(row=0, column=0, sticky="ew", padx=24, pady=(18, 10))
        head.grid_columnconfigure(1, weight=1)
        self.perf_title = ctk.CTkLabel(head, text="", anchor="w", font=ctk.CTkFont(family=UI_FONT, size=24, weight="bold"))
        self.perf_title.grid(row=0, column=0, sticky="w")
        self.perf_meta = ctk.CTkLabel(head, text="", anchor="w", text_color=TEXT_FAINT, font=(UI_FONT, 15))
        self.perf_meta.grid(row=1, column=0, columnspan=6, sticky="w", pady=(2, 0))  # own line: labels make it long
        self.perf_score = ctk.CTkLabel(head, text="", anchor="e", text_color=TEXT_FAINT,
                                       font=ctk.CTkFont(family=UI_FONT, size=17, weight="bold"))
        self.perf_score.grid(row=0, column=2, sticky="e")
        self.perf_delete_btn = ctk.CTkButton(head, text="Delete", width=70, height=28, fg_color="transparent", hover_color=HOVER_BG,
                                             border_width=1, border_color=CARD_BORDER, text_color=TEXT_FAINT, font=(UI_FONT, 12),
                                             command=self.delete_history_session)
        self.perf_delete_btn.grid(row=0, column=5, sticky="e", padx=(8, 0))
        self.perf_label_btn = ctk.CTkButton(head, text="Label", width=64, height=28, fg_color="transparent", hover_color=HOVER_BG,
                                            border_width=1, border_color=CARD_BORDER, text_color=TEXT_FAINT, font=(UI_FONT, 12),
                                            command=self.label_history_session)
        self.perf_label_btn.grid(row=0, column=4, sticky="e", padx=(8, 0))
        # A short text about this session, for asking for help or reporting a bug.
        self.perf_copy_btn = ctk.CTkButton(head, text="Copy", width=64, height=28, fg_color="transparent", hover_color=HOVER_BG,
                                           border_width=1, border_color=CARD_BORDER, text_color=TEXT_FAINT, font=(UI_FONT, 12),
                                           command=self.copy_session_summary)
        self.perf_copy_btn.grid(row=0, column=3, sticky="e", padx=(14, 0))
        # What changed since the session before: why one ran better or worse than the other.
        self.perf_changes = ctk.CTkLabel(head, text="", anchor="w", justify="left", text_color=TEXT_MUTED, font=(UI_FONT, 13))
        self.perf_changes.grid(row=2, column=0, columnspan=6, sticky="w", pady=(2, 0))
        head.bind("<Configure>", lambda e: self.perf_changes.configure(
            wraplength=max(200, int(e.width / self.perf_changes._get_widget_scaling()) - 10)), add="+")

        self.perf_graph = Canvas(right, bg=INPUT_BG, highlightthickness=0, borderwidth=0, height=260)
        self.perf_graph.grid(row=1, column=0, sticky="nsew", padx=24)
        self.perf_graph.bind("<Configure>", lambda _e: self._perf_draw_graph())
        self.perf_graph.bind("<Motion>", self._perf_graph_hover)
        self.perf_graph.bind("<Leave>", lambda _e: self.perf_graph.delete("hover"))

        bottom = ctk.CTkFrame(right, fg_color="transparent")
        bottom.grid(row=2, column=0, sticky="ew", padx=24, pady=(18, 18))
        bottom.grid_columnconfigure(0, weight=1)
        self.perf_meters = Canvas(bottom, bg=CARD_BG, highlightthickness=0, borderwidth=0, height=5 * 30)
        self.perf_meters.grid(row=0, column=0, sticky="sew", padx=(0, 24))
        self.perf_meters.bind("<Configure>", lambda _e: self._perf_draw_meters())

        goop = ctk.CTkFrame(bottom, fg_color="transparent", width=240)
        goop.grid(row=0, column=1, sticky="se")
        self.perf_say = ctk.CTkLabel(goop, text="", wraplength=210, justify="left", anchor="w", corner_radius=12,
                                     fg_color=SURFACE_2, text_color=TEXT, font=(UI_FONT, 14))
        self.perf_say.grid(row=0, column=0, sticky="e", ipadx=10, ipady=8)
        # The speech box's stepped pixel tail, pointing down at Goop.
        self._perf_tail = [tkinter.Frame(goop, width=12, height=6, bg=SURFACE_2, borderwidth=0),
                           tkinter.Frame(goop, width=6, height=6, bg=SURFACE_2, borderwidth=0)]
        self._perf_tail[0].grid(row=1, column=0, sticky="e", padx=(0, 60))
        self._perf_tail[1].grid(row=2, column=0, sticky="e", padx=(0, 60))
        self.perf_pal = None
        if Image is not None:
            self.perf_pal = GooPal(goop, CARD_BG, can_explode=False)  # he only explodes on Play
            self.perf_pal._tint = TEXT_FAINT
            self.perf_pal._perf_color = TEXT_FAINT
            self.perf_pal._cel = GooCel(TEXT_FAINT, BLACK)
            self.perf_pal._pool_cel = GooCel(_blend(TEXT_FAINT, BLACK, 0.35), BLACK)
            # He fills the whole corner; the speech box sits over his empty headroom, right above his head.
            self.perf_pal.grid(row=0, column=0, rowspan=4, sticky="se")
            goop.grid_rowconfigure(3, minsize=self.PERF_PAL_BODY)
            for w in (self.perf_say, *self._perf_tail):
                w.lift()
        self._perf_pal_after = None

        self._selected_history_path = None
        self._perf_selected_live = False
        self._perf_view = None  # what the right side shows: a dict built by _perf_session_view
        self._perf_live_tick = 0
        self.refresh_benchmark_history()

    # ----- data -----
    def _perf_rating(self, summary):
        num = self._safe_number
        avg = num(summary.get("benchmark_fps_average"))
        slow = num(summary.get("fps_below_30_pct")) or 0.0
        if avg is None:
            return "none"
        if avg >= 50 and slow < 5:
            return "smooth"
        if avg < 36 or slow >= 15:
            return "rough"
        return "okay"

    def _perf_session_view(self, summary, live=False):
        """Everything the right side needs for one session, worked out once."""
        session = summary.get("session") or {}
        num = self._safe_number
        fps = []
        for item in session.get("fps_samples") or []:
            if isinstance(item, dict) and num(item.get("fps")) is not None:
                fps.append((float(num(item.get("elapsed_seconds")) or 0.0), float(item["fps"])))
        hw = [item for item in (session.get("hardware_samples") or []) if isinstance(item, dict)]
        values = sorted(v for _t, v in fps)
        median = values[len(values) // 2] if values else 0.0
        hitch_line = max(20.0, median * 0.6)
        ident = session.get("hardware_identity") or summary.get("hardware_identity") or {}
        peak = lambda key: max((num(item.get(key)) for item in hw if num(item.get(key)) is not None), default=None)
        gib = 1024 ** 3
        vram_total = (num(ident.get("gpu_vram_bytes")) or 0) / gib or None
        ram_total = (num(ident.get("system_ram_bytes")) or 0) / gib or None
        vram = peak("vram_used_bytes")
        ram = peak("ram_used_bytes")
        launch = session.get("launch_configuration") or {}
        return {
            "summary": summary, "live": live, "rating": self._perf_rating(summary),
            "fps": fps, "hw": hw, "hitch_line": hitch_line,
            "hitches": sum(1 for _t, v in fps if v < hitch_line),
            "avg": num(summary.get("benchmark_fps_average")),
            "duration": num(summary.get("duration_seconds")) or (fps[-1][0] if fps else 0.0),
            "gpu": peak("gpu_percent"), "temp": peak("gpu_temp_c"), "cpu": peak("cpu_percent"),
            "vram": vram / gib if vram else None, "vram_total": vram_total,
            "ram": ram / gib if ram else None, "ram_total": ram_total,
            "setup": " ".join(str(part) for part in (launch.get("console"), launch.get("resolution")) if part),
        }

    # ----- left: session cards -----
    def _render_history_list(self):
        if not hasattr(self, "perf_list"):
            return
        items = self._perf_items()[:self.PERF_MAX_CARDS]
        live = self._live_session_summary()
        if live and getattr(self, "_perf_game", None) not in (None, self._session_game(live)):
            live = None
        key = (bool(live), tuple((item.get("path"), self._session_label(item)) for item in items))
        if key != self._perf_cards_key:
            self._perf_cards_key = key
            for widget in self.perf_list.winfo_children():
                widget.destroy()
            self._perf_cards = {}
            entries = ([("__live__", live)] if live else []) + [(item.get("path"), item) for item in items]
            if not entries:
                ctk.CTkLabel(self.perf_list, text="Nothing yet. Each time you play,\nthe session shows up here.",
                             text_color=TEXT_FAINT, justify="left", anchor="w", font=(UI_FONT, 13)).grid(row=0, column=0, sticky="w", padx=8, pady=8)
            for row, (path, summary) in enumerate(entries):
                self._perf_cards[path] = self._perf_build_card(row, path, summary)
        for path, (card, stripe, number, color) in self._perf_cards.items():
            picked = (path == "__live__") if getattr(self, "_perf_selected_live", False) else (path == self._selected_history_path)
            card.configure(fg_color=SURFACE_2 if picked else INPUT_BG, border_color=color if picked else INPUT_BG)

    def _perf_build_card(self, row, path, summary):
        is_live = path == "__live__"
        rating = self._perf_rating(summary)
        color = self._perf_color(rating)
        card = ctk.CTkFrame(self.perf_list, fg_color=INPUT_BG, corner_radius=14, border_width=2, border_color=INPUT_BG, cursor="hand2")
        card.grid(row=row, column=0, sticky="ew", pady=(0, 8))
        card.grid_columnconfigure(1, weight=1)
        stripe = tkinter.Frame(card, width=8, bg=color, borderwidth=0, cursor="hand2")
        stripe.grid(row=0, column=0, rowspan=2, sticky="ns", padx=(4, 0), pady=6)
        when = "Playing now" if is_live else self._friendly_date(summary.get("started_at", ""))
        sub = f"{summary.get('port', 'GTA VI')} · {self._short_duration(summary.get('duration_seconds'))}"
        label = self._session_label(summary)
        if label and not is_live:
            sub = f"“{label}” · {self._short_duration(summary.get('duration_seconds'))}"
        avg = self._safe_number(summary.get("benchmark_fps_average"))
        day = ctk.CTkLabel(card, text=when, anchor="w", text_color=ACCENT if is_live else TEXT, height=20,
                           font=ctk.CTkFont(family=UI_FONT, size=15, weight="bold"))
        day.grid(row=0, column=1, sticky="sw", padx=12, pady=(8, 0))
        info = ctk.CTkLabel(card, text=sub, anchor="w", text_color=TEXT_FAINT, height=16, font=(UI_FONT, 12))
        info.grid(row=1, column=1, sticky="nw", padx=12, pady=(0, 8))
        number = ctk.CTkLabel(card, text=f"{avg:.0f}" if avg is not None else "—", text_color=color, height=26,
                              font=ctk.CTkFont(family=MONO_FONT, size=22, weight="bold"))
        number.grid(row=0, column=2, sticky="se", padx=(4, 14), pady=(6, 0))
        unit = ctk.CTkLabel(card, text="avg FPS", text_color=TEXT_FAINT, height=14, font=(UI_FONT, 10))
        unit.grid(row=1, column=2, sticky="ne", padx=(4, 14), pady=(0, 8))
        for widget in (card, stripe, day, info, number, unit):
            widget.bind("<Button-1>", lambda _e, p=path: self.select_history_session(None if p == "__live__" else p, live=p == "__live__"))
        return card, stripe, number, color

    def open_session_in_performance(self, game_id, path=None):
        """From a game page: show that game's sessions on the Performance page, with path (or the newest) picked."""
        self.switch_view("📊 Performance")
        self._perf_game = game_id
        self._update_history_views(select_newest=True)
        if path in self.benchmark_session_paths:
            self.select_history_session(path)

    def select_history_session(self, path, live=False):
        self._selected_history_path = path
        self._perf_selected_live = live
        self._render_history_list()
        self._perf_show_selected()

    def _perf_items(self):
        if getattr(self, '_perf_game', None) is None:
            return self.benchmark_history_items
        return [item for item in self.benchmark_history_items if self._session_game(item) == self._perf_game]

    def _perf_game_choices(self):
        choices = [('All games', None)]
        seen_ids = set()
        label_counts = {}
        for item in self.benchmark_history_items:
            game_id = self._session_game(item)
            if game_id in seen_ids:
                continue
            seen_ids.add(game_id)
            label = item.get('port')
            if not label:
                label = 'GTA VI' if game_id == 'gta' else 'Game'
            base_label = label
            count = label_counts.get(base_label, 0)
            if count:
                label = f"{base_label} ({count + 1})"
            label_counts[base_label] = count + 1
            choices.append((label, game_id))
        return choices

    def _on_perf_game_picked(self, label):
        choices = self._perf_game_choices()
        found = False
        for lbl, gid in choices:
            if lbl == label:
                self._perf_game = gid
                found = True
                break
        if not found:
            self._perf_game = None
        self._update_history_views(select_newest=True)

    def _update_history_views(self, select_newest=False):
        if not hasattr(self, "perf_list"):
            return
        self.perf_total.configure(text=self._play_time_text())
        choices = self._perf_game_choices()
        ids = [gid for _, gid in choices]
        if self._perf_game not in ids:
            self._perf_game = None
        labels = [lbl for lbl, _ in choices]
        self.perf_game_menu.configure(values=labels)
        current_label = next((lbl for lbl, gid in choices if gid == self._perf_game), 'All games')
        self.perf_game_menu.set(current_label)
        if len(choices) < 3:
            self.perf_game_menu.grid_remove()
        else:
            self.perf_game_menu.grid()
        items = self._perf_items()
        best = self._best_settings_text(items)
        self.perf_best.configure(text=best)
        self.perf_best.grid() if best else self.perf_best.grid_remove()
        paths = [item.get("path") for item in items]
        if select_newest or self._selected_history_path not in paths:
            self._selected_history_path = paths[0] if paths else None
            self._perf_selected_live = False
        self._render_history_list()
        self._perf_show_selected()

    def _update_insights_panel(self, force=False):
        """Kept for the live refresh: redraw the picked session (the live one updates as you play)."""
        if hasattr(self, "perf_list"):
            self._render_history_list()
            if getattr(self, "_perf_selected_live", False):
                self._perf_show_selected()

    # ----- right: the picked session -----
    def _perf_show_selected(self):
        live = self._live_session_summary() if getattr(self, "_perf_selected_live", False) else None
        summary = live or getattr(self, "benchmark_session_paths", {}).get(self._selected_history_path)
        if summary is None:
            self._perf_view = None
            self.perf_title.configure(text="No sessions yet", text_color=TEXT)
            self.perf_meta.configure(text="Play a game and Goop records how it ran.")
            self.perf_score.configure(text="")
        else:
            view = self._perf_view = self._perf_session_view(summary, live=live is not None)
            color = self._perf_color(view["rating"])
            self.perf_title.configure(text="Playing now" if view["live"] else self._friendly_date(summary.get("started_at", "")),
                                      text_color=color if view["rating"] != "none" else TEXT)
            label = "" if view["live"] else self._session_label(summary)
            meta = [f"“{label}”" if label else "", summary.get("port", "GTA VI"), self._short_duration(view["duration"]), view["setup"]]
            self.perf_meta.configure(text=" · ".join(part for part in meta if part))
            if view["avg"] is not None:
                self.perf_score.configure(text=f"{view['avg']:.0f} avg FPS  ·  {view['hitches']} stutter{'s' if view['hitches'] != 1 else ''}", text_color=color)
            else:
                self.perf_score.configure(text="no FPS readings", text_color=TEXT_FAINT)
        saved = summary is not None and live is None
        for button in (self.perf_delete_btn, self.perf_label_btn):
            button.grid() if saved else button.grid_remove()  # nothing saved to change (empty, or the live run)
        self.perf_changes.configure(text=self._perf_changes_text(summary) if saved else "")
        self._perf_draw_graph()
        self._perf_draw_meters()
        self._perf_update_goop()

    @staticmethod
    def _session_label(summary):
        session = (summary or {}).get("session") or {}
        label = session.get("label") if isinstance(session, dict) else None
        return label.strip() if isinstance(label, str) else ""

    def label_history_session(self):
        """Give the picked session your own short note, like "tried FSR". Saved in its file."""
        path = self._selected_history_path
        summary = getattr(self, "benchmark_session_paths", {}).get(path)
        if not path or summary is None or getattr(self, "_perf_selected_live", False):
            return
        current = self._session_label(summary)
        text = self._ask_text("Label session", "A short note for this session, like “tried FSR”. Leave it empty to remove the label.", current)
        if text is None:
            return  # cancelled
        text = " ".join(text.split())[:40]
        try:
            with open(path, "r", encoding="utf-8") as handle:
                session = json.load(handle)
            if text:
                session["label"] = text
            else:
                session.pop("label", None)
            temp = path + ".tmp"
            with open(temp, "w", encoding="utf-8") as handle:
                json.dump(session, handle, indent=2)
            os.chmod(temp, 0o600)
            os.replace(temp, path)
        except (OSError, ValueError) as exc:
            self.log(f"❌ Could not save the label: {exc}")
            return
        self.refresh_benchmark_history()

    # Settings compared between two sessions, with friendly names.
    PERF_CHANGE_FIELDS = (
        ("launch_configuration", "console", "Console"),
        ("launch_configuration", "resolution", "Resolution"),
        ("launch_configuration", "proton", "Proton"),
        ("launch_configuration", "launch_mode", "Launch mode"),
        ("launch_configuration", "gamemode_requested", GAME_BOOST),
        ("launch_configuration", "mangohud_requested", FRAME_RECORDER),
        (None, "port", "Port"),
        (None, "port_version", "Port version"),
        ("hardware_identity", "gpu_model", "GPU"),
        ("hardware_identity", "gpu_driver", "GPU driver"),
        ("hardware_identity", "kernel", "Kernel"),
    )

    @staticmethod
    def _change_value(value):
        if isinstance(value, bool):
            return "on" if value else "off"
        if value in (None, ""):
            return "none"
        return re.sub(r"\s*\([A-Z0-9_]+\)$", "", str(value))  # "fsr (LARP_UPSCALER)" -> "fsr"

    def _session_changes(self, session, before):
        """Plain lines like "Proton 9 → 10" for what differs from the session before."""
        changes = []
        section = lambda data, name: (data.get(name) if name else data) or {}
        for group, key, title in self.PERF_CHANGE_FIELDS:
            old, new = section(before, group).get(key), section(session, group).get(key)
            if old != new and not (old is None and new is None):
                changes.append(f"{title} {self._change_value(old)} → {self._change_value(new)}")
        old_env = section(before, "launch_configuration").get("safe_environment") or {}
        new_env = section(session, "launch_configuration").get("safe_environment") or {}
        for name in sorted(set(old_env) | set(new_env)):
            if name not in old_env:
                changes.append(f"{name}={new_env[name]} added")
            elif name not in new_env:
                changes.append(f"{name} removed")
            elif old_env[name] != new_env[name]:
                changes.append(f"{name} {old_env[name]} → {new_env[name]}")
        old_game, new_game = section(before, "observed_game_settings"), section(session, "observed_game_settings")
        for name in sorted(set(old_game) | set(new_game)):
            if old_game.get(name) != new_game.get(name):
                title = name.replace("_", " ").capitalize()
                changes.append(f"{title} {self._change_value(old_game.get(name))} → {self._change_value(new_game.get(name))}")
        return changes

    def _play_time_text(self):
        """'12h 40m played · 23 sessions' over every kept session, or "" when there are none."""
        total, count = 0.0, 0
        for item in self._perf_items():
            duration = item.get("duration_seconds")
            if isinstance(duration, (int, float)) and not isinstance(duration, bool) and duration > 0 and not math.isnan(duration):
                total += duration
                count += 1
        if not count:
            return ""
        hours, minutes = int(total // 3600), int(total % 3600 // 60)
        played = f"{hours}h {minutes:02d}m" if hours else f"{minutes}m" if minutes else f"{int(total)}s"
        return f"{played} played · {count} session{'' if count == 1 else 's'}"

    @staticmethod
    def _session_game(item):
        """Which game a session was: "gta" (also every session from before the Library) or a Library game id."""
        return item.get("game") or "gta"

    def _same_game_before(self, items, index):
        """The newest session older than items[index] of the same game, or None."""
        game = self._session_game(items[index])
        return next((item for item in items[index + 1:] if self._session_game(item) == game), None)

    def _best_settings_text(self, items):
        """Compare average FPS between the values of each setting, and name the biggest difference.
        Only sessions of the game played last count: different games run differently anyway."""
        if items:
            items = [item for item in items if self._session_game(item) == self._session_game(items[0])]
        rated = [(item.get("session") or {}, self._safe_number(item.get("benchmark_fps_average"))) for item in items]
        rated = [(session, fps) for session, fps in rated if isinstance(session, dict) and fps]
        if not items:
            return ""
        if len(rated) < 3:
            return "Best settings: play a few sessions with different settings and Goop tells you which ran best."
        section = lambda data, name: (data.get(name) if name else data) or {}
        fields = [(group, key, title) for group, key, title in self.PERF_CHANGE_FIELDS if group != "hardware_identity"]
        game_keys = sorted({key for session, _fps in rated for key in section(session, "observed_game_settings")})
        fields += [("observed_game_settings", key, key.replace("_", " ").capitalize()) for key in game_keys]
        best, varied = None, False
        for group, key, title in fields:
            by_value = {}
            for session, fps in rated:
                value = section(session, group).get(key)
                if value is not None:
                    by_value.setdefault(self._change_value(value), []).append(fps)
            if len(by_value) < 2:
                continue
            varied = True
            means = sorted(((sum(v) / len(v), name, len(v)) for name, v in by_value.items()), reverse=True)
            (top, top_name, top_count), (low, low_name) = means[0], means[-1][:2]
            if top - low >= 3 and (best is None or top - low > best[0]):
                best = (top - low, title, top_name, top, low_name, top_count)
        if best is None:
            if not varied:
                return "Best settings: all your sessions used the same settings. Try a change and Goop compares them."
            return "Best settings: your settings changes haven't made a clear difference yet."
        gap, title, name, top, low_name, count = best
        return (f"Best settings so far: {title} {name} averaged {top:.0f} FPS, {gap:.0f} more than {low_name} "
                f"({count} session{'s' if count != 1 else ''}).")

    def _perf_changes_text(self, summary):
        items = getattr(self, "benchmark_history_items", [])
        index = next((i for i, item in enumerate(items) if item.get("path") == summary.get("path")), None)
        earlier = self._same_game_before(items, index) if index is not None else None
        if earlier is None:
            return ""  # the first session of this game has nothing to compare with
        session, before = summary.get("session") or {}, earlier.get("session") or {}
        if not isinstance(session, dict) or not isinstance(before, dict):
            return ""
        changes = self._session_changes(session, before)
        if not changes:
            return "Same settings as the session before."
        shown = changes[:5] + ([f"and {len(changes) - 5} more"] if len(changes) > 5 else [])
        return "Changed since the session before: " + " · ".join(shown)

    def delete_history_session(self):
        """Move the picked session to the Trash (or delete it) and drop it from the lists."""
        path = self._selected_history_path
        if not path or getattr(self, "_perf_selected_live", False) or not os.path.isfile(path):
            return
        summary = getattr(self, "benchmark_session_paths", {}).get(path) or {}
        when = self._friendly_date(summary.get("started_at", ""))
        if not messagebox.askyesno("Delete session", f"Delete the session from {when}?\n\n"
                                   "It goes to your Trash, so you can still get it back."):
            return
        gio = shutil.which("gio")
        moved = bool(gio) and subprocess.run([gio, "trash", "--", path], capture_output=True).returncode == 0
        if not moved:
            if not messagebox.askyesno("Delete permanently?", "Goop couldn't move the session to the Trash.\n\n"
                                       "Delete it permanently instead? This can't be undone."):
                return
            try:
                os.remove(path)
            except OSError as exc:
                self.log(f"❌ Could not delete the session: {exc}")
                return
        self.log(f"🗑️ Deleted the session from {when}.")
        self._selected_history_path = None
        self.refresh_benchmark_history()

    # The graph: stacked pixel blocks per time slice, an FPS scale, minutes, the average and the worst dip.
    def _perf_draw_graph(self):
        canvas = getattr(self, "perf_graph", None)
        if canvas is None:
            return
        canvas.delete("all")
        width, height = canvas.winfo_width(), canvas.winfo_height()
        view = self._perf_view
        if width < 120 or height < 80:
            return
        font = _pixel_font((MONO_FONT, 11))
        if not view or len(view["fps"]) < 2:
            canvas.create_text(width / 2, height / 2, fill=TEXT_FAINT, font=_pixel_font((UI_FONT, 13)), justify="center",
                               text="No FPS readings for this session.\nShort sessions (under a minute or so) usually have none.")
            self._perf_cols = []
            return
        k = self.perf_title._get_widget_scaling()
        left, right, top, bottom = round(44 * k), width - round(10 * k), round(14 * k), height - round(26 * k)
        from tkinter import font as tkfont
        measure = tkfont.Font(root=self, font=font)
        tag_h = measure.metrics("linespace") + 4 * k
        fps = view["fps"]
        span = max(view["duration"], fps[-1][0], 1.0)
        peak = max(v for _t, v in fps)
        scale = 75 if peak <= 72 else (150 if peak <= 145 else (int(peak / 60) + 1) * 60)
        y_of = lambda v: bottom - (bottom - top) * min(v, scale) / scale
        for tick in [v for v in (0, 30, 60, 90, 120, 180, 240) if v <= scale]:
            y = round(y_of(tick))
            canvas.create_line(left, y, right, y, fill=_blend(INPUT_BG, TEXT_FAINT, 0.25), dash=() if tick == 0 else (3, 5))
            if tick:
                canvas.create_text(left - 8 * k, y, text=str(tick), anchor="e", fill=TEXT_FAINT, font=font)
        cols = max(12, min(90, int((right - left) // (14 * k))))
        col_w = (right - left) / cols
        buckets = [[] for _ in range(cols)]
        for t, v in fps:
            buckets[min(cols - 1, int(t / span * cols))].append(v)
        self._perf_cols = []
        warn_color = self.PERF_RATING_COLORS["rough"]
        last = None
        for index, bucket in enumerate(buckets):
            value = sum(bucket) / len(bucket) if bucket else last
            self._perf_cols.append((index, bucket))
            if value is None:
                continue
            last = value
            color = warn_color if value < 36 else ACCENT
            x0 = left + index * col_w + 1
            x1 = left + (index + 1) * col_w - 1
            step = max(5, round(6 * k))
            blocks = max(1, int((bottom - y_of(value)) // step))
            for b in range(blocks):
                shade = _blend(INPUT_BG, color, 0.3 + 0.7 * (b + 1) / blocks)
                y1 = bottom - b * step
                canvas.create_rectangle(x0, y1 - step + 1, x1, y1, fill=shade, outline="")
        if view["avg"] is not None:
            y = round(y_of(view["avg"]))
            canvas.create_line(left, y, right, y, fill=TEXT, width=2, dash=(8, 4))
            text = f"avg {view['avg']:.0f}"
            tag_w = measure.measure(text) + 12 * k
            canvas.create_rectangle(right - tag_w, y - 3 - tag_h, right, y - 3, fill=TEXT, outline="")
            canvas.create_text(right - tag_w / 2, y - 3 - tag_h / 2, text=text, fill=INPUT_BG, font=font)
        worst = min(((min(b), i) for i, b in enumerate(buckets) if b), default=None)
        if worst is not None:
            value, index = worst
            x = left + (index + 0.5) * col_w
            y = y_of(sum(buckets[index]) / len(buckets[index]))
            text = f"worst {value:.0f}"
            half = (measure.measure(text) + 12 * k) / 2
            x = min(max(x, left + half), right - half)
            canvas.create_rectangle(x - half, y - 6 * k - tag_h, x + half, y - 6 * k, fill=warn_color, outline="")
            canvas.create_text(x, y - 6 * k - tag_h / 2, text=text, fill=INPUT_BG, font=font)
        minutes = span / 60
        step = next((s for s in (1, 2, 5, 10, 15, 30, 60) if minutes / s <= 8), 120)
        for m in range(0, int(minutes) + 1, step):
            x = left + (right - left) * (m * 60) / span
            canvas.create_text(x, height - 12 * k, text=f"{m}m", fill=TEXT_FAINT, font=font, anchor="w" if m == 0 else "center")
        self._perf_geom = (left, right, top, bottom, col_w, span)

    def _perf_graph_hover(self, event):
        canvas = self.perf_graph
        canvas.delete("hover")
        view, cols = self._perf_view, getattr(self, "_perf_cols", None)
        if not view or not cols:
            return
        left, right, top, bottom, col_w, span = self._perf_geom
        if not left <= event.x <= right:
            return
        index = min(len(cols) - 1, int((event.x - left) / col_w))
        start = index * col_w / (right - left) * span
        end = (index + 1) * col_w / (right - left) * span
        # Detail for the minute around the pointer, so it reads like "minute 11".
        minute = int(((start + end) / 2) // 60)
        m0, m1 = minute * 60, minute * 60 + 60
        values = [v for t, v in view["fps"] if m0 <= t < m1]
        if not values:
            return
        num = self._safe_number
        hw = [item for item in view["hw"] if m0 <= (num(item.get("elapsed_seconds")) or -1) < m1]
        gpu = max((num(i.get("gpu_percent")) for i in hw if num(i.get("gpu_percent")) is not None), default=None)
        vram = max((num(i.get("vram_used_bytes")) for i in hw if num(i.get("vram_used_bytes")) is not None), default=None)
        hitches = sum(1 for v in values if v < view["hitch_line"])
        lines = [f"MINUTE {minute + 1}",
                 f"{min(values):.0f} to {max(values):.0f} FPS" if len(values) > 1 else f"{values[0]:.0f} FPS",
                 f"{hitches} stutter{'s' if hitches != 1 else ''}" + (f" · GPU {gpu:.0f}%" if gpu is not None else "")]
        if vram is not None:
            total = view["vram_total"]
            lines.append(f"video memory {vram / 1024 ** 3:.1f}" + (f" / {total:.0f} GB" if total else " GB"))
        x = event.x
        canvas.create_line(x, top, x, bottom, fill=TEXT, width=2, tags="hover")
        font = _pixel_font((UI_FONT, 11))
        k = self.perf_title._get_widget_scaling()
        line_h = 20 * k
        from tkinter import font as tkfont
        box_w = 24 * k + max(tkfont.Font(root=self, font=_pixel_font((UI_FONT, 11, "bold"))).measure(line) for line in lines)
        box_h = 16 * k + line_h * len(lines)
        bx = x + 14 if x + 14 + box_w < right else x - 14 - box_w
        by = top + 6
        canvas.create_rectangle(bx, by + 4, bx + box_w, by + box_h + 4, fill=_blend(INPUT_BG, "#000000", 0.4), outline="", tags="hover")
        canvas.create_rectangle(bx, by, bx + box_w, by + box_h, fill=TEXT, outline="", tags="hover")
        for i, line in enumerate(lines):
            canvas.create_text(bx + 12 * k, by + 8 * k + line_h * i, text=line, anchor="nw", fill=INPUT_BG,
                               font=_pixel_font((UI_FONT, 11, "bold")) if i == 0 else font, tags="hover")

    # What your PC was doing: Ports-style goo bars (pixel track, slime fill with light flecks).
    PERF_ICONS = {
        "gpu": ("........", "########", "#.####.#", "#.#..#.#", "#.####.#", "########", ".#.#.#..", "........"),
        "temp": ("...##...", "...##...", "...##...", "...##...", "..####..", ".######.", ".######.", "..####.."),
        "vram": ("........", "########", "#.#.#.##", "########", "########", "#.#.#.##", ".#.#.#.#", "........"),
        "cpu": (".#.#.#..", "########", "#......#", "#.####.#", "#.####.#", "#......#", "########", ".#.#.#.."),
        "ram": ("........", "########", "#.##.###", "########", "#.#.#.##", "########", "..#..#..", "........"),
    }

    def _perf_draw_meters(self):
        canvas = getattr(self, "perf_meters", None)
        if canvas is None:
            return
        canvas.delete("all")
        self._perf_flow_rows = []  # filled bars whose goo flows (see _perf_flow_meters)
        width = canvas.winfo_width()
        view = self._perf_view
        if width < 200:
            return
        rows = []
        if view:
            v = view
            rows = [
                ("gpu", "Graphics card", v["gpu"], 100, f"{v['gpu']:.0f}%" if v["gpu"] is not None else "—", 95),
                ("temp", "GPU heat", v["temp"], 100, f"{v['temp']:.0f}°C" if v["temp"] is not None else "—", 85),
                ("vram", "Video memory", v["vram"], v["vram_total"],
                 (f"{v['vram']:.1f} / {v['vram_total']:.0f} GB" if v["vram_total"] else f"{v['vram']:.1f} GB") if v["vram"] is not None else "—", None),
                ("cpu", "Processor", v["cpu"], 100, f"{v['cpu']:.0f}%" if v["cpu"] is not None else "—", 95),
                ("ram", "System memory", v["ram"], v["ram_total"],
                 (f"{v['ram']:.0f} / {v['ram_total']:.0f} GB" if v["ram_total"] else f"{v['ram']:.0f} GB") if v["ram"] is not None else "—", None),
            ]
        hot = self.PERF_RATING_COLORS["rough"]
        from tkinter import font as tkfont
        label_font = _pixel_font((UI_FONT, 11))
        value_font = _pixel_font((MONO_FONT, 11))
        measure_label = tkfont.Font(root=self, font=label_font)
        measure_value = tkfont.Font(root=self, font=value_font)
        u = max(3, round(3 * self.perf_title._get_widget_scaling()))
        pitch = max(30, measure_label.metrics("linespace") + 4 * u)
        if int(canvas.cget("height")) != pitch * 5:
            canvas.configure(height=pitch * 5)
        icon_w = 8 * u + 2 * u
        bar_x = icon_w + max([measure_label.measure(r[1]) for r in rows] or [0]) + 4 * u
        value_w = measure_value.measure("00.0 / 00 GB") + 4 * u
        bar_w = max(60, width - bar_x - value_w) // u * u
        for i, (icon, label, value, total, text, limit) in enumerate(rows):
            y = i * pitch + (pitch - 7 * u) // 2 - 2
            fraction = (value / total) if (value is not None and total) else None
            maxed = fraction is not None and (fraction >= 0.95 if limit is None else value >= limit)
            color = hot if maxed else ACCENT
            mid = y + 2 + 7 * u / 2
            for r, line in enumerate(self.PERF_ICONS[icon]):
                for c, ch in enumerate(line):
                    if ch == "#":
                        top = mid - 4 * u + r * u
                        canvas.create_rectangle(c * u, top, c * u + u, top + u, fill=color, outline="")
            canvas.create_text(icon_w, mid, text=label, anchor="w", fill=TEXT_FAINT, font=label_font)
            # Track: a lighter rim around a dark well, 5 pixel rows tall.
            rim = _blend(SURFACE_2, TEXT_FAINT, 0.3)
            canvas.create_rectangle(bar_x, y + 2, bar_x + bar_w, y + 2 + 7 * u, fill=rim, outline="")
            canvas.create_rectangle(bar_x + u, y + 2 + u, bar_x + bar_w - u, y + 2 + 6 * u, fill=SURFACE_2, outline="")
            if fraction:
                fill_w = int((bar_w - 2 * u) * min(1.0, fraction)) // u * u
                canvas.create_rectangle(bar_x + u, y + 2 + u, bar_x + u + fill_w, y + 2 + 6 * u, fill=color, outline="")
                self._perf_flow_rows.append((bar_x + u, bar_x + u + fill_w, y + 2 + u, u,
                                             _blend(color, "#ffffff", 0.55), _blend(color, "#000000", 0.25)))
            canvas.create_text(bar_x + bar_w + 3 * u, mid, text=text, anchor="w", fill=color if maxed else TEXT, font=value_font)
        self._perf_flow_meters()

    def _perf_flow_meters(self, step=0):
        """Goo flowing through the filled meters, like the Ports score bars: light ripples
        run right along the top, bubbles rise and the front edge sloshes. Only the flecks
        are redrawn (they're tagged), never the bars."""
        canvas = getattr(self, "perf_meters", None)
        if canvas is None:
            return
        self._perf_flow_phase = phase = (getattr(self, "_perf_flow_phase", 0) + step) % 16
        canvas.delete("flow")
        for x0, x1, top, u, light, dark in getattr(self, "_perf_flow_rows", ()):
            cols = (x1 - x0) // u
            for c in range(cols):
                x = x0 + c * u
                k = (c - phase) % 8
                if k in (0, 1):  # ripple along the top
                    canvas.create_rectangle(x, top, x + u, top + u, fill=light, outline="", tags="flow")
                elif k == 4:
                    canvas.create_rectangle(x, top + u, x + u, top + 2 * u, fill=light, outline="", tags="flow")
                if (c * 7 + 3) % 11 == 0:  # a bubble rising through the goo
                    r = 4 - (phase // 2 + c) % 5
                    canvas.create_rectangle(x, top + r * u, x + u, top + r * u + u, fill=light, outline="", tags="flow")
            if cols > 1:  # the front edge sloshes
                x = x0 + (cols - 1) * u
                for r in range(5):
                    if (r + phase // 4) % 2 == 0:
                        canvas.create_rectangle(x, top + r * u, x + u, top + r * u + u, fill=dark, outline="", tags="flow")

    # Goop: colored by the rating, says something about it in his own (grumpy when it ran badly) way.
    PERF_LINES = {
        "smooth": ("Smooth one! {avg} FPS.", "{avg} FPS. I'm basically a genius.", "Butter. Goo butter. {avg} FPS."),
        "okay": ("Eh. {avg} FPS. Fine, I guess.", "Not bad. Not great. Very medium.", "{avg} FPS. I've seen worse. -_-"),
        "rough": ("Ugh. {avg} FPS. My goo hurts.", "That was rough. {avg} FPS. >:(", "{avg} FPS? Really? >:("),
        "none": ("No FPS numbers for this one. Play a bit longer and I'll grade it.",),
    }

    def _session_summary_text(self, view):
        """A few plain lines about one session: when, FPS, port, settings and PC."""
        summary = view["summary"]
        session = summary.get("session") if isinstance(summary.get("session"), dict) else {}
        launch = session.get("launch_configuration") if isinstance(session.get("launch_configuration"), dict) else {}
        pc = session.get("hardware_identity") or summary.get("hardware_identity") or {}
        num = self._safe_number
        joined = lambda parts: " · ".join(str(part) for part in parts if part)
        try:
            when = datetime.fromisoformat(str(summary.get("started_at"))).strftime("%b %d, %Y at %H:%M")
        except ValueError:
            when = summary.get("started_at")
        avg, low = view["avg"], num(summary.get("one_percent_low_fps"))
        hitches = view["hitches"]
        vram, ram = num(pc.get("gpu_vram_bytes")), num(pc.get("system_ram_bytes"))
        mode = launch.get("launch_mode")
        title = "GTA VI session" if self._session_game(summary) == "gta" else f"{summary.get('port') or 'Game'} session"
        lines = [
            (title, joined((when, self._short_duration(view["duration"]) if view["duration"] else None))),
            ("FPS", joined((f"avg {avg:.0f}" if avg is not None else None, f"1% low {low:.0f}" if low is not None else None,
                            f"{hitches} stutter{'' if hitches == 1 else 's'}" if view["fps"] else None))),
            ("Port", " ".join(str(part) for part in (session.get("port"), session.get("port_version")) if part)
                     if title == "GTA VI session" else None),
            ("Settings", joined((launch.get("console"), launch.get("resolution"), launch.get("graphics_preset"),
                                 f"Launch: {mode}" + (f" ({launch.get('proton')})" if mode == "UMU / Proton" and launch.get("proton") else "")
                                 if mode else None))),
            ("PC", joined((f"{pc.get('gpu_model')}" + (f" ({vram / 1024 ** 3:.0f} GB)" if vram else "") if pc.get("gpu_model") else None,
                           pc.get("cpu_model"), f"{ram / 1024 ** 3:.0f} GB RAM" if ram else None, pc.get("os_name")))),
        ]
        text = [f"{name} · {value}" if name == title else f"{name}: {value}" for name, value in lines if value]
        return "\n".join(text + ["Made with Goop Launcher"])

    def copy_session_summary(self):
        view = getattr(self, "_perf_view", None)
        if not view:
            return
        self.clipboard_clear()
        self.clipboard_append(self._session_summary_text(view))
        self.perf_copy_btn.configure(text="Copied")
        self.after(1500, lambda: self.perf_copy_btn.configure(text="Copy"))

    def _perf_compare_line(self, view):
        """After a settings change: how the FPS moved against the session before, in one short sentence."""
        if view["live"] or view["avg"] is None:
            return ""
        items = getattr(self, "benchmark_history_items", [])
        path = view["summary"].get("path")
        index = next((i for i, item in enumerate(items) if item.get("path") == path), None)
        before = self._same_game_before(items, index) if index is not None else None
        if before is None:
            return ""
        session, old = view["summary"].get("session") or {}, before.get("session") or {}
        if not isinstance(session, dict) or not isinstance(old, dict) or not self._session_changes(session, old):
            return ""  # same settings: nothing to credit or blame
        old_avg = self._safe_number(before.get("benchmark_fps_average"))
        if old_avg is None:
            return ""
        diff = view["avg"] - old_avg
        if abs(diff) < 1:
            return "The change didn't move your FPS."
        return f"{abs(diff):.0f} FPS {'more' if diff > 0 else 'less'} than before the change."

    def _perf_goop_line(self, view):
        rating = view["rating"]
        rng = random.Random(str(view["summary"].get("path") or view["summary"].get("started_at")))
        avg = f"{view['avg']:.0f}" if view["avg"] is not None else "?"
        parts = [rng.choice(self.PERF_LINES[rating]).format(avg=avg, hitches=view["hitches"])]
        if rating == "none":
            return parts[0]
        compare = self._perf_compare_line(view)
        if compare:
            parts.append(compare)
        vram_full = view["vram"] and view["vram_total"] and view["vram"] / view["vram_total"] >= 0.95
        gpu_maxed = view["gpu"] is not None and view["gpu"] >= 95
        cpu_busy = view["cpu"] is not None and view["cpu"] >= 90
        hot = view["temp"] is not None and view["temp"] >= 85
        if rating == "smooth":
            if vram_full:
                parts.append("Video memory got tight though.")
            elif hot:
                parts.append(f"Your GPU got toasty ({view['temp']:.0f}°C).")
            return " ".join(parts)
        if gpu_maxed and vram_full:
            parts.append("Graphics card maxed, video memory stuffed.")
        elif vram_full:
            parts.append("Video memory was stuffed.")
        elif gpu_maxed:
            parts.append("Your graphics card was maxed.")
        elif cpu_busy:
            parts.append("Your processor was busy. Something else running?")
        if gpu_maxed or vram_full:
            parts.append("Try a lower Graphics preset." + (" Or don't." if rating == "rough" else ""))
        elif hot:
            parts.append(f"And your GPU hit {view['temp']:.0f}°C.")
        return " ".join(parts)

    def _perf_update_goop(self):
        view = self._perf_view
        rating = view["rating"] if view else "none"
        color = self._perf_color(rating)
        tint = _blend(SURFACE_2, color, 0.16) if rating != "smooth" else SURFACE_2
        text = self._perf_goop_line(view) if view else "Go play something. I'll be here. Judging."
        self.perf_say.configure(text=text, fg_color=tint, text_color=_blend(TEXT, color, 0.25) if rating in ("okay", "rough") else TEXT)
        for piece in self._perf_tail:
            piece.configure(bg=tint)
        pal = self.perf_pal
        if pal is not None:
            if getattr(pal, "_perf_color", None) != color:
                pal._perf_color = color
                pal._tint = color
                pal._cel = GooCel(color, BLACK)
                pal._pool_cel = GooCel(_blend(color, BLACK, 0.35), BLACK)
                pal._shown_key = None  # his frames are cached by shape; repaint now in the new color
                pal.__dict__.pop("_frames", None)
            pal.mood = {"smooth": "idle", "okay": "busy", "rough": "sad"}.get(rating, "idle")
            self._perf_pal_tick()

    def _perf_pal_tick(self):
        """Animate Goop only while the Performance page is on screen."""
        if self._perf_pal_after is not None:
            return
        def tick():
            self._perf_pal_after = None
            if self.closing or self.perf_pal is None or not self._in_view("📊 Performance"):
                return
            self.perf_pal.step(ANIM_DT)
            self.perf_pal.render()
            self._perf_pal_after = self.after(self.HERO_FRAME_MS, tick)
        self._perf_pal_after = self.after(self.HERO_FRAME_MS, tick)

    # ---------- Performance insights ----------

    @staticmethod
    def _compute_session_insights(summary, previous=None, live=False):
        """Turn one session summary into plain-language insights.

        Returns a list of (tone, title, detail) with tone in good/info/warn/bad.
        Only measured values are used; anything missing simply produces no insight.
        """
        num = Metrics._safe_number
        previous = previous or []
        insights = []
        mango = summary.get("mangohud_summary") if isinstance(summary.get("mangohud_summary"), dict) else {}
        mango_ok = bool(mango.get("confidence_eligible")) and num(mango.get("fps_average")) is not None
        count = int(summary.get("fps_count") or 0)
        avg = num(summary.get("benchmark_fps_average"))
        if avg is None:
            avg = num(summary.get("fps_average"))
        median = num(summary.get("benchmark_fps_median"))
        if median is None:
            median = num(summary.get("fps_median"))
        environment = summary.get("safe_environment") if isinstance(summary.get("safe_environment"), dict) else {}
        try:
            cap = int(str(environment.get("LARP_FRAME_RATE") or "").strip())
            cap = cap if 1 <= cap <= 1000 else None
        except ValueError:
            cap = None
        gpu = num(summary.get("avg_gpu_percent"))
        enough_fps = avg is not None and (mango_ok or count >= 5)

        headline = None
        if not enough_fps:
            headline = ("info", "Collecting frame-rate data…" if live else "Not enough frame-rate data",
                        "FPS only appears when the port reports it or FPS recording is on (Settings → Playing), and the first warm-up seconds are skipped. "
                        + ("Keep playing for a few minutes." if live else "Play for a few minutes for FPS insights."))
        else:
            tone = "good" if avg >= 58 else "info" if avg >= 45 else "warn" if avg >= 30 else "bad"
            details = []
            if median is not None:
                details.append(f"median {median:.0f} FPS")
            below_30 = num(summary.get("fps_below_30_pct"))
            if below_30 is not None:
                details.append(f"below 30 FPS {below_30:.0f}% of the time" if below_30 >= 1 else "never dropped below 30 FPS")
            if mango_ok:
                details.append(f"measured per frame with {FRAME_RECORDER}")
            text = "; ".join(details)
            headline = (tone, f"Averaging {avg:.0f} FPS", (text[:1].upper() + text[1:] + ".") if text else "")

        others = []
        if enough_fps:
            capped = cap is not None and median is not None and median >= cap * 0.95
            if capped:
                if gpu is not None and gpu < 80:
                    others.append(("info", f"Capped at {cap} FPS",
                                   f"LARP_FRAME_RATE limits the game to {cap} FPS and the GPU averaged only {gpu:.0f}% busy, so there is headroom. Raise the cap in GTA VI settings → Launch if your display can show more."))
                else:
                    others.append(("info", f"Running at the {cap} FPS cap",
                                   "LARP_FRAME_RATE is holding the frame rate at its cap. The GPU is busy too, so raising the cap may not add much."))
            elif gpu is not None and gpu >= 90:
                others.append(("info" if avg >= 58 else "warn", "Your GPU is the limit",
                               f"The GPU averaged {gpu:.0f}% busy. A stronger FSR mode (for example Balanced → Performance) or a lower resolution is the most effective way to gain FPS."))
            elif gpu is not None and gpu <= 65 and avg < 55:
                others.append(("warn", "The GPU isn't being fully used",
                               f"The GPU averaged only {gpu:.0f}% busy while FPS stayed below 55. The limit is more likely the CPU, shader compilation or the port itself, so lowering graphics settings may help less than expected."))

            low = num(summary.get("one_percent_low_fps"))
            dip = num(summary.get("fps_dip_pct"))
            if low is not None and avg > 0:
                ratio = low / avg
                if ratio < 0.5:
                    others.append(("warn", "Noticeable stutter",
                                   f"Your 1% low was {low:.0f} FPS against a {avg:.0f} FPS average. Stutter like this is often shader compilation (it usually improves on later runs) or video memory running out."))
                elif ratio >= 0.7:
                    others.append(("good", "Smooth frame pacing", f"Your 1% low stayed at {low:.0f} FPS, close to the {avg:.0f} FPS average."))
            elif dip is not None and count >= 10:
                if dip >= 10:
                    others.append(("warn", "Frequent FPS dips",
                                   f"FPS fell below 80% of the median in {dip:.0f}% of reports."))
                elif dip <= 3:
                    others.append(("good", "Steady frame rate", f"FPS stayed within 20% of the median in {100 - dip:.0f}% of reports."))
            p95 = num(summary.get("mean_reported_p95_ms"))
            if low is None and p95 is not None and median:
                typical_ms = 1000.0 / median
                if p95 >= typical_ms * 1.6:
                    others.append(("warn", "Uneven frame pacing",
                                   f"The slowest 5% of frames averaged {p95:.1f} ms against a typical {typical_ms:.1f} ms, which can feel like stutter even at a good average FPS."))

        temp = num(summary.get("max_gpu_temp_c"))
        if temp is not None:
            if temp >= 90:
                others.append(("warn", "GPU running hot",
                               f"It peaked at {temp:.0f} °C. Sustained heat can make the GPU lower its clocks; check case airflow and fan curves."))
            else:
                others.append(("good", "GPU temperature is fine", f"It peaked at {temp:.0f} °C."))

        identity = summary.get("hardware_identity") if isinstance(summary.get("hardware_identity"), dict) else {}
        vram_used = num(summary.get("max_vram_gib"))
        vram_total_bytes = num(identity.get("gpu_vram_bytes"))
        if vram_used is not None and vram_total_bytes:
            vram_total = vram_total_bytes / (1024 ** 3)
            if vram_total > 0 and vram_used / vram_total >= 0.92:
                others.append(("warn", "Video memory nearly full",
                               f"The game used up to {vram_used:.1f} of {vram_total:.1f} GB. When VRAM runs out, textures stream from system RAM and cause stutter; try lower texture quality or resolution."))
        ram_used = num(summary.get("max_system_ram_gib"))
        ram_total_bytes = num(identity.get("system_ram_bytes"))
        if ram_used is not None and ram_total_bytes:
            ram_total = ram_total_bytes / (1024 ** 3)
            if ram_total > 0 and ram_used / ram_total >= 0.9:
                others.append(("warn", "System RAM nearly full",
                               f"Your PC used up to {ram_used:.1f} of {ram_total:.1f} GB. Close background apps (browsers, launchers) before playing."))

        baseline_values = [
            num(item.get("benchmark_fps_average")) for item in previous
            if num(item.get("benchmark_fps_average")) is not None
        ]
        if enough_fps and baseline_values:
            baseline = statistics.median(baseline_values)
            if baseline > 0:
                delta = (avg - baseline) / baseline * 100.0
                latest = previous[0]
                settings_changed = (
                    (latest.get("safe_environment") or {}) != environment
                    or str(latest.get("resolution")) != str(summary.get("resolution"))
                    or str(latest.get("port_version")) != str(summary.get("port_version"))
                )
                reason = (" Your settings or port version changed since then, which may explain it." if settings_changed
                          else " Different areas of the map and weather also change FPS.")
                sessions = f"your last {len(baseline_values)} session" + ("s" if len(baseline_values) != 1 else "")
                if delta >= 5:
                    others.append(("good", f"{delta:.0f}% faster than usual", f"Compared with {sessions} ({baseline:.0f} FPS median).{reason}"))
                elif delta <= -5:
                    others.append(("warn", f"{abs(delta):.0f}% slower than usual", f"Compared with {sessions} ({baseline:.0f} FPS median).{reason}"))
                else:
                    others.append(("info", "In line with your usual performance", f"Within 5% of {sessions} ({baseline:.0f} FPS median)."))

        rank = {"bad": 0, "warn": 1, "info": 2, "good": 3}
        others.sort(key=lambda item: rank[item[0]])
        if headline:
            insights.append(headline)
        insights.extend(others)
        return insights

    def _previous_sessions_for(self, summary):
        """Up to five earlier sessions with the same port and GPU, newest first."""
        started = str(summary.get("started_at") or "")
        gpu = str((summary.get("hardware_identity") or {}).get("gpu_model") or "").casefold()
        result = []
        for item in self.benchmark_history_items:
            if item is summary or item.get("path") == summary.get("path"):
                continue
            if str(item.get("started_at") or "") >= started or item.get("port") != summary.get("port"):
                continue
            if gpu and str((item.get("hardware_identity") or {}).get("gpu_model") or "").casefold() != gpu:
                continue
            if int(item.get("benchmark_fps_count") or item.get("fps_count") or 0) < 5:
                continue
            result.append(item)
            if len(result) == 5:
                break
        return result

    def _live_session_summary(self):
        """Summarize the running session so insights can update while you play."""
        with self.perf_lock:
            session = self.perf_session
            if not session or not session.get("active"):
                return None
            snapshot = dict(session)
            snapshot["fps_samples"] = list(session.get("fps_samples", []))
            snapshot["frame_stats_samples"] = list(session.get("frame_stats_samples", []))
            snapshot["hardware_samples"] = list(self.perf_history)
            snapshot["duration_seconds"] = max(0.0, time.monotonic() - session.get("started_monotonic", time.monotonic()))
        summary = self._summarize_benchmark_session(snapshot)
        summary["path"] = None
        summary["session"] = snapshot
        return summary
