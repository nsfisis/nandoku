#!/usr/bin/env python3
"""テキストから滴下列プログラムを書き起こし、実行して絵を出す。

    python3 drop.py "test,world"

この言語のプログラムは滴の位置と時刻でしかない。人間が手で並べるものではないので、
書くのは機械の仕事である。drop.py はその役目を負うコンパイラで、
「この文字列を沈殿させる滴の置き方」という逆問題を、字形から直接解く。

沈殿は赤の領土と青の領土の界面に残る。だから文字の内側に赤、外側に青を落とせば、
界面がそのまま字の輪郭になる。論理はどこにも書かれていない。
"""
import argparse
import os
import sys

import numpy as np

import font5x7
import interpreter as it
from medium import disc_sum

SCALE = 18            # 字形 1 ドットあたりのセル数
LETTER_GAP = 3        # 字間（字形ドット単位）。字ごとに輪郭を分けるために要る
PAD = 34              # 余白
INNER_STRIDE = 6      # 文字の内側に置く赤滴の間隔
OUTER_STRIDE = 9      # 背景に置く青滴の間隔
CLEARANCE = 11        # 文字からこの距離までは青を置かない（輪郭の太さを決める）
HOLE_KEEPOUT = 15     # 穴に置いた青滴のまわりから赤滴を退かす距離
CATALYST_STRIDE = 11  # 皿を触媒で満たす間隔
SAMPLE_DIR = "samples"
ART_DIR = "artifacts"


def glyph_mask(text, scale=SCALE, gap=LETTER_GAP, pad=PAD):
    """文字列を、セル単位のビットマップにする。"""
    advance = (font5x7.WIDTH + gap) * scale
    width = advance * len(text) + 2 * pad
    height = font5x7.HEIGHT * scale + 2 * pad
    mask = np.zeros((height, width), dtype=bool)
    for index, char in enumerate(text):
        rows = font5x7.GLYPHS[char]
        left = pad + index * advance
        for r, row in enumerate(rows):
            for c, bit in enumerate(row):
                if bit == "1":
                    mask[pad + r * scale:pad + (r + 1) * scale,
                         left + c * scale:left + (c + 1) * scale] = True
    return mask


def hole_seeds(glyph):
    """字に囲まれた背景ごとに、青を落とす 1 点（穴の重心）を返す。"""
    height, width = glyph.shape
    background = ~glyph
    seen = np.zeros_like(background)
    stack = [(y, x) for x in range(width) for y in (0, height - 1)
             if background[y, x]]
    stack += [(y, x) for y in range(height) for x in (0, width - 1)
              if background[y, x]]
    for y, x in stack:
        seen[y, x] = True
    while stack:
        cy, cx = stack.pop()
        for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            ny, nx = cy + dy, cx + dx
            if (0 <= ny < height and 0 <= nx < width
                    and background[ny, nx] and not seen[ny, nx]):
                seen[ny, nx] = True
                stack.append((ny, nx))
    holes = background & (~seen)

    seeds = []
    visited = np.zeros_like(holes)
    for y, x in np.argwhere(holes):
        if visited[y, x]:
            continue
        cells = [(int(y), int(x))]
        visited[y, x] = True
        head = 0
        while head < len(cells):
            cy, cx = cells[head]
            head += 1
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = cy + dy, cx + dx
                if (0 <= ny < height and 0 <= nx < width
                        and holes[ny, nx] and not visited[ny, nx]):
                    visited[ny, nx] = True
                    cells.append((ny, nx))
        ys = sum(c[0] for c in cells) / len(cells)
        xs = sum(c[1] for c in cells) / len(cells)
        best = min(cells, key=lambda c: (c[0] - ys) ** 2 + (c[1] - xs) ** 2)
        seeds.append(best)
    return seeds


def compile_text(text, scale=SCALE):
    """字形から滴下列を作る。赤は文字の内側、青は文字から離れた背景。"""
    glyph = glyph_mask(text, scale)
    height, width = glyph.shape
    yy, xx = np.indices(glyph.shape)
    near = disc_sum(glyph, CLEARANCE) > 0

    inside = glyph & (yy % INNER_STRIDE == 0) & (xx % INNER_STRIDE == 0)
    lattice = (yy % OUTER_STRIDE == 0) & (xx % OUTER_STRIDE == 0)
    outside = (~glyph) & (~near) & lattice

    # 字の内側の穴（O や 8 の抱き）には、中心に青を 1 滴だけ置く。
    # 青と赤の円盤が重なると t=0 で反応して塗り潰れるので、まわりの赤は退かす。
    hole_centres = hole_seeds(glyph)
    if hole_centres:
        keepout = np.zeros(glyph.shape, dtype=bool)
        for cy, cx in hole_centres:
            keepout[cy, cx] = True
            outside[cy, cx] = True
        inside &= ~(disc_sum(keepout, HOLE_KEEPOUT) > 0)

    drops = [("C", int(x), int(y), 0)
             for y in range(0, height, CATALYST_STRIDE)
             for x in range(0, width, CATALYST_STRIDE)]
    drops += [("R", int(x), int(y), 0) for y, x in np.argwhere(inside)]
    drops += [("B", int(x), int(y), 0) for y, x in np.argwhere(outside)]
    return width, height, drops, glyph


def write_program(path, text, width, height, drops):
    counts = {}
    for ink, *_ in drops:
        counts[ink] = counts.get(ink, 0) + 1
    lines = [
        f"# \"{text}\" を沈殿させるプログラム。",
        "# 人間が並べたのではなく、字形から機械が書き起こした。",
        "#",
        "# 壁は 1 滴もない。触媒で満たした皿に、文字の内側へ赤、外側へ青を落とすだけ。",
        "# 赤の領土と青の領土の界面が、そのまま字の輪郭になる。",
        "#",
        f"# 触媒 {counts.get('C', 0)} / 赤 {counts.get('R', 0)}"
        f" / 青 {counts.get('B', 0)}  合計 {len(drops)} 滴",
        "",
        f"CANVAS {width} {height}",
        "",
    ]
    for ink, label in (("C", "触媒（皿を満たす）"), ("R", "赤（文字の内側）"),
                       ("B", "青（背景）")):
        selected = [d for d in drops if d[0] == ink]
        if not selected:
            continue
        lines.append(f"# --- {label} ---")
        lines += [f"DROP {i} {x} {y} {t}" for i, x, y, t in selected]
        lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))


def render(path, result, glyph):
    from pathlib import Path
    from render_progress import write_png
    shape = result["deposit"].shape
    image = np.empty((*shape, 3), dtype=np.uint8)
    image[:] = np.array([232, 235, 228], dtype=np.uint8)
    image[glyph] = np.array([214, 219, 209], dtype=np.uint8)
    image[result["deposit"]] = np.array([28, 30, 38], dtype=np.uint8)
    write_png(Path(path), image)


def slug(text):
    safe = "".join(c if c.isalnum() else "_" for c in text)
    return (safe[:40] or "empty").strip("_")


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="テキストから滴下列プログラムを書き起こして実行する")
    parser.add_argument("text", help="沈殿させたい文字列")
    parser.add_argument("--scale", type=int, default=SCALE,
                        help="字形 1 ドットあたりのセル数（既定 14）")
    parser.add_argument("--emit-only", action="store_true",
                        help="プログラムを書き出すだけで実行しない")
    parser.add_argument("--out", default=None, help="プログラムの出力先")
    args = parser.parse_args(argv)

    text, unknown = font5x7.normalise(args.text)
    if unknown:
        print(f"対応していない文字: {' '.join(unknown)}", file=sys.stderr)
        print("使えるのは英字・数字と " + "".join(
            c for c in sorted(font5x7.GLYPHS) if not c.isalnum()),
            file=sys.stderr)
        return 2
    if not text:
        print("文字列が空", file=sys.stderr)
        return 2

    width, height, drops, glyph = compile_text(text, args.scale)
    os.makedirs(SAMPLE_DIR, exist_ok=True)
    path = args.out or os.path.join(SAMPLE_DIR, f"text_{slug(text)}.drops")
    write_program(path, text, width, height, drops)
    counts = {}
    for ink, *_ in drops:
        counts[ink] = counts.get(ink, 0) + 1
    print(f"\"{text}\" -> {path}")
    print(f"  キャンバス {width}×{height}  滴 {len(drops)} 個 "
          f"(触媒 {counts.get('C', 0)} / 赤 {counts.get('R', 0)}"
          f" / 青 {counts.get('B', 0)})")
    if args.emit_only:
        return 0

    with open(path, encoding="utf-8") as handle:
        parsed_w, parsed_h, parsed, _ = it.parse(handle.read())
    result = it.execute(parsed_w, parsed_h, parsed)
    os.makedirs(ART_DIR, exist_ok=True)
    image_path = os.path.join(ART_DIR, f"text_{slug(text)}.png")
    render(image_path, result, glyph)
    print(f"  停止 t={result['stopped']}  沈殿 {result['cells']} セル")
    print(f"  {image_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
