#!/usr/bin/env python3
"""固定半径の不動インク滴だけで漏斗ダイオードを描く実験。"""
import numpy as np

from cascade_current import (build_cascade, build_catalyst_regions,
                             run_cascade)
from medium import Medium


H, W = 90, 340
CY = H // 2
CHAMBER_WIDTH = 70
X_FUNNEL_START, X_FUNNEL_END = 30, 250
X_TIP_END = 258
DROP_BLACK = "K"
DROP_CATALYST = "C"


def carve(wall, x, width):
    half = max(int(round(width / 2)), 1)
    wall[CY - half:CY + half, x] = False


def analytic_diode(tip_width=8):
    """比較対象となる、数式で直接切り抜いた漏斗。"""
    wall = np.ones((H, W), dtype=bool)
    for x in range(4, X_FUNNEL_START):
        carve(wall, x, CHAMBER_WIDTH)
    for x in range(X_FUNNEL_START, X_FUNNEL_END):
        phase = (x - X_FUNNEL_START) / (X_FUNNEL_END - X_FUNNEL_START)
        carve(wall, x, CHAMBER_WIDTH * (1 - phase) + tip_width * phase)
    for x in range(X_FUNNEL_END, X_TIP_END):
        carve(wall, x, tip_width)
    for x in range(X_TIP_END, W - 4):
        carve(wall, x, CHAMBER_WIDTH)
    return wall


def disc_offsets(radius):
    return [(dy, dx)
            for dy in range(-radius, radius + 1)
            for dx in range(-radius, radius + 1)
            if dy * dy + dx * dx <= radius * radius]


def valid_drop_centers(target, radius):
    """円盤が開流路へ一セルもはみ出さない黒滴の中心候補。"""
    height, width = target.shape
    valid = np.ones_like(target)
    for dy, dx in disc_offsets(radius):
        y0, y1 = max(0, -dy), min(height, height - dy)
        x0, x1 = max(0, -dx), min(width, width - dx)
        valid[y0:y1, x0:x1] &= target[y0 + dy:y1 + dy,
                                      x0 + dx:x1 + dx]
    return valid


def rasterize(shape, centers, radius):
    """DROP(K,x,y,0) の列を不動壁マスクへ変換する。"""
    center_mask = np.zeros(shape, dtype=bool)
    if len(centers):
        centers = np.asarray(centers)
        center_mask[centers[:, 0], centers[:, 1]] = True
    painted = np.zeros(shape, dtype=bool)
    height, width = shape
    for dy, dx in disc_offsets(radius):
        y0, y1 = max(0, -dy), min(height, height - dy)
        x0, x1 = max(0, -dx), min(width, width - dx)
        painted[y0 + dy:y1 + dy, x0 + dx:x1 + dx] |= (
            center_mask[y0:y1, x0:x1])
    return painted


def compile_black_drops(target, radius, stride):
    """解析壁を、同じ半径の黒滴を置く規則格子へコンパイルする。"""
    valid = valid_drop_centers(target, radius)
    yy, xx = np.indices(target.shape)
    best = None
    # 格子の位相も探索する。見た目は同じでも境界の1セルが動作を変える。
    for py in range(stride):
        for px in range(stride):
            selected = valid & ((yy - py) % stride == 0) \
                & ((xx - px) % stride == 0)
            centers = np.argwhere(selected)
            painted = rasterize(target.shape, centers, radius)
            score = int((painted & target).sum())
            if best is None or score > best[0]:
                best = score, centers, painted, (py, px)
    _, centers, painted, phase = best
    # 安全性: 黒滴は流路へはみ出してはならない。
    assert not (painted & (~target)).any()
    program = [(DROP_BLACK, int(x), int(y), 0) for y, x in centers]
    return program, painted, phase


def compile_layered_black_drops(target, radius, bulk_stride,
                                boundary_stride=2):
    """境界だけ密に、波が触れない壁内部は疎に描く圧縮コンパイラ。"""
    valid = valid_drop_centers(target, radius)
    yy, xx = np.indices(target.shape)
    near_channel = rasterize(target.shape, np.argwhere(~target), radius + 2)
    boundary = valid & near_channel
    best = None
    for bulk_py in range(bulk_stride):
        for bulk_px in range(bulk_stride):
            bulk = (valid & ((yy - bulk_py) % bulk_stride == 0)
                    & ((xx - bulk_px) % bulk_stride == 0))
            for edge_py in range(boundary_stride):
                for edge_px in range(boundary_stride):
                    edge = (boundary
                            & ((yy - edge_py) % boundary_stride == 0)
                            & ((xx - edge_px) % boundary_stride == 0))
                    selected = bulk | edge
                    centers = np.argwhere(selected)
                    painted = rasterize(target.shape, centers, radius)
                    score = int((painted & target).sum())
                    candidate = (score, -len(centers), centers, painted,
                                 (bulk_py, bulk_px, edge_py, edge_px))
                    if best is None or candidate[:2] > best[:2]:
                        best = candidate
    _, _, centers, painted, phase = best
    assert not (painted & (~target)).any()
    program = [(DROP_BLACK, int(x), int(y), 0) for y, x in centers]
    return program, painted, phase


def execute(program, shape, radius):
    centers = [(y, x) for color, x, y, _ in program if color == DROP_BLACK]
    return rasterize(shape, centers, radius)


def compile_catalyst_drops(targets, wall, radius, stride):
    """各連結触媒面を固定半径C滴で塗る。連結面ごとに記憶を持つ。"""
    yy, xx = np.indices(wall.shape)
    program = []
    painted_regions = []
    for component, target in enumerate(targets):
        best = None
        for py in range(stride):
            for px in range(stride):
                selected = (target & ((yy - py) % stride == 0)
                            & ((xx - px) % stride == 0))
                centers = np.argwhere(selected)
                painted = rasterize(wall.shape, centers, radius) & (~wall)
                covered = int((painted & target).sum())
                spill = int((painted & (~target) & (~wall)).sum())
                candidate = (covered * 10 - spill, covered, -spill,
                             centers, painted)
                if best is None or candidate[:3] > best[:3]:
                    best = candidate
        _, _, _, centers, painted = best
        for y, x in centers:
            # component は構文には不要だが、診断時に面を分けるため保持する。
            program.append((DROP_CATALYST, int(x), int(y), 0, component))
        painted_regions.append(painted)
    return program, tuple(painted_regions)


def verify_catalyst_program(radius=8, stride=4):
    wall, _, _, first_center, second_center = build_cascade()
    targets = build_catalyst_regions(wall, first_center, second_center)
    program, regions = compile_catalyst_drops(
        targets, wall, radius, stride)
    result = run_cascade(True, True, True, 246,
                         catalyst_regions=regions)
    counts = {name: int(mask.sum())
              for name, mask in result["reactions"].items()}
    return program, regions, result, counts, targets


def run(wall, target, direction, frac=26, max_steps=1200):
    field = Medium(wall, frac, radius=3)
    yy, xx = np.indices(wall.shape)
    channel = ~target
    if direction == "L2R":
        source = channel & (xx >= 6) & (xx <= 8)
        far = channel & (xx >= W - 54) & (xx <= W - 14)
    else:
        source = channel & (xx >= W - 9) & (xx <= W - 7)
        far = channel & (xx >= 6) & (xx <= X_FUNNEL_START - 2)
    field.excite(source)
    reached = False
    trail = np.zeros_like(wall)
    for t in range(max_steps):
        excited = field.excited()
        trail |= excited
        reached |= bool((excited & far).any())
        if reached or not field.alive():
            return reached, t, trail
        field.step()
    return reached, None, trail


def main():
    target = analytic_diode(tip_width=8)
    print("固定半径の黒滴による漏斗ダイオード（theta=26%）")
    print("半径 間隔 | 黒DROP数 壁被覆率 格子位相 | L2R R2L | 判定")
    print("-" * 72)
    successful = []
    for radius, stride in ((2, 1), (3, 2), (4, 2), (4, 3),
                           (5, 3), (6, 4), (8, 5), (10, 6)):
        program, wall, phase = compile_black_drops(target, radius, stride)
        rebuilt = execute(program, target.shape, radius)
        assert np.array_equal(wall, rebuilt)
        l2r, _, _ = run(wall, target, "L2R")
        r2l, _, _ = run(wall, target, "R2L")
        coverage = 100 * wall.sum() / target.sum()
        ok = r2l and not l2r
        print(f" {radius:>3} {stride:>4} | {len(program):>8} "
              f"{coverage:>7.2f}% {str(phase):>8} |"
              f"  {int(l2r)}   {int(r2l)} | {'成立' if ok else '不成立'}")
        if ok:
            successful.append((len(program), radius, stride, program, wall))

    print("\n境界重点配置")
    print("半径 内部間隔/境界間隔 | 黒DROP数 壁被覆率 | L2R R2L | 判定")
    print("-" * 70)
    for radius, bulk, edge in ((3, 6, 2), (4, 6, 2), (4, 8, 2),
                               (5, 8, 2), (6, 10, 2), (8, 12, 2)):
        program, wall, _ = compile_layered_black_drops(
            target, radius, bulk, edge)
        l2r, _, _ = run(wall, target, "L2R")
        r2l, _, _ = run(wall, target, "R2L")
        coverage = 100 * wall.sum() / target.sum()
        ok = r2l and not l2r
        print(f" {radius:>3} {bulk:>6}/{edge:<4} | {len(program):>8} "
              f"{coverage:>7.2f}% |  {int(l2r)}   {int(r2l)} | "
              f"{'成立' if ok else '不成立'}")
        if ok:
            successful.append((len(program), radius, (bulk, edge),
                               program, wall))
    assert successful
    best = min(successful, key=lambda item: item[0])
    print(f"\n最少DROPの成立例: radius={best[1]}, stride={best[2]}, "
          f"black DROPs={best[0]}")

    print("\n固定半径8の触媒滴による二段AND")
    catalyst_program, regions, result, counts, targets = (
        verify_catalyst_program(radius=8, stride=16))
    coverage = [100 * (region & target).sum() / target.sum()
                for region, target in zip(regions, targets)]
    print("catalyst DROPs:", len(catalyst_program),
          "coverage:", [round(value, 2) for value in coverage])
    print("reactions:", counts, "output:", result["output"],
          "backflow:", result["backflow"], "stop:", result["stopped"])
    assert result["output"] and not result["backflow"]
    assert counts["R+B->A"] > 0 and counts["B+A->R"] > 0
    assert counts["A+R->B"] == 0 and result["stopped"] is not None

    print(" X Y Z | output backflow stop")
    print("-" * 34)
    for x_on in (False, True):
        for y_on in (False, True):
            for z_on in (False, True):
                if x_on and y_on and z_on:
                    case = result
                else:
                    case = run_cascade(x_on, y_on, z_on, 246,
                                       catalyst_regions=regions)
                expected = x_on and y_on and z_on
                print(f" {int(x_on)} {int(y_on)} {int(z_on)} |   "
                      f"{int(case['output'])}       "
                      f"{int(case['backflow'])}     "
                      f"{'yes' if case['stopped'] is not None else 'no'}")
                assert case["output"] == expected
                assert not case["backflow"]
                assert case["stopped"] is not None


if __name__ == "__main__":
    main()
