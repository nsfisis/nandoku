#!/usr/bin/env python3
import os
import subprocess
import sys
from fabric import Fabric
from convert import signature
from ink import dry_brush, to_ring, wash
from layout import build
from make_samples import SAMPLES
from pngio import write_png
VARIANTS = {'flat': ['--as', 'flat'], 'ring': ['--as', 'ring', '--keep'], 'spun': ['--as', 'ring', '--keep', '--angle', '137'], 'wobbly': ['--as', 'ring', '--keep', '--wobble', '3', '--seed', '5'], 'storm': ['--as', 'ring', '--keep', '--splashes', '1500', '--spikes', '250', '--seed', '9'], 'plain': ['--as', 'ring', '--keep', '--plain'], 'gap': ['--as', 'ring', '--keep', '--fill', '0.8', '--angle', '270'], 'hand': ['--as', 'ring', '--style', 'hand', '--seed', '4'], 'brush': ['--as', 'ring', '--style', 'brush', '--seed', '4']}
DEFAULT = ['add', 'future']
HAND_SEED = 4
HAND_INNER = {'add': 2.5}
HAND_ANGLE = {'add': 180}

def organic(name, style, dst):
    if name not in SAMPLES:
        return False
    lay, flat, fab = build(SAMPLES[name](), style=style, seed=HAND_SEED, tile=36)
    want = signature(fab)
    if style == 'brush':
        flat = dry_brush(flat, HAND_SEED, dirs=lay.dirmap)
        if signature(Fabric.from_image(flat)) != want:
            sys.exit(f'{name}_{style}: dry-brush effect changed contacts')
    out = to_ring(flat, inner=HAND_INNER.get(name, 1.15), angle=HAND_ANGLE.get(name, 0), seed=HAND_SEED)
    if style == 'brush':
        out = wash(out, HAND_SEED, depth=0.1)
    if signature(Fabric.from_image(out)) != want:
        sys.exit(f'{name}_{style}: contacts changed while wrapping the ring')
    write_png(dst, out)
    print(f'{dst}: {out.shape[1]}×{out.shape[0]} (same structure and reading as the source)')
    return True

def main():
    names = sys.argv[1:] or DEFAULT
    os.makedirs('samples/gallery', exist_ok=True)
    for name in names:
        for tag, opts in VARIANTS.items():
            src = f'samples/{name}.png' if tag in ('flat', 'hand', 'brush') else f'build/flat/{name}.png'
            dst = f'samples/gallery/{name}_{tag}.png'
            print(f'{dst} ...', flush=True)
            if tag in ('hand', 'brush') and organic(name, tag, dst):
                continue
            subprocess.run([sys.executable, 'convert.py', src, dst] + opts, check=True)
if __name__ == '__main__':
    main()
