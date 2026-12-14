#!/usr/bin/env python3
import argparse
import math
import sys
import numpy as np
from fabric import BACKGROUND, Fabric, PALETTE, components, fingerprint
from pngio import read_png, write_png
BLACK = np.array(PALETTE['o'], np.uint8)
BG = np.array(BACKGROUND, np.uint8)

def to_ring(img, inner=0.7, fill=0.96, margin=24, angle=0.0, wave=0.0, seed=0, twist=0.0):
    h, w, _ = img.shape
    r_in = w * inner / (2 * math.pi * fill)
    r_out = r_in + h
    rng = np.random.default_rng(seed)
    waves = [(k, rng.uniform(0, 2 * math.pi)) for k in rng.integers(2, 6, 3)]
    amp = wave * h
    size = int(2 * (r_out + amp + (0.3 * h if wave > 0 else 0) + margin))
    c = size / 2
    out = np.empty((size, size, 3), np.uint8)
    out[:] = BG
    xs = (np.arange(size, dtype=np.float32) + 0.5 - c)[None, :]
    for y0 in range(0, size, 256):
        y1 = min(size, y0 + 256)
        dy = (np.arange(y0, y1, dtype=np.float32) + 0.5 - c)[:, None]
        theta = (np.arctan2(xs, -dy) - np.float32(math.radians(angle))) % np.float32(2 * math.pi)
        r = np.hypot(xs, dy)
        if wave > 0:
            bump = sum((np.sin(k * theta + ph) for k, ph in waves)) / len(waves)
            stretch = 1 + 0.3 * (0.5 + 0.5 * np.cos(2 * theta + waves[0][1]))
            outer = r_out + amp * bump
            sy = (outer - r) / stretch
            radial_ok = (r < outer) & (sy >= 0) & (sy < h)
        else:
            sy = r_out - r
            radial_ok = (r >= r_in) & (r < r_out) & (sy >= 0)
        depth = np.clip(sy / np.float32(h), 0, 1)
        depth = depth * depth * (3 - 2 * depth)
        source_theta = (theta - np.float32(math.radians(twist)) * depth) % np.float32(2 * math.pi)
        sx = source_theta / np.float32(2 * math.pi * fill) * w
        ok = radial_ok & (source_theta < 2 * math.pi * fill) & (sx < w)
        sxi = np.clip(sx.astype(np.int32), 0, w - 1)
        syi = np.clip(sy.astype(np.int32), 0, h - 1)
        band = out[y0:y1]
        band[ok] = img[syi[ok], sxi[ok]]
    return out

def magnify(img, k):
    return np.repeat(np.repeat(img, k, axis=0), k, axis=1)

def remap(img, mapping, size):
    h, w, _ = img.shape
    out = np.empty((size[0], size[1], 3), np.uint8)
    out[:] = BG
    xs = (np.arange(size[1], dtype=np.float32) + 0.5)[None, :]
    for y0 in range(0, size[0], 256):
        y1 = min(size[0], y0 + 256)
        ys = (np.arange(y0, y1, dtype=np.float32) + 0.5)[:, None]
        sx, sy = mapping(xs, ys)
        ok = (sx >= 0) & (sx < w) & (sy >= 0) & (sy < h)
        sxi = np.clip(sx.astype(np.int32), 0, w - 1)
        syi = np.clip(sy.astype(np.int32), 0, h - 1)
        band = out[y0:y1]
        band[ok] = img[syi[ok], sxi[ok]]
    return out

def rotate(img, degrees):
    h, w, _ = img.shape
    t = math.radians(degrees)
    ct, st = (math.cos(t), math.sin(t))
    W = int(abs(w * ct) + abs(h * st)) + 2
    H = int(abs(w * st) + abs(h * ct)) + 2

    def mapping(xs, ys):
        dx, dy = (xs - W / 2, ys - H / 2)
        return (ct * dx + st * dy + w / 2, -st * dx + ct * dy + h / 2)
    return remap(img, mapping, (H, W))

def wobble(img, amp, seed=0, waves=3, taper=False):
    h, w, _ = img.shape
    rng = np.random.default_rng(seed)
    octaves = []
    for lam, share in ((900.0, 0.6), (350.0, 0.3), (120.0, 0.1)):
        octaves.append([2 * math.pi / lam, amp * share, rng.uniform(0, 2 * math.pi, 4)])
    squeeze = sum((f * a for f, a, _ in octaves))
    if squeeze > 0.3:
        for o in octaves:
            o[1] *= 0.3 / squeeze

    def mapping(xs, ys):
        dx = np.zeros(np.broadcast(xs, ys).shape, np.float32)
        dy = np.zeros_like(dx)
        for f, a, ph in octaves:
            dx += a * np.sin(f * ys + ph[0]) * np.cos(f * 0.61 * xs + ph[1])
            dy += a * np.cos(f * xs + ph[2]) * np.sin(f * 0.61 * ys + ph[3])
        if taper:
            t = np.sqrt(np.clip(ys / h, 0, 1)).astype(np.float32)
            dx, dy = (dx * t, dy * t)
        return (xs + dx, ys + dy)
    return remap(img, mapping, (h, w))

def warp_field(amp, seed=0, taper=True, squeeze=0.3):
    rng = np.random.default_rng(seed)
    octaves = []
    for lam, share in ((900.0, 0.6), (350.0, 0.3), (120.0, 0.1)):
        octaves.append([2 * math.pi / lam, amp * share, rng.uniform(0, 2 * math.pi, 4)])
    total = sum((f * a for f, a, _ in octaves))
    if total > squeeze:
        for o in octaves:
            o[1] *= squeeze / total

    def make(h, w):

        def warp(x, y):
            dx = dy = 0.0
            for f, a, ph in octaves:
                dx += a * math.sin(f * y + ph[0]) * math.cos(f * 0.61 * x + ph[1])
                dy += a * math.cos(f * x + ph[2]) * math.sin(f * 0.61 * y + ph[3])
            if taper:
                t = math.sqrt(min(max((y - 60.0) / (h - 60.0), 0.0), 1.0))
                dx, dy = (dx * t, dy * t)
            return (x + dx, y + dy)
        warp.pad = sum((a for _, a, _ in octaves))
        return warp
    return make

def spiral_flat_field(twist=60.0, fill=0.96, smooth=True):
    if not 0 <= twist < 360 * fill:
        raise ValueError('twist must be smaller than the angular span used by the ring')

    def make(h, w):
        shift = twist * w / (360 * fill - twist)

        def warp(x, y):
            depth = min(max(y / h, 0.0), 1.0)
            if smooth:
                depth = depth * depth * (3 - 2 * depth)
            return (x + shift * depth, y)
        warp.pad = shift + 2
        warp.crop_width = int(math.ceil(w + shift + 2))
        warp.source_shape = (h, w)
        warp.twist = twist
        return warp
    return make

def classify(img):
    h, w, _ = img.shape
    klass = np.full((h, w), -1, np.int8)
    r, g, b = (img[:, :, 0], img[:, :, 1], img[:, :, 2])
    for k, key in enumerate(PALETTE):
        cr, cg, cb = PALETTE[key]
        klass[(r == cr) & (g == cg) & (b == cb)] = k
    return klass

def all_labels(img):
    klass = classify(img)
    h, w = klass.shape
    ink = klass >= 0
    n = int(ink.sum())
    idx = np.full((h, w), -1, np.int32)
    idx[ink] = np.arange(n, dtype=np.int32)
    pix_class = klass[ink]
    labels = np.arange(n, dtype=np.int32)
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        a = idx[:h - dy, :w - dx] if dx >= 0 else idx[:h - dy, -dx:]
        b = idx[dy:, dx:] if dx >= 0 else idx[dy:, :w + dx]
        m = (a >= 0) & (b >= 0)
        a, b = (a[m], b[m])
        same = pix_class[a] == pix_class[b]
        labels = components(n, a[same], b[same], labels)
    for _ in range(3):
        before = labels
        for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
            a = idx[:h - dy, :w - dx] if dx >= 0 else idx[:h - dy, -dx:]
            b = idx[dy:, dx:] if dx >= 0 else idx[dy:, :w + dx]
            m = (a >= 0) & (b >= 0)
            a, b = (a[m], b[m])
            same = pix_class[a] == pix_class[b]
            labels = components(n, a[same], b[same], labels)
        if np.array_equal(before, labels):
            break
    uniq, comp = np.unique(labels, return_inverse=True)
    lab = np.full((h, w), -1, np.int32)
    lab[ink] = comp.astype(np.int32)
    comp_class = np.zeros(len(uniq), np.int8)
    comp_class[comp] = pix_class
    return (lab, klass, comp_class)

def shifted(a, dy, dx, fill):
    h, w = a.shape
    out = np.full_like(a, fill)
    ys = slice(max(0, dy), min(h, h + dy))
    xs = slice(max(0, dx), min(w, w + dx))
    yd = slice(max(0, -dy), min(h, h - dy))
    xd = slice(max(0, -dx), min(w, w - dx))
    out[ys, xs] = a[yd, xd]
    return out

def window_minmax(lab, k):
    big = np.iinfo(np.int32).max
    mn = np.where(lab >= 0, lab, big)
    mx = lab.copy()
    for axis in (1, 0):
        src_mn, src_mx = (mn.copy(), mx.copy())
        for d in range(1, k + 1):
            if axis == 1:
                np.minimum(mn[:, d:], src_mn[:, :-d], out=mn[:, d:])
                np.minimum(mn[:, :-d], src_mn[:, d:], out=mn[:, :-d])
                np.maximum(mx[:, d:], src_mx[:, :-d], out=mx[:, d:])
                np.maximum(mx[:, :-d], src_mx[:, d:], out=mx[:, :-d])
            else:
                np.minimum(mn[d:], src_mn[:-d], out=mn[d:])
                np.minimum(mn[:-d], src_mn[d:], out=mn[:-d])
                np.maximum(mx[d:], src_mx[:-d], out=mx[d:])
                np.maximum(mx[:-d], src_mx[d:], out=mx[:-d])
    return (mn, mx)

def grow(img, iters=6, seed=0, cap_range=(0, 8), keep_marks=True, p=0.8, field=None, band=384):
    rng = np.random.default_rng(seed)
    lab, klass, comp_class = all_labels(img)
    del klass
    h, w = lab.shape
    ncomp = len(comp_class)
    colors = np.array([PALETTE[k] for k in PALETTE], np.uint8)
    cap = rng.integers(cap_range[0], cap_range[1] + 1, ncomp)
    if keep_marks:
        cap[comp_class == 3] = np.minimum(cap[comp_class == 3], 2)
    if field is not None:
        fh, fw = field.shape
        fcols = np.arange(w) * fw // w
    thresh = int(p * 256)
    for it in range(iters):
        if not (cap > it).any():
            break
        painted = 0
        for y0 in range(0, h, band):
            y1 = min(h, y0 + band)
            a0, a1 = (max(0, y0 - 2), min(h, y1 + 2))
            sub = lab[a0:a1]
            mn, mx = window_minmax(sub, 2)
            _, near = window_minmax(sub, 1)
            s0, s1 = (y0 - a0, y1 - a0)
            mx = mx[s0:s1]
            single = (sub[s0:s1] < 0) & (near[s0:s1] >= 0) & (mn[s0:s1] == mx)
            del mn, near
            cand = single & (cap[np.where(single, mx, 0)] > it)
            cand &= rng.integers(0, 256, cand.shape, dtype=np.uint8) < thresh
            if field is not None:
                frows = np.arange(y0, y1) * fh // h
                local = np.rint(field[np.ix_(frows, fcols)] * iters).astype(np.int32)
                cand &= local > it
            if not cand.any():
                continue
            who = mx[cand]
            lab[y0:y1][cand] = who
            img[y0:y1][cand] = colors[comp_class[who]]
            painted += int(cand.sum())
        if painted == 0:
            break
    return img

def pressure_field(shape, seed=0, wavelength=110.0, low=0.15, step=8):
    rng = np.random.default_rng(seed)
    h, w = shape[:2]
    ys, xs = np.mgrid[0:h:step, 0:w:step].astype(np.float32)
    f = np.zeros(ys.shape, np.float32)
    for lam, a in ((wavelength, 1.0), (wavelength * 0.43, 0.5), (wavelength * 2.7, 0.7)):
        k = 2 * math.pi / lam
        ph = rng.uniform(0, 2 * math.pi, 4)
        f += a * np.sin(k * xs + ph[0]) * np.cos(k * 0.73 * ys + ph[1])
        f += a * np.cos(k * 0.61 * xs + k * 0.8 * ys + ph[2] + ph[3])
    f -= f.min()
    f /= max(f.max(), 1e-06)
    f = f ** 1.3
    return low + (1 - low) * f

def brush(img, thick=12, seed=0):
    field = pressure_field(img.shape, seed, wavelength=max(60.0, img.shape[1] / 30))
    return grow(img, iters=thick, seed=seed, cap_range=(thick // 2, thick), field=field, p=0.97)
_N8 = [(0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1)]

def _simple_table():
    out = np.zeros(256, bool)
    for bits in range(256):
        pts = [_N8[i] for i in range(8) if bits >> i & 1]
        if not pts:
            continue
        seen, groups = (set(), 0)
        for p in pts:
            if p in seen:
                continue
            groups += 1
            stack = [p]
            seen.add(p)
            while stack:
                q = stack.pop()
                for r in pts:
                    if r not in seen and max(abs(q[0] - r[0]), abs(q[1] - r[1])) == 1:
                        seen.add(r)
                        stack.append(r)
        out[bits] = groups == 1
    return out
SIMPLE = _simple_table()

def dry_brush(img, seed=0, margin=5, pitch=15.0, share=0.26, band=512, dirs=None):
    rng = np.random.default_rng(seed)
    klass = classify(img)
    black = klass == 0
    if not black.any():
        return img
    guard = (klass >= 0) & ~black
    del klass
    for _ in range(margin):
        g = guard.copy()
        for dy, dx in _N8:
            g |= shifted(guard, dy, dx, False)
        guard = g
    free = black & ~guard
    del guard
    if dirs is not None:
        free &= dirs != 255
    h, w = black.shape
    R = 18
    r2 = math.sqrt(0.5)
    AX = (((0.0, 1.0), (1.0, 0.0)), ((r2, r2), (r2, -r2)), ((1.0, 0.0), (0.0, 1.0)), ((r2, -r2), (r2, r2)))
    ph = rng.uniform(0, 2 * math.pi, 9)
    want = np.zeros(black.shape, bool)
    for y0 in range(0, h, band):
        y1 = min(h, y0 + band)
        if dirs is not None:
            best = dirs[y0:y1].astype(np.int8)
        else:
            a0, a1 = (max(0, y0 - R), min(h, y1 + R))
            sub = black[a0:a1]
            best = np.zeros(sub.shape, np.int8)
            score = np.zeros(sub.shape, np.int16)
            for i, (dy, dx) in enumerate(((0, 1), (1, 1), (1, 0), (1, -1))):
                n = np.zeros(sub.shape, np.int16)
                for k in range(1, R + 1):
                    n += shifted(sub, dy * k, dx * k, False) & shifted(sub, -dy * k, -dx * k, False)
                m = n > score
                best[m] = i
                score[m] = n[m]
            del score
            best = best[y0 - a0:y1 - a0]
        ys, xs = np.mgrid[y0:y1, 0:w].astype(np.float32)
        perp = np.zeros(best.shape, np.float32)
        para = np.zeros(best.shape, np.float32)
        for i, ((px, py), (lx, ly)) in enumerate(AX):
            m = best == i
            perp[m] = (xs * px + ys * py)[m]
            para[m] = (xs * lx + ys * ly)[m]
        del best
        pp = perp + 3.2 * np.sin(perp / 17.0 + ph[0]) + 2.4 * np.sin(para / 61.0 + ph[1])
        wave = np.sin(pp * (2 * math.pi / pitch) + 1.7 * np.sin(para / 37.0 + ph[2]) + 0.55 * np.sin(para / 7.5 + perp / 5.5 + ph[3]))
        thr = 1 - 2 * share * (0.45 + 1.15 * np.abs(np.sin(para / 83.0 + perp / 47.0 + ph[4])))
        v = free[y0:y1] & (wave > thr)
        v &= np.sin(para * (2 * math.pi / 115.0) + 1.5 * np.cos(perp / 60.0 + ph[5])) > -0.15
        v &= np.sin(xs / 240.0 + ph[6]) + np.cos(ys / 300.0 + ph[7]) > -0.35
        want[y0:y1] = v
    del free
    cur = black.copy()
    for _ in range(3):
        for sy in (0, 1):
            for sx in (0, 1):
                for y0 in range(0, h, band):
                    y1 = min(h, y0 + band)
                    a0, a1 = (max(0, y0 - 1), min(h, y1 + 1))
                    sub = cur[a0:a1]
                    code = np.zeros(sub.shape, np.uint8)
                    for i, (dx, dy) in enumerate(_N8):
                        code |= shifted(sub, dy, dx, False).astype(np.uint8) << i
                    code = code[y0 - a0:y1 - a0]
                    cand = want[y0:y1] & cur[y0:y1] & SIMPLE[code]
                    cand[:, 1 - sx::2] = False
                    cand[1 - sy::2, :] = False
                    cur[y0:y1] &= ~cand
    img[black & ~cur] = BG
    return img

def bleed(img, seed=0, radius=6):
    rng = np.random.default_rng(seed)
    klass = classify(img)
    black = klass == 0
    ring = black.copy()
    tones = [(196, 188, 172), (212, 205, 191), (226, 220, 208)]
    band = np.zeros(black.shape, np.int8)
    for r in range(1, radius + 1):
        grown = ring.copy()
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0), (1, 1), (1, -1), (-1, 1), (-1, -1)):
            grown |= shifted(ring, dy, dx, False)
        new = grown & ~ring & (klass < 0)
        band[new] = 1 + min(2, (r - 1) * 3 // radius)
        ring = grown | (klass >= 0)
    noise = rng.random(black.shape)
    for t, color in enumerate(tones, start=1):
        m = (band == t) & (noise < 0.9 - 0.2 * t)
        img[m] = color
    return img

def ink_labels(img):
    h, w, _ = img.shape
    klass = classify(img)
    black = klass == 0
    other = klass > 0
    n = int(black.sum())
    idx = np.full((h, w), -1, np.int32)
    idx[black] = np.arange(n, dtype=np.int32)
    edges = []
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        a = idx[:h - dy, :w - dx] if dx >= 0 else idx[:h - dy, -dx:]
        b = idx[dy:, dx:] if dx >= 0 else idx[dy:, :w + dx]
        m = (a >= 0) & (b >= 0)
        edges.append((a[m], b[m]))
    a = np.concatenate([e[0] for e in edges])
    b = np.concatenate([e[1] for e in edges])
    labels = components(n, a, b)
    lab = np.full((h, w), -1, np.int32)
    lab[black] = labels
    return (lab, other)

def disc_mask(shape, cx, cy, r, pad=1.5):
    R = r + pad
    y0, y1 = (max(0, int(cy - R - 2)), min(shape[0], int(cy + R + 3)))
    x0, x1 = (max(0, int(cx - R - 2)), min(shape[1], int(cx + R + 3)))
    ys, xs = np.mgrid[y0:y1, x0:x1]
    d2 = (xs + 0.5 - cx) ** 2 + (ys + 0.5 - cy) ** 2
    return ((slice(y0, y1), slice(x0, x1)), d2 <= r * r, d2 <= R * R)

def decorate(img, seed=0, splashes=400, spikes=60, tufts=False, band_weights=(0.5, 0.3, 0.2), radial_decay=60.0):
    rng = np.random.default_rng(seed)
    h, w, _ = img.shape
    lab, other = ink_labels(img)
    next_label = int(lab.max()) + 1
    c = w / 2
    r_out = None
    ink = lab >= 0
    ys, xs = np.nonzero(ink | other)
    if len(ys) == 0:
        return img
    r_out = float(np.hypot(xs - c, ys - h / 2).max())
    r_in = float(np.hypot(xs - c, ys - h / 2).min())

    def try_blob(cx, cy, rad):
        nonlocal next_label
        win, m, big = disc_mask(img.shape, cx, cy, rad)
        if other[win][big].any():
            return False
        touched = set(np.unique(lab[win][big]).tolist()) - {-1}
        if len(touched) > 1:
            return False
        label = touched.pop() if touched else next_label
        if label == next_label:
            next_label += 1
        img[win][m] = BLACK
        lab[win][m] = label
        return True
    unit = max(1.0, w / 1500)
    stats = {'out': 0, 'refused': 0, 'placed': 0}
    decorate.stats = stats
    band_weights = np.asarray(band_weights, float)
    band_weights /= band_weights.sum()

    def scatter(cx, cy, rad, dirx, diry, tail):
        if not (rad + 2 <= cx < w - rad - 2 and rad + 2 <= cy < h - rad - 2):
            stats['out'] += 1
            return 0
        if not try_blob(cx, cy, rad):
            stats['refused'] += 1
            return 0
        stats['placed'] += 1
        k = 0
        step = 1.2 * unit
        while k * step < tail:
            k += 1
            r2 = rad * (1 - k * step / tail) * 0.8
            if r2 < 0.7:
                break
            x, y = (cx + dirx * k * step, cy + diry * k * step)
            if not (r2 + 2 <= x < w - r2 - 2 and r2 + 2 <= y < h - r2 - 2) or not try_blob(x, y, r2):
                break
        return 1
    n = 0
    for _ in range(splashes * 4):
        if n >= splashes:
            break
        ang = rng.uniform(0, 2 * math.pi)
        band = rng.choice(3, p=band_weights)
        if band == 0:
            rr = r_out + 20 * unit + rng.exponential(radial_decay * unit)
        elif band == 1:
            rr = r_in - 20 * unit - rng.exponential(radial_decay * unit)
        else:
            rr = rng.uniform(r_in, r_out)
        ox, oy = (c + rr * math.sin(ang), h / 2 - rr * math.cos(ang))
        out = (1 if band == 0 else -1) * (1 if band != 2 else rng.choice((-1, 1)))
        phi = ang + rng.normal(0, 0.5) + (0 if out > 0 else math.pi)
        dirx, diry = (math.sin(phi), -math.cos(phi))
        drops = rng.integers(5, 16)
        placed_before = stats['placed']
        for i in range(drops):
            dist = (rng.exponential(22) + i * 3) * unit
            side = rng.normal(0, 2 * unit + dist * 0.12)
            x = ox + dirx * dist - diry * side
            y = oy + diry * dist + dirx * side
            big = i == 0 or rng.random() < 0.12
            rad = rng.uniform(3.5, 9.0) * unit if big else rng.uniform(0.8, 3.0) * unit
            tail = rng.uniform(0, rad * 4) if big or rng.random() < 0.4 else 0
            scatter(x, y, rad, dirx, diry, tail)
        n += stats['placed'] > placed_before
    if tufts:
        splay(img, lab, other, rng, unit, try_blob)
        return img
    for _ in range(spikes * 4):
        ang = rng.uniform(0, 2 * math.pi)
        unit = max(1.0, w / 1500)
        length = rng.uniform(10, 45) * unit
        steps = int(length / (1.5 * unit))
        placed = True
        cells = []
        for k in range(steps):
            rr = r_out + 1 + k * 1.5 * unit
            cx, cy = (c + rr * math.sin(ang), h / 2 - rr * math.cos(ang))
            cells.append((cx, cy, max(1.0, 3.0 * unit * (1 - k / steps))))
        touched = set()
        for cx, cy, rad in cells:
            if not (rad + 2 <= cx < w - rad - 2 and rad + 2 <= cy < h - rad - 2):
                placed = False
                break
            win, _, big = disc_mask(img.shape, cx, cy, rad)
            if other[win][big].any():
                placed = False
                break
            touched |= set(np.unique(lab[win][big]).tolist()) - {-1}
        if not placed or len(touched) > 1:
            continue
        label = touched.pop() if touched else next_label
        if label == next_label:
            next_label += 1
        for cx, cy, rad in cells:
            win, m, _ = disc_mask(img.shape, cx, cy, rad)
            img[win][m] = BLACK
            lab[win][m] = label
    return img

def splay(img, lab, other, rng, unit, try_blob, bundles=26):
    h, w, _ = img.shape
    cy0, cx0 = (h / 2, w / 2)
    ink = (lab >= 0) | other
    ys, xs = np.nonzero(ink)
    if len(ys) == 0:
        return
    ang = np.arctan2(xs - cx0, -(ys - cy0))
    rad = np.hypot(xs - cx0, ys - cy0)
    nb = 512
    idx = np.clip((ang % (2 * math.pi) / (2 * math.pi) * nb).astype(np.int32), 0, nb - 1)
    outer = np.zeros(nb)
    inner = np.full(nb, np.inf)
    np.maximum.at(outer, idx, rad)
    np.minimum.at(inner, idx, rad)
    del ys, xs, ang, rad, idx, ink

    def hair(x, y, a, length, rad0, curl):
        step = 1.35 * unit
        n = max(2, int(length / step))
        for i in range(1, n + 1):
            a += curl / n
            x += math.cos(a) * step
            y += math.sin(a) * step
            r = rad0 * (1 - i / n) ** 0.65
            if r < 0.55 or not (r + 2 <= x < w - r - 2 and r + 2 <= y < h - r - 2):
                return
            if not try_blob(x, y, r):
                return
    for _ in range(bundles * 3):
        if bundles <= 0:
            break
        j = rng.integers(0, nb)
        if outer[j] <= 0 or not np.isfinite(inner[j]):
            continue
        out = rng.random() < 0.72
        rr = outer[j] - 2 * unit if out else inner[j] + 2 * unit
        th = (j + 0.5) / nb * 2 * math.pi
        ox, oy = (cx0 + rr * math.sin(th), cy0 - rr * math.cos(th))
        base = math.atan2(-math.cos(th) * (1 if out else -1), math.sin(th) * (1 if out else -1))
        base += rng.normal(0, 0.35)
        n_hair = int(rng.integers(4, 11))
        placed = 0
        for i in range(n_hair):
            t = (i - (n_hair - 1) / 2) / max(1, n_hair - 1)
            a = base + t * rng.uniform(0.25, 0.7)
            sx = ox + math.cos(base + math.pi / 2) * t * 4.5 * unit
            sy = oy + math.sin(base + math.pi / 2) * t * 4.5 * unit
            r0 = rng.uniform(1.4, 3.1) * unit * (1 - 0.35 * abs(t))
            before = placed
            hair(sx, sy, a, rng.uniform(22, 105) * unit, r0, rng.normal(0, 0.5))
            placed = before + 1
        bundles -= 1

def wash(img, seed=0, steps=8, depth=0.2, band=512):
    rng = np.random.default_rng(seed)
    h, w, _ = img.shape
    cy0, cx0 = (h / 2, w / 2)
    ph = rng.uniform(0, 2 * math.pi, 8)
    deep = np.array((150, 146, 136), np.float32)
    bg = np.array(BG, np.float32)
    levels = np.array([bg + (deep - bg) * (depth * (i + 1) / steps) for i in range(steps)], np.uint8)
    for y0 in range(0, h, band):
        y1 = min(h, y0 + band)
        ys, xs = np.mgrid[y0:y1, 0:w].astype(np.float32)
        f = 0.55 * np.sin(xs / (w / 2.3) + ph[0]) + 0.55 * np.cos(ys / (h / 2.0) + ph[1]) + 0.3 * np.sin((xs + ys) / (w / 4.7) + ph[2]) + 0.22 * np.cos((xs - ys) / (h / 3.3) + ph[3]) + 0.14 * np.sin(xs / (w / 9.0) + ph[4]) * np.cos(ys / (h / 8.0) + ph[5])
        r = np.hypot(xs - cx0, ys - cy0) / (0.5 * min(h, w))
        del xs, ys
        f = f - 0.55 * np.clip(r - 0.95, 0, None) ** 1.4
        v = np.clip((f + 0.25) / 1.15, 0, 1) ** 1.6
        q = np.clip((v * steps).astype(np.int32), 0, steps - 1)
        sub = img[y0:y1]
        void = ~((sub == PALETTE['o']).all(2) | (sub == PALETTE['x']).all(2) | (sub == PALETTE['n']).all(2) | (sub == PALETTE['@']).all(2))
        for i in range(steps):
            m = void & (q == i) & (v > 0.06)
            if m.any():
                sub[m] = levels[i]
    return img

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('dst')
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--inner', type=float, default=0.7, help='Scale at the inner edge')
    ap.add_argument('--twist', type=float, default=0.0, help='Clockwise inner-edge twist in degrees; the outer edge stays fixed')
    ap.add_argument('--plain', action='store_true', help='Do not add decoration')
    args = ap.parse_args()
    src = read_png(args.src)
    want = fingerprint(Fabric.from_image(src))
    out = to_ring(src, args.inner, twist=args.twist)
    if not args.plain:
        out = decorate(out, args.seed)
    got = fingerprint(Fabric.from_image(out))
    if got != want:
        sys.exit(f'Transformation changed contacts:\n  before {want}\n  after {got}')
    write_png(args.dst, out)
    print(f'{args.dst}: {out.shape[1]}×{out.shape[0]} (fingerprint verified)')
if __name__ == '__main__':
    main()
