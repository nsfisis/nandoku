#!/usr/bin/env python3
"""Generate the quine (eval-rooted, wrapped in 廴) and verify with interp.py.

  S = ⿺ 廴 A                       eval(廴, A): run the tree at address A, result → mem[廴]
  A = ⿱ ⿵⿾八彙 ⿶一 ⿼彡 T        = (彙+8) + quote(彡,T)÷一 = 彡   (quote runs first)
  T = ⿰ body D                     body runs once per eval; D is a pure tree (data)
  body = ⿷ ⿵彡X ⿾丂               branch(X−彡, 0) keeps IP at 0 → S re-runs; returns 0 → mem[廴]=0
  X = mov(彉+p, e−K)                p (cell 彠 = 彡−1) counts up, folded into X's dest; e = mem[彾+p]
  D = 16 leaves, column-major 4×4: the 11 header chars as chr(h+K), then the
      five unread leaves 自水到渠成 (below the sentinel; never read)
Only the 11-char header is encoded; body is copied verbatim by the quote (code is data).
Decoded cells land just below 彡: header chars positive, scaffold cells negative (silent).
Sentinel = last header leaf (彡+K): X == 彡 stops the loop and overwrites the counter cell.
K = 16000 (千×(八+八)): > 0x2FFF so scaffold cells go negative, 廴+K stays a kanji, and the
encoded operators land on さんずい kanji (湱湵湶湺湼湾 — ⿾ becomes 湾).
"""
import sys
from asm import *
from asm import _BR, _QUOTE, _EVAL, _ADD, _MUL

KVAL = 16000
Kexpr = mul(deref('千'), add(deref('八'), deref('八')))   # (−1000)(−16) = 16000  (> 0x2FFF: op cells decode negative)

def grid(leaves, ops=_ADD + _MUL, depth=0):
    if len(leaves) == 1:
        return leaves[0]
    h = (len(leaves) + 1) // 2
    op = ops[depth % len(ops)]
    return op + grid(leaves[:h], ops, depth + 1) + grid(leaves[h:], ops, depth + 1)

def colmajor(leaves):
    """16 leaves -> 4 equal columns, column-major: ⿰⿰(c1)(c2)⿰(c3)(c4), col = ⿱⿱ab⿱cd.
    Leaf order runs down each column, columns left to right — so the last four
    leaves stand as the rightmost column, read top to bottom (a colophon line)."""
    assert len(leaves) == 16
    col = lambda a, b, c, d: _ADD + _ADD + a + b + _ADD + c + d
    cs = [col(*leaves[i:i+4]) for i in range(0, 16, 4)]
    return _MUL + _MUL + cs[0] + cs[1] + _MUL + cs[2] + cs[3]

def header(R, U, W):
    """A = ⿱ (W−8 の彙+8) ⿶一 ⿼W T"""
    A = add(sub(deref('八'), chr(ord(W) - 8)), div('一', _QUOTE + W))
    return _EVAL + R + A

def body(V, U1, W):
    C = chr(ord(W) - 1)
    p_new = mov(C, sub(deref('一'), deref(C)))                      # p += 1 (inside dest)
    X = mov(add(V, p_new), sub(Kexpr, deref(add(U1, deref(C)))))    # mem[V+p] ← e − K
    cond = sub(W, X)                                                # X − W  (< 0 while X < W)
    return branch(cond, deref('丂'))

def build(R='廴', W='彡', pad='自水到渠成', shape=colmajor):
    w = ord(W)
    U = chr(w - 2)
    H = header(R, U, W)
    m = len(H)
    for c in H[:-1]:
        assert not (0x4E00 <= ord(c) < 0x10000) or ord(c) < w, f"header kanji {c} must be < W"
    probe = shape(['x'] * m + ['y'] * len(pad))
    q = probe.rindex('x')                       # sentinel offset inside D
    # T = ⿰ body D ; D starts at W + 1 + len(body). Body length is independent of V/U1 (single chars).
    blen = len(body('x', 'x', W))
    offD = 1 + blen
    U1 = chr(w + offD - 1)                      # src_k = U1 + k  (k = 1 .. ) → D[0] at k=1
    V = chr(w - q - 2)                          # dest_k = V + k ; sentinel (k=q+1) → W−1
    D = shape([chr(ord(c) + KVAL) for c in H] + list(pad))
    T = _MUL + body(V, U1, W) + D
    assert len(body(V, U1, W)) == blen
    return H + T

if __name__ == '__main__':
    import argparse, interp
    ap = argparse.ArgumentParser()
    ap.add_argument('-r', default='廴'); ap.add_argument('-w', default='彡')
    ap.add_argument('-p', '--pad', default='自水到渠成')
    a = ap.parse_args()
    S = build(a.r, a.w, a.pad)
    out = interp.run(S)
    sys.stdout.write(S)
    print("QUINE OK" if out == S else f"MISMATCH\n{out!r}", f"len={len(S)}", file=sys.stderr)
