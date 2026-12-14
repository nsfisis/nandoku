#!/usr/bin/env python3
"""論理式を読み、この媒質で組める形（積和形）へ直す。

出力は「沈殿が出力セルに残るか」なので **OR には素子が要らない**。
だから式を積和形に直せば、各項がそのまま 1 つの反応室になる。

反応室は「異なる 2 色が同じセルで同時に興奮する」ことしか見ないので、
1 つの項に入れられるリテラルは高々 2 つ、しかも別々の変数でなければならない。
"""
import itertools
import re

TOKEN = re.compile(r"\s*(\(|\)|[A-Za-z_][A-Za-z_0-9]*|.)")


class ExprError(Exception):
    pass


def tokenize(text):
    out, pos = [], 0
    while pos < len(text):
        m = TOKEN.match(text, pos)
        if not m:
            break
        pos = m.end()
        tok = m.group(1)
        if tok.strip():
            out.append(tok)
    return out


def parse(text):
    """or > xor > and > not > 括弧 の順で結合する。戻り値は入れ子のタプル。"""
    tokens = tokenize(text)
    pos = 0

    def peek():
        return tokens[pos].lower() if pos < len(tokens) else None

    def eat(expected=None):
        nonlocal pos
        if pos >= len(tokens):
            raise ExprError("式が途中で終わっている")
        tok = tokens[pos]
        pos += 1
        if expected and tok.lower() != expected:
            raise ExprError(f"{expected} を期待したが {tok} が来た")
        return tok

    def primary():
        nonlocal pos
        tok = peek()
        if tok == "(":
            eat("(")
            node = expr()
            eat(")")
            return node
        if tok in ("not", "!", "~"):
            eat()
            return ("not", primary())
        tok = eat()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*", tok):
            raise ExprError(f"変数名として読めない: {tok}")
        if tok in ("0", "1"):
            return ("const", int(tok))
        return ("var", tok.upper())

    def binary(sub, names):
        node = sub()
        while peek() in names:
            op = eat().lower()
            node = ({"&&": "and", "||": "or", "^": "xor"}.get(op, op),
                    node, sub())
        return node

    def and_(): return binary(primary, ("and", "&", "&&"))
    def xor_(): return binary(and_, ("xor", "^"))
    def expr(): return binary(xor_, ("or", "|", "||"))

    node = expr()
    if pos != len(tokens):
        raise ExprError(f"余分な字句: {' '.join(tokens[pos:])}")
    return node


def variables(node, found=None):
    found = [] if found is None else found
    if node[0] == "var" and node[1] not in found:
        found.append(node[1])
    for child in node[1:]:
        if isinstance(child, tuple):
            variables(child, found)
    return found


def evaluate(node, values):
    kind = node[0]
    if kind == "var":
        return bool(values[node[1]])
    if kind == "const":
        return bool(node[1])
    if kind == "not":
        return not evaluate(node[1], values)
    left = evaluate(node[1], values)
    right = evaluate(node[2], values)
    return {"and": left and right, "or": left or right,
            "xor": left != right}[kind]


def truth_table(node, names):
    rows = {}
    for bits in itertools.product((0, 1), repeat=len(names)):
        values = dict(zip(names, bits))
        rows[bits] = int(evaluate(node, values))
    return rows


def cover(node, names, max_literals=2, max_terms=2):
    """真理値表を、リテラル数 max_literals 以下の項で覆う。

    項の数が少ないほど反応室が少なくて済むので、小さい順に探す。
    見つからなければ、この媒質では組めないという意味になる。
    """
    rows = truth_table(node, names)
    if not any(rows.values()):
        return []                                   # 常に 0。反応室が要らない
    # 使える項をすべて作る（変数は重複させない）
    products = []
    for size in range(0, max_literals + 1):
        for chosen in itertools.combinations(names, size):
            for signs in itertools.product((False, True), repeat=size):
                term = tuple(sorted(zip(chosen, signs)))
                products.append(term)

    def covers(term, bits):
        values = dict(zip(names, bits))
        return all(bool(values[v]) != neg for v, neg in term)

    ones = [b for b, v in rows.items() if v]
    zeros = [b for b, v in rows.items() if not v]
    for count in range(1, max_terms + 1):
        for combo in itertools.combinations(products, count):
            if any(any(covers(t, b) for t in combo) for b in zeros):
                continue
            if all(any(covers(t, b) for t in combo) for b in ones):
                return [list(t) for t in combo]
    raise ExprError(
        f"この式は反応室 {max_terms} 個・1 項 {max_literals} リテラルでは組めない")


def show_term(term):
    if not term:
        return "1"
    return " AND ".join(("NOT " if neg else "") + v for v, neg in term)
