"""The Setup/Settings rail, game detection and port/graphics settings. Part of the GoopLauncher window class."""
import customtkinter as ctk
import glob
import os
import re
import subprocess
import threading
import time
import tkinter
from tkinter import filedialog, messagebox
from goop_app.common import (
    _note_error,
    LAUNCH_MODES,
    ACCENT,
    ACCENT_HOVER,
    APP_ROOT,
    DATA_ROOT,
    BLACK,
    BORDER_COLOR,
    CARD_BG,
    CARD_BORDER,
    DANGER,
    DEFAULT_GRAPHICS_PRESET,
    GRAPHICS_PRESETS,
    HOVER_BG,
    INPUT_BG,
    LOG_DIR,
    PORTS_DIR,
    PRESETS,
    RESOLUTION_SIZES,
    SUCCESS,
    SURFACE_2,
    TEXT,
    TEXT_FAINT,
    TEXT_MUTED,
    UI_FONT,
    WARNING,
    _natural_key,
    _pixel_font,
    _rgb,
)
from goop_app.system import IS_WINDOWS, windows_game_search_roots
from goop_app.common import LARP_PRESET, TEST_CHANNEL
from goop_app.system import OS_NAME


class SetupPage:
    def build_setup_view(self):
        view = ctk.CTkFrame(self.content_area, fg_color="transparent", corner_radius=0)
        self.views["🧰 Setup"] = view
        self.setup_view = view
        view.grid_columnconfigure(1, weight=1)
        view.grid_rowconfigure(0, weight=1)

        # --- Left: a slim rail of section icons; names appear on hover ---
        rail = ctk.CTkFrame(view, width=72, fg_color=CARD_BG, corner_radius=18, border_width=1, border_color=CARD_BORDER)
        rail.grid(row=0, column=0, sticky="ns", padx=(0, 24), pady=(0, 6))
        rail.grid_propagate(False)
        rail.grid_columnconfigure(0, weight=1)
        self.setup_rail = rail
        self.setup_sections = {}
        self.setup_nav = {}
        self._setup_section = None
        self._setup_states = {}
        self._setup_tip = None
        self._setup_tip_after = None
        self._setup_tip_key = None
        self._setup_tip_frames = {}
        try:
            scale = ctk.ScalingTracker.get_window_scaling(self)
        except Exception:
            _note_error()
            scale = 1.0
        self._icon_zoom = 3 if scale >= 1.5 else 2
        self.setup_rail_seps = {}
        row, group = 0, None
        for key, group_name, title, caption in self.SETUP_SECTIONS:
            if key == "shaders" and IS_WINDOWS:
                continue  # Goop's shader tools are for Linux (Mesa / DXVK / Fossilize)
            if group_name == "GTA VI":
                continue  # GTA VI's own settings live on its own page (GTA VI settings)
            if group is not None and group_name != group:
                sep = ctk.CTkFrame(rail, height=2, width=28, corner_radius=1, fg_color=BORDER_COLOR)
                sep.grid(row=row, column=0, pady=8)
                self.setup_rail_seps[group_name] = sep
                row += 1
            group = group_name
            item = self._setup_nav_item(rail, key)
            item["frame"].grid(row=row, column=0, pady=(14 if row == 0 else 3, 3))
            self.setup_nav[key] = item
            row += 1

        # --- Right: the selected section ---
        host = ctk.CTkFrame(view, fg_color="transparent")
        host.grid(row=0, column=1, sticky="nsew")
        host.grid_rowconfigure(1, weight=1)
        host.grid_columnconfigure(0, weight=1)

        # One scroll area shared by every section (each CTkScrollableFrame builds its
        # own canvas and scrollbar, which made this page slow to create).
        self.setup_scroll = ctk.CTkScrollableFrame(host, fg_color="transparent", corner_radius=0)
        self.setup_scroll.grid(row=1, column=0, sticky="nsew")
        self.setup_scroll.grid_columnconfigure(0, weight=1)
        for key, _group, _title, _caption in self.SETUP_SECTIONS:
            if key in self.GTA_SETUP_KEYS:
                continue  # built by _build_gta_settings_view
            section = ctk.CTkFrame(self.setup_scroll, fg_color="transparent", corner_radius=0)
            section.grid_columnconfigure(0, weight=1)
            self.setup_sections[key] = section

        self._build_gta_settings_view()
        self._build_setup_game(self.setup_sections["game"])
        self._build_setup_port(self.setup_sections["port"])
        shaders = self.setup_sections["shaders"]
        self.section_header(shaders, "Shaders", "Games build shaders (small graphics programs) as you play, which causes stutter. Goop keeps and prepares them ahead of time. The defaults suit most people.")
        self._build_shader_card(shaders, 2)
        self.build_saves_view(self.setup_sections["saves"])
        self._build_setup_folders(self.setup_sections["folders"])
        self._build_setup_update(self.setup_sections["update"])
        self.build_compatibility_view(self.setup_sections["troubleshoot"])
        self.show_setup_section("playing")
        self.show_gta_section("game" if not self.setup_complete else "port")

    def _build_gta_settings_view(self):
        """Build GTA settings view."""
        view = ctk.CTkFrame(self.content_area, fg_color="transparent", corner_radius=0)
        self.views[self.GTA_SETTINGS_VIEW] = view
        view.grid_columnconfigure(0, weight=1)
        view.grid_rowconfigure(2, weight=1)

        # Row 0: top bar
        top = ctk.CTkFrame(view, fg_color="transparent", corner_radius=0)
        top.grid(row=0, column=0, sticky="ew", pady=(0, 12))
        top.grid_columnconfigure(1, weight=1)

        back_btn = ctk.CTkButton(
            top,
            text="‹  GTA VI",
            fg_color="transparent",
            text_color=TEXT_MUTED,
            hover_color=HOVER_BG,
            width=100,
            height=30,
            anchor="w",
            command=lambda: self.show_game_detail(self.GTA_ID),
        )
        back_btn.grid(row=0, column=0, sticky="w")

        title_lbl = ctk.CTkLabel(
            top,
            text="GTA VI settings",
            text_color=TEXT,
            anchor="w",
            font=ctk.CTkFont(family=UI_FONT, size=24, weight="bold"),
        )
        title_lbl.grid(row=0, column=1, sticky="w", padx=(12, 0))

        # Build tab titles and mapping
        tab_titles = []
        title_to_key = {}
        self._gta_tab_titles = {}
        for key, _, title, _ in self.SETUP_SECTIONS:
            if key in self.GTA_SETUP_KEYS:
                tab_titles.append(title)
                title_to_key[title] = key
                self._gta_tab_titles[key] = title

        self.gta_tabs = ctk.CTkSegmentedButton(
            top,
            values=tab_titles,
            font=(UI_FONT, 13, "bold"),
            height=36,
            selected_color=ACCENT,
            selected_hover_color=ACCENT_HOVER,
            text_color=TEXT,
            command=lambda title, t2k=title_to_key: self.show_gta_section(t2k[title]),
        )
        self.gta_tabs.grid(row=0, column=2, sticky="e")

        # Row 1: welcome card
        card = ctk.CTkFrame(
            view,
            fg_color=CARD_BG,
            corner_radius=22,
            border_width=1,
            border_color=SURFACE_2,
        )
        card.grid(row=1, column=0, sticky="ew", padx=(0, 17), pady=(0, 16))
        card.grid_columnconfigure(0, weight=1)
        self.setup_welcome = card

        header_lbl = ctk.CTkLabel(
            card,
            text="Set up GTA VI",
            text_color=TEXT,
            anchor="w",
            font=ctk.CTkFont(family=UI_FONT, size=17, weight="bold"),
        )
        header_lbl.grid(row=0, column=0, padx=18, pady=(14, 0), sticky="w")

        body_lbl = ctk.CTkLabel(
            card,
            text="Goop has already looked for GTA VI and a port. When Game and Port are both ready, you can play.",
            text_color=TEXT_MUTED,
            anchor="w",
            justify="left",
            wraplength=560,
            font=(UI_FONT, 12),
        )
        body_lbl.grid(row=1, column=0, padx=18, pady=(0, 14), sticky="w")

        self.finish_setup_btn = ctk.CTkButton(
            card,
            text="Skip for now",
            width=150,
            height=40,
            fg_color=SURFACE_2,
            text_color=TEXT,
            hover_color=HOVER_BG,
            font=(UI_FONT, 13, "bold"),
            command=self._finish_setup,
        )
        self.finish_setup_btn.grid(row=0, column=1, rowspan=2, padx=18, sticky="e")

        # Row 2: scrollable sections
        self.gta_scroll = ctk.CTkScrollableFrame(
            view,
            fg_color="transparent",
            corner_radius=0,
        )
        self.gta_scroll.grid(row=2, column=0, sticky="nsew")
        self.gta_scroll.grid_columnconfigure(0, weight=1)

        for key in self.GTA_SETUP_KEYS:
            section = ctk.CTkFrame(self.gta_scroll, fg_color="transparent", corner_radius=0)
            section.grid_columnconfigure(0, weight=1)
            self.setup_sections[key] = section

        self._gta_section = None

    def show_gta_section(self, key):
        """Show GTA section."""
        if key not in self.GTA_SETUP_KEYS:
            key = "game"
        changed = key != self._gta_section
        self._gta_section = key

        for k in self.GTA_SETUP_KEYS:
            section = self.setup_sections[k]
            if k == key:
                section.grid(row=0, column=0, sticky="nsew")
            else:
                section.grid_forget()

        self.gta_tabs.set(self._gta_tab_titles[key])

        if changed:
            try:
                self.gta_scroll._parent_canvas.yview_moveto(0)
            except Exception:
                _note_error()
        return key

    FOLDER_LABELS = ("GTA VI", "GTA VI port", "Game saves", "Save backups", "Mods", "GTA VI prefix",
                     "Shader cache", "Play sessions", "Logs", "Goop")
    if IS_WINDOWS:  # Wine prefixes and the shader cache are Linux things
        FOLDER_LABELS = tuple(label for label in FOLDER_LABELS if label not in ("GTA VI prefix", "Shader cache"))

    def _folder_targets(self):
        """(label, path) for every folder worth opening; paths come from current settings."""
        def entry_path(entry):
            raw = entry.get().strip()
            return os.path.abspath(os.path.expanduser(raw)) if raw else ""
        mods, _problem = self._mods_dirs()
        return tuple(target for target in (  # Same order as FOLDER_LABELS.
            ("GTA VI", entry_path(self.game_folder_entry)),
            ("GTA VI port", entry_path(self.path_entry)),
            ("Game saves", self._save_dir() or ""),
            ("Save backups", self.SAVE_BACKUP_DIR),
            ("Mods", mods or entry_path(self.mods_path_entry)),
            ("GTA VI prefix", entry_path(self.wineprefix_entry)),
            ("Shader cache", self.SHADER_ROOT),
            ("Play sessions", self._benchmark_history_directory()),
            ("Logs", LOG_DIR),
            ("Goop", DATA_ROOT),
        ) if target[0] in self.FOLDER_LABELS)

    def _build_setup_folders(self, view):
        self.section_header(view, "Folders", "Everything Goop uses, one click away.")
        card = self.create_card(view, None, 2)
        card.grid_columnconfigure(1, weight=1)
        self.folder_rows = []
        last = len(self.FOLDER_LABELS) - 1
        for index, label in enumerate(self.FOLDER_LABELS):
            top = 14 if index == 0 else 3
            bottom = 14 if index == last else 3
            ctk.CTkLabel(card, text=label, text_color=TEXT, anchor="w", width=110,
                         font=(UI_FONT, 13, "bold")).grid(row=index + 1, column=0, sticky="w", padx=(18, 8), pady=(top, bottom))
            path_label = ctk.CTkLabel(card, text="", text_color=TEXT_MUTED, anchor="w", font=(UI_FONT, 12))
            path_label.grid(row=index + 1, column=1, sticky="ew", pady=(top, bottom))
            button = ctk.CTkButton(card, text="Open", width=76, height=30, fg_color=SURFACE_2, text_color=TEXT,
                                   hover_color=HOVER_BG, font=(UI_FONT, 12, "bold"))
            button.grid(row=index + 1, column=2, padx=18, pady=(top, bottom))
            self.folder_rows.append((path_label, button))

    def _refresh_folder_rows(self):
        if not hasattr(self, "folder_rows"):
            return
        home = os.path.expanduser("~")
        for (label, path), (path_label, button) in zip(self._folder_targets(), self.folder_rows):
            exists = bool(path) and os.path.isdir(path)
            shown = ("~" + path[len(home):]) if path.startswith(home + os.sep) and not IS_WINDOWS else path
            if len(shown) > 70:
                shown = shown[:30] + "…" + shown[-39:]
            path_label.configure(text=shown if exists else (f"{shown} (not created yet)" if path else "Not set"),
                                 text_color=TEXT_MUTED if exists else TEXT_FAINT)
            button.configure(state="normal" if exists else "disabled",
                             command=(lambda p=path: self._open_with_desktop(p)))

    def _pixel_icon(self, key, color):
        """A rail icon as a Tk image, drawn from SETUP_ICONS (no image files or Pillow needed)."""
        pattern = self.SETUP_ICONS[key]
        image = tkinter.PhotoImage(width=len(pattern[0]), height=len(pattern))
        for y, line in enumerate(pattern):
            for x, char in enumerate(line):
                if char == "#":
                    image.put(color, (x, y))
        return image.zoom(self._icon_zoom)

    def _setup_nav_item(self, parent, key):
        """One rail button: pixel icon, active marker and status dot. Hover shows its name."""
        frame = ctk.CTkFrame(parent, width=50, height=50, fg_color="transparent", corner_radius=12)
        frame.grid_propagate(False)
        icons = {"idle": self._pixel_icon(key, TEXT_FAINT), "hover": self._pixel_icon(key, TEXT),
                 "active": self._pixel_icon(key, ACCENT)}
        icon = tkinter.Label(frame, image=icons["idle"], bg=CARD_BG, bd=0, highlightthickness=0)
        icon.place(relx=0.5, rely=0.5, anchor="center")
        bar = ctk.CTkFrame(parent, width=3, height=22, corner_radius=2, fg_color=ACCENT)
        dot = tkinter.Label(frame, text="", bg=CARD_BG, fg=TEXT_FAINT, bd=0, font=(UI_FONT, 7))
        dot.place(relx=1.0, x=-5, y=4, anchor="ne")
        item = {"frame": frame, "icon": icon, "icons": icons, "bar": bar, "dot": dot}

        def paint(state):
            bg = SURFACE_2 if state in ("active", "hover") else CARD_BG
            frame.configure(fg_color=bg if state != "idle" else "transparent")
            icon.configure(image=icons[state], bg=bg)
            dot.configure(bg=bg)

        item["paint"] = paint

        def on_enter(_event):
            if self._setup_section != key:
                paint("hover")
            self._show_setup_tip(key, frame)

        def on_leave(_event):
            # <Leave> also fires when moving onto the icon inside the button; ignore that.
            pointer = frame.winfo_containing(frame.winfo_pointerx(), frame.winfo_pointery())
            if pointer is not None and str(pointer).startswith(str(frame)):
                return
            if self._setup_section != key:
                paint("idle")
            self._hide_setup_tip()

        for widget in (frame, icon, dot):
            widget.bind("<Button-1>", lambda _event: self.switch_view("🧰 Setup", section=key))
            widget.bind("<Enter>", on_enter)
            widget.bind("<Leave>", on_leave)
            widget.configure(cursor="hand2")
        return item

    # ---------- Pixel-reveal hover labels for the Setup rail ----------
    def _bg_color_at(self, root_x, root_y):
        """The colour Goop paints at a screen point (the nearest non-transparent
        customtkinter widget there), so floating art can blend into it."""
        widget = self.winfo_containing(root_x, root_y)
        while widget is not None and widget is not self:
            if isinstance(widget, ctk.CTkBaseClass):
                try:
                    color = widget.cget("fg_color")
                except Exception:
                    _note_error()
                    color = None
                if isinstance(color, (list, tuple)):
                    color = color[-1]
                if isinstance(color, str) and color.startswith("#"):
                    return color
            widget = widget.master
        return BLACK

    def _setup_tip_images(self, key, backdrop=None):
        """Frames for the hover label: blocky first, then sharper, then crisp.
        `backdrop(width, height)` returns the colours behind its four corners
        (top-left, top-right, bottom-left, bottom-right) so the rounded slime shape
        blends in. Drawn with Pillow; returns None if Pillow can't render text."""
        frames = None
        try:
            import base64
            import io
            from PIL import Image, ImageDraw, ImageFont
            scale = self._icon_zoom / 2

            def font_file(bold):
                style = ":bold" if bold else ""
                return subprocess.run(["fc-match", "-f", "%{file}", f"{UI_FONT}{style}"], capture_output=True,
                                      text=True, timeout=3).stdout.strip()

            if not hasattr(self, "_tip_fonts"):
                self._tip_fonts = (ImageFont.truetype(font_file(True), round(14 * scale)),
                                   ImageFont.truetype(font_file(False), round(11 * scale)))
            title_font, caption_font = self._tip_fonts
            title = next(t for k, _g, t, _c in self.SETUP_SECTIONS if k == key)
            caption = next(c for k, _g, _t, c in self.SETUP_SECTIONS if k == key)
            pad = round(12 * scale)
            title_box = title_font.getbbox(title)
            caption_box = caption_font.getbbox(caption)
            pad_x = pad + round(8 * scale)  # clear of the blob's rounded ends
            width = max(title_box[2], caption_box[2]) + pad_x * 2
            gap = round(4 * scale)
            height = pad + title_box[3] + gap + caption_box[3] + pad - round(2 * scale)
            # A pixel-art box: notched corners and an accent bar; the text sits on top.
            samples = backdrop(width, height) if backdrop else ((BLACK,),)
            cache_key = (key, samples)
            if cache_key in self._setup_tip_frames:
                return self._setup_tip_frames[cache_key]
            grid = Image.new("RGBA", (len(samples[0]), len(samples)))
            grid.putdata([_rgb(color) for row in samples for color in row])
            img = grid.resize((width, height), Image.NEAREST)
            box = ImageDraw.Draw(img)
            notch = round(3 * scale)
            box.polygon([(notch, 0), (width - 1 - notch, 0), (width - 1, notch), (width - 1, height - 1 - notch),
                         (width - 1 - notch, height - 1), (notch, height - 1), (0, height - 1 - notch), (0, notch)],
                        fill=SURFACE_2, outline=BORDER_COLOR)
            box.rectangle([0, notch, round(2 * scale), height - 1 - notch], fill=ACCENT)
            draw = ImageDraw.Draw(img)
            draw.text((pad_x, pad - title_box[1] // 2), title, font=title_font, fill=TEXT)
            draw.text((pad_x, pad + title_box[3] + gap - caption_box[1] // 2), caption, font=caption_font, fill=TEXT_MUTED)
            frames = []
            for block in (10, 7, 5, 3, 2, 1):
                block = max(1, round(block * scale))
                small = img.resize((max(1, img.width // block), max(1, img.height // block)), Image.BOX) if block > 1 else img
                frame = small.resize(img.size, Image.NEAREST) if block > 1 else img
                buffer = io.BytesIO()
                frame.save(buffer, format="PNG")
                frames.append(tkinter.PhotoImage(data=base64.b64encode(buffer.getvalue()).decode("ascii"), format="png"))
            self._setup_tip_frames[cache_key] = frames
        except Exception:
            _note_error()
            frames = None
        return frames

    def _show_setup_tip(self, key, anchor):
        if self._setup_tip_key == key:
            return  # already showing (the pointer just moved onto the icon inside the button)
        self._hide_setup_tip()
        self._setup_tip_key = key
        view = self.setup_view
        view.update_idletasks()  # positions below need the finished layout
        if self._setup_tip is None:
            self._setup_tip = tkinter.Label(view, bd=0, highlightthickness=0, bg=BLACK, fg=TEXT,
                                            font=_pixel_font((UI_FONT, 12, "bold")), padx=10, pady=6)
        tip = self._setup_tip
        x = self.setup_rail.winfo_rootx() - view.winfo_rootx() + self.setup_rail.winfo_width() + 10
        y = anchor.winfo_rooty() - view.winfo_rooty() + anchor.winfo_height() // 2

        def backdrop(width, height):
            """Colours behind the label, sampled every few pixels (rows of colours)."""
            left, top = view.winfo_rootx() + x, view.winfo_rooty() + y - height // 2
            step = 4
            return tuple(tuple(self._bg_color_at(left + px, top + py) for px in range(step // 2, width, step))
                         for py in range(step // 2, height, step))

        frames = self._setup_tip_images(key, backdrop)
        if not frames:
            title = next(t for k, _g, t, _c in self.SETUP_SECTIONS if k == key)
            tip.configure(image="", text=title, bg=SURFACE_2)
            tip.place(x=x, y=y, anchor="w")
            tip.lift()
            return
        tip.configure(text="", image=frames[0], bg=BLACK)
        tip.place(x=x, y=y, anchor="w")
        tip.lift()

        def step(index):
            if index >= len(frames):
                self._setup_tip_after = None
                return
            tip.configure(image=frames[index])
            self._setup_tip_after = self.after(38, lambda: step(index + 1))

        self._setup_tip_after = self.after(38, lambda: step(1))

    def _hide_setup_tip(self):
        self._setup_tip_key = None
        if self._setup_tip_after is not None:
            self.after_cancel(self._setup_tip_after)
            self._setup_tip_after = None
        if self._setup_tip is not None:
            self._setup_tip.place_forget()

    def show_setup_section(self, key):
        if key not in self.setup_sections or key in self.GTA_SETUP_KEYS:
            key = "playing"  # GTA VI's sections are on the GTA VI settings page (show_gta_section)
        changed = key != self._setup_section
        self._setup_section = key
        if changed:
            self._hide_setup_tip()
            try:
                self.setup_scroll._parent_canvas.yview_moveto(0)  # start each section at the top
            except Exception:
                _note_error()
                pass
        for name, section in self.setup_sections.items():
            item = self.setup_nav.get(name)
            if item is None:  # built but not in the rail (Shaders on Windows)
                section.grid_remove()
                continue
            if name == key:
                section.grid(row=0, column=0, sticky="nsew")
                item["paint"]("active")
                item["bar"].place(in_=item["frame"], x=-10, rely=0.5, anchor="w")
            else:
                section.grid_forget()
                item["paint"]("idle")
                item["bar"].place_forget()
        if not changed:
            return
        if key == "saves" and hasattr(self, "saves_list"):
            self.refresh_saves()
        elif key == "troubleshoot" and hasattr(self, "diag_grid") and not self._diag_has_run:
            self.run_compatibility_check()
        elif key == "shaders" and hasattr(self, "shader_stats"):
            self.refresh_shader_status()
        elif key == "folders":
            self._refresh_folder_rows()

    def _set_setup_state(self, key, state):
        """Colour a rail status dot: ok, warn, bad or None (no dot)."""
        if self._setup_states.get(key) == state:
            return
        self._setup_states[key] = state
        if key in getattr(self, "setup_nav", {}):
            color = self.SETUP_DOT_COLORS.get(state)
            self.setup_nav[key]["dot"].configure(text="●" if color else "", fg=color or TEXT_FAINT)
        essentials_ok = self._setup_states.get("game") == "ok" and self._setup_states.get("port") == "ok"
        if hasattr(self, "finish_setup_btn"):
            self.finish_setup_btn.configure(
                text="Start playing  →" if essentials_ok else "Skip for now",
                fg_color=ACCENT if essentials_ok else SURFACE_2, hover_color=ACCENT_HOVER if essentials_ok else HOVER_BG,
                text_color=BLACK if essentials_ok else TEXT)

    def _apply_setup_mode(self):
        """Until GTA VI's setup is finished (or skipped), its settings page shows a welcome card."""
        if self.setup_complete:
            self.setup_welcome.grid_remove()
        else:
            self.setup_welcome.grid()

    @staticmethod
    def _preset_for_vram(vram_bytes):
        """A starting graphics preset for a graphics card with this much memory, or None when unknown."""
        if not vram_bytes or vram_bytes <= 0:
            return None
        gib = vram_bytes / 1024 ** 3
        return "Quality" if gib >= 11.5 else "Balanced" if gib >= 7.5 else "Performance"

    def _suggest_graphics_preset(self):
        """First run only: start from a preset that suits the graphics card, unless one was already picked."""
        def worker():
            try:
                gpu = self._read_gpu_metrics(blocking=True) or {}
            except Exception:
                _note_error()
                return
            vram = self._safe_number(gpu.get("vram_total"))
            preset = self._preset_for_vram(vram)

            def apply():
                if not preset or self.setup_complete or self.graphics_preset_var.get() != DEFAULT_GRAPHICS_PRESET:
                    return
                if preset != DEFAULT_GRAPHICS_PRESET:
                    self.graphics_preset_var.set(preset)
                    self._update_graphics_preset_hint()
                self.log(f"🎨 Picked the {preset} graphics preset for your graphics card ({vram / 1024 ** 3:.0f} GB of video memory). "
                         "You can change it under GTA VI settings → Launch.")
            self._ui_call(apply)
        threading.Thread(target=worker, daemon=True).start()

    def _finish_setup(self, open_play=True):
        if not self.setup_complete:
            self.setup_complete = True
            self.save_config()
            self._apply_setup_mode()
            self.log("✅ Setup finished. Everything here stays available under Settings.")
        if open_play:
            self.switch_view("🏠 Dashboard")

    def section_header(self, view, title, subtitle, row=0):
        """Title, description and a right-aligned actions frame for a Setup section."""
        header = ctk.CTkFrame(view, fg_color="transparent")
        header.grid(row=row, column=0, sticky="ew", pady=(2, 18))
        header.grid_columnconfigure(0, weight=1)
        ctk.CTkLabel(header, text=title, text_color=TEXT, anchor="w",
                     font=ctk.CTkFont(family=UI_FONT, size=24, weight="bold")).grid(row=0, column=0, sticky="w")
        ctk.CTkLabel(header, text=subtitle, text_color=TEXT_MUTED, anchor="w", justify="left", wraplength=640,
                     font=(UI_FONT, 13)).grid(row=1, column=0, sticky="w", pady=(3, 0))
        # Tiny until buttons are added (an empty CTkFrame is 200px tall).
        actions = ctk.CTkFrame(header, fg_color="transparent", width=1, height=1)
        actions.grid(row=0, column=1, rowspan=2, sticky="e", padx=(16, 0))
        return actions

    def _build_setup_game(self, view):
        actions = self.section_header(view, "Game", "Where GTA VI is installed. Goop finds it automatically; use Browse only if it was missed.")
        self.find_game_btn = ctk.CTkButton(actions, text="Find automatically", width=150, height=40, fg_color=ACCENT, text_color=BLACK,
                                           hover_color=ACCENT_HOVER, font=(UI_FONT, 13, "bold"), command=lambda: self.find_game_install(auto=False))
        self.find_game_btn.pack(side="left")

        card1 = self.create_card(view, None, 2)
        card1.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(card1, text="Game folder", text_color=TEXT_MUTED).grid(row=1, column=0, padx=(18, 12), pady=(18, 8), sticky="w")
        self.game_folder_entry = ctk.CTkEntry(card1, placeholder_text="Select your game folder…", fg_color=INPUT_BG, border_color=BORDER_COLOR, height=38)
        self.game_folder_entry.grid(row=1, column=1, padx=(0, 10), pady=(18, 8), sticky="ew")
        ctk.CTkButton(card1, text="Browse", width=96, height=38, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.browse_game_folder).grid(row=1, column=2, padx=(0, 18), pady=(18, 8), sticky="e")

        ctk.CTkLabel(card1, text="Game executable", text_color=TEXT_MUTED).grid(row=2, column=0, padx=(18, 12), pady=8, sticky="w")
        self.game_exe_entry = ctk.CTkEntry(card1, placeholder_text="Select game_scarlett_master.exe…", fg_color=INPUT_BG, border_color=BORDER_COLOR, height=38)
        self.game_exe_entry.grid(row=2, column=1, padx=(0, 10), pady=8, sticky="ew")
        ctk.CTkButton(card1, text="Browse", width=96, height=38, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.browse_game_exe).grid(row=2, column=2, padx=(0, 18), pady=8, sticky="e")

        self.game_status = ctk.CTkLabel(card1, text="Not selected yet", text_color=DANGER, font=(UI_FONT, 12), wraplength=640, justify="left")
        self.game_status.grid(row=3, column=0, columnspan=3, padx=18, pady=(2, 16), sticky="w")

    def _build_setup_port(self, view):
        actions = self.section_header(view, "Port", "A port is a community project that runs GTA VI on PC. Pick one and Goop installs it for you." if IS_WINDOWS else
                                     "GTA VI is a Windows game. A port is a community project that runs it on Linux. Pick one and Goop installs it for you.")
        self.auto_setup_btn = ctk.CTkButton(actions, text="Set up", width=130, height=40, fg_color=ACCENT, text_color=BLACK,
                                            font=(UI_FONT, 13, "bold"), hover_color=ACCENT_HOVER, command=self.auto_setup_selected_port)
        self.auto_setup_btn.pack(side="left")

        card2 = self.create_card(view, None, 2)
        card2.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(card2, text="Port", text_color=TEXT_MUTED).grid(row=1, column=0, padx=(18, 12), pady=(18, 8), sticky="w")
        self.preset_var = ctk.StringVar(value=LARP_PRESET)
        self.preset_menu = ctk.CTkOptionMenu(card2, values=list(PRESETS.keys()), variable=self.preset_var, command=self._on_port_picked, fg_color=INPUT_BG, button_color=SURFACE_2, height=38)
        self.preset_menu.grid(row=1, column=1, padx=(0, 18), pady=(18, 8), sticky="ew")

        self.release_channel_label = ctk.CTkLabel(card2, text="Release", text_color=TEXT_MUTED)
        self.release_channel_label.grid(row=2, column=0, padx=(18, 12), pady=8, sticky="w")
        self.release_channel_var = ctk.StringVar(value="Stable (recommended)")
        self.release_channel_menu = ctk.CTkOptionMenu(
            card2, values=["Stable (recommended)", TEST_CHANNEL],
            variable=self.release_channel_var, fg_color=INPUT_BG, button_color=SURFACE_2, height=38
        )
        self.release_channel_menu.grid(row=2, column=1, padx=(0, 18), pady=8, sticky="ew")

        self.custom_url_entry = ctk.CTkEntry(card2, placeholder_text="Paste a Git repository URL (https://…)", fg_color=INPUT_BG, border_color=BORDER_COLOR, height=38)
        self.custom_url_entry.grid(row=2, column=0, columnspan=2, padx=15, pady=8, sticky="ew")
        self.custom_url_entry.grid_remove()

        self.runner_status = ctk.CTkLabel(card2, text="Choose a port, then click the button above. Goop downloads it and sets it up for you.", text_color=TEXT_MUTED, font=(UI_FONT, 12), wraplength=640, justify="left")
        self.runner_status.grid(row=3, column=0, columnspan=2, padx=18, pady=(4, 16), sticky="w")

        # Advanced options stay folded away; Auto Setup fills them in.
        self.port_advanced_btn = ctk.CTkButton(view, text="Advanced options  ▸", width=10, height=30, fg_color="transparent",
                                               hover_color=HOVER_BG, text_color=TEXT_FAINT, font=(UI_FONT, 12),
                                               command=self._toggle_port_advanced)
        self.port_advanced_btn.grid(row=3, column=0, sticky="w", pady=(0, 8))
        advanced = self.create_card(view, None, 4)
        self.port_advanced_card = advanced
        advanced.grid_columnconfigure(1, weight=1)
        ctk.CTkLabel(advanced, text="Launch file", text_color=TEXT_MUTED).grid(row=1, column=0, padx=(18, 12), pady=(18, 8), sticky="w")
        self.launch_file_entry = ctk.CTkEntry(advanced, placeholder_text="Filled in automatically for supported ports", fg_color=INPUT_BG, border_color=BORDER_COLOR, height=38)
        self.launch_file_entry.grid(row=1, column=1, padx=(0, 10), pady=(18, 8), sticky="ew")
        ctk.CTkButton(advanced, text="Browse", width=96, height=38, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.browse_runner_file).grid(row=1, column=2, padx=(0, 18), pady=(18, 8), sticky="e")

        ctk.CTkLabel(advanced, text="Arguments", text_color=TEXT_MUTED).grid(row=2, column=0, padx=(18, 12), pady=8, sticky="w")
        self.runner_args_entry = ctk.CTkEntry(advanced, placeholder_text='Usually filled automatically. Advanced override: {game_exe}, {runner_binary}', fg_color=INPUT_BG, border_color=BORDER_COLOR, height=38)
        self.runner_args_entry.grid(row=2, column=1, columnspan=2, padx=(0, 18), pady=8, sticky="ew")

        # Hidden for LarpCity, whose installer does everything (see on_preset_change).
        self.manual_steps_label = ctk.CTkLabel(advanced, text="Manual steps", text_color=TEXT_MUTED)
        self.manual_steps_label.grid(row=3, column=0, padx=(18, 12), pady=(8, 16), sticky="w")
        manual = self.manual_steps_frame = ctk.CTkFrame(advanced, fg_color="transparent")
        manual.grid(row=3, column=1, columnspan=2, sticky="w", pady=(8, 16))
        self.install_runner_btn = ctk.CTkButton(manual, text="Download / Update", width=130, height=36, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.install_runner)
        self.install_runner_btn.grid(row=0, column=0)
        self.build_runner_btn = ctk.CTkButton(manual, text="Build", width=86, height=36, fg_color=SURFACE_2, text_color=TEXT, hover_color=HOVER_BG, command=self.build_runner)
        self.build_runner_btn.grid(row=0, column=1, padx=(8, 0))
        advanced.grid_remove()

    def _toggle_port_advanced(self):
        if self.port_advanced_card.winfo_manager():
            self.port_advanced_card.grid_remove()
            self.port_advanced_btn.configure(text="Advanced options  ▸")
        else:
            self.port_advanced_card.grid()
            self.port_advanced_btn.configure(text="Advanced options  ▾")

    # ---------- Automatic game & port detection ----------
    GAME_EXE_NAME = "game_scarlett_master.exe"
    GAME_SCAN_SECONDS = 45
    GAME_SCAN_SKIP_DIRS = frozenset({
        "node_modules", ".git", "__pycache__", "shadercache", "proc", "sys", "dev", ".cache", ".Trash",
        "Trash", "snap", "flatpak", "lost+found", "dosdevices",
        # Windows system folders
        "Windows", "$Recycle.Bin", "System Volume Information", "ProgramData", "AppData", "$WinREAgent",
        "Recovery", "PerfLogs", "WindowsApps",
    })

    @classmethod
    def _game_search_roots(cls):
        """Likely places first: game libraries, Wine/Proton prefixes, then other drives."""
        if IS_WINDOWS:
            return windows_game_search_roots(APP_ROOT)
        home = os.path.expanduser("~")
        user = os.path.basename(home)
        roots = [
            (os.path.join(home, "Games"), 9),
            (os.path.join(home, ".wine"), 7),
            (os.path.join(home, ".local/share/Steam/steamapps/common"), 4),
            (os.path.join(home, ".steam/steam/steamapps/common"), 4),
            (os.path.join(home, ".var/app/com.valvesoftware.Steam/.local/share/Steam/steamapps/common"), 4),
            (os.path.join(home, ".local/share/bottles/bottles"), 8),
            (os.path.join(home, ".var/app/com.usebottles.bottles/data/bottles/bottles"), 8),
            (os.path.join(home, ".var/app/com.heroicgameslauncher.hgl/config/heroic"), 6),
            (os.path.join(home, ".config/heroic"), 6),
            (os.path.join(home, ".local/share/lutris"), 7),
            (os.path.join(home, ".local/share/larp"), 8),
            (os.path.join(home, ".local/share/GoopLauncher/prefixes"), 8),
            (os.path.join(DATA_ROOT, "prefixes"), 8),
        ]
        # Extra Steam libraries (other drives) from Steam's own list.
        for vdf in (os.path.join(home, ".local/share/Steam/steamapps/libraryfolders.vdf"),
                    os.path.join(home, ".steam/steam/steamapps/libraryfolders.vdf")):
            try:
                with open(vdf, encoding="utf-8", errors="replace") as handle:
                    for library in re.findall(r'"path"\s+"([^"]+)"', handle.read()):
                        roots.append((os.path.join(library.replace("\\\\", "/"), "steamapps", "common"), 4))
            except OSError:
                pass
        for mount_root in (f"/run/media/{user}", f"/media/{user}", "/mnt"):
            for mount in sorted(glob.glob(os.path.join(mount_root, "*"))):
                roots.append((mount, 7))
        roots.append((home, 7))  # Last resort: the rest of the home folder.
        seen, result = set(), []
        for root, depth in roots:
            root = os.path.abspath(root)
            if root not in seen and os.path.isdir(root):
                seen.add(root)
                result.append((root, depth))
        return result

    @classmethod
    def _scan_for_game_executables(cls, deadline, roots=None):
        """Find game_scarlett_master.exe files. Bounded by depth, skipped folders and time."""
        found, visited = [], set()
        target = cls.GAME_EXE_NAME.casefold()
        for root, max_depth in (roots or cls._game_search_roots()):
            stack = [(root, 0)]
            while stack:
                if time.monotonic() > deadline:
                    return found, False
                current, depth = stack.pop()
                try:
                    real = os.path.realpath(current)
                    if real in visited:
                        continue
                    visited.add(real)
                    with os.scandir(current) as entries:
                        children = []
                        for entry in entries:
                            name = entry.name
                            try:
                                if entry.is_file(follow_symlinks=False):
                                    if name.casefold() == target:
                                        found.append(entry.path)
                                elif entry.is_dir(follow_symlinks=False) and depth < max_depth:
                                    lower = name.casefold()
                                    if name in cls.GAME_SCAN_SKIP_DIRS:
                                        continue
                                    if lower == "windows" and os.path.basename(current).casefold() == "drive_c":
                                        continue  # The Windows system folder inside a prefix is huge and never has the game.
                                    if name.startswith(".") and current == os.path.expanduser("~") and root == current:
                                        continue  # Hidden home folders were covered by the targeted roots above.
                                    children.append((entry.path, depth + 1))
                            except OSError:
                                continue
                        stack.extend(children)
                except OSError:
                    continue
        return found, True

    @staticmethod
    def _game_folder_for_exe(exe):
        """The install folder for an exe: …/Grand Theft Auto VI for …/Grand Theft Auto VI/game/exe."""
        folder = os.path.dirname(exe)
        if os.path.basename(folder).casefold() in {"game", "bin", "x64", "binaries"}:
            folder = os.path.dirname(folder)
        return folder

    @staticmethod
    def _rank_game_exe(path):
        lower = path.casefold()
        score = 0
        if "grand theft auto vi" in lower or "gta vi" in lower or "gta6" in lower or "gta 6" in lower:
            score += 4
        if "/program files" in lower:
            score += 2
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        if size < 1024 * 1024:
            score -= 10  # Real game executables are large; tiny files are stubs or leftovers.
        try:
            modified = os.path.getmtime(path)
        except OSError:
            modified = 0
        return (score, modified)

    def find_game_install(self, auto=True):
        """Search for GTA VI in the background and fill in the game folder and exe."""
        if getattr(self, "_game_scan_running", False):
            return
        self._game_scan_running = True
        self.game_status.configure(text="🔎 Searching for GTA VI…", text_color=TEXT_MUTED)
        self.find_game_btn.configure(state="disabled", text="Searching…")
        if not auto:
            self.log("🔎 Searching for GTA VI…")

        picked_before = self.game_exe_entry.get().strip()

        def worker():
            started = time.monotonic()
            try:
                found, complete = self._scan_for_game_executables(started + self.GAME_SCAN_SECONDS)
            except Exception as exc:
                found, complete = [], False
                self.log(f"⚠️ Game search failed: {exc}")
            found = sorted(dict.fromkeys(found), key=self._rank_game_exe, reverse=True)

            def done():
                self._game_scan_running = False
                self.find_game_btn.configure(state="normal", text="Find automatically")
                picked = self.game_exe_entry.get().strip()
                if picked != picked_before and os.path.isfile(os.path.expanduser(picked)):
                    self.game_status.configure(text="✅ GTA VI game executable selected", text_color=SUCCESS)
                    self._refresh_dashboard_hero()
                    return  # you chose the game yourself while Goop was searching: keep your choice
                if found:
                    exe = found[0]
                    folder = self._game_folder_for_exe(exe)
                    self.game_folder_entry.delete(0, "end")
                    self.game_folder_entry.insert(0, folder)
                    self.game_exe_entry.delete(0, "end")
                    self.game_exe_entry.insert(0, exe)
                    self.detected_exe = exe
                    self.game_status.configure(text=f"✅ Found GTA VI automatically ({time.monotonic() - started:.0f}s)", text_color=SUCCESS)
                    self.log(f"✨ Found GTA VI: {exe}")
                    for other in found[1:4]:
                        self.log(f"   Another copy was found too: {other} (use Browse to pick it instead)")
                    self.save_config()
                else:
                    reason = "" if complete else " before the time limit"
                    self.game_status.configure(
                        text=f"⚠️ Couldn't find GTA VI automatically{reason}. Click Browse and pick your GTA VI folder.",
                        text_color=WARNING,
                    )
                    self.log(f"ℹ️ GTA VI wasn't found automatically{reason}. Open GTA VI settings → Game and click Browse to choose it.")
                self._refresh_dashboard_hero()
            self._ui_call(done)
        threading.Thread(target=worker, daemon=True).start()

    def _auto_detect_setup(self):
        """At startup: find the game if it isn't set (or moved), and reuse an existing port install."""
        exe = os.path.expanduser(self.game_exe_entry.get().strip())
        if not (exe and os.path.isfile(exe) and os.path.basename(exe).casefold() == self.GAME_EXE_NAME):
            folder = os.path.expanduser(self.game_folder_entry.get().strip())
            quick = self._find_gta_executable(folder) if folder else ""
            if quick:
                self.game_folder_entry.delete(0, "end")
                self.game_folder_entry.insert(0, self._game_folder_for_exe(quick))
                self.game_exe_entry.delete(0, "end")
                self.game_exe_entry.insert(0, quick)
                self.detected_exe = quick
                self.game_status.configure(text="✅ GTA VI game executable selected", text_color=SUCCESS)
                self.save_config()
            else:
                self.find_game_install(auto=True)
        launch = os.path.expanduser(self.launch_file_entry.get().strip())
        if self.preset_var.get() == LARP_PRESET and not (launch and os.path.isfile(launch)):
            installs = [path for path in glob.glob(os.path.join(PORTS_DIR, "LarpCity", "*")) if os.path.isdir(path) and not os.path.basename(path).startswith(".")]
            installs.sort(key=lambda path: _natural_key(os.path.basename(path)), reverse=True)
            for install in installs:
                entry = self._find_larp_linux_entry(install)
                if entry:
                    console_arg = "series-x" if self.console_var.get() == "Series X" else "series-s"
                    self.path_entry.delete(0, "end")
                    self.path_entry.insert(0, install)
                    self.launch_file_entry.delete(0, "end")
                    self.launch_file_entry.insert(0, entry)
                    if not self.runner_args_entry.get().strip():
                        self.runner_args_entry.insert(0, f'"{{game_exe}}" -- --console {console_arg}')
                    if self.launch_mode_var.get() == "Auto":
                        self.launch_mode_var.set("Script")
                    self.runner_status.configure(text=f"✅ Using your existing LarpCity install ({os.path.basename(install)})", text_color=SUCCESS)
                    self.log(f"✨ Reusing installed LarpCity {os.path.basename(install)}: {entry}")
                    self.save_config()
                    break

    # ---------- Play page banner: pixel-art slime dripping down (animated) ----------
    HERO_FRAME_MS = 50   # 20 frames a second, like the slime ceiling; paused while the Play page isn't showing
    PAL_DOZE_SECONDS = 180

    def _note_input(self, _event=None):
        self._last_input = time.monotonic()
        if self._dozing:
            self._dozing = False
            self._pal_react("Oh! You're back.")
            if self._hero_anim_after is not None:  # back to full speed right away
                self.after_cancel(self._hero_anim_after)
                self._hero_anim_after = None
                self._resume_animations()

    @staticmethod
    def _auto_setup_label(choice):
        """Text of the main setup button for each port (kept in one place)."""
        if choice in {LARP_PRESET, "LarpCity (source)"}:
            return "Install / Update"
        if choice == "VIctory-xmem":
            return "Install & build"
        if choice in {"Vodka", "FoxHound"}:
            return "Install / Update"
        return "Set up"

    # How each port uses the Console / Resolution settings (must match launch_runner).
    PORT_SETTINGS_HINTS = {
        "LarpCity": ("LarpCity uses the Console and Resolution settings and the graphics preset below on every launch.", True),
        "VIctory-xmem": ("VIctory-xmem uses the Console and Resolution settings and the graphics preset below on every launch. "
                         "It needs an AMD RX 6000 or newer graphics card.", True),
        "Vodka": ("Vodka uses the Console and Resolution settings on every launch (Resolution is sent as "
                  "LARP_RESOLUTION).", True),
        "FoxHound": ("FoxHound has its own launcher with its own settings, so Goop's Console and Resolution aren't used.", False),
        "Custom URL": ("Console and Resolution are passed to Victory/FoxHound-style runners (victory.exe, foxhound.exe), and "
                       "Console also updates --console in your launch arguments. Other ports may ignore them.", True),
    }

    def _update_port_settings_hints(self, choice):
        """Make the Settings page describe the port that's actually selected."""
        if not hasattr(self, "console_res_hint"):
            return
        key = "LarpCity" if choice in {LARP_PRESET, "LarpCity (source)"} else choice
        text, uses_resolution = self.PORT_SETTINGS_HINTS.get(key, self.PORT_SETTINGS_HINTS["Custom URL"])
        self.console_res_hint.configure(text=text)
        self.res_menu.configure(state="normal" if uses_resolution else "disabled")
        self._graphics_presets_supported = key in {"LarpCity", "VIctory-xmem"}
        if not hasattr(self, "graphics_preset_menu"):
            return
        self.graphics_preset_menu.configure(state="normal" if self._graphics_presets_supported else "disabled")
        self._update_graphics_preset_hint()
        self._sync_play_quick_settings()

    def _update_graphics_preset_hint(self, *_args):
        if not hasattr(self, "graphics_preset_hint"):
            return
        if getattr(self, "_graphics_presets_supported", True):
            about = GRAPHICS_PRESETS.get(self.graphics_preset_var.get(), {}).get("about", "")
            text = f"{about} Used from the next launch. Lines under GTA VI settings → Advanced → Environment variables still win."
        else:
            text = "This port doesn't support Goop's graphics presets yet. Change its graphics in the game instead."
        self.graphics_preset_hint.configure(text=text)

    @staticmethod
    def _graphics_env_for_port(prefix, preset_name, resolution_label):
        """LarpCity's LARP_ variables (prefix "LARP") for a Goop preset and resolution."""
        preset = GRAPHICS_PRESETS.get(preset_name, GRAPHICS_PRESETS[DEFAULT_GRAPHICS_PRESET])
        env = {}
        if resolution_label in RESOLUTION_SIZES:
            env[f"{prefix}_RESOLUTION"] = RESOLUTION_SIZES[resolution_label]
        if preset.get("upscaler"):
            env[f"{prefix}_UPSCALER"] = preset["upscaler"]
            env[f"{prefix}_UPSCALER_SCALE"] = preset["scale"]
        if preset.get("fps"):
            env[f"{prefix}_FRAME_RATE"] = str(preset["fps"])
        return env

    @staticmethod
    def _graphics_settings_for_xmem(preset_name, resolution_label, console_label):
        """VIctory-xmem's run.conf settings for a Goop preset, resolution and console. Goop passes them after
        `./run.sh play`, which is the only place that wins over run.conf."""
        preset = GRAPHICS_PRESETS.get(preset_name, GRAPHICS_PRESETS[DEFAULT_GRAPHICS_PRESET])
        settings = {"CONSOLE": "series-s" if console_label == "Series S" else "series-x"}
        if resolution_label in RESOLUTION_SIZES:
            settings["VICTORY_OUTPUT"] = RESOLUTION_SIZES[resolution_label]
        if preset.get("upscaler") == "fsr":
            settings["VICTORY_FSR"] = preset["scale"]
        elif preset.get("upscaler") == "off":
            settings["VICTORY_FSR"] = ""
        if preset.get("fps"):
            settings["VICTORY_FRAME_INTERVAL_MS"] = f"{1000 / preset['fps']:.3f}"
        return settings

    def _on_port_picked(self, choice):
        previous = getattr(self, "_port_current", None)
        if previous is None or previous == choice:
            self.on_preset_change(choice)
            return

        with self.operation_lock:
            busy = self.active_operation is not None
        if busy:  # an install or the game is using the current port's files
            self.preset_var.set(previous)
            self.log("⚠️ Wait until the game or task is finished, then switch ports.")
            return
        setups = self._port_setups = getattr(self, "_port_setups", {})
        setups[previous] = {
            "path": self.path_entry.get().strip(),
            "launch_file": self.launch_file_entry.get().strip(),
            "runner_args": self.runner_args_entry.get().strip(),
            "launch_mode": self.launch_mode_var.get(),
            "build_cmd": self.build_cmd_entry.get().strip(),
        }

        saved = setups.get(choice) if isinstance(setups.get(choice), dict) else {}
        saved = {key: value for key, value in saved.items() if isinstance(value, str)}  # a hand-edited config
        launch_file_path = os.path.expanduser(saved.get("launch_file", ""))
        if not os.path.isfile(launch_file_path):
            saved = {}

        for widget, key in [
            (self.path_entry, "path"),
            (self.launch_file_entry, "launch_file"),
            (self.runner_args_entry, "runner_args"),
            (self.build_cmd_entry, "build_cmd"),
        ]:
            widget.delete(0, "end")
            widget.insert(0, saved.get(key, ""))

        mode = saved.get("launch_mode", "Auto")
        self.launch_mode_var.set(mode if mode in LAUNCH_MODES else "Auto")

        self.on_preset_change(choice)

        if not saved:
            self._auto_detect_setup()

        self.save_config()
        self._refresh_dashboard_hero()

        if saved:
            self.log(f"🔁 Switched to {choice} (your earlier setup for it is back).")
        else:
            self.log(f"🔁 Switched to {choice}. Set it up below with its setup button.")

    def on_preset_change(self, choice):
        previous, self._port_current = getattr(self, "_port_current", None), choice
        if previous is not None and previous != choice and hasattr(self, "library_grid"):
            self.refresh_library()  # the GTA VI card names the port
        is_custom = choice == "Custom URL"
        is_larp = choice in {LARP_PRESET, "LarpCity (source)"}
        self._update_port_settings_hints(choice)
        if is_custom:
            self.custom_url_entry.grid()
        else:
            self.custom_url_entry.grid_remove()
        if choice in {"Vodka", "FoxHound"}:
            for widget in (self.release_channel_label, self.release_channel_menu, self.install_runner_btn,
                           self.build_runner_btn, self.manual_steps_label, self.manual_steps_frame):
                widget.grid_remove()
            self.auto_setup_btn.configure(text="Install / Update")
            self.runner_status.configure(
                text="Downloads Vodka's latest release plus the runtimes it needs, and checks every file."
                if choice == "Vodka" else
                "Downloads FoxHound's latest release. Play opens FoxHound's own launcher.",
                text_color=TEXT_MUTED,
            )
        elif choice == "VIctory-xmem":
            self.release_channel_label.grid_remove()
            self.release_channel_menu.grid_remove()
            self.install_runner_btn.grid_remove()
            self.build_runner_btn.grid_remove()
            self.manual_steps_label.grid_remove()
            self.manual_steps_frame.grid_remove()
            self.auto_setup_btn.configure(text="Install & build")
            self.runner_status.configure(
                text="For AMD RX 6000 or newer. Goop downloads VIctory-xmem and builds it with its own graphics driver. "
                     "The first build takes a while.",
                text_color=TEXT_MUTED,
            )
        elif is_larp:
            self.release_channel_label.grid()
            self.release_channel_menu.grid()
            self.install_runner_btn.grid_remove()
            self.build_runner_btn.grid_remove()
            self.manual_steps_label.grid_remove()
            self.manual_steps_frame.grid_remove()
            self.auto_setup_btn.configure(text="Install / Update")
            self.runner_status.configure(
                text=f"Recommended. Downloads the official {OS_NAME} release and sets everything up for you.",
                text_color=TEXT_MUTED,
            )
        else:
            self.release_channel_label.grid_remove()
            self.release_channel_menu.grid_remove()
            self.install_runner_btn.grid()
            self.build_runner_btn.grid()
            self.manual_steps_label.grid()
            self.manual_steps_frame.grid()
            if True:
                self.auto_setup_btn.configure(text="Set up")
                self.runner_status.configure(
                    text="For advanced users. Goop downloads the project; you set its build and launch steps yourself.",
                    text_color=TEXT_MUTED,
                )

    def browse_game_exe(self):
        path = filedialog.askopenfilename(
            title="Select the game executable",
            filetypes=[("Windows executable", "*.exe"), ("All files", "*.*")],
        )
        if path:
            if os.path.basename(path).lower() != "game_scarlett_master.exe":
                messagebox.showwarning(
                    "Select the GTA VI game executable",
                    "Goop needs game_scarlett_master.exe, not a launcher such as AmericasLauncher.exe.\n\nBrowse to the actual game executable inside the game folder."
                )
                return
            self.game_exe_entry.delete(0, "end")
            self.game_exe_entry.insert(0, path)
            self.detected_exe = path
            folder = os.path.abspath(os.path.expanduser(self.game_folder_entry.get().strip())) if self.game_folder_entry.get().strip() else ""
            try:
                inside = bool(folder) and os.path.commonpath([folder, os.path.abspath(path)]) == folder
            except ValueError:  # another drive on Windows
                inside = False
            if not inside:  # Play needs the exe inside the game folder: follow the picked copy
                self.game_folder_entry.delete(0, "end")
                self.game_folder_entry.insert(0, self._game_folder_for_exe(path))
            self.game_status.configure(text="✅ GTA VI game executable selected", text_color=SUCCESS)
            self.save_config()

    def browse_runner_folder(self):
        folder = filedialog.askdirectory(title="Select the port folder")
        if folder:
            self.path_entry.delete(0, "end")
            self.path_entry.insert(0, folder)
            detected = self.find_runner_entry(folder)
            if detected:
                self.launch_file_entry.delete(0, "end")
                self.launch_file_entry.insert(0, detected)
            self.save_config()

    def browse_runner_file(self):
        path = filedialog.askopenfilename(
            title="Select the port's launch file",
            filetypes=[("Launch files", "*.sh *.exe *.AppImage *.py *.ps1"), ("All files", "*.*")],
        )
        if path:
            self.launch_file_entry.delete(0, "end")
            self.launch_file_entry.insert(0, path)
            self.save_config()

    # ==================== VIEW 2: PERFORMANCE ====================
    # ==================== PERFORMANCE PAGE ====================
    # Left: your sessions as cards (a stripe in the session's rating color). Right: the picked
    # session: a pixel-block FPS graph you can point at, what your PC was doing (goo bars, like
    # the Ports page), and Goop, colored and talking by how well it ran.
    PERF_RATING_COLORS = {"smooth": None, "okay": "#b8e05a", "rough": "#ff9a4a", "none": None}  # None = ACCENT / faint
    PERF_MAX_CARDS = 60
