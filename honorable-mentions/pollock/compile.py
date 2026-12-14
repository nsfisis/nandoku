#!/usr/bin/env python3
"""論理式を滴下列プログラムへコンパイルする。

    python3 compile.py "A xor B"
    python3 compile.py "not (A and B)" --out samples/nand.drops

出力は「沈殿が出力セルに残るか」なので **OR には素子が要らない**。
式を積和形に直すと各項が 1 つの反応室になり、同じ出力セルの中で沈殿すれば
それが OR である。反応室は異なる 2 色でしか反応しないので、
1 つの項に入るリテラルは高々 2 つ、しかも別々の変数でなければならない。

配置は決め打ちだが、**滴下時刻は毎回この壁の上で実測して決める**。
1 セルの違いで波の到達が変わる媒質なので、計算式で決めてはいけない。
"""
import argparse
import itertools
import os
import sys

import numpy as np

import boolexpr as be
import halfadder as ha
import interpreter as it

# 否定ブロックは許容ずれの広い一辺 201 を使う（`not_scan.py`）。
# 一辺 131 は許容 0〜20 しかなく、黒滴で描いた壁の 2 セルのずれで落ちた。
NOT_BLOCK = dict(arm_half=5, chamber_half=40, taper=50, margin=10)
from compile_sample import compile_walls
from crossing_current import build_tapered_crossing

WIDTH, HEIGHT = 1600, 4000
# 変数ごとの色。反応は異なる 2 色でしか起きないので、1 つの項に入る
# リテラルは別々の変数でなければならない。色は 3 つあるので変数も 3 つまで。
COLOUR = {"A": "R", "B": "B", "C": "A"}
OTHER = {"R": "B", "B": "A", "A": "R"}

# 反応室と否定ブロックの寸法。否定ブロックは許容ずれの広い一辺 201 を使う
# （`not_scan.py`。一辺 131 は許容 0〜20 しかなく、黒滴で描いた壁のわずかな
# ずれで対消滅が壊れた）。
CHAMBER = dict(ha.CHAMBER)
NOT_BLOCK = dict(arm_half=5, chamber_half=40, taper=50, margin=10)
CHAMBER_SIZE = 2 * (CHAMBER["chamber_half"] + CHAMBER["taper"]
                    + CHAMBER["margin"]) + 1
NOT_SIZE = 2 * (NOT_BLOCK["chamber_half"] + NOT_BLOCK["taper"]
                + NOT_BLOCK["margin"]) + 1
STUB = 26
MIN_WALL = 20                  # 黒滴で描ける最小の壁厚（半径 8 の円盤が入る）

# 出力窓は y=[H/5,H/3), x=[W/4,3W/4) を 8 分割したもの。その左端のセルを使う。
_BAND_Y = (HEIGHT // 5, HEIGHT // 3)
_CELL_X = (WIDTH // 4, WIDTH // 4 + (WIDTH // 2) // 8)
CHAMBER_X = sum(_CELL_X) // 2
# 反応室は縦に並べる。左の否定ブロックどうしが重ならない間隔を取る。
# 3 つ目は上下の腕が埋まっているので、左右の腕を使う。
_PITCH = NOT_SIZE + MIN_WALL
_TOP = _BAND_Y[0] + NOT_SIZE // 2 - 40
CHAMBER_Y = (_TOP, _TOP + _PITCH, _TOP + 2 * _PITCH)
SLOTS = (("L", "T"), ("L", "B"), ("L", "R"))
# 左右の否定ブロックは、縦の否定ブロック（中心 CHAMBER_X）と重ならない位置へ
LEFT_NOT_X = CHAMBER_X - NOT_SIZE - MIN_WALL - 10
RIGHT_NOT_X = CHAMBER_X + NOT_SIZE + MIN_WALL + 10
CATALYST_SPAN, CATALYST_STRIDE = 20, 11   # 触媒は反応室の中だけに置く

# 腕の向きごとの回転。出力がその腕へ向くように否定ブロックを回す。
ROT = {"L": 0, "T": -1, "B": 1, "R": 2}
REF_SIDE = {0: "L", -1: "T", 1: "B", 2: "R"}
INP_SIDE = {0: "T", -1: "R", 1: "L", 2: "B"}
OUT_SIDE = {0: "R", -1: "B", 1: "T", 2: "L"}


def build(terms):
    """項の列から壁を作る。滴を落とす点も一緒に返す。"""
    chamber, _ = build_tapered_crossing(**ha.CHAMBER)
    notblock, _ = build_tapered_crossing(**NOT_BLOCK)
    cs, ns = chamber.shape[0], notblock.shape[0]
    wall = np.ones((HEIGHT, WIDTH), dtype=bool)
    boxes, rooms = [], []

    def claim(label, centre, size):
        cy, cx = centre
        half = size // 2
        box = (cy - half, cy + half, cx - half, cx + half)
        for name, other in boxes:
            if not (box[1] < other[0] or box[0] > other[1]
                    or box[3] < other[2] or box[2] > other[3]):
                raise SystemExit(f"配置が重なった: {label} と {name}")
        boxes.append((label, box))

    for index, term in enumerate(terms):
        cy, cx = CHAMBER_Y[index], CHAMBER_X
        used_slots = SLOTS[index]
        claim(f"室{index}", (cy, cx), cs)
        ha.place(wall, chamber, (cy, cx))
        ha.seal(wall, (cy, cx), cs, CHAMBER["chamber_half"], set(used_slots))

        literals = list(term) + [None] * (2 - len(term))
        slots = {}
        for slot, literal in zip(used_slots, literals):
            slots[slot] = {"slot": slot, "literal": literal}
        # 色を決める。変数は固定色、定数は相手と違う色にする
        used = [COLOUR[s["literal"][0]] for s in slots.values() if s["literal"]]
        for entry in slots.values():
            if entry["literal"]:
                entry["ink"] = COLOUR[entry["literal"][0]]
            else:
                entry["ink"] = OTHER[used[0]] if used else (
                    "R" if entry["slot"] == "L" else "B")
                # 定数どうしのときも色を分ける
                used.append(entry["ink"])

        for slot, entry in slots.items():
            literal = entry["literal"]
            if literal is None or not literal[1]:            # 定数 or そのまま
                entry["kind"] = "const" if literal is None else "var"
                entry["var"] = literal[0] if literal else None
                entry["point"] = ha.stub(wall, (cy, cx), cs, slot)
                continue
            rot = ROT[slot]
            if slot == "L":
                centre = (cy, LEFT_NOT_X)
            elif slot == "R":
                centre = (cy, RIGHT_NOT_X)
            elif slot == "T":
                centre = (cy - cs // 2 - 12 - ns // 2, cx)
            else:
                centre = (cy + cs // 2 + 12 + ns // 2, cx)
            claim(f"否定{index}{slot}", centre, ns)
            ha.place(wall, np.rot90(notblock, rot), centre)
            ha.seal(wall, centre, ns, NOT_BLOCK["chamber_half"],
                    {REF_SIDE[rot], INP_SIDE[rot], OUT_SIDE[rot]})
            entry.update(kind="not", var=literal[0], centre=centre,
                         ref=ha.stub(wall, centre, ns, REF_SIDE[rot]),
                         inp=ha.stub(wall, centre, ns, INP_SIDE[rot]))
            if slot == "L":
                ha.carve_h(wall, cy, centre[1] + ns // 2, cx - cs // 2)
            elif slot == "R":
                ha.carve_h(wall, cy, cx + cs // 2, centre[1] - ns // 2)
            elif slot == "T":
                ha.carve_v(wall, cx, centre[0] + ns // 2, cy - cs // 2)
            else:
                ha.carve_v(wall, cx, centre[0] - ns // 2, cy + cs // 2)
        rooms.append({"centre": (cy, cx), "slots": slots})
    return wall, rooms


def plan(wall, rooms):
    """滴下時刻を実測から決める。遅い側に合わせて、他をその分だけ遅らせる。"""
    def reach(point, target):
        value = ha.arrival(wall, {"p": point}, "p", None, target)
        assert value is not None, f"{point} -> {target} に波が届かない"
        return value

    plans = []
    for room in rooms:
        centre = room["centre"]
        for entry in room["slots"].values():
            source = entry["ref"] if entry["kind"] == "not" else entry["point"]
            entry["base"] = reach(source, centre)
        target = max(e["base"] for e in room["slots"].values())
        for entry in room["slots"].values():
            delay = target - entry["base"]
            if entry["kind"] == "not":
                at_ref = reach(entry["ref"], entry["centre"])
                at_inp = reach(entry["inp"], entry["centre"])
                plans.append(("const", entry["ink"], entry["ref"], None, delay))
                plans.append(("var", entry["ink"], entry["inp"], entry["var"],
                              delay + at_ref - at_inp))
            else:
                plans.append((entry["kind"], entry["ink"], entry["point"],
                              entry["var"], delay))
    return plans


def emit(path, source, terms, black, plans, rooms):
    catalyst = []
    for room in rooms:
        cy, cx = room["centre"]
        for y in range(cy - CATALYST_SPAN, cy + CATALYST_SPAN + 1,
                       CATALYST_STRIDE):
            for x in range(cx - CATALYST_SPAN, cx + CATALYST_SPAN + 1,
                           CATALYST_STRIDE):
                catalyst.append((x, y))
    shown = "  +  ".join(be.show_term(t) for t in terms) if terms else "0"
    lines = [
        f"# {source}",
        "#",
        "# Written out by machine from a Boolean formula. No person placed a drop.",
        "# Each term of the sum of products is one reaction chamber. OR needs no",
        "# element: depositing in the same output cell is the OR.",
        "#",
        f"#   {shown}",
        "",
        f"CANVAS {WIDTH} {HEIGHT}",
        "",
        "# --- black (fixed wall): reaction chambers and NOT blocks ---",
    ]
    lines += [f"DROP K {x} {y} 0" for x, y in black]
    lines += ["", "# --- catalyst: inside the reaction chambers only ---"]
    lines += [f"DROP C {x} {y} 0" for x, y in catalyst]
    lines += ["", "# --- reference waves: they always fall ---"]
    lines += [f"DROP {ink} {p[1]} {p[0]} {when}"
              for kind, ink, p, _, when in plans if kind == "const"]
    lines += ["", "# --- input ports: they fall only when that bit is 1 ---"]
    lines += [f"IN {name} {ink} {p[1]} {p[0]} {when}"
              for kind, ink, p, name, when in plans if kind == "var"]
    lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return len(catalyst)


def verify(path, node, names):
    with open(path, encoding="utf-8") as handle:
        width, height, base, ports = it.parse(handle.read())
    rows, ok = [], True
    for bits in itertools.product((0, 1), repeat=len(names)):
        values = dict(zip(names, bits))
        # 式から消えた変数はポートを持たない。持っているぶんだけ渡す
        present = {k: v for k, v in values.items() if k in ports}
        extra, _ = it.resolve_inputs(ports, present) if ports else ([], {})
        result = it.execute(width, height, base + extra)
        got = int(result["number"] != 0)
        expected = int(be.evaluate(node, values))
        good = got == expected and result["stopped"] is not None
        ok &= good
        rows.append((bits, got, expected, result["cells"],
                     result["stopped"], good))
    return rows, ok


def main():
    parser = argparse.ArgumentParser(
        description="論理式を滴下列プログラムへコンパイルする")
    parser.add_argument("expr", help='論理式。例: "A xor B"')
    parser.add_argument("--out", default=None)
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args()

    node = be.parse(args.expr)
    names = sorted(be.variables(node)) or ["A"]
    if len(names) > len(COLOUR) or any(n not in COLOUR for n in names):
        print(f"変数は {' '.join(sorted(COLOUR))} の {len(COLOUR)} つまで"
              "（色が 3 つしかないため）", file=sys.stderr)
        return 2
    # まず 2 リテラルで覆えるか試し、だめなら 3 リテラルまで許す
    try:
        terms = be.cover(node, names, max_terms=len(CHAMBER_Y))
    except be.ExprError:
        terms = be.cover(node, names, max_literals=3,
                         max_terms=len(CHAMBER_Y))
    triple = [t for t in terms if len(t) == 3]
    if triple:
        if len(terms) > 1:
            print("3 リテラルの項は 1 項のときだけ組める"
                  "（二段の回路が要るため）", file=sys.stderr)
            return 2
        if any(neg for _, neg in terms[0]):
            print("3 リテラルの項に否定は入れられない（未対応）",
                  file=sys.stderr)
            return 2
        import triple_current as tri
        path = args.out or os.path.join("samples", "triple.drops")
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        order = [v for v, _ in terms[0]]
        print(f'式: {args.expr}')
        print(f'積和形: {be.show_term(terms[0])}  （二段の回路）')
        black, catalyst = tri.emit_program(path, order, args.expr)
        print(f"{path}  黒滴 {black} 個 + 触媒 {catalyst} 個")
        rows, ok = verify(path, node, names)
        print()
        print(f"{' '.join(names):>7} | {'出力':>4} {'期待':>4} {'沈殿':>6}"
              f" {'停止':>6} 判定")
        print("-" * 46)
        for bits, got, expected, cells, stopped, good in rows:
            print(f"{' '.join(map(str, bits)):>7} | {got:>4} {expected:>4}"
                  f" {cells:>6} {str(stopped):>6} {'OK' if good else 'NG'}")
        print()
        print("コンパイル結果:", "★ 真理値表と一致" if ok else "不一致")
        return 0 if ok else 1
    if len(terms) > len(CHAMBER_Y):
        print(f"項が {len(terms)} 個。反応室は {len(CHAMBER_Y)} 個まで",
              file=sys.stderr)
        return 2

    print(f'式: {args.expr}')
    print(f'積和形: {"  +  ".join(be.show_term(t) for t in terms) or "0"}'
          f'  （反応室 {len(terms)} 個）')
    wall, rooms = build(terms)
    # 実際に走るのは黒滴で描いた壁なので、時刻はその上で測る
    black, painted = compile_walls(wall)
    plans = plan(painted, rooms) if rooms else []
    path = args.out or os.path.join(
        "samples", "expr_" + "".join(
            c if c.isalnum() else "_" for c in args.expr)[:32] + ".drops")
    os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
    catalyst = emit(path, args.expr, terms, black, plans, rooms)
    print(f"{path}  黒滴 {len(black)} 個 + 触媒 {catalyst} 個 + "
          f"基準 {sum(1 for p in plans if p[0] == 'const')} 滴")
    for kind, ink, point, name, when in plans:
        if kind == "var":
            print(f"  入力 {name}({ink}) を (x={point[1]}, y={point[0]}) "
                  f"へ t={when} に落とす")

    rows, ok = verify(path, node, names)
    print()
    print(f"{' '.join(names):>5} | {'出力':>4} {'期待':>4} {'沈殿':>6} {'停止':>6} 判定")
    print("-" * 44)
    for bits, got, expected, cells, stopped, good in rows:
        print(f"{' '.join(map(str, bits)):>5} | {got:>4} {expected:>4}"
              f" {cells:>6} {str(stopped):>6} {'OK' if good else 'NG'}")
    print()
    print("コンパイル結果:", "★ 真理値表と一致" if ok else "不一致")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
