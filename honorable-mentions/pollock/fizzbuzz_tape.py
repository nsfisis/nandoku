#!/usr/bin/env python3
"""FizzBuzz。倍数を数えるのは人ではなく、皿の上を回る波である。

沈殿は「赤の領土と青の領土の界面」にしか残らない。だから割り算も比較もできない。
代わりに使うのは**うなり**である。

周長を 3:5 にした 2 本のリングを回す。リングは毎周 1 発ずつパルスを枝へ吐く。
それぞれの帯に「定規」の波を逆向きに走らせると、パルスと定規が出会った位置に
染みが残る。出会う位置は放出時刻の一次式なので、

    帯A には 3 の倍数の位置に、帯B には 5 の倍数の位置に、等間隔で染みが並ぶ。
    15 の位置でだけ上下が揃う。

左から読めば `. . F . B F . . F B . F . . FB` である。
3 の倍数を数えているのはプログラマではない。リングが自分で刻んでいる。
"""
import os

import numpy as np

import ink_geometry_current as ink
import interpreter as it
import ring_current as rc
from compile_sample import compile_walls

HALF = rc.HALF            # 流路の半幅
RADIUS = 30               # リングの曲率半径
SEP = 48                  # 本線と枝の間隔
TAPER = 100               # Y 字の緩やかさ。急だと波が死ぬ
STRIP = 4400              # 帯の長さ。n=15 まで拾うには 3735 より長いこと
PAD = 30
DROP_R = 8
CAT_STRIDE = 9

# P = 2×直線部 + 147（半径 30・実測）。3:5 を解くと直線部は 300 と 549。
UNIT = 249                # 目盛り 1 つ = 249 歩
STRAIGHT_A, PERIOD_A = 300, 3 * UNIT     # 747
STRAIGHT_B, PERIOD_B = 549, 5 * UNIT     # 1245
DELAYS = {"A": 366, "B": 615}   # natural_pulse() の実測値
SAMPLE = os.path.join("samples", "fizzbuzz_tape.drops")


def build_unit(straight):
    """帯 + タップ付きリング。帯は枝の延長そのもので、曲がりが 1 つもない。"""
    ring, seed, cy, (x0, x1) = rc.build_ring(RADIUS, straight)
    hr, wr = ring.shape
    height = hr + SEP + 40
    width = STRIP + wr
    wall = np.ones((height, width), dtype=bool)
    wall[:hr, STRIP:] = ring                       # リングは右端

    yb = cy + RADIUS                               # リングの下辺
    ys = yb + SEP                                  # 枝＝帯の高さ

    def carve(x, centre, w=2 * HALF + 1):
        h = max(1, int(round(w / 2)))
        lo = max(0, int(round(centre) - h))
        hi = min(height, int(round(centre) + h))
        wall[lo:hi, x] = False

    # Y 字。波は下辺を右→左へ進むので、**幹側（細い側）を右に置く**。
    # 逆向きに置くと合流点が急拡大になり、そこで波が死ぬ（実測 t=445）。
    xr = STRIP + x1 - 40
    xl = xr - TAPER
    for i in range(TAPER):
        rr = (TAPER - 1 - i) / TAPER               # 右で 0（幹）、左で 1（開）
        carve(xl + i, yb)
        carve(xl + i, yb + rr * SEP)
    for x in range(PAD, xl):                       # 枝をそのまま帯として左へ伸ばす
        carve(x, ys)

    entry = xl - 1                                 # パルスが帯へ入る位置
    return wall, (seed[0], seed[1] + STRIP), ys, entry


def catalyst_mask(wall, ys, entry):
    """帯だけを触媒で満たす。リングと Y 字には置かない。"""
    mask = np.zeros(wall.shape, dtype=bool)
    mask[ys - HALF:ys + HALF + 1, PAD:entry - TAPER] = True
    return mask & (~wall)


def build():
    ua = build_unit(STRAIGHT_A)
    ub = build_unit(STRAIGHT_B)
    (wa, sa, ysa, ea), (wb, sb, ysb, eb) = ua, ub
    ha, wda = wa.shape
    hb, wdb = wb.shape
    height, width = ha + hb, max(wda, wdb)
    wall = np.ones((height, width), dtype=bool)
    wall[:ha, :wda] = wa
    wall[ha:, :wdb] = wb
    parts = [
        dict(seed=sa, ys=ysa, entry=ea, dy=0, period=PERIOD_A, label="A"),
        dict(seed=(sb[0] + ha, sb[1]), ys=ysb + ha, entry=eb, dy=ha,
             period=PERIOD_B, label="B"),
    ]
    # compile_catalyst_drops は「触媒面ごとのマスクのリスト」を取る。
    # 2 次元配列を 1 つ渡すと行ごとに面とみなされ、桁違いに遅くなる。
    cats = []
    for mask, dy, width_ in ((catalyst_mask(wa, ysa, ea), 0, wda),
                             (catalyst_mask(wb, ysb, eb), ha, wdb)):
        full = np.zeros(wall.shape, dtype=bool)
        full[dy:dy + mask.shape[0], :width_] = mask
        cats.append(full)
    return wall, cats, parts


def natural_pulse(part, wall, steps=6000):
    """種を t=0 に落としたとき、パルスが帯へ入る時刻。"""
    from medium import Medium
    from crossing_current import FRAC
    field = Medium(wall, FRAC)
    field.excite(rc.disc(wall.shape, part["seed"]) & (~wall))
    yy, xx = np.indices(wall.shape)
    gate = (np.abs(xx - part["entry"]) <= 1) & (np.abs(yy - part["ys"]) <= HALF) \
        & (~wall)
    hits, hot = [], False
    for t in range(steps):
        live = bool((field.excited() & gate).any())
        if live and not hot:
            hits.append(t)
            if len(hits) >= 3:
                return hits
        hot = live
        if t and not field.alive():
            return hits
        field.step()
    return hits


def emit(verify_delays=False):
    wall, cats, parts = build()
    height, width = wall.shape
    black, _ = compile_walls(wall)
    cdrops, _ = ink.compile_catalyst_drops(cats, wall, DROP_R, CAT_STRIDE)

    # 種の遅延。パルスが目盛りちょうどに帯へ入るようにする。
    # natural_pulse() で実測した値（毎回測ると遅いので定数にしてある）。
    delays = dict(DELAYS)
    if verify_delays:
        for part in parts:
            hits = natural_pulse(part, wall, steps=7000)
            measured = (-hits[0]) % part["period"]
            assert measured == delays[part["label"]], (
                f"リング{part['label']} の遅延が {measured} に変わっている")

    # 定規は両帯とも同じ x から。帯の長さが 249 違うぶんを発射時刻で相殺する。
    entry = {p["label"]: p["entry"] for p in parts}
    xr = PAD + 6
    t0 = {"A": 0, "B": entry["B"] - entry["A"]}

    drops = [("K", x, y, 0) for x, y in black]
    drops += [("C", x, y, 0) for _, x, y, _, _ in cdrops]
    for part in parts:
        lab = part["label"]
        drops.append(("R", part["seed"][1], part["seed"][0], delays[lab]))
        drops.append(("B", xr, part["ys"], t0[lab]))
    return width, height, drops, parts, entry, xr, t0, delays


def mark_positions(deposit, ys, band=HALF + 2):
    row = deposit[ys - band:ys + band + 1].any(axis=0)
    xs = np.where(row)[0]
    if not len(xs):
        return []
    groups, start, prev = [], xs[0], xs[0]
    for x in xs[1:]:
        if x - prev > 6:
            groups.append((start + prev) // 2)
            start = x
        prev = x
    groups.append((start + prev) // 2)
    return groups


def decode(deposit, parts, entry_a, xr, count=15):
    """絵を読む。位置を目盛りに戻し、FizzBuzz の列に翻訳する。

    規則は固定である —— 帯 A に染みがあれば Fizz、帯 B にあれば Buzz、
    両方あれば FizzBuzz、どちらにもなければその数。
    計算はしない。**皿に残ったものを読むだけ**である。
    """
    def n_of(x):
        return round((2 * x - xr - entry_a) / UNIT)

    seen = {}
    for part in parts:
        for x in mark_positions(deposit, part["ys"]):
            seen.setdefault(n_of(x), set()).add(part["label"])
    out = []
    for n in range(1, count + 1):
        tags = seen.get(n, set())
        if tags == {"A", "B"}:
            out.append("FizzBuzz")
        elif tags == {"A"}:
            out.append("Fizz")
        elif tags == {"B"}:
            out.append("Buzz")
        elif tags:
            out.append("?" + "".join(sorted(tags)))
        else:
            out.append(str(n))
    return out, seen


def expected(count=15):
    return ["FizzBuzz" if n % 15 == 0 else "Fizz" if n % 3 == 0
            else "Buzz" if n % 5 == 0 else str(n) for n in range(1, count + 1)]


def render(path, width, height, drops, entry, xr, t0):
    """emit() の結果をプログラムとして書き出す。

    `emit()` は壁の生成と遅延の実測を伴って重いので、書き出しと検証で二度
    走らせない。呼ぶ側が持っている結果をそのまま渡す。
    """
    kind = {i: sum(1 for d in drops if d[0] == i) for i in "KCRB"}
    header = [
        "# FizzBuzz. The multiples are counted by waves circling the dish, not by you.",
        "#",
        "# A deposit forms only where red ground meets blue ground. There is no",
        "# division and no comparison. What it uses instead is a **beat**.",
        "#",
        f"#   ring A  straight {STRAIGHT_A}  period  {PERIOD_A} = 3 × {UNIT}",
        f"#   ring B  straight {STRAIGHT_B}  period {PERIOD_B} = 5 × {UNIT}",
        "#",
        "# Each ring emits one pulse per turn into a branch, which runs on as a band.",
        "# (The Y faces the trunk; reversed, the joint widens abruptly and kills it.)",
        "# A blue 'ruler' wave runs the other way along each band. Waves of different",
        "# colors pass through each other, so one ruler marks every pulse. They meet at",
        "#",
        "#     x = (ruler start + band entrance + emission time − ruler launch) / 2",
        "#",
        "# -- linear in the emission time. So stains line up evenly: on band A at",
        f"# multiples of {UNIT} × 3, on band B at multiples of {UNIT} × 5.",
        "# Only at 15 do the upper and lower stains line up.",
        "#",
        "# Read: stain on A -> Fizz, on B -> Buzz, both -> FizzBuzz, neither -> n.",
        "#",
        "# The rings never stop, so neither does this program. To read the picture:",
        "#   python3 fizzbuzz_tape.py",
        "#",
        "# READS picture",
        f"# STEPS {(entry['B'] - xr + UNIT * 15 + t0['B']) // 2 + 200}",
        "",
        f"CANVAS {width} {height}",
        "",
        "# --- black (fixed wall): two rings, Y taps, two bands ---",
    ]
    body = [f"DROP K {x} {y} {t}" for i, x, y, t in drops if i == "K"]
    body += ["", "# --- catalyst: fills the bands only. No reaction inside the rings ---"]
    body += [f"DROP C {x} {y} {t}" for i, x, y, t in drops if i == "C"]
    body += ["", "# --- red: the ring seeds, delayed to align their phase with the scale ---"]
    body += [f"DROP R {x} {y} {t}" for i, x, y, t in drops if i == "R"]
    body += ["", "# --- blue: the rulers, running rightward from the left end of each band ---"]
    body += [f"DROP B {x} {y} {t}" for i, x, y, t in drops if i == "B"]
    body += [""]
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(header + body))
    return path, width, height, kind


def write_sample(path=SAMPLE):
    width, height, drops, parts, entry, xr, t0, delays = emit()
    return render(path, width, height, drops, entry, xr, t0)


def main():
    import sys
    width, height, drops, parts, entry, xr, t0, delays = emit()
    render(SAMPLE, width, height, drops, entry, xr, t0)
    print(f"{SAMPLE} を書いた")
    print(f"キャンバス {width}×{height}  滴 {len(drops)}")
    print(f"リングの周期 A={PERIOD_A} (3×{UNIT})  B={PERIOD_B} (5×{UNIT})")
    steps = (entry["B"] - xr + UNIT * 15 + t0["B"]) // 2 + 200
    print(f"{steps} 歩まで走らせる（15 の印がつくのは t≈{steps - 200}）\n")
    result = it.execute(width, height, drops, max_steps=steps)
    deposit = result["deposit"]
    got, seen = decode(deposit, parts, entry["A"], xr)
    want = expected()
    print(f"沈殿 {int(deposit.sum())} セル")
    print(f"{'n':>3} | {'帯A':>4} {'帯B':>4} | {'読んだ結果':>10} | {'FizzBuzz':>10}")
    print("-" * 46)
    for n, (g, w) in enumerate(zip(got, want), 1):
        tags = seen.get(n, set())
        print(f"{n:>3} | {'●' if 'A' in tags else '·':>4} {'●' if 'B' in tags else '·':>4}"
              f" | {g:>10} | {w:>10}  {'' if g == w else '← 不一致'}")
    ok = got == want
    print("\nFizzBuzz:", "★ 成立" if ok else "不成立")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
