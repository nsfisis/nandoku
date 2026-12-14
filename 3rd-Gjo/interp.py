#!/usr/bin/env python3
"""
Reference interpreter for 渠 (Gjo), an IDS/kanji machine.

Model:
- Memory is an array indexed by Unicode code point. mem[X] = the integer at address X.
- Slot 甲 = mem[codepoint(甲)]. init: mem[a] = -Numeric_Value(char at a)  (0 if none).
- A bare kanji in the program = its code point (a constant). *X (deref) = mem[X].
- Every operator returns an evaluation value; the ONLY writer is mov.
- Program = a prefix (self-delimiting) forest of IDS trees, executed in order.
  IP indexes the forest; jump/branch move it. IP is an implicit PC.
- Output at halt: cells at addresses inside the code space (0..0x10FFFF) whose value
  is in (0, 0x10FFFF] (excluding surrogates), in ascending address order, each emitted
  as chr(value). Cells at negative addresses are scratch: written freely, never printed.

IDC assignment (confirmed against the real quine, 2026-08-24):
  deref=⿾ jump=⿿ (unary); ×=⿰ +=⿱ (balanced);
  −=⿵ ÷=⿶ branch=⿷ mov=⿸ quote=⿼ eval=⿺ (superscript; small operand first,
  ⿲ = three-way × and ⿳ = three-way + (extending ⿰⿱);
  except branch whose small operand is the offset = second). ⿴⿹⿻⿽ reserved.
  NOTE: ⿵ A B = B − A and ⿶ A B = B ÷ A  (A = the small subtrahend/divisor).
"""

import sys
import unicodedata

# ---- operator table (arity + name) ----
UNARY = {
    0x2FFE: 'deref',   # ⿾ mirror  *A      -> mem[A]      (frequent; mirror keeps the glyph kanji-like)
    0x2FFF: 'jump',    # ⿿ rotate  jump D  -> IP += D     (rare; a rotated part may stand out)
}
BINARY = {
    0x2FF0: 'mul',     # ⿰  A × B         (balanced)
    0x2FF1: 'add',     # ⿱  A + B         (balanced)
    0x2FF5: 'sub',     # ⿵  B − A  (A = subtrahend, drawn small on top)
    0x2FF6: 'div',     # ⿶  B ÷ A  (A = divisor, drawn small below)
    0x2FF7: 'branch',  # ⿷  branch(cond,offset): cond<0 ⇒ IP+=offset  (small offset on the left)
    0x2FF8: 'mov',     # ⿸  mov(dest,val)                    (provisional)
    0x2FFC: 'quote',   # ⿼  quote(waddr,tree)   (surround from right: addr = the right-side strip)
    0x2FFA: 'eval',    # ⿺  eval(rdest,addr)    (rdest wraps like 辶; the quine's root)
}
TERNARY = {
    0x2FF2: 'col3',    # ⿲  A × B × C (three columns, extending ⿰ = ×)
    0x2FF3: 'row3',    # ⿳  A + B + C (three rows, extending ⿱ = +)
}
# reserved: ⿴ ⿹ ⿻ ⿽ (unused)

ARITY = {cp: 1 for cp in UNARY}
ARITY.update({cp: 2 for cp in BINARY})
ARITY.update({cp: 3 for cp in TERNARY})
OPNAME = {**UNARY, **BINARY, **TERNARY}


class Node:
    __slots__ = ('op', 'kids', 'span')

    def __init__(self, op, kids, span):
        self.op = op        # 'leaf' or an operator name
        self.kids = kids    # for 'leaf': the code point (int); else: list[Node]
        self.span = span    # list[int]: the code points forming this subtree (for quote)


def parse_one(cps, i):
    cp = cps[i]
    ar = ARITY.get(cp, 0)
    if ar == 0:
        return Node('leaf', cp, [cp]), i + 1
    kids = []
    j = i + 1
    span = [cp]
    for _ in range(ar):
        node, j = parse_one(cps, j)
        kids.append(node)
        span += node.span
    return Node(OPNAME[cp], kids, span), j


def parse_forest(text):
    cps = [ord(c) for c in text]
    forest = []
    i = 0
    while i < len(cps):
        node, i = parse_one(cps, i)
        forest.append(node)
    return forest


def init_value(addr):
    """init: mem[a] = -Numeric_Value(char at a), else 0."""
    try:
        v = unicodedata.numeric(chr(addr))
    except (ValueError, TypeError, OverflowError):
        return 0
    if v == int(v):
        return -int(v)
    return 0  # fractions (½ etc.) -> 0 for now


def trunc_div(a, b):
    if b == 0:
        return 0  # provisional: ÷0 = 0
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


class Machine:
    def __init__(self, forest):
        self.forest = forest
        self.mem = {}
        self.ip = 0
        self.jumped = False

    def read(self, addr):
        if addr in self.mem:
            return self.mem[addr]
        return init_value(addr)

    # ---- read one self-delimiting prefix tree from memory (for eval) ----
    def parse_mem(self, addr):
        pos = addr

        def one():
            nonlocal pos
            cp = self.read(pos)
            pos += 1
            ar = ARITY.get(cp, 0)
            if ar == 0:
                return Node('leaf', cp, [cp])
            kids = [one() for _ in range(ar)]
            span = [cp]
            for kk in kids:
                span += kk.span
            return Node(OPNAME[cp], kids, span)

        node = one()
        return node, pos - addr

    def ev(self, n):
        op = n.op
        if op == 'leaf':
            return n.kids  # bare kanji = its code point
        k = n.kids
        if op == 'deref':
            return self.read(self.ev(k[0]))
        if op == 'col3':
            return self.ev(k[0]) * self.ev(k[1]) * self.ev(k[2])
        if op == 'row3':
            return self.ev(k[0]) + self.ev(k[1]) + self.ev(k[2])
        if op == 'mul':
            return self.ev(k[0]) * self.ev(k[1])
        if op == 'add':
            return self.ev(k[0]) + self.ev(k[1])
        if op == 'sub':
            return self.ev(k[1]) - self.ev(k[0])      # ⿵ A B = B − A (A を引く; small first)
        if op == 'div':
            return trunc_div(self.ev(k[1]), self.ev(k[0]))  # ⿶ A B = B ÷ A (A で割る)
        if op == 'mov':                       # mov(dest, val)
            a = self.ev(k[0])
            v = self.ev(k[1])
            self.mem[a] = v
            return v
        if op == 'jump':                      # jump D
            old = self.ip
            self.ip += self.ev(k[0])
            self.jumped = True
            return old
        if op == 'branch':                    # branch(cond, offset)
            c = self.ev(k[0])
            off = self.ev(k[1])
            old = self.ip
            if c < 0:
                self.ip += off
                self.jumped = True
            return old
        if op == 'quote':                     # quote(waddr, tree)
            a = self.ev(k[0])
            span = k[1].span
            for idx, cp in enumerate(span):
                self.mem[a + idx] = cp
            return len(span)
        if op == 'eval':                      # eval(rdest, addr)
            rdest = self.ev(k[0])
            addr = self.ev(k[1])
            node, size = self.parse_mem(addr)
            result = self.ev(node)
            self.mem[rdest] = result
            return size
        raise ValueError(f"unknown op {op!r}")

    def run(self, max_steps=10_000_000):
        steps = 0
        while 0 <= self.ip < len(self.forest):
            self.jumped = False
            self.ev(self.forest[self.ip])
            if not self.jumped:
                self.ip += 1
            steps += 1
            if steps > max_steps:
                raise RuntimeError("step limit exceeded (non-terminating?)")
        return self.output()

    def output(self):
        out = []
        for addr in sorted(self.mem):
            v = self.mem[addr]
            if addr < 0 or addr > 0x10FFFF:
                continue  # off the code space: scratch, never printed
            if 0 < v <= 0x10FFFF and not (0xD800 <= v <= 0xDFFF):
                out.append(chr(v))
        return ''.join(out)


def run(text):
    return Machine(parse_forest(text)).run()


if __name__ == '__main__':
    if len(sys.argv) > 1:
        # run a program file (utf-8)
        with open(sys.argv[1], encoding='utf-8') as f:
            print(run(f.read()), end='')
    else:
        # minimal self-test: mov(一, *八 × *九) = mem[一] <- (-8)*(-9) = 72 -> 'H'
        prog = "⿸一⿰⿾八⿾九"
        print("program :", prog)
        print("output  :", repr(run(prog)))
