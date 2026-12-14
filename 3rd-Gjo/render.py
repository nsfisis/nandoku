#!/usr/bin/env python3
"""
Recursive-halving renderer: draw a program (a prefix IDS forest) as ONE composed
glyph, so we can see "what kanji it looks like".  Output = SVG (open in a browser).

Layout per node (matches interp.py's IDC assignment):
  leaf            -> draw the character, centred in its box
  ⿰ mul           -> left half | right half
  ⿱ add           -> top half  / bottom half
  ⿲ / ⿳ (reserved)-> three columns / three rows
  superscript      -> the SMALL child takes a 1/3 strip (⿵ top, ⿶ bottom, ⿷ left) or a
   ⿵⿶⿷⿸⿹⿺           1/3 corner cell (⿸ UL, ⿹ UR); ⿺ encloses: the small child fills the
                      box (辶-like) and the main child sits in the upper-right 2/3×2/3. No overlap. Small child = child0, except branch
                      (⿹) where the small child is the offset = child1.
  ⿾ deref          -> render child, mirror horizontally
  ⿿ jump           -> render child, rotate 180°
A forest of N top-level trees is arranged in a near-square grid.
Nothing is dropped: a leaf too small to read is still in the vector.
"""

import math
import sys
from interp import parse_forest, ARITY  # noqa

LEAF_LOG = []        # (leaf, box width, box height, x, y)
NODE_LOG = {}        # id(node) → (box width, box height) of every node drawn of every leaf drawn, for size checks
STRETCH = 3.0       # how far a glyph may be stretched to fill its box (1:3 was the old rule)
MIN_HOLLOW = 0.18   # an enclosure must concede at least this fraction of its em

# layout is decided by the IDC character an op is assigned to (its official shape),
# so re-assigning ops in interp.py re-renders everything consistently.
IDC_LAYOUT = {
    0x2FF0: 'lr',        # ⿰ left|right halves
    0x2FF1: 'tb',        # ⿱ top/bottom halves
    0x2FF5: 'top',       # ⿵ small strip above
    0x2FF6: 'bottom',    # ⿶ small strip below
    0x2FF7: 'left',      # ⿷ small strip at left
    0x2FF8: 'upperleft', # ⿸ small corner UL
    0x2FF9: 'upperright',# ⿹ small corner UR
    0x2FFA: 'enclose',   # ⿺ small child wraps (辶-like), main in its ink hollow
    0x2FFC: 'right',     # ⿼ small strip at right
}
OP_CP = {name: cp for cp, name in __import__('interp').OPNAME.items()}
CORNER = {name: IDC_LAYOUT[cp] for name, cp in OP_CP.items()
          if cp in IDC_LAYOUT and IDC_LAYOUT[cp] not in ('lr', 'tb')}
BALANCED = {name for name, cp in OP_CP.items() if IDC_LAYOUT.get(cp) in ('lr', 'tb')}
LR = {name for name in BALANCED if IDC_LAYOUT[OP_CP[name]] == 'lr'}
SUPERSCRIPT_OPS = set(CORNER)
SMALL_CHILD = {name: (1 if name == 'branch' else 0) for name in CORNER}
SMALL = 0.36  # the small child's share of the box along the split direction (a glyph: at most this)
COMPOSED = 0.28  # a composed small child (an expression in the strip or corner) takes this: thinner, so depth costs less
LINE = 0.15      # a glyph this thin along the split is a line, not a stacked part
HEN = 0.90       # a lone glyph in a ⿰ half may fill this much of the half's width (compressed beyond)
BAND = 0.20      # a mirrored glyph (a cell read) as a strip beside an expression takes at most this
PAIR_CAP = 0.45  # …but a glyph stacked on a glyph may take up to this (息 = 自 over 心); still under a ⿱ half


def esc(s):
    return s.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


_INK_CACHE = {}


def ink_fraction(ch, axis, n=96):
    """Fraction of the em box the glyph's ink occupies along 'v' (height) or
    'h' (width). Same rasteriser as inner_box; falls back to 1.0."""
    key = (ch, axis)
    if key in _INK_CACHE:
        return _INK_CACHE[key]
    frac = 1.0
    try:
        from PIL import Image, ImageDraw, ImageFont
        font = load_font(int(n * 0.86), ch)
        if font is None:
            raise OSError
        im = Image.new('L', (n, n), 0)
        ImageDraw.Draw(im).text((n / 2, n / 2), ch, fill=255, font=font, anchor='mm')
        bbox = im.getbbox()
        if bbox:
            frac = (bbox[3] - bbox[1]) / n if axis == 'v' else (bbox[2] - bbox[0]) / n
    except Exception:
        pass
    _INK_CACHE[key] = frac
    return frac


def single_glyph(node):
    """the leaf behind a leaf or a mirrored leaf, else None"""
    if node.op == 'deref' and node.kids[0].op == 'leaf':
        node = node.kids[0]            # a mirrored leaf has the same ink extent
    return node if node.op == 'leaf' else None


_CENTRE_CACHE = {}

def ink_centre(ch, n=96):
    """centre of the glyph's ink as fractions of its em (0.5, 0.5 = the em centre)"""
    if ch in _CENTRE_CACHE:
        return _CENTRE_CACHE[ch]
    c = (0.5, 0.5)
    try:
        from PIL import Image, ImageDraw
        font = load_font(int(n * 0.86), ch)
        if font is None:
            raise OSError
        im = Image.new('L', (n, n), 0)
        ImageDraw.Draw(im).text((n / 2, n / 2), ch, fill=255, font=font, anchor='mm')
        b = im.getbbox()
        if b:
            c = ((b[0] + b[2]) / 2 / n, (b[1] + b[3]) / 2 / n)
    except Exception:
        pass
    _CENTRE_CACHE[ch] = c
    return c


def strip_frac(node, axis, main=None):
    """Thickness of a strip. A composed child takes the fixed SMALL. A single glyph
    is stacked with the main child at one scale: the box is split in the ratio of
    their ink extents (a composed main counts as a full em), so the roof of 字 is as
    large, relative to its body, as it is in 字 — and the margins each glyph keeps
    inside its box (0.86 inscribed) are the gap between them, about a stroke's gap.
    Clamped to [0.10, SMALL]: 一 needs a baseline, and no strip takes over."""
    g = single_glyph(node)
    if g is None:
        return COMPOSED
    sv = ink_fraction(chr(g.kids), axis)
    m = single_glyph(main) if main is not None else None
    mv = ink_fraction(chr(m.kids), axis) if m is not None else 1.0
    # glyph over glyph is a kanji in its own right (息 = 自 over 心): the cap is lifted, the ink ratio rules;
    # a cell read (⿾glyph) beside an expression is a band, never fatter than BAND however square its glyph
    cap = PAIR_CAP if m is not None else BAND if node.op == 'deref' else SMALL
    return min(cap, max(0.10, sv / (sv + mv)))


def split_boxes(x, y, w, h, corner, snode=None, mnode=None):
    """(small_box, main_box) for a superscript op. The small child takes a 1/3 strip
    (top/bottom/left) or a 1/3 corner cell; the main child takes the complementary
    2/3 strip. Corner cells leave a small empty notch, like 厂 in 厓."""
    s = SMALL if snode is None or single_glyph(snode) is not None else COMPOSED
    sv = strip_frac(snode, 'v', mnode) if snode is not None else s
    sh_ = strip_frac(snode, 'h', mnode) if snode is not None else s
    if corner in ('top', 'bottom'):
        sw, sh = w * s, h * sv
    elif corner in ('left', 'right'):
        sw, sh = w * sh_, h * s
    else:
        sw, sh = w * s, h * s
    if corner == 'top':        return (x, y, w, sh),               (x, y + sh, w, h - sh)
    if corner == 'bottom':     return (x, y + h - sh, w, sh),      (x, y, w, h - sh)
    if corner == 'left':       return (x, y, sw, h),               (x + sw, y, w - sw, h)
    if corner == 'upperleft':  return (x, y, sw, sh),              (x + sw, y, w - sw, h)
    if corner == 'lowerleft':  return (x, y + h - sh, sw, sh),     (x + sw, y, w - sw, h)
    if corner == 'upperright': return (x + w - sw, y, sw, sh),     (x, y, w - sw, h)
    if corner == 'right':      return (x + w - sw, y, sw, h),      (x, y, w - sw, h)
    if corner == 'enclose':    return (x, y, w, h),                 (x + 0.34*w, y + 0.02*h, 0.66*w, 0.64*h)  # fallback
    raise ValueError(corner)


FONT_CANDIDATES = ['/System/Library/Fonts/Supplemental/Songti.ttc',
                   '/usr/share/fonts/opentype/noto/NotoSerifCJK-Regular.ttc',
                   '/System/Library/Fonts/Hiragino Sans GB.ttc',
                   '/System/Library/Fonts/ヒラギノ角ゴシック W3.ttc']
# the measuring face must be the same one the SVG names first (Songti SC
# Regular) — a .ttc opened at index 0 can be a different weight entirely.
FONT_FAMILIES = ('Songti SC', 'Noto Serif CJK JP', 'Noto Serif CJK SC',
                 'Source Han Serif', 'Hiragino Mincho ProN')
_FONT_CACHE = {}


import os
_HERE = os.path.dirname(os.path.abspath(__file__))
# scripts whose glyphs are embedded as outlines (the viewer will not have a font)
EMBED_FONTS = [
    ((0x2E80, 0x2FDF), os.path.join(_HERE, 'NotoSerifCJKjp-Regular.otf'), 'Noto Serif CJK JP'),   # radicals
    ((0x31C0, 0x31EF), os.path.join(_HERE, 'NotoSerifCJKjp-Regular.otf'), 'Noto Serif CJK JP'),   # strokes
    ((0x3400, 0x4DBF), os.path.join(_HERE, 'NotoSerifCJKjp-Regular.otf'), 'Noto Serif CJK JP'),   # ideographs: every leaf is drawn,
    ((0x4E00, 0x9FFF), os.path.join(_HERE, 'NotoSerifCJKjp-Regular.otf'), 'Noto Serif CJK JP'),   # however small, whatever the
    ((0xF900, 0xFAFF), os.path.join(_HERE, 'NotoSerifCJKjp-Regular.otf'), 'Noto Serif CJK JP'),   # viewer's fonts or minimum
    ((0x20000, 0x3134F), os.path.join(_HERE, 'NotoSerifCJKjp-Regular.otf'), 'Noto Serif CJK JP'), # font size
    ((0x1B170, 0x1B2FB), os.path.join(_HERE, 'NotoSansNushu-Regular.ttf'), 'Noto Sans Nushu'),
    ((0x17000, 0x187F7), os.path.join(_HERE, 'NotoSerifTangut-Regular.ttf'), 'Noto Serif Tangut'),
    ((0x18B00, 0x18CD5), os.path.join(_HERE, 'NotoSerifKhitanSmallScript-Regular.ttf'), 'Noto Serif Khitan Small Script'),
]

def embed_font(ch):
    cp = ord(ch)
    for (lo, hi), path, fam in EMBED_FONTS:
        if lo <= cp <= hi:
            return path, fam
    return None

def is_nushu(ch):   # name kept: "embedded-outline script"
    return embed_font(ch) is not None


_NUSHU_GLYPHS = {}

def nushu_path(ch, fs):
    """The glyph as an SVG path (Noto Sans Nushu outline), so the drawing does not
    depend on the viewer having a Nüshu font. Placed like <text text-anchor=middle
    dominant-baseline=central>: the em box centred on the origin."""
    if ch not in _NUSHU_GLYPHS:
        try:
            from fontTools.ttLib import TTFont
            from fontTools.pens.svgPathPen import SVGPathPen
            tt = TTFont(embed_font(ch)[0])
            gname = tt.getBestCmap()[ord(ch)]
            gs = tt.getGlyphSet()
            pen = SVGPathPen(gs)
            gs[gname].draw(pen)
            upm = tt['head'].unitsPerEm
            aw = tt['hmtx'][gname][0]
            os2 = tt['OS/2']
            asc, desc = os2.sTypoAscender, os2.sTypoDescender
            _NUSHU_GLYPHS[ch] = (pen.getCommands(), upm, aw, asc, desc)
        except Exception:
            _NUSHU_GLYPHS[ch] = None
    g = _NUSHU_GLYPHS[ch]
    if g is None:
        return f'<text font-size="{fs:.2f}" text-anchor="middle" font-family="{embed_font(ch)[1]}" dominant-baseline="central">{ch}</text>'
    d, upm, aw, asc, desc = g
    k = fs / upm
    return (f'<path transform="scale({k:.8f},{-k:.8f}) translate({-aw/2:.1f},{-(asc+desc)/2:.1f})" '
            f'd="{d}"/>')


def load_font(size, ch=None):
    from PIL import ImageFont
    if ch is not None and is_nushu(ch):
        path = embed_font(ch)[0]
        key = (size, path)
        if key not in _FONT_CACHE:
            try:
                _FONT_CACHE[key] = ImageFont.truetype(path, size)
            except OSError:
                _FONT_CACHE[key] = None
        return _FONT_CACHE[key]
    if size in _FONT_CACHE:
        return _FONT_CACHE[size]
    font = None
    for path in FONT_CANDIDATES:
        for idx in range(16):
            try:
                f = ImageFont.truetype(path, size, index=idx)
            except OSError:
                break
            fam, style = f.getname()
            if fam in FONT_FAMILIES and style in ('Regular', 'W3'):
                font = f
                break
        if font:
            break
    _FONT_CACHE[size] = font
    return font
_INNER_CACHE = {}


def inner_box(ch, n=96, margin=0.02):
    """Largest ink-free rectangle inside the em box of `ch` (fractions of the box).
    Rasterise the glyph at 0.86 em (same as the leaf rule), downsample to an n×n
    grid, then run the maximal-rectangle scan. Deterministic; falls back to the
    fixed upper-right box if Pillow or a CJK font is unavailable."""
    if ch in _INNER_CACHE:
        return _INNER_CACHE[ch]
    box = (0.34, 0.02, 0.66, 0.64)
    try:
        from PIL import Image, ImageDraw, ImageFont
        font = load_font(int(n * 0.86), ch)
        if font is None:
            raise OSError('no CJK font')
        im = Image.new('L', (n, n), 0)
        d = ImageDraw.Draw(im)
        d.text((n / 2, n / 2), ch, fill=255, font=font, anchor='mm')
        gx0, gy0 = 0, 0
        px = im.load()
        W = H = n
        pxb = im.load()
        ons = [(i, j) for j in range(n) for i in range(n) if pxb[i, j] > 32]
        bx0 = min(i for i, j in ons); bx1 = max(i for i, j in ons)
        by0 = min(j for i, j in ons); by1 = max(j for i, j in ons)   # thresholded reach
        ink = [[px[i, j] > 32 for i in range(W)] for j in range(H)]
        # maximal empty rectangle bounded on the CLOSED sides of the ⿺
        # surround: the wrapper holds the lower left, so the contents may not
        # reach below its ink's bottom nor left of its ink's left edge (the
        # open top and right are free). Fallback: the unconstrained maximum.
        tol = 2
        best, best_any, hgt = (0, None), (0, None), [0] * W
        for j in range(H):
            for i in range(W):
                hgt[i] = 0 if ink[j][i] else hgt[i] + 1
            stack = []
            for i in range(W + 1):
                hcur = hgt[i] if i < W else 0
                start = i
                while stack and stack[-1][1] >= hcur:
                    s0, hh = stack.pop()
                    area = hh * (i - s0)
                    rect = (s0, j - hh + 1, i - s0, hh)
                    if area > best_any[0]:
                        best_any = (area, rect)
                    if area > best[0] and s0 >= bx0 - tol and j <= by1 + tol:
                        best = (area, rect)
                    start = s0
                stack.append((start, hcur))
        if best[1] is None:
            best = best_any
        if best[1]:
            # a surround from the lower left must actually surround: ink below the
            # hollow and ink to its left. 廴 and 辶 pass; 丁 (a hollow under its bar,
            # nothing beneath it) does not, whatever the hollow's size.
            rx, ry, rw, rh = best[1]
            below = any(ink[j][i] for j in range(ry + rh, H) for i in range(rx, rx + rw))
            left = any(ink[j][i] for j in range(ry, ry + rh) for i in range(0, rx))
            if not (below and left):
                box = (0.0, 0.0, 0.0, 0.0)          # no hollow worth the name: the caller demotes it
            else:
                bx, by, bw, bh = balance_box(ink, best[1], W, H)
                m = margin * n
                box = ((gx0 + bx + m) / n, (gy0 + by + m) / n, (bw - 2 * m) / n, (bh - 2 * m) / n)
    except Exception:
        pass
    _INNER_CACHE[ch] = box
    return box


def balance_box(ink, rect, W, H, shrink=1.0):
    """Typographic placement: shrink the maximal empty rectangle a little and
    slide it (still ink-free) to where the clearances on all four sides — to
    ink where there is ink, to the em edge where there is not — come out even.
    The contents settle into the hollow instead of floating in its corner."""
    x0, y0, w0, h0 = rect
    bw, bh = max(1, int(w0 * shrink)), max(1, int(h0 * shrink))
    n = None  # unused; grid is W x H
    # prefix sums for O(1) emptiness tests
    P = [[0] * (W + 1) for _ in range(H + 1)]
    for j in range(H):
        row = P[j + 1]; prev = P[j]; irow = ink[j]
        for i in range(W):
            row[i + 1] = row[i] + prev[i + 1] - prev[i] + (1 if irow[i] else 0)

    def inksum(x, y, w, h):
        return P[y + h][x + w] - P[y][x + w] - P[y + h][x] + P[y][x]

    def clearance(x, y, w, h, side):
        c = 0
        if side == 'top':
            for j in range(y - 1, -1, -1):
                if inksum(x, j, w, 1): break
                c += 1
        elif side == 'bottom':
            for j in range(y + h, H):
                if inksum(x, j, w, 1): break
                c += 1
        elif side == 'left':
            for i in range(x - 1, -1, -1):
                if inksum(i, y, 1, h): break
                c += 1
        else:
            for i in range(x + w, W):
                if inksum(i, y, 1, h): break
                c += 1
        return c

    best = None
    for by in range(0, H - bh + 1):
        for bx in range(0, W - bw + 1):
            if inksum(bx, by, bw, bh):
                continue
            cs = [clearance(bx, by, bw, bh, s) for s in ('top', 'bottom', 'left', 'right')]
            # a low centre of gravity: the bottom sits tight, the top breathes.
            # clearances are normalised by per-side targets before being evened out.
            tgt = (1.0, 0.45, 0.7, 1.0)
            ns = [c / t for c, t in zip(cs, tgt)]
            mean = sum(ns) / 4
            cost = sum((c - mean) ** 2 for c in ns)
            key = (cost, -by, bx)          # ties: sink, then lean left
            if best is None or key < best[0]:
                best = (key, (bx, by, bw, bh))
    return best[1] if best else rect


DEBUG_BOXES = False


def _box(out, x, y, w, h, color):
    out.append(f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" '
               f'fill="none" stroke="{color}" stroke-width="1.5"/>')


def draw_hen(node, x, y, w, h, out, axis='h'):
    """Draw a single glyph (leaf, or mirrored leaf) centred in its box at the box's full extent across the
    split (height for a 偏 in a ⿰ half, width for a crown in a ⿱ half): its own size along the split
    (氵 stays narrow), compressed along the split only if its ink would not fit, never stretched."""
    g = single_glyph(node)
    ch = chr(g.kids)
    ah, av = ink_fraction(ch, 'h'), ink_fraction(ch, 'v')
    cx, cy = ink_centre(ch)
    if axis == 'h':
        fs = 0.86 * h
        natural = ah * fs / 0.86 * 1.08
        sw = min(HEN * w, natural); sx, sy = min(1.0, sw / max(natural, 1e-9)), 1.0
    else:
        fs = 0.86 * w
        natural = av * fs / 0.86 * 1.08
        sh = min(HEN * h, natural); sx, sy = 1.0, min(1.0, sh / max(natural, 1e-9))
    out.append(f'<g transform="translate({x + w/2 - (cx - 0.5) * fs / 0.86 * sx:.2f},{y + h/2 - (cy - 0.5) * fs / 0.86 * sy:.2f}) scale({sx:.3f},{sy:.3f})">')
    if node.op == 'deref':
        out.append('<g transform="scale(-1,1)">')
    out.append(nushu_path(ch, fs) if is_nushu(ch) else
               f'<text font-size="{fs:.2f}" text-anchor="middle" dominant-baseline="central">{esc(ch)}</text>')
    if node.op == 'deref':
        out.append('</g>')
    out.append('</g>')
    LEAF_LOG.append((ch, w, h, x, y))

def render(node, x, y, w, h, out, fill=False):
    if w <= 0 or h <= 0:
        return
    if DEBUG_BOXES:
        _box(out, x, y, w, h, '#d00' if node.op == 'leaf' else '#09c' if fill else '#bbb')
    NODE_LOG[id(node)] = (w, h)
    op = node.op
    if op == 'leaf':
        ch = esc(chr(node.kids))
        # Two separate knobs, not one: (1) SIZE — scale the glyph uniformly (no
        # distortion) until its ink is inscribed in the box; a huge 一 in a thin
        # strip is a full-width bar with zero warp. (2) SHAPE — then stretch
        # anisotropically to finish filling the box, capped at 1:3, the limit
        # past which a character stops being itself.
        ah = ink_fraction(chr(node.kids), 'h') if fill else 1.0
        av = ink_fraction(chr(node.kids), 'v') if fill else 1.0
        if ah >= 1.0 and av >= 1.0:              # uniform em (grid cells; or no font metrics)
            fs = min(w, h) * 0.86
            sx = min(w / max(h, 1e-9), STRETCH) if w > h else 1.0
            sy = min(h / max(w, 1e-9), STRETCH) if h > w else 1.0
            dx = dy = 0.0
        else:
            fs = min(0.86 * 0.86 * w / max(ah, 1e-9),
                     0.86 * 0.86 * h / max(av, 1e-9))
            iw, ih = ah * fs / 0.86, av * fs / 0.86
            sx = min(STRETCH, 0.86 * w / max(iw, 1e-9))
            sy = min(STRETCH, 0.86 * h / max(ih, 1e-9))
            # a fitted glyph is placed by the centre of its ink, not of its em:
            # 宀 lives in the upper half of its em and would otherwise ride out of its strip
            cx, cy = ink_centre(chr(node.kids))
            dx, dy = (cx - 0.5) * fs / 0.86 * sx, (cy - 0.5) * fs / 0.86 * sy
            if min(ah, av) <= LINE:              # a bare line (一, 丨): stretched along itself only, never thickened, centred in its strip
                if av <= LINE: sy = 1.0
                if ah <= LINE: sx = 1.0
                dx = dy = 0.0
        LEAF_LOG.append((ch, w, h, x, y))
        out.append(
            f'<g transform="translate({x + w/2 - dx:.2f},{y + h/2 - dy:.2f}) scale({sx:.3f},{sy:.3f})">'
            + (nushu_path(ch, fs) if is_nushu(ch) else
               f'<text font-size="{fs:.2f}" text-anchor="middle" '
               f'dominant-baseline="central">{ch}</text>')
            + '</g>')
        return
    k = node.kids
    if op in LR:         # left | right halves
        g0, g1 = single_glyph(k[0]), single_glyph(k[1])
        if (g0 is None) != (g1 is None):
            # the halves stay halves (⿰ must not look like a ⿷ strip); but a lone glyph beside an
            # expression is a 偏 or 旁: drawn at the box's height, its own width (compressed if it must
            # fit), never stretched vertically — 氵 keeps its shape, 木 is a 木偏
            gi = 0 if g0 is not None else 1
            draw_hen(k[gi], x + gi * w/2, y, w/2, h, out)
            render(k[1 - gi], x + (1 - gi) * w/2, y, w/2, h, out)
            return
        render(k[0], x,       y, w/2, h, out)
        render(k[1], x + w/2, y, w/2, h, out)
    elif op in BALANCED: # top / bottom halves
        g0, g1 = single_glyph(k[0]), single_glyph(k[1])
        if (g0 is None) != (g1 is None):
            gi = 0 if g0 is not None else 1          # a crown or a foot: at the box's width, never stretched sideways
            draw_hen(k[gi], x, y + gi * h/2, w, h/2, out, axis='v')
            render(k[1 - gi], x, y + (1 - gi) * h/2, w, h/2, out)
            return
        render(k[0], x, y,       w, h/2, out)
        render(k[1], x, y + h/2, w, h/2, out)
    elif op == 'col3':  # ⿲
        render(k[0], x,         y, w/3, h, out)
        render(k[1], x + w/3,   y, w/3, h, out)
        render(k[2], x + 2*w/3, y, w/3, h, out)
    elif op == 'row3':  # ⿳
        render(k[0], x, y,         w, h/3, out)
        render(k[1], x, y + h/3,   w, h/3, out)
        render(k[2], x, y + 2*h/3, w, h/3, out)
    elif op == 'jump':   # ⿿  rotate 180 (rare)
        out.append(f'<g transform="rotate(180,{x + w/2:.2f},{y + h/2:.2f})">')
        render(k[0], x, y, w, h, out)
        out.append('</g>')
    elif op == 'deref':  # ⿾  mirror horizontally (frequent; least disruptive)
        out.append(f'<g transform="translate({2*x + w:.2f},0) scale(-1,1)">')
        render(k[0], x, y, w, h, out, fill=fill)
        out.append('</g>')
    elif op in SUPERSCRIPT_OPS:
        # main = child1 fills the box; small = child0 in the direction corner
        si = SMALL_CHILD[op]
        (sx, sy, sw, sh), (mx, my, mw, mh) = split_boxes(x, y, w, h, CORNER[op], k[si], k[1 - si])
        if CORNER[op] == 'enclose' and k[si].op != 'leaf':
            # a composed wrapper has no glyph to enclose with: it takes the lower-left corner cell
            (sx, sy, sw, sh), (mx, my, mw, mh) = split_boxes(x, y, w, h, 'lowerleft', k[si], k[1 - si])
        elif CORNER[op] == 'enclose' and k[si].op == 'leaf':
            fx, fy, fw, fh = inner_box(chr(k[si].kids))          # from the wrapper's ink
            if fw * fh >= MIN_HOLLOW:
                mx, my, mw, mh = x + fx * w, y + fy * h, fw * w, fh * h
            else:
                # the wrapper concedes too little to enclose anything: demote
                # it to a small lower-left radical and give the rest away.
                (sx, sy, sw, sh), (mx, my, mw, mh) = split_boxes(x, y, w, h, 'lowerleft', k[si], k[1 - si])
        render(k[si], sx, sy, sw, sh, out, fill=(CORNER[op] != 'enclose'))  # strips fill; a wrapper stays at natural em
        main = k[1 - si]
        # the main child of a strip op, when it is a single glyph (mirrored or not), is
        # fitted to its ink like the strip, so a roof sits on its body instead of over a gap
        main_leaf = main.op == 'leaf' or (main.op == 'deref' and main.kids[0].op == 'leaf')
        render(main, mx, my, mw, mh, out, fill=(main_leaf and CORNER[op] != 'enclose'))
    else:
        # unknown -> just stack children
        for c in k:
            render(c, x, y, w, h, out)


def render_forest_svg(forest, size=1000, col=None):
    """A forest is set as classical text: top to bottom, right to left.
    col = characters per column (default: enough for a roughly square page)."""
    n = len(forest)
    col = col or max(1, math.ceil(math.sqrt(n)))
    ncols = max(1, math.ceil(n / col))
    cw, ch = size / ncols, size / col
    out = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}" '
        # a serif (Mincho/Song) face is part of the design: the serifs are what
        # make a mirrored 一 readable as mirrored — deref (⿾) depends on them.
        f'font-family="Songti SC, Noto Serif CJK JP, Source Han Serif, Hiragino Mincho ProN, serif">',
        f'<rect width="{size}" height="{size}" fill="white"/>',
    ]
    for i, tree in enumerate(forest):
        c, r = i // col, i % col
        render(tree, (ncols - 1 - c) * cw, r * ch, cw, ch, out)
    out.append('</svg>')
    return '\n'.join(out)


def render_program(text, size=1000, col=None):
    return render_forest_svg(parse_forest(text), size, col)


if __name__ == '__main__':
    if '--boxes' in sys.argv:
        sys.argv.remove('--boxes')
        DEBUG_BOXES = True
    col = None
    for a in list(sys.argv):
        if a.startswith('--col='):
            col = int(a.split('=')[1]); sys.argv.remove(a)
    if len(sys.argv) >= 3:
        prog, path = sys.argv[1], sys.argv[2]
        with open(path, 'w', encoding='utf-8') as f:
            f.write(render_program(prog, col=col))
        print(f'wrote {path}')
    else:
        # demo: render the H program and a bigger one
        for name, prog in [
            ('H', '⿸一⿰⿾八⿾九'),
            ('quine-ish', '⿺木⿸森⿰⿾八⿾九⿷林木'),
        ]:
            path = f'/tmp/{name}.svg'
            with open(path, 'w', encoding='utf-8') as f:
                f.write(render_program(prog))
            print(f'{name}: {prog}  ->  {path}')
