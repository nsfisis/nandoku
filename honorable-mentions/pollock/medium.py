#!/usr/bin/env python3
"""興奮媒質の中核 (副作用なし)。近傍は半径 R の円板、判定は非壁近傍に占める興奮の割合。"""
import numpy as np


def halfwidths(radius):
    return [int(np.floor(np.sqrt(max(radius * radius - dy * dy, 0))))
            for dy in range(-radius, radius + 1)]


def disc_sum(mask, radius, hw=None):
    """半径 radius の円板近傍の和 (中心を除く)。累積和で O(2r+1)。格子外は壁扱い。

    列方向の窓和は、累積和を端値で radius だけ詰めてからスライスで取る。
    列ごとの添字配列で拾うと毎回フルサイズの一時配列ができ、そこが律速になる。
    結果は詰める前と厳密に一致する。
    """
    hw = hw or halfwidths(radius)
    a = mask.astype(np.int32)
    H, W = a.shape
    c = np.zeros((H, W + 1), dtype=np.int32)
    np.cumsum(a, axis=1, out=c[:, 1:])
    # padded[:, j + radius] == c[:, clip(j, 0, W)]
    padded = np.pad(c, ((0, 0), (radius, radius)), mode="edge")
    acc = np.zeros((H, W), dtype=np.int32)
    for i, dy in enumerate(range(-radius, radius + 1)):
        h = hw[i]
        s0, s1 = max(0, -dy), min(H, H - dy)
        d0, d1 = max(0, dy), min(H, H + dy)
        if s1 <= s0:
            continue
        high = radius + h + 1
        low = radius - h
        acc[d0:d1] += (padded[s0:s1, high:high + W]
                       - padded[s0:s1, low:low + W])
    return acc - a


class Medium:
    def __init__(self, wall, frac_pct, radius=3, e_dur=2, r_dur=8):
        self.wall = wall
        self.frac = frac_pct
        self.radius = radius
        self.hw = halfwidths(radius)
        self.E, self.R = e_dur, r_dur
        self.n = 1 + e_dur + r_dur
        self.s = np.zeros(wall.shape, dtype=np.int16)
        self.open_count = np.maximum(disc_sum(~wall, radius, self.hw), 1)
        # 活動域の外は静止しているので、毎手そこだけ見ればよい。
        # 盤面が広いと「全画面を毎手なめる」処理が支配的になる。
        self._boxes = []                      # 直前の活動域（複数）
        # **「未計算」と「空と判明済み」を区別する。** 区別しないと、何も
        # 起きていない色について毎回 全画面を走査し直すことになる。
        self._box_known = True
        self._exc = np.zeros(wall.shape, dtype=bool)   # excited() の使い回し
        self._exc_boxes = []                  # _exc が有効な範囲

    def excite(self, sl):
        m = np.zeros(self.wall.shape, dtype=bool)
        m[sl] = True
        self.s[m & (~self.wall)] = 1
        self._box_known = False               # 落としたら活動域を測り直す
        self._exc_boxes = []

    def excited(self):
        """興奮しているセル。活動域の中だけ計算し、外は False のまま使い回す。"""
        boxes = self._live_boxes()
        for y0, y1, x0, x1 in self._exc_boxes:
            self._exc[y0:y1, x0:x1] = False
        for y0, y1, x0, x1 in boxes:
            state = self.s[y0:y1, x0:x1]
            np.logical_and(state >= 1, state <= self.E,
                           out=self._exc[y0:y1, x0:x1])
        self._exc_boxes = boxes
        return self._exc

    def _live_box(self):
        """活動域を囲むひとつの矩形（無ければ None）。"""
        boxes = self._live_boxes()
        if not boxes:
            return None
        y0 = min(b[0] for b in boxes); y1 = max(b[1] for b in boxes)
        x0 = min(b[2] for b in boxes); x1 = max(b[3] for b in boxes)
        return y0, y1, x0, x1

    def _live_boxes(self):
        """活動域を、離れているところで区切った矩形の並び。

        step() は枠の中しか書き換えず、枠には半径+1 の余白があるので、
        次の手の活動域は必ず前の枠に含まれる。だから全画面を見る必要はない。
        さらに、離れた活動をひとつの矩形にまとめると、実際には何も無い
        広大な領域まで毎手計算することになる（リングを 2 本置いた盤面で
        盤面の 75% を毎手なめていた）。区切れば厳密に同じ結果で速くなる。
        """
        if not self._box_known:
            self._boxes = self._scan_boxes(0, self.s.shape[0],
                                           0, self.s.shape[1])
            self._box_known = True
        return self._boxes

    def _scan_boxes(self, sy0, sy1, sx0, sx1):
        """範囲を走査し、離れた活動ごとに矩形へ分ける。"""
        height, width = self.s.shape
        margin = self.radius + 1
        active = self.s[sy0:sy1, sx0:sx1] != 0
        if not active.any():
            return []
        out = []
        for by0, by1 in self._split_runs(active.any(axis=1), sy0):
            band = self.s[by0:by1, sx0:sx1] != 0
            for bx0, bx1 in self._split_runs(band.any(axis=0), sx0):
                out.append((max(0, by0 - margin), min(height, by1 + margin),
                            max(0, bx0 - margin), min(width, bx1 + margin)))
        return out

    def _split_runs(self, flags, offset):
        """True の並びを、隙間の広いところで区切る。

        隙間が相互作用半径より広ければ、その両側は互いに影響しない。
        だから別々の矩形として扱ってよく、結果は厳密に同じになる。
        """
        margin = self.radius + 1
        gap = 2 * margin              # これ以上空いていれば矩形は重ならない
        idx = np.flatnonzero(flags)
        if len(idx) == 0:
            return []
        cuts = np.flatnonzero(np.diff(idx) > gap)
        runs, start = [], 0
        for c in cuts:
            runs.append((idx[start], idx[c]))
            start = c + 1
        runs.append((idx[start], idx[-1]))
        return [(offset + a, offset + b + 1) for a, b in runs]

    def _scan(self, sy0, sy1, sx0, sx1):
        """指定した範囲を走査して活動域の矩形を返す。半径+1 の余白つき。

        枠の外はすべて静止しており、興奮セルから半径以内にもないので、
        次の一手で状態が変わりようがない。したがって枠内だけ更新すれば
        全域を更新したのと厳密に同じ結果になる。
        """
        active = self.s[sy0:sy1, sx0:sx1] != 0
        rows = active.any(axis=1)
        if not rows.any():
            return None
        cols = active.any(axis=0)
        height, width = self.s.shape
        margin = self.radius + 1
        y0 = max(0, sy0 + int(np.argmax(rows)) - margin)
        y1 = min(height, sy1 - int(np.argmax(rows[::-1])) + margin)
        x0 = max(0, sx0 + int(np.argmax(cols)) - margin)
        x1 = min(width, sx1 - int(np.argmax(cols[::-1])) + margin)
        return y0, y1, x0, x1

    def _active_box(self):
        return self._live_box()

    def live_box(self):
        """活動域。None なら何も起きていない。"""
        return self._live_box()

    def step(self):
        boxes = self._live_boxes()
        if not boxes:
            return
        updates = []
        for y0, y1, x0, x1 in boxes:          # 矩形は互いに離れているので独立
            state = self.s[y0:y1, x0:x1]
            wall = self.wall[y0:y1, x0:x1]
            cnt = disc_sum((state >= 1) & (state <= self.E),
                           self.radius, self.hw)
            new = state.copy()
            adv = state >= 1
            new[adv] = (state[adv] + 1) % self.n
            can = ((state == 0) & (~wall)
                   & (cnt * 100 >= self.frac * self.open_count[y0:y1, x0:x1]))
            new[can] = 1
            updates.append(((y0, y1, x0, x1), new))
        fresh = []
        for (y0, y1, x0, x1), new in updates:
            self.s[y0:y1, x0:x1] = new
            fresh += self._scan_boxes(y0, y1, x0, x1)
        self._boxes = fresh                   # 次の活動域は必ずこの枠の中
        self._box_known = True

    def alive(self):
        for y0, y1, x0, x1 in self._live_boxes():
            state = self.s[y0:y1, x0:x1]
            if ((state >= 1) & (state <= self.E)).any():
                return True
        return False
