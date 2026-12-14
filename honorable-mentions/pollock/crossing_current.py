#!/usr/bin/env python3
"""現行の割合閾値規則による、二重漏斗型交差の再現実験。

通常の十字路は、横波から見ると縦路が急拡大になるため波を殺す。
そこで四つの腕を中央室へ向けて徐々に広げる。中央室では波が直進方向の
漏斗へは入れる一方、90 度曲がった漏斗では臨界波面を作れない。
"""
import numpy as np

from medium import Medium


FRAC = 26
ARM_HALF = 5          # 外側の流路幅 = 11
CHAMBER_HALF = 40     # 中央室の一辺 = 81
TAPER = 50            # 腕から中央室までの遷移長
MARGIN = 20


def component_count(mask):
    """沈殿の 4 連結成分数。"""
    h, w = mask.shape
    seen = np.zeros_like(mask, dtype=bool)
    count = 0
    for y in range(h):
        for x in range(w):
            if not mask[y, x] or seen[y, x]:
                continue
            count += 1
            seen[y, x] = True
            stack = [(y, x)]
            while stack:
                cy, cx = stack.pop()
                for dy, dx in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    ny, nx = cy + dy, cx + dx
                    if (0 <= ny < h and 0 <= nx < w and mask[ny, nx]
                            and not seen[ny, nx]):
                        seen[ny, nx] = True
                        stack.append((ny, nx))
    return count


def build_tapered_crossing(arm_half=ARM_HALF, chamber_half=CHAMBER_HALF,
                           taper=TAPER, margin=MARGIN):
    """中央室と四本のテーパ付き腕からなる、回転対称な交差を作る。"""
    size = 2 * (chamber_half + taper + margin) + 1
    center = size // 2
    yy, xx = np.indices((size, size))

    distance = np.abs(np.arange(size) - center)
    width = np.full(size, arm_half, dtype=float)
    width[distance <= chamber_half] = chamber_half
    ramp = ((distance > chamber_half)
            & (distance < chamber_half + taper))
    width[ramp] = (chamber_half
                   - (chamber_half - arm_half)
                   * (distance[ramp] - chamber_half) / taper)

    horizontal = np.abs(yy - center) <= width[xx]
    vertical = np.abs(xx - center) <= width[yy]
    wall = ~(horizontal | vertical)
    ports = {
        "L": horizontal & (xx <= 5),
        "R": horizontal & (xx >= size - 6),
        "T": vertical & (yy <= 5),
        "B": vertical & (yy >= size - 6),
    }
    return wall, ports


def build_abrupt_crossing(size=161, half=5):
    """比較対象: 旧実験と同じ、幅 11 の通常の十字路。"""
    center = size // 2
    yy, xx = np.indices((size, size))
    horizontal = np.abs(yy - center) <= half
    vertical = np.abs(xx - center) <= half
    wall = ~(horizontal | vertical)
    ports = {
        "L": horizontal & (xx <= 5),
        "R": horizontal & (xx >= size - 6),
        "T": vertical & (yy <= 5),
        "B": vertical & (yy >= size - 6),
    }
    return wall, ports


def run_one(wall, ports, source, frac=FRAC):
    medium = Medium(wall, frac)
    medium.excite(ports[source])
    reached = {name: False for name in ports}
    max_steps = 2 * max(wall.shape)
    for _ in range(max_steps):
        excited = medium.excited()
        for name, detector in ports.items():
            reached[name] |= bool((excited & detector).any())
        if not medium.alive():
            break
        medium.step()
    return reached


def run_pair(wall, ports, red=True, blue=True, delay=0, frac=FRAC):
    """赤=L→R、青=T→B。両場は独立し、同時興奮だけを沈殿にする。"""
    fields = [Medium(wall, frac), Medium(wall, frac)]
    reached = [{name: False for name in ports} for _ in fields]
    deposit = np.zeros(wall.shape, dtype=bool)
    last_event = delay if blue else 0
    max_steps = delay + 2 * max(wall.shape)

    for t in range(max_steps):
        if red and t == 0:
            fields[0].excite(ports["L"])
        if blue and t == delay:
            fields[1].excite(ports["T"])

        excited = [field.excited() for field in fields]
        deposit |= excited[0] & excited[1]
        for k in range(2):
            for name, detector in ports.items():
                reached[k][name] |= bool((excited[k] & detector).any())

        if t >= last_event and not any(field.alive() for field in fields):
            break
        for field in fields:
            field.step()

    return reached, deposit


def route(reached):
    return "".join(name for name in ("L", "R", "T", "B") if reached[name])


def main():
    abrupt_wall, abrupt_ports = build_abrupt_crossing()
    abrupt_l = run_one(abrupt_wall, abrupt_ports, "L")
    abrupt_t = run_one(abrupt_wall, abrupt_ports, "T")

    wall, ports = build_tapered_crossing()
    tapered_l = run_one(wall, ports, "L")
    tapered_t = run_one(wall, ports, "T")

    print("=" * 74)
    print("現行規則による交差: 通常の十字路 vs 二重漏斗型交差")
    print("=" * 74)
    print(f"通常十字路  θ={FRAC}%: L 入力 -> {route(abrupt_l):<4} / "
          f"T 入力 -> {route(abrupt_t):<4}")
    print(f"二重漏斗型  θ={FRAC}%: L 入力 -> {route(tapered_l):<4} / "
          f"T 入力 -> {route(tapered_t):<4}")

    assert not abrupt_l["R"] and not abrupt_t["B"]
    assert route(tapered_l) == "LR"
    assert route(tapered_t) == "TB"

    print("\n四方向対照（θ=26%）")
    expected = {"L": "LR", "R": "LR", "T": "TB", "B": "TB"}
    for source, wanted in expected.items():
        reached = run_one(wall, ports, source)
        print(f"{source} 入力 -> {route(reached)}")
        assert route(reached) == wanted

    print("\n閾値走査（到達したポート。入力ポート自身も含む）")
    print(f"{'θ%':>4} | {'L 入力':>8} | {'T 入力':>8} | 判定")
    print("-" * 44)
    for frac in range(23, 30):
        left = run_one(wall, ports, "L", frac)
        top = run_one(wall, ports, "T", frac)
        ok = route(left) == "LR" and route(top) == "TB"
        print(f"{frac:>4} | {route(left):>8} | {route(top):>8} | "
              f"{'★ 直進のみ' if ok else '-'}")

    print("\nθ=26% での幾何パラメータ対照")
    print(f"{'腕幅':>6} {'中央室幅':>8} {'テーパ長':>8} | 判定")
    print("-" * 46)
    geometries = [
        (3, 25, 30),
        (4, 40, 50),
        (5, 40, 50),
        (8, 35, 40),
        (10, 50, 60),
    ]
    for arm, chamber, taper in geometries:
        candidate_wall, candidate_ports = build_tapered_crossing(
            arm, chamber, taper)
        left = run_one(candidate_wall, candidate_ports, "L")
        top = run_one(candidate_wall, candidate_ports, "T")
        ok = route(left) == "LR" and route(top) == "TB"
        print(f"{2 * arm + 1:>6} {2 * chamber + 1:>8} {taper:>8} | "
              f"{'直進のみ' if ok else '不成立'}")
        assert ok

    solo_red, deposit_red = run_pair(wall, ports, red=True, blue=False)
    solo_blue, deposit_blue = run_pair(wall, ports, red=False, blue=True)
    both, deposit_both = run_pair(wall, ports)
    print("\n二色の同時実行")
    print(f"赤のみ: 赤={route(solo_red[0])}, 沈殿={int(deposit_red.sum())}")
    print(f"青のみ: 青={route(solo_blue[1])}, 沈殿={int(deposit_blue.sum())}")
    print(f"両方  : 赤={route(both[0])}, 青={route(both[1])}, "
          f"沈殿セル={int(deposit_both.sum())}, "
          f"b0={component_count(deposit_both)}")

    assert route(both[0]) == "LR" and route(both[1]) == "TB"
    assert not deposit_red.any() and not deposit_blue.any()
    assert deposit_both.any()


if __name__ == "__main__":
    main()
