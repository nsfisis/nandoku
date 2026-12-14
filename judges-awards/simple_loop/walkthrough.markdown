# Reading the cat program

`examples/cat.loop` is a 35 × 35 source that echoes a byte stream and stops at EOF. This walkthrough follows its initialization, input/output loop, and EOF test using the one-byte input `A`.

![The cat source and its unique solution](figures/cat.svg)

The left panel is the source. In the right panel, teal marks the unique solution, orange numbers mark executed corners in order of first visit, and dashed magenta arrows mark taken jumps. Some neighboring white cells are not joined by a solution edge.

## Reading instructions from the board

At the input corner `(15,7)`, subtracting its row's black count from its column's black count gives −6, the input instruction. A memory operand's direction comes from comparing the black counts on the two sides of each axis.

The following table uses `(x,y)` coordinates. Offset components are also `(dx,dy)`. Nop, input, output, and halt ignore their decoded operand direction; it is included to show the complete decoding.

| Corner | Source (x,y) | D | Instruction | (dx,dy) |
|---:|---|---:|---|---|
| 1 | (3,3) | -1 | sub | (+1,+1) |
| 2 | (7,3) | -1 | sub | (+1,+1) |
| 3 | (7,4) | +0 | nop | (+1,+1) |
| 4 | (11,4) | +2 | mul | (+1,+1) |
| 5 | (11,5) | +1 | add | (+1,+1) |
| 6 | (7,5) | -1 | sub | (+1,+1) |
| 7 | (7,7) | +3 | move | (+1,+1) |
| 8 | (15,7) | -6 | input | (+1,-1) |
| 9 | (15,11) | -4 | jne | (-1,-1) |
| 10 | (11,16) | +6 | output | (+1,+0) |
| 11 | (11,15) | +4 | jeq | (+0,+0) |
| 12 | (19,11) | -8 | halt | (-1,-1) |

## Initialization and repetition

Each memory cell starts at 1 if the source cell at the same coordinates is black, or 0 if it is white. The memory pointer starts at `(0,0)`. Memory cells `(0,0)` and `(1,1)` both initially hold 1.

The first two subtractions produce −1 at `(0,0)`, which becomes the EOF sentinel. The intermediate `nop, mul, add, sub` instructions leave it at −1: multiplication is by 1, and the following +1 and −1 cancel. The move at corner 7 takes the memory pointer to `(1,1)`.

The input at corner 8 writes the next byte to memory cell `(1,1)`. Corner 9 compares it with the upper-left sentinel at `(0,0)`. If they differ, execution jumps downward through four black cells, landing at `(15,16)`, then follows the solution loop left to output at corner 10. The memory pointer remains `(1,1)` throughout this repetition.

Corner 11 has D=+4 and offset `(0,0)`: `jeq` compares the current value with itself, so the jump always happens. It goes upward through seven black cells, lands at `(11,7)`, and resumes to the right toward input. Neither landing cell executes a command.

At EOF, input writes −1. The conditional jump at corner 9 is then false, so execution follows the solution loop to the halt at corner 12. For an n-byte input, the program uses 33+13n cell visits. With the byte `A`, it outputs exactly `A` and halts after 46 visits.

The two jump destinations are determined by the black cells and solution edges shown in the figure. The row and column counts at each executed corner must also encode the required instruction and operand direction, while the board as a whole must have a unique solution.

For nested repetition using the same jump rules, see `examples/nested.loop`, which runs a three-iteration inner loop twice.
