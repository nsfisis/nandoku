"""Simple Loop 1.0 execution semantics. Internal coordinates are (row, column)."""
from .solver import Board, LoopError, add, sub, solve

OPS = {0: 'nop', 1: 'add', -1: 'sub', 2: 'mul', -2: 'div', 3: 'move', -3: 'copy', 4: 'jeq', -4: 'jne', 5: 'jgt', -5: 'jle', 6: 'output', -6: 'input', 7: 'shift_row', -7: 'shift_column', 8: 'print_decimal', -8: 'halt'}
INSTRUCTION_SETS = {'1.0': OPS}

def sign(n):
    return (n > 0) - (n < 0)


def instruction(board, p):
    r, c = p
    row = board.rows[r]
    column = ''.join(line[c] for line in board.rows)
    value = column.count('#') - row.count('#')
    offset = (sign(column[r + 1:].count('#') - column[:r].count('#')),
              sign(row[c + 1:].count('#') - row[:c].count('#')))
    return value, offset


def jump(board, neighbors, p, direction):
    target = add(p, direction)
    while board.inside(target) and board.at(target) == '#':
        target = add(target, direction)
    if not board.inside(target):
        raise LoopError('Jump reached the board edge without a white landing cell')
    for _ in range(4):
        following = add(target, direction)
        if following in neighbors[target]:
            return target, following, direction
        direction = (direction[1], -direction[0])
    raise LoopError('Landing cell is not on the solution loop')


def execute(board, loop, inputs=(), max_steps=1000, trace=True, max_bits=4096, *, version='1.0'):
    """Execute an already validated cycle; public run() validates uniqueness first."""
    if max_steps <= 0:
        raise ValueError('max_steps must be positive')
    if version not in INSTRUCTION_SETS:
        raise ValueError(f'Unknown language version: {version}')
    ops = INSTRUCTION_SETS[version]
    neighbors = {p: (loop[i - 1], loop[(i + 1) % len(loop)])
                 for i, p in enumerate(loop)}
    corners = [i for i, p in enumerate(loop)
               if sub(p, loop[i - 1]) != sub(loop[(i + 1) % len(loop)], p)]
    start = min(corners, key=lambda i: loop[i])
    p, previous = loop[start], loop[start - 1]
    memory = [[int(ch == '#') for ch in row] for row in board.rows]
    pointer = (0, 0)
    # Accept byte-valued iterables for API callers as well as bytes.
    input_values = tuple(inputs)
    if any(not isinstance(value, int) or not 0 <= value <= 255 for value in input_values):
        raise ValueError('Input must contain bytes (integers from 0 through 255)')
    stream = iter(input_values)
    output, events = [], []
    status, error = 'step_limit', None
    steps = 0
    for steps in range(1, max_steps + 1):
        following = next(q for q in neighbors[p] if q != previous)
        incoming, outgoing = sub(p, previous), sub(following, p)
        if incoming == outgoing:
            previous, p = p, following
            continue
        value, offset = instruction(board, p)
        op = ops.get(value, 'invalid')
        target = ((pointer[0] + offset[0]) % board.height,
                  (pointer[1] + offset[1]) % board.width)
        a, b = memory[pointer[0]][pointer[1]], memory[target[0]][target[1]]
        event = dict(step=steps, position=p, incoming=incoming, value=value,
                     op=op, offset=offset, pointer=pointer, target=target, a=a, b=b)
        transferred = False
        try:
            if op == 'invalid':
                raise LoopError(f'Unassigned instruction difference: {value}')
            if op in ('add', 'sub', 'mul', 'div', 'copy', 'input'):
                if op == 'add': result = a + b
                elif op == 'sub': result = a - b
                elif op == 'mul':
                    if a and b and abs(a).bit_length() + abs(b).bit_length() - 1 > max_bits:
                        raise LoopError('Memory integer resource limit exceeded')
                    result = a * b
                elif op == 'div':
                    if b == 0: raise LoopError('Division by zero')
                    result = (abs(a) // abs(b)) * (-1 if (a < 0) != (b < 0) else 1)
                elif op == 'copy': result = b
                else: result = next(stream, -1)
                if abs(result).bit_length() > max_bits:
                    raise LoopError('Memory integer resource limit exceeded')
                memory[pointer[0]][pointer[1]] = result
            elif op == 'move':
                pointer = target
            elif op == 'shift_row':
                row = memory[pointer[0]]
                dc = offset[1]
                if dc:
                    memory[pointer[0]] = row[-dc:] + row[:-dc]
            elif op == 'shift_column':
                c = pointer[1]
                dr = offset[0]
                if dr:
                    column = [row[c] for row in memory]
                    for r in range(board.height):
                        memory[r][c] = column[(r-dr) % board.height]
            elif op == 'output': output.append(a)
            elif op == 'print_decimal': output.extend(map(ord, str(a)))
            elif op == 'halt': status = 'halted'
            elif op in ('jeq', 'jne', 'jgt', 'jle'):
                taken = {'jeq': a == b, 'jne': a != b,
                         'jgt': a > b, 'jle': a <= b}[op]
                event['taken'] = taken
                if taken:
                    landing, following, direction = jump(board, neighbors, p, incoming)
                    event.update(landing=landing, resumed_direction=direction)
                    previous, p = landing, following
                    transferred = True
        except LoopError as exc:
            status, error = 'error', str(exc)
            event['error'] = error
        if trace:
            event.update(memory=[row[:] for row in memory], pointer_after=pointer,
                         output=output[:])
            events.append(event)
        if status in ('halted', 'error'):
            break
        if not transferred:
            previous, p = p, following
    return dict(version=version, status=status, error=error, steps=steps, board=list(board.rows),
                loop=loop, memory=memory, pointer=pointer, output=output, events=events)


def run(board, inputs=(), max_steps=1000, timeout_ms=5000, *, version='1.0', trace=True):
    return execute(board, solve(board, timeout_ms), inputs, max_steps, version=version, trace=trace)
