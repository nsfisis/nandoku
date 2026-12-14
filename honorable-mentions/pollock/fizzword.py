#!/usr/bin/env python3
"""`FIZZBUZZ` の文字を皿に浮かべる。乾板と現像液の関係で書く。

周長 3:5 の 2 本のリングが、それぞれ毎周パルスを吐く。両者は 15 周期に一度
だけ同時に反応室へ届く。そのとき初めて第三色（琥珀）が生まれ、文字室へ流れ込む。

文字室には**潜像**が置いてある。触媒が字の形に敷かれ、赤の滴が字の中で待つ。
琥珀が届けば界面が沈殿して字が浮かぶ。届かなければ赤は広がって消えるだけで、
**皿には何も残らない**。写真の乾板と現像液と同じ関係である。

字形そのものは定数である（`print("FizzBuzz")` の文字列と同じ立場）。
計算が決めるのは、それを現像するかどうかである。
"""
import os

import numpy as np

import font5x7
import ink_geometry_current as ink
import interpreter as it
import ring_current as rc
from compile_sample import compile_walls
from crossing_current import build_tapered_crossing

HALF = rc.HALF
RADIUS = 30
SEP = 48
TAPER = 100
DROP_R = 8
UNIT = 249
STRAIGHT_A, PERIOD_A = 300, 3 * UNIT      # 747
STRAIGHT_B, PERIOD_B = 549, 5 * UNIT      # 1245
BRANCH = 260                              # 枝（室までの水路）の長さ
BLOCK = dict(arm_half=5, chamber_half=40, taper=50, margin=10)
BLOCK_SIZE = 2 * (BLOCK["chamber_half"] + BLOCK["taper"]
                  + BLOCK["margin"]) + 1   # 201
SAMPLE = os.path.join("samples", "fizzword.drops")


def build_unit(straight, mirror=False):
    """タップ付きリング + 室へ向かう短い枝。mirror なら枝が右へ出る。"""
    ring, seed, cy, (x0, x1) = rc.build_ring(RADIUS, straight)
    hr, wr = ring.shape
    height = hr + SEP + 40
    width = BRANCH + wr
    wall = np.ones((height, width), dtype=bool)
    wall[:hr, BRANCH:] = ring
    yb = cy + RADIUS
    ys = yb + SEP

    def carve(x, centre, w=2 * HALF + 1):
        h = max(1, int(round(w / 2)))
        wall[max(0, int(round(centre) - h)):
             min(height, int(round(centre) + h)), x] = False

    # Y 字は幹側（細い側）を右に置く。逆だと合流点が急拡大になり波が死ぬ。
    xr = BRANCH + x1 - 40
    xl = xr - TAPER
    for i in range(TAPER):
        rr = (TAPER - 1 - i) / TAPER
        carve(xl + i, yb)
        carve(xl + i, yb + rr * SEP)
    for x in range(0, xl):
        carve(x, ys)

    seed = (seed[0], seed[1] + BRANCH)
    if mirror:
        wall = np.fliplr(wall)
        seed = (seed[0], width - 1 - seed[1])
    return wall, seed, ys, width, height


def glyph_mask(text, scale, pad):
    advance = (font5x7.WIDTH + 1) * scale
    width = advance * len(text) + 2 * pad
    height = font5x7.HEIGHT * scale + 2 * pad
    mask = np.zeros((height, width), dtype=bool)
    for index, char in enumerate(text):
        for r, row in enumerate(font5x7.GLYPHS[char]):
            for c, bit in enumerate(row):
                if bit == "1":
                    mask[pad + r * scale:pad + (r + 1) * scale,
                         pad + index * advance + c * scale:
                         pad + index * advance + (c + 1) * scale] = True
    return mask


def rot90(wall, point):
    """盤面を 90 度回して、点の座標も一緒に移す。媒質は等方なので回転は厳密。"""
    marker = np.zeros(wall.shape, dtype=np.int32)
    marker[point[0], point[1]] = 1
    turned = np.rot90(wall, k=1)
    moved = np.rot90(marker, k=1)
    ys, xs = np.where(moved == 1)
    return turned, (int(ys[0]), int(xs[0]))


def assemble(text="FIZZBUZZ", scale=24, pad=40, wedge=400, room_pad=30):
    """[リングA(反転)]—[室]—楔—[字]  と、室の上へ [リングB(回転)]。"""
    block, _ = build_tapered_crossing(**BLOCK)
    half = BLOCK["chamber_half"]

    ua, sa, ysa, wa, ha = build_unit(STRAIGHT_A, mirror=True)    # 枝が右へ出る
    ub, sb, ysb, wb, hb = build_unit(STRAIGHT_B, mirror=False)
    ub, sb = rot90(ub, sb)                                       # 枝が下へ出る
    hb2, wb2 = ub.shape
    # 回転後の枝の x は式で置かない。np.rot90 の対応を取り違えると 69 セル
    # ずれて室に繋がらない（実際にそうなった）。下端で開いている列から測る。
    bottom = np.where(~ub[-1])[0]
    assert len(bottom), "回転後に枝が下端へ出ていない"
    xsb = int(round(bottom.mean()))

    glyph = glyph_mask(text, scale, pad)
    gh, gw = glyph.shape
    room_h = gh + 2 * room_pad

    # 縦: リングB(回転) の下に室。横: リングA の右に室、その右へ楔と字。
    top = 0
    cy = hb2 + half + 20                       # 室の中心 y
    x_block = wa                               # 室の左端
    cx = x_block + BLOCK_SIZE // 2             # 室の中心 x
    height = cy + max(BLOCK_SIZE // 2, room_h // 2) + 40
    width = x_block + BLOCK_SIZE + wedge + gw + 60
    wall = np.ones((height, width), dtype=bool)

    dy_a = cy - ysa                            # リングA を室の腕へ揃える
    wall[dy_a:dy_a + ha, :wa] = ua
    dx_b = cx - xsb                            # リングB を室の上腕へ揃える
    wall[top:top + hb2, dx_b:dx_b + wb2] = ub

    by = cy - BLOCK_SIZE // 2
    wall[by:by + BLOCK_SIZE, x_block:x_block + BLOCK_SIZE] = block
    # 室の右壁を取り払い、楔へ直に開く
    wall[cy - half:cy + half + 1, cx:x_block + BLOCK_SIZE] = False
    rx = x_block + BLOCK_SIZE
    for i in range(wedge):
        h = int(round(half + (room_h // 2 - half) * (i + 1) / wedge))
        wall[cy - h:cy + h + 1, rx + i] = False
    wall[cy - room_h // 2:cy + room_h // 2 + 1, rx + wedge:width - 20] = False

    full = np.zeros((height, width), dtype=bool)
    gx, gy = rx + wedge + 10, cy - gh // 2
    full[gy:gy + gh, gx:gx + gw] = glyph

    seed_a = (sa[0] + dy_a, sa[1])
    seed_b = (sb[0] + top, sb[1] + dx_b)
    return dict(wall=wall, glyph=full, seed_a=seed_a, seed_b=seed_b,
                cy=cy, cx=cx, gx=gx, gw=gw, shape=(width, height))
