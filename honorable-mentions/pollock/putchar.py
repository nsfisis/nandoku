#!/usr/bin/env python3
"""一文字を出力するプログラムを書き起こす。

    python3 putchar.py                                  # samples/putchar.drops を書く
    python3 interpreter.py samples/putchar.drops --in char=Z # => 'Z'

出力窓は 8 分割されているので、そのまま 1 バイトである。8 つのビットすべてに
反応室を置き、どの室で赤と青を出会わせるかを入力で決める。
ポートは `A` から `Z` まであり、落とした文字のコードが窓に立つ。
計算は何もしていない。**この言語の `putchar` である。**
"""
import argparse
import os
import sys

import numpy as np

import halfadder as ha
import interpreter as it
from compile_sample import compile_walls
from crossing_current import FRAC, build_tapered_crossing
from medium import Medium

# 出力窓の 8 セルの間隔は WIDTH/16 である。室を隣り合わせに置くので、
# 隙間が黒滴で描ける厚み（2×半径+1 = 17）を下回らない幅が要る。
# 1200 だと隙間が 4 セルしかなく、壁が描けずに室どうしが繋がって壊れた。
WIDTH, HEIGHT = 1600, 1600
CHAMBER = dict(ha.CHAMBER)
CHAMBER_SIZE = 2 * (CHAMBER["chamber_half"] + CHAMBER["taper"]
                    + CHAMBER["margin"]) + 1


def cells():
    band_y = (HEIGHT // 5, HEIGHT // 3)
    x0, x1 = WIDTH // 4, 3 * WIDTH // 4
    step = (x1 - x0) / it.OUTPUT_BITS
    return [((band_y[0] + band_y[1]) // 2,
             int(x0 + (i + 0.5) * step)) for i in range(it.OUTPUT_BITS)]


def build():
    """8 ビットぶんの反応室をすべて置く。どれを使うかは入力が決める。"""
    centres = cells()
    gap = centres[1][1] - centres[0][1] - CHAMBER_SIZE
    assert gap >= 2 * it.DROP_RADIUS + 1, (
        f"室の隙間が {gap} セルしかない。"
        f"{2 * it.DROP_RADIUS + 1} 未満だと壁を黒滴で描けず、"
        "室どうしが繋がって壊れる。CANVAS を広げること。")
    wall = np.ones((HEIGHT, WIDTH), dtype=bool)
    core, _ = build_tapered_crossing(**CHAMBER)
    rooms = []
    for bit, centre in enumerate(cells()):
        ha.place(wall, core, centre)
        ha.seal(wall, centre, CHAMBER_SIZE, CHAMBER["chamber_half"],
                {"L", "T"})
        rooms.append({
            "bit": bit, "centre": centre,
            "red": ha.stub(wall, centre, CHAMBER_SIZE, "L"),
            "blue": ha.stub(wall, centre, CHAMBER_SIZE, "T"),
        })
    return wall, rooms


def arrival(wall, point, target, radius=6):
    field = Medium(wall, FRAC)
    field.excite(ha.disc(wall.shape, point) & (~wall))
    probe = ha.disc(wall.shape, target, radius) & (~wall)
    for t in range(4 * max(wall.shape)):
        if (field.excited() & probe).any():
            return t
        if t and not field.alive():
            return None
        field.step()
    return None


LETTERS = [chr(c) for c in range(ord("A"), ord("Z") + 1)]
STEPS = 300


def main():
    parser = argparse.ArgumentParser(description="一文字を出力するプログラム")
    parser.add_argument("--out", default=os.path.join("samples", "putchar.drops"))
    parser.add_argument("--check", default=None,
                        help="検証する文字を並べる（既定は A-Z すべて）")
    args = parser.parse_args()

    wall, rooms = build()
    black, painted = compile_walls(wall)
    print(f"反応室 {len(rooms)} 個  黒滴 {len(black)} 個")

    # 室ごとに、赤と青が中心で出会うための遅らせ方を実測しておく。
    catalyst, timing = [], {}
    for room in rooms:
        cy, cx = room["centre"]
        catalyst += [(x, y) for y in range(cy - 20, cy + 21, 11)
                     for x in range(cx - 20, cx + 21, 11)]
        red_at = arrival(painted, room["red"], room["centre"])
        blue_at = arrival(painted, room["blue"], room["centre"])
        late = max(red_at, blue_at)
        timing[room["bit"]] = (room["red"], late - red_at,
                               room["blue"], late - blue_at)

    lines = [
        "# A program that outputs one character.",
        "#",
        "#   python3 interpreter.py samples/putchar.drops --in char=Z",
        "#   => OUTPUT = 01011010  (90)  'Z'",
        "#",
        "# The output window is divided into 8, so it is one byte as it stands. Each",
        "# of the 8 bits has a reaction chamber. The input decides in which chambers",
        "# red and blue meet, and those bits are set. No computation: this is putchar.",
        "#",
        "# A-Z (65..90) all share bit7=0, bit6=1, bit5=0; only the low 5 bits vary.",
        "# The ports show that structure as it is.",
        "#",
        "# ARG char {v}",
        f"# STEPS {STEPS}",
        "# CASES " + " | ".join(f"char={ch}" for ch in LETTERS),
        "",
        f"CANVAS {WIDTH} {HEIGHT}",
        "",
        "# --- black (fixed wall): 8 reaction chambers ---",
    ]
    lines += [f"DROP K {x} {y} 0" for x, y in black]
    lines += ["", "# --- catalyst: inside the reaction chambers only ---"]
    lines += [f"DROP C {x} {y} 0" for x, y in catalyst]
    lines += ["", "# --- input: one character. Red and blue fall in each set bit's chamber ---"]
    for ch in LETTERS:
        code = ord(ch)
        bits = [b for b in range(it.OUTPUT_BITS) if (code >> b) & 1]
        lines.append(f"#   {ch} = {code} = {code:08b}  → bit {bits}")
        for bit in bits:
            red, red_wait, blue, blue_wait = timing[bit]
            lines.append(f"IN {ch} R {red[1]} {red[0]} {red_wait}")
            lines.append(f"IN {ch} B {blue[1]} {blue[0]} {blue_wait}")
    lines.append("")
    path = args.out
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    print(f"{path}  ({os.path.getsize(path) / 1024:.0f} KB)")

    with open(path, encoding="utf-8") as handle:
        w, h, base, ports = it.parse(handle.read())
    ok = True
    for ch in (args.check or "".join(LETTERS)):
        extra, _ = it.resolve_inputs(ports, {ch: 1})
        result = it.execute(w, h, base + extra, max_steps=STEPS)
        shown = "".join(str(v) for v in reversed(result["bits"]))
        good = result["number"] == ord(ch) and result["stopped"] is not None
        ok &= good
        print(f"  --in {ch}  => {shown}  ({result['number']:>3})"
              f"  {chr(result['number']) if 32 <= result['number'] < 127 else '?'!r}"
              f"  {'OK' if good else 'NG'}", flush=True)
    print("\nputchar:", "★ 全文字一致" if ok else "不一致")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
