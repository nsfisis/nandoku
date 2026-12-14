#!/usr/bin/env python3
"""truth machine —— 難解言語の定型サンプル。

    入力が 0 なら 0 を出力して停止する。
    入力が 1 なら 1 を出力し、**永遠に止まらない**。

この言語では停止とは波が消えることなので、仕様がそのまま物理に対応する。

入力ポートは 1 つのビットで**複数の滴**を落とせる。だから M=1 のとき、
  ・リングへ 1 滴 —— 波が回り続けて実行が終わらない
  ・反応室へ 1 滴 —— 常時ある青と出会って沈殿し、出力ビットが立つ
の 2 つが同時に起きる。M=0 ならどちらも起きない。

検証済みの部品を 2 つ並べただけで、新しい素子は作っていない。
"""
import os

import numpy as np

import halfadder as ha
import interpreter as it
import ring_current as rc
from compile_sample import compile_walls
from crossing_current import FRAC, build_tapered_crossing
from medium import Medium

WIDTH, HEIGHT = 1200, 1200
CHAMBER = dict(ha.CHAMBER)                 # 一辺 71。沈殿だけさせるので素通りは不要
CHAMBER_SIZE = 2 * (CHAMBER["chamber_half"] + CHAMBER["taper"]
                    + CHAMBER["margin"]) + 1
RING_RADIUS, RING_STRAIGHT = 30, 160
RING_ORIGIN = (700, 120)                   # リングを置く左上
SAMPLE = os.path.join("samples", "truthmachine.drops")


def build():
    band_y = (HEIGHT // 5, HEIGHT // 3)
    cell_x = (WIDTH // 4, WIDTH // 4 + (WIDTH // 2) // 8)
    centre = ((band_y[0] + band_y[1]) // 2, sum(cell_x) // 2)
    assert band_y[0] <= centre[0] < band_y[1], "反応室が出力窓の外"
    assert cell_x[0] <= centre[1] < cell_x[1], "反応室が bit0 のセルの外"

    wall = np.ones((HEIGHT, WIDTH), dtype=bool)
    core, _ = build_tapered_crossing(**CHAMBER)
    ha.place(wall, core, centre)
    ha.seal(wall, centre, CHAMBER_SIZE, CHAMBER["chamber_half"], {"L", "T"})
    red = ha.stub(wall, centre, CHAMBER_SIZE, "L")
    blue = ha.stub(wall, centre, CHAMBER_SIZE, "T")

    # 検証済みのリングをそのまま貼り込む
    ring, source, _, _ = rc.build_ring(RING_RADIUS, RING_STRAIGHT, diode=True)
    oy, ox = RING_ORIGIN
    height, width = ring.shape
    assert oy + height < HEIGHT and ox + width < WIDTH, "リングが入らない"
    assert oy > band_y[1], "リングが出力窓に掛かっている"
    wall[oy:oy + height, ox:ox + width] = ring
    spin = (source[0] + oy, source[1] + ox)
    return wall, centre, red, blue, spin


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


def main():
    wall, centre, red, blue, spin = build()
    black, painted = compile_walls(wall)
    print(f"キャンバス {WIDTH}×{HEIGHT}  黒滴 {len(black)} 個  "
          f"壁被覆 {100 * painted.sum() / wall.sum():.2f}%")
    print(f"  反応室 {centre}  赤の入口 {red}  青の入口 {blue}  リング {spin}")

    red_at = arrival(painted, red, centre)
    blue_at = arrival(painted, blue, centre)
    assert red_at is not None and blue_at is not None, "波が反応室へ届かない"
    late = max(red_at, blue_at)
    red_t, blue_t = late - red_at, late - blue_at
    print(f"  到達 赤 t={red_at} / 青 t={blue_at}"
          f" -> 滴下 赤 t={red_t} / 青 t={blue_t}")

    catalyst = [(x, y)
                for y in range(centre[0] - 20, centre[0] + 21, 11)
                for x in range(centre[1] - 20, centre[1] + 21, 11)]
    lines = [
        "# truth machine",
        "#",
        "#   Input 0: output 0 and stop.",
        "#   Input 1: output 1 and never stop.",
        "#",
        "# Here stopping means the waves dying out, so the spec maps onto the physics.",
        "# One input bit can let several drops fall. With M=1,",
        "#   - one drop into the ring: the wave keeps circling and the run never ends",
        "#   - one into the chamber: it meets the standing blue and sets the output bit",
        "# and both happen at once.",
        "#",
        "#   python3 interpreter.py samples/truthmachine.drops --in M=1",
        "#   python3 interpreter.py samples/truthmachine.drops --in M=0",
        "",
        f"CANVAS {WIDTH} {HEIGHT}",
        "",
        "# --- black (fixed wall): the reaction chamber and the ring ---",
    ]
    lines += [f"DROP K {x} {y} 0" for x, y in black]
    lines += ["", "# --- catalyst: inside the reaction chambers only ---"]
    lines += [f"DROP C {x} {y} 0" for x, y in catalyst]
    lines += ["", "# --- reference wave: the blue the input reacts with ---",
              f"DROP B {blue[1]} {blue[0]} {blue_t}", "",
              "# --- input M: two drops fall when it is 1 ---",
              f"IN M R {red[1]} {red[0]} {red_t}      # sets the output bit",
              f"IN M R {spin[1]} {spin[0]} 0      # starts the ring", ""]
    os.makedirs("samples", exist_ok=True)
    with open(SAMPLE, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    print(f"\n{SAMPLE}  ({os.path.getsize(SAMPLE) / 1024:.0f} KB)")

    print("\nリファレンス実装で確認する")
    with open(SAMPLE, encoding="utf-8") as handle:
        w, h, base, ports = it.parse(handle.read())
    print(f"{'M':>3} | {'出力':>10} {'値':>4} {'停止':>8} | 期待")
    print("-" * 54)
    ok = True
    for bit in (0, 1):
        extra, _ = it.resolve_inputs(ports, {"M": bit})
        result = it.execute(w, h, base + extra)
        shown = "".join(str(v) for v in reversed(result["bits"]))
        halted = result["stopped"] is not None
        good = (result["number"] == bit) and (halted == (bit == 0))
        ok &= good
        print(f"{bit:>3} | {shown:>10} {result['number']:>4}"
              f" {('t=' + str(result['stopped'])) if halted else 'しない':>8} |"
              f" {bit} と {'停止' if bit == 0 else '非停止'}"
              f"  {'OK' if good else 'NG'}")
    print()
    print("truth machine:", "★ 成立" if ok else "不成立")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
