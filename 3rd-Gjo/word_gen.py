#!/usr/bin/env python3
"""Generate the quatrain quine: a 五言絶句 — four lines of five characters.

Twenty top-level trees, each a fully conformant Ideographic Description
Sequence (<= 15 code points, ideograph runs <= 3):

  line 1-2:  Q1..Q10       ⿼ Xi ⿳⿲lll⿲lll⿲lll   (9 leaves per block)
  line 3:    I1 I2 I3 I4 L1a
  line 4:    L1b L1c L2b L2c L2d

The ten quotes copy the machine's 90 characters (shifted by K) into memory,
each block at the address its second code point names. Loop 1 decodes them
stride-1 (scaffold cells come out negative and stay silent); loop 2 rebuilds
the two-cell seams (⿼ Xi) arithmetically, recovering ⿼ from an already
decoded ⿾ cell minus two. The machine text is exactly 90 = 9 x 10 chars, so
the source has no padding at all; every register ends at zero or below.
"""
import sys
import unicodedata
from asm import *
from asm import _QUOTE, _ADD, _MUL, _SUB, _BR, _MOV, _D
import interp

K = 16000
NUMERALS = {}
for cp in range(0x4E00, 0x6180):
    try:
        v = unicodedata.numeric(chr(cp))
    except (ValueError, TypeError):
        continue
    if v == int(v) and 0 < v <= 10000:
        NUMERALS.setdefault(int(v), chr(cp))

P, O, KC, F = '丙', '乎', '己', '亏'   # p, o, -K, -15


def const_expr(target, maxlen=14):
    from heapq import heappush  # noqa
    best = {}
    for v, ch in NUMERALS.items():
        e = deref(ch)
        if -v not in best or len(e) < len(best[-v]):
            best[-v] = e
    for _ in range(4):
        items = sorted(best.items(), key=lambda kv: (len(kv[1]), abs(kv[0])))[:220]
        new = {}
        for v1, e1 in items:
            for v2, e2 in items:
                for v, e in ((v1 * v2, mul(e1, e2)), (v1 + v2, add(e1, e2)),
                             (v2 - v1, sub(e1, e2))):
                    if abs(v) > 10**7 or len(e) > maxlen:
                        continue
                    if v not in best or len(e) < len(best[v]):
                        new[v] = e
        for v, e in new.items():
            if v not in best or len(e) < len(best[v]):
                best[v] = e
        if target in best:
            break
    if target not in best:
        raise ValueError(f"no expression for {target}")
    return best[target]


def machine(Bq, k, cc):
    """Ten statements; the machine text must come to exactly 9*k chars."""
    R = 15 * k                              # exact fill: both counters start at -15k
    assert R == 150, R
    src0 = chr(Bq + R - 1)                  # src  = src0 + p
    dst0 = chr(Bq + 15 * k + R - 1)         # dest = dst0 + p
    edge = chr(Bq + 15 * k - 15)            # seams at edge + o
    CC = chr(cc)
    gp = add(edge, mov(O, sub(deref(F), deref(O))))     # 端 + (o += 15)
    return [
        mov(KC, const_expr(-K)),                            # I1
        mov(F, const_expr(-15)),                            # I2
        mov(P, mov(O, mul(deref('三'), mul(deref('五'), deref('什'))))),  # I34 p = o = -150
        mov(P, sub(deref('一'), deref(P))),                 # L1a p += 1
        mov(add(dst0, deref(P)), add(deref(KC), deref(add(src0, deref(P))))),  # L1b
        branch(deref(P), deref('二')),                      # L1c while p<0 -> -2
        mov(gp, add(deref('二'), deref(CC))),               # L2b seam = mem[CC]-2 = ⿼
        mov(sub(deref('一'), add(edge, deref(O))), sub(deref('二'), add(edge, deref(O)))),  # L2c
        branch(deref(O), deref('二')),                      # L2d while o<0 -> -2
        '川',                                               # a bare closing character
    ]


def block(l9):
    assert len(l9) == 9
    return (_QUOTE + '\0' + chr(0x2FF3) + chr(0x2FF2) + ''.join(l9[0:3])
            + chr(0x2FF2) + ''.join(l9[3:6]) + chr(0x2FF2) + ''.join(l9[6:9]))


LEAF_OFFS = [4, 5, 6, 8, 9, 10, 12, 13, 14]


def build(Bq=0x5400):
    # no register or numeral cell may sit inside the quote or decode regions
    used = {ord(c) for c in (P, O, KC, F)} | {ord(c) for c in NUMERALS.values()}
    assert not any(Bq <= cp < Bq + 300 for cp in used)
    k, cc = 10, Bq + 150
    for _ in range(30):
        stmts = machine(Bq, k, cc)
        for s in stmts:
            assert len(s) <= 16, (len(s), s)
        M = ''.join(stmts)
        assert len(M) % 9 == 0, f"machine is {len(M)} chars; needs a multiple of 9"
        k2 = len(M) // 9
        offs = [15 * (i // 9) + LEAF_OFFS[i % 9] for i in range(len(M))]
        cc2 = (Bq + 15 * k2) + offs[M.index(_D)]
        if (k2, cc2) == (k, cc):
            break
        k, cc = k2, cc2
    else:
        raise RuntimeError("no fixed point")
    leaves = [chr(ord(c) + K) for c in M]
    quotes = [block(leaves[9 * b:9 * b + 9]).replace('\0', chr(Bq + 15 * b + 2))
              for b in range(k)]
    return ''.join(quotes) + M


def check_ids(S):
    forest = interp.parse_forest(S)
    worst = max(len(t.span) for t in forest)
    run = best = 0
    for c in S:
        run = 0 if 0x2FF0 <= ord(c) <= 0x2FFF else run + 1
        best = max(best, run)
    return len(forest), worst, best


if __name__ == '__main__':
    S = build()
    out = interp.run(S)
    n, worst, run = check_ids(S)
    sys.stdout.write(S)
    print(f"{'QUINE OK' if out == S else 'MISMATCH'} len={len(S)} chars={n} "
          f"maxtree={worst} maxrun={run}", file=sys.stderr)
    if out != S:
        print(repr(out[:160]), file=sys.stderr)
