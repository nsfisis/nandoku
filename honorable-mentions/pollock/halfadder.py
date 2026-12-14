#!/usr/bin/env python3
"""半加算器。A + B の和 S と桁上げ C を、沈殿として出力窓に残す。

    S = (A AND NOT B) OR (NOT A AND B)
    C = A AND B

出力は波として運ばない。**沈殿が出力セルに残るかどうか**が答えである。
だから OR は素子を必要としない。S の 2 項が同じ出力セルの中で沈殿すればよい。

部品はすべて検証済みのものだけを使う。
  - 反応室 71×71（テーパ付き交差。赤と青が出会うと沈殿する。`chamber_scan.py`）
  - 否定ブロック 131×131（参照波を入力波が消す。`not_scan.py`。許容ずれ 0〜20）
"""
import numpy as np

from crossing_current import FRAC, build_tapered_crossing
from medium import Medium

WIDTH = 1200
HEIGHT = 1500
OUTPUT_BITS = 8          # 出力窓を 8 分割する。左から bit0, bit1, ...
ARM_HALF = 5                 # 流路の幅 = 11
STUB = 26                    # 腕の外へ伸ばす助走路。滴はこの先端に落とす
DROP_RADIUS = 8

CHAMBER = dict(arm_half=5, chamber_half=10, taper=15, margin=10)   # 71
NOT_BLOCK = dict(arm_half=5, chamber_half=25, taper=30, margin=10)  # 131

# 配置（y, x）。出力窓は y=[H/5,H/3), x=[W/4,3W/4) を 4 分割したもの。
# 左のセルから順に bit0, bit1, ... とする。S は bit0、C は bit1。
POS = {
    "S1": (330, 337),        # A AND NOT B  -> bit0 のセル
    "S2": (470, 337),        # NOT A AND B  -> bit0 のセル
    "C": (400, 412),         # A AND B      -> bit1 のセル
    "NOT_A": (470, 225),     # 出力は右へ。S2 の左腕へ直結する
    "NOT_B": (200, 337),     # 90度回して出力を下へ。S1 の上腕へ直結する
}


def place(wall, block, centre):
    cy, cx = centre
    half = block.shape[0] // 2
    wall[cy - half:cy + half + 1, cx - half:cx + half + 1] = block


def carve_h(wall, y, x0, x1, half=ARM_HALF):
    wall[y - half:y + half + 1, min(x0, x1):max(x0, x1) + 1] = False


def carve_v(wall, x, y0, y1, half=ARM_HALF):
    wall[min(y0, y1):max(y0, y1) + 1, x - half:x + half + 1] = False


def seal(wall, centre, size, chamber_half, keep):
    """使わない腕を塞ぐ。keep は 'L','R','T','B' の集合。"""
    cy, cx = centre
    half = size // 2
    region = (slice(cy - half, cy + half + 1), slice(cx - half, cx + half + 1))
    sub = wall[region]
    n = sub.shape[0]
    mid = n // 2
    if "L" not in keep:
        sub[:, :mid - chamber_half] = True
    if "R" not in keep:
        sub[:, mid + chamber_half + 1:] = True
    if "T" not in keep:
        sub[:mid - chamber_half, :] = True
    if "B" not in keep:
        sub[mid + chamber_half + 1:, :] = True


def stub(wall, centre, size, side, length=STUB):
    """腕の外へ助走路を伸ばし、滴を落とす点を返す。"""
    cy, cx = centre
    half = size // 2
    if side == "L":
        carve_h(wall, cy, cx - half - length, cx - half)
        return (cy, cx - half - length + 4)
    if side == "R":
        carve_h(wall, cy, cx + half, cx + half + length)
        return (cy, cx + half + length - 4)
    if side == "T":
        carve_v(wall, cx, cy - half - length, cy - half)
        return (cy - half - length + 4, cx)
    carve_v(wall, cx, cy + half, cy + half + length)
    return (cy + half + length - 4, cx)


def build():
    wall = np.ones((HEIGHT, WIDTH), dtype=bool)
    chamber, _ = build_tapered_crossing(**CHAMBER)
    notblock, _ = build_tapered_crossing(**NOT_BLOCK)
    cs = chamber.shape[0]
    ns = notblock.shape[0]

    place(wall, chamber, POS["S1"])
    place(wall, chamber, POS["S2"])
    place(wall, chamber, POS["C"])
    place(wall, notblock, POS["NOT_A"])
    place(wall, np.rot90(notblock, -1), POS["NOT_B"])

    # 使う腕だけ残す
    seal(wall, POS["S1"], cs, CHAMBER["chamber_half"], {"R", "T"})
    seal(wall, POS["S2"], cs, CHAMBER["chamber_half"], {"L", "B"})
    seal(wall, POS["C"], cs, CHAMBER["chamber_half"], {"L", "T"})
    seal(wall, POS["NOT_A"], ns, NOT_BLOCK["chamber_half"], {"L", "T", "R"})
    seal(wall, POS["NOT_B"], ns, NOT_BLOCK["chamber_half"], {"T", "R", "B"})

    drops = {}
    drops["ref_A"] = stub(wall, POS["NOT_A"], ns, "L")
    drops["A_not"] = stub(wall, POS["NOT_A"], ns, "T")
    drops["ref_B"] = stub(wall, POS["NOT_B"], ns, "T")
    drops["B_not"] = stub(wall, POS["NOT_B"], ns, "R")
    drops["A_s1"] = stub(wall, POS["S1"], cs, "R")
    drops["B_s2"] = stub(wall, POS["S2"], cs, "B")
    drops["A_c"] = stub(wall, POS["C"], cs, "L")
    drops["B_c"] = stub(wall, POS["C"], cs, "T")

    # 否定の出力を、それぞれの反応室へ渡す 2 本の配線
    carve_h(wall, POS["NOT_A"][0], POS["NOT_A"][1] + ns // 2,
            POS["S2"][1] - cs // 2)
    carve_v(wall, POS["NOT_B"][1], POS["NOT_B"][0] + ns // 2,
            POS["S1"][0] - cs // 2)
    return wall, drops


def output_cells(shape, count=OUTPUT_BITS):
    """出力窓を左から count 個に割る。左が bit0。"""
    height, width = shape
    band_y = slice(height // 5, height // 3)
    x0, x1 = width // 4, 3 * width // 4
    step = (x1 - x0) / count
    return [(band_y, slice(int(x0 + i * step), int(x0 + (i + 1) * step)))
            for i in range(count)]


def disc(shape, point, radius=DROP_RADIUS):
    yy, xx = np.indices(shape)
    return (yy - point[0]) ** 2 + (xx - point[1]) ** 2 <= radius * radius


def simulate(wall, drops, schedule, max_steps=None):
    """schedule: {滴の名前: (色, 時刻)}  色 0=赤 1=青"""
    shape = wall.shape
    fields = [Medium(wall, FRAC) for _ in range(2)]
    deposit = np.zeros(shape, dtype=bool)
    masks = {name: disc(shape, point) & (~wall)
             for name, point in drops.items()}
    plan = {}
    for name, (colour, when) in schedule.items():
        plan.setdefault(when, []).append((colour, name))
    last = max(plan) if plan else 0
    if max_steps is None:
        max_steps = last + 3 * max(shape)
    for t in range(max_steps):
        for colour, name in plan.get(t, ()):
            fields[colour].excite(masks[name])
        excited = [f.excited() for f in fields]
        deposit |= excited[0] & excited[1]
        if t > last and not any(f.alive() for f in fields):
            return deposit, t
        for f in fields:
            f.step()
    return deposit, None


def arrival(wall, drops, name, colour_point, target):
    """ある滴から出た波が、目標点の近傍へ届く時刻。"""
    field = Medium(wall, FRAC)
    field.excite(disc(wall.shape, drops[name]) & (~wall))
    probe = disc(wall.shape, target, 6) & (~wall)
    for t in range(3 * max(wall.shape)):
        if (field.excited() & probe).any():
            return t
        if t and not field.alive():
            return None
        field.step()
    return None


def plan(wall, drops):
    """到達時刻を実測して滴下時刻を決める。配置を変えても手で直さなくてよい。

    参照は t=0 に落とす。否定ブロックを通ってくる信号は遠回りなので、
    相手の入力をその分だけ遅らせて同着させる。
    """
    def reach(name, target):
        value = arrival(wall, drops, name, None, POS[target])
        assert value is not None, f"{name} -> {target} に波が届かない"
        return value

    not_b_at_s1 = reach("ref_B", "S1")      # ¬B が和の反応室に着く時刻
    not_a_at_s2 = reach("ref_A", "S2")      # ¬A が和の反応室に着く時刻
    a_to_s1 = reach("A_s1", "S1")
    b_to_s2 = reach("B_s2", "S2")
    schedule = {"ref_A": (0, 0), "ref_B": (1, 0)}
    inputs = {
        "A": (("A_not", 0, 0), ("A_c", 0, 0),
              ("A_s1", 0, not_b_at_s1 - a_to_s1)),
        "B": (("B_not", 1, 0), ("B_c", 1, 0),
              ("B_s2", 1, not_a_at_s2 - b_to_s2)),
    }
    return schedule, inputs


def run(a_on, b_on, cached=None, planned=None):
    wall, drops = build() if cached is None else cached
    schedule, inputs = plan(wall, drops) if planned is None else planned
    schedule = dict(schedule)
    for bit, on in (("A", a_on), ("B", b_on)):
        if on:
            for name, colour, when in inputs[bit]:
                schedule[name] = (colour, when)
    deposit, stopped = simulate(wall, drops, schedule)
    cells = output_cells(wall.shape)
    bits = [int(deposit[cell].any()) for cell in cells]
    value = sum(bit << i for i, bit in enumerate(bits))
    return {"bits": bits, "value": value, "deposit": deposit,
            "stopped": stopped, "cells": int(deposit.sum()), "wall": wall}


def main():
    print("=" * 70)
    print("半加算器  S = A XOR B,  C = A AND B")
    print("=" * 70)
    ok = True
    cached = build()
    schedule, inputs = plan(*cached)
    print("滴下時刻（実測から自動決定）")
    for bit in ("A", "B"):
        marks = "  ".join(f"{n}@t={t}" for n, _, t in inputs[bit])
        print(f"  {bit}=1 のとき: {marks}")
    print()
    print(f"{'A':>3} {'B':>3} | {'出力ビット':>12} {'値':>4} |"
          f" {'沈殿':>6} {'停止':>6} | 期待 判定")
    print("-" * 70)
    for a in (0, 1):
        for b in (0, 1):
            result = run(bool(a), bool(b), cached, (schedule, inputs))
            expected = a + b
            good = result["value"] == expected and result["stopped"] is not None
            ok &= good
            shown = "".join(str(v) for v in reversed(result["bits"]))
            print(f"{a:>3} {b:>3} | {shown:>12} {result['value']:>4} |"
                  f" {result['cells']:>6} {str(result['stopped']):>6} |"
                  f" {expected:>4} {'OK' if good else 'NG'}")
    print()
    print("半加算器:", "★ 成立" if ok else "不成立")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
