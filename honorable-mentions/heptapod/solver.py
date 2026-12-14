#!/usr/bin/env python3
import time

class Timeout(Exception):
    pass

class Solver:

    def __init__(self, nvar, cons, first=()):
        self.nvar = nvar
        rows = []
        naes = []
        for law, vs in cons:
            vs = sorted(set(vs))
            if law == 'x':
                mask = 0
                for v in vs:
                    mask |= 1 << v
                rows.append((mask, 0))
            else:
                naes.append(vs)
        self.unsat = False
        pivot_rows = self.rref(rows)
        parent = list(range(nvar))
        polar = [0] * nvar
        forced = {}

        def find(v):
            p = 0
            while parent[v] != v:
                p ^= polar[v]
                v = parent[v]
            return (v, p)
        groups = {}
        for piv, (mask, const) in pivot_rows.items():
            sig = mask & ~(1 << piv)
            if sig == 0:
                forced[piv] = const
            else:
                groups.setdefault(sig, []).append((piv, const))
        for sig, members in groups.items():
            if sig & sig - 1 == 0:
                rep, rep_const = (sig.bit_length() - 1, 0)
            else:
                rep, rep_const = members[0]
            for piv, const in members:
                if piv != rep:
                    parent[piv] = rep
                    polar[piv] = const ^ rep_const
        parity_rows = rows
        self.map = [find(v) for v in range(nvar)]
        roots = sorted({r for r, _ in self.map})
        index = {r: i for i, r in enumerate(roots)}
        self.nroot = len(roots)
        self.map = [(index[r], p) for r, p in self.map]
        self.forced = {}
        for v, c in forced.items():
            r, p = self.map[v]
            if self.forced.get(r, c ^ p) != c ^ p:
                self.unsat = True
            self.forced[r] = c ^ p
        self.cons = []
        for mask, const in parity_rows:
            count = {}
            v = 0
            while mask:
                low = mask & -mask
                v = low.bit_length() - 1
                mask ^= low
                r, p = self.map[v]
                count[r] = count.get(r, 0) ^ 1
                const ^= p
            vs = [r for r, odd in count.items() if odd]
            if not vs:
                if const:
                    self.unsat = True
                continue
            self.cons.append(('x', vs, const))
        for vs in naes:
            lits = {}
            dead = False
            for v in vs:
                r, p = self.map[v]
                if lits.get(r, p) != p:
                    dead = True
                    break
                lits[r] = p
            if dead:
                continue
            if len(lits) < 2:
                self.unsat = True
                continue
            self.cons.append(('n', list(lits.items()), 0))
        self.occ = [[] for _ in range(self.nroot)]
        for ci, (law, vs, _) in enumerate(self.cons):
            for v in vs:
                self.occ[v if law == 'x' else v[0]].append(ci)
        order = [self.map[v][0] for v in first] + list(range(self.nroot))
        self.order = list(dict.fromkeys(order))

    @staticmethod
    def rref(rows):
        pivots = {}
        for mask, const in rows:
            while mask:
                low = mask & -mask
                col = low.bit_length() - 1
                if col in pivots:
                    pm, pc = pivots[col]
                    mask ^= pm
                    const ^= pc
                else:
                    pivots[col] = (mask, const)
                    break
        for col in sorted(pivots):
            pm, pc = pivots[col]
            for other in pivots:
                if other != col:
                    om, oc = pivots[other]
                    if om >> col & 1:
                        pivots[other] = (om ^ pm, oc ^ pc)
        return pivots

    def solve(self, fixed, deadline=None):
        if self.unsat:
            return None
        assign = [-1] * self.nroot
        trail = []
        queue = []
        ticks = 0

        def put(v, x):
            assign[v] = x
            trail.append(v)
            queue.append(v)

        def check(ci):
            law, vs, const = self.cons[ci]
            if law == 'x':
                par, unk = (const, -1)
                for v in vs:
                    x = assign[v]
                    if x < 0:
                        if unk >= 0:
                            return True
                        unk = v
                    else:
                        par ^= x
                if unk < 0:
                    return par == 0
                put(unk, par)
                return True
            seen0 = seen1 = False
            unk = None
            for v, p in vs:
                x = assign[v]
                if x < 0:
                    if unk is not None:
                        return True
                    unk = (v, p)
                elif x ^ p:
                    seen1 = True
                else:
                    seen0 = True
                if seen0 and seen1:
                    return True
            if unk is None:
                return False
            if seen0 or seen1:
                put(unk[0], (0 if seen1 else 1) ^ unk[1])
            return True

        def propagate():
            nonlocal ticks
            while queue:
                v = queue.pop()
                for ci in self.occ[v]:
                    if not check(ci):
                        queue.clear()
                        return False
                ticks += 1
                if deadline and ticks % 4096 == 0 and (time.time() > deadline):
                    raise Timeout
            return True
        for r, x in self.forced.items():
            put(r, x)
        for v, x in fixed.items():
            r, p = self.map[v]
            if assign[r] >= 0:
                if assign[r] != x ^ p:
                    return None
            else:
                put(r, x ^ p)
        if not propagate():
            return None
        for ci in range(len(self.cons)):
            if not check(ci):
                return None
        if not propagate():
            return None
        decisions = []
        order = self.order
        nxt = 0
        while True:
            while nxt < self.nroot and assign[order[nxt]] >= 0:
                nxt += 1
            if nxt >= self.nroot:
                return [assign[r] ^ p for r, p in self.map]
            decisions.append([nxt, 1, len(trail)])
            put(order[nxt], 0)
            while not propagate():
                while decisions and decisions[-1][1] == 2:
                    _, _, mark = decisions.pop()
                    for u in trail[mark:]:
                        assign[u] = -1
                    del trail[mark:]
                if not decisions:
                    return None
                d = decisions[-1]
                for u in trail[d[2]:]:
                    assign[u] = -1
                del trail[d[2]:]
                d[1] = 2
                put(order[d[0]], 1)
                nxt = min(nxt, d[0])

def backbone(solver, fixed, targets, deadline=None):
    sol = solver.solve(fixed, deadline)
    if sol is None:
        return None
    result = {}
    for v in targets:
        if v in fixed:
            result[v] = fixed[v]
        elif v in result:
            continue
        else:
            other = solver.solve({**fixed, v: 1 - sol[v]}, deadline)
            if other is None:
                result[v] = sol[v]
            else:
                for u in targets:
                    if u not in fixed and other[u] != sol[u]:
                        result[u] = None
    return result
