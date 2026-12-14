#!/usr/bin/env python3
"""検証済みの二段AND回路を、滴下操作列だけのプログラムへ落とす。

回路の幾何は数式で設計してあるが、**プログラムに残るのは滴の位置と時刻だけ**である。
壁も触媒も同じ半径8の円盤で描かれ、色インクも同じ半径で落ちる。
"""
import os

import numpy as np

import cascade_current as cc
import ink_geometry_current as ink
from medium import disc_sum
import interpreter as it

LINK_WIDTH = 31
DROP_RADIUS = 8
BAND = 9              # 流路からこの距離までの中心だけを置く。輪郭に沿った1層
CATALYST_STRIDE = 8
SAMPLES = "samples"


def build_circuit():
    wall, sources, output, first_center, second_center = cc.build_cascade(
        LINK_WIDTH)
    catalysts = cc.build_catalyst_regions(wall, first_center, second_center)
    return wall, sources, catalysts


LOST_WALL_LIMIT = 1000   # これを超える塗り残しは流路の融合を疑う


def compile_walls(wall, radius=DROP_RADIUS, band=BAND):
    """壁を黒滴へ落とす。**輪郭に沿った 1 層だけを置く。**

    境界を疎に描くと流路が実効的に広がり、割合閾値のもとで波が死ぬ。
    **流路の近傍は置ける滴をすべて置く**必要がある。一方で**壁の内部は要らない**。
    媒質の近傍半径は 3（`medium.Medium`）に対し黒滴の直径は 17 なので、流路の縁に
    沿って中心を 1 層並べれば厚み 17 の壁が立ち、遮断はそれだけで成立する。かつて
    格子（`BULK_STRIDE = 11`）で埋めていた内部には、波は一度も触れていなかった。

    `band = 9` はこれ以上下げられない。`valid_drop_centers` は半径 8 の円盤が流路へ
    1 セルもはみ出さない中心だけを返すので、置ける中心は流路から必ず 9 セル以上
    離れている。つまり band=9 は**最内層 1 層だけ**を意味する。

    埋め立てをやめた効果は滴数で 74〜94% 減（`xor3` 204,207 → 12,695）。全サンプルで
    `md5(deposit.tobytes())` を比較し、沈殿がビット単位で一致することを確認した。
    """
    valid = ink.valid_drop_centers(wall, radius)
    near = disc_sum(~wall, band) > 0
    selected = valid & near
    centers = np.argwhere(selected)
    painted = ink.rasterize(wall.shape, centers, radius)
    assert not (painted & (~wall)).any(), "黒滴が流路へはみ出した"
    # **薄い壁は描けない。** 円盤の半径が radius なので、幅 2*radius+1 未満の
    # 壁には中心を 1 つも置けない。端が数セル塗り残るのは正常だが、まとまった
    # 帯が消えると隣り合う流路が黙って融合する。生の壁配列では動く設計が
    # .drops にすると壊れるので、ここで止める（実際にそうなった）。
    # 盤面の縁は円盤が収まらないので塗れないが、外側は計算に関係しない。
    # 中空壁では**内部の塗り残しが正常な状態**なので、判定は流路の近傍に限る。
    # 流路が黙って融合するのは、流路に接する層が欠けたときだけである。つまり
    # near で絞ることは検査を緩めるのではなく、検査の意図を正確にしている。
    edge = np.zeros(wall.shape, dtype=bool)
    edge[:2 * radius] = edge[-2 * radius:] = True
    edge[:, :2 * radius] = edge[:, -2 * radius:] = True
    lost = wall & (~painted) & (~edge) & near
    if lost.any():
        labels, count = it.label_regions(lost)
        sizes = [(int((labels == k).sum()), k) for k in range(1, count + 1)]
        size, index = max(sizes)
        # 角の塗り残しは実害がない（検証済みのサンプルでも 200 セル程度は出る）。
        # 問題になるのは**帯が丸ごと消える**場合で、そのとき隣り合う流路が融合する。
        if size > LOST_WALL_LIMIT:
            ys, xs = np.where(labels == index)
            raise AssertionError(
                f"描けなかった壁が {size} セル繋がっている"
                f"（y={ys.min()}..{ys.max()} x={xs.min()}..{xs.max()}）。"
                f"壁は {2 * radius + 1} セル以上の厚みが要る。"
                "薄いと隣り合う流路が黙って融合し、"
                "生の壁配列では動く設計が .drops で壊れる。")
    return [(int(x), int(y)) for y, x in centers], painted


def source_center(mask):
    ys, xs = np.where(mask)
    return int(round(xs.mean())), int(round(ys.mean()))


def compile_program(x_on, y_on, z_on, z_time=246):
    wall, sources, catalysts = build_circuit()
    height, width = wall.shape
    black, _ = compile_walls(wall)
    catalyst, _ = ink.compile_catalyst_drops(catalysts, wall, DROP_RADIUS,
                                             CATALYST_STRIDE)
    drops = [("K", x, y, 0) for x, y in black]
    drops += [("C", x, y, 0) for _, x, y, _, _ in catalyst]

    lx, ly = source_center(sources["first_L"])
    rx, ry = source_center(sources["first_R"])
    tx, ty = source_center(sources["second_top"])
    inputs = []
    if x_on:
        inputs.append(("R", lx, ly, 0))
    if y_on:
        inputs.append(("B", rx, ry, 0))
    if z_on:
        inputs.append(("B", tx, ty, z_time))
    return width, height, drops + inputs, inputs


def render(width, height, drops, inputs, bits):
    lines = [
        "# 3入力AND: (X AND Y) AND Z",
        f"# X={int(bits[0])} Y={int(bits[1])} Z={int(bits[2])}"
        f"  期待する OUTPUT = {int(all(bits))}",
        "#",
        "# 壁も触媒も色も、すべて半径8の円盤ひとつ。",
        "# 入力の 1 は「滴を落とす」、0 は「落とさない」。",
        "# 論理はどこにも書かれていない。波がぶつかった場所に沈殿が残るだけである。",
        "",
        f"CANVAS {width} {height}",
        "",
    ]
    order = {"K": 0, "C": 1, "R": 2, "B": 3, "A": 4}
    body = sorted(drops, key=lambda d: (d[3], order[d[0]], d[2], d[1]))
    last = None
    for ink_name, x, y, t in body:
        if ink_name != last:
            label = {"K": "黒（不動壁）", "C": "触媒",
                     "R": "赤", "B": "青", "A": "琥珀"}[ink_name]
            lines.append(f"# --- {label} ---")
            last = ink_name
        lines.append(f"DROP {ink_name} {x} {y} {t}")
    lines.append("")
    return "\n".join(lines)


def main():
    os.makedirs(SAMPLES, exist_ok=True)
    for bits in [(a, b, c) for a in (0, 1) for b in (0, 1) for c in (0, 1)]:
        width, height, drops, inputs = compile_program(*bits)
        name = f"and3_{bits[0]}{bits[1]}{bits[2]}.drops"
        path = os.path.join(SAMPLES, name)
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(render(width, height, drops, inputs, bits))
        print(f"{path}: {len(drops)} 滴 "
              f"(K/C {len(drops) - len(inputs)} + 入力 {len(inputs)})")


if __name__ == "__main__":
    main()
