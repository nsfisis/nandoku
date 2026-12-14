"""Parse a board and prove that its Simple Loop solution is unique."""
from dataclasses import dataclass
from collections import deque
from time import monotonic
import z3
Cell = tuple[int, int]
Edge = tuple[Cell, Cell]

class LoopError(ValueError):
    pass

class NoSolution(LoopError):
    pass

class MultipleSolutions(LoopError):
    pass

class SolverTimeout(LoopError):
    pass

@dataclass(frozen=True)
class Board:
    rows: tuple[str, ...]

    def __post_init__(self):
        if not self.rows or not self.rows[0] or any((len(row) != len(self.rows[0]) for row in self.rows)) or any((ch not in '.#' for row in self.rows for ch in row)):
            raise LoopError('Board must be a nonempty rectangle containing only . and #')

    @classmethod
    def parse(cls, text):
        return cls(tuple(text.splitlines()))

    @property
    def height(self):
        return len(self.rows)

    @property
    def width(self):
        return len(self.rows[0])

    def inside(self, p):
        return 0 <= p[0] < self.height and 0 <= p[1] < self.width

    def at(self, p):
        return self.rows[p[0]][p[1]]

def add(a, b, scale=1):
    return (a[0] + b[0] * scale, a[1] + b[1] * scale)

def sub(a, b):
    return (a[0] - b[0], a[1] - b[1])

def edge(a, b):
    return tuple(sorted((a, b)))

def loop_edges(loop):
    return frozenset((edge(p, loop[(i + 1) % len(loop)]) for i, p in enumerate(loop)))

def _clockwise_cycle(root, neighbors, size):
    path = [root, min(neighbors[root])]
    while True:
        nxt = next((q for q in neighbors[path[-1]] if q != path[-2]))
        if nxt == root:
            break
        path.append(nxt)
    if len(path) != size:
        raise NoSolution('No single cycle covers all white cells')
    area = sum((p[1] * q[0] - q[1] * p[0] for p, q in zip(path, path[1:] + path[:1])))
    if area < 0:
        path = [path[0]] + path[:0:-1]
    return tuple(path)

def _force_degree_edges(adjacent, needed=None, *, acyclic=False, avoid_subcycles=False):
    available = {p: set(qs) for p, qs in adjacent.items()}
    selected = {p: set() for p in adjacent}
    needed = {p: 2 for p in adjacent} if needed is None else needed
    todo = deque(adjacent)
    while True:
        while todo:
            p = todo.popleft()
            k = needed[p]
            if len(available[p]) < k or len(selected[p]) > k:
                return None
            if len(available[p]) == k:
                for q in available[p] - selected[p]:
                    selected[p].add(q)
                    selected[q].add(p)
                    todo.append(q)
            if len(selected[p]) == k:
                for q in available[p] - selected[p]:
                    available[p].remove(q)
                    available[q].remove(p)
                    todo.append(q)
        if not (acyclic or avoid_subcycles):
            break
        labels = {}
        groups = []
        for root in adjacent:
            if root in labels:
                continue
            group = [root]
            label = len(groups)
            labels[root] = label
            for p in group:
                for q in selected[p]:
                    if q not in labels:
                        labels[q] = label
                        group.append(q)
            groups.append(group)
            if sum((len(selected[p]) for p in group)) == 2 * len(group):
                if acyclic or len(group) < len(adjacent):
                    return None
        for p in adjacent:
            for q in list(available[p] - selected[p]):
                if labels[p] == labels[q] and (acyclic or len(groups[labels[p]]) < len(adjacent)):
                    available[p].remove(q)
                    available[q].remove(p)
                    todo.extend((p, q))
        if not todo:
            break
    return selected if all((len(selected[p]) == needed[p] for p in adjacent)) else None

def solve(board, timeout_ms=5000):
    """Return the unique clockwise cycle, blocking EDGE sets for uniqueness.

    Degree two plus decreasing ranks along selected edges gives connectivity:
    every non-root vertex must have a selected neighbor of smaller rank.
    Ranks are auxiliary witnesses, never part of solution identity.
    """
    if timeout_ms <= 0:
        raise ValueError('timeout_ms must be positive')
    white = [(r, c) for r in range(board.height) for c in range(board.width) if board.at((r, c)) == '.']
    if len(white) < 4 or sum(((-1) ** (r + c) for r, c in white)) != 0:
        raise NoSolution('No cycle: white-cell checkerboard counts are unequal or too small')
    white_set = set(white)
    forced_neighbors = {p: [add(p, d) for d in ((0, 1), (1, 0), (0, -1), (-1, 0)) if add(p, d) in white_set] for p in white}
    for p, adjacent_white in forced_neighbors.items():
        if len(adjacent_white) < 2:
            raise NoSolution(f'White cell {p} has fewer than two white neighbors')
    if all((len(adjacent_white) == 2 for adjacent_white in forced_neighbors.values())):
        return _clockwise_cycle(white[0], forced_neighbors, len(white))
    propagated = _force_degree_edges(forced_neighbors, avoid_subcycles=True)
    if propagated is not None:
        return _clockwise_cycle(white[0], propagated, len(white))
    edges = {edge(p, q): z3.Bool(f'e_{p}_{q}') for p in white for d in ((0, 1), (1, 0)) if (q := add(p, d)) in white_set}
    adjacent = {p: [] for p in white}
    for (a, b), variable in edges.items():
        adjacent[a].append((b, variable))
        adjacent[b].append((a, variable))
    solver = z3.Solver()
    ranks = {p: z3.Int(f'rank_{p}') for p in white}
    root = white[0]
    solver.add(ranks[root] == 0)
    for p in white:
        if len(adjacent[p]) < 2:
            raise NoSolution(f'White cell {p} has fewer than two white neighbors')
        solver.add(z3.PbEq([(v, 1) for _, v in adjacent[p]], 2))
        solver.add(ranks[p] >= 0, ranks[p] < len(white))
        if p != root:
            solver.add(z3.Or([z3.And(v, ranks[q] < ranks[p]) for q, v in adjacent[p]]))
    deadline = monotonic() + timeout_ms / 1000

    def check():
        remaining = int((deadline - monotonic()) * 1000)
        if remaining <= 0:
            raise SolverTimeout('Solver time budget exhausted')
        solver.set(timeout=remaining)
        result = solver.check()
        if result == z3.unknown:
            raise SolverTimeout(f'Solver could not decide: {solver.reason_unknown()}')
        return result
    if check() == z3.unsat:
        raise NoSolution('No single cycle covers all white cells')
    model = solver.model()
    chosen = frozenset((e for e, v in edges.items() if z3.is_true(model.eval(v))))
    solver.add(z3.Or([z3.Not(v) if e in chosen else v for e, v in edges.items()]))
    if check() == z3.sat:
        raise MultipleSolutions('At least two different solution loops exist')
    neighbors = {p: [] for p in white}
    for a, b in sorted(chosen):
        neighbors[a].append(b)
        neighbors[b].append(a)
    return _clockwise_cycle(root, neighbors, len(white))
