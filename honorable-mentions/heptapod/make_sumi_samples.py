#!/usr/bin/env python3
import os
import sys
import time
from convert import signature
from fabric import Fabric
from ink import decorate, dry_brush, to_ring, wash
from layout import build
from make_samples import SAMPLES
from pngio import read_png, write_png
CONFIG = {'add': dict(inner=2.0, margin=280, splashes=105, flat=False, candidates=((1, 'brush', 4, 'colored_mixed', 'bold_angular'),)), 'hello': dict(inner=0.45, margin=160, splashes=105, flat=False, candidates=((1, 'brush', 4, 'colored_mixed', 'bold_angular'),)), 'truth': dict(inner=1.6, margin=240, splashes=105, flat=False, candidates=tuple(((1, 'brush', seed, 'colored_mixed', 'bold_angular') for seed in range(4, 9)))), 'future': dict(inner=1.8, margin=240, splashes=105, flat=False, candidates=tuple(((1, 'brush', seed, 'colored_mixed', 'bold_angular') for seed in range(4, 9)))), 'mul': dict(inner=None, margin=0, splashes=0, flat=True, candidates=((2, 'hand', 4, 'plain', 'plain'),)), 'fizzbuzz': dict(inner=1.15, margin=100, splashes=0, flat=False, graph=('build/flat/fizzbuzz.png', 'samples/graph/fizzbuzz.png', 'samples/fizzbuzz.png'), candidates=())}

def make_one(name):
    config = CONFIG[name]
    started = time.time()
    if config.get('graph'):
        source = next((path for path in config['graph'] if os.path.exists(path)), None)
        if source is None:
            raise SystemExit(f'{name}: graph form is missing; first run python3 make_samples.py {name}')
        img = read_png(source)
        if signature(Fabric.from_image(img)) != signature(Fabric.from_image(read_png(os.path.join('samples', name + '.png')))):
            raise SystemExit(f'{name}: graph form differs from the current sample')
        want = signature(Fabric.from_image(img))
        out = img if config['flat'] else to_ring(img, inner=config['inner'], fill=0.96, margin=config['margin'], angle=180, seed=4)
        if signature(Fabric.from_image(out)) != want:
            raise SystemExit(f'{name}: wrapping changed the contact structure or word order')
        path = os.path.join('build', 'sumi', name + '.png')
        write_png(path, out)
        print(f'{path}: tier 3 (circular graph form), {out.shape[1]}×{out.shape[0]}, {time.time() - started:.1f} seconds (same structure and reading)', flush=True)
        return
    failure = None
    for level, style, seed, gate_profile, joint_profile in config['candidates']:
        try:
            lay, flat, fab = build(SAMPLES[name](), spacing=5 if level == 3 else 6, style=style, seed=seed, tile=config.get('tile', 36), hand_profile='hybrid', pressure_profile=config.get('pressure', 'auto'), joint_profile=joint_profile, bow=1.5, curve_mode='bezier', gate_profile=gate_profile)
            break
        except SystemExit as error:
            failure = error
            print(f'{name}: tier {level} seed={seed}, gate={gate_profile}, joint={joint_profile} rejected by contact verification', flush=True)
    else:
        raise SystemExit(f'{name}: {len(config['candidates'])} candidates produced no valid drawing')
    want = signature(fab)
    if config['flat']:
        out = flat
        placed = 0
    else:
        out = to_ring(flat, inner=config['inner'], angle=180, seed=seed, margin=config['margin'])
        if signature(Fabric.from_image(out)) != want:
            raise SystemExit(f'{name}: wrapping changed the contact structure or word order')
        out = decorate(out, seed=11, splashes=config['splashes'], spikes=0, tufts=False, band_weights=(0.58, 0.42, 0.0), radial_decay=5.0)
        if signature(Fabric.from_image(out)) != want:
            raise SystemExit(f'{name}: splashes changed the contact structure or word order')
        placed = decorate.stats['placed']
    if config.get('finish'):
        out = dry_brush(out, seed=seed, margin=5, pitch=17.0, share=0.16)
        if signature(Fabric.from_image(out)) != want:
            raise SystemExit(f'{name}: dry-brush finish changed the contact structure or word order')
        out = wash(out, seed=seed, depth=0.06)
        if signature(Fabric.from_image(out)) != want:
            raise SystemExit(f'{name}: pale wash changed the contact structure or word order')
    path = os.path.join('build', 'sumi', name + '.png')
    write_png(path, out)
    print(f'{path}: tier {level}, seed={seed}, gate={gate_profile}, joint={joint_profile}, {out.shape[1]}×{out.shape[0]}, Bezier segments {lay.bezier_segments}/{lay.bezier_branches}, splash drops {placed}, {time.time() - started:.1f} seconds (same structure and reading)', flush=True)

def main():
    names = sys.argv[1:] or list(CONFIG)
    unknown = [name for name in names if name not in CONFIG]
    if unknown:
        raise SystemExit('No entry drawing configuration for: ' + ' '.join(unknown))
    os.makedirs(os.path.join('build', 'sumi'), exist_ok=True)
    for name in names:
        make_one(name)
if __name__ == '__main__':
    main()
