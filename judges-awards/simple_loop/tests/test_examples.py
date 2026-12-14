"""Run real source boards through unique solving and unmodified decoding."""
from pathlib import Path
import subprocess
import sys
import unittest

from simple_loop.solver import Board, solve, LoopError, MultipleSolutions
from simple_loop.runtime import execute

ROOT = Path(__file__).resolve().parents[1]


class Examples(unittest.TestCase):
    def source(self, name):
        board = Board.parse((ROOT / 'examples' / (name + '.loop')).read_text())
        return board, solve(board, 30000)

    def check(self, board, loop, inputs, expected):
        result = execute(board, loop, inputs, 1000000, trace=False)
        self.assertEqual(result['status'], 'halted', result['error'])
        self.assertEqual(result['output'], list(expected))
        return result

    def test_all_straight_examples(self):
        for name, expected in [('arithmetic', b'2'), ('diagonal_move', b'1'),
                               ('shift_row', b'10'), ('shift_column', b'10'),
                               ('hello', b'Hello'), ('hello-world', b'Hello, World!\n'),
                               ('nested', b'123123')]:
            with self.subTest(name=name):
                self.check(*self.source(name), (), expected)

    def test_sum(self):
        board, loop = self.source('sum')
        numbers = [-123, -1, 0, 1, 12, 30, 255, 10**100]
        for a in numbers:
            for b in numbers:
                with self.subTest(a=a, b=b):
                    for ending in [b'', b'\n']:
                        self.check(board, loop, f'{a} {b}'.encode() + ending, str(a+b).encode())

    def test_decimal(self):
        board, loop = self.source('decimal')
        for number in [-10**100, -123, -10, -1, 0, 1, 9, 10, 12, 255, 10**100]:
            for ending in [b'', b'\n']:
                self.check(board, loop, str(number).encode() + ending, str(number).encode())
        self.check(board, loop, b'-0', b'0')
        self.check(board, loop, b'00012', b'12')

    def test_nested_branch_structure(self):
        board, loop = self.source('nested')
        result = execute(board, loop, (), 1000000, trace=True)
        self.assertEqual(result['status'], 'halted')
        branches = [e for e in result['events'] if 'taken' in e]
        positions = {e['position'] for e in branches}
        self.assertEqual(len(positions), 2)
        patterns = sorted([[e['taken'] for e in branches if e['position'] == p]
                           for p in positions], key=len)
        self.assertEqual(patterns, [[True, False],
                                   [True, True, False, True, True, False]])

    def test_divisibility(self):
        board, loop = self.source('divisibility')
        for n in [-10**100, -123, -1, 0, 1, 15, 16, 255, 10**100]:
            for d in [-123, -3, -1, 1, 2, 3, 5, 101, 10**100]:
                with self.subTest(n=n, d=d):
                    for ending in [b'', b'\n']:
                        self.check(board, loop, f'{n} {d}'.encode() + ending,
                                   str(int(n % d == 0)).encode())

    def test_cat(self):
        board, loop = self.source('cat')
        for data in [b'', b'Hello, World!\n', bytes(range(256)), b'a\x00b\xff',
                     'シンプルループ'.encode(), bytes(range(256))*4]:
            self.check(board, loop, data, data)

    def test_fizzbuzz(self):
        expected = ''.join((('Fizz' if n % 3 == 0 else '') +
                            ('Buzz' if n % 5 == 0 else '') or str(n)) + '\n'
                           for n in range(1, 101)).encode()
        self.assertEqual((ROOT / 'examples/fizzbuzz.expected').read_bytes(), expected)
        self.check(*self.source('fizzbuzz'), (), expected)

    def test_cli(self):
        for name, args, stdin, expected in [
            ('cat', [], bytes(range(256))*4, bytes(range(256))*4),
            ('hello-world', ['--input', ''], b'', b'Hello, World!\n'),
            ('nested', ['--input', ''], b'', b'123123'),
            ('fizzbuzz', ['--input', ''], b'', (ROOT / 'examples/fizzbuzz.expected').read_bytes()),
            ('decimal', ['--input=-123'], b'', b'-123'),
            ('sum', ['--input', '12 30'], b'', b'42'),
            ('sum', [], b'-12 30\n', b'18'),
            ('arithmetic', ['--input', ''], b'', b'2'),
            ('diagonal_move', ['--input', ''], b'', b'1'),
            ('shift_row', ['--input', ''], b'', b'10'),
            ('shift_column', ['--input', ''], b'', b'10'),
            ('divisibility', ['--input', '15 3'], b'', b'1'),
            ('divisibility', ['--input', '16 3'], b'', b'0')]:
            with self.subTest(name=name):
                result = subprocess.run([sys.executable, '-m', 'simple_loop',
                    str(ROOT / 'examples' / (name + '.loop')), *args], input=stdin,
                    capture_output=True, cwd=ROOT, timeout=60)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, expected)
                self.assertEqual(result.stderr, b'')

    def test_text_input_matches_stdin_bytes(self):
        for name, text, expected in [
            ('cat', '', b''), ('cat', '12 30', b'12 30'),
            ('cat', '-12', b'-12'), ('cat', 'a\nb', b'a\nb'),
            ('cat', 'シンプルループ', 'シンプルループ'.encode()),
            ('sum', '12 30', b'42'), ('decimal', '-123', b'-123'),
            ('divisibility', '-15 3', b'1'), ('divisibility', '16 -3', b'0'),
        ]:
            for args, data in [([], text.encode()), (['--input=' + text], b'ignored')]:
                with self.subTest(name=name, text=text, args=args):
                    result = subprocess.run([sys.executable, '-m', 'simple_loop',
                        str(ROOT / 'examples' / (name + '.loop')), *args],
                        input=data, capture_output=True, cwd=ROOT, timeout=60)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(result.stdout, expected)
                    self.assertEqual(result.stderr, b'')

    def test_source_rejections_and_unique_orientation(self):
        for source in ['', ' .\n..', '..\n.', '..\n..\n\n', '##\n##',
                       '..##..\n..##..']:
            with self.subTest(source=source):
                with self.assertRaises(LoopError):
                    solve(Board.parse(source))
        with self.assertRaises(MultipleSolutions):
            solve(Board.parse('....\n....\n....\n....'))
        loop = solve(Board.parse('..\n..'))
        self.assertEqual(len(loop), 4)
        self.assertGreater(sum(p[1]*q[0]-q[1]*p[0]
                               for p, q in zip(loop, loop[1:]+loop[:1])), 0)

    def test_visit_limit(self):
        result = subprocess.run([sys.executable, '-m', 'simple_loop',
            str(ROOT / 'examples/hello-world.loop'), '--input', '', '--max-steps', '1'],
            capture_output=True, cwd=ROOT, timeout=60)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b'step_limit', result.stderr)


if __name__ == '__main__':
    unittest.main()
