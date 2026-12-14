"""Instruction semantics with controlled decoding; these are not synthesized sources."""
import unittest
from pathlib import Path
from unittest.mock import patch

from simple_loop.solver import Board, solve
from simple_loop.runtime import execute, OPS


class InstructionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.board = Board.parse('....\n.##.\n....')
        cls.loop = solve(cls.board)

    def program(self, code, inputs=(), trace=True):
        with patch('simple_loop.runtime.instruction', side_effect=code + [(-8, (0, 0))]):
            return execute(self.board, self.loop, inputs, 100000, trace=trace, version='1.0')

    def constant(self, value, one=(1, 1)):
        # Build signed values with language arithmetic, without integer input.
        code = [(-1, (0, 0))]
        for bit in bin(abs(value))[2:]:
            code.append((1, (0, 0)))
            if bit == '1':
                code.append((1 if value >= 0 else -1, one))
        return code

    def test_input_rejects_non_bytes(self):
        for inputs in [[-1], [256], [1 << 4096], [1.5], ['A']]:
            with self.subTest(inputs=inputs):
                with self.assertRaisesRegex(ValueError, 'Input must contain bytes'):
                    self.program([(-6, (0, 0))], inputs)

    def test_complete_range_and_no_swap(self):
        self.assertEqual(set(OPS), set(range(-8, 9)))
        self.assertEqual(len(set(OPS.values())), 17)
        self.assertNotIn('swap', OPS.values())

    def test_signed_decimal_zero_and_large_values(self):
        for value in [0, 42, -123, (1 << 4096) - 1]:
            with self.subTest(value=value):
                result = self.program(self.constant(value) + [(8, (0, 0))], trace=False)
                self.assertEqual(bytes(result['output']), str(value).encode('ascii'))
                self.assertEqual(result['memory'][0][0], value)
                self.assertEqual(result['status'], 'halted')
                self.assertEqual(result['version'], '1.0')

    def test_decimal_and_raw_output_share_stream_without_separators(self):
        code = ([(-6, (0, 0)), (6, (0, 0))] + self.constant(-12) +
                [(8, (0, 0)), (-6, (0, 0)), (8, (0, 0)),
                 (-6, (0, 0)), (6, (0, 0))])
        for trace in [True, False]:
            result = self.program(code, [65, 0, 10], trace=trace)
            self.assertEqual(bytes(result['output']), b'A-120\n')
            self.assertEqual(bool(result['events']), trace)

    def test_eof_decimal(self):
        result = self.program([(-6, (0, 0)), (8, (0, 0))])
        self.assertEqual(bytes(result['output']), b'-1')

    def test_division_truncates_toward_zero(self):
        for a, b, expected in [(7, 3, 2), (-7, 3, -2),
                               (7, -3, -2), (-7, -3, 2)]:
            with self.subTest(a=a, b=b):
                code = (self.constant(a) + [(3, (1, 0))] +
                        self.constant(b, one=(0, 1)) +
                        [(3, (-1, 0)), (-2, (1, 0)), (6, (0, 0))])
                result = self.program(code)
                self.assertEqual(result['status'], 'halted')
                self.assertEqual(result['output'], [expected])

    def test_runtime_errors_and_resource_limit(self):
        for code, inputs, message in [
            ([(-2, (0, 0))], [], 'Division by zero'),
            ([(9, (0, 0))], [], 'Unassigned instruction'),
            (self.constant(1 << 4096), [], 'resource limit'),
            ([(4, (0, 0))], [], 'board edge'),
        ]:
            with self.subTest(message=message):
                result = self.program(code, inputs, trace=False)
                self.assertEqual(result['status'], 'error')
                self.assertIn(message, result['error'])

    def test_move_copy_and_toroidal_offsets(self):
        for dr in [-1, 0, 1]:
            for dc in [-1, 0, 1]:
                with self.subTest(offset=(dr, dc)):
                    result = self.program([(-6, (0, 0)), (3, (dr, dc)),
                                           (-3, (-dr, -dc)), (6, (0, 0))], [42])
                    self.assertEqual(result['pointer'], (dr % 3, dc % 4))
                    self.assertEqual(result['output'], [42])
                    self.assertEqual(result['memory'][0][0], 42)

    def test_shift_directions_and_fixed_pointer(self):
        setup = []
        for _ in range(3):
            for _ in range(4):
                setup.extend([(-6, (0, 0)), (3, (0, 1))])
            setup.append((3, (1, 0)))
        # The row/column commutator moves three values and restores the rest.
        result = self.program(setup + [(3, (1, 1)), (7, (0, 1)), (-7, (1, 0)),
                                      (7, (0, -1)), (-7, (-1, 0))], range(1, 13))
        self.assertEqual(result['memory'], [[1, 6, 3, 4], [2, 5, 7, 8], [9, 10, 11, 12]])
        self.assertEqual(result['pointer'], (1, 1))

    def test_comparisons_use_existing_black_skip_and_landing_rules(self):
        board = Board.parse('....##\n......\n.#....\n...###\n######\n######\n######\n######\n######\n######\n######\n')
        loop = solve(board)
        predicates = {4: lambda a: a == 1, -4: lambda a: a != 1,
                      5: lambda a: a > 1, -5: lambda a: a <= 1}
        for opcode, predicate in predicates.items():
            for value in [0, 1, 3]:
                with self.subTest(opcode=opcode, value=value):
                    code = {(0, 0): (-6, (0, 0)), (0, 1): (0, (0, 0)),
                            (1, 1): (opcode, (0, -1))}
                    with patch('simple_loop.runtime.instruction',
                               side_effect=lambda b, p: code.get(p, (-8, (0, 0)))):
                        result = execute(board, loop, [value], 100, version='1.0')
                    self.assertEqual(result['status'], 'halted')
                    branch = result['events'][2]
                    self.assertEqual(branch['b'], 1)
                    self.assertEqual(branch['taken'], predicate(value))
                    if predicate(value):
                        self.assertEqual(branch['landing'], (3, 1))
                        self.assertEqual(branch['resumed_direction'], (0, -1))
                        self.assertEqual(result['events'][3]['position'], (3, 0))
                    else:
                        self.assertEqual(result['events'][3]['position'], (1, 2))


if __name__ == '__main__':
    unittest.main()
