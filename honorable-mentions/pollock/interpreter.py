#!/usr/bin/env python3
"""リファレンス実装。滴下操作列を読んで興奮媒質の上で実行し、1ビットを返す。

プログラムは文字列の意味を持たない。滴下の位置と時刻だけがプログラムである。

    # コメント
    CANVAS <幅> <高さ>
    DROP <インク> <x> <y> <t>

インクは K（黒・不動壁）/ C（触媒）/ R・B・A（色）。
すべてのインクの円盤半径は 8 で固定されている。

プログラムには二つの相がある。

    ── 第1相：場所づくり。時刻の欄がない ──
    FILL  <K|C>                        皿全面を壁／触媒にする
    WALL  <形>                         壁を足す
    CARVE <形>                         壁を彫って流路にする
    CAT   <形>                         触媒面を置く

    <形> は RECT  <x1> <y1> <x2> <y2>
           DISC  <cx> <cy> r=<半径>
           LINE  <x1> <y1> <x2> <y2> w=<幅>
           ARC   <cx> <cy> r=<半径> a=<開始>..<終了> w=<幅>
           TAPER <x1> <y1> <x2> <y2> w=<始めの幅>..<終わりの幅>

    ── 第2相：演算。時刻を持つ ──
    DROP <インク> <x> <y> <t> [x<回数>] [+<間隔>]
    IN   <名前> <色> <x> <y> <t> [x<回数>] [+<間隔>]

第1相は滴の省略記法でしかない。**壁は輪郭しか意味を持たない**（内部に波は
触れない）ので、輪郭を線で書けば滴の列は機械が起こせる。相の境界は暗黙で、
最初の色の滴が落ちた時点で幾何が凍り、そこですべては DROP K / DROP C になる。
K と C はもともと t=0 に強制されているので、この境界は現行の意味論と一致する。
"""
import os
import sys
import time

import numpy as np

from medium import Medium, disc_sum

DROP_RADIUS = 8       # すべてのインクで共通
FRAC = 26             # 興奮の割合閾値 [%]
TAU = 20              # 反応の不応期
REACTION_RADIUS = 1
COLORS = ("R", "B", "A")
STATIC_INKS = ("K", "C")
OUTPUT_BITS = 8       # 出力窓を左から 8 分割する。左のセルが bit0
BEAT_SECONDS = 3      # 進捗を標準エラーへ出す間隔 [秒]
GEOMETRY = ("FILL", "WALL", "CARVE", "CAT")
SHAPES = ("RECT", "DISC", "LINE", "ARC", "TAPER")
WALL_BAND = 9         # 壁は流路からこの距離までの中心だけ置く。輪郭に沿った1層
CATALYST_STRIDE = 8   # 触媒を置く格子の間隔。円盤は壁で切り取られる
LOST_WALL_LIMIT = 1000   # これを超える塗り残しは流路の融合を疑う
REACTIONS = (
    (0, 1, 2, "R+B->A"),
    (1, 2, 0, "B+A->R"),
    (2, 0, 1, "A+R->B"),
)


class ProgramError(Exception):
    pass


_GRID = {}


def _grid(size):
    """盤面の座標格子。盤面は一つなので、大きさが変わったら古いものは捨てる。"""
    if size not in _GRID:
        _GRID.clear()
        width, height = size
        _GRID[size] = np.indices((height, width))
    return _GRID[size]


def _disc_offsets(radius):
    return [(dy, dx)
            for dy in range(-radius, radius + 1)
            for dx in range(-radius, radius + 1)
            if dy * dy + dx * dx <= radius * radius]


def _numbers_and_options(parts, lineno):
    """位置引数と `r=300` `w=31` `a=120..240` を読み分ける。"""
    numbers, options = [], {}
    for token in parts:
        name, sep, value = token.partition("=")
        try:
            if not sep:
                numbers.append(float(token))
            elif ".." in value:
                low, high = value.split("..", 1)
                options[name.lower()] = (float(low), float(high))
            else:
                options[name.lower()] = float(value)
        except ValueError:
            raise ProgramError(f"line {lineno}: 数として読めない {token}")
    return numbers, options


def _single(value, name, lineno):
    """`w=31` は 1 つの値、`w=11..45` は範囲。範囲を取れるのは TAPER だけ。"""
    if isinstance(value, tuple):
        raise ProgramError(f"line {lineno}: {name}= に範囲は書けない")
    return value


def shape_mask(size, parts, lineno):
    """形の指定を真偽マスクへ落とす。

    角度は数学の向き（反時計回り、0 度が +x）で書く。画面の y は下向きなので
    内部で符号を反転している。**壁を書く人が見るのは紙であって配列ではない。**
    """
    if not parts:
        raise ProgramError(f"line {lineno}: 形がない（{'/'.join(SHAPES)}）")
    kind = parts[0].upper()
    if kind not in SHAPES:
        raise ProgramError(f"line {lineno}: 知らない形 {parts[0]}")
    numbers, options = _numbers_and_options(parts[1:], lineno)
    yy, xx = _grid(size)

    def want(count, names=()):
        if len(numbers) != count:
            raise ProgramError(
                f"line {lineno}: {kind} は数を {count} つ取る")
        for name in names:
            if name not in options:
                raise ProgramError(f"line {lineno}: {kind} には {name}= が要る")

    if kind == "RECT":
        want(4)
        x1, y1, x2, y2 = numbers
        return ((xx >= min(x1, x2)) & (xx <= max(x1, x2))
                & (yy >= min(y1, y2)) & (yy <= max(y1, y2)))
    if kind == "DISC":
        want(2, ("r",))
        cx, cy = numbers
        radius = _single(options["r"], "r", lineno)
        return (xx - cx) ** 2 + (yy - cy) ** 2 <= radius * radius
    if kind == "LINE":
        want(4, ("w",))
        x1, y1, x2, y2 = numbers
        half = _single(options["w"], "w", lineno) / 2.0
        dx, dy = x2 - x1, y2 - y1
        length = dx * dx + dy * dy
        if length == 0:
            near_x, near_y = x1, y1
        else:
            # 線分上の最寄り点。端の外へはみ出さないよう [0,1] に丸める。
            along = np.clip(((xx - x1) * dx + (yy - y1) * dy) / length, 0.0, 1.0)
            near_x, near_y = x1 + along * dx, y1 + along * dy
        return (xx - near_x) ** 2 + (yy - near_y) ** 2 <= half * half
    if kind == "TAPER":
        # **楔はこの媒質の基本語彙である。** 漏斗ダイオードも交差室の腕も、
        # 自由端へ波を渡す拡がりも、すべて幅が線形に変わる帯でできている
        # （`02_medium.md` §10）。段差では波が死ぬので、直線と円弧だけでは
        # 動く素子が書けない。
        want(4, ("w",))
        x1, y1, x2, y2 = numbers
        low, high = options["w"] if isinstance(options["w"], tuple) \
            else (options["w"], options["w"])
        dx, dy = x2 - x1, y2 - y1
        length = np.hypot(dx, dy)
        if length == 0:
            raise ProgramError(f"line {lineno}: TAPER の長さが 0")
        along = ((xx - x1) * dx + (yy - y1) * dy) / (length * length)
        across = np.abs((xx - x1) * dy - (yy - y1) * dx) / length
        half = (low + (high - low) * np.clip(along, 0.0, 1.0)) / 2.0
        return (along >= 0.0) & (along <= 1.0) & (across <= half)

    want(2, ("r", "a", "w"))
    cx, cy = numbers
    radius = _single(options["r"], "r", lineno)
    half = _single(options["w"], "w", lineno) / 2.0
    low, high = options["a"]
    span = high - low
    if abs(span) >= 360:
        inside = np.ones(yy.shape, dtype=bool)
    else:
        # y が下向きなので符号を反転して、紙の上の反時計回りに合わせる。
        angle = np.degrees(np.arctan2(-(yy - cy), xx - cx)) % 360.0
        inside = (angle - low) % 360.0 <= span % 360.0
    ring = np.abs(np.hypot(xx - cx, yy - cy) - radius) <= half
    return ring & inside


def _valid_centers(target, radius):
    """半径 radius の円盤が流路へ一セルもはみ出さない中心。"""
    height, width = target.shape
    valid = np.ones_like(target)
    for dy, dx in _disc_offsets(radius):
        y0, y1 = max(0, -dy), min(height, height - dy)
        x0, x1 = max(0, -dx), min(width, width - dx)
        valid[y0:y1, x0:x1] &= target[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
    return valid


def check_thin_walls(wall, painted, near, radius=DROP_RADIUS):
    """**薄い壁は描けない。**

    円盤の半径が radius なので、幅 2*radius+1 未満の壁には中心を 1 つも置けない。
    端が数セル塗り残るのは正常だが、まとまった帯が消えると隣り合う流路が黙って
    融合する。中空壁では内部の塗り残しが正常な状態なので、判定は流路の近傍
    （near）に限る。流路が融合するのは、流路に接する層が欠けたときだけである。
    盤面の縁は円盤が収まらないので塗れないが、外側は計算に関係しない。
    """
    edge = np.zeros(wall.shape, dtype=bool)
    edge[:2 * radius] = edge[-2 * radius:] = True
    edge[:, :2 * radius] = edge[:, -2 * radius:] = True
    lost = wall & (~painted) & (~edge) & near
    if not lost.any():
        return
    labels, count = label_regions(lost)
    size, index = max((int((labels == k).sum()), k) for k in range(1, count + 1))
    if size <= LOST_WALL_LIMIT:
        return
    ys, xs = np.where(labels == index)
    raise ProgramError(
        f"描けなかった壁が {size} セル繋がっている"
        f"（y={ys.min()}..{ys.max()} x={xs.min()}..{xs.max()}）。"
        f"壁は {2 * radius + 1} セル以上の厚みが要る。"
        "薄いと隣り合う流路が黙って融合する。")


def freeze_geometry(size, wall, catalyst, radius=DROP_RADIUS, band=WALL_BAND,
                    stride=CATALYST_STRIDE):
    """第1相を滴の列へ落とす。ここから先、幾何は動かない。

    壁は**流路の輪郭に沿った 1 層**だけを置く。媒質の近傍半径は 3（`medium`）に
    対し滴の直径は 17 なので、それだけで遮断は成立する。内部を埋めても波は触れ
    ない。band=9 は下限で、円盤が流路へはみ出さない中心は流路から必ず 9 セル
    以上離れているからである。

    触媒は格子で置く。円盤は `execute` の側で壁に切り取られるので、幅 11 の
    水路にも置ける。黒滴は切り取られないので、この使い分けを崩してはならない。
    """
    drops = []
    if wall.any():
        near = disc_sum(~wall, band) > 0
        centers = np.argwhere(_valid_centers(wall, radius) & near)
        black = [(int(x), int(y)) for y, x in centers]
        painted = paint(wall.shape, black, radius)
        assert not (painted & (~wall)).any(), "黒滴が流路へはみ出した"
        check_thin_walls(wall, painted, near, radius)
        drops += [("K", x, y, 0) for x, y in black]
    if catalyst.any():
        yy, xx = _grid(size)
        seats = catalyst & (~wall) & (yy % stride == 0) & (xx % stride == 0)
        drops += [("C", int(x), int(y), 0) for y, x in np.argwhere(seats)]
    return drops


def _repeat(parts, lineno):
    """`x8`（回数）と `+249`（間隔）を読む。省略すれば一度きり。"""
    count, step = 1, 0
    for token in parts:
        if token[:1] in "xX" and token[1:].isdigit():
            count = int(token[1:])
        elif token.startswith("+") and token[1:].isdigit():
            step = int(token[1:])
        else:
            raise ProgramError(f"line {lineno}: 読めない指定 {token}（x<回数> か +<間隔>）")
    if count > 1 and step == 0:
        raise ProgramError(f"line {lineno}: x<回数> には間隔 +<間隔> が要る")
    return count, step


def parse(text):
    """滴下操作列を読む。

    戻り値は (幅, 高さ, [(インク, x, y, t), ...], {ポート名: [(インク, x, y, t)]})。

    第1相（FILL / WALL / CARVE / CAT）は壁と触媒のマスクを積み上げるだけで、
    滴は生まれない。最初の色の滴が現れた時点で幾何が凍り、`freeze_geometry` が
    それを DROP K / DROP C の列に落とす。だから**戻り値は今までと同じ形**で、
    実行も検証も出力も、この記法を知らないままで動く。
    """
    size = None
    drops = []
    ports = {}
    wall = catalyst = None
    coloured = False
    for lineno, raw in enumerate(text.splitlines(), 1):
        line = raw.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        head = parts[0].upper()
        if head == "CANVAS":
            if len(parts) != 3:
                raise ProgramError(f"line {lineno}: CANVAS <width> <height>")
            size = (int(parts[1]), int(parts[2]))
        elif head in GEOMETRY:
            if coloured:
                raise ProgramError(
                    f"line {lineno}: 場所づくりは演算が始まったあとには書けない。"
                    f"{head} は最初の色の滴より前に置く")
            if size is None:
                raise ProgramError(f"line {lineno}: {head} の前に CANVAS が要る")
            if wall is None:
                width, height = size
                wall = np.zeros((height, width), dtype=bool)
                catalyst = np.zeros((height, width), dtype=bool)
            if head == "FILL":
                if len(parts) != 2 or parts[1].upper() not in STATIC_INKS:
                    raise ProgramError(f"line {lineno}: FILL <K|C>")
                target = wall if parts[1].upper() == "K" else catalyst
                target[:] = True
                continue
            mask = shape_mask(size, parts[1:], lineno)
            if head == "WALL":
                wall |= mask
            elif head == "CARVE":
                wall &= ~mask
            else:
                catalyst |= mask
        elif head == "IN":
            if not 6 <= len(parts) <= 8:
                raise ProgramError(
                    f"line {lineno}: IN <name> <ink> <x> <y> <t> [x<n>] [+<d>]")
            name, ink = parts[1], parts[2].upper()
            if ink not in COLORS:
                raise ProgramError(f"line {lineno}: an input takes coloured ink only")
            x, y, t = int(parts[3]), int(parts[4]), int(parts[5])
            count, step = _repeat(parts[6:], lineno)
            coloured = True
            for index in range(count):
                ports.setdefault(name, []).append((ink, x, y, t + index * step))
        elif head == "DROP":
            if not 5 <= len(parts) <= 7:
                raise ProgramError(
                    f"line {lineno}: DROP <ink> <x> <y> <t> [x<n>] [+<d>]")
            ink = parts[1].upper()
            if ink not in COLORS + STATIC_INKS:
                raise ProgramError(f"line {lineno}: unknown ink {ink}")
            x, y, t = (int(parts[2]), int(parts[3]), int(parts[4]))
            count, step = _repeat(parts[5:], lineno)
            if ink in STATIC_INKS and (t != 0 or count > 1):
                raise ProgramError(f"line {lineno}: {ink} can only be dropped at t=0")
            if t < 0:
                raise ProgramError(f"line {lineno}: negative time")
            if ink in COLORS:
                coloured = True
            for index in range(count):
                drops.append((ink, x, y, t + index * step))
        else:
            raise ProgramError(f"line {lineno}: unknown instruction {parts[0]}")
    if size is None:
        raise ProgramError("no CANVAS declaration")
    if wall is not None:
        # **壁の中へ色は落とせない。** 壁は輪郭に沿った 1 層しか置かないので、
        # 凍らせたあとの内部は非壁セルである。そこへ色の滴を落とすと、書いた
        # 人は「壁だから何も起きない」と読むのに、実際には波が生まれてしまう。
        # `FILL K` だけを書いて流路を彫らなければ盤面全体が内部になり、壁は
        # 一滴も置かれずに消える。輪郭の検査（`check_thin_walls`）は流路の
        # 近傍しか見ないので、これをすり抜ける。ここで止める。
        width, height = size
        for ink, x, y, _ in drops + [d for group in ports.values() for d in group]:
            if ink in COLORS and 0 <= y < height and 0 <= x < width and wall[y, x]:
                raise ProgramError(
                    f"色の滴 {ink} が壁の中にある（x={x} y={y}）。"
                    "壁は輪郭しか置かないので内部は非壁セルになるが、"
                    "そこは流路ではない。CARVE で流路を彫ってから落とす。")
        # 幾何を凍らせる。ここから先、プログラムは滴の列でしかない。
        drops = freeze_geometry(size, wall, catalyst) + drops
    return size[0], size[1], drops, ports


def paint(shape, centers, radius=DROP_RADIUS):
    """滴の中心列を、半径 radius の円盤の和集合へラスタライズする。"""
    mask = np.zeros(shape, dtype=bool)
    if not centers:
        return mask
    seed = np.zeros(shape, dtype=bool)
    height, width = shape
    for x, y in centers:
        if 0 <= y < height and 0 <= x < width:
            seed[y, x] = True
    for dy, dx in _disc_offsets(radius):
        y0, y1 = max(0, -dy), min(height, height - dy)
        x0, x1 = max(0, -dx), min(width, width - dx)
        mask[y0 + dy:y1 + dy, x0 + dx:x1 + dx] |= seed[y0:y1, x0:x1]
    return mask


def label_regions(mask):
    """連結した触媒面に番号を振る。面ごとに一つの反応記憶を持つ。"""
    height, width = mask.shape
    labels = np.zeros(mask.shape, dtype=np.int32)
    current = 0
    for y, x in np.argwhere(mask):
        if labels[y, x]:
            continue
        current += 1
        stack = [(int(y), int(x))]
        labels[y, x] = current
        while stack:
            cy, cx = stack.pop()
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                ny, nx = cy + dy, cx + dx
                if (0 <= ny < height and 0 <= nx < width
                        and mask[ny, nx] and not labels[ny, nx]):
                    labels[ny, nx] = current
                    stack.append((ny, nx))
    return labels, current


def betti(mask):
    """b0 = 沈殿の連結成分数、b1 = 穴の数。値ではなく絵の診断量。

    穴は必ず沈殿の外接矩形の内側にある（矩形の外はすべて背景で、外周へつながる）。
    だから背景の探索は外接矩形の中だけでよい。全域を舐めると絵が小さいときでも
    キャンバス全体を歩くことになり、そこが実行時間の大半になっていた。
    数え方は変えていないので、結果は全域を舐めたときと一致する。
    """
    height, width = mask.shape

    def components(candidate, holes=False):
        limit_y, limit_x = candidate.shape
        seen = np.zeros_like(candidate)
        total = 0
        for y, x in np.argwhere(candidate):
            if seen[y, x]:
                continue
            stack = [(int(y), int(x))]
            seen[y, x] = True
            edge = False
            while stack:
                cy, cx = stack.pop()
                edge |= (cy == 0 or cy == limit_y - 1
                         or cx == 0 or cx == limit_x - 1)
                for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                    ny, nx = cy + dy, cx + dx
                    if (0 <= ny < limit_y and 0 <= nx < limit_x
                            and candidate[ny, nx] and not seen[ny, nx]):
                        seen[ny, nx] = True
                        stack.append((ny, nx))
            if not holes or not edge:
                total += 1
        return total

    if not mask.any():
        return 0, 0
    rows = mask.any(axis=1)
    cols = mask.any(axis=0)
    y0 = int(np.argmax(rows))
    y1 = height - int(np.argmax(rows[::-1]))
    x0 = int(np.argmax(cols))
    x1 = width - int(np.argmax(cols[::-1]))
    box = mask[y0:y1, x0:x1]
    return components(box), components(~box, holes=True)


def output_window(shape):
    """プログラムから変更できない固定出力窓。"""
    height, width = shape
    return (slice(height // 5, height // 3),
            slice(width // 4, 3 * width // 4))


def output_cells(shape, count=OUTPUT_BITS):
    """出力窓を左から count 個へ等分する。左のセルが bit0。"""
    band_y, band_x = output_window(shape)
    step = (band_x.stop - band_x.start) / count
    return [(band_y, slice(int(band_x.start + i * step),
                           int(band_x.start + (i + 1) * step)))
            for i in range(count)]


def resolve_inputs(ports, values):
    """入力ポートのうち、ビットが 1 のものだけを滴に変える。

    values は {ポート名: 0/1}。名前が `A0`,`A1`,... の形なら
    {"A": 3} のような整数指定を展開する。
    """
    bits = {}
    for name, value in values.items():
        if name in ports:
            bits[name] = int(value)
            continue
        expanded = sorted(p for p in ports
                          if p.startswith(name) and p[len(name):].isdigit())
        if not expanded:
            raise ProgramError(f"input {name} is not in this program")
        number = int(value)
        for port in expanded:
            index = int(port[len(name):])
            bits[port] = (number >> index) & 1
        if number >> len(expanded):
            raise ProgramError(f"{name}={number} does not fit in {len(expanded)} bits")
    unknown = sorted(set(bits) - set(ports))
    if unknown:
        raise ProgramError(f"input {' '.join(unknown)} is not in this program")
    drops = []
    for name, drop_list in ports.items():
        if bits.get(name, 0):
            drops.extend(drop_list)
    return drops, bits


def reaction_seed(mask, wall, radius=REACTION_RADIUS):
    return ((disc_sum(mask, radius) > 0) | mask) & (~wall)


def reaction_seed_local(mask, wall, radius=REACTION_RADIUS):
    """反応核。触媒面の外接矩形の中だけで計算する。

    種は反応セルの半径1 近傍なので、矩形の外へはみ出すのは縁の 1 セルだけ。
    触媒面は流路の内側に置かれるので、そこは壁であり結果は変わらない。
    """
    return ((disc_sum(mask, radius) > 0) | mask) & (~wall)


def execute(width, height, drops, max_steps=None, trace=False,
            on_frame=None, frame_every=1):
    """滴下列を実行する。

    on_frame を渡すと frame_every ステップごとに
    on_frame(t, 興奮マスク3枚, 沈殿マスク) が呼ばれる（可視化用）。
    """
    shape = (height, width)
    wall = paint(shape, [(x, y) for ink, x, y, _ in drops if ink == "K"])
    catalyst_mask = paint(
        shape, [(x, y) for ink, x, y, _ in drops if ink == "C"]) & (~wall)
    labels, region_count = label_regions(catalyst_mask)
    memory = [None] * (region_count + 1)      # 面ごとの反応ロックイン
    # 触媒面のマスクと外接矩形は一度だけ作る。毎手 `labels == region` を
    # 作り直すと、キャンバスが大きいときそこが律速になる。
    regions = []
    for region in range(1, region_count + 1):
        area = labels == region
        rows = area.any(axis=1)
        cols = area.any(axis=0)
        y0 = int(np.argmax(rows))
        y1 = shape[0] - int(np.argmax(rows[::-1]))
        x0 = int(np.argmax(cols))
        x1 = shape[1] - int(np.argmax(cols[::-1]))
        regions.append((region, (slice(y0, y1), slice(x0, x1)),
                        area[y0:y1, x0:x1]))

    schedule = {}
    for ink, x, y, t in drops:
        if ink in COLORS:
            schedule.setdefault(t, []).append((COLORS.index(ink), x, y))
    last_drop = max(schedule) if schedule else 0

    fields = [Medium(wall, FRAC) for _ in COLORS]
    deposit = np.zeros(shape, dtype=bool)
    cool = np.zeros(shape, dtype=np.int16)
    if max_steps is None:
        max_steps = last_drop + 4 * max(shape)

    stopped = None
    t = -1                                # max_steps=0 でも下の集計が読めるように
    for t in range(max_steps):
        for index, x, y in schedule.get(t, ()):
            fields[index].excite(paint(shape, [(x, y)]) & (~wall))

        excited = [field.excited() for field in fields]
        # 反応には 2 色が要る。1 色しか出ていない手では触媒面を見るまでもない。
        # リングだけが回っている間はこれで丸ごと飛ばせる（大半の手がそうなる）。
        live = [field.live_box() for field in fields]
        present = [box is not None for box in live]
        if sum(present) < 2:
            if on_frame is not None and t % frame_every == 0:
                on_frame(t, excited, deposit)
            if trace and t % 50 == 0:
                print(f"    t={t:>5} excited={sum(int(m.sum()) for m in excited):>6}"
                      f" deposited={int(deposit.sum()):>6}", file=sys.stderr)
            if t > last_drop and not any(f.alive() for f in fields):
                stopped = t
                break
            cool = np.maximum(cool - 1, 0)
            for field in fields:
                field.step()
            continue
        # 反応は触媒面の中でしか起きない。面ごとの外接矩形だけを見る。
        # さらに、2 色の活動域が重なっていない面は見るまでもない。字形の触媒は
        # 面が数十に分かれるので、波の来ていない面を飛ばすと大きく効く。
        products = None
        reacted = None
        any_reaction = False
        for region, box, area in regions:
            rows, cols = box
            touching = 0
            for lb in live:
                if lb is None:
                    continue
                ly0, ly1, lx0, lx1 = lb
                if (ly0 < rows.stop and ly1 > rows.start
                        and lx0 < cols.stop and lx1 > cols.start):
                    touching += 1
            if touching < 2:
                continue
            local = [m[box] for m in excited]
            occupied = local[0].astype(np.uint8)
            occupied += local[1]
            occupied += local[2]
            pair = occupied == 2
            if not pair.any():
                continue
            if memory[region] is None:
                for rule in REACTIONS:
                    a, b, _, _ = rule
                    if (local[a] & local[b] & pair & area).any():
                        memory[region] = rule
                        break
            if memory[region] is None:
                continue
            a, b, product, _ = memory[region]
            hit = local[a] & local[b] & pair & area & (cool[box] == 0)
            if hit.any():
                if products is None:      # 反応が起きたときだけ確保する
                    products = [np.zeros(shape, dtype=bool) for _ in fields]
                    reacted = np.zeros(shape, dtype=bool)
                products[product][box] |= reaction_seed_local(
                    hit, wall[box])
                reacted[box] |= hit
                any_reaction = True
        if any_reaction:
            deposit |= reacted                 # 絵は永続
            cool[reacted] = TAU                # 反応したセルだけが休む
            for index, seed in enumerate(products):
                if seed.any():
                    fields[index].excite(seed)

        if on_frame is not None and t % frame_every == 0:
            on_frame(t, excited, deposit)
        if trace and (t % 50 == 0 or reacted.any()):
            print(f"    t={t:>5} excited={sum(int(m.sum()) for m in excited):>6}"
                  f" deposited={int(deposit.sum()):>6}", file=sys.stderr)
        if t > last_drop and not any(field.alive() for field in fields):
            stopped = t
            break
        cool = np.maximum(cool - 1, 0)
        for field in fields:
            field.step()

    # 打ち切ったときに何が残っていたか。`stopped is None` は「止まらなかった」
    # 証明ではなく「見るのをやめた」でしかないので、その中身を返して呼び手が
    # 言い分けられるようにする。まだ一滴も落ちていないうちに打ち切ることもある。
    seen = t + 1 if stopped is None else stopped
    pending = sum(len(group) for when, group in schedule.items() if when >= seen)
    alive = any(field.alive() for field in fields)

    window = output_window(shape)
    value = int(deposit[window].any())
    bits = [int(deposit[cell].any()) for cell in output_cells(shape)]
    number = sum(bit << index for index, bit in enumerate(bits))
    b0, b1 = betti(deposit)
    return {
        "value": value,
        "bits": bits,
        "number": number,
        "stopped": stopped,
        "seen": seen,
        "pending": pending,
        "alive": alive,
        "deposit": deposit,
        "cells": int(deposit.sum()),
        "window_cells": int(deposit[window].sum()),
        "b0": b0,
        "b1": b1,
        "regions": region_count,
        "wall": wall,
        "catalyst": catalyst_mask,
    }


def write_drops(path, width, height, drops, name, bits, steps, reads):
    """落ちた滴をそのままプログラムとして書き出す。

    第1相を凍らせ、`--in` を解き、繰り返しを展開したあとの列である。つまり
    **実際に落ちた滴の全部**であり、これがこの言語のソースそのものにあたる。
    書き出したものは引数なしで走り、同じ皿が残る。

    `# STEPS` と `# READS` は先頭のコメント塊に置く。`header_steps` と
    `header_reads` は `#` で始まらない行に当たった時点で読むのをやめるので、
    空行より後ろに置くと拾われない。
    """
    label = {"K": "black (the immovable wall)", "C": "catalyst",
             "R": "red", "B": "blue", "A": "amber"}
    lines = [
        f"# The drops that fell when `{name}` ran.",
        "#",
        "# The geometry phase is frozen, the inputs are resolved and every",
        "# repetition is expanded. What is left is the whole of the program:",
        "# a sequence of drops, and nothing else.",
        "#",
    ]
    if bits:
        on = [key for key in sorted(bits) if bits.get(key)]
        lines += [f"# inputs {' '.join(on) if on else 'none'}", "#"]
    lines += [f"#   python3 interpreter.py {os.path.basename(path)}", "#"]
    if reads == "picture":
        lines.append("# READS picture")
    if steps is not None:
        lines.append(f"# STEPS {steps}")
    lines += ["", f"CANVAS {width} {height}", ""]
    last = None
    for ink, x, y, t in drops:
        if ink != last:
            lines.append(f"# --- {label[ink]} ---")
            last = ink
        lines.append(f"DROP {ink} {x} {y} {t}")
    lines.append("")
    text = "\n".join(lines)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)
    return len(text.encode("utf-8"))


def write_picture(path, result, shape):
    """終わった皿を 1 枚の絵にする。壁・触媒・沈殿を重ねる。

    絵になるプログラム（`sayhello` など）は、固定出力窓の 8 ビットを読んでも
    何も分からない。落ちた染みそのものが答えだからである。
    """
    from pathlib import Path

    from render_progress import BG, GOLD, OPEN, WALL, blend, write_png

    catalyst_colour = np.array([96, 132, 122], dtype=np.uint8)

    image = np.empty((*shape, 3), dtype=np.uint8)
    image[:] = BG
    blend(image, result["wall"], WALL)
    blend(image, ~result["wall"], OPEN)
    blend(image, result["catalyst"], catalyst_colour, 0.35)

    # 沈殿は 1 セルのこともある。原寸だと 1 画素で、絵の上では見えない。
    # 表示のためだけに太らせる。計算にも判定にも影響しない（`anim` の縮尺と同じ）。
    blend(image, disc_sum(result["deposit"], 2) > 0, GOLD)

    # 出力窓は描かない。絵で答えるプログラムでは窓は答えではないので、
    # 線を引くだけでも読み手を無関係な矩形へ誘導してしまう。

    # 壁だけの余白を映しても仕方がない。開いた場所へ寄せる。
    import anim
    crop = anim.active_box(result["wall"])
    image = image[crop]

    directory = os.path.dirname(path)
    if directory:
        os.makedirs(directory, exist_ok=True)
    write_png(Path(path), image)
    return os.path.getsize(path)


def _decimate(recorder, limit):
    """Thin out the frames when there are too many.

    The physics is unchanged; this only affects what is displayed.
    """
    count = len(recorder.frames)
    if count <= limit:
        return
    stride = -(-count // limit)
    recorder.frames = recorder.frames[::stride]
    recorder.times = recorder.times[::stride]


def header_args(text):
    """Read `# ARG <name> <format>`: the rule for turning `--in name=value` into a port name.

    Once a value is embedded in the port name (`N15`, `P1H`), `--in Z` becomes
    ambiguous: it could mean "the letter Z" or "the bit named Z". Anything that
    carries a value is passed with `=`, as in `--in n=15`, and expanded into a
    port name here.

        # ARG n    N{v}        n=15        -> N15
        # ARG char {v}         char=Z      -> Z
        # ARG text P{i}{c}     text=HELLO  -> P1H P2E P3L P4L P5O
    """
    spec = {}
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        if line.startswith("# ARG "):
            parts = line[len("# ARG "):].split()
            if len(parts) == 2:
                spec[parts[0]] = parts[1]
    return spec


def header_reads(text):
    """Read `# READS picture` from the head of the program.

    Some programs answer with the shape of the stain -- `fizzbuzz` leaves the
    word FIZZ, `sayhello` leaves the letters you asked for. For those the eight
    bits of the fixed output window mean nothing; the window merely happens to
    cross the drawing. Printing a number there invites it to be read as the
    answer, so a program can say that its answer is the picture.

    Anything else, and the answer is the output window.
    """
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        if line.startswith("# READS "):
            return line[len("# READS "):].strip()
    return "window"


def expand_args(spec, values):
    """Expand an argument such as `--in n=15` into port names.

    If the format holds `{i}` or `{c}`, the value is assigned to the positions
    one character at a time. Blanks are skipped -- a position where nothing is
    dropped stays blank. `_` counts as a blank too, because `# CASES` is
    separated by spaces and so cannot carry one.
    """
    out = {}
    for name, value in values.items():
        fmt = spec.get(name)
        if fmt is None:
            out[name] = value
        elif "{c}" in fmt or "{i}" in fmt:
            for index, char in enumerate(str(value)):
                if char not in " _":
                    out[fmt.format(i=index + 1, c=char, v=value)] = 1
        else:
            out[fmt.format(v=value)] = 1
    return out


def header_steps(text):
    """Read `# STEPS <n>` from the head of the program.

    When the picture is finished is a property of each program, and the default
    limit (last drop + 4x the longest side) is not always the right one --
    least of all for a program that never stops.
    """
    for line in text.splitlines():
        if not line.startswith("#"):
            break
        if line.startswith("# STEPS "):
            return int(line.split()[2])
    return None


def main(argv):
    import argparse

    parser = argparse.ArgumentParser(
        prog="interpreter.py",
        description="Run a sequence of drops and read the fixed output window")
    parser.add_argument("program", help="the program (.drops)")
    parser.add_argument("--in", dest="inputs", action="append", default=[],
                        metavar="NAME=VALUE", help="value for an input. May be repeated")
    parser.add_argument("--steps", type=int, default=None, metavar="N",
                        help="how many steps to run. Defaults to `# STEPS` at the "
                             "head of the program, else last drop + 4x longest side")
    parser.add_argument("--trace", action="store_true", help="report progress on stderr")
    parser.add_argument("--aa", action="store_true",
                        help="play it in the terminal (writes no file)")
    parser.add_argument("--plain", action="store_true",
                        help="no colour with --aa")
    parser.add_argument("--html", metavar="PATH",
                        help="write a self-contained HTML player")
    parser.add_argument("--png", metavar="PATH",
                        help="write the finished dish as a picture")
    parser.add_argument("--emit", metavar="PATH",
                        help="write out the drops that actually fell, as a program "
                             "that runs on its own with no --in")
    parser.add_argument("--emit-only", action="store_true",
                        help="with --emit, write the program and do not run it")
    parser.add_argument("--every", type=int, default=1, metavar="N",
                        help="take a frame every N steps (default 1)")
    parser.add_argument("--fps", type=int, default=24, help="playback speed")
    parser.add_argument("--scale", type=int, default=0, metavar="N",
                        help="frame reduction. 0 means automatic")
    parser.add_argument("--frames", type=int, default=240, metavar="N",
                        help="cap on the number of frames kept (default 240)")
    args = parser.parse_args(argv[1:])

    if args.emit_only and not args.emit:
        print("--emit-only needs --emit PATH", file=sys.stderr)
        return 2

    values = {}
    for token in args.inputs:
        name, sep, value = token.partition("=")
        # 値を省いたら 1 とみなす。`--in Z` は `--in Z=1` と同じ。
        # ポートが「その 1 滴を落とすかどうか」を表すとき、値は自明である。
        if not name:
            print(f"--in has no name: {token}", file=sys.stderr)
            return 2
        values[name] = value if sep else "1"

    with open(args.program, encoding="utf-8") as handle:
        source = handle.read()
    width, height, drops, ports = parse(source)
    steps = args.steps if args.steps is not None else header_steps(source)
    reads = header_reads(source)
    values = expand_args(header_args(source), values)
    try:
        extra, bits = resolve_inputs(ports, values)
    except ProgramError as error:
        print(error, file=sys.stderr)
        return 2
    drops = drops + extra

    counts = {}
    for ink, *_ in drops:
        counts[ink] = counts.get(ink, 0) + 1
    header = (f"canvas {width}x{height}  {len(drops)} drops "
              f"({' '.join(f'{k}:{v}' for k, v in sorted(counts.items()))})")
    if ports:
        # Listing every input of a program that has many (`sayhello` has 286)
        # would fill the screen. Show only the ones that are set.
        on = [name for name in sorted(ports) if bits.get(name, 0)]
        header += (f"\ninputs {' '.join(on)}" if on
                   else f"\ninputs none (it can take {len(ports)})")
        if on and len(ports) > len(on):
            header += f"   ({len(ports) - len(on)} others are 0)"
    print(header)

    if args.emit:
        size = write_drops(args.emit, width, height, drops,
                           os.path.basename(args.program), bits, steps, reads)
        print(f"{args.emit}  {len(drops)} drops  {size / 1024:.0f} KB"
              f"  <- the program as it fell")
        if args.emit_only:
            return 0

    recorder = None
    if args.aa or args.html:
        import anim
        shape = (height, width)
        wall = paint(shape, [(x, y) for ink, x, y, _ in drops if ink == "K"])
        crop = anim.active_box(wall)
        view = (crop[0].stop - crop[0].start, crop[1].stop - crop[1].start)
        if args.scale > 0:
            factor = args.scale
        elif args.aa:
            columns, rows = __import__("shutil").get_terminal_size((100, 30))
            factor = anim.fit_factor(view, rows - 3, columns,
                                     half_block=not args.plain)
        else:
            factor = max(1, -(-max(view) // 260))
        recorder = anim.Recorder(wall, factor, crop)

    # A long program can run for a minute with nothing on screen, which reads
    # as a hang. Beat every few seconds on stderr so stdout stays clean.
    started = time.time()
    last_beat = [started]

    def heartbeat(t, excited, deposit):
        now = time.time()
        if now - last_beat[0] < BEAT_SECONDS:
            return
        last_beat[0] = now
        live = sum(int(m.sum()) for m in excited)
        print(f"  ... t={t}  {live} excited  {int(deposit.sum())} deposited"
              f"  {now - started:.0f}s", file=sys.stderr, flush=True)

    if recorder is None:
        on_frame, frame_every = heartbeat, 1
    else:
        def on_frame(t, excited, deposit):
            recorder.on_frame(t, excited, deposit)
            heartbeat(t, excited, deposit)
        frame_every = max(1, args.every)

    result = execute(width, height, drops, max_steps=steps,
                     trace=args.trace,
                     on_frame=on_frame, frame_every=frame_every)
    # 「止まった」と「見るのをやめた」は別のことである。歩数の上限に達しただけの
    # ものを非停止と断定しない。止まらないことの根拠が要るなら、全セルの状態が
    # 再訪することを確かめる（`ring` は 468 歩、`ring_hand` は 470 歩で戻る）。
    if result["stopped"] is not None:
        print(f"stopped t={result['stopped']}")
    elif result["pending"]:
        print(f"watched to t={result['seen']}; {result['pending']} drops "
              f"had yet to fall")
    elif result["alive"]:
        print(f"watched to t={result['seen']}; waves are still moving "
              f"(not a proof that it never stops)")
    else:
        print(f"watched to t={result['seen']}")
    print(f"{result['regions']} catalyst faces / {result['cells']} cells deposited "
          f"({result['window_cells']} inside the output window)")
    print(f"b0={result['b0']} b1={result['b1']} <- diagnostics for the picture, not a value")
    print()
    shown = "".join(str(bit) for bit in reversed(result["bits"]))
    if reads == "picture":
        # 窓の 8 ビットはこのプログラムの答えではない。数を出せば、それが
        # 答えだと読まれてしまう。
        print("this program answers with the shape of the stain, not with the"
              " output window")
        if not args.png and not args.html and not args.aa:
            print("give it --png PATH to see the dish (or --aa, or --html PATH)")
    else:
        number = result["number"]
        letter = f"  '{chr(number)}'" if 32 <= number < 127 else ""
        print(f"OUTPUT = {shown}  ({number}){letter}")
        print(f"is there a stain in the window = {int(result['number'] != 0)}"
              f"   <- read this one for a program that needs a single bit")

    if args.png:
        size = write_picture(args.png, result, (height, width))
        print(f"\n{args.png}  {size / 1024:.0f} KB  <- the dish itself")

    if recorder:
        import anim
        limit = max(2, args.frames)
        if args.html and recorder.frames:
            # スプライトシートに収まるコマ数を面積から逆算する。
            area = recorder.frames[0].shape[0] * recorder.frames[0].shape[1]
            limit = min(limit, max(2, int(anim.MAX_SHEET_PIXELS * 0.9 // area)))
        _decimate(recorder, limit)
        name = os.path.basename(args.program)
        meta = (f"{width}x{height} / {len(drops)} drops / "
                f"{len(recorder.frames)} frames / OUTPUT {shown}")
        if args.html:
            size = anim.to_html(args.html, recorder, title=name,
                                meta=meta, fps=args.fps)
            print(f"\n{args.html}  {size / 1024:.0f} KB")
        if args.aa:
            anim.play(recorder, fps=args.fps, plain=args.plain,
                      title=f"{name}   {meta}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
