#!/usr/bin/env python3
"""数を引数に取る FizzBuzz。

    python3 interpreter.py samples/fizzbuzz.drops --in n=15

n に上限はない ―― 合同式は n に依存せず、リングの周期も揺らがない。
制約は実行時間だけで、n に対して線形に増える（249 歩/単位）。
ポートは 30 まで用意してあるが、**試すなら 15 までを勧める**。

引数 n は**滴の時刻**として渡す。`IN N7` は時刻 7×249 に落ちる滴である。
この言語ではプログラムが滴なのだから、引数を渡すとは「どの滴を落とすか」に
ほかならない。

    入力パルス ─┬─ 室A（周長 3U のリングと AND）→ 琥珀 → "FIZZ"
                └─ 室B（周長 5U のリングと AND）→ 琥珀 → "BUZZ"

リング A は 3 の倍数の時刻にしか室 A を通らない。だから入力が 3 の倍数の
ときだけ 2 色がそろい、琥珀が生まれ、"FIZZ" が現像される。B も同じ。

    n = 3, 6, 9, 12 → FIZZ
    n = 5, 10       → BUZZ
    n = 15          → 両方（FIZZBUZZ）
    それ以外        → 何も残らない

`if (n % 3 == 0) print("Fizz"); if (n % 5 == 0) print("Buzz");` そのものである。
否定は要らない。AND ゲートも組んでいない ―― 周期と幾何だけで出てくる。
"""
import os

import numpy as np

import fizzword as fw
import fizzword_emit as fe
import ink_geometry_current as ink
import interpreter as it
import ring_current as rc
from compile_sample import compile_walls
from crossing_current import build_tapered_crossing

BLOCK = fe.BLOCK
SIZE = fe.SIZE
HALF = BLOCK["arm_half"]
CAT_SPAN, CAT_STRIDE, CAT_FUNNEL = 44, 11, 110
UNIT = 249
N_MAX = 30           # 上限。構造ではなく実行時間で決めた（下の表を見よ）
# 塗られた壁での周期は P = 2×直線部 + 145（実測、揺らぎゼロ）。
# 生の壁配列の +147 をそのまま使うと 3:5 が崩れる。
STRAIGHT = {3: 301, 5: 550}          # → 周期 747 と 1245
PERIOD = {3: 3 * UNIT, 5: 5 * UNIT}
LINK, WEDGE, ROOM_PAD, FEED = 260, 400, 30, 120
# 入力の基準時刻。リングが回り始める前の入力は取りこぼされるので、
# 最初のパルスが室に届いたあとに入力が来るようずらす。calibrate() が検査する。
BASE = 6 * UNIT
GLYPH_CAT_STRIDE = 5
WORD = {3: "FIZZ", 5: "BUZZ"}
DELAYS = None
SAMPLE = os.path.join("samples", "fizzbuzz.drops")


def build_row(divisor, text):
    """1 段ぶん: リング → 室 → 琥珀の連絡路 → 楔 → 字形。入力は上腕から。"""
    glyph = fe.glyph_mask(text, fe.SCALE, fe.PAD)
    gh, gw = glyph.shape
    room_h = gh + 2 * ROOM_PAD
    unit, seed, ys, uw, uh = fw.build_unit(STRAIGHT[divisor], mirror=True)

    x_block = uw
    cx = x_block + SIZE // 2
    dy = FEED                                   # 上に入力の水路ぶんの余白
    cy = dy + SIZE // 2
    x_link = x_block + SIZE - 1
    x_wedge = x_link + LINK
    x_glyph = x_wedge + WEDGE + 10
    width = x_glyph + gw + 60
    height = max(dy + SIZE, cy + room_h // 2) + 40
    wall = np.ones((height, width), dtype=bool)

    dy_u = cy - ys
    wall[dy_u:dy_u + uh, :uw] = unit            # リング（枝が右へ＝左腕へ）
    wall[dy:dy + SIZE, x_block:x_block + SIZE] = \
        build_tapered_crossing(**BLOCK)[0]
    wall[dy - FEED:dy + 2, cx - HALF:cx + HALF + 1] = False   # 入力の水路
    wall[cy - HALF:cy + HALF + 1, x_link:x_wedge] = False
    for i in range(WEDGE):
        h = int(round(HALF + (room_h // 2 - HALF) * (i + 1) / WEDGE))
        wall[cy - h:cy + h + 1, x_wedge + i] = False
    wall[cy - room_h // 2:cy + room_h // 2 + 1,
         x_wedge + WEDGE:width - 20] = False

    full = np.zeros((height, width), dtype=bool)
    gy = cy - gh // 2
    full[gy:gy + gh, x_glyph:x_glyph + gw] = glyph
    return dict(wall=wall, glyph=full, seed=(seed[0] + dy_u, seed[1]),
                inject=(dy - FEED + 8, cx), cy=cy, cx=cx,
                ref_ring=(cy, x_block + 24), shape=(width, height),
                gx=x_glyph, gw=gw)


def assemble():
    rows = [build_row(d, WORD[d]) for d in (3, 5)]
    width = max(r["shape"][0] for r in rows)
    heights = [r["shape"][1] for r in rows]
    height = sum(heights)
    wall = np.ones((height, width), dtype=bool)
    glyph = np.zeros((height, width), dtype=bool)
    placed = []
    offset = 0
    for r, h in zip(rows, heights):
        w = r["shape"][0]
        wall[offset:offset + h, :w] = r["wall"]
        glyph[offset:offset + h, :w] |= r["glyph"]
        placed.append(dict(
            seed=(r["seed"][0] + offset, r["seed"][1]),
            inject=(r["inject"][0] + offset, r["inject"][1]),
            ref_ring=(r["ref_ring"][0] + offset, r["ref_ring"][1]),
            cy=r["cy"] + offset, cx=r["cx"],
            glyph=np.zeros_like(glyph)))
        placed[-1]["glyph"][offset:offset + h, :w] = r["glyph"]
        offset += h
    yy, xx = np.indices((height, width))
    cat_glyph = ink.valid_drop_centers(glyph, fe.DROP_R) \
        & (yy % GLYPH_CAT_STRIDE == 0) & (xx % GLYPH_CAT_STRIDE == 0)
    cat_chamber = []
    for q in placed:
        cy, cx = q["cy"], q["cx"]
        cat_chamber += [(x, y)
                        for y in range(cy - CAT_SPAN, cy + CAT_SPAN + 1, CAT_STRIDE)
                        for x in range(cx - CAT_SPAN, cx + CAT_FUNNEL + 1, CAT_STRIDE)]
    return dict(wall=wall, glyph=glyph, cat_glyph=cat_glyph,
                cat_chamber=cat_chamber, rows=placed,
                shape=(width, height))


def arrival(wall, source, ref, steps, count=1):
    """source に落とした滴のパルスが ref へ届く時刻。塗られた壁で測ること。"""
    from crossing_current import FRAC
    from medium import Medium
    field = Medium(wall, FRAC)
    field.excite(rc.disc(wall.shape, source) & (~wall))
    hits, hot = [], False
    for t in range(steps):
        live = bool(field.excited()[ref[0] - 2:ref[0] + 3,
                                    ref[1] - 2:ref[1] + 3].any())
        if live and not hot:
            hits.append(t)
            if len(hits) >= count:
                break
        hot = live
        if t and not field.alive():
            break
        field.step()
    return hits


def calibrate(plan, painted, verbose=True):
    """リングの遅延を決める。入力が n·UNIT に落ちたとき、n が割り切れる
    ときだけ室で 2 色がそろうようにする。"""
    delays = {}
    for divisor, row in zip((3, 5), plan["rows"]):
        period = PERIOD[divisor]
        # **基準点は室の中心にそろえる。** 腕で測ると入力との比較にならない。
        centre = (row["cy"], row["cx"])
        ring = arrival(painted, row["seed"], centre, 6000, count=2)
        if len(ring) < 2:
            raise RuntimeError(f"{divisor} の段: リングのパルスが届かない")
        measured = ring[1] - ring[0]
        if measured != period:
            raise RuntimeError(
                f"{divisor} の段: 周期が {measured}、想定は {period}。"
                "3:5 が崩れる。塗られた壁では P = 2×直線部 + 145。")
        # 入力は室の中心へ届く。リングも室の中心で出会わせる。
        feed = arrival(painted, row["inject"], centre, 3000)
        if not feed:
            raise RuntimeError(f"{divisor} の段: 入力が室へ届かない")
        # 入力 n·UNIT + feed[0] と、リング ring[0] + delay + period·k を合わせる
        delay = (BASE + feed[0] - ring[0]) % period
        # **取りこぼしの検査。** 合同式が合っていても、リングの最初のパルスより
        # 前に来た入力は相手が居ない。実際にこれで n=3 と n=5 が落ちた。
        first_ring = delay + ring[0]
        first_input = BASE + feed[0] + divisor * UNIT
        if first_input < first_ring:
            raise RuntimeError(
                f"{divisor} の段: n={divisor} の入力が t={first_input} に室へ着くが、"
                f"リングの最初のパルスは t={first_ring}。BASE を "
                f"{-(-(first_ring - feed[0] - divisor * UNIT) // UNIT) * UNIT} "
                "以上へ上げること。")
        delays[divisor] = delay
        if verbose:
            print(f"  {divisor} の段: リング到達 {ring} 周期 {measured} / "
                  f"入力の所要 {feed[0]} → 遅延 {delays[divisor]}", flush=True)
    return delays


def emit(delays=None):
    plan = assemble()
    width, height = plan["shape"]
    black, painted = compile_walls(plan["wall"])
    if delays is None:
        delays = DELAYS or calibrate(plan, painted)
    drops = [("K", x, y, 0) for x, y in black]
    drops += [("C", x, y, 0) for x, y in plan["cat_chamber"]]
    drops += [("C", int(x), int(y), 0)
              for y, x in np.argwhere(plan["cat_glyph"])]
    for divisor, row in zip((3, 5), plan["rows"]):
        drops.append(("B", row["seed"][1], row["seed"][0], delays[divisor]))
    ports = {}
    for n in range(1, N_MAX + 1):
        ports[f"N{n}"] = [("R", row["inject"][1], row["inject"][0],
                           BASE + n * UNIT)
                          for row in plan["rows"]]
    return width, height, drops, ports, plan, delays


def write_sample(path=SAMPLE, delays=None):
    width, height, drops, ports, plan, delays = emit(delays)
    steps = BASE + N_MAX * UNIT + width + 500
    counts = {}
    for ink_, *_ in drops:
        counts[ink_] = counts.get(ink_, 0) + 1
    lines = [
        "# FizzBuzz that takes a number as an argument.",
        "#",
        "#   python3 interpreter.py samples/fizzbuzz.drops --in n=15 --png fizz.png",
        "#",
        "# Inputs run from N1 to N30. There is no upper limit on n -- the congruence",
        "# does not depend on n, and the period of a ring does not drift, so any",
        "# value works. Stopping at 30 is a convenience. But **n=1..15 already",
        "# covers all four outcomes** (nothing / FIZZ / BUZZ / both), so testing",
        "# up to 15 is enough.",
        "#",
        "# Running time (measured here. With no step count given it runs the",
        "# `# STEPS` below):",
        f"#     default {steps:,} steps ... about 50 s (the same whatever n is)",
        "#     giving only what is needed with `--steps` makes it shorter:",
        "#         n= 3 ->  3,641 steps ... about 8 s",
        "#",
        f"# The argument n is **the time of a drop**. `IN N7` is the drop that falls",
        f"# at time {BASE}+7x249. In this language the program is the drops, so",
        "# passing an argument is nothing but choosing which drop to let fall.",
        "#",
        "#   input pulse -+- chamber A (AND with the ring of 3U) -> amber -> FIZZ",
        "#                +- chamber B (AND with the ring of 5U) -> amber -> BUZZ",
        "#",
        "# Ring A passes the chamber every 747 steps, ring B every 1245. The input",
        f"# reaches the chamber at time {BASE}+249n+203. The rings are made",
        "# congruent to that, so the two meet only when 249n = 0 (mod the period)",
        "# -- that is, only when n is a multiple of 3 (of 5).",
        "#",
        "#   n = 3, 6, 9, 12 -> FIZZ      n = 5, 10 -> BUZZ",
        "#   n = 15          -> both      anything else -> nothing remains",
        "#",
        "# `if (n%3==0) print(\"Fizz\"); if (n%5==0) print(\"Buzz\");` exactly.",
        "# No negation. No AND gate built either -- period and geometry alone.",
        "#",
        f"# black {counts.get('K', 0)} / catalyst {counts.get('C', 0)}"
        f" / blue (ring seeds) {counts.get('B', 0)}  {len(drops)} drops in all",
        f"# seed delay {delays}",
        "#",
        "# READS picture",
        "# ARG n N{v}",
        f"# STEPS {steps}",
        "# CASES n=3 | n=5 | n=7 | n=15",
        "",
        f"CANVAS {width} {height}",
        "",
        "# --- black (fixed walls): 2 rings, 2 chambers, links, wedges, glyph beds ---",
    ]
    lines += [f"DROP K {x} {y} {t}" for i, x, y, t in drops if i == "K"]
    lines += ["", "# --- catalyst: the chambers (reaching toward the output) and the glyphs ---"]
    lines += [f"DROP C {x} {y} {t}" for i, x, y, t in drops if i == "C"]
    lines += ["", "# --- blue: the ring seeds, delayed to line the phases up ---"]
    lines += [f"DROP B {x} {y} {t}" for i, x, y, t in drops if i == "B"]
    lines += ["", "# --- input: pick one n. The time is the value itself ---"]
    for n in range(1, N_MAX + 1):
        for colour, x, y, t in ports[f"N{n}"]:
            lines.append(f"IN N{n} {colour} {x} {y} {t}")
    lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path, (width, height), plan, steps


def expected(n):
    return ("FIZZ" if n % 3 == 0 else "") + ("BUZZ" if n % 5 == 0 else "")


def main(argv=None):
    import sys
    values = [int(a) for a in (argv or sys.argv[1:])] or [3, 5, 7, 15]
    path, shape, plan, steps = write_sample()
    print(f"{path}  {shape[0]}×{shape[1]}  "
          f"{os.path.getsize(path) / 1024 / 1024:.2f} MB  {steps} 歩\n")
    with open(path, encoding="utf-8") as handle:
        width, height, base, ports = it.parse(handle.read())
    masks = {"FIZZ": plan["rows"][0]["glyph"], "BUZZ": plan["rows"][1]["glyph"]}
    print(f"{'n':>3} | {'FIZZ':>7} {'BUZZ':>7} | {'読んだ結果':>10} | "
          f"{'正解':>10} | 判定")
    print("-" * 62)
    ok = True
    for n in values:
        extra, _ = it.resolve_inputs(ports, {f"N{n}": 1})
        deposit = it.execute(width, height, base + extra,
                             max_steps=steps)["deposit"]
        got = ""
        cells = {}
        for word, mask in masks.items():
            cells[word] = int((deposit & mask).sum())
            if cells[word] > 500:
                got += word
        want = expected(n)
        good = got == want
        ok &= good
        print(f"{n:>3} | {cells['FIZZ']:>7} {cells['BUZZ']:>7} | "
              f"{got or '(なし)':>10} | {want or '(なし)':>10} | "
              f"{'OK' if good else 'NG'}", flush=True)
    print("\n引数つき FizzBuzz:", "★ 成立" if ok else "不成立")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
