"""Goo widgets: the pixel skin for CustomTkinter, the slime ceiling and buttons. The pet is in goo_pal.py."""
import customtkinter as ctk
import math
import random
import tkinter
import zlib
try:
    from PIL import Image, ImageDraw, ImageFilter, ImageChops, ImageEnhance
except ImportError:  # the banner falls back to a still picture
    Image = None
from goop_app.common import (
    _note_error,
    ACCENT,
    BLACK,
    TEXT_FAINT,
    UI_FONT,
    _blend,
    _pixel_font,
)


# ---------- Flat pixel goo (Play banner) ----------
def _rgb_tuple(hex_color):
    return tuple(int(hex_color[i:i + 2], 16) for i in (1, 3, 5))


def _mix_rgb(color_a, color_b, amount):
    return _rgb_tuple(_blend(color_a, color_b, amount))


# ---------- Flat pixel skin for cards, buttons and input boxes ----------
# CustomTkinter draws each widget's box on its own small canvas. This paints a
# pixel-art version over that box, in the same style as the goo Play button: a
# chunky outline with stepped corners, a lit top and left edge and a shaded
# underside. The inside keeps the widget's exact color so labels on it blend in.
GOO_SKIN_CELL = 3
_goo_skin_cache = {}


def _luma(hex_color):
    r, g, b = _rgb_tuple(hex_color)
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255


def _goo_photo(img):
    """A Pillow RGB image as a Tk PhotoImage (PIL.ImageTk isn't always installed)."""
    return tkinter.PhotoImage(data=b"P6 %d %d 255\n" % img.size + img.tobytes(), format="PPM")


def _goo_cached(key, build):
    image = _goo_skin_cache.get(key)
    if image is None:
        image = _goo_photo(build())
        if len(_goo_skin_cache) > 700:
            _goo_skin_cache.clear()
        _goo_skin_cache[key] = image
    return image


def _goo_skin_image(width, height, fill, outline, bg, radius, rims=True):
    return _goo_cached((width, height, fill, outline, bg, radius, rims),
                       lambda: _goo_skin_pil(width, height, fill, outline, bg, radius, rims))


def _goo_skin_pil(width, height, fill, outline, bg, radius, rims=True, cell=GOO_SKIN_CELL):
    """The skin as an exact-size Pillow image."""
    cols, rows = max(3, -(-width // cell)), max(3, -(-height // cell))
    # Drawn with a 1-cell margin so the straight sides get an outline too, not just the corners.
    padded = Image.new("L", (cols + 2, rows + 2), 0)
    # Corner steps are capped so small boxes keep straight sides instead of turning into hexagons.
    radius_cells = max(1, min(round(radius / cell), 3, (min(cols, rows) - 1) // 3))
    ImageDraw.Draw(padded).rounded_rectangle((1, 1, cols, rows), radius=radius_cells, fill=255)
    shape = padded.crop((1, 1, cols + 1, rows + 1))
    inner = padded.filter(ImageFilter.MinFilter(3)).crop((1, 1, cols + 1, rows + 1))
    edge = ImageChops.subtract(shape, inner)
    frame = Image.new("RGB", (cols, rows), _rgb_tuple(bg))
    frame.paste(_rgb_tuple(fill), mask=inner)
    frame.paste(_rgb_tuple(outline), mask=edge)
    # Scale up to chunky pixels, then trim the extra from the plain middle so the
    # outline lands exactly on the widget's edges.
    big = frame.resize((cols * cell, rows * cell), Image.NEAREST)
    extra_x, extra_y = cols * cell - width, rows * cell - height
    if extra_x or extra_y:
        exact = Image.new("RGB", (width, height))
        half_w, half_h = width // 2, height // 2
        for sx, dx, w in ((0, 0, half_w), (half_w + extra_x, half_w, width - half_w)):
            for sy, dy, h in ((0, 0, half_h), (half_h + extra_y, half_h, height - half_h)):
                exact.paste(big.crop((sx, sy, sx + w, sy + h)), (dx, dy))
        big = exact
    return big


def _goo_outline_for(fill_color):
    """A darker outline, like the goo button's, for boxes without a border of their own."""
    return _blend(fill_color, BLACK, 0.55) if _luma(fill_color) > 0.35 else _blend(fill_color, "#ffffff", 0.08)


def _goo_hex(widget, color):
    """A widget color resolved for the current light/dark mode, or None if it isn't plain #rrggbb."""
    if color in (None, "transparent"):
        return None
    color = widget._apply_appearance_mode(color)
    return color if isinstance(color, str) and color.startswith("#") and len(color) == 7 else None


def _goo_place(canvas, image):
    items = canvas.find_withtag("goo_skin")
    if len(items) == 1:  # swap the picture in place (no item churn on every repaint)
        if canvas.itemcget(items[0], "image") != str(image):
            canvas.itemconfigure(items[0], image=image)
    else:
        canvas.delete("goo_skin")
        canvas.create_image(0, 0, anchor="nw", image=image, tags="goo_skin")
    canvas.tag_raise("goo_skin")


# Bold pixel checkmark on an 8x8 cell grid (the box's outline is the outer ring).
GOO_CHECK_CELLS = ((6, 1), (5, 2), (6, 2), (2, 3), (4, 3), (5, 3), (2, 4), (3, 4), (4, 4), (3, 5))


def _goo_paint_checkbox(w):
    canvas = w._canvas
    width = round(w._apply_widget_scaling(w._checkbox_width))
    height = round(w._apply_widget_scaling(w._checkbox_height))
    bg = _goo_hex(w, w._bg_color)
    hovering = getattr(w, "_goo_hover", False) and w._hover and w._state == "normal"
    checked = w._check_state is True
    if checked:
        fill = _goo_hex(w, w._hover_color if hovering else w._fg_color)
    else:
        fill = _goo_hex(w, w._hover_color) if hovering else bg
        if hovering and fill and bg:
            fill = _blend(bg, fill, 0.35)  # a hint of color, the box still reads as empty
    border = _goo_hex(w, w._border_color)
    mark = _goo_hex(w, w._checkmark_color)
    if not (bg and fill and border and mark):
        return
    outline = _goo_outline_for(fill) if checked else border
    radius = round(w._apply_widget_scaling(w._corner_radius))

    def build():
        img = _goo_skin_pil(width, height, fill, outline, bg, radius, rims=checked)
        if checked:
            draw = ImageDraw.Draw(img)
            sx, sy = width / 8, height / 8
            for cx, cy in GOO_CHECK_CELLS:
                draw.rectangle((round(cx * sx), round(cy * sy), round((cx + 1) * sx) - 1, round((cy + 1) * sy) - 1),
                               fill=_rgb_tuple(mark))
        return img
    _goo_place(canvas, _goo_cached(("check", width, height, fill, outline, bg, radius, checked, mark), build))


def _goo_paint_switch(w):
    canvas = w._canvas
    width = round(w._apply_widget_scaling(w._switch_width))
    height = round(w._apply_widget_scaling(w._switch_height))
    on = w._check_state is True
    bg = _goo_hex(w, w._bg_color)
    track = _goo_hex(w, w._progress_color if on else w._fg_color)
    hovering = getattr(w, "_goo_hover", False) and w._hover and w._state == "normal"
    knob = _goo_hex(w, w._button_hover_color if hovering else w._button_color)
    if not (bg and track and knob):
        return
    cell = GOO_SKIN_CELL
    radius = round(w._apply_widget_scaling(w._corner_radius))

    def build():
        img = _goo_skin_pil(width, height, track, _goo_outline_for(track), bg, radius)
        size = max(cell * 3, (height // cell - 2) * cell)  # the knob sits inside the outline
        top = (height - size) // 2
        x = width - size - cell if on else cell
        # A small knob is drawn by hand: outline ring with its corners cut, solid inside.
        draw = ImageDraw.Draw(img)
        draw.rectangle((x + cell, top, x + size - cell - 1, top + size - 1), fill=_rgb_tuple(_goo_outline_for(track)))
        draw.rectangle((x, top + cell, x + size - 1, top + size - cell - 1), fill=_rgb_tuple(_goo_outline_for(track)))
        draw.rectangle((x + cell, top + cell, x + size - cell - 1, top + size - cell - 1), fill=_rgb_tuple(knob))
        return img
    _goo_place(canvas, _goo_cached(("switch", width, height, track, knob, bg, radius, on), build))


def _goo_flow(draw, x0, x1, y0, y1, cell, phase, fill_rgb, light_rgb, dark_rgb):
    """Liquid running through a filled bar: light ripples travel right, bubbles rise and
    the front edge sloshes. Loops every 16 phases."""
    ncols = (x1 - x0 + 1) // cell
    nrows = (y1 - y0 + 1) // cell
    
    for c in range(ncols):
        for r in range(nrows):
            x = x0 + c * cell
            y = y0 + r * cell
            rect = (x, y, x + cell - 1, y + cell - 1)
            
            if r == 0 and (c - phase) % 8 in (0, 1):
                draw.rectangle(rect, fill=light_rgb)
            elif (c - phase) % 8 == 4 and nrows >= 2 and r == 1:
                draw.rectangle(rect, fill=light_rgb)
            elif (c * 7 + 3) % 11 == 0 and r == nrows - 1 - ((phase // 2 + c) % nrows):
                draw.rectangle(rect, fill=light_rgb)
            elif c == ncols - 1 and (r + phase // 4) % 2 == 0:
                draw.rectangle(rect, fill=dark_rgb)


def _goo_paint_progressbar(w):
    if w._orientation.lower() != "horizontal":
        return
    canvas = w._canvas
    width = round(w._apply_widget_scaling(w._current_width))
    height = round(w._apply_widget_scaling(w._current_height))
    bg, track = _goo_hex(w, w._bg_color), _goo_hex(w, w._fg_color)
    fill = _goo_hex(w, w._progress_color)
    if not (bg and track and fill) or width < 12 or height < 4:
        return
    cell = GOO_SKIN_CELL if height >= 4 * GOO_SKIN_CELL else 2
    cols = max(1, (width - 2 * cell) // cell)
    value = w._determinate_value if w._mode == "determinate" else 0.0
    filled = max(0, min(cols, round(value * cols)))
    outline = _goo_outline_for(track)
    phase = getattr(w, "_goo_phase", None)  # set on bars that flow (Ports), advanced by the app

    def build():
        img = _goo_skin_pil(width, height, track, outline, bg, cell, rims=False, cell=cell)
        draw = ImageDraw.Draw(img)
        # The empty track sits sunken: a shadow along its top.
        if filled:
            right = cell + filled * cell - 1
            bottom = height - cell - 1
            draw.rectangle((cell, cell, right, bottom), fill=_rgb_tuple(fill))
            if phase is not None:
                _goo_flow(draw, cell, right, cell, bottom, cell, phase, _rgb_tuple(fill),
                          _mix_rgb(fill, "#ffffff", 0.45), _mix_rgb(fill, "#000000", 0.25))
        return img
    _goo_place(canvas, _goo_cached(("bar", width, height, track, fill, bg, cell, filled, phase), build))


def _goo_paint_segmented(seg):
    """One pixel strip across all segments; the selected one is a pill inside it.
    Each segment button shows its own slice of the strip, so there are no seams."""
    seg._goo_pending = None
    try:
        buttons = [seg._buttons_dict[v] for v in seg._value_list]
        if not buttons:
            return
        width, height = seg.winfo_width(), seg.winfo_height()
        bg, strip = _goo_hex(seg, seg._bg_color), _goo_hex(seg, seg._sb_fg_color)
        if not (bg and strip) or width < 12 or height < 12:
            return
        cell = GOO_SKIN_CELL
        radius = round(seg._apply_widget_scaling(seg._sb_corner_radius))
        spans = []
        for value, button in zip(seg._value_list, buttons):
            x, bw = button.winfo_x(), button.winfo_width()
            if value == seg._current_value:
                color = _goo_hex(seg, seg._sb_selected_hover_color if button._mouse_inside else seg._sb_selected_color)
            elif button._mouse_inside and button._state == "normal":
                color = _goo_hex(seg, seg._sb_unselected_hover_color)
            else:
                color = None
            spans.append((x, bw, color))
        key = ("seg", width, height, bg, strip, radius, tuple(spans))
        whole = _goo_skin_cache.get(key + ("pil",))
        if whole is None:
            whole = _goo_skin_pil(width, height, strip, _goo_outline_for(strip), bg, radius)
            for x, bw, color in spans:
                if color and bw > 4 * cell and height > 4 * cell:
                    pill = _goo_skin_pil(bw - 2 * cell, height - 2 * cell, color, _goo_outline_for(color), strip, radius)
                    whole.paste(pill, (x + cell, cell))
            _goo_skin_cache[key + ("pil",)] = whole
        for (x, bw, _), button in zip(spans, buttons):
            bh = button.winfo_height()
            image = _goo_cached(key + (x, bw), lambda x=x, bw=bw, bh=bh: whole.crop((x, 0, x + bw, min(height, bh))))
            _goo_place(button._canvas, image)
    except Exception:
        _note_error()
        pass


def _goo_queue_segmented(seg):
    if getattr(seg, "_goo_pending", None) is None:
        try:
            seg._goo_pending = seg.after_idle(_goo_paint_segmented, seg)
        except Exception:
            _note_error()
            pass


def _goo_skin_paint(widget, fill, border_color=None, border_width=0):
    try:
        canvas = widget._canvas
        if not canvas.winfo_exists():
            return  # the widget was closed before this repaint ran
        mode = widget._apply_appearance_mode
        bg = mode(widget._bg_color)
        border = mode(border_color) if border_width and border_color and border_color != "transparent" else None
        if fill == "transparent" or fill is None:
            if border is None:
                canvas.delete("goo_skin")
                return
            fill_color = bg
        else:
            fill_color = mode(fill)
        width = round(widget._apply_widget_scaling(widget._current_width))
        height = round(widget._apply_widget_scaling(widget._current_height))
        if min(width, height) < 12 or (fill_color == bg and border is None):
            canvas.delete("goo_skin")
            return
        if not all(isinstance(c, str) and c.startswith("#") and len(c) == 7 for c in (fill_color, bg)):
            return
        if border is None or not border.startswith("#") or len(border) != 7:
            border = _goo_outline_for(fill_color)  # no border of its own
        radius = round(widget._apply_widget_scaling(widget._corner_radius))
        _goo_place(canvas, _goo_skin_image(width, height, fill_color, border, bg, radius, rims=fill not in ("transparent", None)))
    except Exception:
        _note_error()
        pass  # never let the skin break a widget; it just keeps the plain look


_goo_cels = {}


def _goo_pill_pil(width, height, fill, bg, sag, swell=1.0, squash=0.0, outline=None, drips=True, cell=GOO_SKIN_CELL, seed=0,
                  text_h=0):
    """A button as a blob of slime, like the Play button: a lumpy pill with little
    drips along its underside. sag lets the drips hang lower, swell (hover) puffs the
    body out to the widget's edges, squash (click) flattens it."""
    cols, rows = max(6, -(-width // cell)), max(5, -(-height // cell))
    cel = _goo_cels.get(fill)
    if cel is None:
        cel = _goo_cels[fill] = GooCel(fill, BLACK)
    ss = GooCel.SS
    soft, draw = cel.canvas((cols, rows))
    # Plain buttons (no drips) use the whole height; slime buttons leave room for drips.
    body_bottom = (rows - 2.4 + 0.3 * (1 - swell) if drips else rows - 0.6 - 0.6 * (1 - swell)) + 0.6 * squash
    swell = max(swell, squash)  # a squished blob spreads out
    # Keep the outline inside the widget (no clipped edges) at full puff too.
    inset_x = max(1.5, 1.5 + 1.0 * (1 - swell) - 0.6 * squash)
    inset_y = 1.5 + 0.4 * (1 - swell) + 1.2 * squash
    if not drips:
        # Keep the whole outline inside the widget: puff and squish within a margin.
        inset_x = 2.0 + 0.8 * (1 - swell)
        inset_y = 2.0 + 0.5 * (1 - swell) + 0.5 * squash
        body_bottom = rows - 2.0 - 0.5 * (1 - swell)
        if text_h:
            # The text's box is painted over the pill: on a short button it would cover the
            # middle of the outline, so the outline moves out toward the edges to clear it.
            room = max(1.5, (height - text_h) / 2 / cell)  # closer and the outline leaves the widget
            inset_y = min(inset_y, room)
            body_bottom = max(body_bottom, rows - room)
    # Center the body on the pixel grid so its top and bottom round off the same way.
    body_bottom = round(inset_y + body_bottom) - inset_y
    draw.rounded_rectangle((inset_x * ss, inset_y * ss, (cols - inset_x) * ss, body_bottom * ss),
                           radius=max(0.5, (body_bottom - inset_y) / 2) * ss, fill=255)
    # The body stays even on every side at every hover step: mirror it (plain pills both ways).
    soft = ImageChops.lighter(soft, soft.transpose(Image.FLIP_LEFT_RIGHT))
    if not drips:
        soft = ImageChops.lighter(soft, soft.transpose(Image.FLIP_TOP_BOTTOM))
    else:
        # Same curve on top as on the bottom: mirror just the body band (drips go below it).
        box = (0, int(inset_y * ss), soft.width, int(math.ceil(body_bottom * ss)))
        band = soft.crop(box)
        soft.paste(ImageChops.lighter(band, band.transpose(Image.FLIP_TOP_BOTTOM)), box[:2])
    draw = ImageDraw.Draw(soft)
    # Drips at uneven spots, each its own size; every button (seed) gets its own pattern.
    rng = random.Random(seed * 7919 + cols * 31 + rows)
    spots, x = [], rng.uniform(4, 10)
    while drips and x < cols - 4:
        spots.append(x)
        x += rng.uniform(8, 20)
    for x in spots:
        w = rng.uniform(2.8, 4.8)
        length = min(rows - 1.5 - body_bottom, -1.0 + rng.uniform(2.2, 3.4) * sag)  # tucked in at rest
        draw.ellipse(((x - w / 2) * ss, (body_bottom - 2.5) * ss, (x + w / 2) * ss, (body_bottom + length) * ss), fill=255)
    light = Image.new("L", (cols, rows), 0)
    ImageDraw.Draw(light).rectangle((2, 1, round(cols * 0.55), 1), fill=255)
    shine = Image.new("L", (cols, rows), 0)
    ImageDraw.Draw(shine).rectangle((2, 2, 3, 2), fill=255)
    frame = cel.shade(soft, Image.new("RGB", (cols, rows), _rgb_tuple(bg)), extra_light=light, extra_shine=shine,
                      blur=0.8, outline=outline)
    big = frame.resize((cols * cell, rows * cell), Image.NEAREST)
    # Trim the extra from the plain middle so the blob fits the widget exactly.
    extra_x, extra_y = cols * cell - width, rows * cell - height
    if extra_x or extra_y:
        exact = Image.new("RGB", (width, height))
        half_w, half_h = width // 2, height // 2
        for sx, dx, w in ((0, 0, half_w), (half_w + extra_x, half_w, width - half_w)):
            for sy, dy, h in ((0, 0, half_h), (half_h + extra_y, half_h, height - half_h)):
                exact.paste(big.crop((sx, sy, sx + w, sy + h)), (dx, dy))
        big = exact
    return big


def _goo_button_colors(w):
    """(fill, outline) for a button's goo, or None when it should stay invisible
    (a text-only button that isn't hovered)."""
    hovering = getattr(w, "_mouse_inside", False) and w._hover and w._state == "normal"
    raw = w._hover_color if hovering and w._hover_color is not None else w._fg_color
    bg = _goo_hex(w, w._bg_color)
    border = _goo_hex(w, w._border_color) if w._border_width else None
    fill = _goo_hex(w, raw)
    if fill is None:
        if border is None or bg is None:
            return None
        return bg, border            # an outlined button: goo in the page color with its border
    if border is None and _luma(fill) <= 0.42:
        border = _goo_outline_for(fill)
    return fill, border


def _goo_paint_pill(w):
    """Paint a CTkButton as goo. Returns False if it can't be (then the plain skin is used)."""
    canvas = w._canvas
    width = round(w._apply_widget_scaling(w._current_width))
    height = round(w._apply_widget_scaling(w._current_height))
    bg = _goo_hex(w, w._bg_color)
    if not bg or min(width, height) < 18:
        return False
    colors = _goo_button_colors(w)
    if colors is None:
        canvas.delete("goo_skin")
        return True
    fill, outline = colors
    base = _goo_hex(w, w._fg_color)
    drips = base is not None and _luma(base) > 0.42  # only the bright slime-colored buttons drip
    q = lambda value: round(value * 4) / 4  # quarter steps, so frames get reused from the cache
    sag, swell, squash = q(getattr(w, "_goo_sag", 0.0)), q(getattr(w, "_goo_swell", 0.0)), q(getattr(w, "_goo_squash", 0.0))
    # Each button drips its own way, and a little differently every hover (see _goo_animate_pill).
    seed = zlib.crc32(str(getattr(w, "_text", "")).encode()) + getattr(w, "_goo_variant", 0) if drips else 0
    label = getattr(w, "_text_label", None)
    text_h = label.winfo_reqheight() if label is not None and label.winfo_manager() and not drips else 0
    _goo_place(canvas, _goo_cached(("pill", width, height, fill, outline, bg, sag, swell, squash, drips, seed, text_h),
                                   lambda: _goo_pill_pil(width, height, fill, bg, sag, swell, squash, outline, drips,
                                                         seed=seed, text_h=text_h)))
    return True


def _goo_animate_pill(w):
    """Ease drips, swell and squash toward where the pointer says they should be:
    hovering puffs the goo up and lets the drips hang, pressing squishes it. A few
    frames, then it stops (nothing runs while buttons sit still)."""
    w._goo_anim = None
    try:
        hovering = getattr(w, "_mouse_inside", False) and w._state == "normal"
        pressed = hovering and getattr(w, "_goo_pressed", False)
        moving = False
        sag_speed = 0.2 if hovering else 0.035  # drips run out quickly, then slowly pull back in (~1 s)
        for attr, target, speed in (("_goo_sag", 1.0 if hovering else 0.0, sag_speed),
                                    ("_goo_swell", 1.0 if hovering else 0.0, 0.34),
                                    ("_goo_squash", 1.0 if pressed else 0.0, 0.5)):
            value = getattr(w, attr, 0.0)
            if abs(value - target) > 0.01:
                setattr(w, attr, value + max(-speed, min(speed, target - value)))
                moving = True
        if not moving:
            return
        _goo_paint_pill(w)
        w._goo_anim = w.after(35, _goo_animate_pill, w)
    except Exception:
        _note_error()
        pass


def _goo_kick_pill(w):
    if getattr(w, "_goo_anim", None) is None:
        _goo_animate_pill(w)


def _goo_bind_press(w):
    """Squish on click, like the Play button (once per button)."""
    if getattr(w, "_goo_press_bound", False):
        return
    w._goo_press_bound = True

    def press(_event=None):
        w._goo_pressed = True
        _goo_kick_pill(w)

    def release(_event=None):
        w._goo_pressed = False
        _goo_kick_pill(w)
    for part in (w._canvas, getattr(w, "_text_label", None), getattr(w, "_image_label", None)):
        if part is not None:
            part.bind("<ButtonPress-1>", press, add="+")
            part.bind("<ButtonRelease-1>", release, add="+")


def _goo_center_text(w):
    """Optically center a goo button's text. The pixel fonts leave room for descenders,
    so text sits ~2 px high in a plain pill; slime (dripping) pills sit higher in their
    widget, so there it only needs a nudge right. Done by splitting the spare space
    unevenly between the spacer rows/columns, so the button never grows (padding did,
    and the top bar then clipped the tabs)."""
    label = getattr(w, "_text_label", None)
    if label is None or not label.winfo_manager():
        return
    base = _goo_hex(w, w._fg_color)
    dripping = base is not None and _luma(base) > 0.42
    shift = round(w._apply_widget_scaling(2))
    # CTk centres the text with spacer rows 0/4 and columns 0/4 (each with a minsize).
    min_rows = int(w.grid_rowconfigure(0)["minsize"]) + int(w.grid_rowconfigure(4)["minsize"])
    min_cols = int(w.grid_columnconfigure(0)["minsize"]) + int(w.grid_columnconfigure(4)["minsize"])
    spare_y = round(w._apply_widget_scaling(w._current_height)) - label.winfo_reqheight() - min_rows
    spare_x = round(w._apply_widget_scaling(w._current_width)) - label.winfo_reqwidth() - min_cols
    # Small buttons have less room to spare, and the label must stay clear of the outline
    # along the bottom (its box would paint over it).
    nudge = min(shift, (spare_y - 1) // 2, spare_y // 2 - round(w._apply_widget_scaling(GOO_SKIN_CELL)) - 2)
    if not dripping and nudge > 0:
        w.grid_rowconfigure(2, weight=0)
        w.grid_rowconfigure(0, weight=spare_y // 2 + nudge)
        w.grid_rowconfigure(4, weight=max(1, spare_y // 2 - nudge))
    # The pixel fonts leave a blank pixel or two after the last letter, so the text looks
    # a touch left. Grid weights couldn't move it (the spacer columns soak up the split),
    # so it's pushed right with left padding, only when there's room to spare.
    pad_x = (2 * shift, 0) if spare_x > 2 * shift + 2 else (0, 0)
    flat = lambda v: tuple(int(n) for n in (v if isinstance(v, (tuple, list)) else str(v).split()))
    info = label.grid_info()
    have_x, have_y = flat(info.get("padx", 0)), flat(info.get("pady", 0))
    if (have_x * 2)[:2] != pad_x or any(have_y):  # only touch the grid when it changes (no redraw loops)
        label.grid_configure(padx=pad_x, pady=0)


def _install_goo_skin():
    """Wrap CustomTkinter's drawing so every card, button and input box gets the skin."""
    if Image is None or getattr(ctk, "_goo_skinned", False):
        return
    ctk._goo_skinned = True

    def wrap(cls, paint):
        original = cls._draw

        def _draw(self, no_color_updates=False):
            original(self, no_color_updates)
            paint(self)
        cls._draw = _draw

    wrap(ctk.CTkFrame, lambda w: _goo_skin_paint(w, w._fg_color, w._border_color, w._border_width))
    wrap(ctk.CTkEntry, lambda w: _goo_skin_paint(w, w._fg_color, w._border_color, w._border_width))
    wrap(ctk.CTkTextbox, lambda w: _goo_skin_paint(w, w._fg_color, w._border_color, w._border_width))

    def button_fill(w):
        hovering = getattr(w, "_mouse_inside", False) and w._hover and w._state == "normal"
        if hovering and w._hover_color is not None:
            return w._hover_color
        return w._fg_color

    wrap(ctk.CTkLabel, lambda w: _goo_skin_paint(w, w._fg_color))  # chips and badges

    def option_menu(w):
        _goo_skin_paint(w, w._fg_color)
        w._canvas.tag_raise("dropdown_arrow")  # the arrow is drawn on the same canvas
    wrap(ctk.CTkOptionMenu, option_menu)
    def button(w):
        if isinstance(w.master, ctk.CTkSegmentedButton):
            _goo_queue_segmented(w.master)  # segments share one strip, painted together
            return
        try:
            if _goo_paint_pill(w):  # every button is goo, like Play
                _goo_bind_press(w)
                _goo_center_text(w)
                return
        except Exception:
            _note_error()
            pass
        _goo_skin_paint(w, button_fill(w), w._border_color, w._border_width)
    wrap(ctk.CTkButton, button)
    for name in ("_on_enter", "_on_leave"):
        original = getattr(ctk.CTkButton, name)

        def hover(self, event=None, _original=original, _enter=name == "_on_enter"):
            if _enter:
                # Every hover drips a fresh pattern (one of a few, so frames stay cached):
                # the old drips snap back in and the new ones run out.
                self._goo_variant = random.choice([v for v in range(8) if v != getattr(self, "_goo_variant", 0)])
                self._goo_sag = 0.0
            _original(self, event)
            button(self)
            if not isinstance(self.master, ctk.CTkSegmentedButton):
                _goo_kick_pill(self)
        setattr(ctk.CTkButton, name, hover)

    def safe(paint):
        def run(w):
            try:
                paint(w)
            except Exception:
                _note_error()
                pass  # never let the skin break a widget
        return run
    wrap(ctk.CTkProgressBar, safe(_goo_paint_progressbar))
    for cls, paint in ((ctk.CTkCheckBox, _goo_paint_checkbox), (ctk.CTkSwitch, _goo_paint_switch)):
        wrap(cls, safe(paint))
        for name, inside in (("_on_enter", True), ("_on_leave", False)):
            original = getattr(cls, name)

            def hover(self, event=0, _original=original, _inside=inside, _paint=safe(paint)):
                _original(self, event)
                self._goo_hover = _inside
                _paint(self)
            setattr(cls, name, hover)


class GooCel:
    """Flat 2D goo: shapes are drawn soft and fused (metaball style), then filled with
    one flat tone and a hard outline. All the heavy lifting is Pillow, so it stays cheap."""
    SS = 2  # shapes are drawn at 2x and fused before shrinking to the pixel grid
    THRESH = [255 if v >= 118 else 0 for v in range(256)]

    def __init__(self, accent, black):
        self.pal = {"out": _mix_rgb(accent, black, 0.7), "deep": _mix_rgb(accent, black, 0.45),
                    "shadow": _mix_rgb(accent, black, 0.24), "base": _rgb_tuple(accent),
                    "light": _mix_rgb(accent, "#ffffff", 0.38), "shine": _mix_rgb(accent, "#ffffff", 0.88)}

    def canvas(self, size):
        img = Image.new("L", (size[0] * self.SS, size[1] * self.SS), 0)
        return img, ImageDraw.Draw(img)

    def shade(self, soft, backdrop, extra_light=None, extra_shine=None, blur=1.1, outline=None):
        m = soft.filter(ImageFilter.GaussianBlur(self.SS * blur)).resize(backdrop.size, Image.BOX).point(self.THRESH)
        outline_color = _rgb_tuple(outline) if outline else None
        outline = ImageChops.subtract(m.filter(ImageFilter.MaxFilter(3)), m)
        frame = backdrop.copy()
        pal = self.pal
        frame.paste(outline_color or pal["out"], mask=outline)
        frame.paste(pal["base"], mask=m)
        return frame  # flat 2D goo: solid slime and its outline, no light or shadow


def cover_goo_frames(cover, accent, seed=0, steps=10, cell=3, scale=1.0):
    """
    Generate a list of frames showing a goo effect on a cover image.

    Parameters
    ----------
    cover : PIL.Image.Image
        The original cover image (RGB, ~164x240).
    accent : str or tuple
        Accent color for the goo.
    seed : int, optional
        Random seed for drip generation.
    steps : int, optional
        Number of goo frames (excluding the original).
    cell : int, optional
        Cell size for the goo grid.
    scale : float, optional
        Makes the band and drips this many times bigger (in cells), for covers larger than the Library's.

    Returns
    -------
    list of PIL.Image.Image
        Frames from 0 to steps inclusive.
    """
    w, h = cover.size
    cols = -(-w // cell)
    rows = -(-h // cell)
    ss = GooCel.SS

    # Prepare random drip parameters once
    rng = random.Random(seed)
    drips = []
    # Like the top bar: a few wide drips, far apart, that taper from a broad funnel
    # at the band into a rounded tip.
    x = rng.uniform(4, 12) * scale
    while x < cols - 4 * scale:
        width = rng.uniform(4.5, 6.5) * scale  # body thickness in cells
        length = rng.uniform(6, 22) * scale
        flare = width * rng.uniform(1.7, 2.2)  # funnel width where it leaves the band
        delay = rng.uniform(0, 0.35)
        drips.append((x, width, length, flare, delay))
        x += rng.uniform(18, 30) * scale

    # Build uneven underside for band
    knots = []
    kx = -4
    while kx <= cols + 12:
        depth = rng.uniform(0, 2.4) * scale
        knots.append((kx, depth))
        kx += rng.uniform(9, 18) * scale

    def belly(i):
        if i <= knots[0][0]:
            return knots[0][1]
        if i >= knots[-1][0]:
            return knots[-1][1]
        for idx in range(len(knots) - 1):
            x0, y0 = knots[idx]
            x1, y1 = knots[idx + 1]
            if x0 <= i <= x1:
                f = (i - x0) / (x1 - x0)
                return y0 + (y1 - y0) * ((1 - math.cos(math.pi * f)) / 2)
        return 0

    # Create GooCel once
    cel = GooCel(accent, BLACK)

    frames = []
    for k in range(steps + 1):
        if k == 0:
            frames.append(cover.copy())
            continue

        # eased t
        t = k / steps
        t = 1 - (1 - t) ** 2

        # Brighten cover
        bright = ImageEnhance.Brightness(cover).enhance(1 + 0.12 * t)

        # Canvas for goo shapes
        soft, draw = cel.canvas((cols, rows))

        # Draw top band
        band_bottom = (1.5 + 2.2 * t) * scale
        points = [(0, -2 * ss), (cols * ss, -2 * ss)]
        for i in range(cols, -1, -1):
            y = (band_bottom + belly(i) * t) * ss
            points.append((i * ss, int(y)))
        draw.polygon(points, fill=255)

        # Draw drips: funnel from the band, straight body, round tip
        for x, width, length, flare, delay in drips:
            dt = min(1.0, max(0.0, (t - delay) / (1 - delay)))
            dt = dt * dt * (3 - 2 * dt)
            if length * dt < 0.5:
                continue
            top = band_bottom + belly(x) * t - 0.5
            tip = top + 0.5 + length * dt
            funnel = min(4.5 * scale, (tip - top) * 0.5)
            draw.polygon([
                (int((x - flare / 2) * ss), int(top * ss)), (int((x + flare / 2) * ss), int(top * ss)),
                (int((x + width / 2) * ss), int((top + funnel) * ss)), (int((x - width / 2) * ss), int((top + funnel) * ss)),
            ], fill=255)
            body_end = tip - width / 2
            if body_end > top + funnel:
                draw.rectangle([int((x - width / 2) * ss), int((top + funnel) * ss),
                                int((x + width / 2) * ss), int(body_end * ss)], fill=255)
            draw.ellipse([int((x - width / 2) * ss), int((tip - width) * ss),
                          int((x + width / 2) * ss), int(tip * ss)], fill=255)

        # Shade goo onto small backdrop
        backdrop_small = bright.resize((cols, rows), Image.BOX)
        small = cel.shade(soft, backdrop_small)

        # Build mask for goo
        mask_small = (
            soft.filter(ImageFilter.GaussianBlur(GooCel.SS * 1.1))
            .resize((cols, rows), Image.BOX)
            .point(GooCel.THRESH)
        )
        mask_small = mask_small.filter(ImageFilter.MaxFilter(3))

        # Scale up to original size
        big_small = small.resize((cols * cell, rows * cell), Image.NEAREST)
        big_mask = mask_small.resize((cols * cell, rows * cell), Image.NEAREST)

        # Crop to original dimensions
        big_small = big_small.crop((0, 0, w, h))
        big_mask = big_mask.crop((0, 0, w, h))

        # Paste goo onto brightened cover
        bright.paste(big_small, mask=big_mask)

        frames.append(bright)

    return frames


SLIME_BAR_ROWS = 5.2


def _slime_bar_cell(width):
    """Pixel size shared by the Play banner and the slime ceiling, so their bars match."""
    return max(3, round(width / 300))


def _slime_bar_rest(cols, rng, depth=3.4):
    """The resting, gently lumpy underside of the slime bar (in cells from the top)."""
    p = [rng.uniform(0, 6.3) for _ in range(3)]
    # Cartoon goo: the underside swells into big, smooth, uneven bellies (random heights
    # every ~12 cells, eased together with a cosine so there are no corners or cusps).
    knots, x = [], -4.0
    while x < cols + 20:
        knots.append((x, rng.uniform(0.0, depth)))
        x += rng.uniform(10, 22)
    lobes, k = [], 0
    for i in range(cols + 1):
        while knots[k + 1][0] < i:
            k += 1
        (x0, h0), (x1, h1) = knots[k], knots[k + 1]
        f = (1 - math.cos(math.pi * (i - x0) / (x1 - x0))) / 2
        lobes.append(h0 + (h1 - h0) * f)
    return [SLIME_BAR_ROWS - 0.5 + lobes[x] + 0.4 * math.sin(x * 0.05 + p[0]) + 0.2 * math.sin(x * 0.13 + p[1])
            + 0.08 * math.sin(x * 0.27 + p[2]) for x in range(cols + 1)]


def _slime_res(cell):
    """How many finer pixels each simulation cell is drawn with (about 3 screen px each)."""
    return max(1, cell // 3)


# Animations run at 20 fps. Their physics were tuned per 10 fps tick, so every step
# advances by ANIM_DT of a tick: same motion and timing, twice the frames.
ANIM_DT = 0.5


def _damp(factor, dt):
    """A per-tick damping factor, scaled to a step of dt ticks."""
    return factor ** dt


def _blit(canvas, item, frame, cell):
    """Show a small RGB frame on a canvas image item, scaled up by cell.

    Reuses one source and one zoomed photo per item and only copies the rectangle
    that changed since the last frame (resting goo costs nothing), instead of
    decoding and zooming a whole new image every frame."""
    state = canvas.__dict__.setdefault("_blits", {}).get(item)
    if state is None or state["cell"] != cell or state["prev"].size != frame.size:
        src = tkinter.PhotoImage(master=canvas)
        dst = tkinter.PhotoImage(master=canvas, width=frame.size[0] * cell, height=frame.size[1] * cell)
        state = {"cell": cell, "src": src, "dst": dst, "prev": None}
        canvas._blits = {item: state}  # one goo image per canvas; drop images of deleted items
        canvas.itemconfigure(item, image=dst)
        box = (0, 0) + frame.size
    else:
        if state["prev"] is frame:
            return
        box = ImageChops.difference(frame, state["prev"]).getbbox()
        if box is None:
            state["prev"] = frame
            return
    state["prev"] = frame
    part = frame.crop(box) if box != (0, 0) + frame.size else frame
    state["src"].configure(data=b"P6 %d %d 255\n" % part.size + part.tobytes(), format="PPM")
    dst = state["dst"]
    dst.tk.call(dst.name, "copy", state["src"].name, "-from", 0, 0, part.size[0], part.size[1],
                "-zoom", cell, cell, "-to", box[0] * cell, box[1] * cell)


def _slime_wave(x, t):
    """The bar's underside rolls in slow waves (cells, added to its resting shape)."""
    return 0.27 * math.sin(x * 0.07 + t * 0.05) + 0.12 * math.sin(x * 0.19 - t * 0.09)


class SlimeBanner:
    """The Play banner: a liquid bar along the top with drips that fill up, stretch,
    pinch off and land in puddles that spread and soak away."""

    def __init__(self, cols, rows, accent, black, hero_bg, seed=9, floor=True, res=1):
        self.res = res  # drawn at res x the simulation grid: finer pixels, smoother goo
        self.floor = floor  # False: drops just fall out of view (the thin bar on other pages)
        self.cols, self.rows = cols, rows
        self.cel = GooCel(accent, black)
        rng = self.rng = random.Random(seed)
        self.frame = 0
        # Dithered backdrop, darker toward the bottom-left where the title sits.
        bayer = ((0, 8, 2, 10), (12, 4, 14, 6), (3, 11, 1, 9), (15, 7, 13, 5))
        shades = [_mix_rgb(hero_bg, black, i / 6) for i in range(7)]
        back = Image.new("RGB", (cols, rows))
        px = []
        for y in range(rows):
            t = y / max(1, rows - 1)
            for x in range(cols):
                s = min(1.0, t * 0.75 + (1 - x / cols) * t * 0.5) * 6
                px.append(shades[min(6, int(s) + (1 if (s - int(s)) * 16 > bayer[y % 4][x % 4] else 0))])
        back.putdata(px)
        self.backdrop = back.resize((cols * res, rows * res), Image.NEAREST)
        self.band = SLIME_BAR_ROWS  # same bar as the slime ceiling on the other pages
        self.rest = _slime_bar_rest(cols, rng, depth=min(3.4, rows * 0.1))
        self.u = [0.0] * (cols + 1)
        self.v = [0.0] * (cols + 1)
        self.surface = list(self.rest)
        # Glossy streaks along the top of the bar.
        self.streaks, x = [], rng.uniform(3, 10)
        while x < cols:
            self.streaks.append((x, rng.uniform(5, 12)))
            x += rng.uniform(20, 45)
        self.drips, x = [], rng.uniform(4, 9)
        while x < cols - 4:
            right = x > cols * 0.5
            self.drips.append(self._new_drip(x, right))
            lump_x = x + rng.uniform(6, 9)
            if rng.random() < 0.6 and lump_x < cols - 2:  # a lazy lump of goo between drips
                self.drips.append(self._new_drip(lump_x, right, lump=True))
            x += rng.uniform(10, 20)
        self.drops, self.puddles, self.specks, self.splats = [], [], [], []
        for _ in range(40):  # start mid-scene, not all at rest
            self.step(1.0)

    def _new_drip(self, x, right, lump=False):
        rng = self.rng
        width = rng.uniform(5, 8) if lump else (rng.uniform(3.4, 5.6) if right else rng.uniform(3.0, 4.4))
        d = {"x": x, "w": width, "right": right, "lump": lump, "len": rng.uniform(0.5, 4), "vel": 0.0,
             "mass": rng.uniform(0, 0.6), "ox": 0.0, "ovx": 0.0, "pinch": 0.0, "wait": rng.randint(0, 120)}
        self._plan(d)
        return d

    def _plan(self, d):
        rng = self.rng
        if d["lump"]:  # swells and sags a little, never lets go
            d["rate"], d["full"], d["reach"] = rng.uniform(0.004, 0.01), 1.0, rng.uniform(1, 3)
        elif d["right"]:
            d["rate"], d["full"] = rng.uniform(0.006, 0.016), rng.uniform(0.8, 1.0)
            d["reach"] = rng.uniform(self.rows * 0.2, self.rows * 0.5)
        else:  # over the title: slower, shorter
            d["rate"], d["full"] = rng.uniform(0.003, 0.008), rng.uniform(0.6, 1.0)
            d["reach"] = rng.uniform(self.rows * 0.1, self.rows * 0.24)
        # Now and then a drip is too stubborn to let go: it stretches, then boings back up.
        d["bouncy"] = not d["lump"] and rng.random() < 0.3

    def kick(self, x, amount):
        i = int(round(x))
        for dx in range(-8, 9):  # a soft, wide push: a sharp one ripples into little pointy tents
            if 0 <= i + dx <= self.cols:
                self.u[i + dx] += amount * 0.44 * math.exp(-dx * dx / 18)

    def step(self, dt=ANIM_DT):
        rows, cols = self.rows, self.cols
        self.frame += dt
        u, v = self.u, self.v
        for _ in range(max(1, round(2 * dt))):  # the ripple solver runs in fixed half-tick passes
            for x in range(cols + 1):
                left = u[x - 1] if x else u[x]
                right = u[x + 1] if x < cols else u[x]
                v[x] = (v[x] + (left + right - 2 * u[x]) * 0.2 - u[x] * 0.02) * 0.985  # ripples bounce a while
            for x in range(cols + 1):
                u[x] += v[x]
        t = self.frame
        self.surface = [self.rest[x] + u[x] + 0.35 * math.sin(x * 0.08 + t * 0.045) + 0.3 * math.sin(x * 0.045 - t * 0.03)
                        for x in range(cols + 1)]
        for d in self.drips:
            # Sideways wobble: a soft spring, set off when the drip snaps back.
            d["ovx"] = (d["ovx"] - d["ox"] * 0.08 * dt) * _damp(0.96, dt)
            d["ox"] += d["ovx"] * dt
            if d["wait"] > 0:
                d["wait"] -= dt
                d["vel"] = (d["vel"] + (1.0 - d["len"]) * 0.16 * dt) * _damp(0.9, dt)  # boings up and down after the snap
                d["len"] += d["vel"] * dt
                continue
            d["mass"] += d["rate"] * dt
            fill = d["mass"] / d["full"]
            if d["lump"] and (fill >= 1 or fill <= 0):
                d["rate"] = -d["rate"]
                fill = max(0.0, min(1.0, fill))
            if fill < 1:
                # Slowly fills and sags; heavier goo hangs lower.
                # Slowly fills and sags, and bobs on its strand like it's on a spring.
                target = 1.0 + d["reach"] * fill ** 1.6 + 0.5 * fill * math.sin(self.frame * 0.13 + d["x"])
                d["vel"] = (d["vel"] + (target - d["len"]) * 0.07 * dt) * _damp(0.88, dt)
                d["pinch"] = max(0.0, d["pinch"] - 0.05 * dt)
            else:
                # Too heavy: it stretches faster and faster and the neck pinches thin.
                d["vel"] = min(1.2, d["vel"] + (0.035 + d["vel"] * 0.04) * dt)
                d["pinch"] = min(1.0, d["pinch"] + 0.06 * dt)
            d["len"] += d["vel"] * dt
            if d.get("bouncy") and fill >= 1 and d["len"] > 3 + d["reach"]:
                d.update(vel=-1.1, mass=d["full"] * 0.45, pinch=0.0)  # boing: yanked back up, refills a while
                d["bouncy"] = self.rng.random() < 0.5
                self.kick(d["x"], 1.2)
            elif d["pinch"] >= 1.0 and d["len"] > 4:
                self._let_go(d)
            elif not self.floor and self.surface[min(int(d["x"]), cols)] + d["len"] + self._bulb_r(d) * 1.4 > rows - 0.5:
                self._let_go(d)  # thin bar: let go before the bulb hits the bottom edge and gets cut flat
        # Every few seconds a small drop slips off the bar somewhere at random.
        if self.rng.random() < 0.012 * dt:
            x = self.rng.uniform(2, cols - 2)
            r = self.rng.uniform(0.8, 1.5)
            self.drops.append({"x": x, "y": self.surface[int(x)] + r, "r": r, "vy": 0.15})
            self.kick(x, 0.8)
        floor = rows - 1.0
        for drop in self.drops:
            drop["vy"] = min(2.6, drop["vy"] + 0.14 * dt)
            drop["y"] += drop["vy"] * dt
            if not self.floor:
                drop["done"] = drop["y"] - drop["r"] * 2 > rows
            elif drop["y"] + drop["r"] * 0.6 >= floor:
                drop["done"] = True
                self._land(drop)
        self.drops = [d for d in self.drops if not d.get("done")]
        for p in self.puddles:
            p["age"] += dt
            p["hv"] = (p["hv"] + (p["h0"] - p["h"]) * 0.18 * dt) * _damp(0.8, dt)  # jiggles after a hit
            p["h"] += p["hv"] * dt
            if p["w"] < p["wmax"]:
                p["w"] += (p["wmax"] - p["w"]) * (1 - _damp(0.88, dt))  # spreads out
            if p["age"] > 60:
                p["h0"] = max(0.0, p["h0"] - 0.012 * dt)  # then soaks away
                p["wmax"] = max(0.0, p["wmax"] - 0.03 * dt)
                p["w"] = min(p["w"], p["wmax"])
        self.puddles = [p for p in self.puddles if p["h0"] > 0.15 and p["w"] > 1]
        for sp in self.splats:
            sp["age"] += dt
        self.splats = [sp for sp in self.splats if sp["age"] < 7]
        for s in self.specks:
            s["x"] += s["vx"] * dt
            s["vy"] += 0.18 * dt
            s["y"] += s["vy"] * dt
            s["life"] -= dt
        self.specks = [s for s in self.specks if s["life"] > 0 and s["y"] < rows]

    def _let_go(self, d):
        rng = self.rng
        top = self.surface[min(int(d["x"]), self.cols)]
        r = self._bulb_r(d)
        self.drops.append({"x": d["x"] + d["ox"], "y": top + d["len"] - r, "r": r, "vy": max(0.25, d["vel"])})
        self.kick(d["x"], 2.6)   # the strand snaps back up into the bar, which bounces
        d.update(len=d["len"] * 0.35, vel=-0.6, mass=0.05, pinch=0.0, wait=rng.randint(30, 160))
        d["ovx"] += rng.choice((-1, 1)) * rng.uniform(0.3, 0.5)
        self._plan(d)

    def _land(self, drop):
        rng = self.rng
        self.splats.append({"x": drop["x"], "r": drop["r"], "age": 0.0})  # squashes flat on impact
        for p in self.puddles:
            if abs(p["x"] - drop["x"]) < p["w"] / 2 + 3:
                p.update(wmax=min(16, p["wmax"] + drop["r"] * 1.6), h0=min(2.6, p["h0"] + 0.25), age=0)
                p["hv"] += 0.9 + drop["vy"] * 0.2
                break
        else:
            if len(self.puddles) >= 5:
                self.puddles.pop(0)
            self.puddles.append({"x": drop["x"], "w": drop["r"] * 2, "wmax": drop["r"] * 3.5 + rng.uniform(1, 3),
                                 "h0": 1.5, "h": 0.5, "hv": 1.0, "age": 0})
        for _ in range(rng.randint(3, 6)):
            self.specks.append({"x": drop["x"], "y": self.rows - 2.0, "vx": rng.uniform(-0.9, 0.9),
                                "vy": rng.uniform(-1.3, -0.6), "life": rng.randint(6, 11)})

    def splash(self, x):
        """A big splash at column x: the bar jumps and flings goo bits and a few drops."""
        rng = self.rng
        self.kick(x, 4.5)
        top = self.surface[max(0, min(self.cols, int(x)))]
        for _ in range(rng.randint(8, 12)):
            self.specks.append({"x": x + rng.uniform(-2, 2), "y": top + 1, "vx": rng.uniform(-1.4, 1.4),
                                "vy": rng.uniform(-0.2, 0.9), "life": rng.randint(8, 14), "big": True})
        for _ in range(rng.randint(2, 3)):
            r = rng.uniform(0.9, 1.6)
            self.drops.append({"x": x + rng.uniform(-3, 3), "y": top + r, "r": r, "vy": rng.uniform(0.2, 0.7)})

    @staticmethod
    def _bulb_r(d):
        return d["w"] * 0.36 + min(1.0, d["mass"] / d["full"]) * d["w"] * 0.34

    def render(self):
        cols, rows, res = self.cols, self.rows, self.res
        ss = GooCel.SS * res
        soft, draw = self.cel.canvas((cols * res, rows * res))
        raw = [v + _slime_wave(x, self.frame) for x, v in enumerate(self.surface)]
        n = len(raw) - 1
        sf = [(raw[max(0, x - 2)] + 2 * raw[max(0, x - 1)] + 3 * raw[x] + 2 * raw[min(n, x + 1)] + raw[min(n, x + 2)]) / 9
              for x in range(n + 1)]
        # Each drip's shoulder is part of the bar's edge (a smooth swell), not a separate
        # blob: separate blobs left little pointy gaps between neighbours.
        swell = [0.0] * (n + 1)
        for d in self.drips:
            h, spread = min(2.6, 0.5 + max(0.3, d["len"]) * 0.5), d["w"] * 0.9
            for dx in range(-int(spread * 2.5), int(spread * 2.5) + 1):
                i = int(d["x"]) + dx
                if 0 <= i <= n:
                    swell[i] = max(swell[i], h * math.exp(-(dx / spread) ** 2))
        sf = [v + swell[x] for x, v in enumerate(sf)]
        # The bar.
        pts = [(0, -ss * 4), (cols * ss, -ss * 4)]
        pts += [(x * ss, sf[x] * ss) for x in range(cols, -1, -1)]
        draw.polygon(pts, fill=255)
        # Drips: a thick root out of the bar, a strand that thins as it pinches, and a round bulb.
        for d in self.drips:
            x, w, length = d["x"], d["w"], max(0.3, d["len"])
            top = sf[min(int(x), cols)] - min(2.6, 0.5 + length * 0.5)  # strand starts above the swell
            r = self._bulb_r(d)
            bx = x + d["ox"]
            by = top + length - r * (1 + 0.35 * d["pinch"])
            neck = w * (0.42 - 0.3 * d["pinch"]) / 2
            root = w * 1.1  # a wide, curved shoulder where it leaves the bar
            if length < 1.5 or d["lump"]:
                continue  # just the swell in the bar
            # One tapered outline: wide shoulder, curving in fast to a thin neck, leaning with the wobble.
            span = max(0.5, by - top + 1)
            left, right = [], []
            for i in range(13):
                t = i / 12
                y = top - 1 + span * t
                half = neck + (root - neck) * (1 - t) ** 3
                cxp = x + (bx - x) * t * t
                left.append(((cxp - half) * ss, y * ss))
                right.append(((cxp + half) * ss, y * ss))
            draw.polygon(left + right[::-1], fill=255)
            ry = r * (1 + 0.3 * d["pinch"])  # heavier bulbs pull long, like a teardrop
            if length > 1.5:
                draw.ellipse(((bx - r) * ss, (by - ry * 0.8) * ss, (bx + r) * ss, (by + ry * 1.2) * ss), fill=255)
        for drop in self.drops:
            r, x, y = drop["r"], drop["x"], drop["y"]
            stretch = 1 + drop["vy"] * 0.3
            draw.ellipse(((x - r / stretch ** 0.5) * ss, (y - r * stretch) * ss,
                          (x + r / stretch ** 0.5) * ss, (y + r) * ss), fill=255)
            tail = r * 0.45
            draw.ellipse(((x - tail) * ss, (y - r * stretch - tail * 3) * ss, (x + tail) * ss, (y - r * stretch + tail) * ss), fill=255)
        for sp in self.splats:  # flattened blob that squashes out, then melts into the puddle
            a, r = sp["age"], sp["r"]
            half, hh = r * (1.4 + a * 0.35), r * max(0.3, 0.9 - a * 0.1)
            draw.ellipse(((sp["x"] - half) * ss, (rows - 1 - hh * 2) * ss, (sp["x"] + half) * ss, (rows + 0.5) * ss), fill=255)
        for p in self.puddles:
            h = max(0.4, p["h"])
            draw.ellipse(((p["x"] - p["w"] / 2) * ss, (rows - h * 1.2) * ss, (p["x"] + p["w"] / 2) * ss, (rows + h) * ss), fill=255)
        frame = self.cel.shade(soft, self.backdrop, blur=1.3 * res)
        fd = ImageDraw.Draw(frame)
        for s in self.specks:
            color = self.cel.pal["light"] if s["life"] > 4 else self.cel.pal["shadow"]
            if s.get("big") and s["life"] > 4:  # splash bits: chunky 2x2 blobs with an outline
                x, y = round(s["x"] * res), round(s["y"] * res)
                fd.ellipse((x - res, y - res, x + 2 * res, y + 2 * res), fill=self.cel.pal["out"])
                fd.ellipse((x - res + 1, y - res + 1, x + 2 * res - 1, y + 2 * res - 1), fill=self.cel.pal["base"])
            else:
                x, y = round(s["x"] * res), round(s["y"] * res)
                fd.rectangle((x, y, x + res - 1, y + res - 1), fill=color)
        return frame


class GooButton(tkinter.Canvas):
    """A button made of flat pixel slime: a lumpy pill with drips sagging off its
    underside. It swells on hover and squishes when clicked. Supports the bits of
    the CTkButton API Goop uses (configure/cget text, state, fg_color)."""
    CELL = 3

    def __init__(self, master, text, command, width=180, height=52, drip_room=18, bg=None,
                 fg_color=None, text_color=None, text_color_disabled=None, font=None):
        self._cols = -(-(width + 6 * self.CELL) // self.CELL)
        self._rows = -(-(height + 2 * self.CELL + drip_room) // self.CELL)
        super().__init__(master, width=self._cols * self.CELL, height=self._rows * self.CELL, bg=bg,
                         highlightthickness=0, borderwidth=0, cursor="hand2")
        self._bg = bg
        self._body_rows = (height + 2 * self.CELL) / self.CELL
        self._opts = {"text": text, "state": "normal", "fg_color": fg_color or ACCENT,
                      "text_color": text_color or BLACK, "text_color_disabled": text_color_disabled or TEXT_FAINT}
        self._command = command
        self._backdrop = Image.new("RGB", (self._cols, self._rows), _rgb_tuple(bg))
        self._cel_for = {}
        rng = random.Random(zlib.crc32(text.encode()) + width)
        spots, f = [], rng.uniform(0.1, 0.2)  # uneven spacing, a different pattern per button
        while f < 0.9:
            spots.append(f)
            f += rng.uniform(0.13, 0.3)
        self._drips = [{"x": f, "w": rng.uniform(2.2, 4.2), "len": 0.0, "vel": 0.0, "phase": rng.uniform(0, 6.3),
                        "speed": rng.uniform(0.02, 0.04), "reach": rng.uniform(3.0, 7.5)}
                       for f in spots]
        self._swell = self._swell_v = self._squash = self._squash_v = 0.0
        self._hover = self._pressed = False
        self._t = rng.uniform(0, 100)
        self._image_item = self.create_image(0, 0, anchor="nw")
        self._font = _pixel_font(font or (UI_FONT, 18, "bold"), display=True)
        self._fit_cache = {}
        self._text_item = self.create_text(0, 0, text=text, font=self._font)
        self.bind("<Enter>", lambda _e: self._set_hover(True))
        self.bind("<Leave>", lambda _e: self._set_hover(False))
        self.bind("<ButtonPress-1>", self._on_press)
        self.bind("<ButtonRelease-1>", self._on_release)
        self.step(settle=True)

    # -- CTkButton-compatible bits --
    def cget(self, key):
        if key in self._opts:
            return self._opts[key]
        return super().cget(key)

    def configure(self, **kwargs):
        mine = {k: kwargs.pop(k) for k in list(kwargs) if k in self._opts or k == "command"}
        if "command" in mine:
            self._command = mine.pop("command")
        self._opts.update(mine)
        if self._opts["state"] == "disabled":
            self._hover = self._pressed = False
        if kwargs:
            super().configure(**kwargs)
        if mine:
            super().configure(cursor="hand2" if self._opts["state"] != "disabled" else "arrow")
            self.render()

    config = configure

    def _fitted_font(self, text):
        """Shrink the label until it fits inside the blob (e.g. "Finish setup")."""
        if text not in self._fit_cache:
            import tkinter.font as tkfont
            family, size, *style = self._font
            room = (self._cols - 12) * self.CELL
            while size > 10 and tkfont.Font(family=family, size=size, weight="bold" if "bold" in style else "normal").measure(text) > room:
                size -= 1
            self._fit_cache[text] = (family, size, *style)
        return self._fit_cache[text]

    # -- interaction --
    def _enabled(self):
        return self._opts["state"] != "disabled"

    def _set_hover(self, on):
        if on and not self._hover and self._enabled():
            self._shuffle_drips()
        self._hover = on and self._enabled()

    def _shuffle_drips(self):
        """New drip spots and sizes for every hover; the old drips snap back in."""
        rng = random.Random()
        spots, f = [], rng.uniform(0.1, 0.2)
        while f < 0.9:
            spots.append(f)
            f += rng.uniform(0.13, 0.3)
        self._drips = [{"x": f, "w": rng.uniform(2.2, 4.2), "len": -1.0, "vel": 0.0, "phase": rng.uniform(0, 6.3),
                        "speed": rng.uniform(0.02, 0.04), "reach": rng.uniform(3.0, 7.5)}
                       for f in spots]

    def _on_press(self, _event):
        if self._enabled():
            self._pressed = True
            self._squash_v += 0.5

    def _on_release(self, event):
        if not self._pressed:
            return
        self._pressed = False
        self._swell_v += 0.35  # springs back up, then wobbles
        inside = 0 <= event.x < self.winfo_width() and 0 <= event.y < self.winfo_height()
        if inside and self._enabled() and self._command:
            self._command()

    # -- animation --
    def step(self, settle=False, dt=ANIM_DT):
        """Advance the springs and the drips by one frame (Goop's banner timer drives it)."""
        self._t += dt
        live = self._enabled()
        target_swell = 0.8 if self._hover else 0.0
        target_squash = 1.0 if self._pressed else 0.0
        self._swell_v = (self._swell_v + (target_swell - self._swell) * 0.2 * dt) * _damp(0.72, dt)
        self._swell += self._swell_v * dt
        self._squash_v = (self._squash_v + (target_squash - self._squash) * 0.3 * dt) * _damp(0.65, dt)
        self._squash += self._squash_v * dt
        for d in self._drips:
            sag = 0.65 + 0.35 * math.sin(self._t * d["speed"] + d["phase"])
            hovered = self._hover and live
            target = d["reach"] * sag + 1.0 if hovered else -1.0  # only drips while hovered
            if settle:
                d["len"], d["vel"] = target, 0.0
            pull = 0.08 if hovered else 0.03  # and slowly pulls back in after (~2 s)
            d["vel"] = (d["vel"] + (target - d["len"]) * pull * dt) * _damp(0.8, dt)
            d["len"] += d["vel"] * dt

    def _cel(self):
        color = self._opts["fg_color"] if self._enabled() or self._opts["fg_color"] != ACCENT else _blend(ACCENT, self._bg, 0.55)
        if color not in self._cel_for:
            self._cel_for[color] = GooCel(color, BLACK)
        return self._cel_for[color]

    def render(self):
        # Skip frames that would look the same (springs at rest, drips within half a cell).
        key = (round(self._swell * 6), round(self._squash * 6), tuple(round(d["len"] * 3) for d in self._drips),
               self._enabled(), self._opts["text"], self._opts["fg_color"], self._opts["text_color"], self._bg, self._cols)
        if key == getattr(self, "_shown_key", None):
            return
        self._shown_key = key
        cols, ss = self._cols, GooCel.SS
        cel = self._cel()
        soft, draw = cel.canvas((cols, self._rows))
        grow, squash = self._swell, self._squash
        left, top = 3.0 - grow - squash * 0.6, 1.5 - grow + squash * 0.9
        right, bottom = cols - 3.0 + grow + squash * 0.6, self._body_rows - 0.5 + grow * 0.5
        radius = (bottom - top) / 2
        draw.rounded_rectangle((left * ss, top * ss, right * ss, bottom * ss), radius=radius * ss, fill=255)
        for d in self._drips:
            x, w = left + (right - left) * d["x"], d["w"]
            base = bottom - 1.2
            r = w * 0.5
            length = max(0.0, min(d["len"], self._rows - 1.2 - r * 1.4 - base))  # stays inside the button
            if d["len"] <= 0:
                continue  # tucked back into the body
            # Like the slime bar's drips: a swell out of the body, a tapering neck, a round drop.
            draw.ellipse(((x - w * 1.2) * ss, (base - 1.5) * ss, (x + w * 1.2) * ss, (base + 1.2) * ss), fill=255)
            if length > 0.5:
                left_pts, right_pts = [], []
                for i in range(9):
                    t = i / 8
                    half = w * 0.18 + w * 0.5 * (1 - t) ** 2.5
                    yy = base - 0.5 + (length + 0.5) * t
                    left_pts.append(((x - half) * ss, yy * ss))
                    right_pts.append(((x + half) * ss, yy * ss))
                draw.polygon(left_pts + right_pts[::-1], fill=255)
                draw.ellipse(((x - r) * ss, (base + length - r * 0.6) * ss, (x + r) * ss, (base + length + r * 1.4) * ss), fill=255)
        light = Image.new("L", (cols, self._rows), 0)
        ImageDraw.Draw(light).rounded_rectangle((left + 1, top, right - 1, top + (bottom - top) * 0.36),
                                                radius=max(1, radius * 0.7), fill=255)
        shine = Image.new("L", (cols, self._rows), 0)
        sx = round(left + radius * 0.9)
        ImageDraw.Draw(shine).line(((sx, round(top + 1)), (sx + 6, round(top + 1))), fill=255)
        frame = cel.shade(soft, self._backdrop, extra_light=light, extra_shine=shine)
        _blit(self, self._image_item, frame, self.CELL)
        middle = (top + bottom) / 2 * self.CELL
        self.coords(self._text_item, cols * self.CELL / 2, middle)
        self.itemconfigure(self._text_item, text=self._opts["text"], font=self._fitted_font(self._opts["text"]),
                           fill=self._opts["text_color"] if self._enabled() else self._opts["text_color_disabled"])


def goo_splatter(root, x, y, bg, accent, land_y=None, on_land=None, count=9, half_w=0, half_h=0):
    """Little pixel blobs of goo burst out from (x, y) in root's coordinates, arc and fall.
    Each is a tiny canvas placed on top, so it only works over a plain bg (the top bar);
    half_w/half_h: the size of the button they fly off, so they start outside it.
    A blob that reaches land_y calls on_land(x) and disappears (it joins the goo there)."""
    rng = random.Random()
    fill, edge = accent, _blend(accent, BLACK, 0.7)
    blobs = []
    for _ in range(count):
        k = rng.choice((2, 3, 3, 4))  # blob size in 3 px pixels
        c = tkinter.Canvas(root, width=(k + 2) * 3, height=(k + 2) * 3, bg=bg, highlightthickness=0, borderwidth=0)
        c.create_rectangle(3, 0, (k + 1) * 3, (k + 2) * 3, fill=edge, width=0)
        c.create_rectangle(0, 3, (k + 2) * 3, (k + 1) * 3, fill=edge, width=0)
        c.create_rectangle(3, 3, (k + 1) * 3, (k + 1) * 3, fill=fill, width=0)
        c.create_rectangle(3, 3, 6, 6, fill=_blend(accent, "#ffffff", 0.5), width=0)
        side = rng.choice((-1, 1))  # flung off the left or right end, up and outward
        a = rng.uniform(0.15, 1.0)
        speed = rng.uniform(5, 10)
        blobs.append({"c": c, "x": x + side * (half_w + 6), "y": y + rng.uniform(-half_h, half_h) * 0.6,
                      "vx": side * math.cos(a) * speed * 1.2,
                      "vy": -math.sin(a) * speed, "life": rng.randint(14, 22), "k": k})

    def tick():
        for b in blobs:
            b["vy"] += 1.4
            b["x"] += b["vx"]
            b["y"] += b["vy"]
            b["vx"] *= 0.93
            b["life"] -= 1
            landed = land_y is not None and b["vy"] > 0 and b["y"] >= land_y
            if landed and on_land:
                on_land(b["x"])
            if landed or b["life"] <= 0:
                b["c"].destroy()
                b["done"] = True
            else:
                half = (b["k"] + 2) * 1.5
                b["c"].place(x=round(b["x"] - half), y=round(b["y"] - half))
                tkinter.Misc.lift(b["c"])  # Canvas.lift means tag_raise
        blobs[:] = [b for b in blobs if not b.get("done")]
        if blobs:
            root.after(40, tick)
    tick()


class SlimeCeiling(tkinter.Canvas):
    """The slime bar under the top bar on every page but Play. It is the Play banner's
    slime (same bar, drips, bounce and drops), just cut short: drops fall out of view
    instead of landing. Ticked by the app only while Goop is in view."""
    ROWS = 16

    def __init__(self, master, bg):
        self.CELL = 4
        super().__init__(master, height=self.ROWS * self.CELL, bg=bg, highlightthickness=0, borderwidth=0)
        self._bg = bg
        self._goo = None
        self._cols = 0
        self._dirty = True
        self._image_item = self.create_image(0, 0, anchor="nw")
        # Optional on_drop_out(x, y, r, vy, cell) in pixels: a drop about to leave the bar
        # is handed over (to keep falling below it) instead of being cut off by the bar's edge.
        self.on_drop_out = None
        self.bind("<Configure>", self._on_resize)

    def _on_resize(self, event):
        cell = _slime_bar_cell(event.width)
        cols = max(20, event.width // cell + 1)
        if cols == self._cols and cell == self.CELL:
            return
        if cell != self.CELL:
            self.CELL = cell
            self.configure(height=self.ROWS * cell)
        self._cols = cols
        self._goo = SlimeBanner(cols, self.ROWS, ACCENT, BLACK, self._bg, seed=7, floor=False, res=_slime_res(cell))
        self._dirty = True
        self.render()

    def splash(self, x_px):
        """Splash the bar at a pixel x (e.g. under a button that was just pressed)."""
        if self._goo is not None:
            self._goo.splash(x_px / self.CELL)

    def plop(self, x_px):
        """A blob of goo dropped back into the bar at pixel x: a small ripple."""
        if self._goo is not None:
            self._goo.kick(x_px / self.CELL, 1.4)

    def step(self):
        """Advance one frame; returns True if anything changed."""
        if self._goo is None:
            return False
        self._goo.step(ANIM_DT)
        if self.on_drop_out is not None:
            c = self.CELL
            for d in self._goo.drops:
                if "link" not in d and d["y"] + d["r"] > self.ROWS - 1.2:
                    d["link"] = self.on_drop_out(d["x"] * c, d["y"] * c, d["r"] * c, d["vy"] * c, c // self._goo.res)
                if d.get("link"):
                    # The handed-over drop is drawn below the bar, but the bar covers that spot, so the
                    # bar keeps drawing the drop's top, kept in step with the falling copy, until it is out.
                    d["y"] = d["link"]["y"] / c
        self._dirty = True
        return True

    def render(self):
        if not self._dirty or self._goo is None:
            return
        self._dirty = False
        frame = self._goo.render()
        _blit(self, self._image_item, frame, self.CELL // self._goo.res)


class GooMarker(tkinter.Canvas):
    """The open tab's marker: a small slime blob. Switching tabs, its front races to
    the new tab and the back follows a moment later, so it stretches thin like goo
    and snaps back into a blob."""
    CELL = 2

    def __init__(self, master, width, bg):
        self._cols, self._rows = -(-width // self.CELL), 6
        self._half = 5.5  # half the blob's width in cells; set to the tab label's width
        super().__init__(master, width=self._cols * self.CELL, height=self._rows * self.CELL, bg=bg,
                         highlightthickness=0, borderwidth=0)
        self._cel = GooCel(ACCENT, BLACK)
        self._backdrop = Image.new("RGB", (self._cols, self._rows), _rgb_tuple(bg))
        self._head = self._tail = None
        self._head_v = self._tail_v = 0.0
        self._target = 0.0
        self._after = None
        self._image_item = self.create_image(0, 0, anchor="nw")

    def move_to(self, x_px, animate=True, width_px=None):
        self._target = x_px / self.CELL
        if width_px:
            self._half = max(4.0, width_px / self.CELL / 2 - 1)
        if self._head is None or not animate:
            self._head = self._tail = self._target
            self._head_v = self._tail_v = 0.0
            self._render()
        elif self._after is None:
            self._tick()

    def _tick(self):
        self._after = None
        self._head_v = (self._head_v + (self._target - self._head) * 0.3) * 0.55
        self._head += self._head_v
        self._tail_v = (self._tail_v + (self._head - self._tail) * 0.09) * 0.72  # the back lags behind
        self._tail += self._tail_v
        self._render()
        if max(abs(self._target - self._head), abs(self._head - self._tail), abs(self._tail_v)) > 0.05:
            self._after = self.after(16, self._tick)
        else:
            self._head = self._tail = self._target
            self._render()

    def _render(self):
        ss, mid = GooCel.SS, self._rows / 2
        soft, draw = self._cel.canvas((self._cols, self._rows))
        head, tail = self._head, self._tail
        gap = abs(head - tail)
        full = self._half
        for x, half in ((head, full), (tail, max(2.5, full - gap * 0.08))):
            draw.rounded_rectangle(((x - half) * ss, (mid - 1.3) * ss, (x + half) * ss, (mid + 1.3) * ss),
                                   radius=1.3 * ss, fill=255)
        bridge = max(0.5, 1.0 - gap * 0.02)  # the strand thins the further it stretches
        draw.rectangle((min(head, tail) * ss, (mid - bridge) * ss, max(head, tail) * ss, (mid + bridge) * ss), fill=255)
        frame = self._cel.shade(soft, self._backdrop, blur=0.7)
        _blit(self, self._image_item, frame, self.CELL)


class SpeechBubble(tkinter.Canvas):
    """The slime buddy's speech: a little blob of slime (same goo as the buttons) with
    drips hanging toward him, and text that types itself out a letter at a time, with
    short pauses on punctuation. Mimics the bits of CTkLabel the app uses:
    configure(text=) and cget("text")."""

    def __init__(self, master, font, bg, fill, border, fg, width_px=250):
        super().__init__(master, bg=bg, highlightthickness=0, borderwidth=0, width=10, height=10)
        self._font, self._bg, self._fill, self._border, self._fg = font, bg, fill, border, fg
        self._width_px, self._text, self._shown = width_px, "", 0
        self._box_item = None
        self._typing = self._hide_job = None
        self.on_show = self.on_hide = None
        # Optional: (width, height) -> (left, right) colors behind the box's top corners, when they
        # differ from bg (the box pokes up over a card), so the round corners blend in.
        self.top_bg = None
        self._text_item = self.create_text(2, 1, anchor="nw", font=font, fill=fg, width=width_px, justify="center")

    def configure(self, cnf=None, text=None, text_color=None, **kw):
        if cnf or kw:
            super().configure(cnf, **kw)
        if text is None or text == self._text:
            return
        self._text, self._shown = text, 0
        if self._typing:
            self.after_cancel(self._typing)
            self._typing = None
        self.itemconfigure(self._text_item, text="")
        if not text:
            if self.on_hide:
                self.on_hide()
            return
        # Size for the whole line up front, so the words don't shift while typing.
        self.itemconfigure(self._text_item, text=text)
        x0, y0, x1, y1 = self.bbox(self._text_item)
        self.itemconfigure(self._text_item, text="")
        # A soft box (same skin as the buttons, no outline) sized for the full line, with
        # a little pixel tail pointing down at him. The text is typed inside it, so the
        # letters never spill out while they appear.
        pad_x, pad_y, tail = 10, 5, 6
        width, box_h = x1 - x0 + 2 * pad_x, y1 - y0 + 2 * pad_y
        height = box_h + tail
        img = Image.new("RGB", (width, height), _rgb_tuple(self._bg))
        img.paste(_goo_skin_pil(width, box_h, self._fill, self._fill, self._bg, 8, rims=False), (0, 0))
        for side, top_bg in enumerate(self.top_bg(width, height) if self.top_bg else ()):
            if top_bg and top_bg != self._bg:
                top = _goo_skin_pil(width, box_h, self._fill, self._fill, top_bg, 8, rims=False)
                left = side * (width // 2)
                img.paste(top.crop((left, 0, left + width // 2 + side, box_h // 2)), (left, 0))
        draw, c, mid = ImageDraw.Draw(img), 3, width // 2
        for row, half in enumerate((3, 2, 1)):  # stepped pixel tail
            y = box_h - 3 + row * c
            draw.rectangle((mid - half * c, y, mid + half * c - 1, y + c - 1), fill=_rgb_tuple(self._fill))
        self._box_image = tkinter.PhotoImage(data=b"P6 %d %d 255\n" % img.size + img.tobytes(), format="PPM")
        if getattr(self, "_box_item", None) is None:
            self._box_item = self.create_image(0, 0, anchor="nw")
            self.tag_lower(self._box_item)
        self.itemconfigure(self._box_item, image=self._box_image)
        super().configure(width=width, height=height)
        self.coords(self._text_item, width // 2, pad_y - 1)
        self.itemconfigure(self._text_item, anchor="n")
        if self.on_show:
            self.on_show()
        self._type()

    config = configure

    def cget(self, key):
        return self._text if key == "text" else super().cget(key)

    def hide_after(self, ms):
        if self._hide_job:
            self.after_cancel(self._hide_job)
        self._hide_job = self.after(ms, lambda: self.configure(text=""))

    def _type(self):
        self._typing = None
        self._shown += 1
        self.itemconfigure(self._text_item, text=self._text[:self._shown])
        if self._shown < len(self._text):
            last = self._text[self._shown - 1]
            self._typing = self.after(200 if last in ".!?" else 90 if last == "," else 35, self._type)


def _install_auto_scrollbars():
    """Scrolling pages only show their scrollbar when there's something to scroll."""
    if getattr(ctk.CTkScrollableFrame, "_goo_auto", False):
        return
    ctk.CTkScrollableFrame._goo_auto = True
    original = ctk.CTkScrollableFrame.__init__

    def init(self, *args, **kwargs):
        original(self, *args, **kwargs)

        def follow(top, bottom):
            # Runs whenever the visible part changes (that's how the scrollbar is told).
            self._scrollbar.set(top, bottom)
            if not getattr(self, "_goo_fit_pending", False):  # set() can re-enter; decide once, settled
                self._goo_fit_pending = True
                self.after_idle(settle)

        def settle():
            self._goo_fit_pending = False
            top, bottom = self._parent_canvas.yview()
            fits = top <= 0.0 and bottom >= 1.0
            bar = self._scrollbar
            if fits == getattr(bar, "_goo_hidden", False):
                return
            # Tk can leave a removed scrollbar drawn where it was, so it's also parked off-screen.
            if fits:
                bar.grid_remove()
                bar.place(x=-10000, y=-10000)
            else:
                bar.place_forget()
                bar.grid()
            bar._goo_hidden = fits
        self._parent_canvas.configure(yscrollcommand=follow)
        relayout = self._create_grid

        def create_grid():  # CTk re-adds the scrollbar when it redoes its layout
            relayout()
            follow(*self._parent_canvas.yview())
        self._create_grid = create_grid
    ctk.CTkScrollableFrame.__init__ = init
