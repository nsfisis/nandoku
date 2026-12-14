# Simple Loop

Simple Loop is a pencil-and-paper puzzle played on a grid of white and black cells. The goal is to draw a single loop that passes through every white cell exactly once, connecting cells horizontally or vertically. The loop must not cross itself or pass through black cells.

The programming language Simple Loop is based on this puzzle. A program is an unsolved board with exactly one solution. Execution starts at the topmost corner, choosing the leftmost if there is more than one. After executing that corner's instruction, it proceeds to the right along the solution loop and executes instructions at subsequent corners.

Instructions are encoded in the board's black-cell arrangement. At each corner, the number of black cells in its column minus the number in its row selects the instruction. These counts cover the entire row and column, including black cells far from the corner. The black-cell counts above, below, left, and right of the corner also determine the direction used to select a memory operand.

Memory is a separate two-dimensional integer array with the same dimensions as the source board. Each cell starts at 0 if the corresponding source cell is white, or 1 if it is black. A memory pointer selects the current cell. Instructions can perform arithmetic using neighboring cells, move the memory pointer, and cyclically shift memory rows or columns.

See the [language specification](specification.markdown) for the full rules and the [cat walkthrough](walkthrough.markdown) for an example of reading and executing a board.

## Setup on Ubuntu 24.04 LTS

The reference implementation uses Python 3.10 or later and the MIT-licensed Z3 solver. Run these commands in the directory extracted from the archive:

```sh
sudo apt-get update
sudo apt-get install -y python3 python3-venv
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python -m unittest discover -s tests -v
```

## Run the samples

The interpreter reads bytes from standard input and writes bytes to standard output. `--input TEXT` supplies the UTF-8 bytes of TEXT instead of standard input. Use `--input ""` for empty input.

```sh
# Hello, World! followed by LF
.venv/bin/python -m simple_loop examples/hello-world.loop --input ""

# Copy stdin byte for byte; stop at EOF
printf 'Hello from cat!\n' | .venv/bin/python -m simple_loop examples/cat.loop

# Inner loop of three iterations, repeated by an outer loop twice: 123123
.venv/bin/python -m simple_loop examples/nested.loop --input ""

# Full FizzBuzz from 1 to 100, one result per line
.venv/bin/python -m simple_loop examples/fizzbuzz.loop --input "" > fizzbuzz.actual
cmp examples/fizzbuzz.expected fizzbuzz.actual

# Read two signed decimal integers and print their sum: 42
.venv/bin/python -m simple_loop examples/sum.loop --input "12 30"

# Read a signed decimal integer and print it
.venv/bin/python -m simple_loop examples/decimal.loop --input="-123"

# Read two signed decimal integers and test divisibility: 1
.venv/bin/python -m simple_loop examples/divisibility.loop --input "15 3"
```

For longer cat inputs, increase the cell visit limit with `--max-steps N`. The interpreter adds no newline to program output, so the shell prompt may appear on the same line after some examples.

## Docker alternative

The Dockerfile uses Ubuntu 24.04 and runs the tests while building. From the archive directory:

```sh
docker build -t simple-loop .
docker run --rm simple-loop
printf 'Hello from cat!\n' | docker run --rm -i simple-loop examples/cat.loop
docker run --rm simple-loop examples/fizzbuzz.loop --input ""
```

The default container command runs Hello, World! with empty input. To execute your own board, mount its directory:

```sh
docker run --rm -i -v "$PWD/examples:/boards:ro" simple-loop /boards/cat.loop
```

## Included programs

| Source in examples | Board | Result |
|---|---:|---|
| sum.loop | 560 × 560 | Read two signed decimal integers and print their sum. |
| arithmetic.loop | 32 × 32 | Text `2`, using arithmetic. |
| diagonal_move.loop | 32 × 32 | Text `1`, using diagonal pointer movement. |
| shift_row.loop | 44 × 44 | Text `10` (1 followed by 0), using a memory row shift. |
| shift_column.loop | 40 × 40 | Text `10` (1 followed by 0), using a memory column shift. |
| decimal.loop | 480 × 486 | Read a signed decimal integer and print it in decimal. |
| cat.loop | 35 × 35 | All input bytes, unchanged, stopping at EOF. |
| divisibility.loop | 592 × 592 | Read two signed decimal integers n and d; print `1` if n is divisible by d, otherwise `0`. Requires d≠0. |
| nested.loop | 112 × 112 | Text `123123`, using nested loops. |
| hello.loop | 284 × 284 | Text `Hello`. |
| hello-world.loop | 284 × 284 | Text `Hello, World!` followed by LF. |
| fizzbuzz.loop | 640 × 640 | FizzBuzz from 1 to 100, one result per line. |

The numeric examples accept ASCII decimal integers with an optional leading minus sign. Separate two numbers with one ASCII space, and end the input with EOF or LF. For example, `12 30` gives `42` in sum.loop, and `-15 3` gives `1` in divisibility.loop. These programs parse the digits on the board using byte input instructions. They print decimal results without an added newline.

## License

All original code, documentation, figures, and samples in this entry are distributed under the included MIT license. See [third-party notices](THIRD_PARTY_NOTICES.markdown) for the external solver dependency.
