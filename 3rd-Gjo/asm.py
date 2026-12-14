#!/usr/bin/env python3
"""Tiny assembler: build programs with named operators -> IDC code-point string.

The op -> IDC assignment lives in interp.py (single source of truth).
A bare kanji leaf is just its character (= its code point, Model B).
"""
import interp

_CH = {name: chr(cp) for cp, name in interp.OPNAME.items()}
_D, _J = _CH['deref'], _CH['jump']
_MUL, _ADD, _SUB, _DIV = _CH['mul'], _CH['add'], _CH['sub'], _CH['div']
_BR, _MOV, _QUOTE, _EVAL = _CH['branch'], _CH['mov'], _CH['quote'], _CH['eval']

def deref(x):     return _D + x
def jump(x):      return _J + x
def mul(a, b):    return _MUL + a + b
def add(a, b):    return _ADD + a + b
def sub(a, b):    return _SUB + a + b    # b - a  (a = subtrahend, small, first)
def div(a, b):    return _DIV + a + b    # b ÷ a  (a = divisor, small, first)
def mov(d, v):    return _MOV + d + v
def branch(c, o): return _BR + c + o
def quote(a, t):  return _QUOTE + a + t
def evalop(d, a): return _EVAL + d + a
def lit(ch):      return ch

def neg(x):       return mul(x, deref('一'))            # x * -1
def const(numeral):  return mul(deref(numeral), deref('一'))   # +Numeric_Value
