#!/usr/bin/env python3
"""Quine relay across writing systems — one language, several scripts.

A program is one IDS tree whose leaves all lie in one window (342 code points wide) of a block.
Its output is the same tree with every leaf shifted by a constant into the next block's window;
after N runs the original returns.  Two schemes:

  scripts  康熙部首 → 契丹小字 → 女書 → 西夏文字 → 部首     (four blocks)
  wuxing   木 → 火 → 土 → 金 → 水 → 木                      (五行相生: five radical regions of the URO)

Machine (remarks.markdown, "The relay"):
  P  = ⿺ R ⿵ ⿾C2 ⿶ X ⿼ ⿾Cq T     mem[C2] = −Q (invisible), mem[Cq] = Q: the whole program is quoted at Q
  T  = ⿷ body (⿶ ε₂ D)            D = H + ε: the header verbatim at the tail (copies overlap by one cell)
  body = ⿷ cond ⿾V               cond < 0 while iterations remain
  per iteration i: page[i−2] ← f(copy_i[i − 1 − F]),  F = |H| + 1; iteration 0 is a dry run
  f(v) = v + flag(v)·Σ_j d_j·[t = t_j],   t = ε ÷ m       (flag = 1 for a leaf, 0 for an operator)
Every constant is a product (or a short sum of products) of differences of two leaves — in the
scripts scheme, differences that are real kanji when the two radicals are stacked (守 = ⿵⼧⼨ = 1).
"""
import sys, json, os, unicodedata
from functools import lru_cache
import interp
from asm import _D, _MUL, _ADD, _SUB, _DIV, _BR, _MOV, _QUOTE, _EVAL
from asm import _CH
_COL3, _ROW3 = _CH['col3'], _CH['row3']   # ⿲ three-way product, ⿳ three-way sum

CAP = 341            # widest leaf difference: the Radical blocks span U+2E80..2FD5
WINDOW = CAP + 1
ASSIGNED = lambda cp: unicodedata.category(chr(cp)) != 'Cn'
HERE = os.path.dirname(os.path.abspath(__file__))

# roles, as offsets from the window start (the scripts scheme: ⼀ ⼁ ⼂ ⼅ ⼇ ⼈ ⼧ ⺳ ⾺ ⻌)
ROLES_RADICAL = {'X': 0x80, 'Cq': 0x81, 'S': 0x82, 'V': 0x85, 'C2': 0x87, 'EPS2': 0x88, 'EPS': 0x80,
                 'Cv': 0xA7, 'Ct': 0x33, 'H2': 0x13A, 'R': 0x4C}
SCHEMES = {
    'scripts': {
        'order': ['kanji', 'khitan', 'nushu', 'tangut'],      # 漢字 → 契丹 → 女書 → 西夏 → 漢字: the false return comes last
        'blocks': {'kanji': (0x2E80, 0x2FD5), 'khitan': (0x18B00, 0x18CD5), 'nushu': (0x1B170, 0x1B2FB), 'tangut': (0x17000, 0x187F7)},
        'home_start': 0x2E80,                                 # the kanji window is the radical blocks themselves
        'fixed_starts': False, 'root': [], 'header': 'lid',
        'roles': ROLES_RADICAL, 'dict': 'stack_dict.json', 'prefix': 'relay_',
    },
    'wuxing': {
        'order': ['wood', 'fire', 'earth', 'metal', 'water'],  # 木生火 火生土 土生金 金生水 水生木
        'blocks': {'wood': (0x6728, 0x6B1F), 'fire': (0x706B, 0x7229), 'earth': (0x571F, 0x58EA),
                   'metal': (0x91D1, 0x9484), 'water': (0x6C34, 0x706A)},   # the URO is in radical order: each 部 is a run
        'home_start': None,
        'fixed_starts': {'wood': 0x6728, 'fire': 0x706B, 'earth': 0x571F, 'metal': 0x91D2, 'water': 0x6C35},
                                                              # every window starts at the radical's 偏 form: 木 火 土 釒 氵 are leaf 0
        'root': [('mul', 'HEN')],                             # P = ⿰ 木 (…): wrappers outside-in, each (operator, leaf role); harmless
        'header': 'strip',                                    # ⿶ (⿺ ⿾Cq ⿾Cq) (⿼ ⿾Cq T): quote first (⿶ evaluates its second child first), eval as the bottom strip
        'roles': {**ROLES_RADICAL, 'HEN': 0, 'TOP': 0, 'R': 0x4C, 'Cq': 0}, 'dict': None, 'prefix': 'wuxing_',   # Cq = the radical itself: 木 as the copy's address cell
    },
}
ORDER = BLOCKS = ROLES = HOME_START = PREFIX = ROOT = HEADER = None
FIXED_STARTS = False
DICT, VAL = [], {}            # value → the stacked kanji that reads as it (lowest school grade first)
VMAX = CAP

def use_scheme(name):
    global ORDER, BLOCKS, ROLES, HOME_START, PREFIX, DICT, VMAX, ROOT, FIXED_STARTS, HEADER
    sc = SCHEMES[name]
    ORDER, BLOCKS, ROLES, HOME_START, PREFIX = sc['order'], sc['blocks'], sc['roles'], sc['home_start'], sc['prefix']
    ROOT, FIXED_STARTS, HEADER = sc['root'], sc['fixed_starts'], sc['header']
    VAL.clear()
    if sc['dict']:
        DICT = json.load(open(os.path.join(HERE, sc['dict']), encoding='utf-8'))
        for r in DICT:
            if r['value'] not in VAL or r['grade'] < VAL[r['value']]['grade']:
                VAL[r['value']] = r
    else:                     # no dictionary: any difference of two leaves in the window, chosen at build time
        DICT = []
        for d in range(1, CAP + 1):
            for v in (d, -d):
                VAL[v] = {'value': v, 'char': None, 'top': None, 'bottom': None, 'grade': 0}
    VMAX = max(abs(v) for v in VAL)
    dict_factors.cache_clear(); _PRODS.clear()

def tdiv(a, b):
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q

def restrict_flat(maxtop):
    """keep only the stacks whose top radical is a flat roof (ink height ≤ maxtop of its em): 宀 亠 冖 一 丶"""
    global VMAX
    VAL.clear()
    for e in DICT:
        if ink(e['top'])[0] <= maxtop and (e['value'] not in VAL or e['grade'] < VAL[e['value']]['grade']):
            VAL[e['value']] = e
    VMAX = max(abs(v) for v in VAL)
    dict_factors.cache_clear(); _PRODS.clear()

_PRODS = {}
def dict_sums(n):
    """n as a + b or a + b + c with each term a product of ≤ 2 dictionary values"""
    if not _PRODS:
        for u in VAL:
            _PRODS.setdefault(u, (u,))
            for v in VAL:
                _PRODS.setdefault(u * v, (u, v))
    prods = _PRODS
    out = []
    for a in prods:
        if n - a in prods and a <= n - a: out.append((a, n - a))
    if not out:
        for a in prods:
            for b in prods:
                if a <= b and n - a - b in prods and b <= n - a - b: out.append((a, b, n - a - b))
    return out

def _smooth(n):
    """every prime factor of n is ≤ VMAX (cheap gate before the dictionary search)"""
    x = abs(n)
    for p in range(2, VMAX + 1):
        while x % p == 0: x //= p
        if x == 1: return True
    return x == 1

@lru_cache(None)
def dict_factors(n):
    """n as a product of dictionary values (signs included): the fewest factors, then the lowest grades;
    None if impossible."""
    if n in VAL: return (n,)
    if n == 0 or not _smooth(n): return None
    best, bkey = None, None
    for v in VAL:
        if abs(v) <= 1 or n % v: continue
        r = dict_factors(n // v)
        if r is None: continue
        c = (v,) + r
        key = (len(c), sum(VAL[x]['grade'] for x in c))
        if best is None or key < bkey: best, bkey = c, key
    return best

def words(n):
    """how a constant reads: the stacked kanji of its factors (or the values, without a dictionary)"""
    f = dict_factors(n)
    if f: return ''.join(VAL[x]['char'] or f'({x})' for x in f)
    return '+'.join(words(x) for x in min(dict_sums(n), key=lambda a: sum(len(dict_factors(x)) for x in a)))

INK = {}
def ink(cp):
    """(height, width) of the glyph's ink as fractions of its em — the strip a leaf gets is fitted to it."""
    if cp not in INK:
        import render
        INK[cp] = (render.ink_fraction(chr(cp), 'v'), render.ink_fraction(chr(cp), 'h'))
    return INK[cp]

class Leaves:
    """hand out leaves inside the window; a difference d is a pair (lo, lo+d), ⿵ a b = b − a,
    and ⿵ draws a as the top strip."""
    def __init__(self, W0):
        self.W0 = W0; self.used = {}
    def ch(self, k):
        assert 0 <= k <= CAP and ASSIGNED(self.W0 + k), (k, hex(self.W0 + k))
        return chr(self.W0 + k)
    HEAVY = list(range(0x2FB5, 0x2FBD)) + list(range(0x2FC1, 0x2FD4))   # ⾵⾶⾷⾸⾹⾺⾻⾼ and ⿁…⿓: the big seats (radicals)
    def diff(self, d):
        """A difference in the dictionary is drawn as the kanji that stacks that way (⿵⼧⼨ = 守 = 1);
        otherwise a pair is chosen for its seats: a flat strip, a heavy body, the least-used pair."""
        r = VAL.get(d)
        if r and r['top'] is not None:
            return _SUB + chr(r['top']) + chr(r['bottom'])
        assert 1 <= abs(d) <= CAP, d
        cands = [lo for lo in range(0, CAP - abs(d) + 1)
                 if ASSIGNED(self.W0 + lo) and ASSIGNED(self.W0 + lo + abs(d))]
        assert cands, ('no pair for', d)
        strip = (lambda lo: lo) if d > 0 else (lambda lo: lo + abs(d))   # which of the pair is drawn as the strip
        big = (lambda lo: lo + abs(d)) if d > 0 else (lambda lo: lo)     # and which takes the big seat
        heavy = [lo for lo in cands if self.W0 + big(lo) in self.HEAVY]
        pool = heavy if heavy else cands
        lo = min(pool, key=lambda lo: (round(ink(self.W0 + strip(lo))[0], 2), self.used.get((lo, abs(d)), 0)))
        self.used[(lo, abs(d))] = self.used.get((lo, abs(d)), 0) + 1
        a, b = self.ch(lo), self.ch(lo + abs(d))
        return _SUB + (a + b if d > 0 else b + a)
    def const(self, n):
        """n as a row of stacked kanji: ⿰ for two factors, ⿲ for three, nested beyond that;
        failing a product, a column (⿱ / ⿳) of two or three products"""
        fs = dict_factors(n)
        if not fs:
            best = None
            for a in dict_sums(n):
                cost = sum(len(dict_factors(x)) for x in a) + (len(a) - 1)
                if best is None or cost < best[0]: best = (cost, a)
            assert best, ('not a product or sum of dictionary values', n)
            parts = [self.const(x) for x in best[1]]
            return (_ADD if len(parts) == 2 else _ROW3) + ''.join(parts)
        parts = [self.diff(f) for f in fs]
        while len(parts) > 1:
            if len(parts) >= 3:
                parts[-3:] = [_COL3 + parts[-3] + parts[-2] + parts[-1]]
            else:
                parts[-2:] = [_MUL + parts[-2] + parts[-1]]
        return parts[0]

def pick_optest(windows):
    """(C, D): g = (C − v) ÷ D is 0 exactly for the operators U+2FF0..2FFF and nonzero for every leaf
    of every window (start, start + CAP)"""
    best = None
    for D in sorted(v for v in VAL if 16 <= v <= 64):
        for C in range(0x2FFF - D + 1, 0x2FF0 + D):
            if any(lo <= C + D - 1 and C - D + 1 <= hi for lo, hi in windows): continue
            f = dict_factors(C)
            if f is None: continue
            key = (len(f) + 1, VAL[D]['grade'] + sum(VAL[x]['grade'] for x in f))
            if best is None or key < best[0]: best = (key, C, D)
    assert best, 'no operator test'
    return best[1], best[2]

def sum_tree(terms):
    """a sum of terms as ⿳ groups (⿱ for a pair)"""
    if len(terms) == 1: return terms[0]
    if len(terms) == 2: return _ADD + terms[0] + terms[1]
    if len(terms) == 3: return _ROW3 + terms[0] + terms[1] + terms[2]
    return _ROW3 + terms[0] + terms[1] + sum_tree(terms[2:])

def build_deep(W0, M, hl, fit, pads=(0, 0), merges=0, shape=(), roles=None):
    """One deep expression, with the cell-based header (see the module docstring)."""
    roles = roles or ROLES
    lv = Leaves(W0)
    ch = lv.ch
    deref = lambda e: _D + e
    X, Cq, C2, V, S, Cv, Ct, EPS, EPS2, H2 = (ch(roles[k]) for k in ('X', 'Cq', 'C2', 'V', 'S', 'Cv', 'Ct', 'EPS', 'EPS2', 'H2'))
    R = ch(roles['R']) if roles.get('R') is not None else lv.diff(-1)   # the eval's result cell: a leaf, or a pair = −1 (mem[−1] ← 0, harmless)
    # R enclosure; X ground line (divisor of the quote's length) and Z zero cell; Cq cell: this copy's address Q;
    # C2 lid cell: −Q (invisible: beyond U+10FFFF); V zero cell: branch offset; S cell: −i·M; Cv, Ct cells: −v, −t;
    # EPS: the free leaf read for the script; EPS2: the colophon; H2² = the scratch base (a negative address)
    Z = X
    F = hl + 1
    NI = F + M + 2                                                           # = hl + L + 2 once L = M + 1
    one, two = lv.diff(1), lv.diff(2)                                        # 守, 台
    Mx, Nx, fF = lv.const(M), lv.const(NI), lv.const(F + 1)
    m, tj, dj = fit['m'], fit['t'], fit['d']
    if HEADER == 'strip':
        H = _DIV + (_EVAL + deref(Cq) + deref(Cq)) + _QUOTE + deref(Cq)   # eval(Q, Q) after quote(Q, T); mem[Q] ← 0 is harmless
    else:
        H = _EVAL + R + _SUB + deref(C2) + _DIV + X + _QUOTE + deref(Cq)
    for op, role in reversed(ROOT):                          # e.g. ⿰ 木 (⿱ ⿾Cq (⿺ …)): products and sums are harmless
        leaf = deref(ch(roles[role[1:]])) if role.startswith('@') else ch(roles[role])   # @role: the cell's value
        H = _CH[op] + leaf + H
    i = _DIV + Mx + deref(S)                                  # S = −iM  →  −i
    src = _SUB + i + (_SUB + fF + deref(Cq))                  # (Q − F − 1) − (−i)
    v = deref(src)
    eps = deref(_ADD + deref(Cq) + Mx)
    t = _MOV + Ct + (_DIV + lv.const(-m) + eps)               # Ct ← −t, t = ε ÷ m: which script this copy is in (negative: never printed)
    T_ = deref(Ct)
    def x(s, tt):                                             # t_j − t, as a stacked kanji over −t
        d = tj[s]
        if d == 0: return tt
        return _ADD + lv.const(d) + tt
    def ind(s, first=False):                                  # 守 − x÷x = 1 iff t = t_j; ⿶ evaluates its second child first
        return _SUB + (_DIV + x(s, T_) + x(s, t if first else T_)) + one
    terms = [_MUL + lv.const(dj[s]) + ind(s, k == 0) for k, s in enumerate(ORDER)]
    delta = sum_tree(terms)
    C_, D_ = pick_optest(fit['windows'])
    g = _DIV + lv.diff(D_) + (_ADD + deref(Cv) + lv.const(C_))              # (C − v) ÷ D: 0 only for an operator
    flag = _DIV + g + g                                                      # g ÷ g = 1, and 0 ÷ 0 = 0
    # ⿵ evaluates its second child first: write Cv inside that child (⿱ runs left to right), then read it
    fB = _ADD + (_MOV + Cv + (_DIV + lv.diff(-1) + v)) + (_DIV + (_DIV + flag + one) + delta)   # −v + Δ ÷ (守 ÷ flag)
    f = _SUB + (_MUL + two + deref(Cv)) + fB                                  # (−v + Δ·flag) − 2·(−v) = v + Δ·flag
    neg1 = lambda: lv.diff(-1)
    W = _MOV + (_SUB + two + (_DIV + neg1() + i)) + f                        # page[i − 2]: i÷(−1) turns −i into i
    nextq = _MOV + Cq + (_DIV + neg1() + (_ADD + deref(S) + (_MUL + H2 + H2)))    # Cq ← (S + H2²)÷(−1)
    nextc = _MOV + C2 + (_DIV + neg1() + deref(Cq))                          # C2 ← Q_next ÷ (−1) = −Q_next : eval parses T from Q
    upd = _MOV + S + (_SUB + Mx + deref(S))                                  # S ← S − M
    silence = lambda e: _DIV + deref(Z) + e                 # e ÷ 0 = 0: the ⿾X is a thin strip, e keeps the box
    # nextq + nextc = Q_next − Q_next = 0: neither needs silencing
    parts = [silence(W), nextq, nextc, _MUL + Nx + Mx, upd]
    if HEADER == 'strip':
        parts.remove(nextc)                                  # no lid cell; nextq's value is annulled by the ⿰ W₀ of chainx
        assert 'chainx' in shape
    for _ in range(pads[0]): parts.insert(1, _DIV + EPS2 + deref(Z))                    # 0: 5-cp pad
    for _ in range(pads[1]): parts.insert(1, _DIV + (_MUL + EPS2 + EPS2) + deref(Z))    # 0: 7-cp pad
    def column(ps, mg):                                     # ⿱-chain of ps, with mg of the joins made three-way (⿳: −1 cp each)
        ch_ = ps[-1]; k = len(ps) - 2
        while k >= 0:
            if mg > 0 and k >= 1:
                ch_ = _ROW3 + ps[k - 1] + ps[k] + ch_; k -= 2; mg -= 1
            else:
                ch_ = _ADD + ps[k] + ch_; k -= 1
        return ch_
    if 'chainx' in shape:
        # ⿱ (⿰ W₀ (nextq + nextc [+ pads])) (NI·M + upd): W runs first; W₀ = 0 makes the product 0,
        # and the ⿰ halves the width instead of the height, so the words below it get squarer boxes
        chain = _ADD + (_MUL + parts[0] + column(parts[1:-2], merges)) + (_ADD + parts[-2] + parts[-1])
    else:
        chain = column(parts, merges)
    cond = _DIV + lv.diff(-1) + chain                        # (NI·M + S_new) ÷ (−1) = (i+1)M − NI·M  (< 0: continue)
    body = _BR + cond + deref(V)
    D = H + EPS
    T = _BR + body + (_DIV + EPS2 + D)
    return H + T, len(T), len(H), (M, F, NI)

def fit_deltas(beam=40, home_step=1):
    """Each script's window may start anywhere its block allows; choose the starts so that every shift
    d_j = start_next − start_j is a product of dictionary values (beam search around the cycle), then m
    so that t_j = ε_j ÷ m are distinct and cheap.  Cost: number of stacked kanji, then repeats, then grades."""
    N = len(ORDER)
    rng = {s: range(BLOCKS[s][0], BLOCKS[s][1] - CAP + 1) for s in ORDER}
    if FIXED_STARTS:
        rng = {s: range(FIXED_STARTS[s], FIXED_STARTS[s] + 1) for s in ORDER}
    homes = [HOME_START] if HOME_START is not None else list(rng[ORDER[0]])[::home_step]
    def cost(n):
        f = dict_factors(n)
        if f is None:
            sums = dict_sums(n)
            if not sums: return None
            a = min(sums, key=lambda a: sum(len(dict_factors(x)) for x in a))
            f = tuple(x for y in a for x in dict_factors(y)) + (1,) * (len(a) - 1)   # (a join costs like a stack)
        return f
    finals = []
    for h in homes:
        states = [((0, 0, 0), (h,), ())]                     # (key, starts, factors)
        for j in range(1, N):
            nxt = []
            for key, starts, fs in states:
                for st in rng[ORDER[j]]:
                    f = cost(st - starts[-1])
                    if f is None: continue
                    fs2 = fs + f
                    nxt.append(((len(fs2), len(fs2) - len(set(fs2)), sum(VAL[x]['grade'] for x in fs2)), starts + (st,), fs2))
            nxt.sort(key=lambda c: c[0])
            states = nxt[:beam]
        for key, starts, fs in states:                       # close the cycle
            f = cost(h - starts[-1])
            if f is None: continue
            fs2 = fs + f
            finals.append(((len(fs2), len(fs2) - len(set(fs2)), sum(VAL[x]['grade'] for x in fs2)), starts))
    finals.sort(key=lambda c: c[0])
    assert finals, 'no window starts'
    best = None
    ms = [m for m in range(2, 20000) if (f := dict_factors(-m)) and len(f) <= 3]
    keps = ROLES['EPS']
    for key, starts in finals[:beam]:
        st = dict(zip(ORDER, starts))
        eps_ = {s: st[s] + keps for s in ORDER}
        for m in ms:
            ts = {s: tdiv(eps_[s], m) for s in ORDER}
            if len(set(ts.values())) < N: continue
            tf = {s: (dict_factors(t) if t else ()) for s, t in ts.items()}
            if any(f is None or len(f) > 3 for f in tf.values()): continue
            c = key[0] + len(dict_factors(-m)) + sum(len(f) for f in tf.values())
            k2 = (c, key[1], key[2] + sum(VAL[x]['grade'] for x in dict_factors(-m)))
            if best is None or k2 < best[0]:
                d = {s: st[ORDER[(j + 1) % N]] - st[s] for j, s in enumerate(ORDER)}
                best = (k2, {'m': m, 'start': st, 't': ts, 'd': d, 'windows': [(st[s], st[s] + CAP) for s in ORDER]})
    assert best, 'no fit'
    return best[1]

if __name__ == '__main__':
    opt = lambda name, default: next((a.split('=', 1)[1] for a in sys.argv if a.startswith(f'--{name}=')), default)
    use_scheme(opt('scheme', 'scripts'))
    flat = opt('flat', None)
    if flat is not None:
        restrict_flat(float(flat))
        print('flat tops only:', ' '.join(f"{VAL[v]['char']}{v}" for v in sorted(VAL)), file=sys.stderr)
    shape = tuple(x for x in opt('shape', 'chainx').split(',') if x)   # --shape= (empty) for the plain column
    root = opt('root', None)
    if root is not None:
        ROOT = [tuple(x.split(':')) for x in root.split(',') if x]
    fit = fit_deltas()
    W0 = fit['start'][ORDER[0]]
    print('windows %s  −m=%d %s  t=%s  d=%s' % ({s: hex(v) for s, v in fit['start'].items()}, -fit['m'], words(-fit['m']),
          fit['t'], {s: (d, words(d)) for s, d in fit['d'].items()}), file=sys.stderr)
    # the structure: M = L − 1 (the copies' stride) and NI (the iteration count) are dictionary products;
    # choose M, build, and bridge the gap to the real length with silent pads (5 or 7 cp) and ⿳ merges (−1 each)
    configs = sorted(((5 * p + 7 * q, (p, q), s) for p in range(6) for q in range(4) for s in range(3)))
    hl = (9 if HEADER == "strip" else 10) + sum(3 if r.startswith('@') else 2 for _, r in ROOT) + (2 if ROLES.get('R') is None and HEADER != 'strip' else 0)
    done = None
    for M in range(200, 900):
        if not dict_factors(M) or not dict_factors(hl + M + 3): continue
        P, L2, hl2, (M_, F, NI) = build_deep(W0, M, hl, fit, shape=shape)
        assert hl2 == hl
        if not -2 <= M + 1 - L2 <= 40: continue
        for _, pads, merges in configs:                      # bridge the gap with silent pads (+5/+7) and ⿳ merges (−1)
            P, L, hl2, (M_, F, NI) = build_deep(W0, M, hl, fit, pads=pads, merges=merges, shape=shape)
            if L == M + 1:
                done = (pads, merges); break
        if done: break
    assert done, 'no fixed point'
    h2 = W0 + ROLES['H2']
    top = -h2 * h2 + (NI - 2) * M + L
    assert top < -400, ('scratch copies reach too high', top)
    progs = [P]
    for s_ in ORDER[1:] + [ORDER[0]]:
        progs.append(interp.run(progs[-1]))
    ok = progs[-1] == progs[0] and all(len(p) == len(P) for p in progs)
    print(f'len={len(P)} L={L} hl={hl} M={M} {words(M)} NI={NI} {words(NI)} F+1={F+1} {words(F+1)} pads={done}', file=sys.stderr)
    for s_, p in zip(ORDER + [ORDER[0]], progs):
        print(s_, len(p), p[:8], file=sys.stderr)
    print('CYCLE OK' if ok else 'CYCLE FAIL', file=sys.stderr)
    if '-w' in sys.argv:
        for s_, p in zip(ORDER, progs):
            open(f'{PREFIX}{s_}.txt', 'w', encoding='utf-8').write(p)
        print(f'written {PREFIX}*.txt', file=sys.stderr)
    sys.stdout.write(P)
