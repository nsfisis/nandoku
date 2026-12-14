#!/usr/bin/env python3
"""A XOR B XOR C —— 3 変数の排他的論理和。

XOR3 が 1 になる入力は 001, 010, 100, 111 の 4 つで、どの 2 つもハミング距離が 2。
距離 1 の対が無いので項をまとめられず、**最小の積和形は「3 リテラルの項が 4 個」**で
確定する。積和形の最悪ケースである。

    A AND NOT B AND NOT C  +  NOT A AND B AND NOT C
  + NOT A AND NOT B AND C  +  A AND B AND C

各項は二段の回路になる。段1 で 2 リテラルを取り、生成物（琥珀）を段2 へ渡して
3 つ目と合わせる。4 つの段2 はすべて同じ出力セルの中で沈殿するので、
**OR には素子が要らない**。

4 つの二段回路は、生成物を**上下左右の別々の方向から**受ける。同じ方向にすると
連絡路が互いを貫くためで、素のテーパ交差は 4 方向どれへでも生成物を出せる
（単独入力は漏れず、生成物だけが出ることを実測済み）。
"""
import os

import numpy as np

import halfadder as ha
import interpreter as it
from compile_sample import compile_walls
from crossing_current import FRAC, build_tapered_crossing
from medium import Medium

WIDTH, HEIGHT = 2600, 7500
STAGE = dict(arm_half=5, chamber_half=40, taper=50, margin=10)   # 201
NOTB = dict(STAGE)
ROOM = dict(ha.CHAMBER)                                          # 71
SS = 201
NS = 201
RS = 71
GAP = 12
# 連絡路の長さ。段1 は**出力窓の外**に置かなければならない。窓の中に置くと、
# 段1 の沈殿が別のビットを立ててしまう（実際に 0,0,0 でそれが起きた）。
# 右向きだけは窓を横切って外まで出す必要があるので長い。
LINK_BY_DIR = {"T": 240, "B": 240, "L": 240, "R": 1250}
DIODE_LEN, DIODE_W = 50, 44
PITCH = 300
CAT_SPAN, CAT_STRIDE, CAT_FUNNEL = 44, 11, 110

DIR = {"T": (-1, 0), "B": (1, 0), "L": (0, -1), "R": (0, 1)}
OPP = {"T": "B", "B": "T", "L": "R", "R": "L"}
# 出力をその向きへ出すための回転と、そのときの入力腕
STAGE_ROT = {"B": 2, "T": 0, "R": -1, "L": 1}
STAGE_INS = {"B": ("L", "R"), "T": ("L", "R"),
             "R": ("T", "B"), "L": ("T", "B")}
# 否定ブロックを out へ向けるための回転（出力が out を向く）
NOT_ROT = {"R": 0, "B": -1, "T": 1, "L": 2}
NOT_REF = {0: "L", -1: "T", 1: "B", 2: "R"}
NOT_INP = {0: "T", -1: "R", 1: "L", 2: "B"}

TERMS = [
    # (段1 の 2 リテラル, 段2 のリテラル, 生成物の来る向き, 段2 の literal 腕)
    ((("A", False), ("B", True)),  ("C", True),  "T", "L"),
    ((("A", True), ("B", False)),  ("C", True),  "L", "R"),
    ((("A", True), ("B", True)),   ("C", False), "R", "L"),
    ((("A", False), ("B", False)), ("C", False), "B", "L"),
]
COLOUR = {0: "R", 1: "B"}          # 段1 の 2 入力の色
THIRD = "R"                        # 段2 のリテラルは赤で落とす（琥珀と反応させる）


class Layout:
    def __init__(self):
        self.wall = np.ones((HEIGHT, WIDTH), dtype=bool)
        self.boxes = []

    def claim(self, label, centre, size):
        cy, cx = centre
        half = size // 2
        box = (cy - half, cy + half, cx - half, cx + half)
        assert 0 <= box[0] and box[1] < HEIGHT and 0 <= box[2] and box[3] < WIDTH, \
            f"{label} がキャンバスからはみ出す {box}"
        for name, other in self.boxes:
            if not (box[1] < other[0] or box[0] > other[1]
                    or box[3] < other[2] or box[2] > other[3]):
                raise SystemExit(f"配置が重なった: {label} と {name}")
        self.boxes.append((label, box))

    def place(self, label, block, centre, rot=0):
        size = block.shape[0]
        self.claim(label, centre, size)
        ha.place(self.wall, np.rot90(block, rot) if rot else block, centre)

    def channel(self, a, b, half=5):
        if a[0] == b[0]:
            ha.carve_h(self.wall, a[0], min(a[1], b[1]), max(a[1], b[1]), half)
        else:
            ha.carve_v(self.wall, a[1], min(a[0], b[0]), max(a[0], b[0]), half)


def build():
    band = (HEIGHT // 5, HEIGHT // 3)
    cell = (WIDTH // 4, WIDTH // 4 + (WIDTH // 2) // 8)
    cell_all = (WIDTH // 4, 3 * WIDTH // 4)          # 出力窓の横の範囲
    xc = sum(cell) // 2
    ys = [band[0] + 60 + k * PITCH for k in range(4)]
    assert ys[-1] < band[1], f"反応室が出力窓に収まらない {ys[-1]} >= {band[1]}"

    lay = Layout()
    stage_block, _ = build_tapered_crossing(**STAGE)
    room_block, _ = build_tapered_crossing(**ROOM)
    not_block, _ = build_tapered_crossing(**NOTB)
    plan = []

    for index, (pair, third, come, lit_arm) in enumerate(TERMS):
        y = ys[index]
        centre2 = (y, xc)
        lay.place(f"室{index}", room_block, centre2)
        ha.seal(lay.wall, centre2, RS, ROOM["chamber_half"], {come, lit_arm})

        # 段1 は生成物の来る向きの反対側に置く
        dy, dx = DIR[come]
        # come は「生成物が入ってくる腕」の向き。段1 はその方向の先にある
        link = LINK_BY_DIR[come]
        c1 = (y + dy * (RS // 2 + link + SS // 2),
              xc + dx * (RS // 2 + link + SS // 2))
        out_side = OPP[come]
        rot = STAGE_ROT[out_side]
        lay.place(f"段1_{index}", stage_block, c1, rot)
        ins = STAGE_INS[out_side]
        ha.seal(lay.wall, c1, SS, STAGE["chamber_half"], set(ins) | {out_side})

        # 連絡路（生成物の進む向きが順方向のダイオード）
        near2 = (y + dy * (RS // 2), xc + dx * (RS // 2))
        near1 = (c1[0] - dy * (SS // 2), c1[1] - dx * (SS // 2))
        lay.channel(near1, near2)
        for step in range(DIODE_LEN):
            py = near1[0] - dy * step
            px = near1[1] - dx * step
            half = int(round(5 + (DIODE_W / 2 - 5) * step / DIODE_LEN))
            if dy:
                lay.wall[py, max(0, px - half):px + half + 1] = False
            else:
                lay.wall[max(0, py - half):py + half + 1, px] = False

        # 段1 の触媒は出力漏斗まで伸びるので、その範囲ごと窓の外にあることを確かめる
        odir = DIR[OPP[come]]
        edge = (c1[0] + odir[0] * CAT_FUNNEL, c1[1] + odir[1] * CAT_FUNNEL)
        for py, px in (c1, edge):
            assert not (band[0] <= py < band[1] and cell_all[0] <= px < cell_all[1]), \
                f"段1_{index} ({py},{px}) が出力窓の中にある"

        entry = {"index": index, "c1": c1, "c2": centre2, "come": come}
        # 段1 の 2 入力
        for slot, (name, neg), colour in zip(ins, pair, ("R", "B")):
            if not neg:
                entry[slot] = ("var", name, colour,
                               ha.stub(lay.wall, c1, SS, slot))
            else:
                d = DIR[slot]
                nc = (c1[0] + d[0] * (SS // 2 + GAP + NS // 2),
                      c1[1] + d[1] * (SS // 2 + GAP + NS // 2))
                nrot = NOT_ROT[OPP[slot]]
                lay.place(f"否定{index}{slot}", not_block, nc, nrot)
                ha.seal(lay.wall, nc, NS, NOTB["chamber_half"],
                        {NOT_REF[nrot], NOT_INP[nrot], OPP[slot]})
                lay.channel((c1[0] + d[0] * (SS // 2), c1[1] + d[1] * (SS // 2)),
                            (nc[0] - d[0] * (NS // 2), nc[1] - d[1] * (NS // 2)))
                entry[slot] = ("not", name, colour, nc,
                               ha.stub(lay.wall, nc, NS, NOT_REF[nrot]),
                               ha.stub(lay.wall, nc, NS, NOT_INP[nrot]))
        # 段2 のリテラル
        name, neg = third
        if not neg:
            entry["third"] = ("var", name, THIRD,
                              ha.stub(lay.wall, centre2, RS, lit_arm))
        else:
            d = DIR[lit_arm]
            nc = (y + d[0] * (RS // 2 + GAP + NS // 2),
                  xc + d[1] * (RS // 2 + GAP + NS // 2))
            nrot = NOT_ROT[OPP[lit_arm]]
            lay.place(f"否定{index}3", not_block, nc, nrot)
            ha.seal(lay.wall, nc, NS, NOTB["chamber_half"],
                    {NOT_REF[nrot], NOT_INP[nrot], OPP[lit_arm]})
            lay.channel((y + d[0] * (RS // 2), xc + d[1] * (RS // 2)),
                        (nc[0] - d[0] * (NS // 2), nc[1] - d[1] * (NS // 2)))
            entry["third"] = ("not", name, THIRD, nc,
                              ha.stub(lay.wall, nc, NS, NOT_REF[nrot]),
                              ha.stub(lay.wall, nc, NS, NOT_INP[nrot]))
        entry["ins"] = ins
        plan.append(entry)
    return lay.wall, plan


def catalyst(centre, out_side=None):
    up = CAT_FUNNEL if out_side else CAT_SPAN
    dy, dx = DIR[out_side] if out_side else (0, 0)
    y0 = centre[0] - (up if dy < 0 else CAT_SPAN)
    y1 = centre[0] + (up if dy > 0 else CAT_SPAN)
    x0 = centre[1] - (up if dx < 0 else CAT_SPAN)
    x1 = centre[1] + (up if dx > 0 else CAT_SPAN)
    return [(x, y) for y in range(y0, y1 + 1, CAT_STRIDE)
            for x in range(x0, x1 + 1, CAT_STRIDE)]


def arrival(wall, point, target, radius=8):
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


def source_of(entry, key):
    """その腕へ信号を送り込む滴。否定なら参照波が源になる。"""
    slot = entry[key]
    return slot[3] if slot[0] == "var" else slot[4]


def plan_times(painted, plan, base):
    """滴下時刻を実測から決める。"""
    fixed, ports = [], {}
    for entry in plan:
        c1, c2 = entry["c1"], entry["c2"]
        ins = entry["ins"]
        bases = {k: arrival(painted, source_of(entry, k), c1) for k in ins}
        assert all(v is not None for v in bases.values()), \
            f"項{entry['index']}: 段1 へ波が届かない {bases}"
        target = max(bases.values())
        stage1 = []
        for k in ins:
            slot = entry[k]
            delay = target - bases[k]
            if slot[0] == "var":
                _, name, colour, point = slot
                drop = (colour, point[1], point[0], delay)
                ports.setdefault(name, []).append(drop)
                stage1.append(drop)
            else:
                _, name, colour, nc, ref, inp = slot
                at_ref = arrival(painted, ref, nc)
                at_inp = arrival(painted, inp, nc)
                fixed.append((colour, ref[1], ref[0], delay))
                ports.setdefault(name, []).append(
                    (colour, inp[1], inp[0], delay + at_ref - at_inp))
                stage1.append((colour, ref[1], ref[0], delay))

        # 判定はキャンバス全体ではなく反応室の周りだけを見る。
        # 毎ステップ 15M セルを走査すると、そこが律速になる。
        y0, y1 = max(0, c2[0] - 8), c2[0] + 9
        x0, x1 = max(0, c2[1] - 8), c2[1] + 9
        seen = []

        def watch(t, excited, deposit):
            if not seen and excited[2][y0:y1, x0:x1].any():
                seen.append(t)

        it.execute(WIDTH, HEIGHT, base + stage1, on_frame=watch, frame_every=1)
        assert seen, f"項{entry['index']}: 段1 の生成物が段2 へ届かない"
        prod = seen[0]

        slot = entry["third"]
        third_source = slot[3] if slot[0] == "var" else slot[4]
        base3 = arrival(painted, third_source, c2)
        assert base3 is not None, f"項{entry['index']}: 段2 へ波が届かない"
        delay3 = prod - base3
        assert delay3 >= 0, f"項{entry['index']}: 段2 が負の時刻になる"
        if slot[0] == "var":
            _, name, colour, point = slot
            ports.setdefault(name, []).append(
                (colour, point[1], point[0], delay3))
        else:
            _, name, colour, nc, ref, inp = slot
            at_ref = arrival(painted, ref, nc)
            at_inp = arrival(painted, inp, nc)
            fixed.append((colour, ref[1], ref[0], delay3))
            ports.setdefault(name, []).append(
                (colour, inp[1], inp[0], delay3 + at_ref - at_inp))
        print(f"  項{entry['index']}: 段1 同着 t={target} / "
              f"生成物 t={prod} / 段2 の第三項 t={delay3}", flush=True)
    return fixed, ports


SAMPLE = os.path.join("samples", "xor3.drops")


def emit(path, black, cat, fixed, ports):
    lines = [
        "# A xor B xor C",
        "#",
        "# XOR3 is 1 on four inputs, 001, 010, 100 and 111, and any two of them are",
        "# at Hamming distance 2. With no pair at distance 1 no terms can merge, and",
        "# the minimal sum of products is four 3-literal terms: its worst case.",
        "#",
        "#   A AND NOT B AND NOT C  +  NOT A AND B AND NOT C",
        "# + NOT A AND NOT B AND C  +  A AND B AND C",
        "#",
        "# Each term is a two-stage circuit. Stage 1 takes 2 literals and passes its",
        "# product (amber) to stage 2 to meet the third. All four stage 2s deposit in",
        "# the same output cell, so OR needs no element.",
        "#",
        "# Products enter from four different sides, or their links would cross.",
        "# Stage 1 deposits lie outside the window; inside, they would set other bits.",
        "#",
        "#   python3 interpreter.py samples/xor3.drops --in A=1 --in B=1 --in C=1",
        "",
        f"CANVAS {WIDTH} {HEIGHT}",
        "",
        "# --- black (fixed wall): four two-stage circuits ---",
    ]
    lines += [f"DROP K {x} {y} 0" for x, y in black]
    lines += ["", "# --- catalyst: each stage's surface (stage 1 extends into its funnel) ---"]
    lines += [f"DROP C {x} {y} 0" for x, y in cat]
    lines += ["", "# --- reference waves: always running through the NOT blocks ---"]
    lines += [f"DROP {ink} {x} {y} {t}" for ink, x, y, t in fixed]
    lines += ["", "# --- input ports ---"]
    for name in sorted(ports):
        for ink, x, y, t in ports[name]:
            lines.append(f"IN {name} {ink} {x} {y} {t}")
    lines.append("")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return os.path.getsize(path)


def main():
    wall, plan = build()
    black, painted = compile_walls(wall)
    print(f"キャンバス {WIDTH}×{HEIGHT}  黒滴 {len(black)} 個  "
          f"壁被覆 {100 * painted.sum() / wall.sum():.2f}%")
    cat = []
    for entry in plan:
        cat += catalyst(entry["c1"], OPP[entry["come"]])
        cat += catalyst(entry["c2"])
    base = [("K", x, y, 0) for x, y in black]
    base += [("C", x, y, 0) for x, y in cat]
    print(f"触媒滴 {len(cat)} 個\n", flush=True)

    fixed, ports = plan_times(painted, plan, base)
    size = emit(SAMPLE, black, cat, fixed, ports)
    print(f"\n{SAMPLE}  ({size / 1024 / 1024:.1f} MB)", flush=True)
    window = it.output_window((HEIGHT, WIDTH))
    print(f"\n{'A':>2} {'B':>2} {'C':>2} | {'窓内':>6} {'全体':>6} {'停止':>6}"
          f" | 期待 判定")
    print("-" * 52)
    ok = True
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                extra = list(fixed)
                for name, bit in (("A", a), ("B", b), ("C", c)):
                    if bit:
                        extra += ports[name]
                result = it.execute(WIDTH, HEIGHT, base + extra)
                inside = int(result["deposit"][window].sum())
                expected = a ^ b ^ c
                good = ((inside > 0) == bool(expected)
                        and result["stopped"] is not None)
                ok &= good
                print(f"{a:>2} {b:>2} {c:>2} | {inside:>6} {result['cells']:>6}"
                      f" {str(result['stopped']):>6} | {expected:>4}"
                      f" {'OK' if good else 'NG'}", flush=True)
    print()
    print("A XOR B XOR C:", "★ 成立" if ok else "不成立")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
