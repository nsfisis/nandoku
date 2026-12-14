#!/usr/bin/env python3
"""半加算器の回路を、滴下操作列プログラムへ落とす。

壁を黒滴で描くと流路がわずかに広がり、波の到達時刻が変わる。
だからタイミングは**滴で描いた壁の上で測り直す**。解析壁の値を流用しない。
"""
import os

import numpy as np

import halfadder as ha
import interpreter as it
from compile_sample import compile_walls
from medium import Medium

CATALYST_STRIDE = 11
SAMPLE = os.path.join("samples", "halfadder.drops")


def build_drop_circuit():
    """解析壁 -> 黒滴 -> 実際に効く壁、までを通す。"""
    analytic, drops = ha.build()
    black, painted = compile_walls(analytic)
    open_cells = ~painted
    catalyst = [(x, y)
                for y in range(0, painted.shape[0], CATALYST_STRIDE)
                for x in range(0, painted.shape[1], CATALYST_STRIDE)]
    return analytic, painted, black, catalyst, drops


def arrival(wall, point, target, radius=6):
    field = Medium(wall, ha.FRAC)
    field.excite(ha.disc(wall.shape, point) & (~wall))
    probe = ha.disc(wall.shape, target, radius) & (~wall)
    for t in range(3 * max(wall.shape)):
        if (field.excited() & probe).any():
            return t
        if t and not field.alive():
            return None
        field.step()
    return None


def plan_on(wall, drops):
    def reach(name, target):
        value = arrival(wall, drops[name], ha.POS[target])
        assert value is not None, f"{name} -> {target} に波が届かない"
        return value
    not_b_at_s1 = reach("ref_B", "S1")
    not_a_at_s2 = reach("ref_A", "S2")
    a_to_s1 = reach("A_s1", "S1")
    b_to_s2 = reach("B_s2", "S2")
    return {
        "ref_A": ("R", 0), "ref_B": ("B", 0),
        "A": (("A_not", "R", 0), ("A_c", "R", 0),
              ("A_s1", "R", not_b_at_s1 - a_to_s1)),
        "B": (("B_not", "B", 0), ("B_c", "B", 0),
              ("B_s2", "B", not_a_at_s2 - b_to_s2)),
    }


def emit(path, painted, black, catalyst, drops, schedule):
    height, width = painted.shape
    lines = [
        "# Half adder. Leaves the sum and carry of A + B as deposits in the window.",
        "#",
        "#   S = (A AND NOT B) OR (NOT A AND B)   -> bit0",
        "#   C = A AND B                          -> bit1",
        "#",
        "# OR needs no element: the two terms of S just deposit in the same cell.",
        "# The logic is written nowhere; a deposit is just left where waves collide.",
        "#",
        "#   python3 interpreter.py samples/halfadder.drops --in A=1 --in B=1",
        "",
        f"CANVAS {width} {height}",
        "",
        "# --- black (fixed wall): the circuit itself ---",
    ]
    lines += [f"DROP K {x} {y} 0" for x, y in black]
    lines += ["", "# --- catalyst: fills the dish ---"]
    lines += [f"DROP C {x} {y} 0" for x, y in catalyst]
    lines += ["", "# --- reference waves: always running through the NOT blocks ---"]
    for name in ("ref_A", "ref_B"):
        ink, when = schedule[name]
        y, x = drops[name]
        lines.append(f"DROP {ink} {x} {y} {when}")
    lines += ["", "# --- input ports: they fall only when that bit is 1 ---"]
    for bit in ("A", "B"):
        for name, ink, when in schedule[bit]:
            y, x = drops[name]
            lines.append(f"IN {bit} {ink} {x} {y} {when}    # {name}")
    lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


def main():
    analytic, painted, black, catalyst, drops = build_drop_circuit()
    coverage = 100 * painted.sum() / analytic.sum()
    print(f"キャンバス {painted.shape[1]}×{painted.shape[0]}")
    print(f"黒滴 {len(black)} 個  壁被覆 {coverage:.2f}%  "
          f"触媒滴 {len(catalyst)} 個")

    print("\n滴で描いた壁の上で到達時刻を測り直す ...")
    schedule = plan_on(painted, drops)
    for bit in ("A", "B"):
        marks = "  ".join(f"{n}@t={t}" for n, _, t in schedule[bit])
        print(f"  {bit}=1 のとき: {marks}")

    os.makedirs("samples", exist_ok=True)
    emit(SAMPLE, painted, black, catalyst, drops, schedule)
    size = os.path.getsize(SAMPLE)
    total = len(black) + len(catalyst) + 2
    print(f"\n{SAMPLE}  静的な滴 {total} 個  ({size / 1024:.0f} KB)")

    print("\nリファレンス実装で真理値表を検証する")
    with open(SAMPLE, encoding="utf-8") as handle:
        width, height, base, ports = it.parse(handle.read())
    print(f"{'A':>3} {'B':>3} | {'出力':>10} {'値':>4} | {'沈殿':>6}"
          f" {'停止':>6} | 期待 判定")
    print("-" * 60)
    ok = True
    for a in (0, 1):
        for b in (0, 1):
            extra, _ = it.resolve_inputs(ports, {"A": a, "B": b})
            result = it.execute(width, height, base + extra)
            shown = "".join(str(v) for v in reversed(result["bits"]))
            good = result["number"] == a + b and result["stopped"] is not None
            ok &= good
            print(f"{a:>3} {b:>3} | {shown:>10} {result['number']:>4} |"
                  f" {result['cells']:>6} {str(result['stopped']):>6} |"
                  f" {a + b:>4} {'OK' if good else 'NG'}")
    print()
    print("滴下列プログラムとしての半加算器:", "★ 成立" if ok else "不成立")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
