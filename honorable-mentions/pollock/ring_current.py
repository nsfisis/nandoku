#!/usr/bin/env python3
"""リング記憶。閉じた流路を回り続ける波は 1 ビットの記憶であり、
同時に「止まらないプログラム」でもある（`01_concept.md` §4）。

素朴に 1 点を励起すると、時計回りと反時計回りの波が生まれて反対側で
正面衝突し、対消滅して何も残らない。**片方向にする必要がある。**
そこで検証済みの漏斗ダイオード（`03_elements.md` §5）をリングに 1 つ挟む。
順方向は緩やかな拡大なので通り、逆方向は急拡大で阻止される。
"""
import numpy as np

from crossing_current import FRAC
from medium import Medium

HALF = 5              # 流路の幅 = 11
DIODE_LEN = 50        # 漏斗の長さ
DIODE_W = 44          # 漏斗の最大幅
PAD = DIODE_W // 2 + 12   # 漏斗が枠からはみ出さない余白


MIN_STRAIGHT = 20 + DIODE_LEN + 30 + 20     # 漏斗が直線部に収まる最小長


def build_ring(radius=40, straight=160, diode=True):
    """競走路型のリング。上の直線部に漏斗ダイオードを 1 つ置く。"""
    if diode and straight < MIN_STRAIGHT:
        raise ValueError(f"直線部が短い（漏斗に {MIN_STRAIGHT} 以上要る）")
    height = 2 * (radius + HALF) + 2 * PAD
    width = straight + 2 * (radius + HALF) + 2 * PAD
    cy = height // 2
    x0 = PAD + radius + HALF
    x1 = x0 + straight

    yy, xx = np.indices((height, width))
    # 中心線 = 線分 (cy, x0)-(cy, x1) から距離 radius の等距離集合
    dx = np.clip(xx, x0, x1)
    dist = np.sqrt((yy - cy) ** 2 + (xx - dx) ** 2)
    wall = ~(np.abs(dist - radius) <= HALF)

    if not diode:
        return wall, (cy - radius, x0 + 20), cy, (x0, x1)

    # 上の直線部を一度埋めてから、漏斗として彫り直す
    start = x0 + 20
    end = start + DIODE_LEN + 30
    top = cy - radius
    band = (yy < cy) & (xx >= start) & (xx < end)
    wall[band] = True
    # 端の幅はリングと厳密に揃える。1 セルでもずれると、そこが急拡大になって
    # 順方向の波まで死ぬ（実際に一度そうなった）。
    for x in range(start, end):
        if x - start < DIODE_LEN:                     # 緩やかに広がる
            ratio = (x - start) / DIODE_LEN
            h = int(round(HALF + (DIODE_W / 2 - HALF) * ratio))
        else:                                          # 急に絞る
            h = HALF
        # top-h が負になると numpy のスライスが末尾から数えて空になり、
        # そこだけ彫られずに流路が塞がる。実際に一度これで死んだ。
        wall[max(0, top - h):top + h + 1, x] = False
    # 注入点は漏斗の**出口のすぐ先**に置く。
    # 逆向きに出た波はその場で漏斗の急拡大に当たって死に、
    # 順方向の波だけが一周して戻ってくる。
    return wall, (top, end + 14), cy, (x0, x1)


def disc(shape, point, r=8):
    yy, xx = np.indices(shape)
    return (yy - point[0]) ** 2 + (xx - point[1]) ** 2 <= r * r


def run(wall, source, steps, detector=None):
    """周回するか。戻り値は (最後まで生きていたか, 検出面の通過回数, 消えた時刻)。"""
    field = Medium(wall, FRAC)
    field.excite(disc(wall.shape, source) & (~wall))
    passes, hot, died = 0, False, None
    for t in range(steps):
        excited = field.excited()
        if detector is not None:
            live = bool((excited & detector).any())
            if live and not hot:
                passes += 1
            hot = live
        if t and not field.alive():
            died = t
            return False, passes, died
        field.step()
    return True, passes, None


def main():
    steps = 4000
    print("=" * 74)
    print(f"1. ダイオードの有無で周回するか（{steps} ステップ）")
    print("=" * 74)
    print(f"{'半径':>5} {'直線部':>6} {'ダイオード':>10} |"
          f" {'生存':>5} {'通過回数':>8} {'消滅時刻':>8} | 判定")
    print("-" * 74)
    best = None
    for radius in (30, 40, 50, 60):
        for diode in (False, True):
            wall, source, cy, (x0, x1) = build_ring(radius, 160, diode)
            yy, xx = np.indices(wall.shape)
            # 下の直線部の中ほどを横切る検出面
            detector = ((yy > cy) & (np.abs(xx - (x1 - 20)) <= 1) & (~wall))
            alive, passes, died = run(wall, source, steps, detector)
            if alive and diode and best is None:
                best = radius
            print(f"{radius:>5} {160:>6} {'あり' if diode else 'なし':>10} |"
                  f" {'★' if alive else '-':>5} {passes:>8}"
                  f" {str(died):>8} |"
                  f" {'周回している' if alive else '消えた'}")
    if best is None:
        print("\n  => 周回する構成が見つからなかった")
        return 1

    print()
    print("=" * 74)
    print(f"2. 本当に止まらないか（半径 {best}・長く回す）")
    print("=" * 74)
    wall, source, cy, (x0, x1) = build_ring(best, 160, True)
    yy, xx = np.indices(wall.shape)
    detector = ((yy > cy) & (np.abs(xx - (x1 - 20)) <= 1) & (~wall))
    for steps in (2000, 8000, 20000):
        alive, passes, died = run(wall, source, steps, detector)
        lap = steps / passes if passes else float("nan")
        print(f"  {steps:>6} ステップ: {'生存' if alive else '消滅 t=' + str(died)}"
              f"  通過 {passes:>4} 回  1周 {lap:.1f} ステップ")

    print()
    print("=" * 74)
    print("3. 1 ビットの記憶として読む")
    print("=" * 74)
    wall, source, cy, (x0, x1) = build_ring(best, 160, True)
    yy, xx = np.indices(wall.shape)
    detector = ((yy > cy) & (np.abs(xx - (x1 - 20)) <= 1) & (~wall))
    print(f"{'書いた値':>8} | {'2000歩後に波があるか':>20} | 読み出した値")
    print("-" * 52)
    for bit in (0, 1):
        field = Medium(wall, FRAC)
        if bit:
            field.excite(disc(wall.shape, source) & (~wall))
        for _ in range(2000):
            if not field.alive():
                break
            field.step()
        read = int(field.alive())
        print(f"{bit:>8} | {'あり' if read else 'なし':>20} | {read}"
              f"  {'OK' if read == bit else 'NG'}")

    print()
    print("=" * 74)
    print("4. リングの大きさの走査（ダイオードあり・4000 ステップ）")
    print("=" * 74)
    print(f"{'半径':>5} {'直線部':>6} | {'キャンバス':>12} {'生存':>5} {'1周':>7}")
    print("-" * 52)
    for radius in (20, 25, 30, 35, 40, 50, 60, 80):
        for straight in (120, 160, 240):
            wall, source, cy, (x0, x1) = build_ring(radius, straight, True)
            yy, xx = np.indices(wall.shape)
            detector = ((yy > cy) & (np.abs(xx - (x1 - 20)) <= 1) & (~wall))
            alive, passes, died = run(wall, source, 4000, detector)
            lap = f"{4000 / passes:.0f}" if passes else "-"
            print(f"{radius:>5} {straight:>6} |"
                  f" {wall.shape[0]}×{wall.shape[1]}".rjust(14)
                  + f" {'★' if alive else '-':>5} {lap:>7}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
