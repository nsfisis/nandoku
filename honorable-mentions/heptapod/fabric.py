#!/usr/bin/env python3
import math
import sys
import numpy as np
LAWS = 'oxn'
MARK = '@'
VOID = ' .'
PALETTE = {'o': (0, 0, 0), 'x': (200, 50, 30), 'n': (30, 60, 140), MARK: (220, 160, 0)}
BACKGROUND = (245, 240, 230)
NB = ((0, 2), (0, -2), (1, 1), (1, -1), (-1, 1), (-1, -1))

class Fabric:

    def __init__(self):
        self.laws = []
        self.arms = []
        self.bits = []
        self.word_pos = {}
        self.center = (0.0, 0.0)
        self.lattice = None
        self.comments = []

    @classmethod
    def from_text(cls, text):
        fab = cls()
        grid = {}
        r = -1
        for line in text.split('\n'):
            if line.startswith('#'):
                fab.comments.append(line[1:].strip())
                continue
            r += 1
            for c, ch in enumerate(line):
                if ch in VOID:
                    continue
                if ch not in LAWS + MARK:
                    sys.exit(f'{r + 1} line {c + 1} column: unknown symbol {ch!r}')
                if (r + c) % 2:
                    sys.exit(f'{r + 1} line {c + 1} column: not a lattice point')
                grid[r, c] = ch
        fab.lattice = grid
        if not any((ch != MARK for ch in grid.values())):
            sys.exit('No cells')
        points = list(grid)
        pindex = {p: i for i, p in enumerate(points)}
        parent = list(range(len(points)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for p in points:
            for dr, dc in NB:
                q = (p[0] + dr, p[1] + dc)
                if q in pindex and grid[q] == grid[p]:
                    a, b = (find(pindex[p]), find(pindex[q]))
                    if a != b:
                        parent[b] = a
        blob_of = {}
        for i, p in enumerate(points):
            blob_of.setdefault(find(i), len(blob_of))
        nblob = len(blob_of)
        blob = [blob_of[find(i)] for i in range(len(points))]
        law = [None] * nblob
        pos = [[] for _ in range(nblob)]
        for i, p in enumerate(points):
            law[blob[i]] = grid[p]
            pos[blob[i]].append(lattice_xy(p))
        cells = [b for b in range(nblob) if law[b] != MARK]
        marks = [b for b in range(nblob) if law[b] == MARK]
        cindex = {b: i for i, b in enumerate(cells)}
        mindex = {b: i for i, b in enumerate(marks)}
        fab.laws = [law[b] for b in cells]
        arms = set()
        contacts = []
        for p in points:
            for dr, dc in NB:
                q = (p[0] + dr, p[1] + dc)
                if q not in pindex:
                    continue
                a, b = (blob[pindex[p]], blob[pindex[q]])
                if a == b:
                    continue
                if law[a] != MARK and law[b] != MARK:
                    arms.add((min(cindex[a], cindex[b]), max(cindex[a], cindex[b])))
                elif law[a] == MARK and law[b] != MARK:
                    contacts.append((a, b, p, q))
        fab.arms = sorted(arms)
        for (m, c), places in contact_places(contacts, lambda p, q: q in NB_SET(p)).items():
            for pts in places:
                xs_ = [lattice_xy(p) for p in pts]
                fab.bits.append((mindex[m], cindex[c], (sum((x for x, _ in xs_)) / len(xs_), sum((y for _, y in xs_)) / len(xs_))))
        fab.word_pos = {mindex[m]: (sum((x for x, _ in pos[m])) / len(pos[m]), sum((y for _, y in pos[m])) / len(pos[m])) for m in marks}
        xs = [xy for b in cells for xy in pos[b]]
        fab.center = (sum((x for x, _ in xs)) / len(xs), sum((y for _, y in xs)) / len(xs))
        return fab

    @classmethod
    def from_image(cls, rgb):
        fab = cls()
        h, w, _ = rgb.shape
        kinds = list(PALETTE)
        klass = np.full((h, w), -1, np.int8)
        r_, g_, b_ = (rgb[:, :, 0], rgb[:, :, 1], rgb[:, :, 2])
        for k, key in enumerate(kinds):
            cr, cg, cb = PALETTE[key]
            klass[(r_ == cr) & (g_ == cg) & (b_ == cb)] = k
        del r_, g_, b_
        ink = klass >= 0
        n = int(ink.sum())
        if n == 0:
            sys.exit('No recognized ink')
        idx = np.full((h, w), -1, np.int32)
        idx[ink] = np.arange(n, dtype=np.int32)
        ys, xs = np.nonzero(ink)
        ys = ys.astype(np.int32)
        xs = xs.astype(np.int32)
        pix_class = klass[ink]
        del klass

        def pairs_of(dy, dx):
            if dx >= 0:
                a, b = (idx[:h - dy, :w - dx], idx[dy:, dx:])
            else:
                a, b = (idx[:h - dy, -dx:], idx[dy:, :w + dx])
            both = (a >= 0) & (b >= 0)
            return (a[both], b[both])
        OFFSETS = ((0, 1), (1, 0), (1, 1), (1, -1))
        labels = np.arange(n, dtype=np.int32)
        while True:
            before = labels.copy()
            for dy, dx in OFFSETS:
                a, b = pairs_of(dy, dx)
                same = pix_class[a] == pix_class[b]
                labels = components(n, a[same], b[same], labels)
            if np.array_equal(before, labels):
                break
        del before
        uniq, comp = np.unique(labels, return_inverse=True)
        del labels
        ncomp = len(uniq)
        comp = comp.astype(np.int32)
        comp_class = np.zeros(ncomp, np.int8)
        comp_class[comp] = pix_class
        size = np.bincount(comp, minlength=ncomp)
        cx = np.bincount(comp, weights=xs, minlength=ncomp) / size
        cy = np.bincount(comp, weights=ys, minlength=ncomp) / size
        is_mark = comp_class == 3
        cell_ids = [i for i in range(ncomp) if not is_mark[i]]
        mark_ids = [i for i in range(ncomp) if is_mark[i]]
        if not cell_ids:
            sys.exit('No cells')
        cindex = {c: i for i, c in enumerate(cell_ids)}
        mindex = {m: i for i, m in enumerate(mark_ids)}
        fab.laws = [kinds[comp_class[c]] for c in cell_ids]
        arm_keys = set()
        contacts = []
        for dy, dx in OFFSETS:
            a, b = pairs_of(dy, dx)
            ca, cb = (comp[a], comp[b])
            diff = ca != cb
            pa, pb, ia, ib = (ca[diff], cb[diff], a[diff], b[diff])
            ma, mb = (is_mark[pa], is_mark[pb])
            cc = ~ma & ~mb
            keys = np.unique(np.minimum(pa[cc], pb[cc]).astype(np.int64) * ncomp + np.maximum(pa[cc], pb[cc]))
            arm_keys.update(keys.tolist())
            mc = ma ^ mb
            mark = np.where(ma[mc], pa[mc], pb[mc])
            cell = np.where(ma[mc], pb[mc], pa[mc])
            markpix = np.where(ma[mc], ia[mc], ib[mc])
            cellpix = np.where(ma[mc], ib[mc], ia[mc])
            contacts += list(zip(mark.tolist(), cell.tolist(), markpix.tolist(), cellpix.tolist()))
        fab.arms = [(cindex[k // ncomp], cindex[k % ncomp]) for k in sorted(arm_keys)]
        near = lambda i, j: abs(int(xs[i]) - int(xs[j])) <= 3 and abs(int(ys[i]) - int(ys[j])) <= 3
        for (m, c), places in contact_places(contacts, near).items():
            for pts in places:
                fab.bits.append((mindex[m], cindex[c], (float(np.mean([xs[i] for i in pts])), float(np.mean([ys[i] for i in pts])))))
        fab.word_pos = {mindex[m]: (float(cx[m]), float(cy[m])) for m in mark_ids}
        cell_pix = ~is_mark[comp]
        fab.center = (float(xs[cell_pix].mean()), float(ys[cell_pix].mean()))
        return fab

    def words(self):
        cx, cy = self.center

        def angle(xy):
            return math.atan2(xy[0] - cx, -(xy[1] - cy)) % (2 * math.pi)
        groups = {}
        for i, (w, _, _) in enumerate(self.bits):
            groups.setdefault(w, []).append(i)
        order = sorted(groups, key=lambda w: angle(self.word_pos[w]))
        out = []
        for w in order:
            base = angle(self.word_pos[w])

            def rel(i):
                return (angle(self.bits[i][2]) - base + math.pi) % (2 * math.pi) - math.pi
            out.append(sorted(groups[w], key=rel))
        return out

    def constraints(self):
        narm = len(self.arms) + len(self.bits)
        parent = list(range(narm))

        def find(v):
            while parent[v] != v:
                parent[v] = parent[parent[v]]
                v = parent[v]
            return v
        cell_arms = [[] for _ in self.laws]
        for k, (i, j) in enumerate(self.arms):
            cell_arms[i].append(k)
            cell_arms[j].append(k)
        for b, (_, c, _) in enumerate(self.bits):
            cell_arms[c].append(len(self.arms) + b)
        for i, law in enumerate(self.laws):
            if law == 'o':
                for k in cell_arms[i][1:]:
                    a, b = (find(cell_arms[i][0]), find(k))
                    if a != b:
                        parent[b] = a
        var = {}
        cons = []
        for i, law in enumerate(self.laws):
            if law == 'o':
                continue
            vs = [var.setdefault(find(k), len(var)) for k in cell_arms[i]]
            cons.append((law, vs))
        bit_var = [var.setdefault(find(len(self.arms) + b), len(var)) for b in range(len(self.bits))]
        return (len(var), cons, bit_var)
NB_SET = lambda p: {(p[0] + dr, p[1] + dc) for dr, dc in NB}

def contact_places(contacts, near):
    groups = {}
    for m, c, p, q in contacts:
        groups.setdefault((m, c), []).append((p, q))
    out = {}
    for key, pairs in groups.items():
        parent = list(range(len(pairs)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        by_point = {}
        for i, (p, q) in enumerate(pairs):
            for pt in (p, q):
                if pt in by_point:
                    a, b = (find(by_point[pt]), find(i))
                    if a != b:
                        parent[b] = a
                by_point.setdefault(pt, i)
        if near is not None:
            pts = list(by_point)
            for pt in pts:
                for other in pts:
                    if pt < other and near(pt, other):
                        a, b = (find(by_point[pt]), find(by_point[other]))
                        if a != b:
                            parent[b] = a
        places = {}
        for i, (p, q) in enumerate(pairs):
            places.setdefault(find(i), set()).update((p, q))
        out[key] = list(places.values())
    return out

def fingerprint(fab):
    nvar, cons, mark_var = fab.constraints()
    cons = [(law, set(vs)) for law, vs in cons]
    deg = [0] * nvar
    for _, vs in cons:
        for v in vs:
            deg[v] += 1
    for v in mark_var:
        deg[v] += 1
    return (nvar, sorted(((law, len(vs)) for law, vs in cons)), sorted(deg), sorted((len(w) for w in fab.words())))

def lattice_xy(p):
    return (p[1] / 2, p[0] * math.sqrt(3) / 2)

def components(n, a, b, labels=None):
    if labels is None:
        labels = np.arange(n, dtype=np.int32)
    if len(a) == 0:
        return labels
    while True:
        la, lb = (labels[a], labels[b])
        lo, hi = (np.minimum(la, lb), np.maximum(la, lb))
        m = lo != hi
        if not m.any():
            return labels
        np.minimum.at(labels, hi[m], lo[m])
        while True:
            nxt = labels[labels]
            if np.array_equal(nxt, labels):
                break
            labels = nxt

def render_lattice(lattice, radius=6):
    rs = [r for r, _ in lattice]
    cs = [c for _, c in lattice]
    r0, c0 = (min(rs) - 1, min(cs) - 2)
    if (r0 + c0) % 2:
        c0 -= 1
    rows, cols = (max(rs) - r0 + 2, max(cs) - c0 + 3)
    hw = radius * math.sqrt(3) / 2
    vs = radius * 1.5
    h = int(math.ceil(rows * vs + 2 * radius))
    w = int(math.ceil(cols * hw + 2 * hw))
    ys, xs = np.mgrid[0:h, 0:w]
    px = xs + 0.5
    py = ys + 0.5
    best = np.full((h, w), np.inf)
    br = np.zeros((h, w), np.int64)
    bc = np.zeros((h, w), np.int64)
    rf = (py - radius) / vs
    for dr in (-1, 0, 1):
        r = np.floor(rf).astype(np.int64) + dr
        cf = (px - hw) / hw
        cbase = np.floor(cf).astype(np.int64)
        for dc in (-1, 0, 1, 2):
            c = cbase + dc
            ok = (r + c) % 2 == 0
            cxp = hw + c * hw
            cyp = radius + r * vs
            d = np.where(ok, (px - cxp) ** 2 + (py - cyp) ** 2, np.inf)
            better = d < best
            best = np.where(better, d, best)
            br = np.where(better, r, br)
            bc = np.where(better, c, bc)
    img = np.empty((h, w, 3), np.uint8)
    img[:] = BACKGROUND
    key = br * 100000 + bc
    for (r, c), ch in lattice.items():
        img[key == (r - r0) * 100000 + (c - c0)] = PALETTE[ch]
    return img
