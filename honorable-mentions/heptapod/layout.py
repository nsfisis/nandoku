#!/usr/bin/env python3
import collections
import heapq
import math
import sys
import numpy as np
from fabric import BACKGROUND, Fabric, PALETTE, fingerprint
from solver import Solver, backbone
G = 24
WIRE = 3
BLOB = 4
NORMAL = 5
SUB = G / 5
XSTROKE = 2
XBLOB = 2

def set_tile(size):
    global G, WIRE, BLOB, SUB, XSTROKE, XBLOB, NORMAL
    G = size
    SUB = G / 5
    WIRE = max(3, round(G / 8))
    NORMAL = max(WIRE + 2, round(0.28 * G))
    BLOB = max(4, round(G / 6))
    XSTROKE = max(2, round(G / 12))
    XBLOB = max(2, round(G / 12))
N, E, S, W = (0, 1, 2, 3)
DIRS = {N: (-1, 0), E: (0, 1), S: (1, 0), W: (0, -1)}
OPP = {N: S, S: N, E: W, W: E}

class Netlist:

    def __init__(self):
        self.nnet = 0
        self.gates = []
        self.words = []
        self.zero = None

    def net(self):
        self.nnet += 1
        return self.nnet - 1

    def nets(self, k):
        return [self.net() for _ in range(k)]

    def gate(self, law, *nets):
        self.gates.append((law, list(nets)))

    def const0(self):
        zero = self.net()
        self.gate('x', zero)
        return zero

    def const1(self):
        one = self.net()
        self.gate('n', one, self.const0())
        return one

    def word(self, nets):
        self.words.append(list(nets))

    @classmethod
    def from_fabric(cls, fab, simplify=True):
        from heptapod import reading_plan
        from solver import Solver
        plan = reading_plan(fab)
        if plan.base_unsat:
            sys.exit('An unsatisfiable fabric cannot be redrawn')
        nvar, cons, bit_var = fab.constraints()
        ordered = plan.content_bits + [plan.punctuation_bits]
        words = [[bit_var[b] for b in w] for w in ordered]
        cons = [(law, list(dict.fromkeys(vs))) for law, vs in cons]
        if simplify:
            sv = Solver(nvar, cons)
            if all((p == 0 for _, p in sv.map)):
                root = [r for r, _ in sv.map]

                def rewrite(law, vs):
                    if law == 'x':
                        count = {}
                        for v in vs:
                            count[root[v]] = count.get(root[v], 0) ^ 1
                        return [v for v, odd in count.items() if odd]
                    return list(dict.fromkeys((root[v] for v in vs)))
                cons = [(law, rewrite(law, vs)) for law, vs in cons]
                cons = [(law, vs) for law, vs in cons if vs or law == 'n']
                cons = list(dict.fromkeys(((law, tuple(sorted(vs))) for law, vs in cons)))
                cons = [(law, list(vs)) for law, vs in cons]
                words = [[root[v] for v in w] for w in words]
                observed = {v for w in words for v in w}
                while True:
                    count = {}
                    for _, vs in cons:
                        for v in vs:
                            count[v] = count.get(v, 0) + 1
                    keep = []
                    dropped = False
                    for law, vs in cons:
                        private = [v for v in vs if count[v] == 1 and v not in observed]
                        if law == 'x' and private:
                            dropped = True
                            continue
                        keep.append((law, vs))
                    cons = keep
                    if not dropped:
                        break
                used = sorted({v for _, vs in cons for v in vs} | observed)
                index = {v: i for i, v in enumerate(used)}
                cons = [(law, [index[v] for v in vs]) for law, vs in cons]
                words = [[index[v] for v in w] for w in words]
                nvar = len(used)
        nl = cls()
        nl.nnet = nvar
        for law, nets in cons:
            if len(nets) > 4:
                sys.exit(f'A cell with {len(nets)} arms cannot be redrawn; a tile has four sides')
            nl.gates.append((law, nets))
        nl.words = words
        return nl

    def limit_fanout(self, limit=5):
        import collections
        uses = collections.defaultdict(list)
        for k, (law, nets) in enumerate(self.gates):
            for i, net in enumerate(nets):
                uses[net].append((k, i))
        for net, us in list(uses.items()):
            if len(us) <= limit:
                continue
            ncopies = -(-(len(us) - limit) // limit) + 1
            keep = max(1, limit - ncopies)
            rest = us[keep:]
            for start in range(0, len(rest), limit):
                copy = self.NOT(self.NOT(net))
                for k, i in rest[start:start + limit]:
                    self.gates[k][1][i] = copy

    def NOT(self, a):
        b = self.net()
        self.gate('n', a, b)
        return b

    def XOR(self, a, b):
        c = self.net()
        self.gate('x', a, b, c)
        return c

    def AND(self, a, b):
        c, u = (self.net(), self.net())
        z = self.const0()
        self.gate('n', c, u)
        self.gate('n', a, b, u)
        self.gate('n', a, z, u)
        self.gate('n', b, z, u)
        return c

    def OR(self, a, b):
        c, u = (self.net(), self.net())
        one = self.const1()
        self.gate('n', c, u)
        self.gate('n', a, b, u)
        self.gate('n', a, one, u)
        self.gate('n', b, one, u)
        return c

    def MUX(self, a, b, s):
        d, u, w = (self.net(), self.net(), self.net())
        self.gate('n', d, u)
        self.gate('n', a, b, u)
        self.gate('x', a, s, w)
        self.gate('n', a, u, w)
        self.gate('n', b, u, w)
        return d

    def HALF(self, a, b):
        return (self.XOR(a, b), self.AND(a, b))

    def FULL(self, a, b, c):
        s1, c1 = self.HALF(a, b)
        s, c2 = self.HALF(s1, c)
        return (s, self.OR(c1, c2))

    def ADD(self, xs, ys, carry_in=None):
        out = []
        c = carry_in
        for a, b in zip(xs, ys):
            if c is None:
                s, c = self.HALF(a, b)
            else:
                s, c = self.FULL(a, b, c)
            out.append(s)
        return (out, c)

class Tile:
    __slots__ = ('kind', 'law', 'net', 'sides', 'vertical')

    def __init__(self, kind, law=None, net=None):
        self.kind = kind
        self.law = law
        self.net = net
        self.sides = set()
        self.vertical = None

class Layout:

    def __init__(self, netlist, spacing=4, mark_shift=0, aspect=None, anchor=True):
        self.nl = netlist
        self.pad = 0
        self.bow = 0.0
        self.spacing = spacing
        if aspect is None:
            aspect = float(__import__('os').environ.get('HEPTAPOD_ASPECT', 3.0))
        self.anchor = anchor
        self.aspect = aspect
        self.mark_shift = mark_shift
        self.grid = {}
        self.pins = collections.defaultdict(list)
        self.rows = self.cols = 0
        self.crossings = 0
        self.mark_order = []
        self.ports = {}

    def place(self):
        import random
        nl = self.nl
        ng = len(nl.gates)
        sp = self.spacing
        nmarks = sum((len(w) for w in nl.words))
        top = 3 + max(4, min(nmarks, 12))
        per_band = max(1, int(math.ceil(math.sqrt(ng / 2) * self.aspect)))
        nrows = max(2, int(math.ceil(ng * 1.25 / per_band)))
        slots = [(top + row * sp, 3 + col * sp) for row in range(nrows) for col in range(per_band)]
        body_rows = top + nrows * sp + 3
        body_cols = 3 + per_band * sp + 3
        marks = sum((len(w) + 1 for w in nl.words))
        start = 3 + self.mark_shift
        self.cols = max(body_cols, start + marks + 2)
        self.rows = body_rows
        nets_of = [list(dict.fromkeys(nets)) for _, nets in nl.gates]
        gates_of = collections.defaultdict(list)
        for k, nets in enumerate(nets_of):
            for net in nets:
                gates_of[net].append(k)
        mark_uses = collections.Counter((net for w in nl.words for net in w))
        fixed = collections.defaultdict(list)
        self.direct_nets = set()
        direct = set()

        def direct_stack(net):
            gs = gates_of[net]
            if mark_uses[net] != 1 or len(gs) != 1 or gs[0] in direct:
                return None
            g = gs[0]
            law, gnets = (nl.gates[g][0], nets_of[g])
            if law == 'x' and gnets == [net]:
                return [(g, {N})]
            if law == 'n' and len(gnets) == 2:
                z = gnets[0] if gnets[1] == net else gnets[1]
                hs = [h for h in gates_of[z] if h != g]
                if len(hs) == 1 and nl.gates[hs[0]][0] == 'x' and (nets_of[hs[0]] == [z]) and (hs[0] not in direct) and (mark_uses[z] == 0):
                    return [(g, {N, S}), (hs[0], {N})]
            return None
        c = start
        for word in nl.words:
            for i, net in enumerate(word):
                t = Tile('mark', net=net)
                if i > 0:
                    t.sides.add(W)
                if i < len(word) - 1:
                    t.sides.add(E)
                self.grid[1, c] = t
                self.mark_order.append((1, c))
                stack = direct_stack(net)
                if stack:
                    t.sides.add(S)
                    for depth, (g, sides) in enumerate(stack):
                        tile = Tile('gate', law=nl.gates[g][0])
                        tile.sides = set(sides)
                        self.grid[2 + depth, c] = tile
                        direct.add(g)
                        self.direct_nets.update(nets_of[g])
                else:
                    self.ports[2, c] = (1, c)
                    self.pins[net].append((1, c))
                    fixed[net].append((1, c))
                c += 1
            c += 1
        anchored = []
        for r_, c_ in self.mark_order if self.anchor else []:
            net = self.grid[r_, c_].net
            if net in self.direct_nets or len(gates_of[net]) != 1:
                continue
            g = gates_of[net][0]
            if g not in anchored and g not in direct:
                anchored.append(g)
        routed_gates = [g for g in range(ng) if g not in direct]
        nrows_anchor = int(math.ceil(len(anchored) / per_band))
        nrows = max(2, nrows_anchor + int(math.ceil((len(routed_gates) - len(anchored)) * 1.25 / per_band)))
        slots = [(top + row * sp, 3 + col * sp) for row in range(nrows) for col in range(per_band)]
        body_rows = top + nrows * sp + 3
        self.rows = body_rows
        pos = [None] * ng
        fixed_gate = set(anchored) | direct
        for k, g in enumerate(anchored):
            row, col = (k % nrows_anchor, k // nrows_anchor)
            pos[g] = row * per_band + col
        taken = {pos[g] for g in anchored}
        free_slots = [s for s in range(len(slots)) if s not in taken]
        k = 0
        for g in routed_gates:
            if g in fixed_gate:
                continue
            pos[g] = free_slots[k]
            k += 1
        occupant = {s: g for g, s in enumerate(pos) if s is not None}
        movable = [g for g in routed_gates if g not in fixed_gate]
        gates_of = {net: [g for g in gs if g not in direct] for net, gs in gates_of.items() if net not in self.direct_nets}

        def hpwl(net, override=None):
            pts = list(fixed[net])
            for g in gates_of[net]:
                s = override.get(g, pos[g]) if override else pos[g]
                pts.append(slots[s])
            rs = [p[0] for p in pts]
            cs = [p[1] for p in pts]
            return max(rs) - min(rs) + (max(cs) - min(cs))
        rng = random.Random(1)
        total = sum((hpwl(n) for n in gates_of))
        total0 = total
        temp = 2.0 * sp
        iters = int(float(__import__('os').environ.get('HEPTAPOD_ANNEAL', 2000)) * max(1, len(movable)))
        for it in range(iters):
            if not movable:
                break
            g = rng.choice(movable)
            s = rng.randrange(len(slots))
            if s == pos[g]:
                continue
            h = occupant.get(s)
            if h is not None and h in fixed_gate:
                continue
            override = {g: s} if h is None else {g: s, h: pos[g]}
            touched = set(nets_of[g]) | (set(nets_of[h]) if h is not None else set())
            delta = sum((hpwl(n, override) - hpwl(n) for n in touched))
            if delta <= 0 or rng.random() < math.exp(-delta / temp):
                old = pos[g]
                pos[g] = s
                occupant[s] = g
                if h is None:
                    del occupant[old]
                else:
                    pos[h] = old
                    occupant[old] = h
                total += delta
            temp = max(0.05, temp * (1 - 3.0 / iters))
        self.ports = dict(self.ports)
        for k, (law, nets) in enumerate(nl.gates):
            if k in direct:
                continue
            r, c = slots[pos[k]]
            self.grid[r, c] = Tile('gate', law=law)
            for dr, dc in DIRS.values():
                self.ports[r + dr, c + dc] = (r, c)
            for net in nets_of[k]:
                self.pins[net].append((r, c))
        self.wirelength = total
        self.wirelength0 = total0
        self.stubs()

    def stubs(self):
        self.stub_nets = set()
        for net, pins in list(self.pins.items()):
            if len(pins) != 1:
                continue
            (r, c), = pins
            owner = self.grid[r, c]
            sides = [S] if owner.kind == 'mark' else [N, E, S, W]
            for d in sides:
                dr, dc = DIRS[d]
                q = (r + dr, c + dc)
                if q in self.grid or not self.inside(q) or (owner.kind == 'gate' and self.ports.get(q) != (r, c)):
                    continue
                t = Tile('wire', net=net)
                t.sides.add(OPP[d])
                self.grid[q] = t
                owner.sides.add(d)
                self.stub_nets.add(net)
                break
            else:
                sys.exit(f'Net {net} has no place for a stub')

    def route(self):
        single = [net for net, pins in self.pins.items() if len(pins) < 2 and net not in self.stub_nets]
        if single:
            sys.exit(f'Net with only one arm: {single}; unused nets are invalid')
        marks = {p for p, t in self.grid.items() if t.kind == 'mark'}

        def order(net):
            pins = self.pins[net]
            has_mark = any((p in marks for p in pins))
            return (0 if has_mark else 1, len(pins), net)
        queue = collections.deque(sorted((n for n, ps in self.pins.items() if len(ps) >= 2), key=order))
        self.laid = {}
        self.rips = collections.Counter()
        self.history = collections.Counter()
        budget = 10 * len(queue) + 100
        while queue:
            net = queue.popleft()
            if net in self.laid:
                self.ripup(net)
            victims = self.route_net(net)
            if victims is None:
                sys.exit(f'Net {net} cannot be routed')
            for v in victims:
                self.rips[v] += 1
                if self.rips[v] > 60:
                    sys.exit(f'Net {v} was peeled {self.rips[v]} times; routing did not converge')
                self.ripup(v)
                if v not in queue:
                    queue.append(v)
            budget -= 1
            if budget < 0:
                sys.exit('Routing did not converge')

    def route_net(self, net):
        pins = self.pins[net]
        victims = set()
        tree = {pins[0]}
        self.laid.setdefault(net, [])
        for p in pins[1:]:
            path = self.bfs(net, p, tree, ripping=False)
            if path is None:
                path = self.bfs(net, p, tree, ripping=True)
                if path is None:
                    self.failure = (net, p, set(tree))
                    return None
                for q in path:
                    t = self.grid.get(q)
                    if t is None:
                        continue
                    if t.kind == 'wire' and t.net != net:
                        victims.add(t.net)
                    elif t.kind == 'cross':
                        victims.update({t.net, t.vertical} - {net})
                for v in victims:
                    if v in self.laid:
                        self.ripup(v)
            self.lay(net, path)
            for q in path:
                t = self.grid[q]
                if t.kind == 'wire' and t.net == net:
                    tree.add(q)
                else:
                    tree.discard(q)
        return victims

    def ripup(self, net):
        for cell, sides in self.laid.pop(net, []):
            self.history[cell] += 1
            t = self.grid.get(cell)
            if t is None:
                continue
            if t.kind == 'cross' and net in (t.net, t.vertical):
                other_vertical = t.net == net
                t.kind = 'wire'
                t.net = t.vertical if other_vertical else t.net
                t.vertical = None
                t.sides = {N, S} if other_vertical else {E, W}
                self.crossings -= 1
            elif t.kind == 'wire' and t.net == net:
                t.sides -= sides
                if not t.sides:
                    del self.grid[cell]
            elif t.kind in ('gate', 'mark'):
                t.sides -= sides

    def inside(self, p):
        return 0 <= p[0] < self.rows and 0 <= p[1] < self.cols
    COST_EMPTY = 1.0
    COST_OWN = 0.2
    COST_TURN = 0.5
    COST_CROSS = float(__import__('os').environ.get('HEPTAPOD_COST_CROSS', 12.0))
    COST_RIP = 40.0
    COST_HISTORY = 1.0

    def bfs(self, net, start, targets, ripping=False, trace=None):
        import heapq
        cols = self.cols
        start_owner = start if self.grid[start].kind in ('gate', 'mark') else None

        def enc(cell, crossing):
            return (cell[0] * cols + cell[1]) * 5 + (0 if crossing is None else crossing + 1)
        s0 = enc(start, None)
        dist = {s0: 0.0}
        prev = {s0: -1}
        heap = [(0.0, s0)]
        tick = 0
        while heap:
            cost, state = heapq.heappop(heap)
            if cost > dist[state]:
                continue
            cell, k = divmod(state, 5)
            cur = divmod(cell, cols)
            crossing = None if k == 0 else k - 1
            if trace is not None:
                trace.add(cur)
            here = self.grid.get(cur)
            owner = self.ports.get(cur)
            for d, (dr, dc) in DIRS.items():
                if crossing is not None and d != crossing:
                    continue
                nxt = (cur[0] + dr, cur[1] + dc)
                if not self.inside(nxt):
                    continue
                if here is not None and here.kind == 'mark' and (d != S):
                    continue
                if crossing is None and owner is not None and (owner != start_owner) and (nxt != owner):
                    continue
                t = self.grid.get(nxt)
                nowner = self.ports.get(nxt)
                extra = self.COST_HISTORY * self.history[nxt]
                foreign_port = nowner is not None and nowner != start_owner and (nowner not in targets)
                options = []
                if t is None or (t.kind == 'wire' and t.net == net):
                    if t is None and foreign_port:
                        continue
                    options.append((enc(nxt, None), (self.COST_EMPTY if t is None else self.COST_OWN) + extra))
                elif t.kind in ('gate', 'mark'):
                    if nxt not in targets or crossing is not None:
                        continue
                    if t.kind == 'mark' and d != N:
                        continue
                    end = enc(nxt, None)
                    prev[end] = state
                    return self.path(prev, end)
                else:
                    if t.kind == 'wire' and t.sides in ({N, S}, {E, W}) and (d not in t.sides):
                        beyond = (nxt[0] + dr, nxt[1] + dc)
                        b = self.grid.get(beyond)
                        if self.inside(beyond) and (not (b is not None and b.kind in ('gate', 'mark'))):
                            options.append((enc(nxt, d), self.COST_CROSS + extra))
                    if ripping and t.kind in ('wire', 'cross') and (not foreign_port):
                        options.append((enc(nxt, None), self.COST_RIP * (1 + self.history[nxt]) + extra))
                for new_state, step in options:
                    new = cost + step
                    if new < dist.get(new_state, math.inf):
                        dist[new_state] = new
                        prev[new_state] = state
                        if new_state % 5 == 0 and nxt in targets:
                            return self.path(prev, new_state)
                        heapq.heappush(heap, (new, new_state))
        return None

    def path(self, prev, end):
        out = [end]
        while prev[out[-1]] != -1:
            out.append(prev[out[-1]])
        return [divmod(s // 5, self.cols) for s in out[::-1]]

    def lay(self, net, path):
        laid = self.laid.setdefault(net, [])
        for i, p in enumerate(path):
            t = self.grid.get(p)
            if t is None:
                t = Tile('wire', net=net)
                self.grid[p] = t
            before = side(p, path[i - 1]) if i > 0 else None
            after = side(p, path[i + 1]) if i < len(path) - 1 else None
            if t.kind == 'wire' and t.net != net:
                t.kind = 'cross'
                self.crossings += 1
                if before in (N, S):
                    t.vertical = net
                else:
                    t.vertical, t.net = (t.net, net)
            added = {s for s in (before, after) if s is not None}
            t.sides |= added
            laid.append((p, added))

    def compact(self):
        changed = True
        while changed:
            changed = False
            for axis, straight in ((0, {N, S}), (1, {E, W})):
                by = collections.defaultdict(list)
                for p, t in self.grid.items():
                    by[p[axis]].append(t)
                size = self.rows if axis == 0 else self.cols
                removable = [k for k in range(size) if all((t.kind == 'wire' and t.sides == straight for t in by.get(k, [])))]
                if not removable:
                    continue
                drop = set(removable)
                new_index = {}
                j = 0
                for k in range(size):
                    if k not in drop:
                        new_index[k] = j
                        j += 1
                grid = {}
                for (r, c), t in self.grid.items():
                    if (r if axis == 0 else c) in drop:
                        continue
                    grid[(new_index[r], c) if axis == 0 else (r, new_index[c])] = t
                self.grid = grid
                if axis == 0:
                    self.rows = j
                    self.mark_order = [(new_index[r], c) for r, c in self.mark_order]
                else:
                    self.cols = j
                    self.mark_order = [(r, new_index[c]) for r, c in self.mark_order]
                changed = True

    def render(self, style='circuit', seed=0, warp=None, hand_profile='mixed', pressure_profile='restrained', joint_profile='plain', bow=0.0, curve_mode='catmull', gate_profile='plain'):
        import random
        brush = style == 'brush'
        hand = style in ('hand', 'brush')
        self.bow = bow
        self.curve_mode = curve_mode
        self.bezier_branches = 0
        self.bezier_segments = 0
        curved = hand
        rng = random.Random(seed)
        h, w = (self.rows * G, self.cols * G)
        self.pad = pad = int(math.ceil(getattr(warp, 'pad', 0) / G)) * G if warp else 0
        img = np.empty((h + 2 * pad, w + 2 * pad, 3), np.uint8)
        img[:] = BACKGROUND
        if warp:

            def W(x, y):
                wx, wy = warp(x, y)
                return (wx + pad, wy + pad)
        else:

            def W(x, y):
                return (x, y)
        protect = []
        order = {'gate': 0, 'mark': 0, 'cross': 1, 'wire': 2}
        for (r, c), t in sorted(self.grid.items(), key=lambda kv: order[kv[1].kind]):
            cx, cy = (c * G + G / 2, r * G + G / 2)
            if t.kind == 'wire' and hand:
                continue
            if t.kind == 'wire':
                ends, to_mark = ({}, {})
                for d in t.sides:
                    dr, dc = DIRS[d]
                    nb = self.grid.get((r + dr, c + dc))
                    to_mark[d] = nb is not None and nb.kind == 'mark'
                    ex, ey = edge(cx, cy, d)
                    ends[d] = (ex - dc * WIRE / 2, ey - dr * WIRE / 2) if to_mark[d] else (ex, ey)
                if curved and len(t.sides) == 2:
                    a, b = (ends[d] for d in sorted(t.sides))
                    jx, jy = (rng.uniform(-0.2, 0.2) * G, rng.uniform(-0.2, 0.2) * G)
                    curve(img, a, (cx + jx, cy + jy), b, PALETTE['o'], WIRE, warp=W)
                else:
                    jx, jy = (rng.uniform(-0.15, 0.15) * G, rng.uniform(-0.15, 0.15) * G) if curved else (0, 0)
                    for d in t.sides:
                        curve(img, ends[d], (cx + jx, cy + jy), (cx + jx, cy + jy), PALETTE['o'], WIRE, warp=W)
                for d in t.sides:
                    dr, dc = DIRS[d]
                    ex, ey = edge(cx, cy, d)
                    if to_mark[d]:
                        bar(img, *W(ex, ey), *W(ex - dc * (WIRE + 1), ey - dr * (WIRE + 1)), PALETTE['o'], WIRE)
                        continue
                    e = W(ex, ey)
                    q = W(ex - dc * 4, ey - dr * 4)
                    ux, uy = (e[0] - q[0], e[1] - q[1])
                    ln = math.hypot(ux, uy) or 1.0
                    ux, uy = (ux / ln, uy / ln)
                    hl = WIRE / 2 + 2
                    disc(img, *e, WIRE / 2 + 1.2, PALETTE['o'])
                    stroke(img, e[0] - uy * hl, e[1] + ux * hl, e[0] + uy * hl, e[1] - ux * hl, PALETTE['o'], WIRE)
            elif t.kind == 'gate' and gate_profile not in ('plain', 'fixed'):
                color = PALETTE[t.law]
                if curved:
                    rng.uniform(-0.12, 0.12)
                    rng.uniform(-0.12, 0.12)
                salt = r * 73856093 ^ c * 19349663 ^ (0 if t.law == 'x' else 83492791)
                gate_rng = random.Random(seed ^ salt & 4294967295)
                to_mark = set()
                for d in t.sides:
                    dr, dc = DIRS[d]
                    nb = self.grid.get((r + dr, c + dc))
                    if nb is not None and nb.kind == 'mark':
                        to_mark.add(d)
                paint_gate_cell(img, cx, cy, t.sides, color, gate_rng, W, gate_profile, to_mark)
            elif t.kind in ('gate', 'mark'):
                color = PALETTE[t.law] if t.kind == 'gate' else PALETTE['@']
                move_gate = curved and t.kind == 'gate' and (gate_profile != 'fixed')
                jx, jy = (rng.uniform(-0.12, 0.12) * G, rng.uniform(-0.12, 0.12) * G) if move_gate else (0, 0)
                arm = WIRE
                for d in t.sides:
                    dr, dc = DIRS[d]
                    e = edge(cx, cy, d)
                    nb = self.grid.get((r + dr, c + dc))
                    if t.kind == 'mark' or (nb is not None and nb.kind == 'mark'):
                        bar(img, *W(cx + jx, cy + jy), *W(*e), color, arm)
                    else:
                        curve(img, (cx + jx, cy + jy), e, e, color, arm, warp=W)
                disc(img, *W(cx + jx, cy + jy), max(BLOB, arm / 2 + 2), color)
            elif t.kind == 'cross':
                crossover(img, cx, cy, warp=W)
                x0, y0 = W(cx - G / 2, cy - G / 2)
                protect.append((int(y0) - 2, int(y0) + G + 4, int(x0) - 2, int(x0) + G + 4))
        self.dirmap = None
        if hand:
            self.dirmap = np.full(img.shape[:2], 255, np.uint8)
            paths = self.reroute_hand_strokes(self.strokes(), hand_profile, seed)
            joint_styles = plan_hand_joints(paths, seed, joint_profile) if joint_profile.startswith('bold_') else None
            for net, pts, ends, cap in paths:
                paint_hand_stroke(img, pts, ends, cap, PALETTE['o'], rng.randrange(1 << 30), W, self.dirmap if brush else None, brush, hand_profile, pressure_profile, joint_profile, joint_styles)
            if joint_profile != 'plain':
                paint_hand_joints(img, paths, PALETTE['o'], seed, W, joint_profile, joint_styles)
            for (r, c), t in self.grid.items():
                if t.kind == 'wire' and len(t.sides) > 2:
                    cx, cy = (c * G + G / 2, r * G + G / 2)
                    for d in t.sides:
                        stroke(img, *W(cx, cy), *W(*edge(cx, cy, d)), PALETTE['o'], WIRE)
                    disc(img, *W(cx, cy), WIRE / 2 + 1.0, PALETTE['o'])
        return prune(img, protect)

    def strokes(self):

        def other(p, net):
            t = self.grid.get(p)
            return t is not None and (t.kind != 'wire' or t.net != net)
        component = {}
        cid = 0
        for start, tile in self.grid.items():
            if tile.kind != 'wire' or start in component:
                continue
            component[start] = cid
            stack = [start]
            while stack:
                here = stack.pop()
                ht = self.grid[here]
                for d in ht.sides:
                    dr, dc = DIRS[d]
                    nxt = (here[0] + dr, here[1] + dc)
                    nt = self.grid.get(nxt)
                    if nt is not None and nt.kind == 'wire' and (nt.net == ht.net) and (nxt not in component):
                        component[nxt] = cid
                        stack.append(nxt)
            cid += 1
        pair = {}
        for p, t in self.grid.items():
            if t.kind != 'wire':
                continue
            used = set()
            for d in sorted(t.sides):
                if d in used or OPP[d] not in t.sides or OPP[d] in used:
                    continue
                pair[p, d], pair[p, OPP[d]] = (OPP[d], d)
                used |= {d, OPP[d]}
            rest = [d for d in sorted(t.sides) if d not in used]
            for i in range(0, len(rest) - 1, 2):
                pair[p, rest[i]], pair[p, rest[i + 1]] = (rest[i + 1], rest[i])
                used |= {rest[i], rest[i + 1]}
            for d in t.sides:
                pair.setdefault((p, d), None)

        def cap_at(p, net):
            lim = G - 3.0
            for d, (dr, dc) in DIRS.items():
                if other((p[0] + dr, p[1] + dc), net):
                    lim = min(lim, G / 2 - 3)
                elif other((p[0] + 2 * dr, p[1] + 2 * dc), net):
                    lim = min(lim, G - 3.0)
            for dr in (-1, 1):
                for dc in (-1, 1):
                    if other((p[0] + dr, p[1] + dc), net):
                        lim = min(lim, G * 0.707 - 3)
            return max(WIRE / 2 + 1, lim)
        seen, out = (set(), [])
        heads = [(p, d) for p, t in self.grid.items() if t.kind == 'wire' for d in t.sides if other((p[0] + DIRS[d][0], p[1] + DIRS[d][1]), t.net) or pair[p, d] is None]
        rest = [(p, d) for p, t in self.grid.items() if t.kind == 'wire' for d in t.sides]
        for p, d in heads + rest:
            if (p, d) in seen:
                continue
            pts, caps, ends = ([], [], [])
            q, din = (p, d)
            while True:
                seen.add((q, din))
                net = self.grid[q].net
                cx, cy = (q[1] * G + G / 2, q[0] * G + G / 2)
                room = cap_at(q, net)
                if not pts:
                    pts.append(edge(cx, cy, din))
                    caps.append(room)
                    ends.append(self.end_kind(q, din))
                pts.append((cx, cy))
                caps.append(room)
                dout = pair.get((q, din))
                if dout is None or (q, dout) in seen:
                    ends.append('open')
                    break
                seen.add((q, dout))
                pts.append(edge(cx, cy, dout))
                caps.append(room)
                dr, dc = DIRS[dout]
                nxt = (q[0] + dr, q[1] + dc)
                if other(nxt, net):
                    ends.append(self.end_kind(q, dout))
                    break
                q, din = (nxt, OPP[dout])
            if len(pts) >= 2:
                out.append((component[p], pts, ends, caps))
        return out

    def reroute_hand_strokes(self, strokes, profile_name, seed):
        mode = HAND_PROFILES[profile_name]['route']
        groups = collections.defaultdict(list)
        for item in strokes:
            groups[item[0]].append(item)
        owner_cells = collections.defaultdict(set)
        for owner, pts, _, _ in strokes:
            for p in self.stroke_cells(pts):
                t = self.grid.get(p)
                if t is not None and t.kind == 'wire':
                    owner_cells[owner].add(p)
        occupied = {p: owner for owner, cells in owner_cells.items() for p in cells}
        fixed = {p for p, t in self.grid.items() if t.kind != 'wire'}
        rng = np.random.default_rng(seed ^ 20903)
        nets = list(groups)
        rng.shuffle(nets)
        result = []
        rerouted = 0
        for net in nets:
            original_cells = set(owner_cells[net])
            for p in original_cells:
                del occupied[p]
            ports = []
            for r, c in original_cells:
                t = self.grid[r, c]
                cx, cy = (c * G + G / 2, r * G + G / 2)
                for d in t.sides:
                    dr, dc = DIRS[d]
                    other = self.grid.get((r + dr, c + dc))
                    if other is not None and other.kind != 'wire':
                        ports.append(((r, c), d, self.end_kind((r, c), d), edge(cx, cy, d)))
            terminals = list(dict.fromkeys((p for p, _, _, _ in ports)))
            rng.shuffle(terminals)
            made, claimed, failed = ([], set(), not terminals)
            if terminals:
                tree = {terminals[0]}
                anchors = {terminals[0]}
                remaining = terminals[1:]
                while remaining and (not failed):
                    start = remaining.pop()
                    candidates = sorted(anchors, key=lambda q: abs(q[0] - start[0]) + abs(q[1] - start[1]))[:24]
                    path = None
                    for goal in candidates:
                        path = self.freehand_tile_path(start, goal, net, occupied, fixed, mode, rng)
                        if path is not None:
                            break
                    if path is None:
                        failed = True
                        break
                    tree.update(path)
                    anchors.add(start)
                    if self.curve_mode == 'bezier':
                        pts, rooms = self.bezier_corridor_curve(path, net, occupied, fixed, rng, self.bow)
                    else:
                        pts, rooms = self.corridor_curve(path, net, occupied, fixed, rng, self.bow)
                    tree.update(self.stroke_cells(pts))
                    if len(pts) >= 2:
                        made.append((net, pts, ['open', 'open'], rooms))
                claimed = tree
                if not failed:
                    room = max(WIRE / 2 + 1, G / 2 - 4)
                    for (r, c), _, kind, contact in ports:
                        center = (c * G + G / 2, r * G + G / 2)
                        made.append((net, [contact, center], [kind, 'open'], [WIRE, room]))
            if failed:
                for p in original_cells:
                    occupied[p] = net
                result.extend(groups[net])
            else:
                for p in claimed:
                    occupied[p] = net
                result.extend(made)
                rerouted += len(made)
        self.hand_rerouted = rerouted
        return result

    @staticmethod
    def stroke_span(pts):
        p = np.asarray(pts, float)
        return float(np.hypot(*(p[1:] - p[:-1]).T).sum()) if len(p) > 1 else 0.0

    @staticmethod
    def stroke_cells(pts):
        p = np.asarray(pts, float)
        out = set()
        for a, b in zip(p, p[1:]):
            n = max(1, int(np.linalg.norm(b - a) / (G / 4)))
            for t in np.linspace(0, 1, n + 1):
                x, y = a * (1 - t) + b * t
                out.add((min(max(int(y // G), 0), 10 ** 9), min(max(int(x // G), 0), 10 ** 9)))
        return out

    def corridor_curve(self, tiles, net, occupied, fixed, rng, bow=0.55):
        onpath = set(tiles)

        def ok(p):
            if p in onpath:
                return True
            if not self.inside(p) or p in fixed:
                return False
            if any(((p[0] + dr, p[1] + dc) in fixed for dr in (-1, 0, 1) for dc in (-1, 0, 1))):
                return False
            return not (p in occupied and occupied[p] != net)
        P = np.array([(c * G + G / 2, r * G + G / 2) for r, c in tiles], float)
        if len(P) < 2:
            return ([tuple(q) for q in P], [max(WIRE / 2 + 1, G / 2 - 4)] * len(P))
        rows = [r for r, _ in tiles]
        cols = [c for _, c in tiles]
        lo = (min(rows) - 5, min(cols) - 5)
        hi = (max(rows) + 5, max(cols) + 5)
        dist = {}
        front = []
        for r in range(lo[0], hi[0] + 1):
            for c in range(lo[1], hi[1] + 1):
                if not ok((r, c)):
                    dist[r, c] = 0
                    front.append((r, c))
        for step in range(1, 5):
            nxt = []
            for r, c in front:
                for dr in (-1, 0, 1):
                    for dc in (-1, 0, 1):
                        q = (r + dr, c + dc)
                        if lo[0] <= q[0] <= hi[0] and lo[1] <= q[1] <= hi[1] and (q not in dist):
                            dist[q] = step
                            nxt.append(q)
            front = nxt
        if not front and (not dist):
            dist = {}

        def dist_at(q):
            return dist.get((int(q[1] // G), int(q[0] // G)), 4)
        margin = 2.2 * WIRE + 3.0

        def allow(q):
            return min(2.4 * G, max(0.0, (dist_at(q) - 1) * G + G / 2 - margin))

        def clear_seg(a, b):
            n = max(2, int(math.hypot(b[0] - a[0], b[1] - a[1]) / (G / 3)) + 1)
            for t in range(n + 1):
                q = (a[0] + (b[0] - a[0]) * t / n, a[1] + (b[1] - a[1]) * t / n)
                if not ok((int(q[1] // G), int(q[0] // G))):
                    return False
            return True
        keep, i = ([P[0]], 0)
        while i < len(P) - 1:
            j = len(P) - 1
            while j > i + 1 and (not clear_seg(P[i], P[j])):
                j -= 1
            keep.append(P[j])
            i = j

        def build_curve(strength):
            ctrl = [tuple(keep[0])]
            for a, b in zip(keep, keep[1:]):
                dx, dy = (b[0] - a[0], b[1] - a[1])
                ln = math.hypot(dx, dy)
                if ln > 1.6 * G:
                    ux, uy = (-dy / ln, dx / ln)
                    sign = 1.0 if rng.random() < 0.5 else -1.0
                    for t in (0.34, 0.66):
                        mid = (a[0] + dx * t, a[1] + dy * t)
                        amp = sign * strength * min(ln * rng.uniform(0.1, 0.24), allow(mid))
                        ctrl.append((mid[0] + ux * amp, mid[1] + uy * amp))
                        if rng.random() < 0.35:
                            sign = -sign
                ctrl.append(tuple(b))
            return np.asarray(catmull(ctrl, max(3, int(G / 4))), float)

        def clamp(Q):
            out = np.empty_like(Q)
            for k, q in enumerate(Q):
                seg = P[1:] - P[:-1]
                ln2 = np.maximum((seg ** 2).sum(1), 1e-09)
                t = np.clip(((q - P[:-1]) * seg).sum(1) / ln2, 0, 1)
                foot = P[:-1] + seg * t[:, None]
                d = np.hypot(*(q - foot).T)
                j = int(d.argmin())
                lim = allow(foot[j])
                if d[j] <= lim:
                    out[k] = q
                else:
                    out[k] = foot[j] + (q - foot[j]) * (lim / max(d[j], 1e-09))
            return out
        Q = P
        for attempt in range(4):
            cand = clamp(build_curve(bow * 0.6 ** attempt))
            if all((ok((int(q[1] // G), int(q[0] // G))) for q in cand)):
                Q = cand
                break
        rooms = [max(WIRE / 2 + 1, min(G - 3.0, (dist_at(q) - 0.5) * G - 2)) for q in Q]
        return ([tuple(q) for q in Q], rooms)

    def bezier_corridor_curve(self, tiles, net, occupied, fixed, rng, bow=1.2):
        onpath = set(tiles)

        def ok_tile(p):
            if p in onpath:
                return True
            if not self.inside(p) or p in fixed:
                return False
            if any(((p[0] + dr, p[1] + dc) in fixed for dr in (-1, 0, 1) for dc in (-1, 0, 1))):
                return False
            return not (p in occupied and occupied[p] != net)
        P = np.asarray([(c * G + G / 2, r * G + G / 2) for r, c in tiles], float)
        if len(P) < 2:
            room = max(WIRE / 2 + 1, G / 2 - 4)
            return ([tuple(q) for q in P], [room] * len(P))

        def sample(a, c1, c2, b):
            length = np.linalg.norm(c1 - a) + np.linalg.norm(c2 - c1) + np.linalg.norm(b - c2)
            n = max(8, int(length / (G / 7)) + 1)
            t = np.linspace(0.0, 1.0, n)[:, None]
            return (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * c1 + 3 * (1 - t) * t ** 2 * c2 + t ** 3 * b

        def valid(Q):
            return all((ok_tile((int(q[1] // G), int(q[0] // G))) for q in Q))

        def chord_distance(points, a, b):
            d = b - a
            ln = np.linalg.norm(d)
            if ln < 1e-09:
                return np.linalg.norm(points - a, axis=1)
            return np.abs((points[:, 0] - a[0]) * d[1] - (points[:, 1] - a[1]) * d[0]) / ln
        pieces = []

        def fit(i, j, depth=0):
            a, b = (P[i], P[j])
            d = b - a
            ln = np.linalg.norm(d)
            if j <= i + 1 or ln < 1e-06:
                pieces.append(np.vstack((a, b)))
                return
            guide = P[i:j + 1]
            away = chord_distance(guide, a, b)
            far = int(np.argmax(away))
            if away[far] > 1.35 * G and 1 <= far < len(guide) - 1 and (depth < 8):
                k = i + far
                fit(i, k, depth + 1)
                fit(k, j, depth + 1)
                return
            normal = np.array((-d[1], d[0])) / ln
            max_amp = min(0.24 * ln, max(0.45 * G, bow * G))
            trials = []
            for shrink in (1.0, 0.78, 0.58, 0.38, 0.2, 0.0):
                amp = max_amp * shrink
                order = [(1, 1), (-1, -1), (1, -1), (-1, 1)]
                rng.shuffle(order)
                for s1, s2 in order:
                    h1 = rng.uniform(0.25, 0.39)
                    h2 = rng.uniform(0.61, 0.76)
                    c1 = a + d * h1 + normal * amp * s1
                    c2 = a + d * h2 + normal * amp * s2
                    trials.append((c1, c2))
            for c1, c2 in trials:
                Q = sample(a, c1, c2, b)
                if valid(Q):
                    pieces.append(Q)
                    return
            turn = []
            for k in range(i + 1, j):
                u, v = (P[k] - P[k - 1], P[k + 1] - P[k])
                un, vn = (np.linalg.norm(u), np.linalg.norm(v))
                turn.append(0.0 if un * vn < 1e-09 else 1 - float(np.dot(u, v) / (un * vn)))
            k = i + 1 + int(np.argmax(turn)) if turn and max(turn) > 0.05 else (i + j) // 2
            if k <= i or k >= j or depth >= 10:
                pieces.append(guide)
            else:
                fit(i, k, depth + 1)
                fit(k, j, depth + 1)
        fit(0, len(P) - 1)
        self.bezier_branches += 1
        self.bezier_segments += len(pieces)
        Q = np.vstack([q if k == 0 else q[1:] for k, q in enumerate(pieces)])
        Q[0], Q[-1] = (P[0], P[-1])

        def clearance(q):
            p = (int(q[1] // G), int(q[0] // G))
            for radius in range(4):
                if any((not ok_tile((p[0] + dr, p[1] + dc)) for dr in range(-radius, radius + 1) for dc in range(-radius, radius + 1))):
                    return radius
            return 4
        rooms = [max(WIRE / 2 + 1, min(G - 3.0, (clearance(q) - 0.5) * G - 2)) for q in Q]
        return ([tuple(q) for q in Q], rooms)

    def freehand_tile_path(self, start, goal, net, occupied, fixed, mode, rng):
        if start == goal:
            return [start]

        def blocked(p):
            if p == start or p == goal:
                return False
            near_fixed = any(((p[0] + dr, p[1] + dc) in fixed for dr in (-1, 0, 1) for dc in (-1, 0, 1)))
            return not self.inside(p) or p in fixed or near_fixed or (p in occupied and occupied[p] != net)
        salt = int(rng.integers(1 << 30))

        def grain(r, c):
            z = r * 73856093 ^ c * 19349663 ^ salt
            z = (z ^ z >> 13) * 1274126177
            return ((z ^ z >> 16) & 65535) / 65535.0

        def heuristic(p):
            dr, dc = (abs(goal[0] - p[0]), abs(goal[1] - p[1]))
            return max(dr, dc) + (math.sqrt(2) - 1) * min(dr, dc)
        first = (start, (0, 0))
        dist, prev = ({first: 0.0}, {first: None})
        heap = [(heuristic(start), 0.0, first)]
        found = None
        directions = ((-1, 0), (-1, 1), (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1))
        while heap:
            _, cost, state = heapq.heappop(heap)
            p, old = state
            if cost != dist.get(state):
                continue
            if p == goal:
                found = state
                break
            for d in directions:
                nxt = (p[0] + d[0], p[1] + d[1])
                if blocked(nxt):
                    continue
                if d[0] and d[1]:
                    if blocked((p[0] + d[0], p[1])) or blocked((p[0], p[1] + d[1])):
                        continue
                step = math.sqrt(2) if d[0] and d[1] else 1.0
                turn = 0.0 if old in ((0, 0), d) else 1.0
                if mode == 'flow':
                    step += 0.85 * turn + 0.1 * grain(*nxt)
                    hscale = 0.9
                elif mode == 'snake':
                    wave = 0.5 + 0.5 * math.sin(nxt[0] * 0.73 + nxt[1] * 0.41 + salt * 0.0001)
                    step *= 0.28 + 1.35 * wave
                    step += 0.08 * turn + 0.22 * grain(*nxt)
                    hscale = 0.22
                else:
                    step += 0.1 * turn + 0.08 * grain(*nxt)
                    hscale = 1.0
                new = cost + step
                ns = (nxt, d)
                if new < dist.get(ns, math.inf):
                    dist[ns], prev[ns] = (new, state)
                    heapq.heappush(heap, (new + hscale * heuristic(nxt), new, ns))
        if found is None:
            return None
        path = []
        while found is not None:
            path.append(found[0])
            found = prev[found]
        path.reverse()
        return path

    def end_kind(self, p, d):
        dr, dc = DIRS[d]
        t = self.grid.get((p[0] + dr, p[1] + dc))
        return t.kind if t is not None and t.kind in ('mark', 'cross', 'gate') else 'joint'

    def expected(self):
        routed = {net for net, pins in self.pins.items() if len(pins) >= 2} | self.direct_nets | self.stub_nets
        cons = [(law, len({n for n in nets if n in routed})) for law, nets in self.nl.gates]
        cons += [('x', 3)] * (3 * self.crossings)
        return (len(routed) + 3 * self.crossings, sorted(cons), sorted((len(w) for w in self.nl.words)))

def prune(img, protect=(), rounds=6):
    keep = np.zeros(img.shape[:2], bool)
    for y0, y1, x0, x1 in protect:
        keep[max(0, y0):y1, max(0, x0):x1] = True
    for _ in range(rounds):
        changed = False
        for key, color in PALETTE.items():
            if key == 'o':
                continue
            m = (img == color).all(axis=2)
            if not m.any():
                continue
            n = np.zeros(m.shape, np.int8)
            n[:, 1:] += m[:, :-1]
            n[:, :-1] += m[:, 1:]
            n[1:, :] += m[:-1, :]
            n[:-1, :] += m[1:, :]
            weak = m & (n < 2) & ~keep
            if weak.any():
                img[weak] = BACKGROUND
                changed = True
        if not changed:
            break
    return img

def curve(img, a, ctrl, b, color, width, steps=8, warp=None):
    pts = []
    for i in range(steps + 1):
        t = i / steps
        x = (1 - t) ** 2 * a[0] + 2 * (1 - t) * t * ctrl[0] + t * t * b[0]
        y = (1 - t) ** 2 * a[1] + 2 * (1 - t) * t * ctrl[1] + t * t * b[1]
        pts.append(warp(x, y) if warp else (x, y))
    for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
        stroke(img, x0, y0, x1, y1, color, width)

def side(p, q):
    return {(-1, 0): N, (0, 1): E, (1, 0): S, (0, -1): W}[q[0] - p[0], q[1] - p[1]]

def edge(cx, cy, d):
    dr, dc = DIRS[d]
    return (cx + dc * G / 2, cy + dr * G / 2)

def disc(img, cx, cy, r, color):
    y0, y1 = (max(0, int(cy - r - 1)), min(img.shape[0], int(cy + r + 2)))
    x0, x1 = (max(0, int(cx - r - 1)), min(img.shape[1], int(cx + r + 2)))
    if y0 >= y1 or x0 >= x1:
        return
    ys, xs = np.mgrid[y0:y1, x0:x1]
    m = (xs + 0.5 - cx) ** 2 + (ys + 0.5 - cy) ** 2 <= r * r
    img[y0:y1, x0:x1][m] = color

def catmull(points, per_seg=6):
    if len(points) < 2:
        return list(points)
    p = [points[0]] + list(points) + [points[-1]]
    out = [points[0]]
    for i in range(len(p) - 3):
        p0, p1, p2, p3 = (np.asarray(q, float) for q in p[i:i + 4])
        for k in range(1, per_seg + 1):
            t = k / per_seg
            t2, t3 = (t * t, t * t * t)
            q = 0.5 * (2 * p1 + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 + (-p0 + 3 * p1 - 3 * p2 + p3) * t3)
            out.append((float(q[0]), float(q[1])))
    return out

def smooth_path(P, win):
    if win < 3 or len(P) < 3:
        return (P, np.zeros(len(P)))
    k = np.ones(win) / win
    pad = win // 2
    Q = np.empty_like(P)
    for j in (0, 1):
        v = np.concatenate([np.full(pad, P[0, j]), P[:, j], np.full(pad, P[-1, j])])
        Q[:, j] = np.convolve(v, k, 'same')[pad:pad + len(P)]
    t = np.clip(np.minimum(np.arange(len(P)), np.arange(len(P))[::-1]) / max(1, pad), 0, 1)
    Q = P + (Q - P) * t[:, None]
    return (Q, np.hypot(*(Q - P).T))
HAND_PROFILES = {'round': dict(round=0.94, radius=(0.55, 0.85), control=(-0.04, 0.18), apex=(-0.08, 0.08), skew=(-0.06, 0.06), drift=0.04, route='shortcut'), 'mixed': dict(round=0.68, radius=(0.42, 0.72), control=(-0.08, 0.14), apex=(-0.12, 0.12), skew=(-0.1, 0.1), drift=0.055, route='flow'), 'angular': dict(round=0.14, radius=(0.38, 0.68), control=(-0.06, 0.1), apex=(-0.15, 0.15), skew=(-0.14, 0.14), drift=0.045, route='shortcut'), 'flowing': dict(round=0.82, radius=(0.58, 0.88), control=(-0.12, 0.22), apex=(-0.12, 0.12), skew=(-0.08, 0.08), drift=0.09, route='snake'), 'hybrid': dict(round=0.9, radius=(0.54, 0.84), control=(-0.06, 0.19), apex=(-0.1, 0.1), skew=(-0.07, 0.07), drift=0.065, route='snake')}

def shape_hand_corners(P, C, rng, profile):
    keep = np.r_[True, np.hypot(*(P[1:] - P[:-1]).T) > 1e-06]
    P, C = (P[keep], C[keep])
    if len(P) < 3:
        return (P, C)
    out, caps = ([P[0]], [C[0]])
    for i in range(1, len(P) - 1):
        before, p, after = (P[i - 1], P[i], P[i + 1])
        va, vb = (p - before, after - p)
        la, lb = (np.linalg.norm(va), np.linalg.norm(vb))
        if la < 1e-06 or lb < 1e-06:
            continue
        ua, ub = (va / la, vb / lb)
        turn = abs(ua[0] * ub[1] - ua[1] * ub[0])
        if turn < 0.18 or float(np.dot(ua, ub)) > 0.97:
            out.append(p)
            caps.append(C[i])
            continue
        radius = min(la, lb) * rng.uniform(*profile['radius'])
        a, b = (p - ua * radius, p + ub * radius)
        room = min(C[i - 1:i + 2])
        out.append(a)
        caps.append(room)
        if rng.random() < profile['round']:
            ctrl = p + (ua + ub) * rng.uniform(*profile['control']) * G
            for k in range(1, 7):
                t = k / 6
                q = (1 - t) ** 2 * a + 2 * (1 - t) * t * ctrl + t * t * b
                out.append(q)
                caps.append(room)
        else:
            apex = p + (ua + ub) * rng.uniform(*profile['apex']) * G + (ua - ub) * rng.uniform(*profile['skew']) * G
            out.append(apex)
            caps.append(room)
            out.append(b)
            caps.append(room)
    out.append(P[-1])
    caps.append(C[-1])
    return (np.asarray(out), np.asarray(caps))

def disc_into(arr, cx, cy, r, val):
    y0, y1 = (max(0, int(cy - r - 1)), min(arr.shape[0], int(cy + r + 2)))
    x0, x1 = (max(0, int(cx - r - 1)), min(arr.shape[1], int(cx + r + 2)))
    if y0 >= y1 or x0 >= x1:
        return
    ys, xs = np.mgrid[y0:y1, x0:x1]
    arr[y0:y1, x0:x1][(xs + 0.5 - cx) ** 2 + (ys + 0.5 - cy) ** 2 <= r * r] = val

def convex(img, points, color):
    p = np.asarray(points, float)
    x0, x1 = (max(0, int(p[:, 0].min()) - 1), min(img.shape[1], int(p[:, 0].max()) + 2))
    y0, y1 = (max(0, int(p[:, 1].min()) - 1), min(img.shape[0], int(p[:, 1].max()) + 2))
    if x0 >= x1 or y0 >= y1:
        return
    ys, xs = np.mgrid[y0:y1, x0:x1]
    x, y = (xs + 0.5, ys + 0.5)
    cross = []
    for a, b in zip(p, np.roll(p, -1, axis=0)):
        cross.append((b[0] - a[0]) * (y - a[1]) - (b[1] - a[1]) * (x - a[0]))
    cross = np.stack(cross)
    img[y0:y1, x0:x1][np.all(cross >= 0, axis=0) | np.all(cross <= 0, axis=0)] = color

def paint_gate_cell(img, cx, cy, sides, color, rng, W, profile, to_mark=(), kind_override=None):
    families = {'colored_round': (('round', 0.08), ('oval', 0.13), ('bean', 0.29), ('squash', 0.25), ('crooked', 0.25)), 'colored_organic': (('round', 0.05), ('oval', 0.08), ('drop', 0.22), ('double', 0.16), ('bean', 0.2), ('crooked', 0.17), ('leaf', 0.12)), 'colored_angular': (('diamond', 0.36), ('wedge', 0.35), ('bar', 0.29)), 'colored_mixed': (('round', 0.03), ('oval', 0.07), ('drop', 0.13), ('double', 0.1), ('bean', 0.15), ('squash', 0.12), ('crooked', 0.12), ('leaf', 0.08), ('diamond', 0.08), ('wedge', 0.07), ('bar', 0.05))}
    if profile not in families:
        raise ValueError(f'Unknown colored-junction mode: {profile}')
    kinds, weights = zip(*families[profile])
    kind = str(kind_override or rng.choices(kinds, weights=weights, k=1)[0])
    if profile == 'colored_round':
        r = rng.uniform(0.22, 0.38) * G
    elif profile == 'colored_mixed':
        r = rng.uniform(0.23, 0.36) * G
    else:
        r = rng.uniform(0.24, 0.36) * G
    dirs = [np.array((DIRS[d][1], DIRS[d][0]), float) for d in sides]
    axis0 = np.sum(dirs, axis=0) if dirs else np.array((1.0, 0.0))
    if np.linalg.norm(axis0) < 1e-06:
        axis0 = dirs[rng.randrange(len(dirs))].copy()
    axis0 /= np.linalg.norm(axis0)
    rot_span = 0.42 if profile in ('colored_round', 'colored_organic', 'colored_mixed') else 0.24
    rot = rng.uniform(-rot_span, rot_span)
    ct, st = (math.cos(rot), math.sin(rot))
    axis0 = np.array((ct * axis0[0] - st * axis0[1], st * axis0[0] + ct * axis0[1]))
    inner = min(0.34 * G, rng.uniform(0.62, 0.92) * r)
    for d in sides:
        dr, dc = DIRS[d]
        ex, ey = edge(cx, cy, d)
        if d in to_mark:
            bar(img, *W(cx, cy), *W(ex, ey), color, WIRE)
            continue
        normal = np.array((-dr, dc), float)
        bend = 0.105 if profile in ('colored_round', 'colored_organic', 'colored_mixed') else 0.06
        ctrl = np.array((cx, cy)) + np.array((dc, dr)) * rng.uniform(0.38, 0.54) * G + normal * rng.uniform(-bend, bend) * G
        points = []
        for k in range(9):
            t = k / 8
            q = (1 - t) ** 2 * np.array((cx, cy)) + 2 * (1 - t) * t * ctrl + t ** 2 * np.array((ex, ey))
            points.append(W(*q))
        for k, (a, b) in enumerate(zip(points, points[1:])):
            t = (k + 0.5) / 8
            width = WIRE + (inner - WIRE) * (1 - t) ** 1.35
            stroke(img, *a, *b, color, width)
    c = np.asarray(W(cx, cy), float)
    aq = np.asarray(W(cx + axis0[0] * G * 0.25, cy + axis0[1] * G * 0.25), float) - c
    axis = aq / np.linalg.norm(aq) if np.linalg.norm(aq) > 1e-06 else axis0
    normal = np.array((-axis[1], axis[0]))
    if kind == 'round':
        disc(img, *c, r, color)
    elif kind == 'oval':
        stroke(img, *c - axis * 0.28 * r, *c + axis * 0.28 * r, color, 1.35 * r)
    elif kind == 'drop':
        disc(img, *c - axis * 0.15 * r, 0.72 * r, color)
        disc(img, *c + axis * 0.38 * r, 0.4 * r, color)
        stroke(img, *c - axis * 0.08 * r, *c + axis * 0.38 * r, color, 0.72 * r)
    elif kind == 'double':
        disc(img, *c - axis * 0.28 * r, 0.62 * r, color)
        disc(img, *c + axis * 0.28 * r, 0.62 * r, color)
        stroke(img, *c - axis * 0.24 * r, *c + axis * 0.24 * r, color, 0.72 * r)
    elif kind == 'bean':
        a = c - axis * 0.22 * r + normal * 0.12 * r
        b = c + axis * 0.4 * r - normal * 0.18 * r
        disc(img, *a, 0.66 * r, color)
        disc(img, *b, 0.42 * r, color)
        stroke(img, *a, *b, color, 0.64 * r)
    elif kind == 'squash':
        convex(img, (c + axis * 0.92 * r + normal * 0.08 * r, c + axis * 0.18 * r + normal * 0.72 * r, c - axis * 0.8 * r + normal * 0.3 * r, c - axis * 0.72 * r - normal * 0.5 * r, c + axis * 0.3 * r - normal * 0.42 * r), color)
    elif kind == 'crooked':
        a = c - axis * 0.42 * r - normal * 0.16 * r
        b = c + normal * 0.25 * r
        q = c + axis * 0.48 * r - normal * 0.2 * r
        stroke(img, *a, *b, color, 0.78 * r)
        stroke(img, *b, *q, color, 0.52 * r)
        disc(img, *a, 0.4 * r, color)
        disc(img, *q, 0.3 * r, color)
    elif kind == 'leaf':
        convex(img, (c + axis * 0.96 * r, c - axis * 0.08 * r + normal * 0.7 * r, c - axis * 0.78 * r - normal * 0.1 * r, c + axis * 0.04 * r - normal * 0.48 * r), color)
    elif kind == 'diamond':
        convex(img, (c + axis * r, c + normal * 0.68 * r, c - axis * r, c - normal * 0.68 * r), color)
    elif kind == 'wedge':
        convex(img, (c + axis * r, c - axis * 0.66 * r + normal * 0.62 * r, c - axis * 0.66 * r - normal * 0.62 * r), color)
    else:
        stroke(img, *c - axis * 0.32 * r, *c + axis * 0.32 * r, color, 1.25 * r)

def collect_hand_joints(paths):
    joints = collections.defaultdict(list)
    for _, pts, ends, caps in paths:
        if len(pts) < 2:
            continue
        for idx, near in ((0, 1), (-1, -2)):
            if ends[idx] != 'open':
                continue
            p = np.asarray(pts[idx], float)
            v = np.asarray(pts[near], float) - p
            n = np.linalg.norm(v)
            if n > 1e-06:
                other_end = ends[-1] if idx == 0 else ends[0]
                joints[tuple(p)].append((v / n, float(caps[idx]), other_end != 'open'))
    return joints

def plan_hand_joints(paths, seed, profile):
    base = profile[5:] if profile.startswith('bold_') else profile
    banks = {'organic': {'through': ('spindle', 'double_lobe', 'reed'), 'bend': ('teardrop', 'hook', 'double_lobe'), 'fork': ('palm', 'trident', 'teardrop'), 'many': ('rosette', 'palm', 'double_lobe')}, 'angular': {'through': ('lance', 'reed', 'double_lobe'), 'bend': ('wedge', 'hook', 'lance'), 'fork': ('fan', 'trident', 'wedge'), 'many': ('burst', 'fan', 'trident')}}
    joints = collect_hand_joints(paths)
    out = {}
    for point, arms in joints.items():
        if len(arms) < 2:
            continue
        dirs = [v for v, _, _ in arms]
        if len(dirs) >= 4:
            category = 'many'
        elif len(dirs) >= 3:
            category = 'fork'
        else:
            dot = float(np.dot(dirs[0], dirs[1]))
            category = 'through' if dot < -0.62 else 'bend'
        salt = int(round(point[0] * 17)) * 73856093 ^ int(round(point[1] * 17)) * 19349663
        rng = np.random.default_rng(seed ^ salt & 4294967295 ^ 1779033703)
        family = base
        if family in ('mixed', 'round_varied'):
            family = 'organic' if rng.random() < 0.58 else 'angular'
        family = family if family in banks else 'organic'
        motif = str(rng.choice(banks[family][category]))
        out[point] = dict(category=category, motif=motif, span=float(rng.uniform(1.6, 2.55) * G), gain=float(rng.uniform(3.6, 4.2) if family == 'organic' else rng.uniform(1.8, 2.4)), scale=float(rng.uniform(0.92, 1.16)))
    return out

def paint_hand_joints(img, paths, color, seed, W, profile, styles=None):
    joints = collect_hand_joints(paths)
    for (x, y), arms in joints.items():
        if len(arms) < 2:
            continue
        salt = int(round(x * 17)) * 73856093 ^ int(round(y * 17)) * 19349663
        rng = np.random.default_rng(seed ^ salt & 4294967295)
        room = min((cap for _, cap, _ in arms))
        bold = profile.startswith('bold_')
        base_profile = profile[5:] if bold else profile
        planned = styles.get((x, y)) if styles else None
        if planned:
            motif = planned['motif']
            if motif in ('spindle', 'reed', 'palm', 'rosette'):
                kind = 'oval' if motif in ('spindle', 'reed') else 'round'
            elif motif in ('teardrop', 'hook', 'trident', 'double_lobe'):
                kind = 'drop'
            elif motif in ('wedge', 'fan', 'burst', 'lance'):
                kind = 'diamond'
            else:
                kind = 'round'
            scale = G * rng.uniform(0.32, 0.42) * planned['scale'] / WIRE
        elif base_profile == 'round_varied':
            kind = 'round'
            scale = rng.uniform(0.75, 3.3)
        elif base_profile == 'organic':
            kind = rng.choice(('round', 'oval', 'drop'), p=(0.3, 0.42, 0.28))
            scale = rng.uniform(0.8, 4.1)
        elif base_profile == 'angular':
            kind = rng.choice(('diamond', 'bar', 'round'), p=(0.52, 0.32, 0.16))
            scale = rng.uniform(0.8, 3.8)
        elif base_profile == 'mixed':
            kind = rng.choice(('round', 'oval', 'drop', 'diamond', 'bar'), p=(0.16, 0.25, 0.22, 0.23, 0.14))
            scale = rng.uniform(0.9, 4.2)
        else:
            raise ValueError(f'Unknown junction mode: {profile}')
        if rng.random() < 0.16:
            scale *= 1.45
        r = min(room - 1.5, max(WIRE / 2 + 1.0, WIRE * scale))
        if r <= WIRE / 2:
            continue
        axis = np.sum([v for v, _, stub in arms if not stub], axis=0)
        if np.linalg.norm(axis) < 1e-06:
            axis = arms[0][0].copy()
        axis /= np.linalg.norm(axis)
        a = rng.uniform(-0.28, 0.28)
        ct, st = (math.cos(a), math.sin(a))
        axis = np.array((ct * axis[0] - st * axis[1], st * axis[0] + ct * axis[1]))
        c = np.asarray(W(x, y), float)
        aq = np.asarray(W(x + axis[0] * G * 0.25, y + axis[1] * G * 0.25), float) - c
        if np.linalg.norm(aq) > 1e-06:
            axis = aq / np.linalg.norm(aq)
        normal = np.array((-axis[1], axis[0]))
        if kind == 'round':
            disc(img, *c, r, color)
        elif kind == 'oval':
            stroke(img, *c - axis * 0.62 * r, *c + axis * 0.62 * r, color, 1.35 * r)
        elif kind == 'drop':
            disc(img, *c - axis * 0.18 * r, 0.78 * r, color)
            disc(img, *c + axis * 0.48 * r, 0.43 * r, color)
            stroke(img, *c - axis * 0.12 * r, *c + axis * 0.48 * r, color, 0.78 * r)
        elif kind == 'diamond':
            convex(img, (c + axis * r, c + normal * 0.62 * r, c - axis * r, c - normal * 0.62 * r), color)
        else:
            bar(img, *c - axis * 0.78 * r, *c + axis * 0.78 * r, color, 0.92 * r)

def paint_hand_stroke(img, pts, ends, caps, color, seed, W, dirmap=None, brush=False, profile='mixed', pressure_profile='restrained', joint_profile='plain', joint_styles=None):
    rng = np.random.default_rng(seed)
    profile = HAND_PROFILES[profile]
    P = np.array(pts, float)
    C = np.array(caps, float)
    P, C = shape_hand_corners(P, C, rng, profile)
    seg = np.hypot(*(P[1:] - P[:-1]).T)
    s0 = np.concatenate([[0.0], np.cumsum(seg)])
    L = float(s0[-1])
    if L < 1.0:
        return
    n = max(3, int(L / 1.8) + 1)
    s = np.linspace(0.0, L, n)
    Q = np.stack([np.interp(s, s0, P[:, 0]), np.interp(s, s0, P[:, 1])], 1)
    cap = np.interp(s, s0, C)
    moved = np.zeros(len(Q))
    tang = np.gradient(Q, axis=0)
    ln = np.hypot(tang[:, 0], tang[:, 1])
    ln[ln == 0] = 1.0
    tang /= ln[:, None]
    angle = np.unwrap(np.arctan2(tang[:, 1], tang[:, 0]))
    local_curve = np.abs(np.gradient(angle, s)) * G
    curve_win = max(5, int(1.5 * G / max(L / (n - 1), 1e-06)) | 1)
    curve_win = min(curve_win, n if n % 2 else n - 1)
    local_curve = np.convolve(local_curve, np.ones(curve_win) / curve_win, 'same')
    nx, ny = (-tang[:, 1], tang[:, 0])
    amp = min(profile['drift'] * G, max(0.0, float(cap.min()) - WIRE / 2 - 2.0))
    lam = max(7.0 * G, L / 2.2)
    ph = rng.uniform(0, 2 * math.pi, 3)
    off = amp * (0.58 * np.sin(2 * math.pi * s / lam + ph[0]) + 0.29 * np.sin(2 * math.pi * s / (lam * 0.43) + ph[1]) + 0.13 * np.sin(2 * math.pi * s / (lam * 0.19) + ph[2]))
    taper = np.clip(np.minimum(s, L - s) / max(1.0, 0.75 * G), 0, 1)
    off *= taper
    Q += np.stack([nx, ny], 1) * off[:, None]
    room = np.maximum(WIRE / 2, cap - moved - np.abs(off))
    ph = rng.uniform(0, 2 * math.pi, 2)
    pressure = 0.55 * np.sin(2 * math.pi * s / max(5.0 * G, L / 2.8) + ph[0]) + 0.45 * np.sin(2 * math.pi * s / max(2.2 * G, L / 7.0) + ph[1])
    if brush:
        if pressure_profile == 'restrained':
            w = WIRE * (1.18 + 0.22 * pressure)
        else:
            u = s / L
            if pressure_profile == 'auto':
                pressure_profile = 'turn_weight' if L > 6.0 * G else 'breathing'
            edge_span = max(1.0, min(1.15 * G, 0.22 * L))
            edge = np.clip(np.minimum(s, L - s) / edge_span, 0, 1)
            edge = edge * edge * (3 - 2 * edge)
            if pressure_profile == 'breathing':
                p = 0.52 + 0.34 * np.sin(2 * math.pi * u + ph[0])
                p += 0.14 * np.sin(4 * math.pi * u + ph[1])
                gain = 2.35
            elif pressure_profile == 'loaded':
                p = 0.18 + 0.82 * np.exp(-((u - 0.24) / 0.2) ** 2) + 0.58 * np.exp(-((u - 0.66) / 0.27) ** 2)
                p /= max(1.0, float(p.max()))
                gain = 3.55
            elif pressure_profile == 'rhythmic':
                p = 0.5 + 0.31 * np.sin(5 * math.pi * u + ph[0]) + 0.19 * np.sin(2 * math.pi * u + ph[1])
                gain = 3.15
            elif pressure_profile == 'turn_weight':
                curve = local_curve / max(0.12, float(np.percentile(local_curve, 88)))
                p = np.clip(curve, 0, 1) ** 0.88
                p += 0.04 * np.sin(2 * math.pi * u + ph[0])
                gain = 3.35
            else:
                raise ValueError(f'Unknown pressure mode: {pressure_profile}')
            p = np.clip(p, 0, 1)
            target = WIRE * (1.04 + gain * p)
            w = WIRE + (target - WIRE) * edge
    else:
        w = WIRE * (1.04 + 0.07 * pressure)
    if brush and joint_profile.startswith('bold_') and joint_styles:
        for idx, d in ((0, s), (-1, L - s)):
            if ends[idx] != 'open' or L < 0.8 * G:
                continue
            spec = joint_styles.get(tuple(np.asarray(pts[idx], float)))
            if not spec:
                continue
            z = d / spec['span']
            cut = np.clip(1 - z, 0, 1)
            motif = spec['motif']
            if motif == 'spindle':
                collar = np.exp(-((z - 0.38) / 0.3) ** 2) * cut ** 0.25
            elif motif == 'double_lobe':
                collar = (0.78 * np.exp(-((z - 0.22) / 0.2) ** 2) + np.exp(-((z - 0.66) / 0.18) ** 2)) * cut ** 0.2
            elif motif == 'reed':
                collar = (0.6 + 0.4 * np.cos(np.pi * np.clip(z, 0, 1))) * cut ** 0.42
            elif motif in ('teardrop', 'hook'):
                peak = 0.25 if motif == 'teardrop' else 0.52
                collar = np.exp(-((z - peak) / 0.3) ** 2) * cut ** 0.18
            elif motif in ('palm', 'rosette'):
                collar = 0.72 * cut ** 0.55 + 0.42 * np.exp(-((z - 0.48) / 0.22) ** 2)
            elif motif == 'trident':
                collar = (0.72 * np.exp(-((z - 0.18) / 0.18) ** 2) + 0.9 * np.exp(-((z - 0.58) / 0.2) ** 2)) * cut ** 0.18
            elif motif in ('wedge', 'lance'):
                power = 0.58 if motif == 'wedge' else 0.34
                collar = cut ** power
            else:
                collar = 0.86 * cut ** 0.68 + 0.3 * np.exp(-((z - 0.4) / 0.16) ** 2)
            joint_target = WIRE * (1.0 + spec['gain'] * np.clip(collar, 0, 1))
            w = np.maximum(w, joint_target)
        if L > 6.0 * G:
            for idx, d in ((0, s), (-1, L - s)):
                if ends[idx] != 'open':
                    continue
                probe = d <= min(2.4 * G, 0.22 * L)
                if not np.any(probe) or float(np.percentile(local_curve[probe], 75)) >= 0.16:
                    continue
                span = min(5.0 * G, max(3.0 * G, 0.27 * L))
                z = np.clip(d / span, 0, 1)
                smooth = z * z * (3 - 2 * z)
                slow_release = (1 - smooth) ** 0.72
                w = np.maximum(w, WIRE * (1.0 + 2.8 * slow_release))
        if L > 7.0 * G and rng.random() < 0.46:
            count = 1 + int(L > 14.0 * G and rng.random() < 0.18)
            lo = max(2.7 * G, 0.18 * L)
            hi = min(L - 2.7 * G, 0.82 * L)
            if hi > lo:
                bulge = np.ones_like(w)
                centers = rng.uniform(lo, hi, count)
                for center in centers:
                    peak = 1.5 if rng.random() < 0.62 else 2.0
                    sigma = rng.uniform(0.48, 0.82) * G
                    shape = np.exp(-0.5 * ((s - center) / sigma) ** 2)
                    bulge = np.maximum(bulge, 1.0 + (peak - 1.0) * shape)
                w *= bulge
    w = np.clip(w, WIRE, 2 * room)
    if not brush or pressure_profile == 'restrained':
        end_taper = np.clip(np.minimum(s, L - s) / max(1.0, 0.45 * G), 0, 1)
        w = WIRE + (w - WIRE) * end_taper
    quad = (np.rint(np.arctan2(tang[:, 1], tang[:, 0]) / (math.pi / 4)).astype(np.int64) % 4).astype(np.uint8)
    for i in range(n - 1):
        a = W(Q[i, 0], Q[i, 1])
        b = W(Q[i + 1, 0], Q[i + 1, 1])
        width = float((w[i] + w[i + 1]) / 2)
        stroke(img, *a, *b, color, width)
        if dirmap is not None and G * 0.8 < s[i] < L - G * 0.8:
            disc_into(dirmap, *a, max(0.0, width / 2 - 1.5), quad[i])
    for idx, kind, d in ((0, ends[0], 1), (n - 1, ends[-1], -1)):
        if kind == 'open':
            disc(img, *W(Q[idx, 0], Q[idx, 1]), WIRE / 2 + 1.0, color)
            continue
        ex, ey = Q[idx]
        ux, uy = (tang[idx, 0] * d, tang[idx, 1] * d)
        e = W(ex, ey)
        q = W(ex - ux * 4, ey - uy * 4)
        vx, vy = (e[0] - q[0], e[1] - q[1])
        vl = math.hypot(vx, vy) or 1.0
        vx, vy = (vx / vl, vy / vl)
        if kind == 'mark':
            bar(img, *e, e[0] - vx * (WIRE + 1), e[1] - vy * (WIRE + 1), color, WIRE)
        else:
            hl = WIRE / 2 + 1.0
            disc(img, *e, WIRE / 2 + 1.0, color)
            stroke(img, e[0] - vy * hl, e[1] + vx * hl, e[0] + vy * hl, e[1] - vx * hl, color, WIRE)

def paint_stroke(img, pts, ends, caps, color, seed, W, dirmap=None):
    rng = np.random.default_rng(seed)
    P = np.array(pts, float)
    C = np.array(caps, float)
    seg = np.hypot(*(P[1:] - P[:-1]).T)
    s0 = np.concatenate([[0.0], np.cumsum(seg)])
    L = float(s0[-1])
    if L < 1.0:
        return
    n = max(3, int(L / 2) + 1)
    s = np.linspace(0.0, L, n)
    Q = np.stack([np.interp(s, s0, P[:, 0]), np.interp(s, s0, P[:, 1])], 1)
    cap = np.interp(s, s0, C)
    Q, moved = smooth_path(Q, int(G / 2.4) | 1)
    tang = np.gradient(Q, axis=0)
    ln = np.hypot(tang[:, 0], tang[:, 1])
    ln[ln == 0] = 1.0
    tang /= ln[:, None]
    nx, ny = (-tang[:, 1], tang[:, 0])
    amp = min(0.1 * G, max(0.0, cap.min() - WIRE))
    lam = max(120.0, L / 1.7)
    ph = rng.uniform(0, 2 * math.pi, 2)
    off = amp * (0.6 * np.sin(2 * math.pi * s / lam + ph[0]) + 0.4 * np.sin(2 * math.pi * s / (lam * 0.37) + ph[1]))
    taper = np.clip(np.minimum(s, L - s) / max(1.0, G * 0.6), 0, 1)
    off *= taper
    Q = Q + np.stack([nx, ny], 1) * off[:, None]
    room = np.maximum(WIRE / 2, cap - moved - np.abs(off))
    u = s / L
    entry = 0.72 + 0.28 * np.clip(s / max(3.0, 0.2 * G), 0, 1) ** 0.5
    leave = 0.4 + 0.6 * np.clip((L - s) / max(4.0, min(0.35 * L, 1.1 * G)), 0, 1) ** 1.2
    lam1, lam2 = (max(70.0, L / 3.0), max(34.0, L / 8.0))
    ph = rng.uniform(0, 2 * math.pi, 2)
    hand = 0.72 + 0.28 * (0.62 * np.sin(2 * math.pi * s / lam1 + ph[0]) + 0.38 * np.sin(2 * math.pi * s / lam2 + ph[1]))
    turn = np.abs(np.gradient(np.unwrap(np.arctan2(tang[:, 1], tang[:, 0]))))
    turn = np.convolve(turn, np.ones(9) / 9, 'same')
    swell = 1.0 + 0.35 * np.clip(turn * 12.0, 0, 1)
    scale = float(np.clip(L / (3.2 * G), 0.34, 1.0))
    shape = np.clip((1.0 - 0.38 * u) * entry * leave * hand * swell * scale, 0.04, 1.0)
    base = min(NORMAL, 2 * float(room.min()))
    w = base + np.maximum(0.0, 2 * room - base) * shape
    for idx, kind in ((0, ends[0]), (n - 1, ends[-1])):
        if kind == 'open':
            continue
        if kind == 'cross':
            target = max(WIRE, 0.22 * G)
        elif kind == 'mark':
            target = NORMAL
        else:
            target = max(2.2 * WIRE, G - 2 * (BLOB + 4))
        target = min(target, 2 * room[idx])
        t = np.clip(np.abs(s - s[idx]) / max(1.0, min(0.45 * G, 0.4 * L)), 0, 1)
        w = np.minimum(w, target + np.maximum(w - target, 0) * t)
    w = np.clip(w, min(WIRE, float(np.min(2 * room))), 2 * room)
    quad = (np.rint(np.arctan2(tang[:, 1], tang[:, 0]) / (math.pi / 4)).astype(np.int64) % 4).astype(np.uint8)
    last = None
    for i in range(n):
        if last is not None and math.hypot(Q[i, 0] - last[0], Q[i, 1] - last[1]) < max(1.4, w[i] / 3.5):
            continue
        last = Q[i]
        px, py = W(Q[i, 0], Q[i, 1])
        disc(img, px, py, w[i] / 2, color)
        if dirmap is not None and G * 0.8 < s[i] < L - G * 0.8:
            disc_into(dirmap, px, py, max(0.0, w[i] / 2 - 2.0), quad[i])
    for idx, kind, d in ((0, ends[0], 1), (n - 1, ends[-1], -1)):
        if kind == 'open':
            continue
        ex, ey = Q[idx]
        ux, uy = (tang[idx, 0] * d, tang[idx, 1] * d)
        e = W(ex, ey)
        q = W(ex - ux * 4, ey - uy * 4)
        vx, vy = (e[0] - q[0], e[1] - q[1])
        vl = math.hypot(vx, vy) or 1.0
        vx, vy = (vx / vl, vy / vl)
        if kind == 'mark':
            bar(img, *e, e[0] - vx * (w[idx] + 1), e[1] - vy * (w[idx] + 1), color, w[idx])
        elif kind == 'cross':
            disc(img, *e, WIRE / 2 + 1.0, color)
            hl = WIRE / 2 + 1.0
            stroke(img, e[0] - vy * hl, e[1] + vx * hl, e[0] + vy * hl, e[1] - vx * hl, color, WIRE)
        else:
            hl = w[idx] / 2 + 1.0
            disc(img, *e, w[idx] / 2 + 1.0, color)
            stroke(img, e[0] - vy * hl, e[1] + vx * hl, e[0] + vy * hl, e[1] - vx * hl, color, WIRE)

def bar(img, x0, y0, x1, y1, color, width):
    hw = width / 2
    X0, X1 = (max(0, int(min(x0, x1) - hw - 1)), min(img.shape[1], int(max(x0, x1) + hw + 2)))
    Y0, Y1 = (max(0, int(min(y0, y1) - hw - 1)), min(img.shape[0], int(max(y0, y1) + hw + 2)))
    if X0 >= X1 or Y0 >= Y1:
        return
    ys, xs = np.mgrid[Y0:Y1, X0:X1]
    px, py = (xs + 0.5, ys + 0.5)
    dx, dy = (x1 - x0, y1 - y0)
    ln2 = dx * dx + dy * dy
    if ln2 == 0:
        return
    t = ((px - x0) * dx + (py - y0) * dy) / ln2
    d = np.abs((px - x0) * dy - (py - y0) * dx) / math.sqrt(ln2)
    img[Y0:Y1, X0:X1][(d <= hw) & (t >= 0) & (t <= 1)] = color

def stroke(img, x0, y0, x1, y1, color, width):
    hw = width / 2
    X0, X1 = (max(0, int(min(x0, x1) - hw - 1)), min(img.shape[1], int(max(x0, x1) + hw + 2)))
    Y0, Y1 = (max(0, int(min(y0, y1) - hw - 1)), min(img.shape[0], int(max(y0, y1) + hw + 2)))
    if X0 >= X1 or Y0 >= Y1:
        return
    ys, xs = np.mgrid[Y0:Y1, X0:X1]
    px, py = (xs + 0.5, ys + 0.5)
    dx, dy = (x1 - x0, y1 - y0)
    ln2 = dx * dx + dy * dy
    if ln2 == 0:
        return
    t = np.clip(((px - x0) * dx + (py - y0) * dy) / ln2, 0, 1)
    d = np.hypot(px - (x0 + t * dx), py - (y0 + t * dy))
    img[Y0:Y1, X0:X1][d <= hw] = color

def crossover(img, cx, cy, warp=None):
    ox, oy = (0, 0) if warp is None else (warp(cx, cy)[0] - cx, warp(cx, cy)[1] - cy)

    def at(i, j):
        return (cx + (j - 2) * SUB + ox, cy + (i - 2) * SUB + oy)
    o, x = (PALETTE['o'], PALETTE['x'])
    A, X1, B, P, X2, X3 = (at(0, 2), at(1, 2), at(2, 1), at(2, 2), at(3, 2), at(2, 3))
    top, bottom, left, right = (edge(cx, cy, N), edge(cx, cy, S), edge(cx, cy, W), edge(cx, cy, E))
    ports = []
    for e, q in ((top, A), (bottom, X2), (left, B), (right, X3)):
        rigid = (e[0] + ox, e[1] + oy)
        ports.append((warp(*e) if warp is not None else rigid, rigid, q))
    seg = [(rigid, q, o) for _, rigid, q in ports] + [(ew, rigid, o) for ew, rigid, _ in ports]
    seg += [(A, X1, o), (A, at(0, 3), o), (at(0, 3), at(1, 3), o), (at(1, 3), X3, o), (B, at(1, 1), o), (at(1, 1), X1, o), (B, at(3, 1), o), (at(3, 1), X2, o), (P, X1, o), (P, X2, o), (P, X3, o)]
    for p, q, color in seg:
        stroke(img, *p, *q, color, XSTROKE)
    for ew, rigid, q in ports:
        left_over = WIRE + 1.0
        p = ew
        for nxt in (rigid, q):
            ln = math.hypot(nxt[0] - p[0], nxt[1] - p[1])
            if ln == 0:
                continue
            k = min(1.0, left_over / ln)
            end = (p[0] + (nxt[0] - p[0]) * k, p[1] + (nxt[1] - p[1]) * k)
            stroke(img, *p, *end, o, WIRE)
            left_over -= ln * k
            p = end
            if left_over <= 0:
                break
        disc(img, *ew, WIRE / 2 + 1.2, o)
    for q in (A, B, P):
        disc(img, *q, XBLOB, o)
    for q in (X1, X2, X3):
        disc(img, *q, XBLOB, x)

def build(netlist, spacing=5, aspect=None, style='circuit', seed=0, tile=None, warp=None, hand_profile='mixed', pressure_profile='restrained', joint_profile='plain', bow=0.0, curve_mode='catmull', gate_profile='plain'):
    if tile:
        set_tile(tile)
    for shift in (0, 4, 8, 16, 32):
        lay = None
        for sp in range(spacing, spacing + 4):
            lay = Layout(netlist, sp, shift, aspect)
            lay.place()
            try:
                lay.route()
                lay.compact()
                break
            except SystemExit as e:
                print(f'Spacing {sp}: {e}; retrying with more space', file=sys.stderr)
                lay = None
        if lay is None:
            sys.exit('Routing failed')
        img = lay.render(style, seed, warp(lay.rows * G, lay.cols * G) if warp else None, hand_profile, pressure_profile, joint_profile, bow, curve_mode, gate_profile)
        fab = Fabric.from_image(img)
        got = fingerprint(fab)
        want = lay.expected()
        if (got[0], got[1], got[3]) != want:
            sys.exit(f'Rendered image differs from circuit:\n  expected {want}\n  actual {(got[0], got[1], got[3])}')
        from heptapod import reading_plan
        plan = reading_plan(fab)
        ordered = plan.content_bits + [plan.punctuation_bits]
        seen = [int((fab.bits[i][2][0] - lay.pad) // G) for w in ordered for i in w]
        if seen == [c for _, c in lay.mark_order]:
            return (lay, img, fab)
        print(f'Word order from the punctuation differs (offset {shift}); shifting marks and retrying', file=sys.stderr)
    sys.exit('Could not match punctuation-based word order to placement order')

def run(fab, say):
    from heptapod import Contradiction, parse_say, reading_plan
    plan = reading_plan(fab)
    if plan.base_unsat:
        return None
    targets = list(dict.fromkeys((v for w in plan.content_vars for v in w)))
    try:
        fixed = parse_say(say, plan.content_vars)
    except Contradiction:
        return None
    result = backbone(plan.solver, fixed, targets)
    if result is None:
        return None
    words = [''.join(('?' if result[v] is None else str(result[v]) for v in w)) for w in plan.content_vars]
    return (words, plan.wrap_stops)

def check(fab, cases):
    from heptapod import sentence
    ok = True
    for say, want in cases:
        got = run(fab, say)
        shown = '⊥' if got is None else sentence([list(b) for b in got[0]], wrap_stops=got[1])[0]
        flag = 'ok' if shown == want else 'NG'
        ok &= flag == 'ok'
        print(f'  {flag}  --say "{say}"  →  {shown}' + ('' if flag == 'ok' else f'   (expected {want})'))
    return ok
