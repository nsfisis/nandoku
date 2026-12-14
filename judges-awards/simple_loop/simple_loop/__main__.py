"""Run a Simple Loop program from its unsolved board."""
import argparse
from pathlib import Path
import sys

from .solver import Board, LoopError, solve
from .runtime import execute


def positive(value):
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError('must be a positive integer')
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('board', type=Path, help='rectangular . and # source file')
    parser.add_argument('--input', metavar='TEXT',
                        help='use the UTF-8 bytes of TEXT instead of stdin; adds no newline')
    parser.add_argument('--max-steps', type=positive, default=1000000,
                        help='cell visit budget (default: 1000000)')
    parser.add_argument('--timeout-ms', type=positive, default=30000,
                        help='Z3 solving budget in ms (default: 30000)')
    args = parser.parse_args()
    try:
        board = Board.parse(args.board.read_text(encoding='utf-8'))
        loop = solve(board, args.timeout_ms)
        inputs = sys.stdin.buffer.read() if args.input is None else args.input.encode('utf-8')
        result = execute(board, loop, inputs, args.max_steps, trace=False)
        sys.stdout.buffer.write(bytes(result['output']))
        if result['status'] != 'halted':
            print(f"{result['status']}: {result['steps']} cell visits" +
                  (f"; {result['error']}" if result['error'] else ''), file=sys.stderr)
        return {'halted': 0, 'error': 1, 'step_limit': 2}[result['status']]
    except (LoopError, OSError, ValueError) as exc:
        print(f'{type(exc).__name__}: {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
