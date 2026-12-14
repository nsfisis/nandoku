#!/usr/bin/env python3
"""現行規則による、ポート分離ゲートと二段接続の実験。"""
import numpy as np

from crossing_current import FRAC, build_tapered_crossing
from medium import Medium, disc_sum


PAD_X = 40
PAD_TOP = 60
OUTER_WIDTH = 70
NECK_WIDTH = 11
CHAMBER_HALF = 40
REACTION_RADIUS = 1
TAU = 20            # 反応の不応期。触媒はここで回復する


def build_isolated_gate(left_width=OUTER_WIDTH, right_width=OUTER_WIDTH,
                        output_width=OUTER_WIDTH):
    """左右を入力、上を生成物出力にした、入出力分離型の衝突ゲート。"""
    core, _ = build_tapered_crossing()
    n = core.shape[0]
    height = PAD_TOP + n
    width = 2 * PAD_X + n
    wall = np.ones((height, width), dtype=bool)
    wall[PAD_TOP:PAD_TOP + n, PAD_X:PAD_X + n] = core
    cy = PAD_TOP + n // 2
    cx = PAD_X + n // 2

    def carve_column(x, channel_width):
        half = max(1, int(round(channel_width / 2)))
        wall[cy - half:cy + half, x] = False

    def carve_row(y, channel_width):
        half = max(1, int(round(channel_width / 2)))
        wall[y, cx - half:cx + half] = False

    # 左右入力。外側の広い室から11セルの首へ急収縮する。
    for x in range(4, 30):
        carve_column(x, left_width)
        carve_column(width - 1 - x, right_width)
    for x in range(30, PAD_X):
        carve_column(x, NECK_WIDTH)
        carve_column(width - 1 - x, NECK_WIDTH)

    # 上出力。首から外へ向けて緩やかに拡大する。
    for y in range(4, PAD_TOP):
        ratio = (PAD_TOP - y) / (PAD_TOP - 4)
        carve_row(y, NECK_WIDTH * (1 - ratio) + output_width * ratio)

    yy, xx = np.indices(wall.shape)
    # 下腕を閉じ、生成物の出力先を上だけにする。
    wall[(yy > cy + CHAMBER_HALF)
         & (xx >= PAD_X) & (xx < PAD_X + n)] = True

    sources = {
        "L": (xx >= 6) & (xx <= 8) & (~wall),
        "R": (xx >= width - 9) & (xx <= width - 7) & (~wall),
    }
    ports = {
        "L": (xx < 15) & (~wall),
        "R": (xx > width - 15) & (~wall),
        "T": (yy < 15) & (~wall),
    }
    return wall, sources, ports, (cy, cx)


def place(mask, canvas, oy, ox):
    """局所マスクを大域キャンバスへ配置する。"""
    h, w = mask.shape
    canvas[oy:oy + h, ox:ox + w] |= mask


def build_cascade(link_width=31):
    """第一段の上出力を、90度回転した第二段の下入力へ直結する。"""
    first, first_sources, _, first_center = build_isolated_gate(
        output_width=link_width)
    second_base, second_sources_base, second_ports_base, second_center_base = (
        build_isolated_gate(right_width=link_width))
    second = np.rot90(second_base, -1)

    # 互いの外側ポートを8セルの短い流路でつなぐ。
    first_origin = (301, 0)
    second_origin = (0, 40)
    height = first_origin[0] + first.shape[0]
    width = max(first.shape[1], second_origin[1] + second.shape[1])
    open_canvas = np.zeros((height, width), dtype=bool)
    place(~first, open_canvas, *first_origin)
    place(~second, open_canvas, *second_origin)
    center_x = first_origin[1] + first_center[1]
    half = max(1, int(round(link_width / 2)))
    open_canvas[292:306, center_x - half:center_x + half] = True
    wall = ~open_canvas

    sources = {}
    for name, source in first_sources.items():
        target = np.zeros_like(wall)
        target[first_origin[0]:first_origin[0] + first.shape[0],
               :first.shape[1]] = source
        sources["first_" + name] = target
    # 第二段の原L入力は時計回り回転後の上入力。
    second_top = np.rot90(second_sources_base["L"], -1)
    target = np.zeros_like(wall)
    sh, sw = second.shape
    target[:sh, second_origin[1]:second_origin[1] + sw] = second_top
    sources["second_top"] = target

    second_output_local = np.rot90(second_ports_base["T"], -1)
    second_output = np.zeros_like(wall)
    second_output[:sh, second_origin[1]:second_origin[1] + sw] = (
        second_output_local)

    first_c = (first_origin[0] + first_center[0],
               first_origin[1] + first_center[1])
    # 時計回り: (y, x) -> (x, H-1-y)
    second_c_local = (second_center_base[1],
                      second_base.shape[0] - 1 - second_center_base[0])
    second_c = (second_origin[0] + second_c_local[0],
                second_origin[1] + second_c_local[1])
    return wall, sources, second_output, first_c, second_c


def probe_cascade_link(link_width):
    """第一段で作った生成物が第二段中央へ届くかだけを測る。"""
    wall, sources, _, first_center, second_center = build_cascade(link_width)
    fields = [Medium(wall, FRAC) for _ in range(3)]
    fields[0].excite(sources["first_L"])
    fields[1].excite(sources["first_R"])
    deposit = np.zeros_like(wall)
    cool = np.zeros(wall.shape, dtype=np.int16)
    first_second = None
    min_y = wall.shape[0]
    for t in range(2 * max(wall.shape)):
        excited = [field.excited() for field in fields]
        new = excited[0] & excited[1] & (cool == 0)
        if new.any():
            seed = reaction_seed(new, wall)
            deposit |= new
            cool[new] = TAU            # 反応したセルだけが休む
            fields[2].excite(seed)
        ys = np.where(excited[2])[0]
        if ys.size:
            min_y = min(min_y, int(ys.min()))
        cy, cx = second_center
        if excited[2][cy - 3:cy + 4, cx - 3:cx + 4].any():
            first_second = t
            break
        if t and not any(field.alive() for field in fields):
            break
        cool = np.maximum(cool - 1, 0)
        for field in fields:
            field.step()
    return first_second, min_y, t


def input_travel_time(link_width=31):
    """第二段の外部（上）入力から中央までの先頭到達時間。"""
    wall, sources, _, _, center = build_cascade(link_width)
    field = Medium(wall, FRAC)
    field.excite(sources["second_top"])
    cy, cx = center
    for t in range(2 * max(wall.shape)):
        if field.excited()[cy - 3:cy + 4, cx - 3:cx + 4].any():
            return t
        if not field.alive():
            break
        field.step()
    return None


def reverse_link_probe(link_width=31):
    """第二段の出力側から入れた波が段間配線を越えないことを調べる。"""
    wall, _, output, _, second_center = build_cascade(link_width)
    field = Medium(wall, FRAC)
    field.excite(output)
    cx = second_center[1]
    crossed = np.zeros_like(wall)
    crossed[306:321, cx - 20:cx + 20] = ~wall[306:321,
                                                    cx - 20:cx + 20]
    reached_center = False
    reached_link = False
    for t in range(2 * max(wall.shape)):
        excited = field.excited()
        cy, cx = second_center
        reached_center |= bool(excited[cy - 3:cy + 4,
                                       cx - 3:cx + 4].any())
        reached_link |= bool((excited & crossed).any())
        if not field.alive():
            return reached_center, reached_link, t
        field.step()
    return reached_center, reached_link, None


REACTIONS = (
    (0, 1, 2, "R+B->A"),
    (1, 2, 0, "B+A->R"),
    (2, 0, 1, "A+R->B"),
)


def build_catalyst_regions(wall, first_center, second_center):
    """二段ゲートの一回使い切り触媒面を返す。"""
    yy, xx = np.indices(wall.shape)
    fcy, fcx = first_center
    scy, scx = second_center
    # 触媒面は中央室と生成物側の漏斗までを覆う。第一段は上向き、
    # 時計回りに置いた第二段は右向きである。
    first = ((yy >= fcy - 100) & (yy <= fcy + CHAMBER_HALF)
             & (np.abs(xx - fcx) <= CHAMBER_HALF) & (~wall))
    second = ((np.abs(yy - scy) <= CHAMBER_HALF)
              & (xx >= scx - CHAMBER_HALF) & (xx <= scx + 100)
              & (~wall))
    return first, second


def run_cascade(x_on, y_on, z_on, second_delay, link_width=31,
                keep_frames=False, catalyst_regions=None):
    """(X AND Y) AND Z。各ゲートは一回だけ働く局所触媒を持つ。"""
    wall, sources, output, first_center, second_center = build_cascade(
        link_width)
    fields = [Medium(wall, FRAC) for _ in range(3)]  # R, B, A
    deposit = np.zeros_like(wall)
    cool = np.zeros(wall.shape, dtype=np.int16)
    reaction_cells = {name: np.zeros_like(wall) for *_, name in REACTIONS}
    trails = [np.zeros_like(wall) for _ in fields]
    if catalyst_regions is None:
        catalyst_regions = build_catalyst_regions(
            wall, first_center, second_center)
    first_catalyst, second_catalyst = catalyst_regions
    catalysts = [
        {"region": first_catalyst, "reaction": None},
        {"region": second_catalyst, "reaction": None},
    ]
    first_output = None
    backflow = False
    frames = []
    link_detector = np.zeros_like(wall)
    link_x = second_center[1]
    link_detector[306:321, link_x - 20:link_x + 20] = (
        ~wall[306:321, link_x - 20:link_x + 20])

    max_steps = second_delay + 2 * max(wall.shape)
    for t in range(max_steps):
        if t == 0 and x_on:
            fields[0].excite(sources["first_L"])
        if t == 0 and y_on:
            fields[1].excite(sources["first_R"])
        if t == second_delay and z_on:
            fields[1].excite(sources["second_top"])

        excited = [field.excited() for field in fields]
        for i, mask in enumerate(excited):
            trails[i] |= mask
        products = [np.zeros_like(wall) for _ in fields]
        occupied = excited[0].astype(np.uint8)
        occupied += excited[1].astype(np.uint8)
        occupied += excited[2].astype(np.uint8)
        new_reactions = np.zeros_like(wall)
        for catalyst in catalysts:
            # 触媒は最初に受けた二色の組を記憶し、そのパルスが通過する間だけ
            # 同じ反応を続ける。他の組には再利用されない（一回使い切り）。
            if catalyst["reaction"] is None:
                for reaction in REACTIONS:
                    a, b, _, _ = reaction
                    candidate = (excited[a] & excited[b]
                                 & (occupied == 2) & catalyst["region"])
                    if candidate.any():
                        catalyst["reaction"] = reaction
                        break
            if catalyst["reaction"] is not None:
                a, b, product, name = catalyst["reaction"]
                collision = (excited[a] & excited[b] & (occupied == 2)
                             & catalyst["region"] & (cool == 0))
                if collision.any():
                    reaction_cells[name] |= collision
                    products[product] |= reaction_seed(collision, wall)
                    new_reactions |= collision
        if new_reactions.any():
            deposit |= new_reactions          # 沈殿(絵)は永続
            cool[new_reactions] = TAU         # 反応したセルだけが τ 休む
            for i, seed in enumerate(products):
                if seed.any():
                    fields[i].excite(seed)

        if excited[0][output].any() and first_output is None:
            first_output = t
        if catalysts[1]["reaction"] is not None:
            backflow |= bool((excited[0] & link_detector).any())
        if keep_frames and (t % 8 == 0 or new_reactions.any()):
            frames.append((t, [item.copy() for item in excited],
                           deposit.copy()))
        if t > second_delay and not any(field.alive() for field in fields):
            return {
                "output": first_output is not None,
                "first_output": first_output,
                "backflow": backflow,
                "stopped": t,
                "deposit": deposit,
                "reactions": reaction_cells,
                "trails": trails,
                "wall": wall,
                "centers": (first_center, second_center),
                "frames": frames,
            }
        cool = np.maximum(cool - 1, 0)
        for field in fields:
            field.step()
    return {
        "output": first_output is not None,
        "first_output": first_output,
        "backflow": backflow,
        "stopped": None,
        "deposit": deposit,
        "reactions": reaction_cells,
        "trails": trails,
        "wall": wall,
        "centers": (first_center, second_center),
        "frames": frames,
    }


def reaction_seed(mask, wall):
    return ((disc_sum(mask, REACTION_RADIUS) > 0) | mask) & (~wall)


def probe_gate(source):
    wall, sources, ports, _ = build_isolated_gate()
    field = Medium(wall, FRAC)
    field.excite(sources[source])
    reached = {name: False for name in ports}
    for _ in range(2 * max(wall.shape)):
        excited = field.excited()
        for name, detector in ports.items():
            reached[name] |= bool((excited & detector).any())
        if not field.alive():
            break
        field.step()
    return reached


def run_gate(left_on, right_on):
    wall, sources, ports, _ = build_isolated_gate()
    fields = [Medium(wall, FRAC) for _ in range(3)]
    deposit = np.zeros_like(wall)
    cool = np.zeros(wall.shape, dtype=np.int16)
    reached = [{name: False for name in ports} for _ in fields]
    for t in range(2 * max(wall.shape)):
        if t == 0 and left_on:
            fields[0].excite(sources["L"])
        if t == 0 and right_on:
            fields[1].excite(sources["R"])
        excited = [field.excited() for field in fields]
        new = excited[0] & excited[1] & (cool == 0)
        if new.any():
            seed = reaction_seed(new, wall)
            deposit |= new
            cool[new] = TAU            # 反応したセルだけが休む
            fields[2].excite(seed)
        for i, field_excited in enumerate(excited):
            for name, detector in ports.items():
                reached[i][name] |= bool((field_excited & detector).any())
        if t and not any(field.alive() for field in fields):
            return reached, deposit, t
        cool = np.maximum(cool - 1, 0)
        for field in fields:
            field.step()
    return reached, deposit, None


def main():
    print("入出力分離型ゲート")
    left_probe = probe_gate("L")
    right_probe = probe_gate("R")
    print("左プローブ:", left_probe)
    print("右プローブ:", right_probe)
    assert left_probe == {"L": True, "R": False, "T": False}
    assert right_probe == {"L": False, "R": True, "T": False}
    for left, right in ((0, 0), (1, 0), (0, 1), (1, 1)):
        reached, deposit, stopped = run_gate(left, right)
        print(left, right, "deposit", int(deposit.sum()),
              "product", reached[2], "stop", stopped)
        expected = bool(left and right)
        assert bool(deposit.any()) == expected
        assert reached[2] == {"L": False, "R": False, "T": expected}
        assert stopped is not None

    link_width = 31
    product_time, min_y, _ = probe_cascade_link(link_width)
    input_time = input_travel_time(link_width)
    delay = product_time - input_time
    print("\n二段接続の同期")
    print("第一段生成物の第二段中央到達:", product_time)
    print("第二段外部入力の移動時間:", input_time)
    print("第二段入力のDROP時刻:", delay)
    reverse = reverse_link_probe(link_width)
    print("第二段出力からの逆向きプローブ（中央, 段間越え, 停止）:", reverse)
    assert reverse[0] and not reverse[1] and reverse[2] is not None
    print("\n二段AND真理値表: (X AND Y) AND Z")
    print(" X  Y  Z | 第一段 第二段 出力 停止")
    print("-" * 38)
    for x_on in (False, True):
        for y_on in (False, True):
            for z_on in (False, True):
                result = run_cascade(x_on, y_on, z_on, delay, link_width)
                counts = {name: int(mask.sum())
                          for name, mask in result["reactions"].items()}
                first = counts["R+B->A"] > 0
                second = counts["B+A->R"] > 0
                expected_first = x_on and y_on
                expected_output = x_on and y_on and z_on
                print(f" {int(x_on)}  {int(y_on)}  {int(z_on)} |"
                      f"    {int(first)}      {int(second)}    "
                      f"{int(result['output'])}   "
                      f"{'yes' if result['stopped'] is not None else 'no'}")
                assert first == expected_first
                assert second == expected_output
                assert result["output"] == expected_output
                assert not result["backflow"]
                assert counts["A+R->B"] == 0
                assert result["stopped"] is not None


if __name__ == "__main__":
    main()
