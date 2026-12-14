#!/usr/bin/env python3
import argparse
import sys
from fabric import Fabric, fingerprint
from heptapod import load, reading_plan
from ink import bleed, decorate, dry_brush, magnify, to_ring, wash, wobble
from layout import Netlist, build
from pngio import write_png

def signature(fab):
    deg = {}
    for i, j in fab.arms:
        deg[i] = deg.get(i, 0) + 1
        deg[j] = deg.get(j, 0) + 1
    for _, c, _ in fab.bits:
        deg[c] = deg.get(c, 0) + 1
    plan = reading_plan(fab)
    ordered = plan.content_bits + [plan.punctuation_bits]
    words = [[(fab.laws[fab.bits[i][1]], deg[fab.bits[i][1]]) for i in w] for w in ordered]
    return (fingerprint(fab), words)
HAND = dict(tile=36, aspect=None)
BRUSH = dict(tile=36, aspect=None)

def to_flat(fab, style='circuit', seed=0, tile=None, warp=None, aspect=None):
    nl = Netlist.from_fabric(fab)
    lay, img, _ = build(nl, style=style, seed=seed, tile=tile, warp=warp, aspect=aspect)
    if style == 'brush':
        img = dry_brush(img, seed, dirs=lay.dirmap)
    return img

def make_ring(img, args, attempt=0):
    scale = args.scale
    src = magnify(img, scale) if scale > 1 else img
    shrink = 0.6 ** attempt
    brushy = args.style == 'brush'
    margin = 24
    out = to_ring(src, args.inner, args.fill, margin=margin, angle=args.angle, wave=args.wave, seed=args.seed, twist=args.twist)
    if not args.plain:
        if brushy:
            out = wash(out, args.seed, depth=0.1)
        elif args.style == 'circuit':
            out = decorate(out, args.seed, args.splashes, args.spikes)
    if not brushy and args.wobble > 0:
        out = wobble(out, args.wobble * shrink, args.seed)
    if args.bleed:
        out = bleed(out, args.seed)
    return out

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('src')
    ap.add_argument('dst')
    ap.add_argument('--as', dest='kind', choices=('flat', 'ring'), required=True)
    ap.add_argument('--keep', action='store_true', help='Use src without redrawing it (wrap the graph directly)')
    ap.add_argument('--inner', type=float, default=1.15, help='Scale at the inner edge of the ring')
    ap.add_argument('--fill', type=float, default=0.96, help='Fraction of the circle to use; the rest is the seam')
    ap.add_argument('--angle', type=float, default=0.0, help='Seam angle in degrees, clockwise from 12 o’clock; rotates the whole ring')
    ap.add_argument('--scale', type=int, default=1, help='Integer scale factor')
    ap.add_argument('--wobble', type=float, default=0.0, help='Wobble amplitude in pixels; circuit style warps rendered pixels (up to 3)')
    ap.add_argument('--splashes', type=int, default=400, help='Number of splash clusters added to a circuit ring')
    ap.add_argument('--spikes', type=int, default=60)
    ap.add_argument('--seed', type=int, default=0)
    ap.add_argument('--plain', action='store_true', help='Do not add decoration')
    ap.add_argument('--style', choices=('circuit', 'hand', 'brush'), default='circuit', help="Drawing style: 'circuit' uses straight lines, 'hand' uses thin freehand lines, and 'brush' adds brush effects to hand")
    ap.add_argument('--wave', type=float, default=0.0, help='Radial wave amplitude as a fraction of band height')
    ap.add_argument('--twist', type=float, default=0.0, help='Clockwise inner-edge twist in degrees; the outer edge stays fixed')
    ap.add_argument('--bleed', action='store_true', help='Add gray bleeding around black; outside the semantic palette')
    args = ap.parse_args()
    fab = load(args.src)
    plan = reading_plan(fab)
    words = [len(w) for w in plan.content_bits + [plan.punctuation_bits]]
    if args.kind == 'flat':
        cfg = BRUSH if args.style == 'brush' else HAND if args.style == 'hand' else None
        out = to_flat(fab, args.style, args.seed, cfg['tile'] if cfg else None)
        got_plan = reading_plan(Fabric.from_image(out))
        if [len(w) for w in got_plan.content_bits + [got_plan.punctuation_bits]] != words:
            sys.exit('Words in the redrawn graph differ from the source')
    else:
        if args.keep:
            base = load_image(args.src)
        elif args.style in ('hand', 'brush'):
            cfg = BRUSH if args.style == 'brush' else HAND
            base = to_flat(fab, args.style, args.seed, cfg['tile'], aspect=cfg['aspect'])
        else:
            base = to_flat(fab, seed=args.seed)
        want = signature(Fabric.from_image(base))
        if want[1] and [len(w) for w in want[1]] != words:
            sys.exit('Words in the redrawn graph differ from the source')
        out = None
        for attempt in range(4):
            cand = make_ring(base, args, attempt)
            got = signature(Fabric.from_image(cand))
            if got == want:
                out = cand
                break
            fw, ww = want
            fg, wg = got
            print(f'Contacts changed (attempt {attempt + 1}): nets {fw[0]}→{fg[0]}, laws {len(fw[1])}→{len(fg[1])}, words {[len(x) for x in ww]}→{[len(x) for x in wg]}, same reading {ww == wg}; retrying with less distortion', file=sys.stderr)
        if out is None:
            sys.exit('Could not form a ring')
    write_png(args.dst, out)
    print(f'{args.dst}: {out.shape[1]}×{out.shape[0]} (same structure and reading as the source)')

def load_image(path):
    from pngio import read_png
    if not path.lower().endswith('.png'):
        sys.exit('--keep can only be used with PNG input')
    return read_png(path)
if __name__ == '__main__':
    main()
