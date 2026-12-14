#!/usr/bin/env python3
import os
import sys
import time
from fabric import Fabric, fingerprint
from ink import decorate, to_ring
from layout import Netlist, build
from pngio import write_png

def bits_msb(nl, k):
    lo = nl.nets(k)
    return (list(reversed(lo)), lo)

def const_word(nl, value, k=7):
    return [nl.const1() if value >> i & 1 else nl.const0() for i in reversed(range(k))]

def punctuate(nl):
    nl.word([nl.const0()])

def sample_add():
    nl = Netlist()
    a, alo = bits_msb(nl, 4)
    b, blo = bits_msb(nl, 4)
    s, carry = nl.ADD(alo, blo)
    nl.word(a)
    nl.word(b)
    nl.word([carry] + list(reversed(s)))
    punctuate(nl)
    return nl

def sample_mul():
    nl = Netlist()
    a, alo = bits_msb(nl, 4)
    b, blo = bits_msb(nl, 4)
    pp = [[nl.AND(alo[i], blo[j]) for j in range(4)] for i in range(4)]
    acc = [None] * 8
    for j in range(4):
        acc[j] = pp[0][j]
    for i in range(1, 4):
        c = None
        for j in range(4):
            p = i + j
            if acc[p] is None:
                if c is None:
                    acc[p] = pp[i][j]
                else:
                    acc[p], c = nl.HALF(pp[i][j], c)
            elif c is None:
                acc[p], c = nl.HALF(acc[p], pp[i][j])
            else:
                acc[p], c = nl.FULL(acc[p], pp[i][j], c)
        acc[i + 4] = c
    nl.word(a)
    nl.word(b)
    nl.word(list(reversed(acc)))
    punctuate(nl)
    return nl

def sample_hello():
    nl = Netlist()
    for ch in 'Hello, World!':
        nl.word(const_word(nl, ord(ch)))
    nl.word(const_word(nl, 0))
    return nl

def sample_truth():
    nl = Netlist()
    c, clo = bits_msb(nl, 7)
    out = [nl.AND(clo[i], clo[0]) if i else clo[0] for i in range(7)]
    nl.word(c)
    nl.word(list(reversed(out)))
    punctuate(nl)
    return nl

def sample_fizzbuzz():
    nl = Netlist()
    n, nlo = bits_msb(nl, 4)
    n3, n2, n1, n0 = n
    e31 = nl.XOR(n3, n1)
    e20 = nl.XOR(n2, n0)
    a1 = nl.AND(n3, n1)
    b1 = nl.AND(n2, n0)
    m3 = nl.AND(nl.AND(nl.NOT(nl.XOR(e31, e20)), nl.NOT(nl.XOR(a1, b1))), nl.OR(n3, n1))
    m5 = nl.AND(nl.AND(nl.NOT(e31), nl.NOT(e20)), nl.OR(n3, n2))
    either = nl.OR(m3, m5)
    both = nl.AND(m3, m5)
    tens = nl.AND(n3, nl.OR(n2, n1))
    inv_m3, inv_m5, inv_tens = (nl.NOT(m3), nl.NOT(m5), nl.NOT(tens))

    def dup(x):
        return nl.NOT(nl.NOT(x))

    def cbits(ch):
        return [ord(ch) >> i & 1 for i in reversed(range(7))]

    def mux_const(a, bit, s, ns):
        if isinstance(a, bool):
            if a == bool(bit):
                return a
            return s if bit else ns
        return nl.OR(a, s) if bit else nl.AND(a, ns)

    def materialize(v):
        return (nl.const1() if v else nl.const0()) if isinstance(v, bool) else v
    either_c = {2: dup(either), 3: dup(either)}
    both_c = {j: dup(both) for j in (4, 5, 6, 7)}
    digit = [None, None, None, n3, n2, n1, n0]
    digit10 = [None, None, None, None, nl.AND(n2, n1), nl.NOT(n1), n0]

    class Sel:

        def __init__(self):
            self.made = {}

        def get(self, key):
            if key not in self.made:
                self.made[key] = dup({'s3': m3, 's5': m5, 'st': tens, 'ns3': inv_m3, 'ns5': inv_m5, 'nst': inv_tens}[key])
            return self.made[key]

    class Lazy:

        def __init__(self, sel, key):
            self.sel, self.key = (sel, key)

    def mux_lazy(a, bit, sel, s, ns):
        if isinstance(a, bool):
            if a == bool(bit):
                return a
            return sel.get(s) if bit else sel.get(ns)
        return nl.OR(a, sel.get(s)) if bit else nl.AND(a, sel.get(ns))
    words = []
    for j in range(8):
        word = []
        if j in (0, 1):
            sel = {0: Sel(), 1: Sel()}
        for i in range(7):
            f, b, z, u, i_ = (cbits('F')[i], cbits('B')[i], cbits('z')[i], cbits('u')[i], cbits('i')[i])
            d0 = bool(cbits('0')[i])
            if j == 0:
                g = sel[i // 4]
                v = digit[i] if digit[i] is not None else d0
                v = mux_lazy(v, cbits('1')[i], g, 'st', 'nst')
                v = mux_lazy(v, b, g, 's5', 'ns5')
                v = mux_lazy(v, f, g, 's3', 'ns3')
            elif j == 1:
                g = sel[i // 4]
                base = digit10[i] if digit10[i] is not None else d0
                if base is True:
                    v = g.get('st')
                elif base is False:
                    v = False
                else:
                    v = nl.AND(base, g.get('st'))
                v = mux_lazy(v, u, g, 's5', 'ns5')
                v = mux_lazy(v, i_, g, 's3', 'ns3')
            elif j in (2, 3):
                v = either_c[j] if z else False
            else:
                bit = cbits('Buzz'[j - 4])[i]
                v = both_c[j] if bit else False
            word.append(materialize(v))
        words.append(word)
    nl.word(n)
    for word in words:
        nl.word(word)
    punctuate(nl)
    nl.limit_fanout(6)
    return nl

def sample_future():
    nl = Netlist()
    s = nl.nets(4)
    nl.word(list(reversed(s)))
    for _ in range(7):
        s = [nl.XOR(s[3], s[2]), s[0], s[1], s[2]]
        nl.word(list(reversed(s)))
    punctuate(nl)
    return nl
INNER = {'hello': 0.45}
INNER_DEFAULT = 1.15
FLAT = {'mul', 'fizzbuzz'}
SAMPLES = {'add': sample_add, 'mul': sample_mul, 'hello': sample_hello, 'truth': sample_truth, 'fizzbuzz': sample_fizzbuzz, 'future': sample_future}

def main():
    names = sys.argv[1:] or list(SAMPLES)
    os.makedirs('build/flat', exist_ok=True)
    for name in names:
        t = time.time()
        nl = SAMPLES[name]()
        lay, img, fab = build(nl)
        write_png(f'build/flat/{name}.png', img)
        print(f'{name}: gates {len(nl.gates)} nets {nl.nnet} -> tiles {lay.rows}×{lay.cols} crossings {lay.crossings} cells {len(fab.laws)} image {img.shape[1]}×{img.shape[0]} {time.time() - t:.1f} seconds', flush=True)
        if name in FLAT:
            write_png(f'samples/{name}.png', img)
            print(f'  samples/{name}.png: kept flat', flush=True)
            continue
        t = time.time()
        want = fingerprint(fab)
        ring = decorate(to_ring(img, INNER.get(name, INNER_DEFAULT)), seed=sum(map(ord, name)))
        got = fingerprint(Fabric.from_image(ring))
        if got != want:
            sys.exit(f'{name}: contacts changed while wrapping the ring')
        path = f'samples/{name}.png'
        write_png(path, ring)
        print(f'  {path}: {ring.shape[1]}×{ring.shape[0]} (fingerprint verified) {time.time() - t:.1f} seconds', flush=True)
if __name__ == '__main__':
    main()
