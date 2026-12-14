# Simple Loop specification

Simple Loop 1.0 is a language whose source is an unsolved Simple Loop puzzle. The unique solution loop determines the ordinary execution path. Black-cell counts determine instructions and the directions used to select memory operands. The source board never changes during execution.

## Source and solution

A source file is a nonempty rectangular grid of `.` (white) and `#` (black). There are no comments or spaces. Lines are separated by LF or CRLF, and the final line ending is optional. Empty lines and other characters are invalid. Files are read as UTF-8 without a byte order mark.

Connect orthogonally adjacent white cells so that every white cell belongs to one closed, non-self-intersecting cycle. Each white cell must have exactly two selected incident edges; black cells have none. This cycle is the solution loop. The board must have exactly one solution loop. Solutions differing only in traversal direction or starting point are the same solution. The interpreter rejects the board before execution if it has no solution loop or more than one. Adjacent white cells need not be connected by a selected edge.

Coordinates in this specification are `(x,y)`, with `(0,0)` at the top left, x increasing rightward and y increasing downward. The source and its solution do not wrap at board edges.

## Execution path

A corner is a white cell where the two selected edges are perpendicular. Start at the topmost corner, breaking ties by choosing the leftmost. Initially traverse the solution clockwise as viewed on the page. Execute the starting corner's instruction before moving; its incoming direction is the direction from the preceding cell on that clockwise traversal.

Execute one instruction at each corner reached by following the solution loop. Jump landing cells are skipped, as specified below. At a straight cell, perform no instruction and continue along the selected edge other than the edge just used to enter. Ordinary execution keeps following the cycle, including across its starting point, until a halt, error, or conditional jump. Laps have no special semantics. After a jump, clockwise traversal of the whole cycle is not guaranteed.

## Instruction and operand decoding

For an executed corner, count black cells in its entire column and entire row:

`D = column black count - row black count`

D selects the instruction directly, without taking a modulus. An executed corner whose D is outside −8 through +8 causes an error. Unvisited corners are not decoded or rejected for their D.

Count black cells strictly to the right, left, below, and above that corner, continuing to the corresponding edge of the board. White cells do not interrupt counting. Define:

`dx = sign(right black count - left black count)`

`dy = sign(below black count - above black count)`

Here sign returns −1, 0, or +1. These counts always use the original source, regardless of memory contents, travel direction, or turn orientation.

## Memory

Memory is a rectangular array of signed integers, with the same width W and height H as the source. Initialize each memory cell to 0 if the source cell at the same coordinates is white, or to 1 if it is black. The memory pointer starts at `(0,0)`. The execution position is a white cell on the source board; the memory pointer selects a cell in the separate memory array. Moving either one does not move the other.

For each instruction, let A be the value at the memory pointer `(x,y)`, and B the value at `((x+dx) mod W, (y+dy) mod H)`. Read both before applying the instruction. In the table, assigning A means writing to the current memory cell. Arithmetic values are mathematically unbounded integers; implementation resource limits are described separately below.

Both memory lookup and pointer movement wrap on each axis. `(dx,dy)=(0,0)` selects the current cell. Memory changes never change the source, its solution, or instruction decoding.

## Instructions

| D | Name | Effect |
|---:|---|---|
| 0 | nop | No effect. |
| +1 | add | A ← A+B. |
| −1 | sub | A ← A−B. |
| +2 | mul | A ← A×B. |
| −2 | div | A ← A÷B, truncated toward zero. B=0 is an error. |
| +3 | move | Move the memory pointer by `(dx,dy)`, wrapping each axis. |
| −3 | copy | A ← B. |
| +4 | jeq | Jump if A=B. |
| −4 | jne | Jump if A≠B. |
| +5 | jgt | Jump if A>B. |
| −5 | jle | Jump if A≤B. |
| +6 | output | Append the integer A to the output stream. |
| −6 | input | Read the next input byte into A as an integer from 0 through 255; use −1 at end of input. |
| +7 | shift_row | Shift the entire memory row containing the memory pointer by dx. |
| −7 | shift_column | Shift the entire memory column containing the memory pointer by dy. |
| +8 | print_decimal | Append the character codes of A's signed decimal representation. |
| −8 | halt | Stop successfully. |

Row shift +1 moves values right; −1 moves them left. Column shift +1 moves values down; −1 moves them up. All values move simultaneously, wrapping around, and the memory pointer stays fixed. The other offset component is ignored; a zero shift does nothing.

`print_decimal` uses ASCII digits and, for negative values, ASCII `-`. Zero produces `0`; there are no leading zeroes or positive sign. It adds no spaces or line endings and does not change memory or the memory pointer. For A=42, `output` appends `[42]`, whereas `print_decimal` appends `[52,50]`. Both instructions write to the same stream.

Input is a byte sequence. Each `input` instruction consumes one byte and stores its value, from 0 through 255, in A. After the end of input, every `input` writes −1. The instruction does not parse numbers or decode characters.

## Conditional straight jump

All four conditional jumps follow the same rule. If the condition is false, take the ordinary outgoing solution edge at the corner.

If true, use the incoming direction at the jump corner, without turning:

1. Examine the next cell in that direction. Skip consecutive black cells until the first white cell. That cell is the landing cell, even if it is immediately adjacent. Selected solution edges do not restrict this straight segment.
2. If the ray leaves the board before finding a white cell, raise an error. Jumps do not wrap.
3. At the landing cell, try to follow a selected solution edge in the same direction. If none exists, rotate the direction clockwise by 90 degrees repeatedly until a selected edge is available. Directions are tried in order, including a possible reversal.
4. Traverse that edge to the next white cell and resume ordinary execution. Do not execute an instruction at the landing cell. At the next cell, use this actual incoming direction to decide whether it is a corner and to execute any jump there.

With offset `(0,0)`, `jeq` compares A with itself and always jumps.

## Reference implementation interface and limits

The reference parser also accepts the line separators recognized by Python `str.splitlines()`. Use LF or CRLF for portable source files.

Run `python -m simple_loop SOURCE`. The command solves and checks uniqueness before executing. It reads standard input as bytes (integers 0 through 255), then writes the output as bytes without adding a line ending. Input and output are buffered, so this is a batch interface. Output outside 0 through 255 is an interface error.

`--input TEXT` supplies the UTF-8 encoding of TEXT instead of reading standard input. It adds no newline. Use `--input ""` for empty input, or `--input="-12"` for text beginning with a hyphen. Standard input passes through unchanged; the interpreter does not decode or re-encode it.

For example, standard input containing `12 30` with no newline and `--input "12 30"` both supply `[49,50,32,51,48]`. They do not supply the integers 12 and 30. A program that reads decimal numbers must parse their digits, signs, and separators itself. An LF newline is another input byte, with value 10.

UTF-8 characters may occupy several bytes, so one `input` does not necessarily read one character. For example, `--input "あ"` supplies `[227,129,130]`. The cat example copies each byte with `input` and `output`, preserving the original byte sequence.

Successful execution produces no status message. Errors and execution-limit diagnostics go to standard error.

The reference implementation limits the bit length of each memory value's absolute value to 4096. It reports a resource error rather than wrapping on overflow. By default the CLI allows 1,000,000 cell visits (`--max-steps`) and a 30,000 ms budget for Z3's combined first-solution and uniqueness checks (`--timeout-ms`). Deterministic graph preprocessing is outside that Z3 budget. These are resource safeguards, not language-level halting conditions or a fixed-width integer definition.

The visit counter includes ordinary straight cells and the halt cell. Jumped-over black cells and the skipped landing cell do not consume visits. Exhausting the visit budget without halting or encountering an error returns exit status 2; successful halt returns 0; invalid source, non-unique solution, runtime errors, resource errors, and byte-output conversion errors return 1. Invalid command-line syntax returns 2. Programs are not guaranteed to halt, and a budget exhaustion does not prove nontermination.
