"""The Ports page: PortWatch status and Proton versions. Part of the GoopLauncher window class."""
import customtkinter as ctk
import json
import math
import os
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
import webbrowser
from datetime import datetime
from goop_app.common import (
    ACCENT,
    ACCENT_HOVER,
    BLACK,
    CARD_BG,
    CARD_BORDER,
    DANGER,
    GOOP_VERSION,
    HOVER_BG,
    SUCCESS,
    SURFACE_2,
    TEXT,
    TEXT_FAINT,
    TEXT_MUTED,
    UI_FONT,
    WARNING,
    _blend,
    _natural_key,
)
from goop_app.system import OS_NAME


class PortsPage:
    # ==================== VIEW 4: PORT STATUS ====================
    def build_port_view(self):
        view = ctk.CTkFrame(self.content_area, fg_color="transparent")
        self.views["🌐 Port Status"] = view
        view.grid_columnconfigure(0, weight=1)
        view.grid_rowconfigure(1, weight=1)

        # Header with actions on the right (kept outside the scroll area, which is
        # cleared and redrawn on every fetch).
        header = ctk.CTkFrame(view, fg_color="transparent")
        # Right padding lines the buttons up with the scrolling pages (their scrollbar).
        header.grid(row=0, column=0, sticky="ew", padx=(0, 17), pady=(2, 16))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(
            header, text="GTA VI port status", font=ctk.CTkFont(family=UI_FONT, size=28, weight="bold"),
            text_color=TEXT, anchor="w"
        ).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(
            header, text="The GTA VI ports that are working well right now, ranked by PortWatch's community test score.",
            font=(UI_FONT, 13), text_color=TEXT_MUTED, anchor="w"
        ).grid(row=1, column=0, sticky="w", pady=(2, 0))
        actions = ctk.CTkFrame(header, fg_color="transparent")
        actions.grid(row=0, column=1, rowspan=2, sticky="e")
        ctk.CTkButton(
            actions, text="Open website", width=120, height=40, fg_color=SURFACE_2, text_color=TEXT,
            hover_color=HOVER_BG, font=(UI_FONT, 13, "bold"),
            command=lambda: webbrowser.open("https://portwatch-vi.xyz/")
        ).pack(side="left", padx=(0, 8))
        ctk.CTkButton(
            actions, text="↻  Refresh", width=150, height=40, fg_color=ACCENT, text_color=BLACK,
            hover_color=ACCENT_HOVER, font=(UI_FONT, 13, "bold"), command=self.fetch_portwatch_data
        ).pack(side="left")

        self._pw_filter_var = ctk.StringVar(value=f"Tested on {OS_NAME}")
        self._portwatch_data = None
        self.port_scroll = ctk.CTkScrollableFrame(view, fg_color="transparent", corner_radius=0)
        self.port_scroll.grid(row=1, column=0, sticky="nsew")
        self.port_scroll.grid_columnconfigure(0, weight=1)

        self.port_placeholder = ctk.CTkFrame(self.port_scroll, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
        self.port_placeholder.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(
            self.port_placeholder, text="No data loaded yet", text_color=TEXT,
            font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")
        ).pack(pady=(36, 4))
        ctk.CTkLabel(
            self.port_placeholder, text="Click Refresh to see which ports work best right now.",
            text_color=TEXT_MUTED, font=(UI_FONT, 13)
        ).pack(pady=(0, 36))

    # PortWatch publishes per-build Lab scores (0-100) that its own site uses as the
    # main progress bar. Goop shows only builds that are good and working right now.
    PORTWATCH_COMMUNITY_URL = "https://raw.githubusercontent.com/4lwayz/portwatch-vi/main/data/community.json"
    PORTWATCH_MIN_SCORE = 60          # Lower Lab scores are early or under-tested builds.
    PORTWATCH_MIN_WORKS_SHARE = 0.75  # At least 3 in 4 testers must say it works.
    PORTWATCH_MIN_LINUX_REPORTS = 5   # Before Goop shows a Linux FPS figure.

    @staticmethod
    def _pw_number(value):
        """Return a finite float, or None for missing/invalid PortWatch values."""
        if isinstance(value, bool) or value is None:
            return None
        try:
            number = float(value)
        except (TypeError, ValueError):
            return None
        return number if math.isfinite(number) else None

    @classmethod
    def _portwatch_good_builds(cls, data):
        """Return (good builds best-first, number of builds in active testing)."""
        builds = data.get("builds") if isinstance(data.get("builds"), dict) else {}
        num = cls._pw_number
        good, active = [], 0
        for build_id, build in builds.items():
            if not isinstance(build, dict) or build.get("status") != "testing":
                continue
            active += 1
            modes = build.get("modes") if isinstance(build.get("modes"), dict) else {}
            candidates = [(rt, mode) for rt, mode in modes.items() if isinstance(mode, dict)]
            if not candidates and isinstance(build.get("lab"), dict):
                candidates = [(build.get("rt", "off"), build)]
            best = None
            best_linux = None  # Best Linux result among this build's qualifying modes.
            for rt, mode in candidates:
                lab = mode.get("lab") if isinstance(mode.get("lab"), dict) else {}
                score = num(lab.get("score"))
                works = num(mode.get("worksShare"))
                if lab.get("playable") is not True or score is None or score < cls.PORTWATCH_MIN_SCORE:
                    continue
                if works is None or works < cls.PORTWATCH_MIN_WORKS_SHARE:
                    continue
                linux = (mode.get("byOs") or {}).get(OS_NAME) if isinstance(mode.get("byOs"), dict) else None
                linux = linux if isinstance(linux, dict) else {}
                linux_reports = int(num(linux.get("reports")) or 0)
                gta = mode.get("gta") if isinstance(mode.get("gta"), dict) else {}
                entry = {
                    "id": build_id,
                    "name": str(build.get("name") or build_id),
                    "repo": str(build.get("repo") or ""),
                    "rt": "on" if str(rt).lower() == "on" else "off",
                    "score": max(0.0, min(100.0, score)),
                    "works": works,
                    "crashes": num(mode.get("crashesPerHour")),
                    "fps": num(mode.get("fps")) if num(mode.get("fps")) is not None else num(gta.get("fps")),
                    "testers": int(num(mode.get("testers")) or 0),
                    "linux_reports": linux_reports,
                    "linux_fps": num(linux.get("fps")) if linux_reports >= cls.PORTWATCH_MIN_LINUX_REPORTS else None,
                }
                if best is None or (entry["score"], entry["works"]) > (best["score"], best["works"]):
                    best = entry
                if entry["linux_fps"] is not None and (best_linux is None or entry["linux_fps"] > best_linux[0]):
                    best_linux = (entry["linux_fps"], entry["linux_reports"], entry["rt"])
            if best:
                if best["linux_fps"] is None and best_linux:
                    best["linux_fps"], best["linux_reports"], best["linux_rt"] = best_linux
                good.append(best)
        good.sort(key=lambda item: (item["score"], item["works"], item["testers"]), reverse=True)
        return good, active

    def fetch_portwatch_data(self):
        if self._portwatch_fetching:
            return  # A double-click used to start two downloads racing to redraw the page.
        self._portwatch_fetching = True
        self.log("🔄 Fetching PortWatch results…")
        for widget in self.port_scroll.winfo_children():
            widget.destroy()
        loading = ctk.CTkFrame(self.port_scroll, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
        loading.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(loading, text="Loading the latest results from PortWatch…", text_color=TEXT_MUTED, font=(UI_FONT, 14)).pack(pady=40)

        def run_fetch():
            try:
                request = urllib.request.Request(
                    self.PORTWATCH_COMMUNITY_URL,
                    headers={"User-Agent": f"GoopLauncher/{GOOP_VERSION}", "Accept": "application/json"},
                )
                with urllib.request.urlopen(request, timeout=25) as response:
                    data = json.loads(response.read(8 * 1024 * 1024).decode("utf-8-sig"))
                if not isinstance(data, dict) or not isinstance(data.get("builds"), dict):
                    raise ValueError("PortWatch returned data in an unexpected format.")
                self._ui_call(lambda payload=data: self._finish_portwatch_fetch(lambda: self.render_portwatch_dashboard(payload)))
                self.log("✅ PortWatch results loaded.")
            except Exception as error:
                if isinstance(error, (urllib.error.URLError, TimeoutError, ConnectionError)) and not isinstance(error, urllib.error.HTTPError):
                    message = "Goop couldn't reach PortWatch. Check your internet connection, then click Refresh."
                elif isinstance(error, urllib.error.HTTPError):
                    message = f"PortWatch isn't answering right now (error {error.code}). Try again in a few minutes."
                elif isinstance(error, ValueError):
                    message = "PortWatch sent results Goop can't read. Try again later, or update Goop."
                else:
                    message = str(error)
                self._ui_call(lambda msg=message: self._finish_portwatch_fetch(lambda: self.show_portwatch_error(msg)))
                self.log(f"❌ PortWatch fetch error: {message}")

        threading.Thread(target=run_fetch, daemon=True).start()

    def _finish_portwatch_fetch(self, render):
        self._portwatch_fetching = False
        try:
            render()
        except Exception as exc:
            self.log(f"❌ Could not display PortWatch data: {exc}")

    def show_portwatch_error(self, err_msg):
        for widget in self.port_scroll.winfo_children():
            widget.destroy()
        card = ctk.CTkFrame(self.port_scroll, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
        card.grid(row=0, column=0, sticky="ew")
        ctk.CTkLabel(card, text="Couldn't load PortWatch", text_color=DANGER, font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).pack(pady=(30, 4))
        ctk.CTkLabel(card, text=err_msg, text_color=TEXT_MUTED, font=(UI_FONT, 12), wraplength=760).pack(pady=(0, 30))

    def render_portwatch_dashboard(self, data):
        self._portwatch_data = data
        for widget in self.port_scroll.winfo_children():
            widget.destroy()
        good, active = self._portwatch_good_builds(data)
        linux_only = self._pw_filter_var.get() == f"Tested on {OS_NAME}"
        shown = [item for item in good if item["linux_fps"] is not None] if linux_only else good

        bar = ctk.CTkFrame(self.port_scroll, fg_color="transparent")
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        bar.grid_columnconfigure(0, weight=1)
        updated = str(data.get("updated") or "")
        try:
            updated_text = datetime.fromisoformat(updated.replace("Z", "+00:00")).astimezone().strftime("%b %d, %H:%M")
        except ValueError:
            updated_text = updated or "unknown"
        ctk.CTkLabel(bar, text=f"{len(good)} working ports  ·  out of {active} in testing  ·  updated {updated_text}",
                     text_color=TEXT_MUTED, font=(UI_FONT, 13), anchor="w").grid(row=0, column=0, sticky="w")
        ctk.CTkSegmentedButton(
            bar, values=["Working ports", f"Tested on {OS_NAME}"], variable=self._pw_filter_var, height=32,
            fg_color=CARD_BG, selected_color=HOVER_BG, selected_hover_color=HOVER_BG,
            unselected_color=CARD_BG, unselected_hover_color=SURFACE_2, text_color=TEXT,
            font=ctk.CTkFont(family=UI_FONT, size=12, weight="bold"),
            command=lambda _value: self.render_portwatch_dashboard(self._portwatch_data),
        ).grid(row=0, column=1, sticky="e")

        if not shown:
            empty = ctk.CTkFrame(self.port_scroll, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
            empty.grid(row=1, column=0, sticky="ew")
            ctk.CTkLabel(empty, text="No ports match right now" if good else "No ports meet the bar right now", text_color=TEXT,
                         font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).pack(pady=(30, 4))
            ctk.CTkLabel(empty, text=f"None of the working ports have enough {OS_NAME} reports yet." if good else "Check back later; PortWatch updates as testers report in.",
                         text_color=TEXT_MUTED, font=(UI_FONT, 13)).pack(pady=(0, 30))
        for rank, item in enumerate(shown, start=1):
            card = ctk.CTkFrame(self.port_scroll, fg_color=CARD_BG, corner_radius=22, border_width=1, border_color=CARD_BORDER)
            card.grid(row=rank, column=0, sticky="ew", pady=(0, 12))
            card.grid_columnconfigure(1, weight=1)
            ctk.CTkLabel(card, text=f"#{rank}", width=46, text_color=ACCENT if rank <= 3 else TEXT_FAINT,
                         font=ctk.CTkFont(family=UI_FONT, size=20, weight="bold")).grid(row=0, column=0, rowspan=3, sticky="n", padx=(16, 4), pady=(16, 0))
            title_row = ctk.CTkFrame(card, fg_color="transparent")
            title_row.grid(row=0, column=1, sticky="ew", pady=(16, 0))
            ctk.CTkLabel(title_row, text=item["name"], text_color=TEXT, font=ctk.CTkFont(family=UI_FONT, size=16, weight="bold")).pack(side="left")
            chips = [("Ray tracing on" if item["rt"] == "on" else "Ray tracing off", TEXT_MUTED)]
            if item["linux_fps"] is not None:
                other_mode = item.get("linux_rt") and item["linux_rt"] != item["rt"]
                chips.append((f"{OS_NAME} · {item['linux_fps']:.0f} FPS" + (f" (RT {item['linux_rt']})" if other_mode else ""), SUCCESS))
            for text, color in chips:
                ctk.CTkLabel(title_row, text=f"  {text}  ", height=24, corner_radius=12, fg_color=SURFACE_2, text_color=color,
                             font=ctk.CTkFont(family=UI_FONT, size=11, weight="bold")).pack(side="left", padx=(10, 0))
            score_box = ctk.CTkFrame(card, fg_color="transparent")
            score_box.grid(row=0, column=2, rowspan=2, sticky="ne", padx=18, pady=(14, 0))
            ctk.CTkLabel(score_box, text=f"{item['score']:.0f}", text_color=TEXT, font=ctk.CTkFont(family=UI_FONT, size=26, weight="bold")).pack(side="left")
            ctk.CTkLabel(score_box, text=" / 100", text_color=TEXT_FAINT, font=(UI_FONT, 12)).pack(side="left", anchor="s", pady=(0, 5))
            progress = ctk.CTkProgressBar(card, height=12, corner_radius=5, fg_color=SURFACE_2,
                                          progress_color=ACCENT if item["score"] >= 80 else _blend(ACCENT, WARNING, 0.5))
            progress.grid(row=1, column=1, sticky="ew", pady=(10, 6))
            progress._goo_phase = 0  # slime flows through the score bar (driven by _ceiling_tick)
            progress.set(item["score"] / 100.0)
            self._flow_bars.append(progress)
            facts = [f"Works for {item['works'] * 100:.0f}% of testers"]
            if item["crashes"] is not None:
                facts.append(f"{item['crashes']:.1f} crashes / hour")
            if item["fps"] is not None:
                facts.append(f"{item['fps']:.0f} FPS on PortWatch's test PC")
            facts.append(f"{item['testers']:,} testers")
            ctk.CTkLabel(card, text="  ·  ".join(facts), text_color=TEXT_MUTED, font=(UI_FONT, 12), anchor="w").grid(row=2, column=1, sticky="w", pady=(0, 16))
            if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", item["repo"]):
                ctk.CTkButton(card, text="View on GitHub", width=120, height=32, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG,
                              command=lambda repo=item["repo"]: webbrowser.open(f"https://github.com/{repo}")).grid(row=2, column=2, sticky="e", padx=18, pady=(0, 16))
        reference = data.get("reference")
        ctk.CTkLabel(
            self.port_scroll,
            text=(f"Scores are PortWatch Lab results measured on {reference}. " if reference else "Scores are PortWatch Lab results. ")
            + f"Only builds that are playable, score {self.PORTWATCH_MIN_SCORE}+ and work for {self.PORTWATCH_MIN_WORKS_SHARE:.0%} of testers are shown.",
            text_color=TEXT_FAINT, font=(UI_FONT, 11), wraplength=860, justify="left", anchor="w",
        ).grid(row=len(shown) + 2, column=0, sticky="w", padx=4, pady=(4, 20))

    def detect_proton_versions(self):
        """Return installed Proton tool directories UMU can use."""
        home = os.path.expanduser("~")
        roots = [
            os.path.join(home, ".local/share/Steam/compatibilitytools.d"),
            os.path.join(home, ".steam/root/compatibilitytools.d"),
            os.path.join(home, ".steam/steam/compatibilitytools.d"),
            os.path.join(home, ".var/app/com.valvesoftware.Steam/.local/share/Steam/compatibilitytools.d"),
            os.path.join(home, ".local/share/Steam/steamapps/common"),
            "/usr/share/steam/compatibilitytools.d",
        ]
        found = []
        for root in roots:
            if not os.path.isdir(root):
                continue
            try:
                for name in sorted(os.listdir(root)):
                    path = os.path.join(root, name)
                    if not os.path.isdir(path):
                        continue
                    lower = name.lower()
                    looks_like_proton = "proton" in lower or lower.startswith("ge-")
                    if looks_like_proton and (os.path.isfile(os.path.join(path, "proton")) or os.path.isdir(os.path.join(path, "files"))):
                        if path not in found:
                            found.append(path)
            except OSError:
                continue
        # Newest first by version number ("Proton 9.0" before "Proton 8.0",
        # "GE-Proton10-1" before "GE-Proton9-27"), so the default pick is the newest.
        found.sort(key=lambda path: _natural_key(os.path.basename(path)), reverse=True)
        return found

    def refresh_proton_versions(self):
        """Rescan for Proton builds installed since Goop started."""
        current = self.proton_var.get()
        self.proton_options = ["UMU default"] + self.detect_proton_versions()
        self.proton_menu.configure(values=self.proton_options)
        if current not in self.proton_options:
            self.proton_var.set("UMU default")
        self.log(f"🔄 Found {len(self.proton_options) - 1} Proton installation(s).")
