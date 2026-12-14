#!/usr/bin/env python3
"""リング記憶を滴下列プログラムへ落とす。

この言語の「止まらないプログラム」である。波が閉じた流路を回り続けるので、
興奮セルが尽きることがなく、実行が終わらない。同時に 1 ビットの記憶でもある
（波がある = 1、ない = 0）。
"""
import os

import numpy as np

import interpreter as it
import ring_current as rc
from compile_sample import compile_walls

RADIUS = 30
STRAIGHT = 160
SAMPLE = os.path.join("samples", "ring.drops")


def main():
    wall, source, cy, (x0, x1) = rc.build_ring(RADIUS, STRAIGHT, diode=True)
    height, width = wall.shape
    black, painted = compile_walls(wall)
    coverage = 100 * painted.sum() / wall.sum()
    print(f"キャンバス {width}×{height}  黒滴 {len(black)} 個  "
          f"壁被覆 {coverage:.2f}%")

    lines = [
        "# A program that never stops.",
        "#",
        "# A wave circles a closed channel; excited cells never run out, so the run",
        "# never ends. It is also one bit of memory (a wave = 1, no wave = 0).",
        "#",
        "# A naive drop at one point makes clockwise and counterclockwise waves that",
        "# meet head-on at the far side and annihilate. So a funnel diode makes the",
        "# channel one-way: a backward wave meets an abrupt widening and dies.",
        "#",
        "#   python3 interpreter.py samples/ring.drops --aa",
        "",
        f"CANVAS {width} {height}",
        "",
        "# --- black (fixed wall): the ring and the funnel diode ---",
    ]
    lines += [f"DROP K {x} {y} 0" for x, y in black]
    lines += ["", "# --- one drop writes the memory. Without it, it stays 0 ---",
              f"IN M R {source[1]} {source[0]} 0", ""]
    os.makedirs("samples", exist_ok=True)
    with open(SAMPLE, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    print(f"{SAMPLE}  静的な滴 {len(black)} 個  "
          f"({os.path.getsize(SAMPLE) / 1024:.0f} KB)")

    print("\nリファレンス実装で確認する")
    with open(SAMPLE, encoding="utf-8") as handle:
        w, h, base, ports = it.parse(handle.read())
    print(f"{'M':>3} | {'停止':>10} {'興奮の残り':>10} | 意味")
    print("-" * 52)
    ok = True
    for bit in (0, 1):
        extra, _ = it.resolve_inputs(ports, {"M": bit})
        result = it.execute(w, h, base + extra)
        stopped = result["stopped"]
        alive = stopped is None
        ok &= (alive == bool(bit))
        print(f"{bit:>3} | {('しない' if alive else 't=' + str(stopped)):>10}"
              f" {'あり' if alive else 'なし':>10} |"
              f" {'回り続ける = 1' if alive else '波がない = 0'}"
              f"  {'OK' if alive == bool(bit) else 'NG'}")
    print()
    print("止まらないプログラム:", "★ 成立" if ok else "不成立")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
