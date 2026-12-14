#!/usr/bin/env python3
import sys
import time
from fabric import Fabric
from heptapod import ReadingError, load, reading_plan
from layout import check
CASES = {'not.hpt': [('1 ?', '1 0'), ('? 1', '0 1'), ('0 0', '⊥'), ('', '? ?')], 'and.hpt': [('1 1 ?', '1 1 1'), ('? ? 1', '1 1 1'), ('? 0 1', '⊥'), ('1 ? 0', '1 0 0'), ('0 ? ?', '0 ? 0')], 'and.png': [('1 1 ?', '1 1 1'), ('? ? 1', '1 1 1'), ('? 0 1', '⊥'), ('1 ? 0', '1 0 0')], 'add.png': [('6 7 ?', '6 7 13'), ('? 7 13', '6 7 13'), ('15 15 ?', '15 15 30'), ('6 7 14', '⊥'), ('? ? 13', '???? ???? 13')], 'mul.png': [('6 7 ?', '6 7 42'), ('? ? 91', '?1?1 ?1?1 91'), ('? 13 91', '7 13 91'), ('? ? 97', '⊥'), ('? ? 42', '??1? ??1? 42')], 'hello.png': [('', 'Hello, World!')], 'truth.png': [('0', '0'), ('1', '11')], 'future.png': [('1', '1 2 4 9 3 6 13 10'), ('? ? ? ? ? ? ? 10', '1 2 4 9 3 6 13 10'), ('? ? ? 9', '1 2 4 9 3 6 13 10'), ('0', '0 0 0 0 0 0 0 0'), ('1 ? ? ? ? ? ? 5', '⊥'), ('', '???? ???? ???? ???? ???? ???? ???? ????')], 'fizzbuzz.png': [('3', '3 Fizz'), ('10', '10 Buzz'), ('15', '15 FizzBuzz'), ('7', '7 7'), ('12', '12 Fizz'), ('? FizzBuzz', '15 FizzBuzz')]}

def reading_contract():
    checks = []

    def rejects(text, fragment):
        try:
            reading_plan(Fabric.from_text(text))
        except ReadingError as error:
            return fragment in str(error)
        return False
    checks.append(('no punctuation', rejects('@ o n o @\n', 'No punctuation word')))
    checks.append(('two punctuation marks', rejects('@ o n o @\n\n@ x\n\n      @ x\n', 'There are 2 punctuation words')))
    one = reading_plan(Fabric.from_text('@ o n o @\n\n@ x\n'))
    checks.append(('one-bit punctuation repeats', [len(w) for w in one.content_bits] == [1, 1] and (not one.wrap_stops)))
    seven = Fabric()
    seven.laws = ['x'] * 7
    seven.bits = [(0, i, (float(i), 0.0)) for i in range(7)]
    seven.word_pos = {0: (3.0, 0.0)}
    seven.center = (3.0, 1.0)
    plan7 = reading_plan(seven)
    checks.append(('seven-bit punctuation stops', not plan7.content_bits and plan7.wrap_stops))
    unsat = reading_plan(Fabric.from_text('@ n\n'))
    checks.append(('unsatisfiable fabric is bottom', unsat.base_unsat))
    for name, passed in checks:
        print(f'  {('ok' if passed else 'NG')}  {name}')
    print(f'{sum((passed for _, passed in checks))}/{len(checks)} reading-contract checks passed')
    return all((passed for _, passed in checks))

def gallery_cases():
    import glob
    import os
    out = {}
    for path in sorted(glob.glob('samples/gallery/*.png')):
        base = os.path.basename(path)
        name = base.rsplit('_', 1)[0] + '.png'
        if name in CASES:
            out['gallery/' + base] = CASES[name]
    for form in ('sumi', 'spiral', 'graph', 'text'):
        for path in sorted(glob.glob(f'samples/{form}/*')):
            base = os.path.basename(path)
            if base in CASES:
                out[f'{form}/{base}'] = CASES[base]
    return out

def main():
    contract_ok = reading_contract()
    CASES.update(gallery_cases())
    keys = [k for k in CASES if not sys.argv[1:] or any((a in k for a in sys.argv[1:]))]
    total = ok = 0
    for name in keys:
        t = time.time()
        fab = load(f'samples/{name}')
        print(f'{name}  (cells {len(fab.laws)})')
        good = check(fab, CASES[name])
        print(f'  {time.time() - t:.1f} seconds')
        total += 1
        ok += good
    print(f'{ok}/{total} cases passed')
    sys.exit(0 if ok == total and contract_ok else 1)
if __name__ == '__main__':
    main()
