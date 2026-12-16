#!/usr/bin/env python3
"""Generate the theme/ folder: background, icons, fonts and theme.txt.

usage: build_theme.py [--title TEXT] [--accent RRGGBB] [--font FILE.ttf]

Needs Pillow and rsvg-convert. Only needed to change the look; the generated
files are already in the repository.
"""
import argparse
import random
import struct
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

THEME = Path(__file__).resolve().parent.parent / "theme"
TEXT, MUTED, DANGER = "#e8e4dc", "#8b939c", "#cf7a68"
DARK, LIGHT = (19, 23, 28), (32, 39, 46)  # background gradient

ICONS = {
    "ram": '<path d="M3 7h18v9H3zM7 10v3M12 10v3M17 10v3M6 16v3M10 16v3M14 16v3M18 16v3"/>',
    "disk": '<rect x="4" y="3" width="16" height="18" rx="2"/><circle cx="12" cy="10" r="4"/><path d="M12 10h.01M8 18h3"/>',
    "wipe": '<path d="M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14M10 11v6M14 11v6"/>',
    "net": '<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c3 3 3.5 6 3.5 9s-.5 6-3.5 9c-3-3-3.5-6-3.5-9s.5-6 3.5-9z"/>',
    "rescue": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="3.8"/><path d="M5.6 5.6l3.7 3.7M14.7 14.7l3.7 3.7M18.4 5.6l-3.7 3.7M9.3 14.7l-3.7 3.7"/>',
    "shell": '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M7 9l3 3-3 3M12.5 15H17"/>',
    "disc": '<circle cx="12" cy="12" r="9"/><circle cx="12" cy="12" r="2.5"/><path d="M12 6a6 6 0 0 1 6 6"/>',
    "windows": '<rect x="4" y="4" width="7" height="7"/><rect x="13" y="4" width="7" height="7"/><rect x="4" y="13" width="7" height="7"/><rect x="13" y="13" width="7" height="7"/>',
    "linux": '<path d="M8.5 9V6.5a3.5 3.5 0 0 1 7 0V9c0 2 3 4 3 7.5 0 3-2.5 4.5-6.5 4.5s-6.5-1.5-6.5-4.5C5.5 13 8.5 11 8.5 9zM10.5 7h.01M13.5 7h.01M10.5 9.5l1.5 1 1.5-1"/>',
    "bsd": '<rect x="3" y="4" width="18" height="7" rx="1.5"/><rect x="3" y="13" width="18" height="7" rx="1.5"/><path d="M7 7.5h.01M7 16.5h.01M11 7.5h6M11 16.5h6"/>',
    "android": '<rect x="7" y="3" width="10" height="18" rx="2"/><path d="M11 18h2"/>',
    "virt": '<path d="M12 3l9 4.5-9 4.5-9-4.5zM3 12l9 4.5 9-4.5M3 16.5L12 21l9-4.5"/>',
}


def load_font(path, size, weight):
    font = ImageFont.truetype(path, size, layout_engine=ImageFont.Layout.BASIC)
    try:
        axes = font.get_variation_axes()
    except OSError:
        return font  # not a variable font
    values = []
    for axis in axes:
        name = axis["name"].decode() if isinstance(axis["name"], bytes) else axis["name"]
        want = {"Weight": weight, "Optical Size": size}.get(name, axis["default"])
        values.append(min(axis["maximum"], max(axis["minimum"], want)))
    font.set_variation_by_axes(values)
    return font


def write_pf2(font, size, name, path):
    """Write a GRUB bitmap font. GRUB has no anti-aliasing, so glyphs are 1 bit per pixel."""
    codes = [*range(32, 127), *range(160, 256), 0x2013, 0x2014, 0x2018, 0x2019, 0x201C, 0x201D, 0x2022, 0x2026]
    glyphs, ascent, descent, max_w, max_h = [], 0, 0, 0, 0
    for code in codes:
        char = chr(code)
        left, top, right, bottom = font.getbbox(char, mode="1", anchor="ls")
        w, h = max(0, right - left), max(0, bottom - top)
        bits = bytearray((w * h + 7) // 8)
        if w and h:
            image = Image.new("1", (w, h), 0)
            draw = ImageDraw.Draw(image)
            draw.fontmode = "1"
            draw.text((-left, -top), char, font=font, fill=1, anchor="ls")
            pixels = image.load()
            for i in range(w * h):
                if pixels[i % w, i // w]:
                    bits[i >> 3] |= 128 >> (i & 7)
            ascent, descent = max(ascent, -top), max(descent, bottom)
        advance = round(font.getlength(char, mode="1"))
        glyphs.append(struct.pack(">HHhhh", w, h, left if w else 0, -bottom if h else 0, advance) + bytes(bits))
        max_w, max_h = max(max_w, w), max(max_h, h)

    def section(tag, data):
        return tag + struct.pack(">I", len(data)) + data

    head = section(b"FILE", b"PFF2") + section(b"NAME", name.encode() + b"\0")
    head += section(b"FAMI", b"Passepartout\0") + section(b"WEIG", b"normal\0") + section(b"SLAN", b"normal\0")
    for tag, value in ((b"PTSZ", size), (b"MAXW", max_w), (b"MAXH", max_h), (b"ASCE", ascent), (b"DESC", descent)):
        head += section(tag, struct.pack(">H", value))
    offset = len(head) + 8 + 9 * len(codes) + 8
    index = b""
    for code, glyph in zip(codes, glyphs):
        index += struct.pack(">IBI", code, 0, offset)
        offset += len(glyph)
    path.write_bytes(head + section(b"CHIX", index) + b"DATA\xff\xff\xff\xff" + b"".join(glyphs))


def draw_background(accent):
    """Dithered diagonal gradient with faint disk-platter arcs."""
    random.seed(4)
    w, h, scale = 1920, 1080, 2
    arcs = Image.new("L", (w * scale, h * scale), 0)
    draw = ImageDraw.Draw(arcs)
    cx, cy = 1790 * scale, 1010 * scale
    rings = [(46, 60)] + [(r, max(0, 46 - i * 3)) for i, r in enumerate(range(150, 1150, 62))]
    for radius, strength in rings:
        r = radius * scale
        draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=strength, width=3)
    arc = arcs.resize((w, h), Image.LANCZOS).load()
    image = Image.new("RGB", (w, h))
    pixels = image.load()
    for y in range(h):
        for x in range(w):
            t, noise, k = x / w * 0.45 + y / h * 0.55, random.random(), arc[x, y] / 255
            pixels[x, y] = tuple(int(a + (b - a) * t + (c - a) * k + noise) for a, b, c in zip(DARK, LIGHT, accent))
    image.save(THEME / "background.png")


def draw_parts(title, font_path, accent):
    image = Image.new("RGBA", (800, 84), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    draw.text((0, 36), title, font=load_font(font_path, 42, 600), fill=TEXT, anchor="lm")
    draw.rectangle((2, 76, 46, 78), fill=accent)
    image.save(THEME / "title.png")

    s = 4
    bar = Image.new("RGBA", (400 * s, 44 * s), (0, 0, 0, 0))
    draw = ImageDraw.Draw(bar)
    draw.rounded_rectangle((0, 0, 400 * s - 1, 44 * s - 1), 8 * s, fill=(52, 62, 73))
    draw.rounded_rectangle((0, 10 * s, 3 * s, 34 * s), 6, fill=accent)
    bar = bar.resize((400, 44), Image.LANCZOS)
    for part, box in {"w": (0, 0, 12, 44), "c": (100, 0, 108, 44), "e": (388, 0, 400, 44)}.items():
        bar.crop(box).save(THEME / f"select_{part}.png")

    for part in "nsc":
        Image.new("RGBA", (6, 6), (139, 147, 156, 255)).save(THEME / f"slider_{part}.png")
    for part in ("c", "n", "s", "e", "w", "ne", "nw", "se", "sw"):
        Image.new("RGBA", (8, 8), (24, 29, 35, 245)).save(THEME / f"terminal_box_{part}.png")


def draw_icons(accent_hex):
    for name, shape in ICONS.items():
        color = DANGER if name == "wipe" else accent_hex
        svg = (f'<svg xmlns="http://www.w3.org/2000/svg" width="24" height="24" fill="none" stroke="{color}" '
               f'stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round">{shape}</svg>')
        subprocess.run(["rsvg-convert", "-o", THEME / "icons" / f"{name}.png"], input=svg.encode(), check=True)


def label(variable, left, top, color, align="left"):
    return f'''
+ label {{
  text = "{variable}"
  left = {left}
  top = {top}
  width = {"36%" if align == "right" else "86%"}
  height = 24
  align = "{align}"
  color = "{color}"
  font = "Passepartout Small 16"
}}
'''


def write_theme(accent_hex):
    text = f'''# Passepartout, a quiet dark theme for Ventoy. Generated by tools/build_theme.py
desktop-image: "background.png"
desktop-image-scale-method: "crop"
title-text: ""
message-font: "Passepartout Small 16"
message-color: "{TEXT}"
terminal-font: "Unknown Regular 16"
terminal-box: "terminal_box_*.png"

+ image {{
  left = 10%
  top = 11%
  width = 800
  height = 84
  file = "title.png"
}}

+ boot_menu {{
  left = 10%-16
  top = 11%+118
  width = 66%
  height = 70%-118
  item_font = "Passepartout Menu 21"
  selected_item_font = "Passepartout Menu 21"
  item_color = "#b9bec4"
  selected_item_color = "#f6f2ea"
  item_height = 44
  item_spacing = 4
  item_padding = 6
  icon_width = 24
  icon_height = 24
  item_icon_space = 14
  selected_item_pixmap_style = "select_*.png"
  scrollbar = true
  scrollbar_width = 6
  scrollbar_thumb = "slider_*.png"
}}

+ progress_bar {{
  id = "__timeout__"
  text = "@TIMEOUT_NOTIFICATION_SHORT@"
  left = 60%
  top = 93%
  width = 36%
  height = 20
  font = "Passepartout Small 16"
  text_color = "{MUTED}"
}}
'''
    text += label("@VTOY_HOTKEY_TIP@", "10%", "93%", MUTED)
    # Ventoy shows these only while the matching boot mode is switched on.
    modes = ("ISO_UEFI_DRV", "MEM_DISK", "ISO_RAW", "GRUB2_MODE", "WIMBOOT_MODE")
    for row, mode in enumerate(modes):
        text += label(f"@VTOY_{mode}@", "60%", f"4%+{row * 24}", accent_hex, "right")
    (THEME / "theme.txt").write_text(text)


def main():
    parser = argparse.ArgumentParser(description="Generate the theme folder.")
    parser.add_argument("--title", default="Passepartout")
    parser.add_argument("--accent", default="d6aa6c", help="accent color as RRGGBB")
    parser.add_argument("--font", default="/usr/share/fonts/Adwaita/AdwaitaSans-Regular.ttf")
    args = parser.parse_args()
    accent_hex = "#" + args.accent.lstrip("#")
    accent = tuple(bytes.fromhex(accent_hex[1:]))

    for folder in ("icons", "fonts"):
        (THEME / folder).mkdir(parents=True, exist_ok=True)
    write_pf2(load_font(args.font, 21, 500), 21, "Passepartout Menu 21", THEME / "fonts" / "menu.pf2")
    write_pf2(load_font(args.font, 16, 450), 16, "Passepartout Small 16", THEME / "fonts" / "small.pf2")
    draw_background(accent)
    draw_parts(args.title, args.font, accent)
    draw_icons(accent_hex)
    write_theme(accent_hex)
    print(f"theme written to {THEME}")


if __name__ == "__main__":
    main()
