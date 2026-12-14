#!/usr/bin/env python3
"""実験データから現在の進捗を一枚の画像にする（外部画像ライブラリ不要）。"""
import base64
import struct
import zlib
from pathlib import Path

import numpy as np

from crossing_current import (FRAC, build_abrupt_crossing,
                              build_tapered_crossing)
from medium import Medium


OUT_DIR = Path("artifacts")
PANEL = 520
CANVAS_W = 1160
CANVAS_H = 1260

BG = np.array([12, 17, 24], dtype=np.uint8)
WALL = np.array([31, 40, 52], dtype=np.uint8)
OPEN = np.array([218, 222, 211], dtype=np.uint8)
RED = np.array([231, 72, 79], dtype=np.uint8)
BLUE = np.array([43, 155, 214], dtype=np.uint8)
GOLD = np.array([245, 184, 65], dtype=np.uint8)
WHITE = np.array([250, 246, 229], dtype=np.uint8)


def png_bytes(rgb):
    height, width, _ = rgb.shape

    def chunk(kind, data):
        body = kind + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xffffffff))

    raw = b"".join(b"\x00" + row.tobytes() for row in rgb)
    return (b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height,
                                          8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw, 9))
            + chunk(b"IEND", b""))


def write_png(path, rgb):
    path.write_bytes(png_bytes(rgb))


def resize_nearest(image, size=PANEL):
    ys = np.linspace(0, image.shape[0] - 1, size).astype(int)
    xs = np.linspace(0, image.shape[1] - 1, size).astype(int)
    return image[ys][:, xs]


def blend(image, mask, color, alpha=1.0):
    if alpha == 1.0:
        image[mask] = color
    else:
        image[mask] = (image[mask] * (1 - alpha)
                       + color * alpha).astype(np.uint8)


def base_image(wall):
    image = np.empty((*wall.shape, 3), dtype=np.uint8)
    image[:] = OPEN
    image[wall] = WALL
    return image


def trace_single(wall, source):
    medium = Medium(wall, FRAC)
    medium.excite(source)
    trail = np.zeros(wall.shape, dtype=bool)
    for _ in range(2 * max(wall.shape)):
        trail |= medium.excited()
        if not medium.alive():
            break
        medium.step()
    return trail


def run_pair(wall, red_source, blue_source):
    red = Medium(wall, FRAC)
    blue = Medium(wall, FRAC)
    red.excite(red_source)
    blue.excite(blue_source)
    red_trail = np.zeros(wall.shape, dtype=bool)
    blue_trail = np.zeros(wall.shape, dtype=bool)
    deposit = np.zeros(wall.shape, dtype=bool)
    best_score = -1
    best_red = best_blue = None

    for _ in range(2 * max(wall.shape)):
        red_now = red.excited()
        blue_now = blue.excited()
        red_trail |= red_now
        blue_trail |= blue_now
        deposit |= red_now & blue_now
        score = int((red_now & blue_now).sum())
        if score > best_score:
            best_score = score
            best_red = red_now.copy()
            best_blue = blue_now.copy()
        if not red.alive() and not blue.alive():
            break
        red.step()
        blue.step()
    return red_trail, blue_trail, best_red, best_blue, deposit


def make_panels():
    abrupt_wall, abrupt_ports = build_abrupt_crossing()
    abrupt_trail = trace_single(abrupt_wall, abrupt_ports["L"])
    panel_a = base_image(abrupt_wall)
    blend(panel_a, abrupt_trail, RED, 0.9)

    wall, ports = build_tapered_crossing()
    red_trail, blue_trail, red_now, blue_now, deposit = run_pair(
        wall, ports["L"], ports["T"])

    panel_b = base_image(wall)
    blend(panel_b, red_trail, RED, 0.82)
    blend(panel_b, blue_trail, BLUE, 0.82)
    blend(panel_b, red_trail & blue_trail, WHITE, 0.85)

    panel_c = base_image(wall)
    blend(panel_c, deposit, GOLD, 0.38)
    blend(panel_c, red_now, RED)
    blend(panel_c, blue_now, BLUE)
    blend(panel_c, red_now & blue_now, WHITE)

    panel_d = base_image(wall)
    blend(panel_d, ~wall, np.array([53, 58, 61], dtype=np.uint8), 0.72)
    blend(panel_d, deposit, GOLD)

    return [resize_nearest(panel) for panel in
            (panel_a, panel_b, panel_c, panel_d)], resize_nearest(panel_d, 900)


def compose(panels):
    canvas = np.empty((CANVAS_H, CANVAS_W, 3), dtype=np.uint8)
    canvas[:] = BG
    positions = [(40, 105), (600, 105), (40, 685), (600, 685)]
    for panel, (x, y) in zip(panels, positions):
        canvas[y:y + PANEL, x:x + PANEL] = panel
        canvas[y:y + 4, x:x + PANEL] = GOLD
    return canvas


def write_labeled_svg(path, composite_png):
    encoded = base64.b64encode(composite_png).decode("ascii")
    labels = [
        (40, 94, "A  ABRUPT CROSSING — WAVE STOPS"),
        (600, 94, "B  TAPERED CROSSING — STRAIGHT ONLY"),
        (40, 674, "C  TWO-COLOR WAVES AT COLLISION"),
        (600, 674, "D  PERMANENT PRECIPITATE — OUTPUT"),
    ]
    text = "\n".join(
        f'<text x="{x}" y="{y}" class="label">{label}</text>'
        for x, y, label in labels)
    svg = f'''<svg xmlns="http://www.w3.org/2000/svg" width="{CANVAS_W}"
 viewBox="0 0 {CANVAS_W} {CANVAS_H}">
<style>
  .title {{ fill:#faf6e5; font:700 27px sans-serif; letter-spacing:1px }}
  .label {{ fill:#dfe5e8; font:600 15px sans-serif; letter-spacing:.5px }}
  .legend {{ fill:#bac4ca; font:14px sans-serif }}
</style>
<image width="{CANVAS_W}" height="{CANVAS_H}"
 href="data:image/png;base64,{encoded}"/>
<text x="40" y="48" class="title">EXCITABLE-MEDIUM LANGUAGE — CURRENT PROGRESS</text>
<text x="40" y="74" class="legend">theta=26%  |  red: L to R  |  blue: T to B  |  gold: irreversible trace</text>
{text}
</svg>'''
    path.write_text(svg, encoding="utf-8")


def main():
    OUT_DIR.mkdir(exist_ok=True)
    panels, deposit = make_panels()
    composite = compose(panels)
    png_path = OUT_DIR / "current_progress.png"
    svg_path = OUT_DIR / "current_progress_labeled.svg"
    deposit_path = OUT_DIR / "deposit_output.png"
    data = png_bytes(composite)
    png_path.write_bytes(data)
    write_labeled_svg(svg_path, data)
    write_png(deposit_path, deposit)
    print(png_path)
    print(svg_path)
    print(deposit_path)


if __name__ == "__main__":
    main()
