# Sving: a programming language written in one stroke

> **sving** *m* (definite singular **svingen**, indefinite plural **svinger**, definite plural **svingene**)
>
> 4. a flourish (of the hand; **in handwriting**)
>
> — [Wiktionary, "sving" (Norwegian Bokmål)](https://en.wiktionary.org/wiki/sving#Norwegian_Bokm%C3%A5l)

## What is this

Sving is an esoteric programming language whose program is **a line drawn in a single stroke**.

The pen is put down on the paper once, writes something like a running hand, and is lifted once.
To follow the line and read what can be seen along the way, the **humps, points, small eyes and rings**,
is to read (and to run) the program.

Here is a Sving program that prints "Sving":

![docs/sving.png](docs/sving.png)

This remarks.markdown relies heavily on embedded pictures.  For comfortable reading, open remarks.html, which has the same content.

## Program files

A Sving program is a one-stroke line on paper, or in a two-dimensional picture.

For technical reasons, the current reference implementation takes a Sving program in the form of an [SVG (Scalable Vector Graphics)](https://en.wikipedia.org/wiki/SVG) file with a single `<path>` element, whose `M` command is used only once, at the beginning.
Other elements (a background `<rect>`, for example) and `transform` attributes are ignored.
The path commands available are `M m L l H h V v C c S s Q q T t Z z`.

## Execution model

The Sving virtual machine is an ordinary stack machine.

- Stack: a stack of integers.  The integers are arbitrary-precision, with no upper or lower limit.
  Popping the empty stack yields 0.
- Memory: an associative array that holds one integer at every integer address (negative addresses included).  Every cell starts at 0.
- Call stack: holds the return addresses of `call`.
- Program counter: the position on the line that is being read.

To run a program is to follow the line from its start and to execute the instruction signs met on the way, in order.

## Instructions

Follow the line from the circle that marks the start of the stroke; the shape of the line performs stack operations and arithmetic.

Every instruction sign is made of curves.
A straight line is a nop: it is used to move about the page, and to separate instruction signs.
Straight lines may cross each other freely (at a crossing, the line goes straight on).

The signs have an up, a down, a left and a right, but the direction of writing carries no meaning.
For example, `_∩_` means the same (push 1 onto the stack) whether it is written from left to right or from right to left.
So when the pen reaches the end of a row, it may turn and write the next row from right to left (boustrophedon).
Writing turned by 90 degrees is not allowed, however: turned that way, a sign becomes another sign.

As a rule, a sign turned upside down is the opposite operation (push/pop, add/sub, mul/div).
Signs that face left or right come in left/right pairs (load/store, in/out).

### The unit of scale

The line starts with a **circle**.
One eighth of the circumference of this circle is the **unit U**, and every length below is measured in U.
So a program stays the same program when the picture is enlarged or reduced.

### Stack operations

Pushing an integer onto the stack is written as a round hump, `∩`.

The number pushed is the number of humps in a row.
Humps are the only way to write a number.  72 can be written as a row of 72 humps, or more briefly as "two humps, six humps, six humps, mul, mul".

Two consecutive pushes are separated by a straight line.
If the valley between two humps is **sharp**, the humps belong to the same push; if the bottom of the valley is **flat** (a straight line), a new push begins.

The sign turned upside down, `∪`, pops one value from the stack.

| sign | meaning |
|---|---|
| ![](docs/sign-push1.png) | push 1 |
| ![](docs/sign-push2.png) | push 2 |
| ![](docs/sign-push3.png) | push 3 |
| ![](docs/sign-push3_2.png) | push 3, then push 2 (read from the left) |
| ![](docs/sign-pop.png) | pop one value |

(The circle at the left of every picture is the start of the line.)

### Arithmetic

A pointed hump is addition; a hump with a small loop on top is multiplication.  Upside down, they are subtraction and division.

| sign | meaning |
|---|---|
| ![](docs/sign-add.png) | pop two values and push their sum |
| ![](docs/sign-sub.png) | pop two values and push their difference |
| ![](docs/sign-mul.png) | pop two values and push their product |
| ![](docs/sign-div.png) | pop two values and push their quotient (rounded down; division by 0 gives 0) |

### Memory

The round signs that face left and right are the memory operations.
Where the leftmost point of the line is round, it is `(`; where the rightmost point is round, it is `)`.

| sign | meaning |
|---|---|
| ![](docs/sign-load.png) | pop an address and push the value at that address (load) |
| ![](docs/sign-store.png) | pop an address and a value, and write the value at that address (store) |

### Input and output

The points that face left and right are input and output.

| sign | meaning |
|---|---|
| ![](docs/sign-in.png) | read one byte from standard input and push it; −1 at end of input (in) |
| ![](docs/sign-out.png) | pop a value and write its low 8 bits to standard output as one byte (out) |

### Jump

A ring drawn over a straight line is the conditional jump `jz`.
It pops a value from the stack and, if it is 0, jumps to the straight line.  The ring may turn either way.

| sign | meaning |
|---|---|
| ![](docs/jump-loop.png) | pop a value; if it is 0, jump to the straight line the ring sits on (jz) |

This picture is also the smallest loop.  It means the following; popping the empty stack gives 0, so it is an infinite loop.

```
loop:
  jz loop
```

### call

A ring wound twice (crossing the straight line four times) is `call`.
It pushes the next sign onto the call stack as the return address and jumps to the straight line the ring sits on.
When the end of the line is reached, execution returns to the `call` and goes on from there.

| sign | meaning |
|---|---|
| ![](docs/call-loop.png) | push the next sign as the return address and jump to the straight line the ring sits on (call) |

This is the ring of the jump example, wound twice, and the smallest example of a call.  It means the following.  It simply calls itself, so the call stack overflows.
Since the call stack lives on the Rust heap, however, it keeps running until memory is exhausted.

```
f:
  call f
```

### Termination

There is no sign for it.  When the end of the line is reached,

- if the call stack is not empty, execution returns to the return address (`ret`);
- if it is empty, the program stops (`halt`).

### The signs at a glance

![docs/signs-table.png](docs/signs-table.png)

| what is seen | up | down | left | right |
|---|---|---|---|---|
| a **round** top (the line turns smoothly) | `push` (the number of humps) | `pop` | `load` | `store` |
| a **point** (the line goes out to a tip and comes back) | `add` | `sub` | `in` | `out` |
| an **eye** (the line crosses itself and closes a small loop) | `mul` | `div` | (error) | (error) |
| a **ring** (a curve crossing a straight line) | wound once: `jz`; wound twice: `call` | | | |
| a straight line | nothing | | | |

## Examples

All the examples are in `examples/`.

### star.svg

Prints one character, `*`.

![docs/star.png](docs/star.png)

From the left, the signs are `push 6; push 6; mul; push 6; add; out`.
6 × 6 + 6 = 42 is the character code of `*`.

The straight line between the two rows of humps separates the first `push 6` from the second.
No separator is needed before or after `mul` (one may be put there all the same).

### hello.svg

Prints "Hello, world!".

![docs/hello.png](docs/hello.png)

Every character is "make the number, then `out`".  For instance, `H` (72) is the part

```
∩∩_∩∩∩∩∩∩_∩∩∩∩∩∩ℓℓ>
```

which is `push 2; push 6; push 6; mul; mul; out`, that is, 2 × 6 × 6 = 72.

### yes.svg

Prints `y` and a newline for ever.

![docs/yes.png](docs/yes.png)

It means the following.

```
loop:
  push 5
  push 6
  add
  push 5
  push 6
  add
  mul
  out        ; (5 + 6) × (5 + 6) = 121
  push 2
  push 5
  mul
  out        ; 2 × 5 = 10
  jz loop
```

### echo.svg

Copies standard input to standard output.

![docs/echo.png](docs/echo.png)

```
loop:
  in           ; read one byte (−1 at end of input)
  push 1
  store        ; keep it at address 1
  push 1
  load
  push 1
  load         ; take it back twice
  push 1
  add
  jz done      ; +1 gives 0, i.e. end of input: go to done
  out
  push 1
  push 1
  sub
  jz loop      ; 1 − 1 = 0, so this always jumps to loop
done:
  pop
```

There is no `dup`, so the value is stored at address 1 and loaded twice.
There is no unconditional jump either, so a 0 is made as 1 − 1 before `jz`.

### shout.svg

Copies standard input, turning a..z into capitals.

![docs/shout.png](docs/shout.png)

There is no comparison instruction, so the range test is a division: `(c − 97) / 26` is 0 exactly for `'a'`..`'z'`.

```
$ echo 'Sving, the language of one stroke!' | sving examples/shout.svg
SVING, THE LANGUAGE OF ONE STROKE!
```

### sort.svg

Prints the characters of standard input in order.  A counting sort: the cell at address `256 + c` counts the character c.

![docs/sort.png](docs/sort.png)

```
$ echo -n 'a stroke of the pen' | sving examples/sort.svg
    aeeefhknooprstt
```

### fib.svg

Prints the Fibonacci numbers F(0) to F(100), one per line.

![docs/fib.png](docs/fib.png)

```
$ sving examples/fib.svg
0
1
1
2
3
5
8
13
21
34
*snip*
135301852344706746049
218922995834555169026
354224848179261915075
```

The lower half of the picture is the subroutine that prints a number in decimal.  You can see it `call` itself for the upper digits.
The subroutine is written at the very end of the line; you can also follow with the eye how it is skipped when the program ends.

### primes.svg

The primes below 100, by trial division.  "d × d > n" is tested as `n / (d × d)` being 0.

![docs/primes.png](docs/primes.png)

```
$ sving examples/primes.svg | tr '\n' ' '
2 3 5 7 11 13 17 19 23 29 31 37 41 43 47 53 59 61 67 71 73 79 83 89 97
```

The decimal-printing subroutine of fib is at the end again.

### pi.svg

Prints pi to 100 decimal places.

![docs/pi.png](docs/pi.png)

Since the integers have no upper limit, the series is simply summed in integers scaled by 10¹⁰⁹, until a term becomes 0.

```
π = 2 (1 + 1/3 + 1·2/(3·5) + 1·2·3/(3·5·7) + …)     each term is the previous one times k / (2k+1)
```

```
$ sving examples/pi.svg
3.1415926535897932384626433832795028841971693993751058209749445923078164062862089986280348253421170679
```

`e.svg` prints e to 100 places in the same way.

### mandelbrot.svg

Draws the Mandelbrot set in 64 × 25 characters.  The coordinates are integers scaled by 256 (fixed point).

![docs/mandelbrot.png](docs/mandelbrot.png)

```
$ sving examples/mandelbrot.svg
                                             ...#.#..           
                                           .....#....           
                                        ......#####...          
                                    ..........######.......     
                                  ........#...#####....#....... 
                               ......####################.####. 
                             ........#######################... 
                 ..................##########################...
                 ........#........#############################.
                .....#########...#############################..
              ......###########..############################...
       .........#.#.#########################################.. 
 ##########################################################.... 
       .........#...#########################################.. 
              ......############.############################...
                .....#########...#############################..
                 .........#.......############################..
                 ..................##########################...
                             ........#######################....
                                .....####################.###.. 
                                  ........##.######..#.#....... 
                                    ..........######.......     
                                        ......#####....         
                                            .........           
                                             .....#..           
```

### bf.svg

A brainfuck interpreter.  Standard input is **the brainfuck source, a `!`, and then the input of that program**.
It consists of 612 instructions and 55 rings.

![docs/bf.png](docs/bf.png)

Addresses 11 to 15 hold PC, END, PTR, DEP and TMP; the source is stored from address 32 upward, and the tape from address −1 downward.
The main loop reads the instruction at PC and **calls all eight handlers** (there is no computed jump).
Each handler returns at once unless the character is its own.

```
$ echo '++++++++[>++++[>++>+++>+++>+<<<<-]>+>+>->>+[<]<-]>>.>---.+++++++..+++.>>.<-.<.+++.------.--------.>>+.>++.' | sving examples/bf.svg
Hello World!
$ echo ',[.[-],]!Sving reads stdin.' | sving examples/bf.svg
Sving reads stdin.
```

A PNG rendering of this SVG (4537 × 22450 pixels) can also be read and run, in about a second.

### Other examples

| file | what it does |
|---|---|
| `abc.svg` | prints the alphabet |
| `fact.svg` | 100! (158 digits) |
| `collatz.svg` | the Collatz sequence from 27 |
| `sierpinski.svg` | the Sierpinski triangle |
| `e.svg` | e to 100 decimal places |
| `fizzbuzz.svg` | FizzBuzz |

## Reference implementation

This section describes the attached reference implementation.

### The interpreter

The reference implementation, `sving`, is written in Rust.  It builds with Rust 1.75 (the cargo of Ubuntu 24.04).

```
$ cargo build --release
$ export PATH=$PWD/target/release:$PATH
```

Run it like this:

```
$ sving examples/hello.svg
Hello, world!
```

The main options of `sving`:

```
--dump          print the signs read, with their coordinates, on stderr
--list          print just the instructions on stderr (the same for an SVG and for a picture of it)
--show[=COLS]   draw the line as ASCII art on stderr
--trace         print the stack after every instruction on stderr
--no-run        read only, do not run
--max-steps N   stop after N instructions
```

To begin with, try `sving --no-run --dump examples/star.svg` with `examples/star.svg` open in a browser beside it.

```
$ sving --no-run --dump examples/star.svg
unit  U = 11.9987   line width 3.00 (0.25U)   6 instructions

    0  push 6   ∩∩∩∩∩∩     at (51.1, 94.6)
    1  push 6   ∩∩∩∩∩∩     at (265.5, 94.6)
    2  mul      ℓ          at (442.5, 97.8)
    3  push 6   ∩∩∩∩∩∩     at (470.9, 94.6)
    4  add      ⋏          at (644.2, 87.3)
    5  out      >          at (678.7, 101.6)
```

### Implementation details

`sving` tolerates some wobble in the angles when it decides the shape of the line.
This is how it decides:

| | rule |
|---|---|
| a straight line | a stretch with no bend for 1.7U or more |
| a round top | with w₁ the width 0.15U below the top and w₂ the width 0.4U below it: w₂ ≥ 1.15U, 1.2 ≤ w₂/w₁ ≤ 2.0, and the line bends by less than 72° across the top |
| a point | a dead end where the line turns back on itself (in an SVG, a joint where the direction changes by 155° or more; in a picture, a short dead end) |
| an eye | the line crosses itself again within 8U, with no other crossing in between |
| a flat valley | the width 0.4U above the bottom is 1.2U or more |

So a round top is recognised by its form, not its size: the top of a circle has w₂/w₁ of about 1.5, the tip of a corner is too narrow, and a flat roof has w₂/w₁ close to 1.
No angle is measured, no amount of turning is summed, and no lengths of strokes are compared.

### Experimental: reading from a picture

Since `sving` reads the `<path>` of an SVG file, it inevitably uses the order in which the line was written.
The meaning of a Sving program, however, is determined by what can be seen alone.
So in principle a program can be run after the SVG has been rasterised to a PNG or another bitmap.

The current reference implementation supports reading Sving programs from PNG files experimentally.
The pictures in this document (`docs/*.png`, except the table of signs) are such PNG files, and `sving` runs them as they are:

```
$ sving docs/star.png
*
$ echo 'Sving, the language of one stroke!' | sving docs/shout.png
SVING, THE LANGUAGE OF ONE STROKE!
$ sving docs/pi.png
3.1415926535897932384626433832795028841971693993751058209749445923078164062862089986280348253421170679
```

Given a PNG, it thins the ink down to a line one pixel wide, turns the skeleton into a graph (end points, forks and crossings, and the lines between them), and walks it from the end that has the circle.  At a crossing it only "sorts the four branches by angle and leaves by the one opposite to the one it came by".

With its current accuracy, however, a Sving program handwritten on paper cannot be read reliably.
We hope that a more accurate implementation that can do so will appear some day.

### The assembler

`sasm2svg` is an assembler that generates Sving `.svg` files.
It turns a listing of instructions in a `.sasm` file into a one-stroke SVG file.

```
.title TEXT     a comment at the top of the SVG       .unit N    .row-width N    .max-band N
.equ NAME EXPR  a constant                            macro NAME a b ... / end   (refer to $a)
NAME:           a label, the target of a jump
push N / lit N  push N (lit expands to a short expression of push, add, mul and sub)
say "text"      lit + out for every byte
pop add sub mul div load store in out
jz LABEL / call LABEL

Built-in macros (operations that have no sign):
  dup swap over drop   use memory cells 1 and 2 as scratch
  mod                  a − (a ÷ b) × b
  jmp LABEL            make a 0 and jz (an unconditional jump)
  jnz LABEL            jz over one instruction, then jmp (jump unless 0)
  halt / ret           jmp to the end of the line
```

All the attached `.svg` files were generated with this assembler.  The `.sasm` file that `examples/X.svg` was made from is `sasm/X.sasm`.

### Inspiration, and related languages

Sving was designed with shorthand in mind.  As far as we could find, there is no other esolang that reads the shape of a single line as its instructions.

- **Befunge**: the original two-dimensional programming language.  Sving takes a vector image as its program.
- **Piet**: a language whose program is a picture.  Sving reads the shape of a line, not pixels.
- **Shapes**: a language whose program is a picture of figures (circles, squares, and so on) connected by lines.  The instructions are decided by the kind of figure; the lines only show which figure is connected to which.  In Sving, the line itself is the instructions.
- **Wierd**: a language in which the **angles of bends** in a (textual) wire carry meaning.  It is the closest in concept to Sving, but Sving does not read the angles themselves: it decides the instructions by the shape of the line alone.

## About the name

"Sving" is the Norwegian word corresponding to "swing".
It also means a flourish in a signature or in handwriting (what is called a "paraph" in English).
