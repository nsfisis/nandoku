import re

from dataclasses import dataclass, field
from fractions import Fraction
from math import floor


@dataclass
class Period:
    input: str
    stack: list = field(default_factory=lambda: [11])

    def __invert__(self) -> Fraction:
        return self.stack[-1]

    def __neg__(self) -> Fraction:
        return self.stack.pop()

    def __pos__(self) -> 'Period':
        return Period(self.input, self.stack.copy())

    def __add__(self, other):
        self.stack.append(Fraction(other))

    def zero(self):
        self + 0

    def perchance(self):
        if ~self == 11: self.pop()

    def discard(self):
        -self

    def eleven(self):
        self + 11

    def googol(self):
        self + 10 ** 100

    def nine(self):
        self + 9

    def pop(self):
        self.stack.insert(0, -self)

    def river(self):
        self + ord(self.input[0])
        self.input = self.input[1:] + self.input[:1]

    def swaps(self):
        a, b = -self, -self
        self + a, self + b

    def output(self) -> str:
        return str(-self)

    def quadruple(self):
        self + -self, self + ~self, self + ~self, self + ~self

    def quote(self):
        return chr(floor(-self))

    def maybe(self):
        ~self or self.discard()

    def unpop(self):
        self + self.stack.pop(0)

    def sharp(self):
        self + (1 + .5 * (2 <= ~self % 7 < 3 or 6 <= ~self % 7) + -self)

    def flat(self):
        self + (-1 - .5 * (~self % 7 < 1 or 3 <= ~self % 7 < 4) + -self)

    def add(self):
        self + (-self + -self)

    def subtract(self):
        self + (-self - -self)

    def negate(self):
        self + --self

    def multiply(self):
        self + -self * -self

    def decimal(self):
        self + -self / 10

    def divide(self):
        self + -self / -self

    def flip(self):
        self + 1 / -self

    def divides(self):
        a, b = -self, -self
        self + (0 if b % a else 11)

    def integrate(self):
        self + (-self) ** (b := -self + 1) / b

    def equal(self):
        self + abs(-self - -self)

    def less(self):
        self + -min(-self - -self, Fraction())

    def more(self):
        self + max(-self - -self, Fraction())


    INSTRUCTIONS = {
        '8': zero,          # 8 ⭮ oo → 00
        'C': perchance,     # perChanCe
        'D': discard,       # DiscarD
        'E': eleven,        # ElEvEn
        'G': googol,        # GooGol
        'N': nine,          # NiNe
        'P': pop,           # PoP
        'R': river,         # RiveR
        'S': swaps,         # SwapS
        'T': output,        # ouTpuT
        'U': quadruple,     # qUadrUple
        '"': quote,
        '⁇': maybe,
        '‼': unpop,
        '𝄪': sharp,
        '𝄫': flat,
        '#': add,
        '=': subtract,
        '≡': negate,
        '✹': multiply,
        '⫽': divide,
        ':': decimal,
        '⫻': flip,
        '∥': divides,
        '∬': integrate,
        '≣': equal,
        '≪': less,
        '≫': more
    }

    @classmethod
    def decode(cls, char: str):
        if char in cls.INSTRUCTIONS:
            return cls.INSTRUCTIONS[char]

        elif not (match := re.fullmatch(r"0x([0-9a-f]+)\1+", code := hex(ord(char)))):
            raise ValueError(f"could not find period in '{char}': {code}")

        else:
            return int(match[1], 16)

    def evaluate(self, instr):
        if instr is None:
            pass

        elif isinstance(instr, int):
            self + instr

        else:
            if out := instr(self):
                print(end=out)

__all__ = ["Period"]
