#!/usr/bin/env python3
"""`FIZZBUZZ` の文字を、二つの波の一致でだけ皿に浮かべる。

字形は触媒の滴だけが持つ。触媒の外では反応が起きないので、沈殿は字から
1 セルもはみ出さない（適合率 1.000）。波が片方しか来なければ 2 色そろわず、
反応は起きない —— **皿には何も残らない**。

字形そのものは定数である（`print("FizzBuzz")` の文字列と同じ立場）。
計算が決めるのは、それを現像するかどうかである。

  python3 fizzword_emit.py
"""
import os
import sys

import numpy as np

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__))))
import interpreter as it
import ink_geometry_current as ink
import font5x7
from compile_sample import compile_walls
from crossing_current import build_tapered_crossing

BLOCK = dict(arm_half=5, chamber_half=40, taper=50, margin=10)
SIZE = 2 * (BLOCK["chamber_half"] + BLOCK["taper"] + BLOCK["margin"]) + 1
DROP_R = 8
CAT_STRIDE = 5
SCALE = 24
PAD = 40
WEDGE = 400
ROOM_PAD = 30
OFFSET = 89          # 青を遅らせて前線を揃える。許容は ±1 歩。
                     # 生の壁配列では 96 だった。壁を黒滴で描くと幾何が僅かに
                     # 変わり（塗れた壁は意図の 99.94%）、7 歩ずれる。だから
                     # この値は **書き出した .drops で** 測らなければならない。
SAMPLE = os.path.join("samples", "fizzword.drops")


def glyph_mask(text, scale=SCALE, pad=PAD):
    advance = (font5x7.WIDTH + 1) * scale
    width = advance * len(text) + 2 * pad
    height = font5x7.HEIGHT * scale + 2 * pad
    mask = np.zeros((height, width), dtype=bool)
    for index, char in enumerate(text):
        left = pad + index * advance
        for r, row in enumerate(font5x7.GLYPHS[char]):
            for c, bit in enumerate(row):
                if bit == "1":
                    mask[pad + r * scale:pad + (r + 1) * scale,
                         left + c * scale:left + (c + 1) * scale] = True
    return mask


def build(text="FIZZBUZZ"):
    glyph = glyph_mask(text)
    gh, gw = glyph.shape
    room_h = gh + 2 * ROOM_PAD
    height = max(SIZE, room_h) + 40
    width = 20 + SIZE + WEDGE + gw + 60
    wall = np.ones((height, width), dtype=bool)
    dy = (height - SIZE) // 2
    centre = dy + SIZE // 2
    half = BLOCK["chamber_half"]
    wall[dy:dy + SIZE, 20:20 + SIZE] = build_tapered_crossing(**BLOCK)[0]
    # 室の右壁を取り払い、楔へ直に開く
    wall[centre - half:centre + half + 1, 20 + SIZE // 2:20 + SIZE] = False
    rx = 20 + SIZE
    # 楔: 前線が常に全高を占めるよう、室の開口から字の高さへ緩やかに広げる。
    # ここを段差にすると波の端が自由になり、端から縮んで消える。
    for i in range(WEDGE):
        h = int(round(half + (room_h // 2 - half) * (i + 1) / WEDGE))
        wall[centre - h:centre + h + 1, rx + i] = False
    wall[centre - room_h // 2:centre + room_h // 2 + 1,
         rx + WEDGE:width - 20] = False

    full = np.zeros((height, width), dtype=bool)
    gx, gy = rx + WEDGE + 10, centre - gh // 2
    full[gy:gy + gh, gx:gx + gw] = glyph
    yy, xx = np.indices((height, width))
    # 触媒は円盤が字からはみ出さない中心にだけ置く。だから適合率が 1.000 になる。
    cat = ink.valid_drop_centers(full, DROP_R) \
        & (yy % CAT_STRIDE == 0) & (xx % CAT_STRIDE == 0)
    ports = {"A": ("R", 24, centre, 0),
             "B": ("B", 20 + SIZE // 2, dy + 24, OFFSET)}
    return wall, full, cat, ports, (width, height), gx


def emit(text="FIZZBUZZ"):
    wall, glyph, cat, ports, shape, gx = build(text)
    black, _ = compile_walls(wall)
    drops = [("K", x, y, 0) for x, y in black]
    drops += [("C", int(x), int(y), 0) for y, x in np.argwhere(cat)]
    return shape, drops, ports, glyph, gx


def write_sample(path=SAMPLE, text="FIZZBUZZ"):
    shape, drops, ports, glyph, gx = emit(text)
    width, height = shape
    steps = width + 300
    counts = {}
    for ink_, *_ in drops:
        counts[ink_] = counts.get(ink_, 0) + 1
    lines = [
        f'# "{text}" を、二つの波の一致でだけ皿に浮かべる。',
        "#",
        "# 字形は触媒の滴だけが持つ。触媒の外では反応が起きないので、沈殿は字から",
        "# 1 セルもはみ出さない。波が片方しか来なければ 2 色そろわず反応しない ——",
        "# **皿には何も残らない**。写真の乾板と現像液と同じ関係である。",
        "#",
        "# 字形そのものは定数である（`print(\"FizzBuzz\")` の文字列と同じ立場）。",
        "# 計算が決めるのは、それを現像するかどうかである。",
        "#",
        "# 楔が要る理由: 波は自由端を持つと端から縮んで消える。室の開口から字の",
        "# 高さへ壁を緩やかに広げ、前線が常に全高を占めるようにしてある。段差に",
        f"# すると必ず死ぬ（漏斗を長さ 500・出口幅 240 にしても死んだ）。",
        "#",
        f"# 青を {OFFSET} 歩遅らせてあるのは、上腕と左腕で経路長が違うため。",
        "# 前線は平行な平面になるので、一点で揃えれば字の全域で揃う。許容は ±1 歩。",
        "#",
        f"# 黒 {counts.get('K', 0)} / 触媒 {counts.get('C', 0)}  合計 {len(drops)} 滴",
        "#",
        "#   python3 interpreter.py samples/fizzword.drops --in A=1 --in B=1",
        "#",
        f"# STEPS {steps}",
        "",
        f"CANVAS {width} {height}",
        "",
        "# --- 黒（不動壁）: 反応室・楔・字の置き場 ---",
    ]
    lines += [f"DROP K {x} {y} {t}" for i, x, y, t in drops if i == "K"]
    lines += ["", "# --- 触媒: 字の形にだけ敷く。ここでしか沈殿は起きない ---"]
    lines += [f"DROP C {x} {y} {t}" for i, x, y, t in drops if i == "C"]
    lines += ["", "# --- 入力: 二つそろったときだけ字が現れる ---"]
    for name, (colour, x, y, t) in sorted(ports.items()):
        lines.append(f"IN {name} {colour} {x} {y} {t}")
    lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path, shape, glyph, steps


def main():
    path, shape, glyph, steps = write_sample()
    size = os.path.getsize(path) / 1024 / 1024
    print(f"{path}  {shape[0]}×{shape[1]}  {size:.2f} MB  {steps} 歩")
    with open(path, encoding="utf-8") as handle:
        width, height, base, ports = it.parse(handle.read())
    print(f"\n{'A':>2} {'B':>2} | {'沈殿':>7} {'字の中':>7} | {'適合':>6} {'再現':>6} | 判定")
    print("-" * 58)
    ok = True
    for a in (0, 1):
        for b in (0, 1):
            extra, _ = it.resolve_inputs(ports, {"A": a, "B": b})
            result = it.execute(width, height, base + extra, max_steps=steps)
            deposit = result["deposit"]
            total = int(deposit.sum())
            inside = int((deposit & glyph).sum())
            prec = inside / max(1, total)
            rec = inside / max(1, int(glyph.sum()))
            want = a and b
            good = (total > 0) == bool(want) and (prec == 1.0 if want else True)
            ok &= good
            print(f"{a:>2} {b:>2} | {total:>7} {inside:>7} | {prec:>6.3f} {rec:>6.3f} |"
                  f" {'字が現れる' if want else '何も残らない':>12} {'OK' if good else 'NG'}",
                  flush=True)
            if want:
                np.save(os.path.join("artifacts", "fizzword_deposit.npy"), deposit)
    print("\n条件つきの文字出力:", "★ 成立" if ok else "不成立")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
