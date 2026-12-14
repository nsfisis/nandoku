#!/usr/bin/env python3
"""3 リテラルの項 —— 二段の反応で A AND B AND C を作る。

反応室は異なる 2 色しか見ないので、1 つの部屋では 2 リテラルまでしか組めない。
3 つ目は**二段にする**しかない（`03_elements.md` §10 の三色循環反応）。

    段1: A(赤) AND B(青)  -> 琥珀の波が出る
    段2: 琥珀 AND C(赤)   -> 沈殿（出力窓の中）

反応表は R+B→A, B+A→R, A+R→B なので、2 色の積は必ず第三の色になる。
変数に色を固定していると、段1 の生成物（琥珀）と C（琥珀）が同色になって反応しない。
**色は滴ごとに決められる**ので、段2 では C を赤で落とす。これで回避できる。
"""
import numpy as np

import halfadder as ha
import cascade_current as cc
import interpreter as it
from compile_sample import compile_walls
from crossing_current import FRAC, build_tapered_crossing
from medium import Medium

WIDTH, HEIGHT = 1200, 1600
# 一辺 131。一辺 201 では琥珀が下の腕へ抜けられなかった。
ROOM = dict(arm_half=5, chamber_half=25, taper=30, margin=10)
SIZE = 2 * (ROOM["chamber_half"] + ROOM["taper"] + ROOM["margin"]) + 1
GAP = 12
DIODE_LEN, DIODE_W = 50, 60
LINK_HALF = 15      # 段間の流路の幅 = 31（§10 と同じ）


def build():
    """段1 は検証済みの入出力分離ゲートをそのまま使う。

    素の交差だと**単独の入力がそのまま上へ抜けて**しまい、段2 で生成物と
    反応して誤発火する（実測で確認）。`cascade_current.build_isolated_gate` は
    単独入力が出力腕へ届かないことが検証済み（左プローブ T=False）なので、
    それを丸ごと貼り込む。
    """
    band_y = (HEIGHT // 5, HEIGHT // 3)
    cell_x = (WIDTH // 4, WIDTH // 4 + (WIDTH // 2) // 8)
    x = sum(cell_x) // 2
    second = ((band_y[0] + band_y[1]) // 2, x)

    # 出力腕は幅 31 で作る。既定の 70 だと出力の漏斗が広すぎて、
    # 生成物がそこを登れない（§10 も `output_width=link_width` にしている）。
    gate, gate_src, _, _ = cc.build_isolated_gate(output_width=2 * LINK_HALF + 1)
    gh, gw = gate.shape
    out_x = gw // 2 + 0                       # 出力腕（上）の位置
    def slab_points(mask, count=5):
        """帯状のソースを、半径8 の滴を並べて近似する。

        1 滴だけだと波面が細く、反応の種が小さくなって生成物が
        出力テーパを登れない（§10 は幅70 の平面波だった）。
        入力ポートは 1 ビットで何滴でも落とせるので、並べればよい。
        """
        ys, xs = np.where(mask)
        lo, hi, col = ys.min(), ys.max(), int(xs.mean())
        step = max(1, (hi - lo) // (count - 1))
        return [(int(y), col) for y in range(lo + 4, hi - 3, step)][:count]

    left_local = slab_points(gate_src["L"])
    right_local = slab_points(gate_src["R"])
    # 出力腕の実際の x を測る（上端の開口の中央）
    open_top = np.where(~gate[0])[0]
    if open_top.size:
        out_x = int(open_top.mean())

    oy = second[0] + SIZE // 2 + 120
    ox = x - out_x
    assert ox >= 0 and ox + gw < WIDTH, "段1 が横にはみ出す"
    assert oy + gh < HEIGHT, "段1 が縦にはみ出す"
    assert oy > band_y[1], "段1 が出力窓に掛かっている"

    wall = np.ones((HEIGHT, WIDTH), dtype=bool)
    wall[oy:oy + gh, ox:ox + gw] = gate
    core, _ = build_tapered_crossing(**ROOM)
    ha.place(wall, core, second)
    ha.seal(wall, second, SIZE, ROOM["chamber_half"], {"B", "L"})

    # ゲートの出力は上部の広い部屋で行き止まりになっている（最上行は壁）。
    # そこを連絡路へ開ける。広い部屋から幅11 へ絞るので、生成物は通る。
    ha.carve_v(wall, x, oy, oy + 10, half=LINK_HALF)

    # 連絡路。段2 の入力が逆流しないよう漏斗ダイオードを入れる
    lo, hi = second[0] + SIZE // 2, oy
    ha.carve_v(wall, x, lo, hi, half=LINK_HALF)
    for step in range(DIODE_LEN):
        y = hi - step
        ratio = step / DIODE_LEN
        half = int(round(LINK_HALF + (DIODE_W / 2 - LINK_HALF) * ratio))
        wall[y, max(0, x - half):x + half + 1] = False

    points = {
        "a": [(y + oy, x2 + ox) for y, x2 in left_local],
        "b": [(y + oy, x2 + ox) for y, x2 in right_local],
        "c": [ha.stub(wall, second, SIZE, "L")],
    }
    # ブロックの幾何中心ではなく、**反応室の中心**を返す。
    # ここを取り違えると触媒がずれて反応しない（実際にそれで詰まった）。
    core_size = gh - cc.PAD_TOP
    first = (oy + cc.PAD_TOP + core_size // 2, ox + out_x)
    return wall, points, first, second


def catalyst_for(centre, span=44, stride=11, up=0):
    """触媒滴を並べる。

    `up` を与えると、中心から上へその距離まで覆う。段1 ではこれが要る。
    生成物は一発の波ではなく、赤と青が出力漏斗を掃くあいだ**再生され続ける**。
    反応室のまわりだけに触媒を置くと、漏斗の途中で琥珀が尽きて登れない
    （§10 の触媒面が「中央室から出力漏斗まで」なのはこのため）。
    """
    top = centre[0] - max(span, up)
    return [(x, y)
            for y in range(top, centre[0] + span + 1, stride)
            for x in range(centre[1] - span, centre[1] + span + 1, stride)]


def arrival(wall, points, target, radius=8):
    field = Medium(wall, FRAC)
    mask = np.zeros(wall.shape, dtype=bool)
    for point in (points if isinstance(points, list) else [points]):
        mask |= ha.disc(wall.shape, point)
    field.excite(mask & (~wall))
    probe = ha.disc(wall.shape, target, radius) & (~wall)
    for t in range(4 * max(wall.shape)):
        if (field.excited() & probe).any():
            return t
        if t and not field.alive():
            return None
        field.step()
    return None


def product_arrival(base, drops, wall, target, radius=8):
    """段1 の生成物（琥珀）が段2 の中央へ届く時刻を、反応込みで測る。"""
    probe = ha.disc(wall.shape, target, radius) & (~wall)
    seen = []

    def watch(t, excited, deposit):
        if not seen and (excited[2] & probe).any():
            seen.append(t)

    it.execute(WIDTH, HEIGHT, base + drops, on_frame=watch, frame_every=1)
    return seen[0] if seen else None


def emit_program(path, names, source):
    """3 リテラルの項を、入力ポート付きのプログラムとして書き出す。

    `compile.py` から呼ばれる。配置は本ファイルの実験そのままで、
    入力の名前だけを式から受け取る。
    """
    wall, points, first, second = build()
    black, painted = compile_walls(wall)
    base = [("K", x, y, 0) for x, y in black]
    catalyst = catalyst_for(first, up=110) + catalyst_for(second)
    base += [("C", x, y, 0) for x, y in catalyst]

    a_at = arrival(painted, points["a"], first)
    b_at = arrival(painted, points["b"], first)
    late = max(a_at, b_at)
    ta, tb = late - a_at, late - b_at
    stage1 = ([("R", p[1], p[0], ta) for p in points["a"]]
              + [("B", p[1], p[0], tb) for p in points["b"]])
    prod = product_arrival(base, stage1, painted, second)
    assert prod is not None, "段1 の生成物が段2 へ届かない"
    c_at = arrival(painted, points["c"], second)
    tc_time = prod - c_at
    assert tc_time >= 0, "3 つ目のリテラルを負の時刻に落とすことになる"

    first_name, second_name, third_name = names
    lines = [
        f"# {source}",
        "#",
        "# 3 リテラルの項。反応室は異なる 2 色しか見ないので、1 つの部屋では",
        "# 2 リテラルまでしか組めない。3 つ目には二段の反応が要る。",
        "#",
        f"#   段1: {first_name}(赤) AND {second_name}(青) -> 琥珀の波",
        f"#   段2: 琥珀 AND {third_name}(赤) -> 沈殿（出力窓の中）",
        "#",
        "# 反応表は R+B→A, B+A→R, A+R→B なので、2 色の積は必ず第三の色になる。",
        f"# だから段2 では {third_name} を琥珀ではなく**赤**で落とす。",
        "",
        f"CANVAS {WIDTH} {HEIGHT}",
        "",
        "# --- 黒（不動壁）: 二段の回路 ---",
    ]
    lines += [f"DROP K {x} {y} 0" for x, y in black]
    lines += ["", "# --- 触媒: 段1 は出力漏斗まで覆う（生成物はそこで再生される） ---"]
    lines += [f"DROP C {x} {y} 0" for x, y in catalyst]
    lines += ["", "# --- 入力ポート ---"]
    lines += [f"IN {first_name} R {p[1]} {p[0]} {ta}" for p in points["a"]]
    lines += [f"IN {second_name} B {p[1]} {p[0]} {tb}" for p in points["b"]]
    lines += [f"IN {third_name} R {p[1]} {p[0]} {tc_time}" for p in points["c"]]
    lines.append("")
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(lines))
    return len(black), len(catalyst)


def main():
    wall, points, first, second = build()
    black, painted = compile_walls(wall)
    print(f"キャンバス {WIDTH}×{HEIGHT}  黒滴 {len(black)} 個  "
          f"壁被覆 {100 * painted.sum() / wall.sum():.2f}%")
    print(f"  段1 {first}（出力窓の外）  段2 {second}（出力窓の中）")
    for name, ps in points.items():
        print(f"  {name}: {len(ps)} 滴  " +
              " ".join(f"(x={p[1]},y={p[0]})" for p in ps[:3])
              + (" ..." if len(ps) > 3 else ""))

    base = [("K", x, y, 0) for x, y in black]
    base += [("C", x, y, 0) for x, y in catalyst_for(first, up=110)]
    base += [("C", x, y, 0) for x, y in catalyst_for(second)]

    # 段1 で A と B を同着させる
    a_at = arrival(painted, points["a"], first)
    b_at = arrival(painted, points["b"], first)
    late = max(a_at, b_at)
    ta, tb = late - a_at, late - b_at
    print(f"\n  段1 到達 A t={a_at} / B t={b_at} -> 滴下 A t={ta} / B t={tb}")

    stage1 = ([("R", p[1], p[0], ta) for p in points["a"]]
              + [("B", p[1], p[0], tb) for p in points["b"]])
    prod = product_arrival(base, stage1, painted, second)
    assert prod is not None, "段1 の生成物が段2 へ届かない"
    c_at = arrival(painted, points["c"], second)
    tc = prod - c_at
    print(f"  生成物が段2 へ届く t={prod} / C の到達 t={c_at} -> 滴下 C t={tc}")
    assert tc >= 0, "C を負の時刻に落とすことになる（配置が近すぎる）"

    ports = {
        "A": [("R", p[1], p[0], ta) for p in points["a"]],
        "B": [("B", p[1], p[0], tb) for p in points["b"]],
        # 段2 では C を**赤**で落とす。琥珀のままだと生成物と同色で反応しない
        "C": [("R", p[1], p[0], tc) for p in points["c"]],
    }
    window = it.output_window((HEIGHT, WIDTH))
    print(f"\n{'A':>2} {'B':>2} {'C':>2} | {'窓内の沈殿':>10} {'全沈殿':>7}"
          f" {'停止':>6} | 期待 判定")
    print("-" * 58)
    ok = True
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1):
                extra = []
                for name, bit in (("A", a), ("B", b), ("C", c)):
                    if bit:
                        extra += ports[name]
                result = it.execute(WIDTH, HEIGHT, base + extra)
                inside = int(result["deposit"][window].sum())
                expected = a and b and c
                good = (inside > 0) == bool(expected) \
                    and result["stopped"] is not None
                ok &= good
                print(f"{a:>2} {b:>2} {c:>2} | {inside:>10} {result['cells']:>7}"
                      f" {str(result['stopped']):>6} | {int(expected):>4}"
                      f" {'OK' if good else 'NG'}")
    print()
    print("3 リテラルの項 (A AND B AND C):", "★ 成立" if ok else "不成立")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
