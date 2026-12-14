#!/usr/bin/env python3
"""3 リテラルの項 X AND Y AND Z を、入力ポート付きの 1 本のプログラムにする。

反応室は異なる 2 色しか見ないので、1 つの部屋では 2 リテラルまでしか組めない。
3 つ目には**二段の反応**が要る（`03_elements.md` §10 の三色循環反応）。

汎用コンパイラ（`compile.py`）の配置にはまだ載せられていない。段間の再組み立てで
何度も詰まったためで、その記録は `05_open_issues.md` A-8 にある。
ここでは**検証済みの二段回路をそのまま**使い、入力だけをポートにする。
"""
import os

import numpy as np

import compile_sample as cs
import interpreter as it

SAMPLE = os.path.join("samples", "and3.drops")


def main():
    wall, sources, catalysts = cs.build_circuit()
    height, width = wall.shape
    black, _ = cs.compile_walls(wall)
    catalyst, _ = cs.ink.compile_catalyst_drops(
        catalysts, wall, cs.DROP_RADIUS, cs.CATALYST_STRIDE)
    print(f"キャンバス {width}×{height}  黒滴 {len(black)} 個  "
          f"触媒滴 {len(catalyst)} 個")

    ports = {
        "X": ("R", cs.source_center(sources["first_L"]), 0),
        "Y": ("B", cs.source_center(sources["first_R"]), 0),
        "Z": ("B", cs.source_center(sources["second_top"]), 246),
    }
    lines = [
        "# X AND Y AND Z",
        "#",
        "# A term with 3 literals. A chamber sees only two different colors, so one",
        "# chamber holds at most 2 literals. The third needs a second stage.",
        "#",
        "#   stage 1: X(red) AND Y(blue) -> an amber wave",
        "#   stage 2: amber AND Z(blue)  -> a deposit (inside the output window)",
        "#",
        "# Stage 1 deposits outside the output window. So with X=1 Y=1 Z=0 a stain",
        "# shows in the picture, yet the answer is 0. An intermediate is not a result.",
        "#",
        "#   python3 interpreter.py samples/and3.drops --in X=1 --in Y=1 --in Z=1",
        "",
        f"CANVAS {width} {height}",
        "",
        "# --- black (fixed wall): the two-stage circuit ---",
    ]
    lines += [f"DROP K {x} {y} 0" for x, y in black]
    lines += ["", "# --- catalyst: the reaction surface of each stage ---"]
    lines += [f"DROP C {x} {y} 0" for _, x, y, _, _ in catalyst]
    lines += ["", "# --- input ports ---"]
    for name, (ink, point, when) in ports.items():
        lines.append(f"IN {name} {ink} {point[0]} {point[1]} {when}")
    lines.append("")
    os.makedirs("samples", exist_ok=True)
    with open(SAMPLE, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    print(f"{SAMPLE}  ({os.path.getsize(SAMPLE) / 1024:.0f} KB)")

    print("\nリファレンス実装で検証する")
    with open(SAMPLE, encoding="utf-8") as handle:
        w, h, base, parsed = it.parse(handle.read())
    print(f"{'X':>2} {'Y':>2} {'Z':>2} | {'出力':>10} {'値':>4} {'沈殿':>6}"
          f" {'停止':>6} | 期待 判定")
    print("-" * 60)
    ok = True
    for x in (0, 1):
        for y in (0, 1):
            for z in (0, 1):
                extra, _ = it.resolve_inputs(parsed, {"X": x, "Y": y, "Z": z})
                result = it.execute(w, h, base + extra)
                shown = "".join(str(v) for v in reversed(result["bits"]))
                expected = x and y and z
                got = int(result["number"] != 0)
                good = got == expected and result["stopped"] is not None
                ok &= good
                print(f"{x:>2} {y:>2} {z:>2} | {shown:>10} {result['number']:>4}"
                      f" {result['cells']:>6} {str(result['stopped']):>6} |"
                      f" {int(expected):>4} {'OK' if good else 'NG'}")
    print()
    print("3 リテラルの項:", "★ 成立" if ok else "不成立")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
