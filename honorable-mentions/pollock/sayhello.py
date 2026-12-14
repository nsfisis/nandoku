#!/usr/bin/env python3
"""入力した文字列をそのまま皿に描くプログラムを書き起こす。

    python3 sayhello.py
    python3 interpreter.py samples/sayhello.drops --in "text=HELLO WORLD"
    # => 皿に HELLO WORLD が浮かぶ（空白を空けたところが空白になる）

字を描く仕掛けは `drop.py` と同じである。沈殿は赤の領土と青の領土の界面に
残るので、字の内側へ赤、まわりへ青を落とせば界面が輪郭になる。壁は 1 滴もない。

違うのは、その滴を**入力ポートにしたこと**である。位置 11 か所 × 26 文字ぶんの
ポートがあり、落とした組み合わせがそのまま絵になる。落とさなかった位置には
赤も青も来ないので、2 色そろわず沈殿は残らない ―― それが空白である。
"""
import argparse
import os
import sys

import numpy as np

import drop
import font5x7
import interpreter as it
from medium import disc_sum

POSITIONS = 11        # HELLO WORLD（10 文字 + 空白 1）が入る
LETTERS = [chr(c) for c in range(ord("A"), ord("Z") + 1)]
DEMO = "HELLO WORLD"
SAMPLE = os.path.join("samples", "sayhello.drops")
ART = "artifacts"


def layout(scale=drop.SCALE, pad=drop.PAD):
    advance = (font5x7.WIDTH + drop.LETTER_GAP) * scale
    width = advance * POSITIONS + 2 * pad
    height = font5x7.HEIGHT * scale + 2 * pad
    return advance, width, height


def glyph_at(char, index, scale, pad, shape):
    """1 文字ぶんの字形を、盤面上の所定の位置に置いたマスク。"""
    advance = (font5x7.WIDTH + drop.LETTER_GAP) * scale
    left = pad + index * advance
    mask = np.zeros(shape, dtype=bool)
    for r, row in enumerate(font5x7.GLYPHS[char]):
        for c, bit in enumerate(row):
            if bit == "1":
                mask[pad + r * scale:pad + (r + 1) * scale,
                     left + c * scale:left + (c + 1) * scale] = True
    return mask


def glyphs_for(names, scale=drop.SCALE, pad=drop.PAD):
    """ポート名の並びに対応する字形だけを起こす。滴は作らない。

    `build()` は 286 ポートぶんの滴まで作るので 2 分以上かかる。検証が見るのは
    字形だけなので、名前（`P10L` なら 10 番目の L）から位置と文字を読んで
    `glyph_at` を呼ぶ。こちらは一瞬で終わる。
    """
    advance, width, height = layout(scale, pad)
    shape = (height, width)
    return {name: glyph_at(name[-1], int(name[1:-1]) - 1, scale, pad, shape)
            for name in names}


def port_drops(char, index, scale, pad, shape):
    """その位置にその文字を描くための滴。赤（内側）と青（枠内の背景）。

    位置ごとに赤と青を自己完結させるのが要点である。落とさなかった位置には
    どちらも来ないので、2 色そろわず沈殿は残らない ―― それが空白になる。
    """
    height, width = shape
    advance = (font5x7.WIDTH + drop.LETTER_GAP) * scale
    left = pad + index * advance
    glyph = glyph_at(char, index, scale, pad, shape)
    near = disc_sum(glyph, drop.CLEARANCE) > 0
    yy, xx = np.indices(shape)
    # 青はこの文字の枠の中だけに置く。隣の位置へはみ出させない。
    half_gap = drop.LETTER_GAP * scale // 2
    cell = (xx >= left - half_gap) & (xx < left + advance - half_gap)

    inside = glyph & (yy % drop.INNER_STRIDE == 0) & (xx % drop.INNER_STRIDE == 0)
    lattice = (yy % drop.OUTER_STRIDE == 0) & (xx % drop.OUTER_STRIDE == 0)
    outside = cell & (~glyph) & (~near) & lattice

    # O や B の抱く穴には、中心へ青を 1 滴。まわりの赤は退かす。
    holes = drop.hole_seeds(glyph)
    if holes:
        keepout = np.zeros(shape, dtype=bool)
        for cy, cx in holes:
            keepout[cy, cx] = True
            outside[cy, cx] = True
        inside &= ~(disc_sum(keepout, drop.HOLE_KEEPOUT) > 0)

    reds = [("R", int(x), int(y)) for y, x in np.argwhere(inside)]
    blues = [("B", int(x), int(y)) for y, x in np.argwhere(outside)]
    return reds + blues, glyph


def build(scale=drop.SCALE, pad=drop.PAD):
    advance, width, height = layout(scale, pad)
    shape = (height, width)
    catalyst = [(x, y)
                for y in range(0, height, drop.CATALYST_STRIDE)
                for x in range(0, width, drop.CATALYST_STRIDE)]
    ports, glyphs = {}, {}
    for index in range(POSITIONS):
        for char in LETTERS:
            name = f"P{index + 1}{char}"
            ports[name], glyphs[name] = port_drops(char, index, scale, pad, shape)
    return width, height, catalyst, ports, glyphs


OUTLINE = 12          # 沈殿は字形の縁から何セル以内に出るか（実測 100%）


def expected_glyphs(text, glyphs):
    """その文字列を指定したとき、どこに字が出るはずか。文字ごとに返す。"""
    return [glyphs[f"P{index + 1}{char}"]
            for index, char in enumerate(text) if char != " "]


def ports_for(text):
    return [f"P{i + 1}{c}" for i, c in enumerate(text) if c != " "]


def write_sample(path=SAMPLE, scale=drop.SCALE):
    width, height, catalyst, ports, glyphs = build(scale)
    steps = width + 400
    total = sum(len(v) for v in ports.values())
    lines = [
        "# A program that draws the string you give it straight onto the dish.",
        "#",
        '#   python3 interpreter.py samples/sayhello.drops \\',
        '#       --in "text=HELLO WORLD" --png hello.png',
        "#",
        "# The same thing spelled out one input at a time:",
        "#   --in P1H --in P2E --in P3L --in P4L --in P5O \\",
        "#   --in P7W --in P8O --in P9R --in P10L --in P11D",
        "#",
        "# A deposit forms only at the interface between red ground and blue ground.",
        "# Drop red inside the glyph and blue around it and the interface becomes",
        "# the outline. There is not a single drop of wall.",
        "#",
        f"# The inputs are {POSITIONS} positions x 26 letters. Red and blue are",
        "# self-contained at each position, so a position you do not drop on gets",
        "# neither. Without two colours no deposit forms -- and that is a space.",
        "#",
        f"# catalyst {len(catalyst):,} / input drops {total:,}",
        "#",
        "# READS picture",
        "# ARG text P{i}{c}",
        f"# STEPS {steps}",
        f'# CASES text={DEMO.replace(" ", "_")} | text=A |',
        "",
        f"CANVAS {width} {height}",
        "",
        "# --- catalyst: fills the dish. This alone is unconditional ---",
    ]
    lines += [f"DROP C {x} {y} 0" for x, y in catalyst]
    lines += ["", "# --- input: a position paired with a letter. What you drop is the picture ---"]
    for index in range(POSITIONS):
        lines.append(f"#   position {index + 1}")
        for char in LETTERS:
            name = f"P{index + 1}{char}"
            for ink, x, y in ports[name]:
                lines.append(f"IN {name} {ink} {x} {y} 0")
    lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return path, (width, height), glyphs, steps


def render(path, deposit, glyph):
    from pathlib import Path

    from render_progress import write_png
    image = np.empty((*deposit.shape, 3), dtype=np.uint8)
    image[:] = np.array([232, 235, 228], dtype=np.uint8)
    if glyph is not None:
        image[glyph] = np.array([214, 219, 209], dtype=np.uint8)
    image[deposit] = np.array([28, 30, 38], dtype=np.uint8)
    write_png(Path(path), image)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="入力した文字列を皿に描くプログラムを書き起こす")
    parser.add_argument("--check", default=DEMO, help="検証する文字列")
    args = parser.parse_args(argv)

    path, (width, height), glyphs, steps = write_sample()
    size = os.path.getsize(path) / 1024 / 1024
    print(f"{path}  {width}×{height}  {size:.2f} MB  {steps} 歩")

    with open(path, encoding="utf-8") as handle:
        w, h, base, ports = it.parse(handle.read())
    print(f"ポート {len(ports)} 個\n")

    ok = True
    cases = [(args.check, ports_for(args.check)), ("(空)", [])]
    for label, names in cases:
        extra, _ = it.resolve_inputs(ports, {n: 1 for n in names})
        deposit = it.execute(w, h, base + list(extra),
                             max_steps=steps)["deposit"]
        cells = int(deposit.sum())
        if not names:
            good = cells == 0
            print(f"  入力なし: 沈殿 {cells} セル  "
                  f"{'OK 何も残らない' if good else 'NG'}", flush=True)
        else:
            # 沈殿は赤と青の領土の**界面**なので、字形の内側ではなく
            # 縁のすぐ外に出る。「字の中か」ではなく「縁に沿っているか」を見る。
            parts = expected_glyphs(args.check, glyphs)
            union = parts[0].copy()
            for g in parts[1:]:
                union |= g
            band = disc_sum(union, OUTLINE) > 0
            on_edge = int((deposit & band).sum())
            missing = [args.check.replace(" ", "")[i]
                       for i, g in enumerate(parts)
                       if int((deposit & (disc_sum(g, OUTLINE) > 0)).sum()) < 100]
            good = cells > 0 and on_edge == cells and not missing
            print(f"  \"{label}\": 沈殿 {cells} セル / 縁に沿う {on_edge} "
                  f"({100 * on_edge / max(1, cells):.1f}%) / "
                  f"欠けた字 {missing or 'なし'}  "
                  f"{'OK' if good else 'NG'}", flush=True)
            os.makedirs(ART, exist_ok=True)
            render(os.path.join(ART, "sayhello.png"), deposit, union)
        ok &= good
    print("\nsayhello:", "★ 成立" if ok else "不成立")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
