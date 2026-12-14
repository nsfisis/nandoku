#!/usr/bin/env python3
import argparse
from dataclasses import dataclass
import sys
import time
from fabric import Fabric, fingerprint, render_lattice
from pngio import read_png, write_png
from solver import Solver, Timeout, backbone

def load(path):
    is_png = path.lower().endswith('.png')
    try:
        if is_png:
            source = read_png(path)
        else:
            with open(path, encoding='utf-8') as stream:
                source = stream.read()
    except OSError as error:
        sys.exit(f'Cannot read program: {path} ({error.strerror})')
    return Fabric.from_image(source) if is_png else Fabric.from_text(source)

def parse_say(say, words):
    fixed = {}
    k = 0

    def fix(v, x):
        if fixed.get(v, x) != x:
            raise Contradiction
        fixed[v] = x
    for tok in say.split():
        if k >= len(words):
            sys.exit(f'There are only {len(words)} words')
        if tok == '?':
            k += 1
            continue
        if len(words[k]) == 7:
            for ch in tok:
                if k >= len(words) or len(words[k]) != 7:
                    sys.exit(f'{tok!r} contains character {ch!r}, but no 7-bit word is available')
                if ord(ch) > 127:
                    sys.exit(f'{ch!r}: only 7-bit ASCII characters are accepted')
                for i, v in enumerate(words[k]):
                    fix(v, ord(ch) >> 6 - i & 1)
                k += 1
            continue
        if not tok.isdigit():
            sys.exit(f'{tok!r}: {len(words[k])}-bit word requires an integer')
        value = int(tok)
        if value >= 1 << len(words[k]):
            sys.exit(f'{tok!r} does not fit in a {len(words[k])}-bit word')
        for i, v in enumerate(words[k]):
            fix(v, value >> len(words[k]) - 1 - i & 1)
        k += 1
    return fixed

class Contradiction(Exception):
    pass

class ReadingError(Exception):
    pass

@dataclass
class ReadingPlan:
    solver: Solver
    content_bits: list
    content_vars: list
    punctuation_bits: list
    punctuation_vars: list
    base_unsat: bool = False

    @property
    def wrap_stops(self):
        return len(self.punctuation_bits) == 7

def reading_plan(fab, deadline=None):
    cycle_bits = fab.words()
    nvar, cons, bit_var = fab.constraints()
    cycle_vars = [[bit_var[b] for b in w] for w in cycle_bits]
    targets = list(dict.fromkeys((v for w in cycle_vars for v in w)))
    solver = Solver(nvar, cons, first=targets)
    base = backbone(solver, {}, targets, deadline)
    if base is None:
        return ReadingPlan(solver, [], [], [], [], True)
    punctuation = [i for i, word in enumerate(cycle_vars) if word and all((base[v] == 0 for v in word))]
    if not punctuation:
        raise ReadingError('No punctuation word (one word must be zero in every solution before input)')
    if len(punctuation) != 1:
        raise ReadingError(f'There are {len(punctuation)} punctuation words (exactly one is required)')
    p = punctuation[0]
    ordered_bits = cycle_bits[p + 1:] + cycle_bits[:p + 1]
    ordered_vars = cycle_vars[p + 1:] + cycle_vars[:p + 1]
    return ReadingPlan(solver, ordered_bits[:-1], ordered_vars[:-1], ordered_bits[-1], ordered_vars[-1])

def word_text(bits, raw=False):
    s = ''.join(bits)
    if raw or '?' in s:
        return s
    n = int(s, 2)
    if len(s) == 7 and 32 <= n < 127:
        return chr(n)
    return str(n)

def join_words(word_bits, raw=False):
    out = ''
    prev_char = False
    for b in word_bits:
        t = word_text(b, raw)
        is_char = len(b) == 7 and '?' not in b and (not raw) and (32 <= int(''.join(b), 2) < 127)
        if out and (not (prev_char and is_char)):
            out += ' '
        out += t
        prev_char = is_char
    return out

def sentence(word_bits, raw=False, wrap_stops=False):
    definite = [len(b) == 7 and all((ch == '0' for ch in b)) for b in word_bits]
    if any(definite):
        return (join_words(word_bits[:definite.index(True)], raw), False)
    if wrap_stops:
        return (join_words(word_bits, raw), False)
    possible = any((len(b) == 7 and all((ch in '0?' for ch in b)) for b in word_bits))
    return (join_words(word_bits, raw), not possible)

def read_words(word_bits, forever, raw, wrap_stops=False, out=sys.stdout):
    line, endless = sentence(word_bits, raw, wrap_stops)
    if not endless:
        print(line, file=out)
        return
    if not forever:
        print(line + ' …', file=out)
        return
    try:
        while True:
            print(line, file=out, flush=True)
    except (BrokenPipeError, KeyboardInterrupt):
        pass

def main():
    ap = argparse.ArgumentParser(description='Heptapod')
    ap.add_argument('program')
    ap.add_argument('--say', default='', help='Words separated by spaces; ? is unknown')
    ap.add_argument('--forever', action='store_true', help='Keep printing a nonterminating ring (default: one turn and an ellipsis)')
    ap.add_argument('--bits', action='store_true', help='Display words as bit strings')
    ap.add_argument('--limit', type=float, default=600, help='Search timeout in seconds')
    ap.add_argument('--png', help='Render a text fabric as a PNG image')
    ap.add_argument('--radius', type=int, default=6, help='Hexagon radius used by --png')
    args = ap.parse_args()
    fab = load(args.program)
    started = time.time()
    try:
        plan = reading_plan(fab, started + args.limit)
    except ReadingError as error:
        sys.exit(str(error))
    except Timeout:
        sys.exit(f'Timed out after {args.limit:.0f} seconds; this does not mean bottom')
    print(f'cells {len(fab.laws)}  arms {len(fab.arms) + len(fab.bits)}  nets {plan.solver.nvar}  words {len(plan.content_vars)} ({sum((len(w) for w in plan.content_vars))} bits)  punctuation {len(plan.punctuation_vars)}-bit', file=sys.stderr)
    if args.png:
        if fab.lattice is None:
            sys.exit('--png can only render a text-form program')
        img = render_lattice(fab.lattice, args.radius)
        mine, same = (fingerprint(fab), fingerprint(Fabric.from_image(img)))
        if same != mine:
            sys.exit(f'Rendered image differs when read back:\n  {mine}\n  {same}')
        write_png(args.png, img)
        print(f'{args.png}: {img.shape[1]}×{img.shape[0]} (verified by reading it back)', file=sys.stderr)
    if plan.base_unsat:
        print('⊥')
        print('This sentence is false', file=sys.stderr)
        return
    targets = list(dict.fromkeys((v for w in plan.content_vars for v in w)))
    try:
        fixed = parse_say(args.say, plan.content_vars)
        result = backbone(plan.solver, fixed, targets, started + args.limit)
    except Contradiction:
        result = None
    except Timeout:
        sys.exit(f'Timed out after {args.limit:.0f} seconds; this does not mean bottom')
    if result is None:
        print('⊥')
        print('This sentence is false', file=sys.stderr)
        return
    word_bits = [['?' if result[v] is None else str(result[v]) for v in w] for w in plan.content_vars]
    print(f'{time.time() - started:.1f} seconds', file=sys.stderr)
    read_words(word_bits, args.forever, args.bits, plan.wrap_stops)
if __name__ == '__main__':
    main()
